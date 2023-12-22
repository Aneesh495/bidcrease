package catalog

import (
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/url"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"time"
)

const Schema = 1
const maxBytes = 8 << 20
const MaxMoney int64 = 1_000_000_000_000

type Source struct {
	ID        string `json:"id"`
	Title     string `json:"title"`
	URL       string `json:"url"`
	Published string `json:"published,omitempty"`
	Observed  string `json:"observed"`
	SHA256    string `json:"sha256,omitempty"`
}

type Ledger struct {
	Reason string `json:"reason"`
	Amount int64  `json:"amount"`
	Source string `json:"source"`
}

type Contract struct {
	Name     string `json:"name"`
	Overseas *bool  `json:"overseas,omitempty"`
	Traded   bool   `json:"traded,omitempty"`
	Capped   *bool  `json:"capped,omitempty"`
	Fee      *int64 `json:"fee,omitempty"`
	Source   string `json:"source"`
}

type Team struct {
	AuctionParticipation    string     `json:"auctionParticipation,omitempty"`
	ParticipationSource     string     `json:"participationSource,omitempty"`
	ID                      string     `json:"id"`
	Name                    string     `json:"name"`
	Code                    string     `json:"code"`
	Aliases                 []string   `json:"aliases,omitempty"`
	Source                  string     `json:"source"`
	Effective               string     `json:"effective,omitempty"`
	Purse                   *int64     `json:"purse,omitempty"`
	RosterSlots             *int       `json:"rosterSlots,omitempty"`
	OverseasSlots           *int       `json:"overseasSlots,omitempty"`
	RTMSlots                *int       `json:"rtmSlots,omitempty"`
	RTMSource               string     `json:"rtmSource,omitempty"`
	RTMExcludesCappedIndian bool       `json:"rtmExcludesCappedIndian,omitempty"`
	Ledger                  []Ledger   `json:"ledger,omitempty"`
	Contracts               []Contract `json:"contracts,omitempty"`
	Released                []Contract `json:"released,omitempty"`
}

type Result struct {
	Player string `json:"player"`
	Team   string `json:"team"`
	Amount int64  `json:"amount"`
	Source string `json:"source"`
}

type ListedPlayer struct {
	ID       string `json:"id"`
	Number   int    `json:"number"`
	Set      string `json:"set,omitempty"`
	Name     string `json:"name"`
	Country  string `json:"country"`
	Role     string `json:"role"`
	Category string `json:"category,omitempty"`
	RTMCode  string `json:"rtmCode,omitempty"`
	Reserve  int64  `json:"reserve"`
	Source   string `json:"source"`
}

type Event struct {
	Shortlist []ListedPlayer `json:"shortlist,omitempty"`

	ID               string   `json:"id"`
	Season           int      `json:"season"`
	Date             string   `json:"date,omitempty"`
	EndDate          string   `json:"endDate,omitempty"`
	Venue            string   `json:"venue,omitempty"`
	Type             string   `json:"auction_type"`
	IsMega           *bool    `json:"is_mega_auction"`
	Classification   string   `json:"classification,omitempty"`
	Status           string   `json:"status"`
	Currency         string   `json:"currency,omitempty"`
	Revision         string   `json:"revision"`
	IdentityVerified bool     `json:"identityVerified"`
	Teams            []Team   `json:"teams"`
	ExpectedSeats    int      `json:"expectedSeats"`
	SourceIDs        []string `json:"sourceIds"`
	Gaps             []string `json:"gaps"`
	Results          []Result `json:"results,omitempty"`
	ResultCoverage   string   `json:"resultCoverage,omitempty"`
	PoolSize         int      `json:"poolSize,omitempty"`
}

type Catalog struct {
	Schema  int      `json:"schema"`
	AsOf    string   `json:"asOf"`
	Events  []Event  `json:"events"`
	Sources []Source `json:"sources"`
}

var idPattern = regexp.MustCompile(`^[a-z0-9][a-z0-9-]{0,63}$`)

