type Kind = "mega" | "mini" | "inaugural" | "special" | "unverified";
type Source = { id: string; title: string; url: string; published?: string; observed: string; sha256?: string };
type Ledger = { reason: string; amount: number; source: string };
type Contract = { source?: string; fee?: number; capped?: boolean; name: string; overseas?: boolean; traded?: boolean };
type Team = { auctionParticipation?: string; participationSource?: string; id: string; name: string; code: string; source?: string; effective?: string; aliases?: string[]; purse?: number; rosterSlots?: number; overseasSlots?: number; rtmSlots?: number; rtmSource?: string; rtmExcludesCappedIndian?: boolean; ledger?: Ledger[]; contracts?: Contract[]; released?: Contract[] };
type Sale = { player: string; team: string; amount: number; source: string };
type ListedPlayer = { id:string; number:number; name:string; role:string; reserve:number; country:string; set?:string; category?:string; rtmCode?:string };
type Edition = {
  shortlist?: ListedPlayer[];
  id: string; season: number; date?: string; endDate?: string; venue?: string;
  auction_type: Kind; is_mega_auction: boolean | null; classification?: string;
  status: string; currency?: string; revision: string; expectedSeats: number;
  teams: Team[]; sourceIds: string[]; gaps: string[]; results?: Sale[];
  resultCoverage?: string; poolSize?: number; identityVerified: boolean;
};
type Catalog = { asOf: string; events: Edition[]; sources: Source[] };
type Seat = { id: string; name: string; code: string; role: string };
type Player = { id: string; name: string; role: string; set: string; reserve: number; overseas: boolean; rtmTeam?: string };
type Award = { player: string; price: number; role: string; overseas: boolean };
type AuctionTeam = { id: string; name: string; code: string; purse: number; roster: Award[] };
type Action = { kind: string; player: string; team?: string; price?: number };
type AuctionState = { phase: string; held: boolean; highTeam?: string; highPrice?: number; offer?: number; passed?: string[]; teams: AuctionTeam[]; history?: Action[] };
type Room = { id: string; version: number; pin: string; currency?: string; event?: Edition; sources?: Source[]; seats: Seat[]; state?: AuctionState; player?: Player; nextPrice?: number; you?: string; host: boolean; canClaim: boolean };
type Admission = { room: Room; credential: string; invite?: string };
type Command = { kind: string; team?: string; price?: number; steps?: number };

const main = document.querySelector<HTMLElement>("#main")!;
const nav = document.querySelector<HTMLElement>("#nav")!;
let catalog: Catalog;
let diagnostic = false;
let selected = Number(new URLSearchParams(location.search).get("season")) || 0;
let filter: "all" | "mega" | "mini" = "all";
let tab = "franchises";
let expanded = "";
let joinData: { id: string; invite?: string } | undefined;
let room: Room | undefined;
let archiveError = "";
let roomError = "";
let interval: number | undefined;
let pending = false;

type Child = Node | string | number | null | undefined;

function el<K extends keyof HTMLElementTagNameMap>(name: K, cls = "", ...children: Child[]): HTMLElementTagNameMap[K] {
  const node = document.createElement(name);
  if (cls) node.className = cls;
  for (const child of children) if (child !== null && child !== undefined) node.append(typeof child === "number" ? String(child) : child);
  return node;
}

function link(text: string, href: string, cls = ""): HTMLAnchorElement {
  const a = el("a", cls, text);
  a.href = href;
  return a;
}

function button(text: string, fn: () => void, cls = "button"): HTMLButtonElement {
  const btn = el("button", cls, text);
  btn.type = "button";
  btn.addEventListener("click", fn);
  return btn;
}

function attr<T extends HTMLElement>(node: T, key: string, value: string | boolean): T {
  node.setAttribute(key, String(value));
  return node;
}

function date(value?: string): string {
  if (!value) return "Date unverified";
  return new Intl.DateTimeFormat("en-GB", {day:"numeric", month:"short", year:"numeric", timeZone:"UTC"}).format(new Date(value+"T00:00:00Z"));
}

function money(value?: number, currency?: string): string {
  if (value === undefined || !currency) return "Unavailable";
  const sign = value < 0 ? "−" : "";
  const magnitude = Math.abs(value);
  if (currency === "USD") return sign + "$" + magnitude.toLocaleString("en-US");
  if (magnitude >= 10000000) return sign + "₹" + (magnitude / 10000000).toFixed(7).replace(/\.?0+$/, "") + " cr";
  if (magnitude >= 100000) return sign + "₹" + (magnitude / 100000).toFixed(5).replace(/\.?0+$/, "") + " lakh";
  return sign + "₹" + magnitude.toLocaleString("en-IN");
}

