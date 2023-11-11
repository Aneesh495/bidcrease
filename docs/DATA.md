# Data and source protocol

[Acquisition receipts](../data/acquisition.json) record requested and effective official URLs, byte counts, failures and successful SHA-256 values. [The catalog](../data/catalog.json) contains normalized factual fields. The importer accepts a directory holding the unofficially cached bytes and their matching acquisition manifest.

```sh
python3 tools/import_catalog.py /path/to/frozen-records /tmp/bidcrease-catalog.json --observed 2026-12-02
```

The parser uses exact decimal conversion of crore and lakh into rupees. The 2012 list gives reserves in thousands of USD. Its sale rows show exact dollars, excluding any confidential tie-break consideration. The 2018 list includes sets and reserve price. These lists use published row order. An auctioneer's actual calling order needs separate evidence. Archive sale objects contribute the player's name, franchise and final price. Player serial IDs identify entries within a particular revision.

## Source conflicts

- The 2012 governing announcement gives a general USD 2 million allocation. The day-of notice records USD 1.6 million for Pune and its withdrawal. A later agreement reactivated it. The study view has nine named season franchises and identifies the withdrawn seat. [Initial rules](https://www.bcci.tv/news/article/ipl-returns-to-home-away-format) · [Withdrawal](https://www.bcci.tv/news/article/bcci-to-contact-sahara-on-withdrawal) · [Agreement](https://www.bcci.tv/news/article/bcci-sahara-reach-agreement)
- The 2021 contracts reflect the January 20 retention list. The February shortlist contains newer aggregate figures and still uses KXIP. The franchise renamed itself before auction day. [January retentions](https://www.iplt20.com/news/article/ipl-2021-player-retentions-list) · [February shortlist](https://www.iplt20.com/news/article/vivo-ipl-2021-player-auction-list-announced) · [Franchise rename](https://www.punjabkingsipl.in/news/kings-xi-punjab-is-now-punjab-kings)
- In 2022, eight returning franchises had published debits. A January notice names the six entrant selections. Remaining entrant purses are published. Gujarat adopted its name between the February shortlist and the auction. [Entrant picks](https://www.iplt20.com/news/article/1214-players-register-for-ipl-2022-player-auction) · [Franchise announcement](https://www.gujarattitansipl.com/news/ahmedabad-ipl-franchise-named-the-gujarat-titans)
- The 2025 archive metadata contained a contradictory year. Its rendered summary and contemporaneous shortlist place the auction on November 24 and 25, 2024. Punjab’s INR 120 crore allocation minus INR 9.5 crore of published retention deductions yields INR 110.5 crore. [Shortlist](https://www.iplt20.com/news/article/tata-ipl-2025-player-auction-list-announced) · [Retentions](https://www.iplt20.com/news/article/tata-ipl-2025-player-retentions-list-announced)
- The 2026 auction was held on December 16, 2025. The 2027 auction is scheduled for December 16, 2026. In 2027, the dated retention table and current overview publish different Mumbai balances. The archive displays the dated snapshot and flags the discrepancy. [2026 notice](https://www.iplt20.com/news/article/tata-ipl-2026-player-retentions-announced) · [2027 notice](https://www.iplt20.com/news/article/tata-ipl-2027-player-retentions-announced) · [2027 archive](https://www.iplt20.com/auction/2027)

## Usage and rights

Official articles, company names and marks retain their respective rights. The software uses descriptive names and avoids team logos. Source HTML and official PDFs are excluded from distribution. The generated cover depicts no specific stadium. Bidcrease has no code dependency on IPL Decision Lab, whose current features address match forecasts and chase replays.
