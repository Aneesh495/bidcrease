const { chromium } = require("playwright");
const { spawn } = require("node:child_process");
const fs = require("node:fs/promises");
const path = require("node:path");
const assert = require("node:assert/strict");

const port = process.env.BIDC_PORT || "8093";
const origin = "http://127.0.0.1:" + port;
const out = process.env.BIDC_PLAYTEST_DIR || ".build/playtest";
const executable = process.argv[2];
const observations = [];
let processLog = "";
const wait = ms => new Promise(resolve => setTimeout(resolve, ms));

async function ready() {
  for (let tries = 0; tries < 40; tries++) {
    const response = await fetch(origin + "/api/modes").catch(() => null);
    if (response && response.ok) return;
    await wait(150);
  }
  throw new Error("server did not listen: " + processLog);
}

async function visible(locator) { await locator.waitFor({ state: "visible", timeout: 6500 }); }
async function log(kind, details) { observations.push({ kind, ...details }); }

async function study(browser, year, first, second, count) {
  const one = await browser.newContext({ viewport: { width: 1440, height: 1024 } });
  const two = await browser.newContext({ viewport: { width: 390, height: 844 } });
  try {
    const host = await one.newPage();
    const guest = await two.newPage();
    await host.goto(origin + "/?season=" + year);
    await host.getByRole("button", { name: "Open study room" }).click();
    const invite = host.getByRole("textbox", { name: "Room invite link" });
    await visible(invite);
    await host.getByRole("button", { name: "Claim " + first, exact: true }).click();
    await visible(host.getByText("You", { exact: true }));
    await guest.goto(await invite.inputValue());
    await guest.getByRole("button", { name: "Claim " + second, exact: true }).click();
    await visible(guest.getByText("You", { exact: true }));
    await guest.reload();
    await visible(guest.getByText("You", { exact: true }));
    const seats = host.locator(".seats > li:not(.note)");
    assert.equal(await seats.count(), count);
    await visible(host.locator(".seats").getByText("Human", { exact: true }));
    assert.equal(await host.getByRole("button", { name: "Hammer" }).count(), 0);
    if (year === 2012) {
      await visible(host.locator(".seats").getByText("Withdrawn", { exact: true }));
      assert.equal(await guest.locator(".seats").getByText("Open", { exact: true }).count(), 6);
      await host.screenshot({ path: path.join(out, "study-2012.png"), fullPage:true, mask:[invite], maskColor:"#19241b" });
    }
    const roomID = host.url().split("/").at(-1);
    await log("study_room", { year, seats: count, first, second, rejoined: true, roomID });
  } finally { await one.close(); await two.close(); }
}

async function engine(browser) {
  const one = await browser.newContext();
  const two = await browser.newContext();
  try {
    const host = await one.newPage();
    const guest = await two.newPage();
    await host.goto(origin);
    await host.getByRole("button", { name: "Engine demo" }).click();
    const invite = host.getByRole("textbox", { name: "Room invite link" });
    await visible(invite);
    await host.getByRole("button", { name: "Claim A", exact: true }).click();
    await visible(host.getByText("You", { exact: true }));
    await guest.goto(await invite.inputValue());
    await guest.getByRole("button", { name: "Claim B", exact: true }).click();
    await visible(guest.getByText("You", { exact: true }));
    await visible(host.locator(".seats").getByText("Human", { exact: true }));
    await host.getByRole("button", { name: "Start auction" }).click();
    await visible(host.getByRole("heading", { name: "Player 01" }));
    for (let lot=1; lot<=5; lot++) {
      await visible(host.getByRole("heading", { name: "Player 0"+lot }));
      await wait(900);
      const bid = host.getByRole("button", { name: /^Bid \$/ });
      if (await bid.isVisible()) { await bid.click(); await wait(300); }
      for (let attempt=0; attempt<4; attempt++) {
        const hammer = host.getByRole("button", { name: "Hammer", exact: true });
        if (!await hammer.isVisible()) break;
        await hammer.click();
        await wait(450);
        if (!(await host.getByRole("heading", { name: "Player 0"+lot }).isVisible())) break;
      }
      for (let attempt=0; attempt<4; attempt++) {
        const declineHost=host.getByRole("button", { name: "Decline", exact: true });
        const declineGuest=guest.getByRole("button", { name: "Decline", exact: true });
        if (await declineHost.isVisible()) await declineHost.click();
        else if (await declineGuest.isVisible()) await declineGuest.click();
        if (!(await host.getByRole("heading", { name: "Player 0"+lot }).isVisible())) break;
        await wait(350);
      }
    }
    await host.getByRole("button", { name: "Finish auction" }).click();
    await visible(host.getByRole("heading", { name: "Final rosters" }));
    const roomID = host.url().split("/").at(-1);
    await host.screenshot({ path:path.join(out,"diagnostic-final.png"), fullPage:true, mask:[invite],maskColor:"#19241b" });
    await log("completed_diagnostic", { lots:5, roomID });
  } finally { await one.close(); await two.close(); }
}

