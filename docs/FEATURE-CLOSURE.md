# Feature closure — acceptance criteria and validation plan

Verified baseline: Windows Build #7, source `4a6cbe4baa764e87773718f672b635732c92f5a1`, 229 tests passed, strict dependency audit passed, frozen smoke and installer passed. This pass preserves the original 95 requirement identifiers and classifications. The following criteria are additional acceptance gates for each open (partial or gated) row; see the 2026-12-18 reconciliation below for current totals. Passing one local criterion is not closure of the whole requirement. Current changes have not been Windows-built. External data and actual model/hardware checks remain blocked or deferred; no game input automation is enabled.

## Ten-phase evidence

| Phase | Work in this pass | Remaining gate |
|---|---|---|
| Knowledge | Local exact-version coverage; full archive import | Live, licensed, complete provider refresh and authoritative reconciliation |
| AI | Bounded recent history as untrusted excerpts | Actual model outputs and grounded-answer evaluation |
| Engineering | Compatibility-driven root/child picker; owned-item cost deduction | Complete installed hierarchy, resources, physics and game fitting |
| Mission/economy | Case-ambiguous task rejection; net equipment costs | Verified contract eligibility and price/demand reports |
| Navigation | Predecessor route reconstruction, reserve/refuel regression | Verified location graph, access and measured fuel |
| Multicrew | Strict JSON for authenticated file and LAN reports | Physical peers, ACK/session semantics, account identity |
| Voice | Buffer cleanup on failure, bounded transcription | Windows audio devices, latency, wake/disarm and playback |
| Interface | Native candidate picker and replay file selection | New Qt runtime, accessibility and usability |
| Telemetry | Bounded chronological structured replay, no live-state change | Permitted stable live schema and actual fixtures |
| Security/release | Tests, source traceability, baseline updated | Clean new Windows run, independent assessment and hardware acceptance |

## Partial requirements — explicit closure criteria

