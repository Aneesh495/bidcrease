package auction

import "testing"

func twoTeam(mode string) Pack {
	r := Rules{Currency: "USD", Bands: []Band{{0, 10}, {100, 25}}, MaxSteps: 2, RTM: mode, MaxRecalls: 1, CanHold: true}
	match, allowance := "red", 1
	if mode == "none" {
		match, allowance = "", 0
	}
	return Pack{ID: "test", Revision: "v1", Scope: "diagnostic", Rules: r,
		Teams:   []Team{{ID: "red", Code: "R", Name: "Red", Purse: 200, MaxSquad: 1, MaxOverseas: 1, RTMLeft: allowance}, {ID: "blue", Code: "B", Name: "Blue", Purse: 300, MaxSquad: 2, MaxOverseas: 0}},
		Players: []Player{{ID: "first", Name: "First", Set: "A", Role: "Batter", Reserve: 90, RTMTeam: match}, {ID: "second", Name: "Second", Set: "B", Role: "Bowler", Reserve: 90, Overseas: true}},
	}
}
func apply(t *testing.T, s *State, p Pack, c Command) {
	t.Helper()
	if err := s.Apply(p, c); err != nil {
		t.Fatalf("%+v: %v", c, err)
	}
}
func TestPriceBoundaries(t *testing.T) {
	r := twoTeam("none").Rules
	for _, test := range []struct {
		current int64
		steps   int
		want    int64
	}{
		{0, 1, 90}, {90, 1, 100}, {90, 2, 125}, {99, 1, 109}, {100, 1, 125}, {0, 2, 0}, {89, 1, 0}, {MaxMoney, 1, 0},
	} {
		got, err := r.Price(90, test.current, test.steps)
		if got != test.want || (err != nil) != (test.want == 0) {
			t.Errorf("%+v: %d %v", test, got, err)
		}
	}
}
func TestMatchingEditions(t *testing.T) {
	for _, mode := range []string{"none", "direct", "response"} {
		t.Run(mode, func(t *testing.T) {
			p := twoTeam(mode)
			if err := p.Validate(); err != nil {
				t.Fatal(err)
			}
			s := New(p)
			apply(t, &s, p, Command{Kind: "start"})
			apply(t, &s, p, Command{Kind: "bid", Team: "blue", Price: 90, Steps: 1})
			apply(t, &s, p, Command{Kind: "hammer"})
			if mode == "none" {
				if s.Current != 1 || s.Teams[1].Purse != 210 {
					t.Fatalf("unexpected sale %+v", s)
				}
				return
			}
			if s.Phase != "rtm" {
				t.Fatal("missing RTM")
			}
			apply(t, &s, p, Command{Kind: "match", Team: "red"})
			if mode == "direct" {
				if s.Teams[0].Purse != 110 || s.Teams[0].RTMLeft != 0 || s.Current != 1 {
					t.Fatal("direct match did not close")
				}
				if s.Apply(p, Command{Kind: "counter", Team: "blue", Price: 100, Steps: 1}) == nil {
					t.Fatal("direct match admitted a response")
				}
				return
			}
			if s.Phase != "counter" {
				t.Fatal("missing response")
			}
			apply(t, &s, p, Command{Kind: "counter", Team: "blue", Price: 100, Steps: 1})
			apply(t, &s, p, Command{Kind: "decline", Team: "red"})
			if s.Teams[1].Purse != 200 || s.Teams[0].RTMLeft != 1 || s.Current != 1 {
				t.Fatal("response fallback was mispriced")
			}
		})
	}
}
func TestCapacitiesHoldAndRecall(t *testing.T) {
	p := twoTeam("none")
	s := New(p)
	apply(t, &s, p, Command{Kind: "start"})
	apply(t, &s, p, Command{Kind: "withdraw"})
	if s.Apply(p, Command{Kind: "bid", Team: "blue", Steps: 1, Price: 90}) == nil {
		t.Fatal("violated overseas limit")
	}
	apply(t, &s, p, Command{Kind: "hold"})
	if s.Apply(p, Command{Kind: "hammer"}) == nil {
		t.Fatal("allowed hammer during hold")
	}
	apply(t, &s, p, Command{Kind: "resume"})
	apply(t, &s, p, Command{Kind: "hammer"})
	apply(t, &s, p, Command{Kind: "recall"})
	apply(t, &s, p, Command{Kind: "bid", Team: "red", Steps: 1, Price: 90})
	apply(t, &s, p, Command{Kind: "hammer"})
	apply(t, &s, p, Command{Kind: "finish"})
	if s.Teams[0].Purse != 110 || len(s.Teams[0].Roster) != 1 || s.Phase != "complete" {
		t.Fatal("inconsistent final state")
	}
}
func BenchmarkPrice(b *testing.B) {
	r := twoTeam("none").Rules
	var price int64
	for b.Loop() {
		price, _ = r.Price(90, 90, 2)
	}
	if price != 125 {
		b.Fatalf("wrong price %d", price)
	}
}