function badge(text: string, kind = ""): HTMLElement { return el("span", "badge "+kind, text); }

function source(id?: string, receipts = catalog.sources): HTMLElement | null {
  const s = receipts.find(value => value.id === id);
  if (!s) return null;
  const a = link(s.title, s.url);
  a.rel = "noreferrer";
  return a;
}

async function api<T>(url: string, body?: unknown, credential?: string): Promise<T> {
  const headers = new Headers();
  if (body !== undefined) headers.set("Content-Type", "application/json");
  if (credential) headers.set("Authorization", "Bearer " + credential);
  const result = await fetch(url, { method: body === undefined ? "GET" : "POST", headers, body: body === undefined ? undefined : JSON.stringify(body), signal: AbortSignal.timeout(7000) });
  if (!result.ok) {
    const json = await result.json().catch(() => ({})) as {error?: string};
    throw new Error(json.error ?? "Request failed (" + result.status + ")");
  }
  return await result.json() as T;
}

function archiveNav(): void {
  const archive = link("Auction archive", "/", "nav-link");
  if (!joinData) archive.setAttribute("aria-current", "page");
  nav.replaceChildren(archive);
  if (diagnostic) nav.append(button("Engine demo", () => { void create({diagnostic:true}); }, "button nav-link"));
}

function editionList(events: Edition[]): HTMLElement {
  const section = el("aside", "edition-list");
  const list = el("div", "editions");
  const filters = el("div", "filters");
  const active = events.filter(e => filter === "all" || e.auction_type === filter);
  for (const [kind, label] of [["all", "All"],["mega", "Mega"],["mini", "Mini"]] as const) {
    const item = button(label, () => {
      filter = kind;
      const matches = events.filter(e => kind === "all" || e.auction_type === kind);
      if (!matches.some(e => e.season===selected)) selected = matches[0]?.season ?? selected;
      renderArchive();
      document.querySelector<HTMLButtonElement>('.filter[aria-pressed="true"]')?.focus();
    }, "filter");
    filters.append(attr(item,"aria-pressed",filter === kind));
  }
  for (const e of active) {
    const href = "?season=" + e.season;
    const a = link("", href, "edition");
    a.append(el("span","edition-year",e.season),el("span","edition-caption",e.venue ?? "IPL"),
      badge(e.status==="scheduled"?"Scheduled":e.auction_type==="unverified"?"Unverified":e.auction_type,e.status==="scheduled"?"scheduled":e.auction_type));
    a.setAttribute("aria-current", String(e.season === selected));
    a.addEventListener("click", event => {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      selected=e.season; tab="franchises"; expanded=""; archiveError="";
      history.replaceState(null,"",href);
      renderArchive();
      document.querySelector<HTMLAnchorElement>('.edition[aria-current="true"]')?.focus();
    });
    list.append(a);
  }
  section.append(el("div","side-head",el("h2","","Editions"),filters),list);
  return section;
}

function stat(value: number | string, label: string): HTMLElement {
  return el("div","stat",el("strong","",value),el("small","",label));
}

function table(headers: string[], numeric: number[]): { frame: HTMLElement; body: HTMLTableSectionElement } {
  const header = el("tr");
  headers.forEach((label, i) => header.append(attr(el("th",numeric.includes(i) ? "amount" : "",label),"scope","col")));
  const body = el("tbody");
  return {frame:el("div","table-scroll",el("table","",el("thead","",header),body)),body};
}

