"""Independently audit historical facts and re-execute accepted diagnostic room commands."""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlparse
import copy
import datetime
import json
import os
import platform
import re
import subprocess
import sys
import tempfile
import zipfile
import time
import shutil
import stat


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    limit = 8 << 20
    initial = path.lstat()
    require(stat.S_ISREG(initial.st_mode), f"nonregular document {path}")
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        opened = os.fstat(stream.fileno())
        require(stat.S_ISREG(opened.st_mode) and (opened.st_dev, opened.st_ino) ==
                (initial.st_dev, initial.st_ino), f"document changed {path}")
        require(opened.st_size <= limit, f"oversized document {path}")
        data = stream.read(limit + 1)
    require(len(data) == opened.st_size and len(data) <= limit, f"document size changed {path}")

    def unique(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, f"duplicate JSON key {key}")
            result[key] = value
        return result

    def invalid(token):
        raise ValueError(f"nonfinite JSON constant {token}")

    return json.loads(data.decode("utf-8"), object_pairs_hook=unique, parse_constant=invalid)


def write(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


# Recorded totals from the event round-up and the IPL season overview narratives.
SALES = {
    2012: (25, 10_995_000, "Ravindra Jadeja", "chennai", 2_000_000),
    2021: (57, 1_453_000_000, "Christopher Morris", "rajasthan", 162_500_000),
    2022: (204, 5_517_000_000, "Ishan Kishan", "mumbai", 152_500_000),
    2023: (80, 1_670_000_000, "Sam Curran", "punjab", 185_000_000),
    2024: (72, 2_304_500_000, "Mitchell Starc", "kolkata", 247_500_000),
    2025: (182, 6_391_500_000, "Rishabh Pant", "lucknow", 270_000_000),
    2026: (77, 2_154_500_000, "Cameron Green", "kolkata", 252_000_000),
}
TEAMS_2012 = {
    "CSK": "Chennai Super Kings", "DC": "Deccan Chargers", "DD": "Delhi Daredevils",
    "KKR": "Kolkata Knight Riders", "KXIP": "Kings XI Punjab", "MI": "Mumbai Indians",
    "PWI": "Pune Warriors India", "RCB": "Royal Challengers Bangalore", "RR": "Rajasthan Royals",
}
PURSE_ANCHORS = {
    2013: {"CSK": 3_131_087, "DD": 1_415_978, "KKR": 2_183_696, "KXIP": 6_872_826,
           "MI": 2_341_739, "PWI": 3_304_130, "RCB": 2_526_522, "RR": 7_701_304, "SRH": 7_003_696},
    2018: {"CSK": 470_000_000, "DD": 470_000_000, "KKR": 590_000_000, "KXIP": 675_000_000,
           "MI": 470_000_000, "RCB": 490_000_000, "RR": 675_000_000, "SRH": 590_000_000},
    2019: {"CSK": 84_000_000, "DC": 255_000_000, "KKR": 152_000_000, "KXIP": 362_000_000,
           "MI": 111_500_000, "RCB": 181_500_000, "RR": 209_500_000, "SRH": 97_000_000},
    2014: {"CSK": 210_000_000, "DD": 600_000_000, "KXIP": 435_000_000, "KKR": 380_000_000,
           "MI": 210_000_000, "RCB": 305_000_000, "RR": 225_000_000, "SRH": 380_000_000},
    2021: {"CSK": 199_000_000, "DC": 134_000_000, "KKR": 107_500_000, "MI": 153_500_000,
           "PBKS": 532_000_000, "RR": 378_500_000, "RCB": 354_000_000, "SRH": 107_500_000},
    2022: {"CSK": 480_000_000, "DC": 475_000_000, "GT": 520_000_000, "KKR": 480_000_000,
           "LSG": 590_000_000, "MI": 480_000_000, "PBKS": 720_000_000, "RCB": 570_000_000,
           "RR": 620_000_000, "SRH": 680_000_000},
    2025: {"CSK": 550_000_000, "DC": 730_000_000, "GT": 690_000_000, "KKR": 510_000_000,
           "LSG": 690_000_000, "MI": 450_000_000, "PBKS": 1_105_000_000, "RCB": 830_000_000,
           "RR": 410_000_000, "SRH": 450_000_000},
    2026: {"CSK": 434_000_000, "DC": 218_000_000, "GT": 129_000_000, "KKR": 643_000_000,
           "LSG": 229_500_000, "MI": 27_500_000, "PBKS": 115_000_000, "RCB": 164_000_000,
           "RR": 160_500_000, "SRH": 255_000_000},
}


def audit(path):
    data = read(path)
    events = data["events"]
    sources = {s["id"]:s for s in data["sources"]}
    require(data["schema"] == 1 and len(sources) == len(data["sources"]), "archive schema or source collision")
    require([e["season"] for e in events] == list(range(2008, 2028)), "registry coverage differs from 2008-2027")
    for s in sources.values():
        u = urlparse(s["url"])
        require(u.scheme == "https" and u.netloc and not u.username, "invalid provenance URL")
        require("sha256" not in s or re.fullmatch("[a-f0-9]{64}",s["sha256"]), "invalid source digest")
    for e in events:
        year = e["season"]
        refs = set(e["sourceIds"])
        teams = {t["code"]: t for t in e["teams"]}
        codes = set(teams)
        ids = {t["id"] for t in teams.values()}
        expected = 10 if year == 2011 or year >= 2022 else 9 if 2012 <= year <= 2013 else 8
        require(len(e["teams"]) == len(codes) == len(ids) == e["expectedSeats"] == expected, f"{year} incorrect franchise count")
        require(refs <= sources.keys(), f"{year} missing source")
        require(e["status"] in ("blocked","scheduled","unverified","no-event") and e["gaps"], f"{year} unsupported readiness")
        if year in (2011,2014,2018,2022,2025):
            require(e["auction_type"] == "mega" and e["is_mega_auction"] is True, f"{year} incorrect mega flag")
        if e["auction_type"] == "unverified":
            require(e["is_mega_auction"] is None, f"{year} uncertain type misrepresented")
        else:
            require(e["is_mega_auction"] is (e["auction_type"] == "mega"), f"{year} invalid type flag")
        if year == 2008:
            require(e["auction_type"] == "inaugural", "incorrect inaugural classification")
        if year == 2012:
            require({t["code"]:t["name"] for t in e["teams"]} == TEAMS_2012, "2012 franchise identities differ")
            require(teams["PWI"]["purse"] == 1_600_000 and teams["PWI"]["auctionParticipation"] == "withdrawn", "2012 Pune withdrawal or allocation missing")
            require(all(t["purse"]==2_000_000 for code,t in teams.items() if code!="PWI"), "2012 general purse differs")
        if year in (2011,2013,2016,2017,2018):
            club_sets={
                2011:{"chennai","deccan","delhi","kolkata","kochi","mumbai","pune-warriors","punjab","rajasthan","bengaluru"},
                2013:{"chennai","delhi","kolkata","mumbai","pune-warriors","punjab","rajasthan","bengaluru","sunrisers"},
                2016:{"delhi","gujarat-lions","kolkata","mumbai","punjab","rising-pune","bengaluru","sunrisers"},
                2017:{"delhi","gujarat-lions","kolkata","mumbai","punjab","rising-pune","bengaluru","sunrisers"},
                2018:{"chennai","delhi","kolkata","mumbai","punjab","rajasthan","bengaluru","sunrisers"},
            }
            require(ids==club_sets[year],f"{year} franchise membership differs from the published roster")
        if year==2015:
            require(sum(len(t["contracts"]) for t in teams.values())==128 and
                    sum(len(t["released"]) for t in teams.values())==54,
                    "2015 retained and released lists differ from published rows")
        if year==2016:
            require(sum(len(t["contracts"]) for t in teams.values())==100 and
                    sum(p["overseas"] for t in teams.values() for p in t["contracts"])==36,
                    "2016 snapshot squad totals differ")
            require(teams["RPS"]["purse"]==teams["GL"]["purse"]==270_000_000,
                    "2016 Pune or Rajkot balance differs")
        if year in (2020,2021,2022):
            require(codes == ({"CSK","DC","KKR","MI","RR","RCB","SRH"} |
                ({"KXIP"} if year==2020 else {"PBKS"}) | ({"GT","LSG"} if year==2022 else set())), f"{year} franchise universe differs")
        if year == 2021:
            edit=teams["PBKS"]
            require(edit["id"] == "punjab" and edit["name"]=="Punjab Kings" and edit["effective"]=="2021-02-17" and
                edit["source"]=="2021-rename" and "KXIP" in edit["aliases"], "2021 Punjab name drift")
        if year in (2024,2025):
            require(teams["RCB"]["name"] == "Royal Challengers "+("Bangalore" if year==2024 else "Bengaluru"),
                "Royal Challengers event-time name drift")
        if year==2025:
            require((e["date"],e["endDate"])==("2024-11-24","2024-11-25"),"2025 dates differ from media notice")
        if year==2027:
            require(e["status"]=="scheduled" and not e.get("results"),"scheduled auction has results")
            mumbai=teams["MI"]
            require(mumbai["purse"]==302_500_000 and mumbai["ledger"][1]["source"]=="2027-register",
                    "2027 Mumbai purse differs from the November 25 notice")
        if year in (2014,2018,2025):
            require(all("rtmSlots" in t and t["rtmSource"] in refs for t in teams.values()),f"{year} missing published RTM")
        if year==2014:
            require(teams["CSK"]["rtmSlots"]==1 and teams["CSK"]["rtmExcludesCappedIndian"] is True,
                    "2014 Chennai RTM restriction differs from footnote")
        if year==2018:
            pant=next(p for p in teams["DD"]["contracts"] if p["name"]=="Rishabh Pant")
            require(pant["fee"]==80_000_000 and any(l["reason"]=="Rishabh Pant retention debit" and l["amount"]==-150_000_000
                for l in teams["DD"]["ledger"]), "2018 Pant fee and deduction were conflated")
        pool_anchors={
            2012:(144,"James Anderson",300_000),2014:(517,"Mahela Jayawardena",20_000_000),
            2017:(351,"Faiz Fazal",3_000_000),2018:(578,"Ravichandran Ashwin",20_000_000),
            2019:(351,"Martin Guptill",10_000_000),2020:(332,"Aaron Finch",10_000_000),
            2021:(292,"Aaron Finch",10_000_000),2022:(590,"R. Ashwin",20_000_000),
            2023:(405,"Mayank Agarwal",10_000_000),
            2024:(333,"Harry Brook",20_000_000),2025:(577,"Jos Buttler",20_000_000),
            2026:(369,"Devon Conway",20_000_000),2027:(282,"Bevon Jacobs",20_000_000),
        }
        if year in pool_anchors:
            count,name,reserve=pool_anchors[year]
            rows=e.get("shortlist",[])
            require(len(rows)==count and rows[0]["name"]==name and rows[0]["reserve"]==reserve,
                    f"{year} published shortlist differs")
            require({r["number"] for r in rows}==set(range(1,count+1)) and
                    all(r["source"] in refs and r["reserve"]>0 for r in rows),
                    f"{year} invalid shortlist serial or provenance")
        if year==2027:
            sets = "BA1 AL1 WK1 FA1 SP1 UBA1 UAL1 UWK1 UFA1 USP1 AL2 FA2 UBA2 UAL2 UWK2 UFA2 USP2 AL3 FA3 UBA3 UAL3 UWK3 UFA3 USP3 AL4 FA4 UBA4 UAL4 UFA4 FA5 UBA5 UAL5 UFA5 UBA6 UAL6 UFA6 UAL7 UAL8 UAL9".split()
            require(e.get("poolSize")==282 and [r["number"] for r in rows]==list(range(1,283)) and
                    all(r["source"]=="2027-pool-cdn" for r in rows), "2027 published serial order or source differs")
            require([r["set"] for i,r in enumerate(rows) if i==0 or rows[i-1]["set"]!=r["set"]]==sets,
                    "2027 published set order differs")
            require([(rows[i-1]["set"],rows[i-1]["name"]) for i in (28,92)]==
                    [("SP1","Allah Mohammad Ghazanfar"),("UBA2","Balasubramaniam Sachin")],
                    "2027 first names touching the set column were lost")
            require(Counter(r["reserve"] for r in rows)=={
                3_000_000:196, 4_000_000:4, 5_000_000:6, 7_500_000:26,
                10_000_000:16, 12_500_000:2, 15_000_000:7, 20_000_000:25,
            }, "2027 reserve-price distribution differs")
            require(sum(r["country"]=="India" for r in rows)==208 and
                    Counter(r["category"] for r in rows)=={"Capped":76,"Uncapped":204,"Associate":2} and
                    [(r["number"],r["name"]) for r in rows if r["category"]=="Associate"]==
                    [(104,"Andries Gous"),(267,"Amshi de Silva")], "2027 published player classifications differ")
        if year==2025:
            require([r["number"] for r in rows[32:36]]==[33,575,34,35],"2025 physical shortlist order was lost")
            require(rows[2]["name"]=="Rishabh Pant" and rows[2]["rtmCode"]=="DC","2025 published Pant RTM source differs")
        if year==2020:
            require(sum(len(t["contracts"]) for t in teams.values())==127 and
                    sum(p["overseas"] for t in teams.values() for p in t["contracts"])==35,
                    "2020 November squad totals differ")
            for t in teams.values():
                require(sum(p["fee"] for p in t["contracts"])+t["purse"]==850_000_000 and
                        len(t["contracts"])+t["rosterSlots"]==25,
                        f"2020 {t['code']} fee or slot reconciliation differs")
        if year==2021:
            require(len(teams["CSK"]["contracts"])==18 and teams["CSK"]["rosterSlots"]==6,
                    "2021 January contracts and February slots were conflated")
        if year in PURSE_ANCHORS:
            require({code: t["purse"] for code,t in teams.items()} == PURSE_ANCHORS[year], f"{year} published purse differs")
        for team in e["teams"]:
            if "purse" in team:
                require(sum(line["amount"] for line in team["ledger"])==team["purse"],f"{year} {team['code']} ledger fails reconciliation")
                require(all(line["source"] in refs for line in team["ledger"]),f"{year} ledger lacks provenance")
            if e["identityVerified"]:
                require(team["source"] in refs, f"{year} missing identity evidence")
        if year in SALES:
            count,total,name,franchise,price = SALES[year]
            sales=e.get("results",[])
            require(len(sales)==count and sum(r["amount"] for r in sales)==total, f"{year} published sales count or total differs")
            require(any(r["player"]==name and r["team"]==franchise and r["amount"]==price for r in sales),
                    f"{year} anchor sale differs")
            require(all(r["team"] in ids and r["amount"]>0 and r["source"] in refs for r in sales),f"{year} sale contains unknown franchise, price or source")
    return events


def state_hash(value):
    compact = json.dumps(value,ensure_ascii=False,separators=(",",":"))
    for char in ("<",">","&","\u2028","\u2029"):
        compact = compact.replace(char,f"\\u{ord(char):04x}")
    return sha256(compact.encode()).hexdigest()


def archive_event(value):
    """Match omitted zero values in the Go serialization of a public record."""
    if isinstance(value,dict):
        return {k:archive_event(v) for k,v in value.items() if v not in ("",[])}
    if isinstance(value,list):
        return [archive_event(item) for item in value]
    return value


def study_journal(raw, trusted):
    event=raw["event"]
    receipts=raw.get("sources",[])
    schema=raw["schema"]
    require(schema in (1,2),"unsupported study journal version")
    if schema==1:
        require(not receipts,"legacy study journal has unexpected source receipts")
        material=event
    else:
        expected=[next(s for s in trusted["sources"] if s["id"]==source_id) for source_id in event["sourceIds"]]
        require(receipts and receipts==expected,"pinned study receipts differ from the trusted catalog")
        material={"event":event,"sources":receipts}
    require(raw["pin"]==state_hash(material),"study snapshot hash differs")
    canonical=next((e for e in trusted["events"] if e["id"]==event["id"] and e["revision"]==event["revision"]),None)
    require(canonical is not None and archive_event(canonical)==archive_event(event),
            "study event differs from the trusted catalog revision")
    eligible={t["id"]:t["code"] for t in event["teams"] if t.get("auctionParticipation")!="withdrawn"}
    claims={}
    actors=set()
    for number,entry in enumerate(raw.get("entries",[]),1):
        actor,team=entry["actor"],entry.get("claim")
        require(entry["number"]==number and "command" not in entry and actor!="bot" and actor not in actors,
                "study journal must contain ordered human claims")
        require(team in eligible and eligible[team] not in claims,"study claim is duplicate or ineligible")
        claims[eligible[team]]=actor
        actors.add(actor)
    return {"edition":event["season"],"pin":raw["pin"],"claims":claims}


class IndependentRoom:
    def __init__(self, journal):
        self.pack=journal["pack"]
        require(self.pack["scope"]=="diagnostic", "historical rules have no admission record")
        require(journal["pin"]==state_hash(self.pack), "pin differs from diagnostic pack bytes")
        self.rules=self.pack["rules"]
        self.teams={t["id"]:copy.deepcopy(t) for t in self.pack["teams"]}
        self.pending=list(self.pack["players"])
        self.unsold=[]
        self.recalls=Counter()
        self.owners={}
        self.actions=[]
        self.phase="lobby"
        self.held=False
        self.p=None
        self.high=None
        self.amount=0
        self.offer=0
        self.passed=set()
        self.host=journal["hostHash"]
        self.requests=set()

    def call(self):
        self.p=self.pending.pop(0) if self.pending else None
        self.phase="open" if self.p else "review"
        if self.p:
            self.log("call")

    def log(self, kind, team=None, price=0):
        self.actions.append((kind,self.p["id"],team,price))

    def eligible(self, team, price):
        t=self.teams[team]
        roster=t.get("roster") or []
        return self.p["reserve"] <= price <= t["purse"] and len(roster)<t["maxSquad"] and (
            not self.p["overseas"] or sum(a["overseas"] for a in roster)<t["maxOverseas"])

    def close(self,kind,team=None,price=0):
        if kind=="sale":
            require(self.eligible(team,price),"illegal award")
            t=self.teams[team]
            t["purse"]-=price
            t["roster"]=(t.get("roster") or [])+[dict(player=self.p["id"],price=price,overseas=self.p["overseas"],role=self.p["role"])]
        if kind=="unsold":
            self.unsold.append(self.p)
        self.log(kind,team,price)
        self.high=None
        self.amount=self.offer=0
        self.passed.clear()
        self.call()

    def price(self, cmd):
        s=cmd.get("steps",0)
        x=self.amount
        require(0<s<=self.rules["maxSteps"],"invalid raise count")
        if x==0:
            require(s==1,"jump on open")
            return self.p["reserve"]
        for i in range(s):
            x+=next(b["step"] for b in reversed(self.rules["bands"]) if b["from"]<=x)
        return x

    def apply(self, entry, number):
        actor=entry["actor"]
        claim=entry.get("claim")
        cmd=entry.get("command")
        request=(actor,entry["request"])
        require(entry["number"]==number and request not in self.requests and bool(claim)!=bool(cmd), "bad journal ordering")
        self.requests.add(request)
        if claim:
            require(self.phase=="lobby" and actor!="bot" and claim in self.teams and claim not in self.owners and actor not in self.owners.values(),"illegal claim")
            self.owners[claim]=actor
            return
        kind=cmd["kind"]
        team=cmd.get("team")
        require((not team and actor==self.host) or (team in self.teams and (self.owners.get(team)==actor or
            actor=="bot" and team not in self.owners)), "actor lacks franchise authority")
        if kind in ("hold","resume"):
            require(self.p and self.rules["canHold"] and self.held!=(kind=="hold"), "illegal hold toggle")
            self.held=kind=="hold"
            self.log(kind)
            return
        require(not self.held,"mutation during hold")
        if kind=="start":
            require(self.phase=="lobby","second start")
            self.call()
        elif kind=="bid":
            require(self.phase=="open" and team!=self.high and team not in self.passed,"illegal bid phase or actor")
            amount=self.price(cmd)
            require(amount==cmd["price"] and self.eligible(team,amount),"illegal bid price/purse/slots")
            self.high,self.amount=team,amount
            self.log("bid",team,amount)
        elif kind=="pass":
            require(self.phase=="open" and team!=self.high and team not in self.passed,"illegal pass")
            self.passed.add(team)
            self.log("pass",team)
        elif kind=="withdraw":
            require(self.phase=="open" and not self.high,"withdrawal after a bid")
            self.close("withdraw")
        elif kind=="hammer":
            require(self.phase=="open","hammer in wrong phase")
            match=self.p.get("rtmTeam")
            if not self.high:
                self.close("unsold")
            elif self.rules["rtm"]!="none" and match and match!=self.high and self.teams[match]["rtmLeft"] and self.eligible(match,self.amount):
                self.phase,self.offer="rtm",self.amount
                self.log("rtm-offer",match,self.offer)
            else:
                self.close("sale",self.high,self.amount)
        elif kind in ("match","decline"):
            require(self.phase in ("rtm","rtm-final") and team==self.p.get("rtmTeam"), "illegal RTM actor or phase")
            if kind=="decline":
                self.log(kind,team,self.offer)
                self.close("sale",self.high,self.offer)
            else:
                require(self.teams[team]["rtmLeft"] and self.eligible(team,self.offer),"illegal RTM capacity")
                if self.rules["rtm"]=="response" and self.phase=="rtm":
                    self.phase="counter"
                    self.log("match-intent",team,self.offer)
                else:
                    self.teams[team]["rtmLeft"]-=1
                    self.log(kind,team,self.offer)
                    self.close("sale",team,self.offer)
        elif kind in ("counter","stand"):
            require(self.phase=="counter" and self.rules["rtm"]=="response" and team==self.high,"illegal RTM response")
            if kind=="counter":
                amount=self.price(cmd)
                require(amount==cmd["price"] and self.eligible(team,amount),"invalid RTM counter")
                self.offer=amount
            self.phase="rtm-final"
            self.log(kind,team,self.offer)
        elif kind=="recall":
            require(self.phase=="review","recall in wrong phase")
            candidate=next((p for p in self.unsold if self.recalls[p["id"]]<self.rules["maxRecalls"]),None)
            require(candidate,"no eligible recall")
            self.unsold.remove(candidate)
            self.recalls[candidate["id"]]+=1
            self.pending.append(candidate)
            self.p=candidate
            self.log("recall")
            self.call()
        elif kind=="finish":
            require(self.phase=="review","incomplete auction")
            self.phase="complete"
        else:
            raise ValueError("unrecognized command")


def replay(path):
    journal=read(path)
    state=IndependentRoom(journal)
    for i,entry in enumerate(journal["entries"],1):
        state.apply(entry,i)
    require(state.phase=="complete","diagnostic auction did not finish")
    awarded=[a["player"] for t in state.teams.values() for a in (t.get("roster") or [])]
    require(len(awarded)==len(set(awarded)),"duplicate roster award")
    return dict(phase=state.phase,commands=len(journal["entries"]),awards=len(awarded),actions=dict(Counter(a[0] for a in state.actions)),
                purses={name:t["purse"] for name,t in state.teams.items()},owners=len(state.owners))


def controls(path, output=None):
    clean=read(path)
    changes={
        "fake-franchise": lambda d:d["events"][4]["teams"][0].update(name="Imaginary franchise"),
        "franchise-count": lambda d:d["events"][4]["teams"].pop(),
        "rename-drift": lambda d:next(t for t in d["events"][13]["teams"] if t["code"]=="PBKS").update(name="Kings XI Punjab"),
        "mega-flag": lambda d:d["events"][17].update(is_mega_auction=False),
        "retention-debit": lambda d:next(t for t in d["events"][17]["teams"] if t["code"]=="PBKS")["ledger"][1].update(amount=-94_000_000),
        "fabricated-sale": lambda d:d["events"][17]["results"][0].update(amount=271_000_000),
    }
    rows=[]
    with tempfile.TemporaryDirectory() as td:
        temp=Path(td)
        for name,change in changes.items():
            altered=copy.deepcopy(clean)
            change(altered)
            sample=temp/"catalog.json"
            write(sample,altered)
            fresh_hash=digest(sample)
            # Hashes describe these modified bytes. The child checks their domain semantics.
            write(temp/"manifest.json",{"catalog.json":fresh_hash})
            cmd=[sys.executable,str(Path(__file__).resolve()),"data",str(temp),"--manifest"]
            proc=subprocess.run(cmd,text=True,capture_output=True)
            require(proc.returncode==1 and "FAIL:" in proc.stderr and "hash mismatch" not in proc.stderr,
                    f"semantic control not rejected: {name} {proc.stderr}")
            rows.append(dict(case=name,exit=proc.returncode,sha256=fresh_hash,error=proc.stderr.strip()))
    if output:
        write(output,rows)
    return rows


def acceptance(run_id,profile):
    require(profile=="full" and re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}",run_id or ""),
            "set PROFILE=full and a unique RUN_ID")
    destination=Path("evidence/runs")/run_id
    destination.mkdir(parents=True,exist_ok=False)
    events=audit(Path("data/catalog.json"))
    commit=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()
    write(destination/"SOURCE_INPUTS.json",dict(commit=commit,catalog=digest(Path("data/catalog.json"))))
    write(destination/"DATASETS.json",dict(seasons=[e["season"] for e in events],strict_ready=[]))
    write(destination/"ENVIRONMENT.json",dict(platform=platform.platform(),python=sys.version))
    write(destination/"ACCEPTANCE.json",dict(status="blocked",profile=profile,requestedAuctions=2000,completedAuctions=0,
        reason="No historical pack has BCCI-sourced increments and complete governing procedures."))
    (destination/"COMMANDS.jsonl").write_text(json.dumps(dict(command="tools/verify.py acceptance",exit=1))+"\n")
    write(destination/"MANIFEST.json",{p.name:digest(p) for p in sorted(destination.iterdir())})
    raise ValueError(f"historical acceptance blocked; recorded at {destination}")


