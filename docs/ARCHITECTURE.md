# Architecture

Go owns permissions, snapshots, legal value transitions and persistence. The TypeScript client sends a room version and a random request ID with each mutation. Historical edition objects carry the registry season, event ID and revision. Study rooms pin the serialized event. Diagnostic rooms pin a separate rules pack and optional model weights.

The historical import parser records official factual values and provenance. The validator checks referential integrity and exact arithmetic without a network dependency. The Python verifier checks independent published anchors, semantic mutations and persisted diagnostic commands. Diagnostic training and held-out evaluation run as a separate Go executable with disjoint scenario groups.

## Diagrams

| Topic | Editable | Rendered |
| --- | --- | --- |
| Product boundaries | [DOT](diagrams/system.dot) | [SVG](diagrams/system.svg) |
| Edition selection | [DOT](diagrams/edition.dot) | [SVG](diagrams/edition.svg) |
| Franchise identity | [DOT](diagrams/franchises.dot) | [SVG](diagrams/franchises.svg) |
| Purse ledger | [DOT](diagrams/ledger.dot) | [SVG](diagrams/ledger.svg) |
| Auction lifecycle | [DOT](diagrams/auction.dot) | [SVG](diagrams/auction.svg) |
| Increment oracle | [DOT](diagrams/increments.dot) | [SVG](diagrams/increments.svg) |
| Bot ownership | [DOT](diagrams/ownership.dot) | [SVG](diagrams/ownership.svg) |
| Concurrency | [DOT](diagrams/concurrency.dot) | [SVG](diagrams/concurrency.svg) |
| Persistence and recovery | [DOT](diagrams/persistence.dot) | [SVG](diagrams/persistence.svg) |
| Independent replay | [DOT](diagrams/replay.dot) | [SVG](diagrams/replay.svg) |
| Diagnostic learning | [DOT](diagrams/learning.dot) | [SVG](diagrams/learning.svg) |
| Distribution | [DOT](diagrams/distribution.dot) | [SVG](diagrams/distribution.svg) |

The [decision records](adr/README.md) describe the tradeoffs and constraints.