function teamFacts(e: Edition, t: Team, receipts: Source[]): HTMLElement {
  const result = el("div","team-box",el("h3","","Pre-auction record"));
  if (t.auctionParticipation==="withdrawn") result.append(el("p","","Withdrew from this auction. ",source(t.participationSource,receipts)));
  if (t.effective) result.append(el("p","","Identity effective ",date(t.effective)));
  if (t.aliases?.length) result.append(el("p","","Earlier source labels · ",t.aliases.join(", ")));
  if (t.ledger?.length) {
    const ul = el("ul");
    t.ledger.forEach(l => ul.append(el("li","",l.reason," · ",money(l.amount,e.currency)," · ",source(l.source,receipts))));
    result.append(ul);
  } else result.append(el("p","","Verified purse breakdown unavailable."));
  if (t.rtmSlots !== undefined) result.append(el("p","","Published RTM allowance · ",t.rtmSlots,t.rtmExcludesCappedIndian ? " · Capped Indian players excluded" : ""," · ",source(t.rtmSource,receipts)));
  if (t.contracts?.length) {
    result.append(el("h3","","Published squad"));
    const list = el("ul");
    for (const c of t.contracts) list.append(el("li","",c.name,c.overseas ? " · Overseas" : "",c.traded ? " · Trade" : "",c.fee===undefined?"":" · Fee "+money(c.fee,e.currency),c.capped===false?" · Uncapped":""));
    result.append(list);
  } else result.append(el("p","","Published contract list unavailable in this record."));
  if (t.contracts?.[0]?.source) result.append(el("p","","Contract source · ",source(t.contracts[0].source,receipts)));
  if (t.released?.length) {
    const released=el("ul");
    for (const c of t.released) released.append(el("li","",c.name));
    result.append(el("h3","","Published releases"),released);
  }
  if (t.source) result.append(el("p","","Identity source · ",source(t.source,receipts)));
  return result;
}

function franchises(e: Edition, rerender = renderArchive, receipts = catalog.sources): HTMLElement {
  const {frame,body} = table(["Franchise","Starting purse","Slots","Overseas slots"],[1,2,3]);
  for (const t of e.teams) {
    const toggle = button("", () => {
      expanded = expanded===t.id ? "" : t.id;
      rerender();
      document.querySelector<HTMLButtonElement>('[data-team="'+t.id+'"]')?.focus();
    }, "team-toggle");
    toggle.append(el("span","team-code",t.code),el("span","",t.name));
    toggle.dataset.team = t.id;
    toggle.setAttribute("aria-expanded",String(expanded === t.id));
    body.append(el("tr","",el("td","",toggle),el("td","amount",money(t.purse,e.currency)),
      el("td","amount",t.rosterSlots ?? "—"),el("td","amount",t.overseasSlots ?? "—")));
    if (expanded===t.id) {
      const cell = el("td","",teamFacts(e,t,receipts));
      cell.colSpan = 4;
      body.append(el("tr","",cell));
    }
  }
  return frame;
}

function results(e: Edition): HTMLElement {
  if (!e.results?.length) return el("p","empty","Published sale entries are unavailable for this edition.");
  const {frame,body} = table(["Player","Franchise","Sale price"],[2]);
  const input = el("input");
  input.type="search"; input.placeholder="Search players or franchises";
  const label=attr(el("label","","Filter results"),"for","result-filter");
  input.id="result-filter";
  function refresh() {
    const q = input.value.trim().toLocaleLowerCase();
    const rows = [...(e.results ?? [])].sort((a,b)=>b.amount-a.amount).filter(r => {
      const t = e.teams.find(t => t.id===r.team);
      return (r.player+" "+t?.name+" "+t?.code).toLocaleLowerCase().includes(q);
    });
    body.replaceChildren();
    for (const r of rows) {
      const t=e.teams.find(t=>t.id===r.team);
      body.append(el("tr","",el("td","",r.player),el("td","",t?.code ?? r.team),el("td","amount",money(r.amount,e.currency))));
    }
    if (rows.length===0) body.append(el("tr","",attr(el("td","empty","No matching players."),"colspan","3")));
  }
  input.addEventListener("input",refresh); refresh();
  return el("div","",el("div","entry-tools",label,input),e.resultCoverage ? el("p","note",e.resultCoverage) : null,frame);
}

function shortlist(e: Edition): HTMLElement {
  if (!e.shortlist?.length) {
    return el("p","empty",e.poolSize ? e.poolSize+" listed players in the official announcement. Individual records are unavailable here." : "Verified shortlist records are unavailable.");
  }
  const {frame,body}=table(["List no.","Player","Country","Role","Set","Reserve"],[5]);
  const input=el("input");input.type="search";input.id="pool-filter";input.placeholder="Search players, roles or sets";
  const label=attr(el("label","","Filter shortlist"),"for",input.id);
  function refresh() {
    const value=input.value.trim().toLowerCase();
    const listed=(e.shortlist ?? []).filter(p=>[p.name,p.country,p.role,p.set].join(" ").toLowerCase().includes(value));
    body.replaceChildren();
    for (const p of listed) body.append(el("tr","",el("td","",p.number),el("td","",p.name,p.rtmCode ? el("small","player-meta","RTM · "+p.rtmCode) : null),el("td","",p.country),el("td","",p.role),
      el("td","",p.set??"—"),el("td","amount",money(p.reserve,e.currency))));
    if (!listed.length) body.append(el("tr","",attr(el("td","empty","No matching players."),"colspan","6")));
  }
  input.addEventListener("input",refresh);refresh();
  return el("div","",el("p","note","Published list order. Calling order may differ."),
    el("div","entry-tools",label,input),frame);
}

