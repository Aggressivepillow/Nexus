# Recorded signatures, low-emission planning and procurement

These advisors operate entirely on local imported records. They do not read live telemetry, control the ship, purchase equipment, or request external data.

## Signature assessment

`/ship-signatures Gladius` displays the recorded shield-state and quantum-state IR and EM values, recorded EM groups, and length/width/height cross-section values. Missing or invalid fields are unknown. Group totals are not assumed to equal ship-level readings. No detection distance, sensor model, or change to the ship's actual signature is predicted.

`/joint-plan Gladius | stealth | -10 | 0 | 100 | 0 | 4` minimizes the summed eligible component EM-max delta while preserving explicitly entered minimum power and coolant margins, maximum added mass and EM-max, and substitution count. Negative power margins are explicit user-selected deficits, not a recommendation. The same bounded search, stock reconciliation, exact version and port compatibility checks apply as for other joint objectives. No component IR or current-state EM is inferred from this objective. Save with `/joint-save Quiet | Gladius | stealth | -10 | 0 | 100 | 0 | 4` and compare with `/saved-signatures Quiet`; the saved comparison is recomputed against current records, rejecting changed results.

## Procurement

`/equipment-prices Shield | FR-66 | 90` lists up to twenty imported UEX purchase quotes for an exact equipment name. Supported categories are the same as `/check-fit`. The final argument is an explicit age limit in whole days (1–365). Only positive purchase prices with exact matching game version, timezone-aware observation timestamp and valid terminal identity qualify. Future and expired quotes are excluded. Keep only the latest quote per terminal; conflicting latest prices or names at the same timestamp exclude that terminal. These are snapshot quotes, not live pricing or stock.

`/joint-procurement Quiet | 90` verifies a saved joint plan against the current snapshot, resolves changed components by exact UUID and version, totals quantities and reports the cheapest independently quoted purchase for each item. If any price is missing, the total is explicitly partial and no complete basket is claimed. If all items have quotes, it also checks for the cheapest complete basket at one terminal ID with consistent names. A basket is an arithmetic comparison, not a verified route or available inventory. No costs for travel or other fees are included; player inventory is not deducted. Existing `/joint-shopping` remains the explicit reviewed shopping-list operation. No purchase occurs.

## Original snapshot validation

19,139 original records imported. Gladius, version 4.10.3-LIVE.13165946: recorded shield-state IR 8711 and EM 22078; quantum-state IR 7263 and EM 40520. The example low-EM candidate selected two HeatSafe coolers, one DeltaMax plant and one Cloak shield, holding the other shield unchanged. Summed component EM-max delta -8140; recorded power margin -8.1 to -5.1, coolant margin 31.9 to 7.9; eligible shield HP 6336 to 5412 and regeneration 1204 to 1006. Candidate actual ship signature remains unknown. At the time of testing, the 90-day purchase-quote window returned 61,600 aUEC for the two coolers at Baijini Point, 169,400 for DeltaMax and 31,500 for Cloak at Orison, for 262,500 aUEC independently quoted total. No complete single-terminal basket was available in eligible reports. FR-66 had no eligible quote. These results are historical and depend on snapshot contents, quote age and selected constraints.
