# Bidcrease

Bidcrease is an IPL player auction archive with invite-based study rooms and an original diagnostic auction engine. It covers 20 seasons, from the inaugural 2008 edition through the scheduled 2027 auction. The archive includes 697 published sales, 4,839 shortlist entries across 12 seasons, and 134 source-linked purse rows.

[Preview release](https://github.com/Aneesh495/bidcrease/releases) · [Archive screenshot](evidence/preview/archive.png) · [Year-by-year audit](docs/COVERAGE.md) · [Build status](docs/BUILD_STATUS.md)

## Run locally

Use Go 1.25, Node 24, npm, and Python 3.11 or newer. Graphviz renders the diagrams. Install Chromium for the browser playtest.

```sh
npm ci
make bootstrap
make demo
```

Open http://127.0.0.1:8080. Pick an edition and choose **Open study room** to inspect its record with a friend. Use two browser profiles on the same machine for an initial run. For multiple machines, start the service with an explicit reachable bind address using a trusted network or HTTPS reverse proxy.

Choose **Engine demo** to run the synthetic diagnostic auction. Claim a seat, invite a second browser, and start. The host calls the hammer. An unclaimed seat uses the pinned diagnostic model.

## Check results

```sh
make test stress season-audit
make season EVENT=2012
npx playwright install chromium
make playtest
make arena OUT=.build/arena-01
python3 tools/verify_arena.py .build/arena-01/diagnostics
make release
```

Study rooms are available for sourced franchise sets. Strict historical bidding is blocked for every edition pending complete official auction procedures and source reconciliation. See [walkthroughs](docs/WALKTHROUGHS.md), [architecture and diagrams](docs/ARCHITECTURE.md), [data provenance](docs/DATA.md) and [experiment protocol](docs/EXPERIMENT_PLAN.md).