function sourcesPanel(e: Edition): HTMLElement {
  const list=el("ul","source-list");
  for (const id of e.sourceIds) {
    const row=catalog.sources.find(row=>row.id===id);
    if (row) list.append(el("li","",source(id),row.published ? " · "+date(row.published) : "",row.sha256 ? "" : " · bytes unavailable"));
  }
  const gaps=el("ul","gap-list");
  for (const gap of e.gaps) gaps.append(el("li","",gap));
  return el("div","",el("h3","note","Coverage gaps"),gaps,el("h3","note","Official records"),list,
    el("p","note","Revision "+e.revision),e.classification ? el("p","note",e.classification) : null);
}

function details(e: Edition): HTMLElement {
  const header=el("div","detail-head");
  const title=el("div","",badge(e.auction_type==="unverified"?"Type unverified":e.auction_type+" auction",e.auction_type),
    el("h2","","IPL "+e.season),
    el("p","note",date(e.date),e.endDate?" to "+date(e.endDate):"",e.venue?" · "+e.venue:""));
  const status=e.status==="scheduled"?"Scheduled":e.status==="unverified"?"Verification pending":"Archive only";
  const actions=el("div","actions",badge(status,e.status));
  if (e.identityVerified) actions.append(button("Open study room",()=>{ void create({event:e.id}); }));
  header.append(el("div","titlebar",title,actions),
    el("div","stats",stat(e.expectedSeats,"Franchises"),stat(e.results?.length ?? "—","Recorded sales"),stat(e.teams.filter(t=>t.purse!==undefined).length,"Published purses")),
    el("p","archive-note",e.status==="scheduled"?"This auction is scheduled. Results and strict bidding are unavailable.":"Strict bidding is unavailable. Review the edition’s sources and coverage gaps."));
  if (archiveError) header.append(attr(el("p","room-status",archiveError),"role","alert"));
  const tabs=attr(el("div","tabs"),"aria-label","Edition record");
  for (const [id,title] of [["franchises","Franchises"],["pool","Player pool"],["results","Historical results"],["sources","Sources & coverage"]] as const) {
    const b=button(title,()=>{tab=id;renderArchive();document.querySelector<HTMLButtonElement>('.tab[aria-pressed="true"]')?.focus();},"tab");
    tabs.append(attr(b,"aria-pressed",id===tab));
  }
  const contents=tab==="franchises" ? franchises(e) : tab==="results" ? results(e) : tab==="pool" ? shortlist(e) : sourcesPanel(e);
  return el("section","detail",header,tabs,el("div","detail-body",contents));
}

function renderArchive(): void {
  if (!catalog) return;
  const sorted=[...catalog.events].sort((a,b)=>b.season-a.season);
  const latest=sorted.find(e=>e.status!=="scheduled");
  const current=sorted.find(e=>e.season===selected) ?? latest;
  if (!current) return;
  selected=current.season;
  const hero=el("section","hero",el("div","hero-copy",el("span","eyebrow","Player auctions since 2008"),
    el("h1","","IPL auction",el("br"),"archive."),
    el("p","","Explore the franchises, starting purses and published results behind each edition.")));
  const previous = main.querySelector<HTMLElement>(".editions");
  const scrollTop = previous?.scrollTop ?? 0;
  const scrollLeft = previous?.scrollLeft ?? 0;
  main.replaceChildren(el("div","shell",hero,el("div","workspace",editionList(sorted),details(current))));
  const editions = main.querySelector<HTMLElement>(".editions");
  editions?.scrollTo(scrollLeft,scrollTop);
  archiveNav();
}

function saveAdmission(a: Admission): void {
  sessionStorage.setItem("bidcrease-key:"+a.room.id,a.credential);
  if (a.invite) sessionStorage.setItem("bidcrease-invite:"+a.room.id,a.invite);
  room=a.room; joinData={id:a.room.id};
  history.replaceState(null,"","#room/"+a.room.id);
  startPolling(); renderRoom();
}

