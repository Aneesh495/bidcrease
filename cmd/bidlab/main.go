package main

import (
	"bufio"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"math"
	"math/rand"
	"os"
	"path/filepath"
	"slices"

	"github.com/Aneesh495/bidcrease/internal/auction"
	"github.com/Aneesh495/bidcrease/internal/planner"
)

type example struct {
	X planner.Vector
	Y float64
}
type Model struct {
	Seed       int64          `json:"seed"`
	Weights    planner.Vector `json:"weights"`
	Initial    planner.Vector `json:"initial"`
	Cutoff     float64        `json:"cutoff"`
	Validation float64        `json:"validation"`
	Loss       []float64      `json:"loss"`
}
type Result struct {
	Group    int64          `json:"group"`
	Method   string         `json:"method"`
	Seat     string         `json:"seat"`
	Commands int            `json:"commands"`
	Sold     int            `json:"sold"`
	Unsold   int            `json:"unsold"`
	Utility  int            `json:"utility"`
	Purse    int64          `json:"purse"`
	Complete bool           `json:"complete"`
	Final    []auction.Team `json:"finalTeams,omitempty"`
	Error    string         `json:"error,omitempty"`
}

func scenario(seed int64) (auction.Pack, map[string]int) {
	rng := rand.New(rand.NewSource(seed))
	p := auction.Pack{ID: "diagnostic-arena", Revision: "v1", Scope: "diagnostic",
		Rules: auction.Rules{Currency: "USD", Bands: []auction.Band{{From: 0, Step: 2}, {From: 20, Step: 4}}, MaxSteps: 1, RTM: "none"}}
	for _, id := range []string{"alpha", "bravo", "charlie"} {
		p.Teams = append(p.Teams, auction.Team{ID: id, Code: id, Name: id, Purse: int64(45 + rng.Intn(15)), MaxSquad: 3, MaxOverseas: 1})
	}
	truth := map[string]int{}
	for n := range 8 {
		role := []string{"batter", "bowler", "keeper"}[rng.Intn(3)]
		latent := 12 + rng.Intn(89)
		signal := min(100, max(0, latent+rng.Intn(31)-15))
		id := fmt.Sprintf("lot-%d", n)
		p.Players = append(p.Players, auction.Player{ID: id, Name: id, Set: "synthetic", Role: role,
			Overseas: rng.Intn(4) == 0, Reserve: int64(6 + rng.Intn(13)), Signal: signal})
		truth[id] = latent
	}
	return p, truth
}

func examples(start int64, groups int) []example {
	out := make([]example, 0, groups*8)
	for seed := start; seed < start+int64(groups); seed++ {
		pack, _ := scenario(seed)
		rng := rand.New(rand.NewSource(seed + 500000))
		for i, p := range pack.Players {
			t := pack.Teams[i%3]
			if i > 0 && rng.Intn(2) == 1 {
				old := pack.Players[rng.Intn(i)]
				t.Roster = []auction.Award{{Player: old.ID, Price: old.Reserve, Role: old.Role, Overseas: old.Overseas}}
				t.Purse -= old.Reserve
			}
			price := p.Reserve + int64(rng.Intn(17))
			if !t.CanBuy(p, price) {
				continue
			}
			future := pack.Players[i+1:]
			y := 0.0
			if planner.ExactDecision(t, p, price, future) {
				y = 1
			}
			out = append(out, example{X: planner.Extract(t, p, price, future), Y: y})
		}
	}
	return out
}

