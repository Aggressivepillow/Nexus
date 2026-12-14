# Integration and acceptance audit

Baseline checked: 4555f14099c86557fc6c729631cc758514673793. All 95 original IDs in FEATURE-ACCEPTANCE.md are present exactly once: 27 implemented, 9 desktop equivalents, 51 partial, 8 gated/deferred. No missing IDs. These are existing classifications, not independently verified completion. The individual matrix is the canonical inventory; historical sections are not current release evidence.

## Cross-system review

| Area | Relevant original IDs | Finding / resolution in this pass | Outstanding |
|---|---|---|---|
| Model context and patch scope | F002, F005, F009, F014, F016, F094 | Ordinary conversational retrieval now withholds records for an observed numeric build without a unique snapshot match. Model-selected advisors are suppressed whenever a numeric build is observed because not all advisors accept a version. Deterministic advisor outputs carry a historical/manual data qualification. | Explicit version plumbing across every advisor; actual Ollama model behavior, semantic coverage, model residency and resource benchmarks. |
| Native settings and privacy | F018, F071, F075, F094 | Expose semantic, persistent vector, adaptive RAM/CPU and NVIDIA guard preferences in Settings. Refuse memory clearing during foreground/voice/reminder work; stop speech, disarm conversation, reset preference controls after clear. Restore also requires integrity schedule off. | Review all async callback races, local data retention and private backups. No complete secure-erasure guarantee. |
| Knowledge | F009–F016, F095 | Existing additive patch proposals, versioned retrieval, coverage and recovery paths reviewed at source level. | Actual upstream responses, full lore/text acquisition, attribution/rights, units and identity correctness. |
| Gameplay | F017, F026–F034, F038–F045, F065–F066, F080–F092 | Existing local scenarios, manual boards and survey/crew workflows remain available. | Full resource topology, observed game physics, validated routes, market and mission availability, real telemetry. |
| Voice, overlay, game monitoring | F003–F004, F020–F025, F046–F052, F067–F072, F078–F079, F088 | Existing local voice, native overlay and recognized-marker paths retained. | Windows microphone/speaker, wake word, overlay focus, actual sanitized logs, optional supported telemetry. |
| Crew, player state | F059–F064, F083–F090 | Existing local and signed peer records kept distinct. | Physical multi-host sync and interruption tests, redacted supported hangar exports, account data access decisions. |
| Release and recovery | F074–F077, F094–F095 | Reviewed recovery and checksum gates; combined source suite still unexecuted. | Windows CI, installer install/uninstall/upgrade, backup/restore, independent security review, publisher signing and licensing. |

## Explicitly gated features

F036, F037, F047, F050, F053, F054, F057, F058 stay gated. No game-control automation, injection, or invented live telemetry. Nine browser-related requirements retain native equivalents.

## Immediate next gate

Build #11 (260 tests) remains the last independently verified Windows build. The combined successor is expected to contain 299 tests (296 prior expected plus three patch-scope cases; Qt assertions extended within existing test). No run was found on 4555f140 before this audit. Development container GitHub DNS resolution failed, so a full local checkout/test could not run. Run the manual Windows workflow on the final commit before further broad feature development. Fix regressions first, then perform installed end-to-end acceptance and independent security review. No original status is promoted in this audit.
