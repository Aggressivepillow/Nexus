# Personal testing procedure — Windows preview

This is a future acceptance procedure, not evidence of testing. Complete after source implementation review and a successful CI run. The preview is unsigned. Verify artifact SHA-256 independently against the trusted GitHub run and inspect build-info.json before using it. Never publish filled personal evidence, account details or raw logs.

## Sequence

1. Preserve existing local database and desktop settings. Record the downloaded build commit and workflow run. Verify the artifact manifest using the repository verifier before installation. Stop on unexpected checksum, antivirus or install errors; do not disable protections.
2. Install per user, launch with no game or model running. Confirm the six workspaces, diagnostics, local data path, default-disabled audio and monitors. Test offline answers and representative read-only planners before enabling any optional capability.
3. Import a trusted snapshot, review coverage and exact-patch labels, and test retrieval against independently checked ship/item records. Record ambiguous or missing identities as blocked, not passing.
4. With the game closed, configure local Ollama with cloud disabled and the intended adapter. Use diagnostics to inspect installed models, idle residency, WDDM adapter and measured allocation; run synthetic retrieval and model evaluations. Record actual latency, available RAM/VRAM, and failures. Stop if allocations land on the gaming adapter or system headroom is insufficient.
5. Exercise speech output, microphone input, wake/disarm and conversation cancellation separately. Verify no unexpected recording or automatic submission. Test manual notifications with synthetic records before live log monitoring.
6. Open Star Citizen and establish a no-Co-Pilot baseline in a repeatable scene. Compare frametimes, resource pressure and application response with the same scene and selected local workload. These measurements must be gathered on the intended machine; no CI metric substitutes for them. Stop on stutter, instability, unexpected GPU residency or resource exhaustion.
7. Connect the official game telemetry (see OFFICIAL-TELEMETRY.md), check the glance line and alerts against what the game shows, run `/actions`, and confirm one harmless action such as landing gear. Check the opt-in Game.log readers (achievement kills, incident review) with sanitized real examples. Unsupported fields remain unknown. No game input automation, memory inspection, injection or deferred controls.
8. Exercise declared ship, hangar, crew, mission, repair, trade and expedition workflows against player-confirmed observations. Compare planner estimates with actual measured game outcomes; do not count an assumed value as verified. Confirm all prices, eligibility and routes in game.
9. Validate recovery on separate copies, then test an actual historical installer upgrade only if a trusted earlier binary and isolated disposable Windows environment are available. Retain originals; stop on schema, privacy or data-preservation failure.
10. Review every requirement in personal-acceptance.json. Use pass, fail, blocked, not_run, deferred or retired with concise observations and evidence references; leave deferred automation disabled. Report defects against the exact build. Re-test failed or changed requirements on a new build. No release acceptance until relevant blockers are explicitly resolved.

## Evidence record

The CI-generated personal-acceptance.json identifies the exact source commit, workflow run, matrix and closure-document digests. It starts with 87 not_run, two deferred and six retired entries. It is a worksheet, not a signed report; keep a separate private copy for observations. CI hashes protect the original artifact, not subsequent edits to a personal copy. Source implementation classifications are not changed by filling the worksheet.

Independent security review, source licensing, publisher signing and verified current-game provider data remain distinct release gates. The static source policy and dependency audit do not establish complete security.