func train(seed int64, samples, validation []example) Model {
	rng := rand.New(rand.NewSource(seed))
	model := Model{Seed: seed}
	for i := range model.Weights {
		model.Weights[i] = (rng.Float64() - 0.5) * 0.1
	}
	model.Initial = model.Weights
	for range 45 {
		var gradient planner.Vector
		var loss float64
		for _, sample := range samples {
			p := planner.Probability(model.Weights, sample.X)
			for i := range gradient {
				gradient[i] += (p - sample.Y) * sample.X[i]
			}
			clip := max(1e-12, min(1-1e-12, p))
			loss -= sample.Y*math.Log(clip) + (1-sample.Y)*math.Log1p(-clip)
		}
		model.Loss = append(model.Loss, loss/float64(len(samples)))
		for i := range model.Weights {
			model.Weights[i] -= 0.30 * gradient[i] / float64(len(samples))
		}
	}
	for _, cutoff := range []float64{0.35, 0.50, 0.65} {
		var correct int
		for _, x := range validation {
			if (planner.Probability(model.Weights, x.X) >= cutoff) == (x.Y == 1) {
				correct++
			}
		}
		accuracy := float64(correct) / float64(len(validation))
		if accuracy > model.Validation {
			model.Cutoff, model.Validation = cutoff, accuracy
		}
	}
	return model
}

func want(method string, model *Model, t auction.Team, p auction.Player, price int64, future []auction.Player) bool {
	if !t.CanBuy(p, price) {
		return false
	}
	if method == "exact" {
		return planner.ExactDecision(t, p, price, future)
	}
	if model != nil {
		return planner.Probability(model.Weights, planner.Extract(t, p, price, future)) >= model.Cutoff
	}
	limit := p.Reserve + int64(p.Signal)/14
	perSlot := t.Purse / int64(max(t.MaxSquad-len(t.Roster), 1))
	return price <= limit && price <= 2*perSlot
}

func execute(seed int64, method string, model *Model) Result {
	pack, truth := scenario(seed)
	const maxCommands = 200
	focus := int((seed - 30000) % 3)
	result := Result{Group: seed, Method: method, Seat: pack.Teams[focus].ID}
	state := auction.New(pack)
	apply := func(cmd auction.Command) bool {
		result.Commands++
		if result.Commands > maxCommands {
			result.Error = "command budget exhausted"
			return false
		}
		if err := state.Apply(pack, cmd); err != nil {
			result.Error = err.Error()
			return false
		}
		return true
	}
	if !apply(auction.Command{Kind: "start"}) {
		return result
	}
	for state.Phase == "open" {
		p, _ := state.Active(pack)
		future := pack.Players[state.Current+1:]
		next, err := pack.Rules.Price(p.Reserve, state.HighPrice, 1)
		bid := false
		if err == nil {
			for i := range state.Teams {
				j := (i + state.Current) % len(state.Teams)
				t := state.Teams[j]
				if t.ID == state.HighTeam || slices.Contains(state.Passed, t.ID) {
					continue
				}
				policy := "heuristic"
				var weights *Model
				if j == focus {
					policy, weights = method, model
				}
				if want(policy, weights, t, p, next, future) {
					if !apply(auction.Command{Kind: "bid", Team: t.ID, Price: next, Steps: 1}) {
						return result
					}
					bid = true
					break
				}
				if !apply(auction.Command{Kind: "pass", Team: t.ID}) {
					return result
				}
			}
		}
		if !bid && !apply(auction.Command{Kind: "hammer"}) {
			return result
		}
	}
	if !apply(auction.Command{Kind: "finish"}) {
		return result
	}
	seen := map[string]bool{}
	for _, t := range state.Teams {
		if t.Purse < 0 || len(t.Roster) > t.MaxSquad {
			result.Error = "invalid final team"
			return result
		}
		count := 0
		for _, a := range t.Roster {
			if seen[a.Player] {
				result.Error = "duplicate final player"
				return result
			}
			seen[a.Player] = true
			if a.Overseas {
				count++
			}
			result.Sold++
		}
		if count > t.MaxOverseas {
			result.Error = "overseas limit"
			return result
		}
	}
	t := state.Teams[focus]
	roles := map[string]bool{}
	for _, a := range t.Roster {
		result.Utility += truth[a.Player]
		roles[a.Role] = true
	}
	result.Utility += 15 * len(roles)
	result.Purse = t.Purse
	result.Unsold = len(pack.Players) - result.Sold
	result.Complete = state.Phase == "complete"
	result.Final = state.Teams
	return result
}

