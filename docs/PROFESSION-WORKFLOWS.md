# Profession workflow and readiness

Use /profession-workflow without arguments to list 17 topics. Select a topic for a four-phase preflight, execution, completion and debrief guide. /profession-plan also accepts these topics and adds the existing stock ship snapshot readiness report, using the nearest available role as a reference, not proof of suitability. The activity ledger accepts the expanded topics.

Use /profession-check with a JSON scenario:

```json
{"profession":"mining","patch":"your-exact-game-build","checks":{"availability":"confirmed","objective":"confirmed","equipment":"unknown","access":"confirmed","return":"confirmed","costs":"unknown","processing":"unknown"}}
```

Use the keys listed in the selected workflow. Each check is confirmed, blocked, or unknown; omitted keys are unknown. Any blocked check blocks the checklist. Any remaining unknown prevents a complete checklist. All seven checks confirmed produces PLAYER CHECKLIST COMPLETE, not a game-verified readiness or eligibility determination. The assessment does not persist, change game settings, or accept missions.

The catalog is not an independently verified release-status registry. In particular, data running, base building, insurance, boarding and seasonal events may differ by build, availability or account. Confirm actual interfaces, access and conditions in game first. No automatic game inputs or invented mechanics. No personal testing performed.
