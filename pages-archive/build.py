"""Build the original read-only archive, without any room/backend code."""
import json
from pathlib import Path
import shutil
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build-archive"
OUT.mkdir(exist_ok=True)
src = (ROOT / "web/app.ts").read_text()


def once(text, old, new=""):
    if text.count(old) != 1:
        raise ValueError(f"Original archive boundary changed: {old[:80]}")
    return text.replace(old, new, 1)


# Keep the archive's actual rendering, currency formatting, filtering and records.
# Cut the private-room declarations, command handlers and credential-bearing API.
prefix, marker, _ = src.partition("function saveAdmission(")
assert marker
start, stop = prefix.index("type Seat ="), prefix.index("const main =")
prefix = prefix[:start] + prefix[stop:]
for line in (
    "let diagnostic = false;\n",
    "let joinData: { id: string; invite?: string } | undefined;\n",
    "let room: Room | undefined;\n",
    "let roomError = \"\";\n",
    "let interval: number | undefined;\n",
    "let pending = false;\n",
):
    prefix = once(prefix, line)
start, stop = prefix.index("async function api<"), prefix.index("function editionList(")
prefix = prefix[:start] + """function archiveNav(): void {
  const archive = link("Auction archive", "./", "nav-link");
  archive.setAttribute("aria-current", "page");
  nav.replaceChildren(archive);
}
""" + prefix[stop:]
prefix = once(prefix, '  if (e.identityVerified) actions.append(button("Open study room",()=>{ void create({event:e.id}); }));\n')
prefix = once(prefix, 'el("span","eyebrow","Player auctions since 2008")', 'el("span","eyebrow","Read-only archive · "+catalog.asOf)')
prefix += """
async function boot(): Promise<void> {
  try {
    const response = await fetch("./catalog.json");
    if (!response.ok) throw new Error("Catalog unavailable");
    catalog = await response.json() as Catalog;
    renderArchive();
  } catch (error) {
    main.replaceChildren(el("p","shell empty","Could not load auction records. "+String(error)));
  }
}
void boot();
"""
assert all(word not in prefix for word in ("/api/rooms", "Authorization", "sessionStorage", "credential", "study room", "saveAdmission"))
(OUT / "app.ts").write_text(prefix)

catalog = json.loads((ROOT / "data/catalog.json").read_text())
assert len(catalog["events"]) == 20
assert len({e["season"] for e in catalog["events"]}) == len(catalog["events"])
assert all(urlsplit(s["url"]).scheme in ("http", "https") and urlsplit(s["url"]).netloc
           for s in catalog["sources"] if s.get("url"))
shutil.copyfile(ROOT / "data/catalog.json", OUT / "catalog.json")
html = (ROOT / "web/index.html").read_text()
for name in ("icon.svg", "styles.css", "app.js"):
    html = html.replace(f'"/{name}"', f'"./{name}"')
html = once(html, 'href="/" aria-label="Bidcrease home"', 'href="./" aria-label="Bidcrease home"')
html = once(html, 'IPL Auction Archive</span>', 'IPL Auction Archive · read-only</span>')
(OUT / "index.html").write_text(html)
css = (ROOT / "web/styles.css").read_text()
(OUT / "styles.css").write_text(once(css, 'url("/ground.jpg")', 'url("./ground.jpg")'))
for name in ("icon.svg", "ground.jpg"):
    shutil.copyfile(ROOT / "web" / name, OUT / name)
print("Original archive renderer preserved; 20 source-linked editions; no room or credential code.")
