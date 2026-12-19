"""Score frozen diagnostic auction records with an independent implementation."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import statistics
import sys


def need(value, message):
    if not value:
        raise ValueError(message)


def records(path, limit):
    need(path.stat().st_size < 16 * 1024 * 1024, f"oversized raw file {path}")
    with path.open() as reader:
        for index, line in enumerate(reader):
            need(index < limit, f"too many records in {path}")
            yield json.loads(line)


def tally(out):
    groups={r["group"]:r for r in records(out/"diagnostic-groups.jsonl",400)}
    need(set(groups)==set(range(30000,30400)),"wrong frozen holdout groups")
    methods={"heuristic","exact","learned-31","learned-47","learned-89"}
    paired=defaultdict(dict)
    for result in records(out/"diagnostic-arena.jsonl",2000):
        group,method=result["group"],result["method"]
        need(group in groups and method in methods and method not in paired[group],"unmatched or duplicate evaluation")
        source=groups[group]
        pack=source["pack"]
        players={p["id"]:p for p in pack["players"]}
        start={t["id"]:t for t in pack["teams"]}
        used=set()
        score=None
        for team in result["finalTeams"]:
            entry=start.pop(team["id"])
            roster=team["roster"] or []
            purse=entry["purse"]
            roles=set()
            points=foreign=0
            for bought in roster:
                p=players[bought["player"]]
                need(p["id"] not in used and p["reserve"]<=bought["price"],"duplicate player or below reserve")
                need(bought["role"]==p["role"] and bought["overseas"]==p["overseas"],"player attributes differ")
                foreign+=p["overseas"]
                purse-=bought["price"]
                points+=source["revealedScoring"][p["id"]]
                roles.add(p["role"])
                used.add(p["id"])
            need(0<=purse==team["purse"] and len(roster)<=entry["maxSquad"] and foreign<=entry["maxOverseas"],
                 "final purchase violates purse or roster constraints")
            if team["id"]==result["seat"]:
                need(purse==result["purse"],"claimed result purse differs")
                score=points+15*len(roles)
        need(not start and score==result["utility"],"stored utility differs from independent outcome")
        need(result["complete"] and 0<result["commands"]<=200 and len(used)==result["sold"] and
             len(players)-len(used)==result["unsold"],"completed auction counts differ")
        paired[group][method]=score
    need(set(paired)==set(groups) and all(set(p)==methods for p in paired.values()),"incomplete matched campaign")
    report={}
    for method in sorted(methods):
        diff=[p[method]-p["heuristic"] for p in paired.values()]
        report[method]=dict(pairs=len(diff),mean_delta=statistics.mean(diff),wins=sum(d>0 for d in diff),
                            losses=sum(d<0 for d in diff),ties=sum(d==0 for d in diff))
    return report


if __name__=="__main__":
    if len(sys.argv)!=2 or sys.argv[1] in ("-h","--help"):
        print("usage: verify_arena.py DIAGNOSTICS_DIR",file=sys.stderr)
        sys.exit(0 if len(sys.argv)==2 else 2)
    try:
        print(json.dumps(tally(Path(sys.argv[1])),indent=2))
    except (ValueError,OSError,KeyError,IndexError,TypeError) as exc:
        print(f"FAIL: {exc}",file=sys.stderr)
        sys.exit(1)
