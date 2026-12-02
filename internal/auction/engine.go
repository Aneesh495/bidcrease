package auction

import (
	"errors"
	"fmt"
	"slices"
)

type Command struct {
	Kind  string `json:"kind"`
	Team  string `json:"team,omitempty"`
	Steps int    `json:"steps,omitempty"`
	Price int64  `json:"price,omitempty"`
}

type Action struct {
	Kind   string `json:"kind"`
	Player string `json:"player"`
	Team   string `json:"team,omitempty"`
	Price  int64  `json:"price,omitempty"`
}

type State struct {
	Phase     string      `json:"phase"`
	Held      bool        `json:"held"`
	Teams     []Team      `json:"teams"`
	Pending   []int       `json:"pending"`
	Current   int         `json:"current"`
	HighTeam  string      `json:"highTeam,omitempty"`
	HighPrice int64       `json:"highPrice,omitempty"`
	Offer     int64       `json:"offer,omitempty"`
	Passed    []string    `json:"passed"`
	Recalls   map[int]int `json:"recalls"`
	Unsold    []int       `json:"unsold"`
	History   []Action    `json:"history"`
}

func New(p Pack) State {
	s := State{Phase: "lobby", Current: -1, Teams: slices.Clone(p.Teams), Pending: make([]int, len(p.Players)), Recalls: map[int]int{}}
	for i := range s.Teams {
		s.Teams[i].Roster = slices.Clone(s.Teams[i].Roster)
	}
	for i := range p.Players {
		s.Pending[i] = i
	}
	return s
}

func (s State) Active(p Pack) (Player, bool) {
	if s.Current < 0 || s.Current >= len(p.Players) {
		return Player{}, false
	}
	return p.Players[s.Current], true
}

func (s *State) team(id string) *Team {
	for i := range s.Teams {
		if s.Teams[i].ID == id {
			return &s.Teams[i]
		}
	}
	return nil
}

func (s *State) nominate(p Pack) {
	if len(s.Pending) == 0 {
		s.Phase = "review"
		return
	}
	s.Current, s.Pending = s.Pending[0], s.Pending[1:]
	s.Phase = "open"
	s.log("call", p.Players[s.Current], "", 0)
}

func (s *State) log(kind string, pl Player, team string, price int64) {
	s.History = append(s.History, Action{Kind: kind, Player: pl.ID, Team: team, Price: price})
}

func (s *State) close(p Pack, kind string, pl Player, team string, amount int64) error {
	if kind == "sale" {
		winner := s.team(team)
		if winner == nil || !winner.CanBuy(pl, amount) {
			return errors.New("award is ineligible")
		}
		winner.Purse -= amount
		winner.Roster = append(winner.Roster, Award{Player: pl.ID, Price: amount, Overseas: pl.Overseas, Role: pl.Role})
	}
	if kind == "unsold" {
		s.Unsold = append(s.Unsold, s.Current)
	}
	s.log(kind, pl, team, amount)
	s.Current, s.HighPrice, s.HighTeam, s.Offer, s.Passed = -1, 0, "", 0, nil
	s.nominate(p)
	return nil
}

