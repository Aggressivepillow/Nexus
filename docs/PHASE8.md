# Phase 8 — remediation batch 1

This batch adds deterministic offline tools to the existing 0.7.0 development preview. It is not a release or a claim of live game validation.

## Planning commands

- `/resources Gladius`: stock snapshot generation versus reported shield and quantum usage, including signed segment margins; missing fields stay unknown.
- `/check-fit Gladius | hardpoint_power_plant | PowerPlant | Regulus`: exact port and item lookup, declared size/type/subtype, version and required-tag checks. Passing is only a candidate, not a full compatibility guarantee. No replacement or game input is performed.
- `/leg-set Aberdeen | Hurston | 5`: **example format only**, not an actual travel time. Enter measured times from your own game. Directed edges persist locally; the reverse direction is never assumed. `/legs`, `/leg-remove origin | destination`, `/navigate origin | destination` use the manual graph. Dijkstra minimizes entered times, not fuel or validated travel distance. Review saved legs after a game patch.
- `/task-set task | minutes | net UEC | prerequisite`: optional prerequisite is another exact task name. Include travel and costs. `/tasks`, `/task-remove name`, `/itinerary minutes` build a greedy feasible order; not a maximum-profit optimizer. Missing/cyclic dependencies and tasks outside the budget remain unscheduled. No automatic mission acceptance.
- `/crew-set role | player`, `/crew`, `/crew-remove role`: local roster only; not a shared multiplayer session.
- `/explore Aberdeen`: source-attributed snapshot lead, not live discoveries or fictional rumor generation.

The Planner desktop tab provides input templates for these commands; hints are not submitted automatically. Settings can copy a validated Ollama pull command for manual review and execution. Neither feature downloads or starts a process automatically.

## Verification and open gates

The regression suite passed on Linux (65 passed, one Qt test skipped). The Gladius resource audit, oversized component rejection and Aberdeen location lookup were exercised against the imported 19,139-record snapshot. The snapshot is versioned; none of these results certify the current game patch. Qt rendering, actual audio, Ollama inference, game telemetry and Windows packaging are not verified.

Still open: nested-mount and whole-loadout validation, actual optimization under power/cooling constraints, live route/fuel graph, automatic mission prerequisite ingestion, realistic combat simulation, shared multicrew, immersive rumor mode, supported structured telemetry, global push-to-talk, continuous wake, neural TTS, per-persona voices, audio output selection, complete graphical loadout editor, guided model download, incremental knowledge updates, signed application updates, dependency/license review, installer build, in-game acceptance and performance tests. See RELEASE-GATES.md. No automatic Windows build triggered by this batch.

## Batches 2–3 — implemented scope
- `/build-create`, `/build-set`, `/build-show`, `/build-remove`, `/build-delete`, `/builds`: saved version-bound leaf-hardpoint substitutions; known stock generation deltas only, not complete loadout feasibility. Structured fit verdicts prevent display strings from authorizing a substitution.
- `/combat-model`: sequential game shield/hull pools with user-entered DPS, hit fraction, regeneration and hull reduction; no real-time prediction.
- `/profit`: user-entered quantity, prices, cost, duration and success probability; expected value assumes all expenses paid even on failure, zero revenue on failure.
- `/crew-guide`, `/rumor`, `/journal-add`, `/journal`, `/journal-clear`: role checklists, source-backed exploration leads and bounded local journal. New recognized log events can be journaled with explicit session opt-in; no historical replay, raw logs or audio retained by this feature.
- Planner adds eleven new command forms. These are structured command controls, not a visual drag-and-drop loadout designer.
- Optional global Ctrl+Alt+F9 recording toggle uses Windows RegisterHotKey (no key capture hooks or game input). Press once to begin, again to finish, maximum 30 seconds. Off on startup; user must review transcript. Windows actual behavior is untested.
- Optional extended wake listening repeats local 60-second recognition windows for up to approximately ten minutes or until the first recognized phrase; disarm, hide to tray or close stops the session. It does not auto-submit or resume listening after transcription. Windows default input is used for wake recognition.
- Category delta: Diagnostics exports existing category fingerprints and imports a trusted-checksum JSON delta. Schema: `{"format":"sc-copilot-category-delta-v1","categories":{"ships":{"base_sha256":"<exported hash>","records":[...]}}}`. Each listed category is replaced in one transaction; omitted categories and player data remain unchanged. An empty array deletes the category. New categories use SHA-256 of empty bytes. Hash algorithm: each UTF-8 stored JSON body sorted by SQLite binary order, prefixed by its 8-byte big-endian length. 64 MiB delta maximum. A stale baseline or invalid hash rolls back all changes. Trusted checksum is not a digital signature. Mixed patch data remains possible; category updates are manual, not fetched automatically.

## Remaining gates
Complete multi-part optimization, visual loadout editor, live UEX, live supported telemetry, indefinitely repeating wake listening, true global hold-to-talk, neural TTS, per-persona voice and independent output-device selection, trusted signed updater, automated delta publisher, real Windows build and in-game/audio/Ollama performance validation, dependency and licensing audit. No production release claimed.
