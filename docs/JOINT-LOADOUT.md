# Joint loadout comparisons (native desktop)

The joint planner compares editable leaf PowerPlant, Cooler and Shield ports in a single, version-pinned snapshot. It reads exactly one documented `Online` state per component. `Generation` adds output, `Consumption` subtracts input, and `Conversion` consumes the declared input and produces the declared output. Only Power/Coolant channels and Shield conversion output are supported. Component shield capacity and regeneration use the separate recorded shield metrics. Missing, ambiguous or unsupported component states are excluded rather than treated as zero; excluded ports remain unchanged. The selected stock resource totals must reconcile with the ship's recorded shield-state budget. The model applies stock-relative component deltas to the ship's recorded generation and demand, preserving the rest of the baseline. It uses full rates, not actual allocation fractions, thermal behavior, topology, or observed game state.

## Planner commands

- `/joint-plan Gladius | regen | -10 | 0 | 100 | 1000 | 2` — maximize eligible shield regeneration; explicitly allow a power margin down to -10 recorded segments, require a nonnegative coolant margin, limit added mass to 100, summed component EM max increase to 1000 and changes to two. Choose `capacity`, `power`, `cooling` or `stealth` instead of `regen` (power/cooling maximize margin; stealth minimizes summed eligible component EM-max, not actual ship signature). Negative targets are explicit deficits, not recommendations or safety margins.
- `/joint-save Regen comparison | Gladius | regen | -10 | 0 | 100 | 1000 | 2` — save the comparison and review token. Existing names are not silently overwritten.
- `/joint-list`, `/joint-show Regen comparison`, `/joint-remove Regen comparison` — manage local plans. In Dashboards, select **Loadout comparisons** and refresh for historical side-by-side stock/candidate metrics and port changes.
- `/joint-shopping Regen comparison | REVIEW_TOKEN` — copy the exact token from the saved-plan review. Recompute the current result in the same write transaction; if different, reject. The shopping list is updated to at least the planned quantities, preserving any larger existing quantities. Repeating the same action is idempotent. No actual purchases, inventory deductions or equipment changes. Review price/availability and compatibility in game.

Search is bounded to 16 eligible ports, at most 256 candidates per port and 100,000 combinations after safe dominance elimination. If the exact search exceeds the limit, reduce the scope through another ship or use the single-type optimizer. No approximate result is substituted. Stock is always included before dominance elimination. A 1e-6 tolerance accommodates floating-point arithmetic; this is not a verified game calculation.

## Actual local snapshot checks

The supplied archive imported 19,139 records. For Gladius (`4.10.3-LIVE.13165946`), with constraints power margin >= -10, coolant margin >= 0, added mass <= 100, added EM <= 1000 and four substitutions:

- `regen`: two FR-66 replacements for AllStop, eligible regeneration 1204 → 1394, capacity 6336 unchanged, power margin -8.1 unchanged, coolant margin +31.9 unchanged.
- `power`: two HeatSafe coolers and two Cloak shields; power margin -8.1 → -0.1, coolant margin +31.9 → +7.9, eligible regeneration 1204 → 808 and capacity 6336 → 4488. This demonstrates an explicit tradeoff, not a blanket recommendation.

These are recorded state deltas, not a verified current-patch fit or game resource simulation. Port-level compatibility is based on documented type, size, tags and version; nested assemblies are excluded. Summed EM max is not actual ship signature. Windows UI, actual game resource allocation and live prices remain unverified.
