# Snapshot-backed ship readiness and component planning

These commands analyze the imported data locally. They neither read live ship sensors nor change equipment, game controls, saved drafts or purchases. The supplied snapshot is tagged `4.10.3-LIVE.13165946`; check your installed game version before relying on a comparison.

## Ship readiness

`/ship-readiness Gladius | combat` provides role-relevant ship fields, stock power/cooling generation minus recorded usage for shield and quantum states, stock power plants/coolers/shields resolved by exact item UUID and version, and shield recharge delays where present. Missing values remain unknown. A negative reported margin is a prompt to inspect allocation, not proof the ship is broken. Roles: combat, hauling, mining, salvage, medical, exploration, engineering.

## Component plan

`/component-plan Gladius | Shield | regen | 100 | 1000 | 2`

Arguments: exact ship name; type; metric; maximum aggregate mass increase; maximum aggregate component EM-max increase; maximum number of substitutions (whole number 0–16). Both limits are in the stored source units. Negative deltas offset increases. Supported type/metric pairs: Shield/capacity, Shield/regen, PowerPlant/generation, Cooler/generation.

The search uses up to 100,000 combinations over at most 16 eligible ports, keeping stock as an option. It maximizes the selected recorded metric, then minimizes changes, added mass, added EM max, and breaks remaining ties deterministically by component names. Replacement candidates must satisfy documented patch, size, subtype, tag, UUID, name and editable leaf-port checks, and have all required numeric fields. Unresolved or nested ports are excluded, reported unchanged and omitted from totals. No approximate answer is returned when the search limit is exceeded. The summed component EM-max comparison is NOT a ship signature calculation. This is a one-component-type-at-a-time candidate search; it does not establish joint power/cooling feasibility, dynamic regeneration, costs, inventory or in-game availability. No changes are saved; manually verify and use the existing build editor for supported draft substitutions.

## Practice plans

`/practice-plan` lists 11 original practice topics. `/practice-plan engineering`, `/practice-plan racing`, and `/practice-plan data running` provide three-stage preparation, controlled practice and review prompts. They distinguish unverified/announced game mechanics from demonstrated availability. Not patch-validated walkthroughs.

The Planner includes all three operations. Read-only AI tools may use readiness and practice; the deterministic router supports single-role readiness and exact practice-plan requests. The numerical optimizer is explicitly invoked, not exposed to autonomous model tool selection.

## Reproducible evidence from supplied snapshot

Imported 19,139 rows. Gladius stock shield health 6,336, reported sustained pilot DPS 1,186.9; power shield-state margin −8.1 segments. With mass-increase cap 100, summed EM-max-increase cap 1000 and two substitutions, both FR-66 candidates yield recorded aggregate regeneration 1,394 vs stock 1,204; both Glacier cooler candidates yield generation 76 vs 68. Both selections have zero aggregate recorded mass/EM-max increase. C1 Spirit with one substitution and the same limits: JS-400 candidate, 21 vs 20 generation, mass delta 0 and summed component EM-max delta +500. These results are local data comparisons, not validated upgrades, not current patch recommendations and not actual ship-system observations.
