# Walkthroughs

## 2012 CSK and KKR

Select IPL 2012 and inspect the CSK and PWI rows. The published allocation appears in USD. Open a study room, claim CSK, then paste the invite in a separate browser session and claim KKR. Reload the second browser to see the same ownership. The [browser test](../tools/playtest.cjs) exercises two isolated contexts. [Withdrawal notice](https://www.bcci.tv/news/article/bcci-to-contact-sahara-on-withdrawal)

## Punjab and the 2022 entrants

In IPL 2021, open the PBKS row to see the dated identity and the KXIP source alias. In IPL 2022, inspect GT and LSG for their player picks and remaining purses. The [importer](../tools/import_catalog.py) keeps event labels distinct from source aliases. [2021 shortlist](https://www.iplt20.com/news/article/vivo-ipl-2021-player-auction-list-announced) · [2022 shortlist](https://www.iplt20.com/news/article/ipl-2022-player-auction-list-announced)

## Diagnostic engine and replay

In Engine demo, claim A and invite a second browser to claim B. C uses the pinned model. Start, inspect the reserve and next price, and bid or pass. The host calls the hammer, and the eligible franchise can resolve an offered match. Finish after the last lot and inspect the awards. Use `make replay ROOM_FILE=/path/to/room.json` to verify the [persisted journal](../internal/room/store.go) independently.

## Interrupted or contested action

Competing requests for one version are ordered before publication. One is accepted. The other receives a conflict and can reload to read the committed state. After a restart, the accepted commands recreate the same snapshot and seats. These paths are exercised by the [restart tests](../internal/room/store_test.go).

Keep the runtime directory intact when restarting. A damaged journal causes a startup error with the relevant filename. Preserve the original and restore a verified backup. A new empty runtime directory can run a separate demo while the damage is investigated.