async function create(payload: { event?: string; diagnostic?: boolean }): Promise<void> {
  if (pending) return;
  pending=true;
  try { saveAdmission(await api<Admission>("/api/rooms",payload)); }
  catch (error) { archiveError=String(error); if (room) { roomError=archiveError; renderRoom(); } else renderArchive(); }
  finally { pending=false; }
}

function requestId(): string {
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), b=>b.toString(16).padStart(2,"0")).join("");
}

async function update(payload: {claim?: string; command?: Command}): Promise<void> {
  if (!room || pending) return;
  const id=room.id;
  const key=sessionStorage.getItem("bidcrease-key:"+id) ?? "";
  pending=true; roomError="";
  try { room=await api<Room>("/api/rooms/"+id+"/update",{version:room.version,request:requestId(),...payload},key); }
  catch (e) { roomError=e instanceof Error ? e.message : String(e); }
  finally { pending=false; renderRoom(); }
}

function commandButton(label: string, kind: string, team?: string, price?: number): HTMLElement {
  return button(label,()=>void update({command:{kind,team,price,steps:price?1:undefined}}),
    kind==="bid" || kind==="start" ? "button primary" : "button");
}

function engineState(r: Room): HTMLElement {
  const state=r.state!;
  const p=r.player;
  const pane=el("section","panel",el("h3","",p?.name ?? (state.phase==="complete"?"Final rosters":"Auction controls")));
  if (p) {
    pane.append(el("p","note",p.set+" · "+p.role+(p.overseas?" · Overseas":"")),
      el("div","meter",el("span","","Reserve · ",money(p.reserve,r.currency)),
        el("span","","Leading bid · ",state.highPrice?money(state.highPrice,r.currency):"None"),
        state.offer ? el("span","","Matching price · ",money(state.offer,r.currency)) : null));
  }
  const command=el("div","actions live");
  if (r.host) {
    if (state.phase==="lobby") command.append(commandButton("Start auction","start"));
    if (state.phase==="review") command.append(commandButton("Recall unsold","recall"),commandButton("Finish auction","finish"));
    if (p) command.append(state.held?commandButton("Resume","resume"):commandButton("Hold","hold"));
    if (state.phase==="open" && !state.held) {
      command.append(commandButton("Hammer","hammer"));
      if (!state.highTeam) command.append(commandButton("Withdraw lot","withdraw"));
    }
  }
  if (r.you && p && !state.held) {
    if (state.phase==="open" && state.highTeam!==r.you && !state.passed?.includes(r.you)) {
      if (r.nextPrice) command.append(commandButton("Bid "+money(r.nextPrice,r.currency),"bid",r.you,r.nextPrice));
      command.append(commandButton("Pass","pass",r.you));
    }
    if ((state.phase==="rtm" || state.phase==="rtm-final") && p.rtmTeam===r.you) {
      command.append(commandButton("Match","match",r.you),commandButton("Decline","decline",r.you));
    }
    if (state.phase==="counter" && state.highTeam===r.you) {
      if (r.nextPrice) command.append(commandButton("Raise final price","counter",r.you,r.nextPrice));
      command.append(commandButton("Stand","stand",r.you));
    }
  }
  pane.append(command);
  const summary=el("div","");
  for (const t of state.teams) {
    const row=el("p","note",t.name," · ",money(t.purse,r.currency)," · ",t.roster.length," players");
    if (t.roster.length) row.append(" · "+t.roster.map(a=>a.player+" ("+money(a.price,r.currency)+")").join(", "));
    summary.append(row);
  }
  pane.append(summary);
  const log=el("ol","history");
  for (const entry of (state.history ?? []).slice(-40).reverse()) {
    log.append(el("li","note",entry.kind+" · "+entry.player,entry.team?" · "+entry.team:"",entry.price?" · "+money(entry.price,r.currency):""));
  }
  if (log.childElementCount) pane.append(el("h3","note","Accepted history"),log);
  return pane;
}

function seatsPanel(r: Room): HTMLElement {
  const list=el("ul","seats");
  for (const seat of r.seats) {
    const team=r.event?.teams.find(t=>t.id===seat.id);
    const name=el("div","",el("span","team-code",seat.code)," ",seat.name);
    const role=badge(r.you===seat.id?"You":r.event && seat.role==="Bot"?"Open":seat.role);
    const action=r.canClaim&&!r.you&&seat.role==="Bot"&&(!r.state||r.state.phase==="lobby") ?
      button("Claim "+seat.code,()=>void update({claim:seat.id})) : role;
    list.append(el("li","",name,action));
    if (team?.purse!==undefined && r.you===seat.id) list.append(el("li","note",money(team.purse,r.event?.currency)));
  }
  return el("aside","panel",el("h3","","Franchise seats"),list);
}

