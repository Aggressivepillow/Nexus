# Remaining partial-feature implementation priorities

Build #158 succeeded; #159 pending at this review. All 53 partial IDs assigned exactly one primary workstream below for triage; prerequisites overlap. No status promotions or personal acceptance. Six deferred game-control IDs remain out of scope. Original FEATURE-CLOSURE.md remains authoritative for acceptance.

## Local implementation candidates (7)

P1 — improve local integration, bounded calculations and explicit unknowns; actual data acceptance still required.

- F014: Item finder (highest damage, best regen shields, stealth armor, etc.)
- F040: UEX route optimizer
- F041: Route planner with long-distance refueling suggestions
- F042: Mission efficiency advisor (chaining missions)
- F044: Commodity + mission combo planner
- F091: Additional gameplay systems (racing, medical, data running, fuel, boarding, base building, insurance, group/org play, seasonal events)
- F092: Less-explored areas (FPS combat depth, quantum precision, economy loops, ship systems interaction, org tools, patch automation, audio/visual cues, player-driven markets)

## Authorized source or export evidence (10)

P2 — source schema, rights, actual patch coverage and redacted export fixtures. Do not promote on synthetic data alone.

- F009: Absolute complete knowledge base builder (Wiki API) — initial acquisition now covers all item groups and the full Galactapedia; awaiting live-provider acceptance
- F010: Full ships coverage (311 ships)
- F011: Full starmap (2,034 locations)
- F012: Full missions (1,832 missions)
- F013: Full Galactapedia + Comm-Links lore — Galactapedia bulk text implemented; Comm-Link bodies remain incremental
- F015: Price & best deal finder (live UEX commodity prices)
- F016: Ship analysis + live update function for new patches
- F039: Live UEX public trade data integration
- F060: RSI hangar import (Open Hangar / Hangar Sync JSON)
- F095: Community data hooks

## Model, Windows audio or physical peer acceptance (9)

P3 — installed application, local model, sound devices or physical two-host observations.

- F003: Subtle AI self-awareness flavor ("From the data I have...")
- F004: mobiGlas / visor HUD / ship systems presence flavor
- F020: Iconic lines system (flight combat lingo, Warhammer-style, naval/pilot signs)
- F021: Voice samples for multiple personalities
- F024: Multi-crew voice synthesis sample (pilot + gunner)
- F025: Voice personality tuning system
- F051: Proactive voice warnings
- F072: One-click background service starter
- F089: Multi-crew framework + shared state

## Permitted game interface prerequisites (5)

P4 — actual supported log/telemetry and event fixtures; no inferred combat-end signal or automatic game controls. F088 manual debrief is available.

- F046: Game.log parsing (quantum, cargo, weapons, power, missile locks, shields, etc.)
- F047: Advanced telemetry parser (shield %, power pips, IR signature, fuel %, hull damage location, missile type, overheat, quantum state)
- F050: gRPC telemetry client (Star Citizen 5.0+ local API)
- F038: Automatic post-combat systems check
- F088: After-action summary / voice debrief

## Gameplay mechanics and player-confirmed observations (22)

P5 — real patch measurements, equipment, contract, standing, account or player-entered evidence. Local refinements possible but cannot close without these.

- F017: Deep parameters (missiles, shields, power, cooling, etc.)
- F026: Damage assessment (weapon alpha vs target shield HP)
- F027: Combat training mode (tips for fighting specific ships)
- F028: FPS vs ship/vehicle advice (railguns, rocket launchers, etc.)
- F029: PvP combat guide + training drills
- F030: Ship-specific recommended loadouts
- F031: Role-based configuration advice
- F032: Power management advice
- F033: Missile defense guidance
- F034: Stealth mode (power management, low-signature advice, behavior tips)
- F043: Reputation-aware mission recommendations
- F061: Ship availability from hangar
- F062: Reputation / org tracker
- F063: Buyback / CCU awareness
- F065: Signature calculator
- F066: Fuel / quantum range estimator
- F081: Loadout optimizer
- F082: Loadout simulator
- F084: Rank tracker
- F085: Threat warnings / threat levels by location
- F086: Repair reminders
- F090: Maintenance systems knowledge (engineering terminals, RMC, component wear)

## Local implementation sequence

1. F040/F041: combined cached commodity spread and recorded fuel route screen, implemented in this batch; bounded top-15 candidates, exact terminal-to-location mapping, no return or repositioning claim. CI pending.
2. F014: numeric ranking provenance and field/unit coverage checks; withhold unsupported comparisons.
3. F042/F044: integrate recorded mission/trade timing and fuel feasibility with transparent cost accounting; keep manual estimates and source age distinct.
4. F091/F092: capability and data availability review per gameplay system, then implement only grounded remaining deterministic gaps.

Data and interface workstreams may still require new code following verified fixtures. These assignments are engineering triage, not a claim that all non-P1 code is complete. No live provider requests or hardware acceptance performed in this pass.