async function run() {
  if (!executable) throw new Error("Supply the compiled Bidcrease binary.");
  await fs.mkdir(out, { recursive:true });
  const roomDir = await fs.mkdtemp(path.resolve(out,"rooms-"));
  const server=spawn(executable,["-addr","127.0.0.1:"+port,"-rooms",roomDir,"-diagnostic","data/diagnostic.json","-bidder","data/diagnostic-model.json"],{stdio:["ignore","pipe","pipe"]});
  server.stdout.on("data",b=>processLog+=String(b));
  server.stderr.on("data",b=>processLog+=String(b));
  let browser;
  try {
    await ready();
    browser=await chromium.launch({ executablePath: process.env.BIDC_CHROME || undefined,headless:true });
    const page=await browser.newPage({viewport:{width:1440,height:1024}});
    const pageErrors=[];
    page.on("pageerror",error=>pageErrors.push(error.message));
    await page.goto(origin);
    await visible(page.getByRole("heading",{name:"IPL 2026"}));
    await page.screenshot({path:path.join(out,"archive-desktop.png")});
    const response=await fetch(origin+"/api/catalog");
    const catalog=await response.json();
    for (const edition of catalog.events) {
      await page.goto(origin+"/?season="+edition.season);
      await visible(page.getByRole("heading",{name:"IPL "+edition.season,exact:true}));
      assert.equal(await page.locator("tbody tr").count(),edition.expectedSeats);
      await log("edition_render",{year:edition.season,seats:edition.expectedSeats});
    }
    await page.getByRole("button",{name:"Mega",exact:true}).click();
    assert.equal(await page.locator(".edition").count(),5);
    await page.goto(origin+"/?season=2025");
    await page.getByRole("button",{name:"PBKS Punjab Kings",exact:true}).click();
    await visible(page.getByText("Published squad",{exact:true}));
    await page.getByRole("button",{name:"Historical results",exact:true}).click();
    await page.getByRole("searchbox",{name:"Filter results"}).fill("Rishabh Pant");
    await visible(page.getByRole("cell",{name:"₹27 cr",exact:true}));
    assert.equal(await page.locator("tbody tr").count(),1);
    await page.getByRole("button",{name:"Player pool",exact:true}).click();
    await page.getByRole("searchbox",{name:"Filter shortlist"}).fill("Rishabh Pant");
    await visible(page.getByText("RTM · DC",{exact:true}));
    await visible(page.getByRole("cell",{name:"₹2 cr",exact:true}));
    assert.equal(await page.locator("tbody tr").count(),1);
    await page.goto(origin+"/?season=2027");
    await visible(page.getByRole("row").filter({hasText:"Mumbai Indians"}).getByRole("cell",{name:"₹30.25 cr",exact:true}));
    await page.goto(origin+"/?season=2015");
    await page.getByRole("button",{name:"MI Mumbai Indians",exact:true}).click();
    await visible(page.getByText("Published releases",{exact:true}));
    await visible(page.getByText("Zaheer Khan",{exact:true}));
    await page.goto(origin+"/?season=2012");
    await page.getByRole("button",{name:"Player pool",exact:true}).click();
    await page.getByRole("searchbox",{name:"Filter shortlist"}).fill("Jadeja");
    await visible(page.getByRole("cell",{name:"$100,000",exact:true}));
    assert.equal(await page.locator("tbody tr").count(),1);
    await page.setViewportSize({width:390,height:844});
    await page.goto(origin+"/?season=2026");
    await visible(page.getByRole("heading",{name:"IPL 2026",exact:true}));
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),390);
    await page.keyboard.press("Tab");
    assert.equal(await page.evaluate(()=>document.activeElement.textContent),"Skip to content");
    await page.screenshot({path:path.join(out,"archive-mobile.png"),fullPage:true});
    await study(browser,2012,"CSK","KKR",9);
    await study(browser,2021,"CSK","PBKS",8);
    await study(browser,2022,"GT","LSG",10);
    await engine(browser);
    assert.deepEqual(pageErrors,[]);
  } finally {
    await browser?.close();
    server.kill("SIGTERM");
    await fs.writeFile(path.join(out,"browser-observations.json"),JSON.stringify(observations,null,2)+"\n");
    await fs.writeFile(path.join(out,"server.log"),processLog);
  }
  console.log(JSON.stringify({observations:observations.length,artifacts:out}));
}
run().catch(error=>{ console.error(error); process.exitCode=1; });