| ID | Acceptance criterion beyond present implementation | Required evidence |
|---|---|---|
| F003 | Persona consistently communicates snapshot limits and never invents awareness | Actual local model evaluation, adversarial and normal prompts |
| F004 | Persona keeps the fictional visor/mobiGlas framing and the glance line stays readable on a second monitor, without claiming game HUD access | Actual local model check and a look at the target monitor; user acceptance |
| F009 | Enumerate supported licensed Wiki categories, fetch full authorized records, stage deltas, validate counts and rollback without destroying player data | Direct provider response fixtures, full refresh reconciliation, terms review |
| F010 | Match ship identity and version against authorized current source; distinguish duplicates, variants, missing and retired ships | Versioned provider inventory and collision reconciliation |
| F011 | Match location identities and build verified navigable links separately from location counts | Versioned provider data and measured route/availability fixtures |
| F012 | Reconcile mission identities and currency, prerequisites, release state, availability and version | Authorized snapshot and sanitized actual contract samples |
| F013 | Establish lore/Comm-Link coverage against authorized source and attribution/redistribution limits | Source manifest and permission review |
| F014 | Rank validated numeric fields with known units, identity, patch and missing values | Cross-category verified item fixtures and sample ranking comparison |
| F015 | Fetch current UEX reports, distinguish age/patch and actual availability from quotes | Live endpoint response and error/limit tests |
| F016 | Detect version change, stage relevant complete updates, show differences and safely roll back | Actual update across two source patches; Windows timer and failure test |
| F017 | Resolve documented nested component data, units and complete resource topology or clearly limit each metric | Real component templates, missing mount resolution, measured scenarios |
| F020 | Play original persona callouts once per eligible event and suppress repeats | Windows speaker test and session event fixture |
| F021 | Select and play voice samples for each preset with configured voice and rate | Windows local speech/Piper playback evidence |
| F024 | Complete distinct pilot/gunner dialogue with no overlap, cancellation and failure recovery | Two configured local voices on Windows |
| F025 | Persist persona voice mappings; verify rate/volume and unavailable voice handling | Windows restart and audio output tests |
| F026 | Compare documented weapon alpha and target shield metrics against known test conditions | Verified snapshot fields and game observations |
| F027 | Ship-specific game-only training matches current patch mechanics and produces useful practice feedback | Arena Commander practice and sourced mechanics |
| F028 | Game-only FPS/vehicle advice distinguishes game weapon stats and conditions from unsupported damage claims | Versioned in-game item and vehicle observations |
| F029 | Practice drills work for current game controls and mechanics | In-game practice acceptance |
| F030 | Full selected/installed fit, role priorities, equipment availability and resource constraints validated | Complete equipment hierarchy and in-game fit evidence |
| F031 | Recommendations reflect actual saved installed equipment, role requirements and explicit unknowns | Role scenarios with real configurations and user acceptance |
| F032 | Power and cooling model matches observed resource allocation behavior including failure | Measured game engineering states and network topology |
| F033 | Warning and countermeasure guidance corresponds to verified game mechanics and trigger | Sanitized game event and current-patch observation |
| F034 | Distinguish actual observed signatures from calculated proxies and verify resource tradeoffs | Recorded game signatures under controlled states |
| F036 | Lights change only through an official action the game lists, when the player asks | Live `/actions` output naming the lights action and one toggle in game |
| F038 | Trigger systems review only on a confirmed supported post-combat event, no false or repeated triggers | Actual sanitized event sequence and negative fixtures |
| F039 | Validate UEX interface, attribution, throttling, schema and cache expiry | Direct provider integration tests |
| F040 | Combine verified trade quotes with feasible navigation, cargo and stock/demand limits | Dated provider reports and route fixtures |
| F041 | Route solver uses verified access, directed measured fuel/time, reserve and stop constraints | In-game measured graph and route comparison |
| F042 | Plan feasible actual contracts with confirmed prerequisites, execution durations and costs | Live or sanitized player-confirmed contract chain |
| F043 | Compare actual faction standing and contract requirements with accurate scale, eligibility and missing bounds | Player-provided standing and contract examples |
| F044 | Combine mission and commodity execution costs, cargo, demand, time and verified legs | Measured joint scenario and current quotes |
| F046 | Opt-in log readers (achievement kills, incident review, replay) recognize their markers on a real build, with rotation and stale-state handling | Sanitized real Game.log and crash log samples per supported marker; never fabricate |
| F047 | Official stream fields, units and freshness match what the live game shows; fields the schema lacks stay unknown | Live session on a 5.0 build with the official API, stall and reconnect observations |
| F050 | Official client connects to a live 5.0 game with the passphrase, survives game restarts and stops on a rejected passphrase | Real loopback session with the game, interruption and wrong-passphrase tests |
| F051 | Proactive voice alerts are opt-in, deduplicated, accurate and stop cleanly | Windows audio plus event/reminder fixtures |
| F053 | Every action the game lists is shown; each request sends only the actions it names (up to three) and respects rate limits; self-destruct and AI-picked ids wait for a confirmation | Live `/actions` output, landing gear and scanner ping tests in game, self-destruct held until confirmed |
| F060 | Import supported actual Open Hangar/Hangar Sync format without credentials; preserve duplicates and validate identities | Sanitized authorized export examples and schema docs |
| F061 | Distinguish owned, available, unavailable and unknown using actual player-confirmed state | Player-confirmed hangar availability examples |
| F062 | Track player-confirmed faction/org roles and provenance, persistence and updates | Authorized manual/export data; no credential scraping |
| F063 | Validate pledge/buyback/CCU status and same-currency calculations against player-entered verified quotes | Sanitized authorized account exports/quotes, not live account access |
| F065 | Validate recorded IR/EM/CS and compare detection proxy against actual supported observations | Measured signature states; no fabricated detection distances |
| F066 | Compare range estimates with measured consumption/reserve under specific game conditions | Game-measured route, ship and fuel data |
| F081 | Optimize compatible complete configurations under realistic resource, cost, ownership and availability constraints | Full-catalog fixture, in-game fit and budget validation |
| F082 | Simulate resource/failure/recharge behavior with verified game rules and report unsupported fields | Game engineering and weapon measurements; model comparison |
| F084 | Track ranks and progression with verified standing scale and mission outcomes | Player-confirmed progression examples |
| F085 | Expiring location reports identify provenance and do not imply unverified live threats | Player report and expiry tests; authorized feed if available |
| F086 | Repair reminders reflect accurate condition data, opt-in and no repeated alerts | Player condition examples and supported damage event fixtures |
| F088 | Trigger after-action debrief only from confirmed supported end event; include sourced journal and optional voice | Game event fixture and Windows playback |
| F089 | Local crew roles, objectives and contingencies stay consistent; shared state stays retired and old peer rows never affect planning | Synthetic crew scenarios and negative isolation tests |
| F090 | Explain repair/RMC/wear using current verified mechanics and measured condition | Versioned sources and in-game practice |
| F091 | Validate each listed profession and gameplay mechanic as released, announced or unavailable; supply accurate examples | Current-patch source review and practical acceptance per feature |
| F092 | Validate listed FPS, quantum, economy, systems, org, patch and market use cases separately | Evidence per subsystem, not generic retrieval alone |
| F095 | Verify community hooks against authorized real schemas, version, rate limits, failure handling and data rights | Direct provider test and source terms review |