def package(output):
    epoch_string = os.environ.get("SOURCE_DATE_EPOCH")
    fixed_time = None
    if epoch_string is not None:
        try:
            epoch = int(epoch_string)
            if not 0 <= epoch <= 4354819198:
                raise ValueError
            # ZIP's DOS timestamp cannot represent years before 1980.
            fixed_time = time.gmtime(max(epoch, 315532800))[:6]
        except ValueError as error:
            raise ValueError("SOURCE_DATE_EPOCH is outside the supported ZIP timestamp range") from error
    commit=subprocess.check_output(["git","rev-parse","--short=12","HEAD"],text=True).strip()
    output.mkdir(parents=True,exist_ok=True)
    files=[output/"bidcrease",Path("web/index.html"),Path("web/app.js"),Path("web/styles.css"),
           Path("web/ground.jpg"),Path("web/icon.svg"),Path("data/catalog.json"),Path("data/diagnostic.json"),Path("data/diagnostic-model.json"),Path("docs/PREVIEW_PACKAGE.md")]
    for path in files:
        metadata = path.lstat()
        require(stat.S_ISREG(metadata.st_mode) and metadata.st_size > 0,
                f"preview input must be a nonempty regular file: {path}")
        if path == output / "bidcrease" and os.name != "nt":
            require(metadata.st_mode & stat.S_IXUSR, "preview binary is not executable")
    target=output/f"bidcrease-preview-{commit}-{platform.system().lower()}-{platform.machine()}.zip"
    with tempfile.TemporaryDirectory(prefix=".preview-", dir=output) as scratch:
        staged=Path(scratch)/target.name
        with zipfile.ZipFile(staged,"w",zipfile.ZIP_DEFLATED,compresslevel=7) as bundle:
            for p in files:
                name = p.name if p in (output/"bidcrease", Path("docs/PREVIEW_PACKAGE.md")) else p
                if fixed_time is None:
                    bundle.write(p, name)
                else:
                    info = zipfile.ZipInfo.from_file(p, name, strict_timestamps=False)
                    info.date_time = fixed_time
                    info.compress_type = zipfile.ZIP_DEFLATED
                    with p.open("rb") as source, bundle.open(info, "w") as dest:
                        shutil.copyfileobj(source, dest)
        with zipfile.ZipFile(staged) as bundle:
            require(bundle.testzip() is None,"preview package failed checksum verification")
            expected = {p.name if p in (output / "bidcrease", Path("docs/PREVIEW_PACKAGE.md"))
                        else p.as_posix() for p in files}
            members = bundle.infolist()
            require(len(members) == len(expected) and {m.filename for m in members} == expected
                    and all(not m.is_dir() and m.file_size > 0 for m in members),
                    "preview package omits or empties runtime input")
            if os.name != "nt":
                require((bundle.getinfo("bidcrease").external_attr >> 16) & stat.S_IXUSR,
                        "preview archive binary is not executable")
        staged.replace(target)
    print(target,digest(target))