func Decode(r io.Reader, dst any) error {
	raw, err := io.ReadAll(io.LimitReader(r, maxBytes+1))
	if err != nil {
		return err
	}
	if len(raw) > maxBytes {
		return errors.New("document exceeds maximum size")
	}
	dec := json.NewDecoder(bytes.NewReader(raw))
	dec.DisallowUnknownFields()
	if err := dec.Decode(dst); err != nil {
		return err
	}
	if err := dec.Decode(new(any)); err != io.EOF {
		return errors.New("document has trailing data")
	}
	return nil
}

func Load(dir string) (*Catalog, error) {
	f, err := os.Open(filepath.Join(dir, "catalog.json"))
	if err != nil {
		return nil, err
	}
	defer f.Close()
	var c Catalog
	if err := Decode(f, &c); err != nil {
		return nil, err
	}
	if err := c.Validate(); err != nil {
		return nil, err
	}
	sort.Slice(c.Events, func(i, j int) bool { return c.Events[i].Season < c.Events[j].Season })
	return &c, nil
}

func date(value string) bool {
	_, err := time.Parse("2006-01-02", value)
	return err == nil
}

func (c Catalog) Validate() error {
	if c.Schema != Schema || !date(c.AsOf) || len(c.Events) == 0 || len(c.Events) > 100 {
		return errors.New("invalid catalog header")
	}
	sources := make(map[string]bool, len(c.Sources))
	for _, s := range c.Sources {
		u, err := url.Parse(s.URL)
		if err != nil || u.Scheme != "https" || u.User != nil || u.Hostname() == "" ||
			!idPattern.MatchString(s.ID) || s.Title == "" || sources[s.ID] || !date(s.Observed) ||
			(s.Published != "" && (!date(s.Published) || s.Published > s.Observed)) {
			return fmt.Errorf("invalid or duplicate source %q", s.ID)
		}
		if s.SHA256 != "" {
			sum, err := hex.DecodeString(s.SHA256)
			if err != nil || len(sum) != sha256.Size {
				return fmt.Errorf("invalid source digest %q", s.ID)
			}
		}
		sources[s.ID] = true
	}
	events := make(map[string]bool, len(c.Events))
	for _, e := range c.Events {
		if events[e.ID] || !idPattern.MatchString(e.ID) {
			return fmt.Errorf("duplicate or invalid event id %q", e.ID)
		}
		if err := e.validate(sources); err != nil {
			return fmt.Errorf("%s: %w", e.ID, err)
		}
		events[e.ID] = true
	}
	return nil
}