## Gated/deferred requirements

| ID | Gate / decision |
|---|---|
| F037 | The official self-destruct action always waits for a separate confirmation and is never sent by Nexus on its own. |
| F057 | One voice phrase maps to one official action, and a sentence can name up to three; stored multi-step macros stay off by design. |

## Retired requirements

Retired in the personal-only build and kept here only for traceability; they have no closure criteria. F048 (overlay), F052 (background Game.log watcher), F054 (keypress injection), F058 (keybind execution stub), F072 (one-click log monitor) and F078 (overlay mode). See FEATURE-ACCEPTANCE.md.

## 2026-12-18 reconciliation

Nexus 0.8.4 at `409dd50` (Windows build #282, 1,099 tests). The personal-only scope and the official telemetry decision moved six rows to Retired, F036 and F053 from gated to partial (official confirmed actions), and F072 out of the partial list. Totals: 25 implemented, 8 desktop equivalents, 54 partial, 2 gated, 6 retired; 56 open IDs have closure criteria above. Nothing below this section has been re-verified in the live game.

## Local validation

- 239 tests executed: 238 passed, one skipped (Qt unavailable); Python compilation passed. Tests cover compatibility scope and duplicate UUIDs, declared owned counts, exact version coverage, historical context role, path reconstruction, duplicate authenticated fields, recorder cleanup, bounded transcription, chronological structured replay and duplicate task identities. Existing Qt smoke extended with candidate picker interaction, to be exercised by Windows CI.
- Full supplied archive: 19,139 rows / 108 categories; 11,272 exact `4.10.3-LIVE.13165946`, 7,867 unversioned, no other versions in supplied import. Ships 311/311, locations 2034/2034, missions 1832/1832 baseline row counts. This is not verification of present patch, unique entities or completeness.
- Gladius: 16 unassigned editable root ports discovered; 23 documented candidates for `hardpoint_shield_generator_left`, including exact stock AllStop UUID. A picker candidate still does not guarantee actual game fit. Limits are documented in USER-GUIDE.md.
- Local crypto 46.0.4; Windows requires the current requirements range. No local dependency vulnerability assertion. Replay file does not supply live state. Historical context labeling mitigates, but does not eliminate, prompt injection. Code signing, independent security review, actual models, audio, network integrations and game/hardware acceptance remain unverified.

## Build #33 matrix re-audit

All 95 original IDs are present; 27 implemented, 9 desktop equivalents, 51 partial and 8 gated. All 59 open IDs have explicit closure criteria above. Build #33 verified 376 tests and packaging, including installed startup, same-version reinstall/uninstall, preservation and 459-file integrity. The source now includes expiring manual hangar availability and filtered stock comparison (F061), but actual in-game availability is not accepted. Updated evidence in FEATURE-ACCEPTANCE.md reflects intervening crew, expedition, local AI and knowledge acquisition improvements. Prioritize local deterministic gaps first, then authorized provider responses and real Windows/model/audio/game evidence. No status promotions. This is a matrix and targeted source audit, not independent security assessment or exhaustive behavioral acceptance.

## Build #135 re-audit

F047 and F050 are now partial (experimental read-only implementation exists), not personally accepted. Current totals: 27 implemented, 9 desktop equivalents, 53 partial and 6 gated. All 59 open IDs retain closure criteria. No automated game controls are enabled. Actual game compatibility, authorization, units and supported live fields remain outstanding.
