package room

import (
	"bytes"
	"crypto/hmac"
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"strings"
	"sync"

	"github.com/Aneesh495/bidcrease/internal/auction"
	"github.com/Aneesh495/bidcrease/internal/catalog"
)

var (
	ErrMissing    = errors.New("room missing")
	ErrForbidden  = errors.New("room credential required")
	ErrStale      = errors.New("room changed; refresh and retry")
	ErrClaimed    = errors.New("franchise is already claimed")
	ErrLimit      = errors.New("room capacity reached")
	ErrIncomplete = errors.New("strict historical auction is unavailable")
	roomID        = regexp.MustCompile(`^[a-f0-9]{12}$`)
	requestID     = regexp.MustCompile(`^[A-Za-z0-9-]{12,64}$`)
)

const maxRooms = 128
const maxEntries = 8000

type Entry struct {
	Number  int              `json:"number"`
	Request string           `json:"request"`
	Actor   string           `json:"actor"`
	Claim   string           `json:"claim,omitempty"`
	Command *auction.Command `json:"command,omitempty"`
}

type diskRoom struct {
	Schema     int              `json:"schema"`
	ID         string           `json:"id"`
	HostHash   string           `json:"hostHash"`
	InviteHash string           `json:"inviteHash"`
	Pin        string           `json:"pin"`
	Event      *catalog.Event   `json:"event,omitempty"`
	Sources    []catalog.Source `json:"sources,omitempty"`
	Pack       *auction.Pack    `json:"pack,omitempty"`
	Entries    []Entry          `json:"entries"`
}

type liveRoom struct {
	mu     sync.Mutex
	disk   diskRoom
	state  *auction.State
	owners map[string]string
}

type Seat struct {
	ID   string `json:"id"`
	Name string `json:"name"`
	Code string `json:"code"`
	Role string `json:"role"`
}
type View struct {
	ID        string           `json:"id"`
	Version   int              `json:"version"`
	Pin       string           `json:"pin"`
	Event     *catalog.Event   `json:"event,omitempty"`
	Sources   []catalog.Source `json:"sources,omitempty"`
	Currency  string           `json:"currency,omitempty"`
	Seats     []Seat           `json:"seats"`
	State     *auction.State   `json:"state,omitempty"`
	Player    *auction.Player  `json:"player,omitempty"`
	NextPrice int64            `json:"nextPrice,omitempty"`
	RTM       string           `json:"rtm,omitempty"`
	You       string           `json:"you,omitempty"`
	Host      bool             `json:"host"`
	CanClaim  bool             `json:"canClaim"`
}

type Update struct {
	Version int              `json:"version"`
	Request string           `json:"request"`
	Claim   string           `json:"claim,omitempty"`
	Command *auction.Command `json:"command,omitempty"`
}

type Store struct {
	mu    sync.RWMutex
	dir   string
	rooms map[string]*liveRoom
}

func Open(dir string) (*Store, error) {
	if err := os.MkdirAll(dir, 0700); err != nil {
		return nil, err
	}
	files, err := os.ReadDir(dir)
	if err != nil {
		return nil, err
	}
	s := &Store{dir: dir, rooms: map[string]*liveRoom{}}
	for _, file := range files {
		id := file.Name()
		if filepath.Ext(id) != ".json" || !roomID.MatchString(id[:len(id)-5]) {
			continue
		}
		if !file.Type().IsRegular() || len(s.rooms) >= maxRooms {
			return nil, errors.New("invalid room store capacity")
		}
		f, err := os.Open(filepath.Join(dir, id))
		if err != nil {
			return nil, err
		}
		var d diskRoom
		err = catalog.Decode(f, &d)
		f.Close()
		if err != nil {
			return nil, fmt.Errorf("read room %s: %w", id, err)
		}
		if d.ID+".json" != id {
			return nil, errors.New("room id differs from file name")
		}
		r, err := restore(d)
		if err != nil {
			return nil, fmt.Errorf("restore room %s: %w", id, err)
		}
		s.rooms[d.ID] = r
	}
	return s, nil
}

