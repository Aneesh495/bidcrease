package auction

import (
	"errors"
	"fmt"
	"math"
	"regexp"
)

const MaxMoney int64 = 1_000_000_000_000

type Band struct {
	From int64 `json:"from"`
	Step int64 `json:"step"`
}

type Rules struct {
	Currency   string `json:"currency"`
	Bands      []Band `json:"bands"`
	MaxSteps   int    `json:"maxSteps"`
	RTM        string `json:"rtm"`
	MaxRecalls int    `json:"maxRecalls"`
	CanHold    bool   `json:"canHold"`
}

type Team struct {
	ID          string  `json:"id"`
	Name        string  `json:"name"`
	Code        string  `json:"code"`
	Purse       int64   `json:"purse"`
	MaxSquad    int     `json:"maxSquad"`
	MaxOverseas int     `json:"maxOverseas"`
	RTMLeft     int     `json:"rtmLeft"`
	Roster      []Award `json:"roster"`
}

type Player struct {
	ID       string `json:"id"`
	Name     string `json:"name"`
	Role     string `json:"role"`
	Set      string `json:"set"`
	Overseas bool   `json:"overseas"`
	Reserve  int64  `json:"reserve"`
	RTMTeam  string `json:"rtmTeam,omitempty"`
	Signal   int    `json:"signal"`
}

type Award struct {
	Player   string `json:"player"`
	Price    int64  `json:"price"`
	Overseas bool   `json:"overseas"`
	Role     string `json:"role"`
}

type Bidder struct {
	Seed    int64      `json:"seed"`
	Weights [7]float64 `json:"weights"`
	Cutoff  float64    `json:"cutoff"`
}

type Pack struct {
	ID       string   `json:"id"`
	Revision string   `json:"revision"`
	Scope    string   `json:"scope"`
	Rules    Rules    `json:"rules"`
	Teams    []Team   `json:"teams"`
	Players  []Player `json:"players"`
	Bidder   *Bidder  `json:"bidder,omitempty"`
}

var token = regexp.MustCompile(`^[a-z0-9][a-z0-9-]{0,63}$`)

func (r Rules) Validate() error {
	if (r.Currency != "INR" && r.Currency != "USD") || len(r.Bands) == 0 || len(r.Bands) > 64 || r.Bands[0].From != 0 ||
		r.MaxSteps < 1 || r.MaxSteps > 16 || r.MaxRecalls < 0 || r.MaxRecalls > 5 {
		return errors.New("invalid auction rule header")
	}
	if r.RTM != "none" && r.RTM != "direct" && r.RTM != "response" {
		return errors.New("unknown RTM procedure")
	}
	for i, b := range r.Bands {
		if b.From < 0 || b.From > MaxMoney || b.Step <= 0 || b.Step > MaxMoney || (i > 0 && r.Bands[i-1].From >= b.From) {
			return fmt.Errorf("invalid increment band %d", i)
		}
	}
	return nil
}

func (p Pack) Validate() error {
	if p.Scope != "diagnostic" || !token.MatchString(p.ID) || !token.MatchString(p.Revision) || len(p.Teams) < 2 ||
		len(p.Teams) > 20 || len(p.Players) == 0 || len(p.Players) > 1000 {
		return errors.New("invalid pack header or unadmitted historical rules")
	}
	if err := p.Rules.Validate(); err != nil {
		return err
	}
	if p.Bidder != nil {
		if !(p.Bidder.Cutoff > 0 && p.Bidder.Cutoff < 1) {
			return errors.New("invalid bidder cutoff")
		}
		for _, w := range p.Bidder.Weights {
			if math.IsNaN(w) || math.IsInf(w, 0) || math.Abs(w) > 100 {
				return errors.New("invalid bidder model")
			}
		}
	}
	teams, codes, players := map[string]bool{}, map[string]bool{}, map[string]bool{}
	for _, t := range p.Teams {
		if !token.MatchString(t.ID) || t.Name == "" || t.Code == "" || teams[t.ID] || codes[t.Code] ||
			t.Purse < 0 || t.Purse > MaxMoney || t.MaxSquad < 1 || t.MaxSquad > 100 || len(t.Roster) > t.MaxSquad ||
			t.MaxOverseas < 0 || t.MaxOverseas > t.MaxSquad || t.RTMLeft < 0 || t.RTMLeft > 10 || (p.Rules.RTM == "none" && t.RTMLeft != 0) {
			return fmt.Errorf("invalid franchise %q", t.ID)
		}
		teams[t.ID], codes[t.Code] = true, true
		var overseas int
		for _, a := range t.Roster {
			if !token.MatchString(a.Player) || players[a.Player] || a.Price < 0 || a.Price > MaxMoney || a.Role == "" {
				return fmt.Errorf("invalid retained player %q", a.Player)
			}
			players[a.Player] = true
			if a.Overseas {
				overseas++
			}
		}
		if overseas > t.MaxOverseas {
			return fmt.Errorf("overseas limit exceeded by %s", t.ID)
		}
	}
	for _, pl := range p.Players {
		if !token.MatchString(pl.ID) || players[pl.ID] || pl.Name == "" || pl.Role == "" || pl.Set == "" || pl.Reserve < 1 || pl.Reserve > MaxMoney ||
			pl.Signal < 0 || pl.Signal > 100 || (pl.RTMTeam != "" && (!teams[pl.RTMTeam] || p.Rules.RTM == "none")) {
			return fmt.Errorf("invalid pool player %q", pl.ID)
		}
		players[pl.ID] = true
	}
	return nil
}

func (r Rules) Price(reserve, current int64, steps int) (int64, error) {
	if reserve <= 0 || reserve > MaxMoney || current < 0 || current > MaxMoney || steps < 1 || steps > r.MaxSteps {
		return 0, errors.New("invalid price request")
	}
	if current == 0 {
		if steps != 1 {
			return 0, errors.New("opening bid must equal reserve")
		}
		return reserve, nil
	}
	if current < reserve {
		return 0, errors.New("current bid below reserve")
	}
	for range steps {
		var increment int64
		for _, band := range r.Bands {
			if band.From > current {
				break
			}
			increment = band.Step
		}
		if increment <= 0 || increment > MaxMoney-current {
			return 0, errors.New("no legal raise")
		}
		current += increment
	}
	return current, nil
}

func (t Team) CanBuy(p Player, amount int64) bool {
	if amount < p.Reserve || amount > t.Purse || len(t.Roster) >= t.MaxSquad {
		return false
	}
	if !p.Overseas {
		return true
	}
	var count int
	for _, a := range t.Roster {
		if a.Overseas {
			count++
		}
	}
	return count < t.MaxOverseas
}