func (e Event) validate(sources map[string]bool) error {
	if e.Season < 2008 || e.Season > 2099 || !idPattern.MatchString(e.Revision) ||
		e.ExpectedSeats < 0 || e.ExpectedSeats > 20 || len(e.Teams) != e.ExpectedSeats ||
		(e.Date != "" && !date(e.Date)) || (e.EndDate != "" && (!date(e.EndDate) || e.EndDate < e.Date)) ||
		(e.Currency != "" && e.Currency != "USD" && e.Currency != "INR") {
		return errors.New("invalid event header")
	}
	switch e.Status {
	case "blocked", "scheduled", "unverified", "no-event":
		if len(e.Gaps) == 0 {
			return errors.New("event requires an explanation")
		}
	default:
		return errors.New("catalog revision has no independently admitted strict rule packs")
	}
	switch e.Type {
	case "mega", "mini", "inaugural", "special":
		if e.IsMega == nil || *e.IsMega != (e.Type == "mega") || e.Classification == "" || len(e.SourceIDs) == 0 {
			return errors.New("invalid classification or mega flag")
		}
	case "unverified":
		if e.IsMega != nil {
			return errors.New("unverified type has a definitive mega flag")
		}
	default:
		return errors.New("unknown auction type")
	}
	attached := make(map[string]bool, len(e.SourceIDs))
	for _, id := range e.SourceIDs {
		if !sources[id] || attached[id] {
			return fmt.Errorf("missing or duplicate event source %q", id)
		}
		attached[id] = true
	}
	teams, codes := map[string]bool{}, map[string]bool{}
	for _, t := range e.Teams {
		if !idPattern.MatchString(t.ID) || t.Name == "" || t.Code == "" || teams[t.ID] || codes[t.Code] ||
			(e.IdentityVerified && !attached[t.Source]) || (t.Source != "" && !attached[t.Source]) ||
			(t.Effective != "" && (!date(t.Effective) || (e.Date != "" && t.Effective > e.Date))) {
			return fmt.Errorf("invalid or duplicate franchise %q", t.ID)
		}
		if t.AuctionParticipation != "" && (t.AuctionParticipation != "withdrawn" || !attached[t.ParticipationSource]) {
			return fmt.Errorf("invalid participation status for %q", t.ID)
		}
		if (t.RTMSlots != nil && (*t.RTMSlots < 0 || *t.RTMSlots > 6 || !attached[t.RTMSource])) || (t.RTMExcludesCappedIndian && t.RTMSlots == nil) {
			return fmt.Errorf("invalid sourced RTM allowance in %q", t.ID)
		}
		for _, records := range [][]Contract{t.Contracts, t.Released} {
			for _, contract := range records {
				if contract.Name == "" || !attached[contract.Source] || (contract.Fee != nil && (*contract.Fee < 0 || *contract.Fee > MaxMoney)) {
					return fmt.Errorf("invalid sourced contract in %q", t.ID)
				}
			}
		}
		teams[t.ID], codes[t.Code] = true, true
		if err := e.checkLedger(t, attached); err != nil {
			return fmt.Errorf("%s: %w", t.Code, err)
		}
	}
	lots := make(map[string]bool, len(e.Shortlist))
	serials := make(map[int]bool, len(e.Shortlist))
	for i, p := range e.Shortlist {
		if !idPattern.MatchString(p.ID) || lots[p.ID] || serials[p.Number] || p.Number < 1 || p.Number > len(e.Shortlist) || p.Name == "" || p.Country == "" ||
			p.Role == "" || (p.RTMCode != "" && !codes[p.RTMCode]) || p.Reserve <= 0 || p.Reserve > MaxMoney || !attached[p.Source] {
			return fmt.Errorf("invalid published shortlist row %d", i+1)
		}
		lots[p.ID], serials[p.Number] = true, true
	}
	if len(e.Shortlist) > 0 && (len(e.Shortlist) != e.PoolSize || e.Currency == "") {
		return errors.New("published pool mismatch")
	}
	for _, result := range e.Results {
		if !teams[result.Team] || result.Player == "" || result.Amount <= 0 || result.Amount > MaxMoney || !attached[result.Source] || e.Currency == "" {
			return fmt.Errorf("invalid sale for %q", result.Player)
		}
	}
	return nil
}

func (e Event) checkLedger(t Team, attached map[string]bool) error {
	if t.RosterSlots != nil && (*t.RosterSlots < 0 || *t.RosterSlots > 100) {
		return errors.New("invalid roster slots")
	}
	if t.OverseasSlots != nil && (*t.OverseasSlots < 0 || *t.OverseasSlots > 100 || (t.RosterSlots != nil && *t.OverseasSlots > *t.RosterSlots)) {
		return errors.New("invalid overseas slots")
	}
	if t.Purse == nil {
		if len(t.Ledger) > 0 {
			return errors.New("ledger has no ending purse")
		}
		return nil
	}
	if e.Currency == "" || *t.Purse < 0 || *t.Purse > MaxMoney || len(t.Ledger) == 0 || len(t.Ledger) > 100 {
		return errors.New("invalid sourced purse")
	}
	var total int64
	for _, l := range t.Ledger {
		if l.Reason == "" || l.Amount < -MaxMoney || l.Amount > MaxMoney || !attached[l.Source] {
			return errors.New("invalid ledger line")
		}
		total += l.Amount
	}
	if total != *t.Purse {
		return errors.New("ledger differs from published balance")
	}
	return nil
}

func (c Catalog) Event(id string) (Event, bool) {
	for _, e := range c.Events {
		if e.ID == id {
			return e, true
		}
	}
	return Event{}, false
}

func Hash(v any) string {
	b, err := json.Marshal(v)
	if err != nil {
		panic(err)
	}
	sum := sha256.Sum256(b)
	return hex.EncodeToString(sum[:])
}