def main():
    parser=ArgumentParser(description=__doc__)
    subs=parser.add_subparsers(dest="mode",required=True)
    a=subs.add_parser("data"); a.add_argument("dir",type=Path); a.add_argument("--matrix",action="store_true"); a.add_argument("--season",type=int); a.add_argument("--manifest",action="store_true")
    study=subs.add_parser("study"); study.add_argument("file",type=Path)
    study.add_argument("--catalog",type=Path,default=Path("data/catalog.json"))
    r=subs.add_parser("replay"); r.add_argument("file",type=Path)
    c=subs.add_parser("controls"); c.add_argument("file",type=Path); c.add_argument("--output",type=Path)
    a=subs.add_parser("acceptance"); a.add_argument("--run-id"); a.add_argument("--profile")
    e=subs.add_parser("evidence"); e.add_argument("dir",type=Path)
    p=subs.add_parser("package"); p.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    if args.mode=="data":
        path=args.dir/"catalog.json"
        if args.manifest:
            require(read(args.dir/"manifest.json")["catalog.json"]==digest(path),"hash mismatch")
        events=audit(path)
        if args.season is not None:
            event=next((e for e in events if e["season"]==args.season),None)
            require(event is not None,"unknown season")
            print(json.dumps(event,indent=2,ensure_ascii=False))
        elif args.matrix:
            print("Season  Auction    Archive status  Teams  Sales")
            for e in events:
                print(f"{e['season']:<8}{e['auction_type']:<11}{e['status']:<16}{e['expectedSeats']:<7}{len(e.get('results',[]))}")
        else:
            print(f"Audited {len(events)} editions and {sum(len(e.get('results',[])) for e in events)} published sales")
    elif args.mode=="study":
        trusted=read(args.catalog)
        require(trusted["schema"]==1,"unsupported trusted catalog")
        print(json.dumps(study_journal(read(args.file),trusted),ensure_ascii=False))
    elif args.mode=="replay":
        print(json.dumps(replay(args.file),ensure_ascii=False))
    elif args.mode=="controls":
        print(json.dumps(controls(args.file,args.output),indent=2))
    elif args.mode=="acceptance":
        acceptance(args.run_id,args.profile)
    elif args.mode=="package":
        package(args.output)
    else:
        manifest=read(args.dir/"MANIFEST.json")
        require(all(Path(p).name==p and digest(args.dir/p)==v for p,v in manifest.items()),"evidence artifact hash mismatch")
        source=read(args.dir/"SOURCE_INPUTS.json")
        current=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()
        require(source["commit"]==current and source["catalog"]==digest(Path("data/catalog.json")),"evidence source differs from trusted checkout")
        outcome=read(args.dir/"ACCEPTANCE.json")
        require(outcome["completedAuctions"]>=2000,"required full campaign did not run")
        raise ValueError("archive has no admitted historical packs against which full evidence can be verified")


if __name__=="__main__":
    try:
        main()
    except (ValueError,OSError,KeyError,TypeError,StopIteration) as exc:
        print(f"FAIL: {exc}",file=sys.stderr)
        raise SystemExit(1)
