package planner

import (
	"errors"
	"math"
	"slices"

	"github.com/Aneesh495/bidcrease/internal/auction"
)

const Features = 7

type Vector [Features]float64

func Extract(t auction.Team, p auction.Player, price int64, future []auction.Player) Vector {
	roleMissing := 1.0
	foreign := 0
	for _, a := range t.Roster {
		if a.Role == p.Role {
			roleMissing = 0
		}
		if a.Overseas {
			foreign++
		}
	}
	slots := max(t.MaxSquad-len(t.Roster), 1)
	otherRole := 0
	for _, n := range future {
		if n.Role == p.Role {
			otherRole++
		}
	}
	foreignPressure := 0.0
	if p.Overseas {
		foreignPressure = 1 / float64(max(t.MaxOverseas-foreign, 1))
	}
	return Vector{1, float64(p.Signal) / 100, roleMissing,
		min(3, float64(price)/float64(max(t.Purse, 1))*float64(slots)),
		min(3, float64(price)/float64(p.Reserve)-1),
		1 / float64(otherRole+1), foreignPressure}
}

func Probability(weights Vector, x Vector) float64 {
	var z float64
	for i, v := range x {
		z += weights[i] * v
	}
	return 1 / (1 + math.Exp(-z))
}

func Validate(weights Vector) error {
	for _, w := range weights {
		if math.IsNaN(w) || math.IsInf(w, 0) || math.Abs(w) > 100 {
			return errors.New("invalid planner parameter")
		}
	}
	return nil
}

func ExactDecision(t auction.Team, p auction.Player, price int64, future []auction.Player) bool {
	if !t.CanBuy(p, price) {
		return false
	}
	foreign := t.MaxOverseas
	missing := map[string]int{}
	for _, a := range t.Roster {
		if a.Overseas {
			foreign--
		}
	}
	all := make([]Candidate, 0, min(len(future)+1, 12))
	all = append(all, Candidate{ID: p.ID, Cost: price, Utility: 10 + p.Signal, Role: p.Role, Overseas: p.Overseas})
	for _, n := range future {
		if len(all) >= 12 {
			break
		}
		all = append(all, Candidate{ID: n.ID, Cost: n.Reserve, Utility: 10 + n.Signal, Role: n.Role, Overseas: n.Overseas})
	}
	for _, n := range all {
		missing[n.Role] = 25
	}
	for _, a := range t.Roster {
		delete(missing, a.Role)
	}
	slots := t.MaxSquad - len(t.Roster)
	plan, err := Exact(all, Constraints{Budget: t.Purse, Slots: slots, Overseas: min(foreign, slots), MissingRoles: missing})
	return err == nil && slices.Contains(plan.IDs, p.ID)
}
