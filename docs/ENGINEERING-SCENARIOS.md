# Engineering scenarios (manual game estimates)

Use Planner or the Command deck. These models are not measured Star Citizen telemetry, verified game physics, or automatic component installation. All values, units, compatibility and scores are entered by the player. Use mutually consistent resource units and verify the result in game. Component condition zero disables the component; nonzero condition is not a measured degradation curve.

## Saved scenarios

Systems are processed in the order entered (highest priority first). Dependencies must name earlier systems, and are case-insensitive. Each system consumes the entered power and cooling allocation only if its dependencies are allocated and resources are available. The `shield` boolean marks a system that enables the single supplied shield regeneration rate. Shield regeneration is capped at the entered capacity and does not model cooldown, damage, individual faces or multiple generators. The heat output is `max(0, heat - remaining_cooling) * seconds`; use compatible rate units. It is an arbitrary accumulated heat budget, not a component temperature.

Example command (one line; example values only):

```
/engineering-save Demo | {"power":10,"cooling":8,"seconds":10,"heat":6,"shield":20,"shield_max":100,"shield_regen":4,"systems":[{"name":"Core","power":3,"cooling":2,"condition":100,"requires":[],"shield":false},{"name":"Shield","power":5,"cooling":3,"condition":100,"requires":["Core"],"shield":true}]}
```

- `/engineering-run Demo` evaluates the saved scenario.
- `/engineering-list` lists scenario names.
- `/engineering-remove Demo` removes the saved scenario.
- Saving a profile with the same name replaces its previous configuration. Invalid profiles are rejected before saving.

## Constrained candidate combinations

Enter one candidate group per port or required component, each with at least one previously vetted compatible candidate. `cost`, `power` and `cooling` are nonnegative and in consistent units; `score` is an explicitly entered utility score, not a benchmark. The solver selects exactly one candidate per group, maximizes the summed score under all three constraints, then minimizes cost, power and cooling in that order. Exact search is limited to 100,000 combinations and 16 groups. No candidate fit/availability check is implied and no changes are applied to saved loadouts.

```
/engineering-optimize {"budget":10,"power":7,"cooling":6,"groups":[[{"name":"A","cost":5,"power":3,"cooling":2,"score":10},{"name":"B","cost":3,"power":2,"cooling":2,"score":7}],[{"name":"C","cost":6,"power":4,"cooling":3,"score":20},{"name":"D","cost":5,"power":3,"cooling":3,"score":12}]]}
```

Expected choice in this synthetic example: B and C, score 27, cost 9, power 6, cooling 5.

Use `/generation-plan`, `/check-fit`, and the graphical loadout editor separately for snapshot-backed generation and compatibility checks. Automatic conversion from the full game item catalog into a complete multi-resource network model remains unavailable.
