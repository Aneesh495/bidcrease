# Bidcrease preview package

Extract the complete archive to a folder. Open a terminal inside that folder and run the bundled executable on its named operating system and architecture.

```sh
./bidcrease -diagnostic data/diagnostic.json -bidder data/diagnostic-model.json
```

Open http://127.0.0.1:8080 for the historical archive and synthetic multiplayer demo. Room files are stored in the runtime directory next to the program.

The preview has no strict historical auction rooms. The synthetic diagnostic exercises the auction engine and trained bidder. The source and coverage notes are in the [Bidcrease repository](https://github.com/Aneesh495/bidcrease).

For repeatable preview ZIPs from identical inputs, set `SOURCE_DATE_EPOCH` to a
Unix timestamp in seconds before running the packager. This normalizes ZIP
timestamps to UTC without changing member permissions. ZIP timestamps have
two-second resolution and dates before 1980 use the format's minimum date.
