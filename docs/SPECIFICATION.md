# Runtime contracts

A season is an IPL season key. The event has its own key, host-city date or range and official-record revision. A room session has its own ID. New study rooms pin the serialized event and its source receipts together by SHA-256. Legacy study rooms retain their original event hash and display unavailable source links when the journal predates receipts. Diagnostic rooms pin the exact diagnostic pack. The 2027 record includes the December 3 official shortlist and still reflects a pre-auction snapshot.

Prices and purses are integral whole USD or INR. A first bid equals the reserve. Each subsequent step uses the greatest band threshold at or below the current price. A requested price and step count must agree. Capacity and purse checks run at bid and award. The analytical 2014 calculation uses rational shares for tied retention fees.

- `GET /api/catalog` returns the archive and sources.
- `POST /api/rooms` accepts an event ID or diagnostic flag. Study rooms require verified franchise identity. A strict request returns 422 until source admission.
- `POST /api/rooms/{id}/join` exchanges a private invite for a distinct credential.
- `GET /api/rooms/{id}` requires a valid bearer and returns the pinned current view.
- `POST /api/rooms/{id}/update` takes the expected version, request ID and one action. A stale mutation returns 409.

The invite is passed in the browser URL fragment and exchanged explicitly. Credentials are held in session storage so a reload of the same browser session reconnects. Headers and request bodies are bounded. The process caps open rooms at 128, room entries at 8,000, stored documents at 8 MiB and HTTP reads at ten seconds. The deployable preview targets one process and one trusted local volume.

Humans and bots use the same reducer. Only the manager may submit their franchise action. The host calls the hammer. A direct match awards at the current offer. The synthetic winner-response mode permits a separately persisted response before final match or decline. Hold blocks mutation until resume. Unsold review allows bounded recalls. Withdrawal leaves the lot outside the remaining pool.

Check a study journal with `python3 tools/verify.py study ROOM_JSON --catalog TRUSTED_CATALOG_JSON`. Use the catalog revision the room was created from. Diagnostic journals still use `make replay ROOM_FILE=ROOM_JSON`.
