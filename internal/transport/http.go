package transport

import (
	"encoding/json"
	"errors"
	"log/slog"
	"mime"
	"net/http"
	"net/url"
	"strings"

	"github.com/Aneesh495/bidcrease/internal/auction"
	"github.com/Aneesh495/bidcrease/internal/catalog"
	"github.com/Aneesh495/bidcrease/internal/room"
)

type API struct {
	Catalog    *catalog.Catalog
	Rooms      *room.Store
	Diagnostic *auction.Pack
	Web        string
}

type createRoom struct {
	Event      string `json:"event"`
	Diagnostic bool   `json:"diagnostic"`
	Strict     bool   `json:"strict"`
}
type admit struct {
	Invite string `json:"invite"`
}
type created struct {
	Room       room.View `json:"room"`
	Credential string    `json:"credential"`
	Invite     string    `json:"invite"`
}

func (a API) Handler() http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /api/catalog", func(w http.ResponseWriter, r *http.Request) { send(w, http.StatusOK, a.Catalog) })
	mux.HandleFunc("GET /api/modes", func(w http.ResponseWriter, r *http.Request) {
		send(w, http.StatusOK, map[string]bool{"diagnostic": a.Diagnostic != nil})
	})
	mux.HandleFunc("POST /api/rooms", a.create)
	mux.HandleFunc("GET /api/rooms/{id}", a.view)
	mux.HandleFunc("POST /api/rooms/{id}/join", a.join)
	mux.HandleFunc("POST /api/rooms/{id}/update", a.update)
	files := http.FileServer(http.Dir(a.Web))
	mux.HandleFunc("GET /", func(w http.ResponseWriter, r *http.Request) {
		switch r.URL.Path {
		case "/", "/index.html", "/app.js", "/styles.css", "/ground.jpg", "/icon.svg":
			files.ServeHTTP(w, r)
		default:
			http.NotFound(w, r)
		}
	})
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("X-Content-Type-Options", "nosniff")
		w.Header().Set("Referrer-Policy", "no-referrer")
		w.Header().Set("Content-Security-Policy", "default-src 'self'; base-uri 'none'; frame-ancestors 'none'; object-src 'none'")
		if strings.HasPrefix(r.URL.Path, "/api/") {
			w.Header().Set("Cache-Control", "no-store")
			w.Header().Set("Content-Type", "application/json; charset=utf-8")
			if r.Method == "POST" && !sameOrigin(r) {
				send(w, http.StatusForbidden, map[string]string{"error": "cross-origin mutation"})
				return
			}
		}
		mux.ServeHTTP(w, r)
	})
}

func sameOrigin(r *http.Request) bool {
	origin := r.Header.Get("Origin")
	if origin == "" {
		return r.Header.Get("Sec-Fetch-Site") != "cross-site"
	}
	u, err := url.Parse(origin)
	if err != nil {
		return false
	}
	return (u.Scheme == "http" || u.Scheme == "https") && u.Host == r.Host
}

func send(w http.ResponseWriter, status int, payload any) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(payload)
}

func fail(w http.ResponseWriter, err error) {
	status := http.StatusBadRequest
	switch {
	case errors.Is(err, room.ErrMissing):
		status = http.StatusNotFound
	case errors.Is(err, room.ErrForbidden):
		status = http.StatusForbidden
	case errors.Is(err, room.ErrStale), errors.Is(err, room.ErrClaimed):
		status = http.StatusConflict
	case errors.Is(err, room.ErrLimit):
		status = http.StatusServiceUnavailable
	case errors.Is(err, room.ErrIncomplete):
		status = http.StatusUnprocessableEntity
	}
	send(w, status, map[string]string{"error": err.Error()})
}

func decode(w http.ResponseWriter, r *http.Request, value any) bool {
	ct, _, _ := mime.ParseMediaType(r.Header.Get("Content-Type"))
	if ct != "application/json" {
		send(w, http.StatusUnsupportedMediaType, map[string]string{"error": "application/json required"})
		return false
	}
	defer r.Body.Close()
	if err := catalog.Decode(http.MaxBytesReader(w, r.Body, 4096), value); err != nil {
		fail(w, errors.New("invalid or oversized request"))
		return false
	}
	return true
}

func (a API) create(w http.ResponseWriter, r *http.Request) {
	var input createRoom
	if !decode(w, r, &input) {
		return
	}
	if input.Strict {
		fail(w, room.ErrIncomplete)
		return
	}
	var event *catalog.Event
	var pack *auction.Pack
	var sources []catalog.Source
	if input.Diagnostic {
		if input.Event != "" || a.Diagnostic == nil {
			fail(w, room.ErrIncomplete)
			return
		}
		pack = a.Diagnostic
	} else {
		found, ok := a.Catalog.Event(input.Event)
		if !ok {
			fail(w, room.ErrMissing)
			return
		}
		if !found.IdentityVerified {
			fail(w, room.ErrIncomplete)
			return
		}
		event = &found
		sources = make([]catalog.Source, 0, len(found.SourceIDs))
		for _, id := range found.SourceIDs {
			for _, source := range a.Catalog.Sources {
				if source.ID == id {
					sources = append(sources, source)
					break
				}
			}
		}
	}
	view, key, invite, err := a.Rooms.Create(event, pack, sources)
	if err != nil {
		a.storageError(w, err)
		return
	}
	send(w, http.StatusCreated, created{Room: view, Credential: key, Invite: invite})
}

func credential(r *http.Request) string {
	key, ok := strings.CutPrefix(r.Header.Get("Authorization"), "Bearer ")
	if !ok {
		return ""
	}
	return key
}

func (a API) view(w http.ResponseWriter, r *http.Request) {
	id, key := r.PathValue("id"), credential(r)
	if !a.Rooms.Authenticated(id, key) {
		fail(w, room.ErrForbidden)
		return
	}
	view, err := a.Rooms.View(id, key, true)
	if err != nil {
		fail(w, err)
		return
	}
	send(w, http.StatusOK, view)
}

func (a API) join(w http.ResponseWriter, r *http.Request) {
	var input admit
	if !decode(w, r, &input) {
		return
	}
	id := r.PathValue("id")
	newKey, err := a.Rooms.Authorize(id, input.Invite)
	if err != nil {
		fail(w, room.ErrForbidden)
		return
	}
	view, err := a.Rooms.View(id, newKey, true)
	if err != nil {
		fail(w, err)
		return
	}
	send(w, http.StatusOK, map[string]any{"room": view, "credential": newKey})
}

func (a API) update(w http.ResponseWriter, r *http.Request) {
	id, key := r.PathValue("id"), credential(r)
	if !a.Rooms.Authenticated(id, key) {
		fail(w, room.ErrForbidden)
		return
	}
	var update room.Update
	if !decode(w, r, &update) {
		return
	}
	view, err := a.Rooms.Update(id, key, true, update)
	if err != nil {
		a.storageError(w, err)
		return
	}
	send(w, http.StatusOK, view)
}

func (a API) storageError(w http.ResponseWriter, err error) {
	var pathError interface{ Unwrap() error }
	if errors.As(err, &pathError) && !errors.Is(err, room.ErrIncomplete) {
		slog.Warn("room update failed", "cause", err)
		send(w, http.StatusServiceUnavailable, map[string]string{"error": "could not persist or apply the room update"})
		return
	}
	fail(w, err)
}
