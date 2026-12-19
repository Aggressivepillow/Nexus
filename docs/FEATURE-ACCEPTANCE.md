# Feature acceptance matrix — desktop-first

Baseline: the uploaded 95-line feature checklist, kept with its original IDs and wording for traceability. Browser-specific duplicates are replaced by native desktop equivalents. **Implemented** means code exists and is covered by automated tests, not that real Windows, game or hardware acceptance has passed.

Current reconciliation (2026-12-18, Nexus 0.8.4): main at `409dd50` passed Linux and Windows CI (Tests run 10; Windows build #282, run 50396765724). The suite has 1,099 tests (77 skip locally without PySide6; CI runs with `--max-skips 0`). Since the previous reconciliation the personal-only scope retired background log monitoring, overlays, keypress injection and peer sharing, and the owner approved CIG's official 5.0 telemetry API with user-confirmed game actions. Those rows are reclassified below. Nothing has been tested in the live game, with a local model, or on audio hardware yet. Older build references in the historical notes keep their original counts.

## Status meanings

- **Implemented:** code and automated tests exist.
- **Partial:** works offline or in tests; part of the requirement is missing or unverified against the live game.
- **Desktop equivalent:** a browser-era requirement met by a native desktop feature.
- **Gated / deferred:** deliberately off by policy (CIG acceptable use, safety).
- **Retired:** removed from the personal-only build on purpose; kept only so the original ID stays traceable.

## Coverage counts

- Implemented: 25
- Partial: 54
- Desktop equivalent: 8
- Gated / deferred: 2
- Retired: 6
- Missing: 0

## Individual requirements

| ID | Original requirement | Status | Evidence / remaining gap |
|---|---|---|---|
| F001 | Interactive CLI co-pilot (sc_ai_interactive.py) | Implemented | Optional python -m sc_copilot.cli; desktop remains primary. |
| F002 | Conversational responses via make_natural() | Implemented | core.answer with local Ollama, offline fallback, bounded three-advisor selection, independently budgeted excerpts, contextual follow-ups and synthetic retrieval diagnostics. Actual model quality remains unverified. Prompt evidence serialization, read-only model advisor boundary and response-size limits added. |
| F003 | Subtle AI self-awareness flavor ("From the data I have...") | Partial | Local companion limitations and fictional framing explicitly defined in prompt; actual LLM delivery unverified. |
| F004 | mobiGlas / visor HUD / ship systems presence flavor | Partial | Explicit fictional visor/mobiGlas framing in the persona prompt, plus the large glance line under the header for reading Nexus on a second monitor. No in-game HUD, overlay or injection (overlays retired). Actual model delivery unverified. |
| F005 | Explore Mode (immersive rumor-style / partial-knowledge answers) | Implemented | Explore preference and sourced rumor prompt; actual LLM behavior unverified. |
| F006 | Toggle for Explore Mode (explore on / explore off) | Implemented | explore on/off stored in player preferences. |
| F007 | "What should I do right now?" mode | Implemented | Briefing aliases, manual preflight, active expedition steps, contextual recommendations and separate prioritized fresh experimental decision-support report. Live gameplay acceptance pending. Integrated operation-decision review combines manual readiness, fuel, maintenance, crew, stock margins and historical evidence. |
| F008 | Daily briefing | Implemented | On-demand daily briefing alias; no scheduled delivery. |
| F009 | Absolute complete knowledge base builder (Wiki API) | Partial | First-run acquisition now fills the database from the Star Citizen Wiki API and starcitizen.tools (N07); nothing is bundled. Version-pinned selected category updates, one-record provider compatibility probe, verified offline additive source reconciliation, quality audit and rollback. Legacy vehicle and category refresh exports now also retain historical versions and provider-absent rows; ambiguous UUID and contradictory version tags are rejected. Live complete acquisition and rights remain unverified. Scheduled provider retry budgets, persistent scheduled cooldowns, additive indexes and consolidated bounded quality report now available; external completeness remains unknown. |
| F010 | Full ships coverage (311 ships) | Partial | 311 supplied ship rows; quality audit identifies 24 same-version name collision groups. Local cross-patch UUID comparison now identifies shared, renamed, unmatched and ambiguous entities without inferring retirement. Coverage of current game remains unverified. |
| F011 | Full starmap (2,034 locations) | Partial | 2034 supplied location records, not a validated route graph. |
| F012 | Full missions (1,832 missions) | Partial | 1,832 supplied mission rows; exact-version eligibility filters, ungrouped variant acquisition request, mission and expedition planners. Live contracts and completeness unverified. The tracked contract from telemetry is matched to its mission record (id, then title and giver) for reward and reputation facts (fixtures only). |
| F013 | Full Galactapedia + Comm-Links lore | Partial | Galactapedia articles can now be acquired in bulk with full text (`lore.py`, `/lore`, N06), plus reviewed metadata/detail acquisition and a local coverage report. Comm-Link completeness and redistribution rights are not validated; lore is cached for personal reference only. Additive lore index reconciliation preserves absent records; detail identity coverage included in quality report. |
| F014 | Item finder (highest damage, best regen shields, stealth armor, etc.) | Partial | Numeric field discovery and exact-version ascending/descending rankings across imported item categories, including armor signature. Ranking checks indexed/body version consistency, ambiguous identity, missing values, declared unit consistency and stored source provenance. Unit labels are optional archive declarations, not verified source semantics; real data quality and units still require validation. |
| F015 | Price & best deal finder (live UEX commodity prices) | Partial | UEX prices ranked per terminal; live endpoint unverified. Scheduled UEX retry deferral and cache preservation added. |
| F016 | Ship analysis + live update function for new patches | Partial | Version-pinned additive reconciliation, provider compatibility probe, optional patch checks, local priority report and rollback. Actual live acquisition unverified. Persistent scheduled coordination and provider-specific cooldowns added; manual requests are outside this lock. |
| F017 | Deep parameters (missiles, shields, power, cooling, etc.) | Partial | Snapshot-backed component statistics, recursive compatibility, shared-energy/shield recovery scenarios and declared spare-quantity constrained joint optimizer; actual resource topology and missing gimbal records unresolved. Exact-patch shield stress comparison supports repeated player-entered damage events. |
| F018 | Deeply customizable personality system (formality, humor, verbosity, confidence, role flavor) | Implemented | Persistent five trait settings via explicit profile commands; prompt tuning, not model calibration. |
| F019 | Presets: Abathur, military, cyberpunk, casual, engineer, veteran, netrunner | Implemented | All requested named presets available; original wording, no voice cloning. |
| F020 | Iconic lines system (flight combat lingo, Warhammer-style, naval/pilot signs) | Partial | Original persona phrase library plus spoken build/disconnect callouts; hardware test pending. Wake and voice process shutdown strengthened; actual playback still unverified. |
| F021 | Voice samples for multiple personalities | Partial | Selectable sample for all ten presets using configured local voice; playback not hardware-tested. |
| F022 | Voice playback speed control (web UI) | Desktop equivalent | Native speech rate control; browser slider retired. |
| F023 | Browser-based voice input (Web Speech API) | Desktop equivalent | Local desktop Whisper input replaces Web Speech API. Local voice training includes WER, recognition diagnostics, vocabulary and reviewed correction profiles; physical recognition pending. |
| F024 | Multi-crew voice synthesis sample (pilot + gunner) | Partial | Sequential pilot/gunner demo using configured persona voices; playback and distinct voices need Windows audio testing. |
| F025 | Voice personality tuning system | Partial | All ten presets have optional Piper voice mappings, with global speed and volume; Windows audio validation pending. Calibration and optional bounded digital gain added; no fine-tuned model or measured hardware improvement claimed. |
| F026 | Damage assessment (weapon alpha vs target shield HP) | Partial | Combat calculator supports idealized shield break; confirm actual snapshot inputs. Repeated damage event shield comparison uses recorded regeneration delays and entered damage units; actual physics unverified. Live readouts now map the telemetry ship class to the knowledge-base record and estimate remaining shield and hull HP (fixtures only). |
| F027 | Combat training mode (tips for fighting specific ships) | Partial | Ship snapshot training, 11 practice curricula and paired manually recorded performance comparisons. Current-patch counters and actual mechanics unverified. |
| F028 | FPS vs ship/vehicle advice (railguns, rocket launchers, etc.) | Partial | In-game-only FPS/vehicle practice guidance; no verified weapon-specific damage comparison. |
| F029 | PvP combat guide + training drills | Partial | Arena Commander drills and 11 practice curricula; game execution and current-patch details require validation. |
| F030 | Ship-specific recommended loadouts | Partial | Stock-relative joint optimizer with declared spare exact-UUID quantity constraints, recursive equipment drafts, role assessments and gross procurement; installed fit and whole-ship feasibility unverified. |
| F031 | Role-based configuration advice | Partial | Role-specific configuration assessments, native crew skills/role editor, exact assignment, absence contingencies and unique-stock-identity preflight. Actual readiness unverified. Fixed-window crew workload scheduling checks declared skills, equipment, rest and availability. |
| F032 | Power management advice | Partial | Joint full-rate power/cooling constraints, component outage sensitivity and manual allocation scenarios; live redistribution and resource topology unverified. |
| F033 | Missile defense guidance | Partial | Missile warning and countermeasure checklist; patch-specific behavior unverified. Opt-in combat watch speaks official missile warnings with reported flare/chaff counts and weak-shield-face turn advice (synthetic frames only; not tested in game). |
| F034 | Stealth mode (power management, low-signature advice, behavior tips) | Partial | Recorded stock signatures, constrained low-EM optimization and paired manual IR/EM trials; no actual detection prediction. |
| F035 | "Go dark" / "lights out" stealth association | Implemented | Exact natural language stealth aliases route to read-only checklist. |
| F036 | Ship lights on/off | Partial | Lighting can be changed only through CIG's official action API, when the running game lists a lights action: `/actions`, then `/action <id>` or a bound phrase, each sent after a separate confirmation. Manual lighting guidance remains. No lights action id is confirmed yet and nothing was tested in the live game. |
| F037 | Self-destruct mode with confirmation protocol | Gated / deferred | Manual confirmation/cancel information only. `game_actions.blocked` refuses self-destruct and other destructive action ids even if the game lists them; Nexus never initiates self-destruct. |
| F038 | Automatic post-combat systems check | Partial | Manual systems review plus fresh adverse hull/shield assessments and engineering warning notices; opt-in combat watch now ends an engagement after 30 s without hit/missile lights or shield/hull loss and posts a systems check (repair, shield recovery, restock, lights still on, fuel). Inferred from own-ship telemetry, not a game combat-end event; not tested in game. |
| F039 | Live UEX public trade data integration | Partial | UEX explicit request implemented; live validation pending. |
| F040 | UEX route optimizer | Partial | Patch-filtered reported terminal price spreads with stock/demand, budget, fees and capacity; combined top-15 cached trade and recorded fuel-route screening with explicit terminal mapping and hourly estimates. No verified live quotes, navigation, access, repositioning or return route. `/trade-here` ranks cached buys by the telemetry-reported location (here, same planet/moon, same system) and flags cross-system sells; UEX-to-game name matching unverified. |
| F041 | Route planner with long-distance refueling suggestions | Partial | Directed fuel/reserve/refuel routing, saved multi-destination expedition progress, graphical editor and independent closure/fuel sensitivity. Measured route graph and fuel rates unverified. |
| F042 | Mission efficiency advisor (chaining missions) | Partial | Exact manual prerequisite/deadline/travel-aware expedition optimization, mission board, saved route progress. Live availability and execution times unverified. Official telemetry now shows the tracked contract's next objective, progress and time left (not tested in game). Historical activity screening filters exact patch, ship/location, completion, observed loss and duration; not named contract prediction. |
| F043 | Reputation-aware mission recommendations | Partial | Exact-patch legal shortlist with declared numeric standing, crime stat, prerequisite, once-only and chain checks; unresolved eligibility explicit. Actual account standing and server availability unknown. The situation review checks the tracked contract's knowledge-base CrimeStat limit and fail-if-criminal flag against the live CrimeStat (fixtures only). |
| F044 | Commodity + mission combo planner | Partial | Manual combined mission/trade estimates, graphical cargo basket optimization and a cached single-commodity versus mission-only round-trip comparison with upfront budget, fuel reserve and deadline checks. No verified live combined route or mission eligibility. |
| F045 | Jobs / professions advisor (mining, salvage, bounty, hacking, medical, towing, hauling, exploration) | Implemented | Ten local profession checklists, not patch-verified mission mechanics. Expanded to 17 profession workflows with explicit readiness checks; availability still player-confirmed. |
| F046 | Game.log parsing (quantum, cargo, weapons, power, missile locks, shields, etc.) | Partial | Game.log is read only in specific opt-in places: the achievements kill counter and kill sound (new lines while enabled), manual incident review of a selected log or crash log, and bounded historical replay. Fingerprints and structured findings only, no raw lines stored. Automatic background monitoring is retired. Broader fields need verified fixtures. |
| F047 | Advanced telemetry parser (shield %, power pips, IR signature, fuel %, hull damage location, missile type, overheat, quantum state) | Partial | Read-only official 5.0 telemetry stream (CIG SDK 5.0.4 schema): shield/hull, H2 and QT fuel, flight, engineering warning panel including incoming hit and incoming missile lights, atmosphere/survival and gameplay events, with freshness/stall detection, bounded trends and debrief. The official schema has no power pips, signature, damage location, missile type or target data. Not yet tested against the live game. |
| F048 | Real-time web overlay | Retired | Browser overlay and its native always-on-top replacement are both retired. Nexus is a normal window, designed for a second monitor. |
| F049 | WebSocket streaming for live telemetry pushes | Desktop equivalent | Native Qt signals carry official telemetry frames (rate-limited to 4 a second for advisors) to the window; browser WebSocket transport retired. |
| F050 | gRPC telemetry client (Star Citizen 5.0+ local API) | Partial | `official_telemetry.py`: gRPC to the fixed address 127.0.0.1:2942 only (the single source-gate exception), passphrase Bearer auth kept in memory only, stall detection, reconnect backoff and stop on rejected passphrase. Tested against a local loopback gRPC test server built from the vendored schema; not yet tested against a live game build. |
| F051 | Proactive voice warnings | Partial | Opt-in shield/hull, low fuel, engineering panel (including incoming missile and hit), atmosphere and gameplay event notices from the official telemetry stream, plus Flight warnings altitude, sink, gear and Geiger callouts and manual reminders. Bounded admission and voice prioritization. Actual Windows audio and live game events untested. |
| F052 | Background Game.log watcher notes | Retired | Automatic background Game.log monitoring is retired in the personal-only build (`awareness.LogMonitor` and `desktop.Watcher` refuse to start). Log reads happen only in the opt-in panels listed under F046. |
| F053 | Full action/command system (50+ ship, combat, power, FPS, and UI commands) | Partial | Confirmed official actions: `/actions` lists what the running game allows, `/action <id>` (optional hold up to 10 s) or a bound voice/typed phrase proposes one action, and a separate confirmation sends it. Combat, weapon, targeting and destructive ids are blocked; client rate limits (1 s per action, 10 a minute); no loops, timers or model-triggered actions. Not 50+ commands, and action ids are unverified in the live game. |
| F054 | Real keypress execution via pyautogui | Retired | Keypress injection (pyautogui or otherwise) is retired permanently. Game actions go only through the official action API (F053). |
| F055 | Custom keybind profile | Implemented | Persistent read-only manual action/key reference; no game controls sent. |
| F056 | Persistent custom keybinds | Implemented | Local SQLite keybind references can be saved, listed and removed. |
| F057 | Voice macros | Gated / deferred | A voice phrase can be bound to one official game action, sent only after a separate confirmation. Multi-step voice macros stay off by design (CIG acceptable use bans gameplay automation). |
| F058 | Local keybind execution stub | Retired | No keybind execution stub in the supported runtime; the legacy prototype was deleted (kept only in git history). |
| F059 | Persistent hangar & inventory system | Implemented | Local persistent hangar and inventory. |
| F060 | RSI hangar import (Open Hangar / Hangar Sync JSON) | Partial | Strict normalized JSON importer with idempotent minimum declared quantities, no deletion. Also reads HangarXPLOR shiplist.json/.csv (format taken from the extension's export code; fixtures only, no real export tested), one row per ship, knowledge-base name matching and local pledge items. Open Hangar/Hangar Sync schemas still unverified. |
| F061 | Ship availability from hangar | Partial | Timestamped player-declared available/unavailable/unknown per hangar identity; expiry defaults to unknown, removal clears status, exact-patch availability-filtered comparison. Actual ownership, claim status and live availability remain unverified. |
| F062 | Reputation / org tracker | Partial | Manual faction, numeric standing, rank and org-role records with timestamped change history; live sync absent. |
| F063 | Buyback / CCU awareness | Partial | Manual pledge/buyback history, same-currency CCU calculator and graphical confirmed-path cash/credit optimizer; actual quote and redemption rules unverified. `/ccu-value` and `/ccu-hangar` use knowledge-base pledge prices (Wiki msrp/warbond_price) and imported HangarXPLOR pledges for standard CCU costs; sale and buyback rules unverified. |
| F064 | Shopping list generator | Implemented | Persistent shopping list with explicit quantities. |
| F065 | Signature calculator | Partial | Recorded stock IR/EM shield/quantum states and axial cross-section values; stock-relative component emission proxy; real detection physics unavailable. |
| F066 | Fuel / quantum range estimator | Partial | User-entered fuel/rate/reserve range estimate. Opt-in travel watch learns quantum fuel per Gm from completed jumps in official telemetry and reports range left and per-jump shortfall warnings (synthetic frames only; not tested in game). |
| F067 | Simple web UI | Desktop equivalent | Native Qt app replaces web UI. |
| F068 | Voice input in web UI | Desktop equivalent | Native local Whisper replaces browser input. |
| F069 | Voice speed slider in web UI | Desktop equivalent | Native speech speed settings replace browser slider. |
| F070 | localStorage persistence | Desktop equivalent | SQLite and local settings replace localStorage. |
| F071 | All-in-one launcher | Implemented | Native launcher and installer. |
| F072 | One-click background service starter | Retired | The one-click log monitor start/stop is retired with background log monitoring. Telemetry connects from Operations with an explicit button instead (F050). |
| F073 | Windows launcher (.bat) | Desktop equivalent | Installer Start menu shortcut replaces .bat; original archived. |
| F074 | EXE / installer support (PyInstaller + Inno Setup) | Implemented | PyInstaller `Nexus.exe` and Inno Setup `Nexus-Setup-<version>.exe`. Windows build #282 (run 50396765724, commit `409dd50`, 0.8.4) passed the Windows workflow: tests, security and dependency gates, frozen smoke, installer lifecycle, cross-version upgrade and artifact manifest. Unsigned preview; personal installation pending. |
| F075 | Health check | Implemented | Diagnostics workspace and privacy-minimal report. |
| F076 | Demo / log replay mode | Implemented | Native file picker for bounded historical marker replay and synthetic demo; no changes to live state. |
| F077 | Session export | Implemented | Explicit session journal JSON export; excludes chat/raw game logs. |
| F078 | Overlay mode notes | Retired | Overlays are retired from the personal-only build; the overlay toggle only reports that it is removed. Nexus runs as a normal window on a second monitor instead. |
| F079 | Companion window notes | Implemented | The Nexus window itself is the standalone companion, laid out for a second monitor with a large glance line; no game injection. |
| F080 | Mining / salvage advisor | Implemented | Mining/salvage equipment ranking and manual profitability estimates. Multi-material industrial alternatives compare capacity, upfront costs, demand, recovery, elapsed/active earnings and equal crew shares. |
| F081 | Loadout optimizer | Partial | Exact bounded joint leaf optimizer with declared spare quantities, candidate groups and recursive compatibility; full catalog fit, actual inventory reconciliation and installed configuration unverified. |
| F082 | Loadout simulator | Partial | Saved loadouts, resource deltas, outage, shield recovery, graphical manual timeline and paired measurements; actual game topology and physics unverified. Shield stress comparison and manual dependency fault hypotheses extend scenario coverage. |
| F083 | Mission board | Implemented | Persistent manual board, lifecycle and native add/state controls; Windows run #6 passed full suite including Qt smoke. Live contracts and payments are separate gaps; full personal UI acceptance pending. |
| F084 | Rank tracker | Partial | Manual rank and numeric standing history plus mission outcomes; standing scale and RSI sync unverified. |
| F085 | Threat warnings / threat levels by location | Partial | Expiring local reports, declared source history and prioritized reminders; travel watch reads matching reports on arrival from the telemetry location. No authenticated live/community threat feed. |
| F086 | Repair reminders | Partial | Manual condition change history, thresholds, repair material planner and reminders; no live damage trigger. Conditional restoration impact ranks measured below-threshold components; no actual causal certainty. |
| F087 | Claim timers | Implemented | Manual claim countdown with user-entered duration; no server sync. |
| F088 | After-action summary / voice debrief | Partial | Automatic session-only monitoring debrief on completion, historical telemetry segment assessment and reviewed lesson proposals; manual activity and journal reviews remain. Combat watch adds an inferred engagement-end after-action (duration, lowest shields/hull, hull lost, warning onsets, countermeasures used); the stop-of-monitoring debrief now lists engagements and quantum jumps and speaks a one-line summary; no game combat-end event, audio or game validation. |
| F089 | Multi-crew framework + shared state | Partial | Local crew roles, objectives, readiness, assignment, contingencies and workload planning remain. Shared state is retired: LAN exchange, signed peer boards and listeners are removed, and old received rows are ignored by advisors. |
| F090 | Maintenance systems knowledge (engineering terminals, RMC, component wear) | Partial | Engineering profiles, graphical timeline and repair forms with distinct material constraints; actual patch-specific wear, material use and repair mechanics unverified. Bounded one/two unknown-condition fault hypotheses and conditional restoration priorities added. |
| F091 | Additional gameplay systems (racing, medical, data running, fuel, boarding, base building, insurance, group/org play, seasonal events) | Partial | Seventeen four-phase gameplay workflows with explicit player-confirmed readiness checks, extended activity tracking, crew and expedition planning, and engineering scenarios. Availability and patch-specific mechanics remain unverified. Seventeen profession workflows and historical context-filtered performance screening added. |
| F092 | Less-explored areas (FPS combat depth, quantum precision, economy loops, ship systems interaction, org tools, patch automation, audio/visual cues, player-driven markets) | Partial | Dedicated manual weapon comparisons, fuel/deadline expeditions, resource diagnostics, crew allocation and historical economy reports. Coverage remains incomplete and actual mechanics unverified. Integrated operation decision, shield stress, multi-material industrial and crew workload comparisons added. |
| F093 | Hint / rumor mode (later renamed Explore Mode) | Implemented | Persistent Explore preference and sourced rumor command. |
| F094 | Persistent session memory | Implemented | Persistent scoped conversation history, explicit local player preferences, journal and structured operational lessons with opt-in retrieval, private-mode suppression and reviewed session proposals. Prior replies/backups may retain deleted notes; actual model utility unverified. Atomic personal-memory clear, generation-bound retention, restored-token invalidation and bounded retention added; backups unaffected. |
| F095 | Community data hooks | Partial | Explicit Wiki/UEX hooks, compatibility probe, reviewed local acquisition and returned-versus-requested patch coverage; live endpoint access and rights unresolved. API proxy isolation, strict JSON validation and bounded snapshot imports strengthened. |

## Acceptance gates

- Validate each supported feature on a new Windows build; do not reuse an old installer.
- Keep the native interface; no Flask/WebSocket/browser implementation required.
- Game access only through CIG's official telemetry API: read-only stream, plus one user-confirmed action at a time. No keystrokes, memory reads, overlays, automation or combat actions.
- Treat live APIs, source completeness, model outputs, audio hardware and patch-specific behavior as unverified until exercised.
- Revisit partial items before declaring feature completion.

## Features added after the original checklist

These are not part of the original 95 IDs, so they use N numbers and have no status total. None has passed live game, audio or hardware acceptance.

| ID | Feature | Where | Evidence / remaining gap |
|---|---|---|---|
| N01 | Official game telemetry (read-only) | `official_telemetry.py`, Operations | Loopback test-server tests for streaming, passphrase rejection, action listing and single sends, plus stall and backoff tests. Live game not tested. See [OFFICIAL-TELEMETRY.md](OFFICIAL-TELEMETRY.md). |
| N02 | Confirmed game actions | `game_actions.py`, `/actions`, `/action` | Gate tests for blocking, confirmation, expiry and rate limits. Action ids unverified in game. |
| N03 | Achievements and kill-feedback sound | `achievements.py`, `achievements_qt.py` | Mission, trip, profit and kill milestones; kills read new Game.log lines while enabled (the official stream has no kill events). Fingerprints only. Log format untested on a live build. |
| N04 | Flight warnings and Geiger ticks | `flight_watch.py`, `flight_watch_qt.py` | Altitude, sink, gear and ambient radiation callouts from the official stream or the local SC Telemetry Deck bridge. Audio untested on hardware. |
| N05 | Second-monitor glance line | `desktop.py` | Large amber line with ship, shields, hull, fuel and lit warnings. Readability on the target monitor not yet checked. |
| N06 | Galactapedia lore lookup | `lore.py`, `/lore` | Bulk lore acquisition from the Star Citizen Wiki API with offline search. Personal reference only, never bundled. |
| N07 | Full first-run knowledge acquisition | `bootstrap_knowledge.py`, Diagnostics | Live acquisition from api.star-citizen.wiki and starcitizen.tools ran in development (about 6–7 minutes); per-target additive transactions. Provider completeness and rights unverified. |
| N08 | Incident review | `incident_review.py` | Structured findings from the tail of a selected Game.log or crash log, never raw lines. Real crash logs untested. |
| N09 | Location and compartment inventory, crafting plans | `location_inventory.py`, `crafting_plan.py` | Inventory grouped by location and ship compartment; batch material planning against declared stock. |

## Historical batch notes

The sections below record earlier batches as they were written. Their build numbers, test counts and status totals are historical; the table above is current.

## Priority batch evidence

105 local passing tests, one Qt skip. Live UEX and Wiki endpoint execution, Windows desktop/audio tests, multi-user state sharing and full automatic knowledge acquisition remain outstanding. No new installer compiled. Wiki API vehicle pagination and UEX commodity-price field documentation reviewed; fixture-based integration tests only.

## Extended objectives batch

- General numeric item finder covers every imported item category; actual snapshot checks included helmet electromagnetic signature, missiles and quantum-drive fuel consumption. Raw category misclassifications may exist and are not silently corrected.
- Manual pledge, organization, threat and maintenance records; readiness and explicit crew-file exchange; manual combined trip earnings and contextual alert phrases.
- Selected Wiki versioned categories can be fetched into a reviewed delta, but complete lore/commodity acquisition and automatic patch scheduling remain open. API schema references: https://api.star-citizen.wiki/developers and https://skmtc.dev/starcitizenwiki/apis/star-citizen-wiki-api/docs/api/items/get.
- `/telemetry-check` checks TCP 127.0.0.1:2942 only on explicit request. Community report: https://github.com/Sokren/sc-telemetry-deck notes unavailable service in November/December 2026 PTU builds; no telemetry protocol or game actions enabled.
- 115 passing tests, one Qt test skipped locally (116 total). No new Windows build, no live API or game test. All original items now have an implementation, desktop equivalent, or explicit integration gate; partial items are not complete.

## Completion pass — source and acceptance evidence

- 125 executable regression tests passed, one Qt test skipped (126 total). New tests exercise exact-duplicate reconciliation, mission lifecycle, resource scenario, encrypted crew exchange, expiry/replay, provider version discovery, cache retention/expiry and local reminders.
- Full original snapshot: 19,139 rows in 108 categories; 159 canonical identical duplicate rows, zero conflicting same-category/version ID groups, 730 name collision groups. The audit is non-destructive; proposed deltas remove only identical JSON objects and retain distinct IDs and versions. The zero type-mismatch count is a narrow structural check, not validation of classification or units.
- Wiki provider default discovery follows the documented /api/game-versions filter, not a guarantee of the local game version. Source: https://api.star-citizen.wiki/developers and https://skmtc.dev/starcitizenwiki/apis/star-citizen-wiki-api/docs/api/game-versions/get. The provider requests attribution and restricts commercial use. No live endpoint call verified in this pass.
- New encrypted crew exchange uses Fernet with a generated shared key and one-hour expiry; any key holder can impersonate a member. File exchange is explicit, received data is separate, no key is persisted by the application. Not automatic network synchronization, not individual authentication. The remote database contains decrypted board records locally.
- Remaining blockers: complete lore/commodity harvest, automatic patch scheduling, source correctness/licensing, full network/thermal loadout simulation, automatic crew synchronization, external community threat feeds, patch-specific training validation, supported structured telemetry, real Windows/Qt/audio/Ollama testing, and rebuilt installer. Do not classify the 52 partial features as complete.

## Three-batch sprint: knowledge, gameplay and AI

- Knowledge: verified category deltas now store bounded, atomic undo history (up to three retained batches, 128 MiB serialized data); rollback verifies current category fingerprints before restoring prior rows. Full replacement invalidates undo history. Player tables and conversations are not rolled back. Desktop Diagnostics provides history, a confirmation-gated rollback button, version breakdown, and an opt-in session-only provider-version check every 1–168 hours while idle (default 24 hours). The schedule reports provider patch differences; it neither downloads nor applies changes automatically.
- Acquisition: separate commodity, Galactapedia and Comm-Link metadata indexes use documented paginated endpoints, count/identity validation, bounded response sizes and review deltas. Existing richer records are preserved. Commodities with no response version retain only a requested version; archive indexes are unversioned. Full text acquisition, all-category synchronization, licensing and live provider validation remain open. Sources: https://api.star-citizen.wiki/developers ; https://skmtc.dev/starcitizenwiki/apis/star-citizen-wiki-api/docs/api/commodities/get ; https://skmtc.dev/starcitizenwiki/apis/star-citizen-wiki-api/revisions/8b259bb9a44c/docs/api/comm-links/get.
- Original snapshot verification: 19,139 records, 108 categories, 7,867 rows have Unknown stored version; all 311 ship rows carry 4.10.3-LIVE.13165946. This is version coverage, not data freshness or accuracy.
- Gameplay: exact prerequisite-constrained itinerary selection (up to 16 tasks), fuel-constrained minimum-time route search using player-entered directed travel legs, integer fuel ticks and refueling durations (bounded to 100,000 states), missile/shield expected-value scenario and mining/salvage cycle yield/processing/travel calculations. These are explicit manual game scenarios, not live telemetry, a verified starmap, or physical simulation. Reputation constraints and complete resource-network/thermal physics remain open.
- AI: opt-in local model planning selects at most three allowlisted read-only advisors in one additional inference call; argument types, counts, size and delimiter checks reject malformed plans. No writes, network requests or game inputs are exposed through this plan. Deterministic intent routing remains first priority; invalid plans fall back to ordinary knowledge-grounded answers. Advisor excerpts are appended for inspection. Opt-in keyword retrieval of older conversations searches at most 500 recent saved exchanges and selects at most two older matching questions. All context stays local. Real model reasoning, voice and patch-specific guidance remain unverified.
- Validation: 136 passing local tests, 1 Qt skip (137 total); syntax compile passed. No live provider, local Ollama runtime, Windows or audio hardware tests. No installer rebuilt. Counts remain conservative; no partial original requirement is reclassified solely because an additional scenario or helper exists.

## Integration, voice and desktop sprint (batches 4–6)

- Awareness: latest recognized login/disconnect marker exposed separately, cleared when log rotates or becomes unavailable. A replay-only structured observation contract validates numeric shield/fuel/hull percentages and IR/EM signatures; no live adapter or game protocol is claimed. No new game-specific log markers were invented.
- Crew: explicit one-shot TCP exchange on private IPv4/loopback, port 29423, listener accepts one packet or expires after 20 seconds, bounded frame reading, group-key Fernet encryption plus Ed25519 signature verified against an out-of-band pinned public key. Separate local peer register keyed by public-key fingerprint, stale/replayed boards rejected. Sender name is declared, not account-verified; no durable private keys stored by the app, no automatic discovery or background synchronization. The sender receives no acceptance acknowledgment. Network test used real loopback sockets, not a separate Windows PC or firewall.
- Voice: explicitly confirmed session-limited hands-free wake/record/transcribe/submit cycle while the app is visible, local engine only, wake capture separated from manual PTT; slash commands remain review-only. Disarm stops recording/listening. Sequential pilot/gunner sample uses configured persona mappings; Stop speech cancels sequence. These GUI/audio paths require Windows/Qt and physical microphone validation. No voice-controlled game actions enabled.
- Desktop: native read-only mission, engineering, pledge, fleet and knowledge tables; edits remain in existing Planner. Operations and Diagnostics are scrollable. Explicit full SQLite backup and SHA-256-verified restore with previous database recovery copy; backups contain private history and player data, not desktop settings/models. Use only trusted Co-Pilot backups; not an arbitrary database importer. CPU time and data-drive space report does not measure game FPS, GPU utilization or end-to-end model latency.
- Validation: 145 passing tests, one Qt skip (146 total), syntax compile passed. Real loopback network and SQLite restore tested. No rebuilt installer; no audio, real Windows/Qt, live game, API or local LLM validation. Automated multicrew sync, actual telemetry, signed release distribution, full guided model setup and comprehensive game mechanics remain outstanding. No requirement promoted solely on the basis of a new fixture or adapter contract.

## Feature-closure review — 0.8.0 preview

All original 95 rows reviewed. F083 is promoted only to implemented at the **manual local mission-board** scope (native add and state changes, transactional lifecycle validation). The 51 remaining partial rows are explicitly grouped below by their principal closure dependency. This is not a waiver of the other dependencies in each row.

| Closure dependency | Partial requirement IDs | Required evidence / work |
|---|---|---|
| Windows/LLM/voice/desktop execution | F003, F004, F020, F021, F024, F025, F051, F072 | Actual model, audio devices, overlay, and log discovery tests; no inferred hardware success. |
| Knowledge source scope, quality, freshness and license | F009, F010, F011, F012, F013, F014, F016, F017, F095 | Enumerate provider categories, reconcile identity and unit definitions, confirm completeness, permission and live API behavior; finish full text acquisition and sync. |
| Patch-specific gameplay models and training | F026, F027, F028, F029, F030, F031, F032, F033, F034, F065, F066, F081, F082, F090, F091, F092 | Verified game mechanics and reproducible scenarios; implement missing resource topology, broader optimization and guidance. |
| Community market and mission/navigation data | F015, F039, F040, F041, F042, F043, F044 | Live UEX schema and timestamps, measured or documented route/fuel data, reputation and mission eligibility. |
| Actual game events / state | F038, F046, F061, F085, F086, F088 | Sanitized real fixtures and supported observation interfaces; manual records remain explicitly manual. |
| Account data formats and local player records | F060, F062, F063, F084 | Real redacted export samples and supported data sources, no RSI credentials or account scraping. |
| Multicrew continuous synchronization | F089 | Durable identity and consent, reconnection and conflict handling, acceptance acknowledgment, real multi-host testing. |

The eight integration-gated rows remain unchanged (F036, F037, F047, F050, F053, F054, F057, F058). Browser duplicates remain native equivalents. No automated game inputs are enabled.

- Release blocker fixed: launch.py frozen smoke previously expected five tabs, while the current desktop has six. Smoke now checks ordered names, opens the loadout editor, exercises all five empty local dashboards, checks database health and instantiates crew identity keys.
- Version raised to 0.8.0 in runtime and Inno Setup; manual Windows workflow requires Qt/cryptography imports before regression, retains strict vulnerability gate and records commit/run/attempt/version and unsigned status alongside installer checksum. No signing or publisher authenticity is claimed.
- Native guided readiness checklist is available at first launch and Diagnostics. It checks local snapshot count, offline/model selection and required Whisper files without network requests or microphone activation. Explicit local import confirmation prevents unintended replacement. Model-response validation rejects empty/nontext replies.
- Native mission board add/state controls use shared allowed-transition logic, and transition reads/writes occur within an immediate transaction. Other dashboard records remain edited through Planner.
- Desktop worker references are held until finished callbacks run; overlapping operations and settings saves are rejected, typed questions retained while busy, stale dashboard contents cleared when switching views.
- Local validation: 150 passing tests, one Qt skip (151 total), syntax compile passed. Expanded Qt regression is present but not executed locally. No new Windows build or live game test yet. All original feature rows remain auditable; no claims of full feature completion.

## Reviewed detail acquisition and provider diagnostics

- F009/F013/F015/F016/F095 remain Partial: native Diagnostics now exports reviewed detail deltas for selected commodity, Galactapedia and Comm-Link IDs (1–20 per batch), with exact response identity checks, version mismatch rejection, per-response and aggregate limits, and preservation of previous detail batches and original archival records. No automatic bulk download or application. The offline coverage report compares reviewed index IDs to detail records and lists up to 20 missing IDs; it measures local index coverage only, not completeness of the game or completeness of returned text. Requested commodity version is not observed version when absent in provider response.
- Opt-in Wiki/UEX probe checks provider default-version shape and matching positive-price, versioned commodity quotes without sending player records or writing the database. It does not establish provider freshness, navigation feasibility or full schema compatibility. Direct DNS resolution for both hosts failed in the development environment; fixture tests only. Provider reference: https://api.star-citizen.wiki/developers and https://skmtc.dev/starcitizenwiki/apis/star-citizen-wiki-api/docs/api/commodities/:commodity/get . Respect attribution and noncommercial restrictions; no media downloads.
- F089 remains Partial: signed peer board display now treats old per-role readiness as unknown even if the enclosing board was recently transmitted. Continuous synchronization remains unimplemented.
- Validation: 155 passing tests, one Qt skip (156 total), Python compilation passed; no Windows installer built. No original requirement reclassified in this batch.

## All-phase continuation — implementation and validation boundaries

- Acquisition: resume missing indexed detail IDs in reviewed batches of up to 20. Commodity index export preserves earlier requested versions. Full all-category acquisition and automatic application remain incomplete. Both provider DNS lookups failed in the local environment; live API status not established.
- Engineering: saved explicit resource allocation scenarios with dependency ordering, zero-condition outage, shield recharge cap and abstract heat budget. Joint manually vetted candidate optimization constrains cost/power/cooling and maximizes entered scores; no catalog-wide fit guarantee. See docs/ENGINEERING-SCENARIOS.md.
- Crew: opt-in cancellable ten-minute inbound/outbound sessions with five-second outbound updates, one pinned sender per inbound session, bounded frame reads, repeated real loopback updates and recovery after invalid packets. Separate local/remote boards; no acknowledgment, discovery, account binding or permanent service. Both sides can explicitly enable directions separately. Desktop prevents database restoration while a session is active; stop sessions on close. Group-key file readiness now expires separately from board creation.
- AI: quality profile may make one additional planning inference, at most three distinct read-only advisor attempts across both passes; optional recent question context uses existing memory consent. Bad refinement leaves earlier evidence intact. Actual Ollama response quality and latency unverified.
- Hardening: reject non-finite category delta JSON; release check refuses redirects; planner commands no longer overwrite typed questions. No new game commands or live telemetry fields were enabled. Narrow AST inspection of 46 runtime Python files found no matching direct eval/exec/compile/__import__, os.system, pickle.load/loads or literal shell=True calls. This is not a comprehensive audit, dependency scan or proof of security.
- Validation: 165 passing tests, 1 Qt skip (166 total), Python syntax compilation passed. Actual loopback sockets and temporary SQLite databases used; Wiki/UEX and model tests use fixtures. No new Windows installer or personal game test. Feature classifications remain 27 implemented, 9 desktop equivalents, 51 partial and 8 gated; do not claim all requirements completed.

## Snapshot-backed ship advisor pass

- F030/F031/F032/F081: ship-role readiness combines stock snapshot margins and same-version UUID-resolved power/cooling/shield records. New exact one-type component optimizer includes stock, minimizes changes on score ties, constrains aggregate added mass and summed component EM max, and excludes ambiguous or nested ports, unknown values and incompatible replacements. Search bounded to 100,000 combinations; no applied changes. Summed EM max is a proxy, not ship signature; joint resource feasibility, actual price/availability and current game fit remain unverified.
- F027/F029/F090/F091/F092: eleven original three-stage game practice plans; no current mechanics claimed. Readiness and practice route deterministically and via allowlisted AI tools. See SHIP-ADVISORS.md for commands, examples and recorded-snapshot evidence.
- Local validation: 181 passing tests, 1 Qt skip (182 total); syntax compilation and full 19,139-record original snapshot import completed. Gladius shield/cooler and C1 Spirit power-plant optimization exercised against original data. No live game/API/Ollama/Windows validation in this pass. Original requirement statuses unchanged; no installer built.

## Joint snapshot loadout comparison pass

- F030/F032/F081/F082: version-pinned joint power plant, cooler and shield optimization uses recorded Online resource Generation/Consumption/Conversion deltas, reconciles selected stock against baseline totals and applies stock-relative deltas. Explicit margin, added mass, summed EM max and substitution constraints; bounded exact search after dominance elimination. Unresolved/nested ports held unchanged. Full-rate arithmetic does not establish actual allocation fractions, thermal physics, connectivity, signatures or game fit.
- F064: reviewed saved plans may explicitly populate the local shopping list to at least planned quantities. The result is recomputed in the same transaction before changes; changed plans rejected, existing larger quantities preserved, repeat idempotent. No purchase or game action. F081/F082 stay Partial.
- Native saved comparison table displays historical version, stock/candidate generation/demand/margins, eligible shield values and port choices. Five new tests plus existing suite: 186 passed, one Qt skipped (187 total). Original archive reimported 19,139 records; actual Gladius shield regeneration 1204 → 1394 at unchanged reported margins; power objective improved recorded margin -8.1 → -0.1 with reduced shield capacity/regen and coolant margin. Full current-patch validation remains open. See JOINT-LOADOUT.md. No installer rebuilt.

## Component outage and recovery pass

F032/F082: stock and revalidated saved joint candidate single-component outage sensitivity, selected multi-port outages, documented full-rate resource deltas, baseline reconciliation, unknown port disclosure and downstream uncertainty. F026/F090: snapshot-backed per-shield damage/downed delay and independent linear recharge with explicit capacity/rate derating, no inferred degradation law or live resources. Planner has five new operations; read-only N-1 advisor is allowlisted for local AI. Six dedicated tests pass; all 19,139 original records imported and Gladius example exercised. Original classifications remain unchanged: full network physics, game validation and real component condition are outstanding.

## Weapon and assembly continuation

- F017/F030/F081/F082: documented top-level parent plus one immediate child compatibility checks with stock UUID or explicit UUID selection; not full recursive assembly editing or a fit guarantee. Manual full-burst/full-refill weapon cycle uses recorded RPM and alpha and entered effective shot capacity/refill/hit percentage; recorded sustained_60s is separate. No actual capacitor-sharing or heat model.
- F026/F030/F033: stock top-level missile rack template selection by documented slot type, size, tags and exact version, nominal damage or lock-time objective; not installed inventory, live combat or actual damage prediction. The original snapshot imported 19,139 records; Gladius six child slots resolved; stock gimbal UUID unresolved. Duplicate rack names require UUID disambiguation.
- 198 local tests passed, one Qt test skipped (199 total); no new Windows build or live game validation. Existing acceptance classifications remain unchanged.

## Signature and procurement continuation

- F034/F065: recorded stock IR/EM shield and quantum states, EM group values and axial cross-section values with unknowns preserved; saved candidate EM-max component deltas reported separately. New joint `stealth` objective minimizes summed eligible component EM-max under existing resource, mass and substitution constraints. It does not predict actual ship signatures or detection distances.
- F015/F064: imported UEX equipment purchase quotes filtered by exact patch, positive price, timezone-aware observation age and terminal ID; conflicting latest reports excluded. Revalidated saved joint plan yields per-item cheapest quoted costs and a single-terminal basket when present, otherwise explicit unknown/partial totals. No live stock, route, inventory deduction or game action.
- Four new Planner operations (103 total); read-only stock signature advisor allowlisted. 203 local tests passed, one Qt test skipped (204 total); original 19,139 records imported and Gladius example exercised. Original acceptance classifications remain unchanged; no new Windows build or live validation. See SIGNATURES-PROCUREMENT.md.

## Recursive configuration and shared capacitor continuation

- F030/F081/F082: recursive explicit candidate-tree validation against selected component templates; unique versioned UUIDs, compatibility checks, cycle/depth/node limits, omitted ports disclosed as unvalidated. Persistent named drafts, export, list/removal, source fingerprint revalidation and native historical metadata dashboard. Existing flat build editor and joint plans remain separate; whole-ship fit, resource feasibility, installed inventory and graphical recursive editing remain unverified or incomplete.
- F017/F026/F082: manual shared energy-pool scenario uses recorded version-matched gun RPM/alpha, entered energy costs, recharge delay and deterministic scheduled opportunities with priority ties. No real capacitor topology, ammo, heat or armor modeling. Full source archive test imported 19,139 rows and saved/reopened a Gladius rack with one documented missile candidate; other ports explicitly unvalidated.
- 210 local tests passed, one Qt skip (211 total); seven additional planner operations (110 total). No new Windows build. Existing acceptance classifications unchanged. See CUSTOM-CONFIGURATIONS.md.

## Unified configuration review and procurement sprint

- Saved recursive configurations are revalidated in a single read transaction before a role-specific readiness and selected-component report. Known subtotals and unknown counts are separated; no installed configuration, unselected equipment, actual combined ship signature or resource feasibility inferred. Read-only AI tool accepts exact saved draft name and role.
- Gross selected equipment basket (including stock selections, no inventory credit), patch/age-filtered historical quotes and budget assessment. Bounded exact directed graph route search minimizes purchase quotes plus manually supplied travel costs, optionally returning to start. Synthetic routes tested, no verified navigation/stock/fuel data. No purchases or write actions.
- 215 passing local tests, one Qt skip (216 total); original 19,139-record archive imported and Gladius draft report and budget tested. No new Windows build. Acceptance classifications unchanged; full graphical tree editor, actual live prices, validated routes and whole-ship custom resource model remain outstanding.

## Mission and economy closure pass

- F012/F042/F043: exact patch/system legal shortlist with recorded standing, crime stat, prerequisite, once-only and chain checks; unresolved values never count as confirmed eligibility. Sequential exact travel-aware task chain supports player-confirmed tasks, prerequisites, explicit execution duration and net income, up to 12 tasks/locations. No live mission sync.
- F039/F040/F044/F045/F091/F092: manual exact multi-commodity cargo basket under shared budget, capacity, stock/demand and fixed fee; profession readiness/checklist integration. Prices and availability must be verified; does not establish game mechanics or actual trade route.
- F030/F031/F081/F082: explicit leaf equipment groups optimized for entered utility within gross purchase budget using validated compatible exact-patch quote candidates; no inventory credit, whole-ship feasibility or full catalog search. Native recursive tree editor can open, edit, validate and save new drafts with explicit selectors. Qt test extended; not exercised locally.
- Source version check 2026-12-13: official RSI deployment confirms 4.10.3-live.13165946; PTU 5.0 separate. All 1,832 imported mission rows carry that LIVE version, 1,139 pass legal/released filters, 353 specify UEC. All 200 commodity rows unversioned. Version match alone does not verify mechanics, content completeness or quotes. See MISSION-ECONOMY.md.
- Local 221 passing tests, one Qt skip (222 total), full snapshot import passed, syntax compilation passed. Local cryptography differs from the Windows requirement. No new Windows installer, independent security audit or live provider validation; retain all original coverage classifications.

## Consolidation pass (post-Build #6)

- Reconciled all 95 original checklist entries verbatim against F001–F095, including the original duplicate Explore/rumor feature. No missing rows, duplicate IDs or unsupported status promotions. Coverage classifications remain 27 implemented, 9 desktop equivalents, 51 partial and 8 gated. This is a requirement traceability and targeted source review, not independent behavioral acceptance of every feature.
- Consolidated all 118 Planner entries into one catalog with categories and operation effects; the searchable catalog and `/planner-help` share this source. Existing command grammar retained, except structured final JSON arguments preserve literal pipes. Offline mode explicitly prevents model calls; recent SQL context is bounded before loading. See CONSOLIDATION.md for exact baseline, tests and blockers.

## Feature-closure pass (post-Build #7)

- The 51 partial and 8 gated rows now have individual acceptance criteria in [FEATURE-CLOSURE.md](FEATURE-CLOSURE.md); no status promotions without full evidence.
- F009–F014, F016, F095: explicit patch coverage counts and baseline targets separate exact, other and unversioned records. No live provider access or completeness claims.
- F003, F094: recent memory serialized as untrusted excerpts, not privileged assistant messages. Actual model adherence remains unverified.
- F017, F030–F032, F081: compatible root/child candidate picker uses exact UUID, parent templates and known eligibility checks; explicit owned-quantity budget deductions do not establish actual account ownership.
- F041, F066: fuel search stores predecessors rather than copying complete paths in the frontier. Manual fuel and graph assumptions unchanged. F042: reject case-ambiguous mission names.
- F089: strict authenticated JSON validation for both file and signed LAN crew packets. F021, F024–F025, F051: audio buffer cleanup on failures, bounded transcription output; hardware not tested.
- F047, F076: explicit structured JSON observation replay, with strict chronology and coverage; no live telemetry, state changes or alerts.
- Local 238 tests passed, one Qt test skipped (239 total), full snapshot imported (19,139 rows), syntax compilation passed. Local cryptography 46.0.4 is not the Windows release requirement.

### Integration reliability evidence (post-Build #8)

See [Integrated reliability](INTEGRATED-RELIABILITY.md): explicit incremental delta preview and idle queue (F009/F016), versioned entity lookup (F010/F011/F012/F014), selected resource group coverage (F017/F030/F031/F032), named declared context presets (F003/F062), one-shot signed receipts (F089), hide-to-tray disarm (F051), overlay opacity (F004), historical replay changes (F047), and exclusive diagnostic output. All 95 original rows retain their existing classification: these additions do not meet all external acceptance criteria. Build #8 passed 239/239 tests and strict audit; current source 247 local passes / 248 total, Qt pending.

### Advanced integration evidence (Build #9 successor)

The source pass adds exact-category/version ranked lexical retrieval, explicit persistent conversation session boundaries, role-sensitive stock readiness, review-only delayed Wiki acquisition, strict upstream decoding, direct leaf stock-relative resource changes, recurring signed crew receipts, prioritized log notices, and explicit SQLite/FTS integrity checks. A legacy-backup restore test exercises the session migration. No original classification is promoted: embeddings and actual inference quality, reliable live provider acquisition, full installed ship-resource feasibility, physical crew network behavior, genuine live alerts, adaptive hardware resource management and end-to-end installed use remain unverified. See [ADVANCED-INTEGRATION.md](ADVANCED-INTEGRATION.md) for scope and evidence.

### Contextual retrieval continuation (after Build #10)

F002/F003/F014/F094: bounded fixed-vocabulary expansion and single-ship follow-up reference grounding; exact observed-build constraints and persistent session isolation remain in effect. Three added regression cases cover anchor/filter behavior, ambiguity and session boundaries, and EM vocabulary expansion. Isolated SQLite FTS expression verified with synthetic records. Full successor regression, actual Ollama quality, semantic embedding retrieval and hardware tests remain pending. Original classification totals unchanged.

### Local hybrid retrieval continuation (post-Build #11)

F002/F009/F014/F094: opt-in bounded lexical + vector rank fusion using local Ollama /api/embed, 12 candidates maximum, up to four selected records, exact name protection and existing observed-build scope. Light/offline and anchored follow-ups remain lexical. Strict vector shape, dimension, finite values, nonzero magnitude, model identifier, input and response bounds; failures revert to lexical evidence. Four fixture-based regression cases added, pending Windows execution. No actual embedding inference or full-corpus vector index validation; no acceptance status promotions.

### Context budgeting and resource guard continuation

F002/F003/F094: priority-based bounded local model prompt packing; preserve current question and system instructions, report omitted optional sections, preserve citation/source alignment for successful inference, and use offline fallback for oversized required content. Optional Windows system-wide available physical RAM guard caps per-request inference mode, skips optional model planning and semantic reranking on downgrade, and leaves preferences unchanged. Diagnostic available-RAM reporting added. Four regression cases added (combined semantic/context successor expected 268 tests). CI and actual hardware validation pending. CPU/GPU/VRAM resource adaptation, exact token counting and model quality remain outstanding. No acceptance status promotions.

### Hardware resources and local vector corpus continuation

F002/F009/F014/F094: explicit resumable persistent model-digest-scoped local vector index, current representation checks, exact-version filtering, bounded corpus scan, lexical merge/fallback and three desktop index controls. F003/resource objectives: optional Windows system CPU cap plus separately enabled NVIDIA GPU/VRAM cap, device diagnostics and unknown-reading handling. Seven additional fixture-based regression cases; isolated SQLite batch/freshness/filter SQL passed. Full source suite, Windows packaging, actual hardware/model inference, full snapshot vector coverage and performance remain unverified. No feature status promotions.

### Exploration and proactive recommendations continuation

F007/F008/F011/F045/F051/F085/F091/F092/F093: exact-version direct-child exploration leads with resource flag uncertainty, manual survey register and state transitions, goal-sensitive next steps integrated into briefing, survey reminders via existing opt-in loop, and expanded original training checklists. Five new Planner commands (134 total), seven new fixture tests (282 combined expected). No live discoveries, new upstream knowledge acquisition or verified gameplay availability. Full Windows and actual snapshot validation pending; original acceptance classifications unchanged.

### Multi-crew and engineering continuation

F017/F030/F032/F082/F089/F090: local crew objective lifecycle, explicit encrypted and signed open-objective snapshot sharing, remote/local isolation, legacy packet compatibility when sharing is off, bounded retry backoff and recovery counts during existing private LAN sessions. Manual multi-stage engineering scenario with persistent resource/condition overrides, shield carryover and accumulated positive excess heat. Four additional Planner commands (138 total) and seven fixture tests (289 combined expected). No persistent unattended connections, remote edits, verified game physics or live data. Original feature status classifications unchanged; Windows CI and physical hardware acceptance pending.

### Patch reconciliation and recovery continuation

F009/F016/F095: exact-patch local gap reports, reviewed additive Wiki reconciliation (matched UUIDs only, historical and absent entities retained), scheduled acquisition uses additive path. F074/F075/F077/F094 and recovery objectives: staged backup inspection with FTS integrity check, standalone verified recovery copy, pre-restore checksum reporting and optional idle periodic integrity checks. Seven fixture-based tests (296 expected combined), Windows run pending. Existing 138 Planner operations unchanged; new controls are native Diagnostics/Dashboards. No upstream completeness, automatic corruption repair or stable release claim. Original classifications unchanged.

## Integration audit continuation

See [INTEGRATION-AUDIT.md](INTEGRATION-AUDIT.md). All 95 requirement IDs were verified present and unique; counts unchanged. Conversational evidence retrieval fails closed if a numeric observed build cannot resolve to one snapshot version; model-selected unscoped advisors are suppressed on observed builds. Native Settings now exposes four previously command-only local AI/resource preferences. Memory-clear and restore operation boundaries hardened. Three added regression cases and expanded existing Qt assertions; 299 combined expected tests, not yet executed. No status promotions.
