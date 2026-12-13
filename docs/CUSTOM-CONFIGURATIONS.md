# Recursive candidate configurations and shared capacitor scenarios

These are local Star Citizen planning tools. They neither read your actual installed equipment nor alter the game. Imported patch data and user-entered assumptions are not measurements of current physics.

## Recursive configuration manifest

`/configuration-check Ship | JSON tree` validates explicitly selected nodes recursively, using the selected parent's documented child ports (not a guessed or stock child hierarchy). Each node has exactly `port`, `kind`, `item`, `children`. `children` is an array. Use an exact version-matched item name, `uuid:<exact UUID>`, or `stock` (the current template's equipped UUID). Check the exact port names using the existing assembly advisor. Example verified on supplied Gladius snapshot 4.10.3-LIVE.13165946:

```json
[{"port":"hardpoint_missilerack_left_wing_outer","kind":"MissileLauncher","item":"stock","children":[{"port":"missile_01_attach","kind":"Missile","item":"uuid:1754a3d4-4aa9-469d-8fb7-d8611bd3e9a1","children":[]}]}]
```

This selects the MSD-322 rack and one 'Bullet' II Missile. Twenty other port paths remain unspecified; that is not an assertion that they are empty. Use only documented editable ports, correct sizes/types/subtypes and tags, unique UUIDs and exact patch versions. Unknown or rejected checks fail closed. Recursive reuse of the same component UUID within a single ancestry is rejected conservatively; reuse on independent sibling branches is allowed. Maximum 8 levels, 128 selected nodes, 256 ports per template, 1,024 unspecified paths, and 32 KiB JSON. The report shows up to 50 unspecified paths. It does not verify unspecified descendants, installed inventory, whole-ship resources or live fit. Existing flat leaf editor and joint optimizer remain separate.

- `/configuration-save Name | Ship | JSON tree`: transactionally validate and save a new named draft. Existing names cannot be silently overwritten. Maximum 100 drafts.
- `/configuration-show Name`: revalidate and compare version and source fingerprint. Any change in the selected source records (or ship record) invalidates the saved result, even changes unrelated to fit.
- `/configuration-export Name`: return a JSON manifest with ship, version, fingerprint and tree, including stale historical drafts. To revise, copy its tree into a new check/save command. Export does not validate or install anything.
- `/configuration-list` and `/configuration-remove Name`: list or explicitly remove a saved draft. The Custom configurations dashboard displays saved metadata, not current validity. The existing full SQLite backup includes these records.

## Shared capacitor scenario

`/shared-capacitor JSON scenario` models scheduled firing opportunities for groups of version-matched weapon records. Example:

```json
{"seconds":60,"capacity":30,"initial":30,"recharge":5,"delay":2,"weapons":[{"name":"A","weapon":"10-Series Greatsword Cannon","count":1,"energy_per_shot":1,"hit":80},{"name":"B","weapon":"10-Series Greatsword Cannon","count":1,"energy_per_shot":1,"hit":80}]}
```

This is an illustrative shared-energy scenario using the cannon's recorded RPM/alpha, **not** a claim that this ballistic cannon actually uses a capacitor. Energy units, capacity, energy per shot, recharge per second and delay are entered manually. First opportunity occurs one shot interval after start; each group attempts its entered number of shots at each RPM interval. At identical calculated timestamps, groups earlier in the array fire first. Recharge occurs after the delay from the last successful shot. Blocked opportunities are not queued. Zero recharge uses a finite pool. Output gives shots, energy-blocked opportunities, nominal expected damage (hit percentage applied), mean DPS and remaining energy. No heat, actual shared allocation, ammunition, burst-mode effects, shield/armor resistance, or combat outcome is inferred. Maximum 16 groups, 32 weapons per group, 3600 seconds, 100,000 individual firing opportunities.

Supplied archive example: 39 and 27 shots respectively, 3,854.4 total nominal expected damage in 60 seconds with entered assumptions. Actual weapon energy use is not established.
