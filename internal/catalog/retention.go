package catalog

import (
	"errors"
	"math/big"
	"sort"
)

type Retention2014 struct {
	Player    string
	Capped    bool
	LeagueFee int64
}

type RetentionDebit struct {
	Player string
	Amount *big.Rat
}

var ladder2014 = [...]int64{125_000_000, 95_000_000, 75_000_000, 55_000_000, 40_000_000}

// League fees rank capped players only. A tie shares the exact aggregate
// charge for the occupied ranks, even when the share is a fractional rupee.
func RetentionDebits2014(players []Retention2014) ([]RetentionDebit, error) {
	if len(players) > len(ladder2014) {
		return nil, errors.New("too many retentions")
	}
	capped := make([]Retention2014, 0, len(players))
	out := make([]RetentionDebit, 0, len(players))
	seen := make(map[string]bool, len(players))
	for _, player := range players {
		if player.Player == "" || seen[player.Player] || player.LeagueFee < 0 || player.LeagueFee > MaxMoney {
			return nil, errors.New("invalid retention")
		}
		seen[player.Player] = true
		if player.Capped {
			capped = append(capped, player)
		} else {
			out = append(out, RetentionDebit{Player: player.Player, Amount: big.NewRat(40_000_000, 1)})
		}
	}
	sort.SliceStable(capped, func(i, j int) bool { return capped[i].LeagueFee > capped[j].LeagueFee })
	for i := 0; i < len(capped); {
		end, total := i+1, ladder2014[i]
		for end < len(capped) && capped[end].LeagueFee == capped[i].LeagueFee {
			total += ladder2014[end]
			end++
		}
		for _, p := range capped[i:end] {
			out = append(out, RetentionDebit{Player: p.Player, Amount: big.NewRat(total, int64(end-i))})
		}
		i = end
	}
	return out, nil
}