func secret(length int) (string, error) {
	buf := make([]byte, length)
	if _, err := rand.Read(buf); err != nil {
		return "", err
	}
	return hex.EncodeToString(buf), nil
}

func digest(value string) string {
	sum := sha256.Sum256([]byte(value))
	return hex.EncodeToString(sum[:])
}

func (s *Store) Create(event *catalog.Event, pack *auction.Pack, sources []catalog.Source) (View, string, string, error) {
	id, err := secret(6)
	if err != nil {
		return View{}, "", "", err
	}
	host, err := secret(24)
	if err != nil {
		return View{}, "", "", err
	}
	invite, err := secret(24)
	if err != nil {
		return View{}, "", "", err
	}
	draft := diskRoom{Schema: 1, ID: id, HostHash: digest(host), InviteHash: digest(invite), Event: event, Pack: pack, Sources: sources}
	if event != nil {
		draft.Schema = 2
	}
	// Detach the pinned record and its nested values from the caller's catalog.
	raw, err := json.Marshal(draft)
	if err != nil {
		return View{}, "", "", err
	}
	var d diskRoom
	if err := catalog.Decode(bytes.NewReader(raw), &d); err != nil {
		return View{}, "", "", err
	}
	d.Pin = d.sourcePin()
	r, err := restore(d)
	if err != nil {
		return View{}, "", "", err
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	if len(s.rooms) >= maxRooms || s.rooms[id] != nil {
		return View{}, "", "", ErrLimit
	}
	if err := s.write(d); err != nil {
		return View{}, "", "", err
	}
	s.rooms[id] = r
	return r.view(d.HostHash, true), host, invite, nil
}

func (d diskRoom) sourcePin() string {
	if d.Schema == 2 {
		return catalog.Hash(struct {
			Event   *catalog.Event   `json:"event"`
			Sources []catalog.Source `json:"sources"`
		}{Event: d.Event, Sources: d.Sources})
	}
	if d.Event != nil {
		return catalog.Hash(*d.Event)
	}
	if d.Pack != nil {
		return catalog.Hash(*d.Pack)
	}
	return ""
}

func validDigest(s string) bool {
	b, err := hex.DecodeString(s)
	return err == nil && len(b) == sha256.Size
}

func (d diskRoom) validSources() bool {
	if d.Schema == 1 {
		return len(d.Sources) == 0
	}
	if d.Schema != 2 || d.Event == nil || len(d.Sources) == 0 || len(d.Sources) != len(d.Event.SourceIDs) {
		return false
	}
	for i, source := range d.Sources {
		if source.ID != d.Event.SourceIDs[i] {
			return false
		}
	}
	return true
}

func restore(d diskRoom) (*liveRoom, error) {
	if !d.validSources() || !roomID.MatchString(d.ID) || !validDigest(d.HostHash) || !validDigest(d.InviteHash) ||
		(d.Event == nil) == (d.Pack == nil) || d.Pin != d.sourcePin() || len(d.Entries) > maxEntries {
		return nil, errors.New("invalid room header or snapshot hash")
	}
	r := &liveRoom{disk: d, owners: map[string]string{}}
	if d.Pack != nil {
		if err := d.Pack.Validate(); err != nil {
			return nil, err
		}
		state := auction.New(*d.Pack)
		r.state = &state
	} else if !d.Event.IdentityVerified || len(d.Event.Teams) == 0 {
		return nil, ErrIncomplete
	}
	applied := make(map[string]bool, len(d.Entries))
	for i, entry := range d.Entries {
		key := entry.Actor + ":" + entry.Request
		if entry.Number != i+1 || !requestID.MatchString(entry.Request) || applied[key] ||
			(!validDigest(entry.Actor) && entry.Actor != "bot") {
			return nil, errors.New("invalid journal ordering or actor")
		}
		if err := r.apply(entry); err != nil {
			if i == len(d.Entries)-1 {
				return nil, err
			}
			return nil, fmt.Errorf("journal entry %d: %w", entry.Number, err)
		}
		applied[key] = true
	}
	return r, nil
}

func (s *Store) write(d diskRoom) error {
	raw, err := json.Marshal(d)
	if err != nil {
		return err
	}
	if len(raw) > 8<<20 {
		return ErrLimit
	}
	f, err := os.CreateTemp(s.dir, ".pending-*")
	if err != nil {
		return err
	}
	defer os.Remove(f.Name())
	if _, err = f.Write(raw); err == nil {
		err = f.Sync()
	}
	closeErr := f.Close()
	if err != nil {
		return err
	}
	if closeErr != nil {
		return closeErr
	}
	if err = os.Rename(f.Name(), filepath.Join(s.dir, d.ID+".json")); err != nil {
		return err
	}
	if dir, dirErr := os.Open(s.dir); dirErr == nil {
		_ = dir.Sync()
		_ = dir.Close()
	}
	return nil
}

func (s *Store) find(id string) (*liveRoom, error) {
	s.mu.RLock()
	defer s.mu.RUnlock()
	r := s.rooms[id]
	if r == nil {
		return nil, ErrMissing
	}
	return r, nil
}

func joinSignature(d diskRoom, raw string) string {
	mac := hmac.New(sha256.New, []byte(d.InviteHash))
	mac.Write([]byte(d.ID + ":" + raw))
	return hex.EncodeToString(mac.Sum(nil))
}

func (s *Store) Authorize(id, invite string) (string, error) {
	r, err := s.find(id)
	if err != nil {
		return "", err
	}
	r.mu.Lock()
	defer r.mu.Unlock()
	if !hmac.Equal([]byte(digest(invite)), []byte(r.disk.InviteHash)) {
		return "", ErrForbidden
	}
	raw, err := secret(24)
	if err != nil {
		return "", err
	}
	return raw + "." + joinSignature(r.disk, raw), nil
}

func (s *Store) Authenticated(id, credential string) bool {
	if len(credential) != 48 && len(credential) != 113 {
		return false
	}
	r, err := s.find(id)
	if err != nil {
		return false
	}
	r.mu.Lock()
	defer r.mu.Unlock()
	if hmac.Equal([]byte(digest(credential)), []byte(r.disk.HostHash)) {
		return true
	}
	raw, signature, ok := strings.Cut(credential, ".")
	return ok && len(raw) == 48 && hmac.Equal([]byte(signature), []byte(joinSignature(r.disk, raw)))
}

func (s *Store) View(id, actor string, invited bool) (View, error) {
	r, err := s.find(id)
	if err != nil {
		return View{}, err
	}
	r.mu.Lock()
	defer r.mu.Unlock()
	return r.view(digest(actor), invited), nil
}

func (r *liveRoom) seats() []Seat {
	var out []Seat
	if r.disk.Event != nil {
		for _, t := range r.disk.Event.Teams {
			role := ""
			if t.AuctionParticipation == "withdrawn" {
				role = "Withdrawn"
			}
			out = append(out, Seat{ID: t.ID, Name: t.Name, Code: t.Code, Role: role})
		}
	} else {
		for _, t := range r.disk.Pack.Teams {
			out = append(out, Seat{ID: t.ID, Name: t.Name, Code: t.Code})
		}
	}
	for i, seat := range out {
		if seat.Role != "" {
			continue
		}
		out[i].Role = "Bot"
		if r.owners[seat.ID] != "" {
			out[i].Role = "Human"
		}
	}
	return out
}

func (r *liveRoom) view(actor string, invited bool) View {
	v := View{ID: r.disk.ID, Version: len(r.disk.Entries), Pin: r.disk.Pin, Event: r.disk.Event, Sources: r.disk.Sources, Seats: r.seats(), Host: actor == r.disk.HostHash, CanClaim: invited, State: r.state}
	for _, seat := range v.Seats {
		if r.owners[seat.ID] == actor {
			v.You = seat.ID
		}
	}
	if pack := r.disk.Pack; pack != nil {
		v.Currency, v.RTM = pack.Rules.Currency, pack.Rules.RTM
		if p, ok := r.state.Active(*pack); ok {
			v.Player = &p
			if r.state.Phase == "open" {
				v.NextPrice, _ = pack.Rules.Price(p.Reserve, r.state.HighPrice, 1)
			}
			if r.state.Phase == "counter" {
				v.NextPrice, _ = pack.Rules.Price(p.Reserve, r.state.HighPrice, 1)
			}
		}
	}
	return v
}

func (r *liveRoom) apply(e Entry) error {
	if (e.Claim == "") == (e.Command == nil) {
		return errors.New("choose one room action")
	}
	if e.Claim != "" {
		if e.Actor == "bot" || (r.state != nil && r.state.Phase != "lobby") {
			return ErrForbidden
		}
		for _, owner := range r.owners {
			if owner == e.Actor {
				return errors.New("this manager already claimed a franchise")
			}
		}
		for _, seat := range r.seats() {
			if seat.ID != e.Claim {
				continue
			}
			if seat.Role == "Withdrawn" {
				return errors.New("franchise withdrew from this auction")
			}
			if r.owners[e.Claim] != "" {
				return ErrClaimed
			}
			r.owners[e.Claim] = e.Actor
			return nil
		}
		return errors.New("franchise is outside this event")
	}
	if r.state == nil {
		return ErrIncomplete
	}
	c := *e.Command
	if c.Team == "" {
		if e.Actor != r.disk.HostHash {
			return ErrForbidden
		}
	} else if owner := r.owners[c.Team]; (e.Actor == "bot" && owner != "") || (e.Actor != "bot" && owner != e.Actor) {
		return ErrForbidden
	}
	return r.state.Apply(*r.disk.Pack, c)
}

func (s *Store) Update(id, actor string, invited bool, update Update) (View, error) {
	if !invited {
		return View{}, ErrForbidden
	}
	return s.accept(id, digest(actor), update)
}

func (s *Store) accept(id, actor string, u Update) (View, error) {
	if !requestID.MatchString(u.Request) {
		return View{}, errors.New("invalid request id")
	}
	r, err := s.find(id)
	if err != nil {
		return View{}, err
	}
	r.mu.Lock()
	defer r.mu.Unlock()
	for _, entry := range r.disk.Entries {
		if entry.Actor != actor || entry.Request != u.Request {
			continue
		}
		if entry.Claim != u.Claim || (entry.Command == nil) != (u.Command == nil) ||
			(entry.Command != nil && *entry.Command != *u.Command) {
			return View{}, errors.New("request id already used for another command")
		}
		return r.view(actor, true), nil
	}
	if len(r.disk.Entries) != u.Version {
		return View{}, ErrStale
	}
	if len(r.disk.Entries) >= maxEntries {
		return View{}, ErrLimit
	}
	d := r.disk
	d.Entries = append(append([]Entry(nil), d.Entries...), Entry{Number: u.Version + 1, Request: u.Request, Actor: actor, Claim: u.Claim, Command: u.Command})
	replayed, err := restore(d)
	if err != nil {
		return View{}, err
	}
	if err = s.write(d); err != nil {
		return View{}, err
	}
	r.disk.Entries, r.state, r.owners = d.Entries, replayed.state, replayed.owners
	return r.view(actor, true), nil
}

func (s *Store) StepBots(id string) error {
	r, err := s.find(id)
	if err != nil {
		return err
	}
	r.mu.Lock()
	version := len(r.disk.Entries)
	var command *auction.Command
	if r.state != nil {
		command = chooseBot(*r.disk.Pack, *r.state, r.owners)
	}
	r.mu.Unlock()
	if command == nil {
		return nil
	}
	_, err = s.accept(id, "bot", Update{Version: version, Request: fmt.Sprintf("bot-step-%06d", version), Command: command})
	return err
}

func (s *Store) RoomIDs() []string {
	s.mu.RLock()
	defer s.mu.RUnlock()
	out := make([]string, 0, len(s.rooms))
	for id := range s.rooms {
		out = append(out, id)
	}
	return out
}
