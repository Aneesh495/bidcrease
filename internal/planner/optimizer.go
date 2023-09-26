package planner

import (
	"errors"
	"sort"
)

type Candidate struct {
	ID       string
	Cost     int64
	Utility  int
	Role     string
	Overseas bool
}

type Constraints struct {
	Budget       int64
	Slots        int
	Overseas     int
	MissingRoles map[string]int
}

type Plan struct {
	IDs     []string
	Cost    int64
	Utility int
}

// Exact searches small decision windows. A role bonus is collected once for
// the first player in that role. Ties favor cheaper and then lexicographic plans.
func Exact(input []Candidate, rules Constraints) (Plan, error) {
	if len(input) > 16 || rules.Budget < 0 || rules.Budget > 1_000_000_000_000 ||
		rules.Slots < 0 || rules.Slots > 100 || rules.Overseas < 0 || rules.Overseas > rules.Slots {
		return Plan{}, errors.New("optimizer window or constraints outside supported limits")
	}
	candidates := append([]Candidate(nil), input...)
	sort.Slice(candidates, func(i, j int) bool { return candidates[i].ID < candidates[j].ID })
	for i, c := range candidates {
		if c.ID == "" || c.Cost < 0 || c.Cost > 1_000_000_000_000 || c.Utility < 0 ||
			c.Utility > 1_000_000 || (i > 0 && candidates[i-1].ID == c.ID) {
			return Plan{}, errors.New("invalid optimizer candidate")
		}
	}
	for role, bonus := range rules.MissingRoles {
		if role == "" || bonus < 0 || bonus > 1_000_000 {
			return Plan{}, errors.New("invalid role bonus")
		}
	}
	ids := make([]string, 0, min(rules.Slots, len(input)))
	used := make(map[string]int)
	best := Plan{}
	var visit func(int, int, int64, int)
	visit = func(index, foreign int, cost int64, utility int) {
		if better(ids, cost, utility, best) {
			best = Plan{IDs: append([]string(nil), ids...), Cost: cost, Utility: utility}
		}
		if len(ids) == rules.Slots {
			return
		}
		for i := index; i < len(candidates); i++ {
			c := candidates[i]
			nextForeign := foreign
			if c.Overseas {
				nextForeign++
			}
			if c.Cost > rules.Budget-cost || nextForeign > rules.Overseas {
				continue
			}
			score := utility + c.Utility
			if used[c.Role] == 0 {
				score += rules.MissingRoles[c.Role]
			}
			ids = append(ids, c.ID)
			used[c.Role]++
			visit(i+1, nextForeign, cost+c.Cost, score)
			used[c.Role]--
			ids = ids[:len(ids)-1]
		}
	}
	visit(0, 0, 0, 0)
	return best, nil
}

func better(ids []string, cost int64, utility int, best Plan) bool {
	if utility != best.Utility {
		return utility > best.Utility
	}
	if cost != best.Cost {
		return cost < best.Cost
	}
	for i, id := range ids {
		if i == len(best.IDs) {
			return false
		}
		if id != best.IDs[i] {
			return id < best.IDs[i]
		}
	}
	return len(ids) < len(best.IDs)
}
