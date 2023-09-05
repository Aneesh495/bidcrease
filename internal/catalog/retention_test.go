package catalog

import (
	"math/big"
	"testing"
)

func Test2014RankAndAverage(t *testing.T) {
	got, err := RetentionDebits2014([]Retention2014{
		{Player: "last", Capped: true, LeagueFee: 200},
		{Player: "first-a", Capped: true, LeagueFee: 300},
		{Player: "uncapped", LeagueFee: 800},
		{Player: "first-b", Capped: true, LeagueFee: 300},
	})
	if err != nil {
		t.Fatal(err)
	}
	want := map[string]int64{"first-a": 110_000_000, "first-b": 110_000_000, "last": 75_000_000, "uncapped": 40_000_000}
	for _, debit := range got {
		if debit.Amount.Cmp(big.NewRat(want[debit.Player], 1)) != 0 {
			t.Fatalf("%s: %v", debit.Player, debit.Amount)
		}
	}
}
