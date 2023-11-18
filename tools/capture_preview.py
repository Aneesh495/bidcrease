"""Prepare public diagnostic/browser evidence with all room credentials removed."""
from argparse import ArgumentParser
import copy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from verify import audit, controls, digest, read, replay, state_hash, write


def journal_for(folder, room_id):
    lookup = list(folder.glob(f"rooms-*/{room_id}.json"))
    if len(lookup)!=1:
        raise ValueError(f"expected one journal for {room_id}")
    return lookup[0]


def anonymize(journal):
    aliases = {journal["hostHash"]:"host", "bot":"bot"}
    for entry in journal.get("entries",[]):
        key=entry["actor"]
        if key not in aliases:
            aliases[key]=f"manager-{len(aliases)-1}"
        entry["actor"]=aliases[key]
    journal["hostHash"]="host"
    del journal["inviteHash"]
    return journal


def semantic_replay(journal):
    variants=[]
    cmd_only=[i for i,e in enumerate(journal["entries"]) if "command" in e]
    bid=next(i for i in cmd_only if journal["entries"][i]["command"]["kind"]=="bid")
    for name,fn,reason in (
        ("guessed increment",lambda cmd:cmd.update(price=cmd["price"]+1),"illegal bid price"),
        ("illegal RTM",lambda cmd:cmd.update(kind="match"),"illegal RTM actor or phase"),
    ):
        changed=copy.deepcopy(journal)
        fn(changed["entries"][bid]["command"])
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"room.json"
            write(path,changed)
            manifest={"room.json":digest(path)}
            manifest_path=path.with_name("manifest.json")
            write(manifest_path,manifest)
            if read(manifest_path)["room.json"]!=digest(path):
                raise ValueError("fault injection manifest differs")
            cmd=[sys.executable,str(Path(__file__).with_name("verify.py")),"replay",str(path)]
            proc=subprocess.run(cmd,text=True,capture_output=True)
            if proc.returncode!=1 or reason not in proc.stderr:
                raise ValueError(f"unexpected replay control result {name}: {proc.stderr}")
            variants.append(dict(case=name,exit=proc.returncode,sha256=manifest["room.json"],error=proc.stderr.strip()))
    return variants


def capture(browser,arena,out):
    out.mkdir(parents=True,exist_ok=False)
    verified=audit(Path("data/catalog.json"))
    observations=read(browser/"browser-observations.json")
    if [r["year"] for r in observations if r["kind"]=="edition_render"] != list(range(2008,2028)):
        raise ValueError("browser coverage differs")
    evidence=[]
    control=[]
    for observation in observations:
        if "roomID" not in observation:
            continue
        raw=anonymize(read(journal_for(browser,observation["roomID"])))
        if observation["kind"]=="study_room":
            year=observation["year"]
            edition=next(e for e in verified if e["season"]==year)
            if raw["pin"]!=state_hash(raw["event"]):
                raise ValueError("study snapshot hash differs")
            expected={e["id"]:e["code"] for e in edition["teams"]}
            if not set(expected)=={t["id"] for t in raw["event"]["teams"]} or len(expected)!=observation["seats"]:
                raise ValueError("study seats differ from archived franchise set")
            claims={expected[e["claim"]]:e["actor"] for e in raw["entries"]}
            if claims!={observation["first"]:"host",observation["second"]:"manager-1"}:
                raise ValueError("study claims differ from browser observations")
            name=f"study-{year}.json"
            write(out/name,raw)
            evidence.append(dict(edition=year,room=name,pin=raw["pin"],claims=claims))
        else:
            path=out/"diagnostic-room.json"
            write(path,raw)
            result=replay(path)
            if result["awards"]<=0:
                raise ValueError("diagnostic browser run awarded zero players")
            evidence.append(dict(room=path.name,pin=raw["pin"],**result))
            control=semantic_replay(raw)
    if len(evidence)!=4:
        raise ValueError("browser evidence did not complete all four room runs")
    for file in ("archive-desktop.png","archive-mobile.png","study-2012.png","diagnostic-final.png","browser-observations.json","server.log"):
        shutil.copy2(browser/file,out/file)
    for file in ("diagnostic-groups.jsonl","diagnostic-arena.jsonl","diagnostic-models.json"):
        shutil.copy2(arena/file,out/file)
    cmd=[sys.executable,"tools/verify_arena.py",str(arena)]
    raw_scores=subprocess.check_output(cmd,text=True)
    (out/"arena-summary.json").write_text(raw_scores)
    control.extend(controls(Path("data/catalog.json")))
    write(out/"replay-summary.json",evidence)
    write(out/"semantic-controls.json",control)
    commit=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()
    write(out/"source.json",dict(commit=commit,catalog=digest(Path("data/catalog.json"))))
    write(out/"manifest.json",{p.name:digest(p) for p in sorted(out.iterdir())})
    print("Captured browser and diagnostic evidence from",commit)


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("browser",type=Path)
    parser.add_argument("arena",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    capture(args.browser,args.arena,args.output)
