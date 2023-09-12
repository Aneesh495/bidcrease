package room

import (
	"errors"
	"sync"
	"testing"

	"github.com/Aneesh495/bidcrease/internal/auction"
	"github.com/Aneesh495/bidcrease/internal/catalog"
)

func TestAtomicClaimIdempotentRejoin(t *testing.T) {
	dir := t.TempDir()
	s, err := Open(dir)
	if err != nil {
		t.Fatal(err)
	}
	e := catalog.Event{IdentityVerified: true, Teams: []catalog.Team{{ID: "one", Code: "ONE", Name: "First"}, {ID: "two", Code: "TWO", Name: "Second"}}}
	view, host, invite, err := s.Create(&e, nil)
	if err != nil {
		t.Fatal(err)
	}
	guest, err := s.Authorize(view.ID, invite)
	if err != nil || !s.Authenticated(view.ID, guest) || !s.Authenticated(view.ID, host) {
		t.Fatal("room authorization failed", err)
	}
	if s.Authenticated(view.ID, invite) || s.Authenticated(view.ID, guest[:len(guest)-1]+"!") {
		t.Fatal("accepted an invalid bearer")
	}
	cmd := Update{Claim: "one", Request: "same-request-id"}
	var wg sync.WaitGroup
	wg.Add(2)
	results := make(chan error, 2)
	for _, key := range []string{host, guest} {
		go func() {
			defer wg.Done()
			_, err := s.Update(view.ID, key, true, cmd)
			results <- err
		}()
	}
	wg.Wait()
	close(results)
	n := 0
	for err := range results {
		if err == nil {
			n++
		} else if !errors.Is(err, ErrStale) {
			t.Fatal(err)
		}
	}
	if n != 1 {
		t.Fatalf("got %d accepted claims", n)
	}
	restarted, err := Open(dir)
	if err != nil {
		t.Fatal(err)
	}
	for _, key := range []string{host, guest} {
		if !restarted.Authenticated(view.ID, key) {
			t.Fatal("lost credential")
		}
		v, err := restarted.View(view.ID, key, true)
		if err != nil || v.Version != 1 || v.Pin != view.Pin {
			t.Fatal("lost room", err)
		}
		if v.You == "one" {
			repeated, err := restarted.Update(view.ID, key, true, cmd)
			if err != nil || repeated.Version != 1 {
				t.Fatal("idempotent retry failed", err)
			}
		}
	}
}
func TestHammerRaceAndDurableReplay(t *testing.T) {
	dir := t.TempDir()
	s, err := Open(dir)
	if err != nil {
		t.Fatal(err)
	}
	p := auction.Pack{ID: "demo", Revision: "v1", Scope: "diagnostic",
		Rules:   auction.Rules{Currency: "USD", Bands: []auction.Band{{From: 0, Step: 1}}, MaxSteps: 1, RTM: "none"},
		Teams:   []auction.Team{{ID: "one", Name: "One", Code: "ONE", Purse: 100, MaxSquad: 3}, {ID: "two", Name: "Two", Code: "TWO", Purse: 100, MaxSquad: 3}},
		Players: []auction.Player{{ID: "p", Name: "P", Role: "Batter", Set: "First", Reserve: 50}}}
	view, host, _, err := s.Create(nil, &p)
	if err != nil {
		t.Fatal(err)
	}
	for i, u := range []Update{
		{Request: "claim-request", Claim: "one"}, {Request: "start-request", Command: &auction.Command{Kind: "start"}},
	} {
		u.Version = i
		if _, err = s.Update(view.ID, host, true, u); err != nil {
			t.Fatal(err)
		}
	}
	var wg sync.WaitGroup
	results := make(chan error, 2)
	for _, u := range []Update{
		{Version: 2, Request: "race-bid-request", Command: &auction.Command{Kind: "bid", Team: "one", Steps: 1, Price: 50}},
		{Version: 2, Request: "race-hammer-request", Command: &auction.Command{Kind: "hammer"}},
	} {
		wg.Add(1)
		go func() {
			defer wg.Done()
			_, err := s.Update(view.ID, host, true, u)
			results <- err
		}()
	}
	wg.Wait()
	close(results)
	n := 0
	for err := range results {
		if err == nil {
			n++
		} else if !errors.Is(err, ErrStale) {
			t.Fatal(err)
		}
	}
	if n != 1 {
		t.Fatalf("got %d accepted transitions", n)
	}
	before, err := s.View(view.ID, host, true)
	if err != nil {
		t.Fatal(err)
	}
	s, err = Open(dir)
	if err != nil {
		t.Fatal(err)
	}
	after, err := s.View(view.ID, host, true)
	if err != nil || after.Version != 3 || catalog.Hash(after.State) != catalog.Hash(before.State) {
		t.Fatal("replay diverged", err)
	}
}