function renderRoom(): void {
  if (!room) return;
  const r=room;
  const section=el("div","shell room");
  const title=r.event?"IPL "+r.event.season+" study room":"Auction engine demo";
  const back=r.event ? "/?season="+r.event.season : "/";
  section.append(el("div","detail-head",el("div","titlebar",el("div","",badge(r.event?"Study room":"Synthetic diagnostic",r.event?"blocked":"mini"),
    el("h2","",title)),link("Back to archive",back,"button"))));
  if (r.host) {
    const invite=sessionStorage.getItem("bidcrease-invite:"+r.id);
    if (invite) {
      const url=new URL("/#room/"+r.id+"/"+invite,location.origin).href;
      const input=el("input");input.readOnly=true;input.value=url;input.setAttribute("aria-label","Room invite link");
      const copy=button("Copy invite",()=>{ void navigator.clipboard?.writeText(url).catch(()=>input.select()); input.select(); });
      section.append(el("div","invite-box",input,copy));
    }
  }
  section.append(attr(el("p","room-status",roomError),"role","status"));
  const left=el("div");
  if (r.event) {
    const text=el("section","panel",el("h3","","Edition records"));
    text.append(el("p","note room-help","Strict bidding is unavailable for this edition. Select a franchise to inspect this pinned snapshot."),
      franchises(r.event,renderRoom,r.sources ?? []));
    if (!r.sources?.length) text.append(el("p","note","This room predates pinned source receipts."));
    text.append(el("p","note","Snapshot "+r.pin.slice(0,16)));
    left.append(text);
  } else left.append(engineState(r));
  section.append(el("div","room-grid",left,seatsPanel(r)));
  main.replaceChildren(section); archiveNav();
}

function startPolling(): void {
  if (interval!==undefined) clearInterval(interval);
  interval=window.setInterval(()=>{
    const old=room;
    if (!old || pending || document.hidden) return;
    const key=sessionStorage.getItem("bidcrease-key:"+old.id) ?? "";
    if (!key) return;
    void api<Room>("/api/rooms/"+old.id,undefined,key).then(next=>{
      if (!pending && room?.id===old.id && next.version>room.version) {
        room=next;
        if (main.contains(document.activeElement) && document.activeElement instanceof HTMLButtonElement) {
          const focusLabel=document.activeElement.textContent;
          renderRoom();
          Array.from(main.querySelectorAll("button")).find(b=>b.textContent===focusLabel)?.focus({preventScroll:true});
        } else if (!(document.activeElement instanceof HTMLInputElement)) renderRoom();
      }
    }).catch(()=>{ /* Retain the last successful view during short disconnects. */ });
  },850);
}

async function openRoute(): Promise<void> {
  if (interval!==undefined) clearInterval(interval);
  const match=location.hash.match(/^#room\/([a-f0-9]{12})(?:\/([a-f0-9]{48}))?$/);
  if (!match?.[1]) { room=undefined; joinData=undefined; renderArchive(); return; }
  const id=match[1];
  const invite=match[2];
  joinData={id,invite};
  try {
    const key=sessionStorage.getItem("bidcrease-key:"+id);
    if (key) {
      room=await api<Room>("/api/rooms/"+id,undefined,key);
      history.replaceState(null,"","#room/"+id);
      startPolling();renderRoom();
    } else if (invite) saveAdmission(await api<Admission>("/api/rooms/"+id+"/join",{invite}));
    else throw new Error("Open the full invite link to join this room.");
  } catch (error) {
    main.replaceChildren(el("div","shell room",el("h2","","Room unavailable"),
      el("p","empty",error instanceof Error ? error.message : String(error)),link("Auction archive","/","button")));
    archiveNav();
  }
}

async function boot(): Promise<void> {
  try {
    const [data, modes]=await Promise.all([api<Catalog>("/api/catalog"),api<{diagnostic:boolean}>("/api/modes")]);
    catalog=data;diagnostic=modes.diagnostic;
    window.addEventListener("hashchange",()=>{ void openRoute(); });
    await openRoute();
  } catch (error) { main.replaceChildren(el("p","shell empty","Could not load auction records. "+String(error))); }
}
void boot();
