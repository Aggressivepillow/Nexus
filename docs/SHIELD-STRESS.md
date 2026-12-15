# Shield stress and recovery comparison

Use /shield-stress with JSON, or select Compare exact-patch shield stress and recovery in the native Planner.

Example synthetic input:

```json
{"patch":"v1","seconds":10,"initial_pct":100,"events":[{"at":0,"damage":80},{"at":5,"damage":50}],"shields":[{"shield":"A","capacity_pct":100,"regen_pct":100}]}
```

Select 1–8 independent shield component alternatives by exact name or uuid:ID, one exact patch, a common initial capacity percentage and 1–128 strictly increasing damage-event times in seconds. Simultaneous events must be combined. Damage is manually entered in assumed compatible shield units, not inferred from weapon statistics. Each component must have recorded max_health, regen_rate, regen_delay.damage and regen_delay.downed fields. Different declared unit tuples are not compared. Missing unit metadata is not evidence of compatible physics.

The model applies each damage pulse, caps absorption at remaining shield capacity, resets the recharge delay after positive damage and assumes linear regeneration with uninterrupted resources. It reports final and minimum capacity, depletion events, unabsorbed entered damage and the first 12 event states. Comparisons are ranked by unabsorbed entered damage, then final capacity fraction. Capacity and regeneration derating are player assumptions, not modeled wear laws.

No ship fit, hull damage, armor, shield faces, resistance, power topology, actual game outcome or game inputs are modeled. Verify the recorded field definitions and actual behavior in game before relying on estimates. No network requests or database writes.