func writeModels(path string, models []Model) error {
	tmp, err := os.CreateTemp(filepath.Dir(path), "model-pending-")
	if err != nil {
		return err
	}
	defer os.Remove(tmp.Name())
	enc := json.NewEncoder(tmp)
	enc.SetIndent("", "  ")
	err = enc.Encode(models)
	if err == nil {
		err = tmp.Sync()
	}
	closeErr := tmp.Close()
	if err != nil {
		return err
	}
	if closeErr != nil {
		return closeErr
	}
	return os.Rename(tmp.Name(), path)
}

func run(mode, output string) error {
	if err := os.MkdirAll(output, 0700); err != nil {
		return err
	}
	var f, groups *os.File
	if mode != "train" {
		path := filepath.Join(output, "diagnostic-arena.jsonl")
		var err error
		f, err = os.OpenFile(path, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
		if err != nil {
			return err
		}
		defer f.Close()
		groups, err = os.OpenFile(filepath.Join(output, "diagnostic-groups.jsonl"), os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
		if err != nil {
			return errors.Join(err, f.Close(), os.Remove(path))
		}
		defer groups.Close()
	}
	samples, validation := examples(10000, 256), examples(20000, 64)
	if len(samples) == 0 || len(validation) == 0 {
		return errors.New("empty training or validation split")
	}
	var models []Model
	for _, seed := range []int64{31, 47, 89} {
		m := train(seed, samples, validation)
		if m.Initial == m.Weights || len(m.Loss) != 45 || planner.Validate(m.Weights) != nil {
			return errors.New("training did not converge to finite changed parameters")
		}
		models = append(models, m)
	}
	modelPath := filepath.Join(output, "diagnostic-models.json")
	if err := writeModels(modelPath, models); err != nil {
		return err
	}
	if mode == "train" {
		fmt.Printf("trained %d diagnostic models on %d rows; %d validation rows\n", len(models), len(samples), len(validation))
		return nil
	}
	groupWriter := json.NewEncoder(groups)
	w := bufio.NewWriter(f)
	enc := json.NewEncoder(w)
	total, failed := 0, 0
	diff := map[string]int{}
	for seed := int64(30000); seed < 30400; seed++ {
		pack, truth := scenario(seed)
		if err := groupWriter.Encode(struct {
			Group int64          `json:"group"`
			Pack  auction.Pack   `json:"pack"`
			Truth map[string]int `json:"revealedScoring"`
		}{seed, pack, truth}); err != nil {
			return err
		}
		baseline := execute(seed, "heuristic", nil)
		rows := []Result{baseline, execute(seed, "exact", nil)}
		for i := range models {
			rows = append(rows, execute(seed, fmt.Sprintf("learned-%d", models[i].Seed), &models[i]))
		}
		for _, row := range rows {
			total++
			if !row.Complete {
				failed++
			}
			diff[row.Method] += row.Utility - baseline.Utility
			if err := enc.Encode(row); err != nil {
				return err
			}
		}
	}
	if err := w.Flush(); err != nil {
		return err
	}
	if err := groups.Sync(); err != nil {
		return err
	}
	if err := f.Sync(); err != nil {
		return err
	}
	fmt.Printf("%d diagnostic auctions, %d incomplete, paired utility sums %+v\n", total, failed, diff)
	if failed > 0 {
		return errors.New("diagnostic arena contains failures")
	}
	return nil
}

func main() {
	mode := flag.String("mode", "train", "train or arena")
	out := flag.String("output", ".build/diagnostics", "artifact directory")
	flag.Parse()
	if flag.NArg() != 0 {
		fmt.Fprintf(os.Stderr, "unexpected positional argument %q\n", flag.Arg(0))
		os.Exit(2)
	}
	if *mode != "train" && *mode != "arena" {
		fmt.Fprintln(os.Stderr, "unknown laboratory mode")
		os.Exit(2)
	}
	if err := run(*mode, *out); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
