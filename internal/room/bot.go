package room

import (
	"slices"

	"github.com/Aneesh495/bidcrease/internal/auction"
)

func chooseBot(pack auction.Pack, state auction.State, owners map[string]string) *auction.Command {
	player, ok := state.Active(pack)
	if !ok || state.Held {
		return nil
	}
	for _, team := range state.Teams {
		if owners[team.ID] != "" {
			continue
		}
		switch state.Phase {
		case "open":
			if team.ID == state.HighTeam || slices.Contains(state.Passed, team.ID) {
				continue
			}
			next, err := pack.Rules.Price(player.Reserve, state.HighPrice, 1)
			if err == nil && team.CanBuy(player, next) && next <= limit(team, player) {
				return &auction.Command{Kind: "bid", Team: team.ID, Price: next, Steps: 1}
			}
			return &auction.Command{Kind: "pass", Team: team.ID}
		case "rtm", "rtm-final":
			if team.ID != player.RTMTeam {
				continue
			}
			kind := "decline"
			if team.CanBuy(player, state.Offer) && state.Offer <= limit(team, player) {
				kind = "match"
			}
			return &auction.Command{Kind: kind, Team: team.ID}
		case "counter":
			if team.ID == state.HighTeam {
				return &auction.Command{Kind: "stand", Team: team.ID}
			}
		}
	}
	return nil
}

func limit(team auction.Team, player auction.Player) int64 {
	need := true
	for _, member := range team.Roster {
		if member.Role == player.Role {
			need = false
			break
		}
	}
	multiplier := int64(100 + player.Signal)
	if need {
		multiplier += 20
	}
	perSlot := team.Purse / int64(max(team.MaxSquad-len(team.Roster), 1))
	return min(player.Reserve*multiplier/100, max(player.Reserve, perSlot*2))
}
