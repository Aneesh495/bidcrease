package planner

import "testing"

func TestExactRosterAvoidsGreedyTrap(t *testing.T) {
	result, err := Exact([]Candidate{
		{ID: "spend", Cost: 9, Utility: 15, Role: "bat"},
		{ID: "keep", Cost: 5, Utility: 9, Role: "keep", Overseas: true},
		{ID: "bowler", Cost: 5, Utility: 10, Role: "bowl"},
		{ID: "foreign", Cost: 5, Utility: 11, Role: "bat", Overseas: true},
	}, Constraints{Budget: 10, Slots: 2, Overseas: 1, MissingRoles: map[string]int{"keep": 8}})
	if err != nil || result.Cost != 10 || result.Utility != 27 || len(result.IDs) != 2 || result.IDs[0] != "bowler" || result.IDs[1] != "keep" {
		t.Fatalf("unexpected exact plan %+v: %v", result, err)
	}
}
