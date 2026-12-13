# Mission, economy and equipment planning

All operations are offline and read-only except explicitly saving a draft in the graphical editor. Estimates depend on player-supplied information. No contracts accepted, equipment purchased, or controls sent.

## Mission shortlist and profession planning

`/mission-shortlist salvage | 4.10.3-LIVE.13165946 | Stanton | 0`

Exact version, released/legal flags and named system filter; use `any` for no system filter. Enter crime stat 0–5 and optional local numeric faction standing via `/standing-set`. Standing must use the source's scale. The report shows the UUID, minimum reward and its currency, time-to-complete field as a deadline (not predicted duration), and recorded entry cost. Missing standing bounds, prerequisites, chain and once-only completion are unresolved, not eligibility confirmation. Dictionary upper tiers are not treated as numeric ceilings. Candidate ranking prioritizes nonblocked checks and known UEC rewards. At most 20 displayed; counts cover all matched records. Keyword matches may include mentions of salvage in other professions. No live contract availability inferred.

`/profession-plan salvage | Vulture` combines stock readiness, profession checklists and practice guidance. It does not establish suitability for a particular contract or actual fitted equipment.

## Travel-aware mission chaining

`/mission-chain` followed by one JSON object (single line):

```json
{"start":"A","minutes":40,"return":true,"legs":[["B","A",5],["C","A",8]],"tasks":[{"name":"Delivery","origin":"A","destination":"B","minutes":10,"net":10000,"requires":[],"confirmed":true},{"name":"Recovery","origin":"B","destination":"C","minutes":12,"net":14000,"requires":["Delivery"],"confirmed":true}]}
```

Exact subset/last-task dynamic programming for at most 12 tasks and 12 locations; shortest entered directed repositioning times; optional return. Prerequisites must be fulfilled within this plan. Reject cycles, unknown prerequisites and duplicate edges. Unconfirmed tasks excluded. Net income is entered after all estimated expenses; task minutes include its own travel. Deadhead travel is modeled as time only; include its estimated costs in task net inputs if relevant. No automatic mission reward, fuel, reputation or travel graph claims. This is a sequential itinerary, not simultaneous contract scheduling.

## Cargo basket

`/cargo-basket {"capacity":5,"budget":30,"fees":2,"items":[{"name":"A","buy":10,"sell":20,"stock":5,"demand":5},{"name":"B","buy":4,"sell":9,"stock":5,"demand":5}]}`

Exact search up to 100,000 combinations, eight commodities, integer SCU and aUEC prices. Assumes a common manually verified purchase/sale pair, capacity and stock/demand limits; includes one fixed trip fee and shared budget. Ties prefer lower purchase cost. No stock availability, legality, cargo-box fit, live quotes or risk modeled. A no-purchase option costs zero. Existing explicit UEX cache and single-commodity spread tools remain available.

## Budget equipment candidates

`/equipment-budget {"ship":"Gladius","days":30,"budget":100000,"groups":[{"port":"exact editable root port","kind":"Shield","candidates":[{"item":"stock","score":1},{"item":"FR-66","score":3}]}]}`

Provide actual exact root port names (see ship snapshot). Up to 8 leaf port groups, 12 explicit candidates per group, 100,000 combinations. Each candidate is recursively checked against versioned compatibility and only unambiguous, nonexpired, exact-patch purchase quotes are eligible. Maximizes the sum of player-defined scores within the gross equipment purchase budget. All selected equipment priced including stock; no ownership offsets, travel, actual availability or complete resource feasibility. This is not an automatic full-catalog optimizer. Nothing saved or purchased.

## Graphical recursive editor

Planner → Open recursive equipment editor. Enter an exact ship name; enter port/type/item (exact name, `uuid:...` or `stock`), then Add root or select a node and Add child. Double-click a cell to edit, remove selected nodes, validate or save under a new name. Existing named drafts can be opened for revision, not silently overwritten. Qt execution requires Windows build verification. Port discovery and candidate dropdowns remain in the older flat editor and advisors; this editor uses explicit text selectors.

## Evidence and release gates, 2026-12-13

- Source archive: 19,139 records imported; all 1,832 missions have version `4.10.3-LIVE.13165946`; 1,139 satisfy the legal/released filters, of which 353 specify UEC, 784 lack a currency and two specify MER. The 200 commodity records are unversioned; do not use them as exact-patch price evidence.
- RSI official deployment identifies this exact LIVE build: https://status.robertsspaceindustries.com/issues/2026-11-12_live-deployment/index.html . RSI's PTU FAQ updated December 9 identifies LIVE 4.10.3 and PTU 5.0: https://support.robertsspaceindustries.com/hc/en-us/articles/115013195927-Public-Test-Universe-PTU-FAQ . This verifies the version identifier only, not every snapshot statistic or current contract availability. Do not mix PTU data with LIVE.
- Real archive smoke test: Stanton salvage keyword produced 14 matches, all with unresolved checks; Vulture readiness loaded. Neither result proves in-game availability.
- Local suite 222 total, 221 passing, one Qt skip; syntax compilation passed. Windows build #4 passed on earlier commit `0b569187cb05fcd1cf4dc74c23f85a2310cf6b13`, not this source. Current installed local cryptography is 46.0.4, while requirements specify >=51.0.1,<52. Rebuild from main and retain the strict pip-audit gate. Independent security review, live APIs and actual Windows hardware/AI/game integration are still pending.
