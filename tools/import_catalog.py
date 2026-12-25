"""Normalize reviewed factual fields from frozen IPL pages into the public archive."""
import argparse
from decimal import Decimal, InvalidOperation, localcontext
from hashlib import sha256
from html import unescape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import subprocess


class Rows(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.row = None
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        if tag in ("th", "td") and self.row is not None:
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ("th", "td") and self.cell is not None:
            self.row.append(" ".join(" ".join(self.cell).split()))
            self.cell = None
        if tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def table(page):
    parser = Rows()
    parser.feed(page)
    return parser.rows


def hydration(page, key):
    marker = json.dumps(key) + ":"
    decoder = json.JSONDecoder(parse_float=Decimal)
    for match in re.finditer(r"self\.__next_f\.push\((\[.*?\])\)</script>", page):
        packet = json.loads(match[1])
        if len(packet) < 2 or not isinstance(packet[1], str) or marker not in packet[1]:
            continue
        offset = packet[1].index(marker) + len(marker)
        return decoder.raw_decode(packet[1][offset:])[0]
    raise ValueError(f"missing field {key}")


def crore(value):
    text = str(value).strip().removesuffix(" cr")
    # Accept conventional thousands grouping and Indian lakh/crore grouping,
    # but never silently turn a malformed separator into a different amount.
    if "," in text and not re.fullmatch(
        r"[+-]?(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,2}(?:,[0-9]{2})*,[0-9]{3})(?:\.[0-9]+)?",
        text,
    ):
        raise ValueError("invalid crore digit grouping")
    try:
        number = Decimal(text.replace(",", ""))
    except InvalidOperation as exc:
        raise ValueError("invalid crore amount") from exc
    if not number.is_finite() or number < 0:
        raise ValueError("expected finite nonnegative crore amount")
    with localcontext() as context:
        context.prec = max(28, len(number.as_tuple().digits) + 7)
        money = number * 10_000_000
        if money != money.to_integral_value():
            raise ValueError("fractional rupee")
        return int(money)


TEAMS = {
    "CSK": ("chennai", "Chennai Super Kings"),
    "DD": ("delhi", "Delhi Daredevils"),
    "DC": ("deccan", "Deccan Chargers"),
    "DC-modern": ("delhi", "Delhi Capitals"),
    "GL": ("gujarat-lions", "Gujarat Lions"),
    "GT": ("gujarat-titans", "Gujarat Titans"),
    "KKR": ("kolkata", "Kolkata Knight Riders"),
    "KTK": ("kochi", "Kochi Tuskers Kerala"),
    "KXIP": ("punjab", "Kings XI Punjab"),
    "LSG": ("lucknow", "Lucknow Super Giants"),
    "MI": ("mumbai", "Mumbai Indians"),
    "PBKS": ("punjab", "Punjab Kings"),
    "PWI": ("pune-warriors", "Pune Warriors India"),
    "RCB": ("bengaluru", "Royal Challengers Bangalore"),
    "RCB-modern": ("bengaluru", "Royal Challengers Bengaluru"),
    "RPS-2016": ("rising-pune", "Rising Pune Supergiants"),
    "RPS": ("rising-pune", "Rising Pune Supergiant"),
    "RR": ("rajasthan", "Rajasthan Royals"),
    "SRH": ("sunrisers", "Sunrisers Hyderabad"),
}
EARLY = "CSK DD DC KKR KXIP MI RCB RR"
STANDARD = "CSK DD KKR KXIP MI RCB RR SRH"
MODERN = "CSK DC-modern KKR PBKS MI RCB RR SRH"
IDENTITY_SOURCES = {
    2011: "2011-record", 2012: "2012-rules", 2013: "2013-retain",
    2014: "2014-retain", 2015: "2015-retain", 2016: "2016-notice", 2017: "2017-notice",
    2018: "2018-results", 2019: "2019-retain", 2020: "2020-retain",
    2021: "2021-list", 2022: "archive-2022",
}
VERIFIED = {2012, 2013, 2014, 2015, 2017, 2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025, 2026, 2027}
CLASSIFICATION = {
    2008: ("inaugural", "2017-notice"),
    2011: ("mega", "2011-retain"),
    2012: ("mini", "2012-rules"),
    2013: ("mini", "2013-retain"),
    2014: ("mega", "2014-rules"),
    2015: ("mini", "2015-retain"),
    2016: ("mini", "2016-retain"),
    2017: ("mini", "2017-notice"),
    2018: ("mega", "2018-rules"),
    2019: ("mini", "2019-retain"),
    2020: ("mini", "2020-retain"),
    2021: ("mini", "2021-list"),
    2022: ("mega", "2022-list"),
    2023: ("mini", "archive-2023"),
    2024: ("mini", "2024-retain"),
    2025: ("mega", "2025-dates"),
    2026: ("mini", "2026-retain"),
    2027: ("mini", "2027-retain"),
}
DETAIL = {
    2008: ("2008-02-20", "", "Mumbai", "USD", ["2017-notice","opening-auctions"]),
    2009: ("", "", "Goa", "USD", ["inaugural-report","opening-auctions"]),
    2010: ("2010-01-19", "", "Mumbai", "USD", ["inaugural-report","opening-auctions"]),
    2011: ("2011-01-08", "2011-01-09", "Bengaluru", "USD", ["2011-record","2011-retain","2011-totals","2011-startcap"]),
    2012: ("2012-02-04", "", "Bengaluru", "USD", ["2012-rules","2012-list","2012-results","2012-sahara","2012-agreement","2012-report"]),
    2013: ("2013-02-03", "", "Chennai", "USD", ["2013-record","2013-report","2013-retain"]),
    2014: ("2014-02-12", "2014-02-13", "Bengaluru", "INR", ["2014-rules","2014-retain","2014-results","2014-pool"]),
    2015: ("2015-02-16", "", "Bengaluru", "INR", ["2015-notice","2015-report","2015-retain"]),
    2016: ("2016-02-06", "", "Bengaluru", "INR", ["2016-notice","2016-retain"]),
    2017: ("2017-02-20", "", "Bengaluru", "INR", ["2017-notice","2017-pool"]),
    2018: ("2018-01-27", "2018-01-28", "Bengaluru", "INR", ["2018-rules","2018-notice","2018-results","2018-retain"]),
    2019: ("2018-12-18", "", "Jaipur", "INR", ["2019-notice","2019-retain","2019-pool"]),
    2020: ("2019-12-19", "", "Kolkata", "INR", ["2020-notice","2020-retain","2020-list","2020-squadpdf"]),
    2021: ("2021-02-18", "", "Chennai", "INR", ["2021-list","2021-rename","2021-retain","2021-squadpdf"]),
    2022: ("2022-02-12", "2022-02-13", "Bengaluru", "INR", ["2022-list","2022-retain","2022-entrants","2022-register","gujarat-brand"]),
    2023: ("2022-12-23", "", "Kochi", "INR", ["2023-retain","2023-list"]),
    2024: ("2023-12-19", "", "Dubai", "INR", ["2024-retain"]),
    2025: ("2024-11-24", "2024-11-25", "Jeddah", "INR", ["2025-retain","2025-rules","2025-dates","2025-pool"]),
    2026: ("2025-12-16", "", "Abu Dhabi", "INR", ["2026-retain","2026-list","2026-pool"]),
    2027: ("2026-12-16", "", "Goa", "INR", ["2027-retain","2027-register"]),
}
PUBLICATION_DATES = {
    "2015-retain":"2014-12-15", "2016-retain":"2015-12-31",
    "2018-retain":"2018-01-04", "2019-retain":"2018-11-15",
    "2012-rules":"2011-12-11", "2012-list":"2012-01-30", "2012-results":"2012-02-29",
    "2021-retain":"2021-01-20", "2021-list":"2021-02-11", "2021-rename":"2021-02-17", "2022-list":"2022-02-01",
    "2022-entrants":"2021-10-25", "2022-retain":"2021-11-30", "2022-register":"2022-01-22",
    "2023-retain":"2022-11-15", "2023-list":"2022-12-13", "2024-retain":"2023-11-27", "gujarat-brand":"2022-02-09",
    "2025-retain":"2024-11-01", "2025-dates":"2024-11-15", "2026-retain":"2025-11-15",
    "2027-retain":"2026-11-18", "2027-register":"2026-11-25", "2027-pool-cdn":"2026-12-03",
}


def franchise_codes(year):
    if year <= 2010:
        return EARLY
    if year == 2011:
        return EARLY + " KTK PWI"
    if year == 2012:
        return EARLY + " PWI"
    if year == 2013:
        return STANDARD + " PWI"
    if year in (2016, 2017):
        return "DD GL KKR KXIP MI RCB SRH RPS-2016"
    if year < 2019:
        return STANDARD
    if year < 2021:
        return MODERN.replace("PBKS", "KXIP")
    if year == 2021:
        return MODERN
    codes = MODERN + " GT LSG"
    return codes if year <= 2024 else codes.replace("RCB", "RCB-modern")


def team_records(year, source):
    teams = []
    for code in franchise_codes(year).split():
        id_, name = TEAMS[code]
        record = dict(id=id_, name=name, code=code.split("-")[0], source=source)
        if code == "PBKS":
            record.update(aliases=["Kings XI Punjab", "KXIP"], effective="2021-02-17")
            if year == 2021:
                record["source"] = "2021-rename"
        if code == "DC-modern":
            record.update(aliases=["Delhi Daredevils", "DD"], effective="2018-12-04")
        if code == "RCB-modern":
            record.update(aliases=["Royal Challengers Bangalore"], effective="2024-03-19")
        if code == "GT" and year == 2022:
            record.update(aliases=["Team Ahmedabad"],effective="2022-02-09",source="gujarat-brand")
        teams.append(record)
    return teams


def ledger(team, source, cap, debit, purse, slots=None, overseas=None, reason="Published aggregate commitments"):
    if purse != cap - debit:
        raise ValueError(f"purse disagreement for {team['name']}")
    team["purse"] = purse
    team["ledger"] = [
        dict(amount=cap, source=source, reason="Applicable auction allocation"),
        dict(amount=-debit, source=source, reason=reason),
    ]
    if slots is not None:
        team["rosterSlots"] = int(slots)
    if overseas is not None:
        team["overseasSlots"] = int(overseas)


def apply_table(evt, raw, source):
    teams = {t["code"]:t for t in evt["teams"]}
    year = evt["season"]
    if year == 2021:
        teams["KXIP"] = teams["PBKS"]
    caps = {2020:85, 2021:85, 2023:95, 2024:100, 2025:120, 2026:125, 2027:130}
    seen = set()
    for row in table(raw):
        if not row or row[0] not in teams or len(row) not in (7, 9):
            continue
        code, size, foreign = row[:3]
        debit, purse, slots, overseas = row[-4:]
        team = teams[code]
        if int(size)+int(slots)!=25 or int(foreign)+int(overseas)!=8:
            raise ValueError(f"slot disagreement {year} {code}")
        ledger(team,source,crore(caps[year]),crore(debit),crore(purse),slots,overseas)
        if len(row) == 9:
            team["rtmSlots"] = int(row[4])
            team["rtmSource"] = source
        seen.add(team["id"])
    if len(seen) != len(evt["teams"]):
        raise ValueError(f"incomplete table {year}: {seen}")


def retained(evt, raw, source):
    names = {t["name"]:t for t in evt["teams"]}
    if evt["season"] == 2021:
        names["Kings XI Punjab"] = names["Punjab Kings"]
    paragraphs = re.findall(r"<p(?:\s[^>]*)?>.*?</p>",raw.split("<script>self.__next_f")[0],re.S)
    current=None
    for paragraph in paragraphs:
        text = unescape(" ".join(re.sub(r"<[^>]+>"," ",paragraph).split()))
        header, _, value = text.partition(":")
        if header.strip() in names and "," in value:
            current=names[header.strip()]
            roster=value
        elif text in names or re.sub(r" \(\w+\)$","",text) in names:
            current=names[re.sub(r" \(\w+\)$","",text)]
            continue
        elif current and text.startswith("Retained Players:"):
            roster=value
        elif current and "Cap remaining:" in text and " players retained " in text:
            tail=re.split(r"Cap remaining:\s*₹\s*[\d,.]+\s",text,maxsplit=1)
            if len(tail)<2:
                continue
            roster=tail[-1]
        else:
            continue
        values = []
        for candidate in roster.split(","):
            name = candidate.strip(" .")
            traded = "(T)" in name
            overseas = "*" in name
            name = name.replace("(T)","").replace("*","").strip(" .")
            if name:
                row = dict(name=name,source=source)
                if evt["season"] in (2023, 2026, 2027):
                    row["overseas"] = overseas
                if traded:
                    row["traded"] = True
                values.append(row)
        current["contracts"]=values
        current=None


def retain_2014(evt, raw):
    teams={t["name"]:t for t in evt["teams"]}
    rows=table(raw)
    current=None
    for row in rows:
        if len(row)!=3 or not row[2] or row[1].isdigit():
            continue
        if row[0] in teams:
            current=teams[row[0]]
        if not current or not row[1]:
            continue
        player=row[1]
        country=row[2]
        current.setdefault("contracts",[]).append(dict(name=player,
            overseas=not country.startswith("India"),capped="uncapped" not in country.lower(),source="2014-retain"))
    ladder=[125_000_000,95_000_000,75_000_000,55_000_000,40_000_000]
    for row in rows:
        if len(row)!=4 or row[0] not in teams or not row[1].isdigit(): continue
        team=teams[row[0]]
        players=team.get("contracts",[])
        if len(players)!=int(row[1]):
            raise ValueError("2014 retention count mismatch")
        capped=sum(p["capped"] for p in players)
        overseas=sum(p["overseas"] for p in players)
        total=sum(ladder[:capped])+(len(players)-capped)*40_000_000
        ledger(team,"2014-rules",600_000_000,total,crore(row[2]),27-len(players),9-overseas,
               reason="Capped ladder and uncapped retention debits")
        team["ledger"].append(dict(amount=0,source="2014-retain",reason="Independently published balance cross-check"))
        team.update(rtmSlots=int(row[3].rstrip("*")),rtmSource="2014-retain")
        if row[3].endswith("*"):
            team["rtmExcludesCappedIndian"] = True


def retain_2018(evt, raw):
    teams = {t["name"]:t for t in evt["teams"]}
    current = None
    for row in table(raw):
        if row[0] in teams:
            current = teams[row[0]]
            current["contracts"] = []
            current["ledger"] = [dict(amount=crore(80),source="2018-rules",reason="Applicable salary cap")]
        elif current and len(row) in (3,5) and row[1].endswith(" Crs"):
            player,fee,debit,*summary = row
            current["contracts"].append(dict(name=player,fee=crore(fee.removesuffix(" Crs")),source="2018-retain"))
            current["ledger"].append(dict(reason=player+" retention debit",
                                          amount=-crore(debit.removesuffix(" Crs")),source="2018-retain"))
            if summary:
                current.update(purse=crore(summary[0].removesuffix(" Crs")),rtmSlots=int(summary[1]),rtmSource="2018-retain")
    for team in teams.values():
        if sum(line["amount"] for line in team["ledger"]) != team["purse"]:
            raise ValueError(f"2018 retention balance differs for {team['name']}")
        team["rosterSlots"] = 25 - len(team["contracts"])


def paired_retention(evt, raw, source):
    year = evt["season"]
    teams = {t["name"]:t for t in evt["teams"]}
    if year == 2019:
        teams.update({"Chennai Superkings":teams["Chennai Super Kings"], "Delhi Daredevils":teams["Delhi Capitals"]})
    columns = []
    summaries = {}
    labels = (("Salary Cap Spent","Balance of Salary Cap") if year == 2013
              else ("Total money spent","Salary cap available"))
    fields = {*labels,"No of Players","No of Overseas Players","Available Slots","Overseas Slots"}
    for row in table(raw):
        if row[0] in teams:
            names = [part for part in row if part in teams]
            columns = [teams[name] for name in names]
            for team in columns:
                team["contracts"] = []
                summaries[team["id"]] = {}
            continue
        width = 7 if year == 2013 else 6
        if len(row) != width:
            continue
        for index,team in enumerate(columns):
            start = index * (4 if year == 2013 else 3)
            overseas,name,value = row[start:start+3]
            if year == 2019 and index == 1 and not name and value.isdigit() and row[1] in {"Available Slots","Overseas Slots"}:
                name = row[1]
            if name in fields:
                summaries[team["id"]][name] = int(value.replace(",",""))
            elif name and not name.startswith("* =") and name != "Player":
                contract = dict(name=name,source=source)
                if year == 2019 or overseas == "*":
                    contract["overseas"] = overseas == "*"
                if year == 2019:
                    contract["fee"] = int(value)*100_000
                team["contracts"].append(contract)
    for team in evt["teams"]:
        t = summaries[team["id"]]
        squad = team["contracts"]
        count,foreign = t["No of Players"],t["No of Overseas Players"]
        marked = sum(p.get("overseas",False) for p in squad)
        if len(squad) != count or (year == 2019 and marked != foreign) or marked > foreign:
            raise ValueError(f"{year} roster totals disagree for {team['name']}")
        if year == 2013:
            if marked != foreign:
                evt["gaps"].append(f"{team['name']} has {marked} starred overseas rows and {foreign} overseas players in the published summary. Slots use the summary.")
            ledger(team,source,12_500_000,t[labels[0]],t[labels[1]],33-count,11-foreign)
        else:
            if sum(p["fee"] for p in squad) != t[labels[0]]*100_000 or count+t["Available Slots"] != 25 or foreign+t["Overseas Slots"] != 8:
                raise ValueError(f"2019 fee or slot totals disagree for {team['name']}")
            ledger(team,source,820_000_000,t[labels[0]]*100_000,t[labels[1]]*100_000,t["Available Slots"],t["Overseas Slots"])


def html_shortlist(year, raw, source):
    players = []
    for row in table(raw):
        if year == 2014 and len(row)==11 and row[0].isdigit():
            number,_,set_,name,country,_,role,_,_,category,reserve = row
            price = int(reserve.replace(",",""))
        elif year == 2017 and len(row)==9 and row[0].isdigit():
            number,first,last,country,role,_,_,_,reserve = row
            name,set_,category = " ".join((first,last)).strip(),"",""
            price = int(reserve)*100_000
        elif year == 2019 and len(row)==7 and row[5].isdigit():
            first,last,country,_,role,reserve,category = row
            name,number,set_ = " ".join((first,last)).strip(),str(len(players)+1),""
            price = int(reserve)*100_000
        else:
            continue
        players.append(dict(id="list-"+number,number=int(number),set=set_,name=name,country=country,
                            role=role,category=category,reserve=price,source=source))
    if len(players)!={2014:517,2017:351,2019:351}[year]:
        raise ValueError(f"incomplete {year} shortlist")
    return players


def retain_2015(evt, raw):
    teams={t["code"]:t for t in evt["teams"]}
    content=raw.split("<script>self.__next_f")[0]
    article=next(text for text in re.findall(r"<p(?:\s[^>]*)?>.*?</p>",content,re.S) if "(Retained Players)" in text)
    words=unescape(" ".join(re.sub(r"<[^>]+>"," ",article).split()))
    marker=re.compile(r"\b([A-Z]+) \((Retained|Released) Players\):")
    spans=list(marker.finditer(words))
    for i,start in enumerate(spans):
        code,state=start.groups()
        end=spans[i+1].start() if i+1<len(spans) else words.index("Sanjay Patel",start.end())
        values=words[start.end():end].strip(" .")
        people=[dict(name=name.strip(),source="2015-retain") for name in values.split(",") if name.strip()]
        teams[code]["contracts" if state=="Retained" else "released"]=people
    if len(spans)!=16 or sum(len(t["contracts"]) for t in teams.values())!=128:
        raise ValueError("2015 retained and released sections differ from the BCCI notice")


def retain_2016(evt, raw):
    by_code={t["code"]:t for t in evt["teams"]}
    by_code.update({"TEAM PUNE":by_code["RPS"],"TEAM RAJKOT":by_code["GL"]})
    by_name={t["name"]:t for t in evt["teams"]}
    by_name.update({"Team Pune":by_code["RPS"],"Team Rajkot":by_code["GL"]})
    published={}
    columns=[]
    for row in table(raw):
        if len(row)==7 and row[0] in by_code:
            code,spent,purse,_,_,size,overseas=row
            team=by_code[code]
            ledger(team,"2016-retain",660_000_000,int(spent.replace(",","")),int(purse.replace(",","")))
            published[team["id"]]=(int(size),int(overseas))
        elif len(row)==2 and all(name in by_name for name in row):
            columns=[by_name[name] for name in row]
            for team in columns:
                team["contracts"]=[]
        elif len(row)==4:
            for i,team in enumerate(columns):
                name,classification=row[2*i:2*i+2]
                if classification in ("Indian","Overseas"):
                    team["contracts"].append(dict(name=name,overseas=classification=="Overseas",source="2016-retain"))
    for team in evt["teams"]:
        players=team["contracts"]
        if (len(players),sum(p["overseas"] for p in players))!=published[team["id"]]:
            raise ValueError(f"2016 {team['code']} published squad totals differ")
    by_code["RPS"]["aliases"]=["Team Pune"]
    by_code["GL"]["aliases"]=["Team Rajkot"]


PDF_SHORTLISTS = {
    2020:("2020-poolpdf",332), 2021:("2021-poolpdf",292), 2022:("2022-pool-cdn",590),
    2023:("2023-poolpdf",405), 2024:("2024-poolpdf",333), 2025:("2025-pool-cdn",577), 2026:("2026-pool-cdn",369),
    2027:("2027-pool-cdn",282),
}
PDF_TITLES = {
    "2020-poolpdf":"VIVO IPL 2020 player auction shortlist and sets",
    "2021-poolpdf":"VIVO IPL 2021 player auction shortlist and sets",
    "2022-pool-cdn":"TATA IPL 2022 player auction shortlist and sets",
    "2023-poolpdf":"TATA IPL 2023 player auction shortlist and sets",
    "2024-poolpdf":"TATA IPL 2024 player auction shortlist and sets",
    "2025-pool-cdn":"TATA IPL 2025 player auction shortlist and RTM",
    "2026-pool-cdn":"TATA IPL 2026 player auction shortlist and sets",
    "2027-pool-cdn":"TATA IPL 2027 player auction shortlist and sets",
    "2020-squadpdf":"VIVO IPL 2020 pre-season squad composition",
    "2021-squadpdf":"VIVO IPL 2021 pre-season squad composition",
}

POOL_COUNTRIES = {
    "Afghanistan","Australia","Bangladesh","England","India","Ireland","Malaysia","Namibia","Nepal","Netherland","Netherlands",
    "New Zealand","Scotland","South Africa","Sri Lanka","UAE","United States of America","USA","West Indies","Zimbabwe",
}


def pdf_shortlist(year, layout, source, count):
    players = []
    for line in layout.splitlines():
        prefix = re.match(r"^\s*(\d+)\s+(\d+)\s+(\w+)\b",line)
        if not prefix:
            continue
        if year == 2027:
            # Long first names can touch the set column with just one space.
            fields = [*prefix.groups(), *re.split(r"\s{2,}",line[prefix.end():].strip())]
        else:
            fields = re.split(r"\s{2,}",line.strip())
        number, _, set_ = fields[:3]
        country_field = next(((i,country) for i in (4,5) for country in POOL_COUNTRIES
                              if fields[i]==country or fields[i].endswith(" "+country)),None)
        role = re.search(r"\d{2}/\d{2}/(?:\d{4}|\d{2})\s+\d{1,2}\s+(.*?)(?=\s{2,}|\s+(?:LHB|RHB)\b)",line)
        category = re.search(r"\b(Capped|Uncapped|Associate)\s+(\d+)\b",line,re.I)
        if country_field is None or role is None or category is None:
            raise ValueError(f"unreadable {year} shortlist row {number}")
        country_index,country = country_field
        name = " ".join(fields[3:country_index]+[fields[country_index][:-len(country)].strip()]).strip()
        player = dict(id="list-"+number,number=int(number),set=set_,name=name,
                      country="Netherlands" if country=="Netherland" else country,role=role[1].replace("‐","-"),category=category[1].title(),
                      reserve=int(category[2])*100_000,source=source)
        if year == 2025:
            rtm = line[category.end():].strip()
            if rtm:
                player["rtmCode"] = rtm
        players.append(player)
    if len(players) != count or {p["number"] for p in players} != set(range(1,count+1)):
        raise ValueError(f"{year} PDF does not contain every published serial number exactly once")
    return players


def pdf_squads(evt, layout, source):
    year = evt["season"]
    lines = layout.splitlines()
    start = next(i for i,line in enumerate(lines) if line.count("Salary")==8)+1
    stop = next(i for i,line in enumerate(lines) if line.count("No of Players")==8)
    if year == 2020:
        cuts = [0,33,64,96,129,162,194,226,None]
    else:
        cuts = [0,34,70,104,141,177,213,249,None]
    team_by_id = {t["id"]:t for t in evt["teams"]}
    columns = ["chennai","delhi","punjab","kolkata","mumbai","rajasthan","bengaluru","sunrisers"]
    fields = ("No of Players","No of Overseas Players","Total money spent","Salary cap available")
    summary = [re.findall(r"\d+(?:\.\d+)?",next(line for line in lines if line.count(field)==8))
               for field in fields]
    for i, (left,right) in enumerate(zip(cuts,cuts[1:])):
        team = team_by_id[columns[i]]
        players = []
        for line in lines[start:stop]:
            cell = line[left:right].strip()
            if not cell:
                continue
            match = re.fullmatch(r"(.+?)\s+(\d+(?:\.\d+)?)",cell)
            if match is None:
                raise ValueError(f"unreadable {year} {team['code']} squad cell")
            name,fee = match.groups()
            overseas = name.startswith("*")
            traded = name.endswith("(T)")
            player = dict(name=name.lstrip("* ").removesuffix("(T)").strip(),overseas=overseas,
                          fee=int(Decimal(fee)*100_000),source=source)
            if traded:
                player["traded"] = True
            players.append(player)
        count,overseas = (int(row[i]) for row in summary[:2])
        spent,purse = (int(Decimal(row[i])*100_000) for row in summary[2:])
        if len(players)!=count or sum(p["overseas"] for p in players)!=overseas or sum(p["fee"] for p in players)!=spent:
            raise ValueError(f"{year} {team['code']} squad totals differ")
        if spent+purse != crore(85) or (year==2020 and team["purse"]!=purse):
            raise ValueError(f"{year} {team['code']} PDF purse differs")
        team["contracts"] = players


def normalize(folder, observed):
    manifest=json.loads((folder/"manifest.json").read_text())
    def source_bytes(key, extension):
        body=(folder/(key+extension)).read_bytes()
        receipt=manifest[key]
        if len(body)!=receipt.get("bytes") or sha256(body).hexdigest()!=receipt.get("sha256"):
            raise ValueError(f"frozen source bytes differ from receipt: {key}")
        return body

    def page(key):
        return source_bytes(key,".html").decode()

    def pdf(key):
        return subprocess.run(["pdftotext","-layout","-nopgbrk","-","-"],input=source_bytes(key,".pdf"),
                              capture_output=True,check=True).stdout.decode()

    sources={}
    for key,row in manifest.items():
        if key.startswith(("archive-","results-")) and "sha256" not in row:
            continue
        source=dict(id=key,title=PDF_TITLES.get(key,key.replace("-"," ").title()),url=row["url"],observed=row.get("observed",observed))
        if "sha256" in row:
            source["sha256"]=row["sha256"]
        if key in PUBLICATION_DATES:
            source["published"]=PUBLICATION_DATES[key]
        if (folder/(key+".html")).exists():
            title=re.search(r"<title>([^<]+)</title>",page(key))
            if title:
                source["title"]=unescape(title[1])
        sources[key]=source

    events=[]
    for year,(date,end,venue,currency,source_ids) in DETAIL.items():
        if year in PDF_SHORTLISTS:
            source_ids = source_ids + [PDF_SHORTLISTS[year][0]]
        identity = IDENTITY_SOURCES.get(year, f"archive-{year}" if year>=2023 else "")
        kind, reference = CLASSIFICATION.get(year,("unverified",""))
        classification = {
            "inaugural":"The first IPL player auction, identified by the league's retrospective.",
            "mega":"Published league mega designation or a documented retention and squad rebuild cycle.",
            "mini":"Classification based on continuation of existing squad contracts and the published auction structure.",
        }.get(kind,"")
        teams = team_records(year,identity)
        gaps=["The governing bid increments and complete auctioneer procedures have not been verified."]
        if year not in VERIFIED:
            gaps.append("Some event-time franchise names and codes still require primary-source cross-checks.")
        if year not in (2014,2025,2026,2027):
            gaps.append("The complete immutable pre-auction contract ledger has not been independently reconciled.")
        if year >= 2019:
            source_ids=source_ids+["delhi-rename"]
        if year >= 2025:
            source_ids=source_ids+["bengaluru-rename"]
        if year >= 2021:
            source_ids=source_ids+[f"archive-{year}"]
        if year<=2026 and year>=2021:
            source_ids=source_ids+[f"results-{year}"]
        if reference:
            source_ids=source_ids+[reference]
        if identity:
            source_ids=source_ids+[identity]
        if year==2009:
            gaps.append("The franchise retrospective and independent auction accounts give different February dates. No exact date is displayed.")
        if year == 2013:
            gaps.append("The October initial squads precede the transfer window. The archive shows that dated snapshot.")
        if year == 2015:
            gaps.append("The December club lists include 128 names. The notice reports 123 retentions and five trades.")
        if year == 2016:
            gaps.append("The December roster names the new entrants Team Pune and Team Rajkot. Those aliases are attached to the auction franchise records.")
        if year == 2019:
            gaps.append("The detailed published list contains 351 rows. The summary announcement gives 346; the archive displays the detailed list.")
        if year==2012:
            gaps.append("Pune is a documented season franchise, but withdrew before bidding; its season seat does not prove nine active bidders. Pune's separate published allocation was USD 1.6 million.")
        if year==2021:
            gaps.append("Listed contracts come from the January 20 retention snapshot. The February 11 shortlist has later aggregate amounts and slots.")
        if year==2025:
            gaps.append("The November 19 shortlist PDF contains 577 rows; the November 15 announcement reported 574.")
            gaps.append("The archive page's machine-readable date conflicts with the contemporaneous November 2024 notice; the catalog uses the notice.")
        if year==2026:
            gaps.append("The linked IPL shortlist PDF contains 369 rows; the announcement reported 350.")
        if year==2027:
            gaps.append("The December 3 shortlist gives published sets, not the verified auctioneer calling order. The November 25 registration notice updates Mumbai’s available purse to INR 30.25 crore from the November 18 retention snapshot.")
        event=dict(id=f"ipl-{year}",season=year,date=date,endDate=end,venue=venue,currency=currency,
                   auction_type=kind,is_mega_auction=None if kind=="unverified" else kind=="mega",
                   classification=classification,status="scheduled" if year==2027 else "blocked" if year in VERIFIED else "unverified",
                   revision="2026-12-03-r1" if year==2027 else "2026-12-02-r2" if year in {2011,2012,2013,2014,2015,2016,2017,2018,2019,2020,2021,2022,2023,2024,2025,2026} else "2026-12-02-r1",identityVerified=year in VERIFIED,teams=teams,expectedSeats=len(teams),
                   sourceIds=list(dict.fromkeys(source_ids)),gaps=gaps)
        if year in (2020,2021,2023,2024,2025,2026,2027):
            key={2021:"2021-list",2027:"2027-register"}.get(year,f"{year}-retain")
            apply_table(event,page(key),key)
        if year in (2023,2024,2025,2026,2027):
            key=f"{year}-retain"
            retained(event,page(key),key)
        if year in (2020,2021):
            key=f"{year}-squadpdf"
            pdf_squads(event,pdf(key),key)
        if year==2015:
            retain_2015(event,page("2015-retain"))
        if year==2016:
            retain_2016(event,page("2016-retain"))
        if year==2014:
            retain_2014(event,page("2014-retain"))
        if year==2018:
            retain_2018(event,page("2018-retain"))
        if year in (2013,2019):
            key=f"{year}-retain"
            paired_retention(event,page(key),key)
        if year in (2014,2017,2019):
            key=f"{year}-pool"
            event["shortlist"]=html_shortlist(year,page(key),key)
            event["poolSize"]=len(event["shortlist"])
        if year==2017:
            by_code={t["code"]:t for t in teams}
            for row in table(page("2017-notice")):
                if len(row)==7 and row[0] in by_code:
                    code,spent,available,*_ = row
                    ledger(by_code[code],"2017-notice",660_000_000,int(spent.replace(",","")),int(available.replace(",","")))

        if year==2022:
            by_name={t["name"]:t for t in teams}
            by_name["Team Ahmedabad"]=by_name["Gujarat Titans"]
            primary={r[0]:r for r in table(page("2022-retain")) if len(r)==4 and r[0] and not r[1] and r[2]}
            rows=table(page("2022-list"))
            for r in rows:
                if len(r)!=4 or r[0] not in by_name: continue
                name,purse,slots,overseas=r
                cap=crore(90)
                debit=crore(primary[name][2]) if name in primary else cap-crore(purse)
                ledger(by_name[name],"2022-retain" if name in primary else "2022-list",
                       cap,debit,crore(purse),slots,overseas,
                       "Published retention debit" if name in primary else "Implied by published entrant balance")
            current=None
            for row in table(page("2022-retain")):
                if not row:
                    continue
                if row[0] in by_name:
                    current=by_name[row[0]]
                    current["contracts"]=[]
                elif not row[0] or row[0]=="Total":
                    current=None
                elif current is not None and len(row)==4 and row[1]:
                    current["contracts"].append(dict(name=row[0], source="2022-retain", fee=crore(row[1])))
            by_name["Gujarat Titans"]["contracts"]=[dict(name=n,source="2022-register") for n in ("Hardik Pandya","Rashid Khan","Shubman Gill")]
            by_name["Lucknow Super Giants"]["contracts"]=[dict(name=n,source="2022-register") for n in ("KL Rahul","Marcus Stoinis","Ravi Bishnoi")]
        if year==2012:
            code_map={t["code"]:t for t in teams}
            for code,team in code_map.items():
                amount=1_600_000 if code=="PWI" else 2_000_000
                source="2012-sahara" if code=="PWI" else "2012-rules"
                if code=="PWI":
                    team.update(auctionParticipation="withdrawn", participationSource=source)
                team.update(purse=amount,ledger=[dict(amount=amount,reason="Published allocation before bidding",source=source)])
            sales=[]
            for r in table(page("2012-results")):
                if len(r)==7 and r[0].isdigit():
                    sales.append(dict(player=r[1],team=code_map[r[6]]["id"],amount=int(r[5].replace(",","")),source="2012-results"))
            event.update(results=sales,resultCoverage="Published round-up table")
            event["shortlist"]=[dict(id="list-"+r[0],number=int(r[0]),name=" ".join(r[1:3]).strip(),
                country=r[3],role=r[4],reserve=int(r[6].replace(",",""))*1_000,source="2012-list")
                for r in table(page("2012-list")) if len(r)==7 and r[0].isdigit()]
            event["poolSize"]=len(event["shortlist"])
        if year==2018:
            event["shortlist"]=[dict(id="list-"+r[0],number=int(r[0]),set=r[2],name=" ".join(r[3:5]).strip(),
                country=r[5],role=r[6],category=r[8],reserve=int(r[9].replace(",",""))*100_000,source="2018-notice")
                for r in table(page("2018-notice")) if len(r)==10 and r[0].isdigit()]
            event["poolSize"]=len(event["shortlist"])
        if 2021<=year<=2026:
            key=f"results-{year}"
            teams_by_code={t["code"]:t["id"] for t in teams}
            teams_by_code["KXIP"]="punjab"
            sold=hydration(page(key),"soldPlayers")
            event.update(results=[dict(player=r["displayName"],team=teams_by_code[r["soldTeam"]["shortName"]],
                                       amount=crore(r["winningBid"]),source=key) for r in sold],
                         resultCoverage="Published sold-player list")
        if year in PDF_SHORTLISTS:
            key,count = PDF_SHORTLISTS[year]
            event["shortlist"] = pdf_shortlist(year,pdf(key),key,count)
            event["poolSize"] = count
        events.append(event)
    used={key for e in events for key in e["sourceIds"]}
    return dict(schema=1,asOf=max([observed]+[sources[key]["observed"] for key in used]),
                events=events,sources=[sources[key] for key in sorted(used)])


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("records",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--observed",required=True)
    args=parser.parse_args()
    catalog=normalize(args.records,args.observed)
    args.output.write_text(json.dumps(catalog,ensure_ascii=False,indent=2)+"\n")
