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
