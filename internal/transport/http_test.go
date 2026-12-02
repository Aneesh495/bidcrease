package transport

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"

	"github.com/Aneesh495/bidcrease/internal/catalog"
	"github.com/Aneesh495/bidcrease/internal/room"
)

func TestStudyAccessAndStrictRejection(t *testing.T) {
	store, err := room.Open(t.TempDir())
	if err != nil {
		t.Fatal(err)
	}
	a := API{Rooms: store, Catalog: &catalog.Catalog{Sources: []catalog.Source{{ID: "bcci-notice", Title: "Official notice", URL: "https://www.bcci.tv/"}}, Events: []catalog.Event{{
		ID: "ipl-2012", Season: 2012, Status: "blocked", Revision: "edition-revision", IdentityVerified: true, SourceIDs: []string{"bcci-notice"},
		Teams: []catalog.Team{{ID: "chennai", Name: "Chennai Super Kings", Code: "CSK"}},
	}}}}
	handler := a.Handler()
	call := func(method, path, payload, key, origin string) *httptest.ResponseRecorder {
		request := httptest.NewRequest(method, "https://bidcrease.test"+path, strings.NewReader(payload))
		if payload != "" {
			request.Header.Set("Content-Type", "application/json")
		}
		if key != "" {
			request.Header.Set("Authorization", "Bearer "+key)
		}
		if origin != "" {
			request.Header.Set("Origin", origin)
		}
		w := httptest.NewRecorder()
		handler.ServeHTTP(w, request)
		return w
	}
	cases := []struct {
		input, origin string
		status        int
	}{
		{`{"event":"ipl-2012","strict":true}`, "", http.StatusUnprocessableEntity},
		{`{"diagnostic":true}`, "", http.StatusUnprocessableEntity},
		{`{"event":"ipl-2012","purse":99}`, "", http.StatusBadRequest},
		{`{"event":"ipl-2012"}`, "https://wrong.test", http.StatusForbidden},
		{`{"event":"ipl-2012","padding":"` + strings.Repeat("x", 4200) + `"}`, "", http.StatusBadRequest},
	}
	for _, test := range cases {
		if got := call("POST", "/api/rooms", test.input, "", test.origin); got.Code != test.status {
			t.Fatalf("status %d, expected %d: %s", got.Code, test.status, got.Body)
		}
	}
	resp := call("POST", "/api/rooms", `{"event":"ipl-2012"}`, "", "")
	if resp.Code != http.StatusCreated {
		t.Fatal(resp.Body)
	}
	var c created
	if err := json.NewDecoder(resp.Body).Decode(&c); err != nil {
		t.Fatal(err)
	}
	if len(c.Room.Sources) != 1 || c.Room.Sources[0].ID != "bcci-notice" {
		t.Fatal("study room missed pinned receipts")
	}
	path := "/api/rooms/" + c.Room.ID
	if got := call("GET", path, "", c.Invite, ""); got.Code != http.StatusForbidden {
		t.Fatal("invite used as bearer")
	}
	if got := call("GET", path, "", c.Credential, ""); got.Code != http.StatusOK {
		t.Fatal("host view failed")
	}
	cmd := `{"version":0,"request":"step-start-id","command":{"kind":"start"}}`
	if got := call("POST", path+"/update", cmd, c.Credential, ""); got.Code != http.StatusUnprocessableEntity {
		t.Fatal("study admitted a bidding command", got.Body)
	}
}