func (s *State) Apply(p Pack, c Command) error {
	if c.Kind != "bid" && c.Kind != "counter" && (c.Steps != 0 || c.Price != 0) {
		return errors.New("unexpected price fields")
	}
	pl, active := s.Active(p)
	switch c.Kind {
	case "hold", "resume":
		if !p.Rules.CanHold || !active || s.Held == (c.Kind == "hold") || c.Team != "" {
			return errors.New("hold transition unavailable")
		}
		s.Held = c.Kind == "hold"
		s.log(c.Kind, pl, "", 0)
		return nil
	}
	if s.Held {
		return errors.New("auction is held")
	}
	switch c.Kind {
	case "start":
		if s.Phase != "lobby" || c.Team != "" {
			return errors.New("auction already started")
		}
		s.nominate(p)
	case "bid":
		t := s.team(c.Team)
		if s.Phase != "open" || t == nil || s.HighTeam == c.Team || slices.Contains(s.Passed, c.Team) {
			return errors.New("franchise cannot bid")
		}
		next, err := p.Rules.Price(pl.Reserve, s.HighPrice, c.Steps)
		if err != nil || next != c.Price || !t.CanBuy(pl, next) {
			return errors.New("illegal price, purse or capacity")
		}
		s.HighTeam, s.HighPrice = c.Team, next
		s.log("bid", pl, c.Team, next)
	case "pass":
		if s.Phase != "open" || s.team(c.Team) == nil || s.HighTeam == c.Team || slices.Contains(s.Passed, c.Team) {
			return errors.New("franchise cannot pass")
		}
		s.Passed = append(s.Passed, c.Team)
		s.log("pass", pl, c.Team, 0)
	case "hammer":
		if s.Phase != "open" || c.Team != "" {
			return errors.New("hammer unavailable")
		}
		if s.HighTeam == "" {
			return s.close(p, "unsold", pl, "", 0)
		}
		eligible := s.team(pl.RTMTeam)
		if p.Rules.RTM != "none" && eligible != nil && eligible.ID != s.HighTeam && eligible.RTMLeft > 0 && eligible.CanBuy(pl, s.HighPrice) {
			s.Phase = "rtm"
			s.Offer = s.HighPrice
			s.log("rtm-offer", pl, eligible.ID, s.Offer)
			return nil
		}
		return s.close(p, "sale", pl, s.HighTeam, s.HighPrice)
	case "withdraw":
		if s.Phase != "open" || s.HighTeam != "" || c.Team != "" {
			return errors.New("withdrawal unavailable after a bid")
		}
		return s.close(p, "withdraw", pl, "", 0)
	case "match", "decline", "counter", "stand":
		return s.rightToMatch(p, pl, c)
	case "recall":
		if s.Phase != "review" || c.Team != "" {
			return errors.New("recall unavailable")
		}
		for i, index := range s.Unsold {
			if s.Recalls[index] >= p.Rules.MaxRecalls {
				continue
			}
			s.Recalls[index]++
			s.Unsold = append(s.Unsold[:i], s.Unsold[i+1:]...)
			s.Pending = append(s.Pending, index)
			s.log("recall", p.Players[index], "", 0)
			s.nominate(p)
			return nil
		}
		return errors.New("no recallable players")
	case "finish":
		if s.Phase != "review" || c.Team != "" {
			return errors.New("auction pool is not complete")
		}
		s.Phase = "complete"
	default:
		return fmt.Errorf("unknown command %q", c.Kind)
	}
	return nil
}

func (s *State) rightToMatch(p Pack, pl Player, c Command) error {
	switch c.Kind {
	case "decline":
		if (s.Phase != "rtm" && s.Phase != "rtm-final") || c.Team != pl.RTMTeam {
			return errors.New("no matching decision for this franchise")
		}
		s.log("decline", pl, c.Team, s.Offer)
		return s.close(p, "sale", pl, s.HighTeam, s.Offer)
	case "counter", "stand":
		if s.Phase != "counter" || p.Rules.RTM != "response" || c.Team != s.HighTeam {
			return errors.New("no winner response is open")
		}
		if c.Kind == "counter" {
			next, err := p.Rules.Price(pl.Reserve, s.HighPrice, c.Steps)
			if err != nil || next != c.Price || !s.team(c.Team).CanBuy(pl, next) {
				return errors.New("illegal winner response")
			}
			s.Offer = next
		}
		s.Phase = "rtm-final"
		s.log(c.Kind, pl, c.Team, s.Offer)
		return nil
	case "match":
		if (s.Phase != "rtm" && s.Phase != "rtm-final") || c.Team == "" || c.Team != pl.RTMTeam {
			return errors.New("no matching decision for this franchise")
		}
		t := s.team(c.Team)
		if t == nil || t.RTMLeft <= 0 || !t.CanBuy(pl, s.Offer) {
			return errors.New("insufficient matching capacity")
		}
		if p.Rules.RTM == "response" && s.Phase == "rtm" {
			s.Phase = "counter"
			s.log("match-intent", pl, c.Team, s.Offer)
			return nil
		}
		t.RTMLeft--
		s.log("match", pl, c.Team, s.Offer)
		return s.close(p, "sale", pl, c.Team, s.Offer)
	default:
		return errors.New("unknown matching command")
	}
}
