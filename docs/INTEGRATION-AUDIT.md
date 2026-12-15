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


## Build #135 follow-up — current acceptance baseline

Verified workflow run 49475338479, source `60c6cec088c49f6a91be6777b2dd659f2d527288`, job 152305450285. All listed gates completed successfully, including full regression (644 expected; exact executed count not independently inspected), focused source policy, dependency audit/SBOM, packaging, frozen startup, installer lifecycle, pinned historical upgrade, synthetic data preservation, database benchmark, worksheet and artifact manifest/upload. These gates do not establish personal acceptance.

All 95 original requirements remain unique and present. F047 and F050 are reclassified from gated to partial because the repository now contains explicit bounded experimental read-only local gRPC and typed field projection. Permission, schema compatibility and actual game data remain unverified. The matrix and worksheet now track 27 implemented, 9 desktop equivalents, 53 partial, 6 gated and 0 missing. All 59 open requirements retain acceptance criteria. No personal passes claimed. Six game-control requirements (F036, F037, F053, F054, F057, F058) remain deferred.

Recent changes include ranked decision support, opt-in operational lessons, automatic in-memory monitoring debrief and reviewed lesson proposals. The priority engine uses fresh observations, not historical inference. Outstanding: consistent atomic context snapshots, explicit memory privacy review, real local model/audio and dual-AMD-GPU resource tests, authorized provider and game integration validation, physical crew networking, independent security assessment and personal acceptance. This is targeted source/evidence reconciliation rather than exhaustive behavioral review of every requirement.


## Build #158 reconciliation and personal acceptance preparation

All 95 original requirement IDs were checked for uniqueness and status totals. All 59 open IDs have unique closure criteria. No status promotions: 27 implemented, 9 native equivalents, 53 partial, 6 deferred, zero missing. Code coverage is not proof of actual gameplay correctness or user acceptance.

Build #156 (49516414411) completed successfully, including installer payload and historical upgrade verification. Build #157 executed 711 tests and failed one newly added test fixture (Mock did not implement context management); corrected in the successor. Build #158 (49521319914) passed regression, source policy, dependency audit, packaging and frozen startup at review; later gates still pending. Neither hardware nor external-provider acceptance can be inferred.

Hardening batches since #135 addressed voice, transactional memory, prompt evidence boundaries, networking, signed crew protocol V2, file imports, graceful shutdown, installer payload integrity, resource limits and dual-GPU workload admission. These are targeted changes, not exhaustive security certification. Signed LAN peers must upgrade together. The artifact remains unsigned.

The build-bound worksheet now includes eleven separate cross-system checks S01–S11, in addition to the original 95 requirements. All are explicitly not_run. Use the newest successful build, begin with installation and synthetic data recovery, then local model/audio, hardware measurements, authorized providers and actual game observations. Perform physical crew tests with updated peers. Keep account identifiers and keys out of exported evidence. Do not enable the six deferred game-control requirements. If a live prerequisite or fixture is unavailable, record the blocker rather than marking a pass. The 53 partial requirements remain open until their individual criteria are met, including any additional implementation needed.

No personal acceptance executed. No independent security review, actual game session, external-provider validation or physical hardware observations performed in this reconciliation.

## Build #175 reconciliation and native advisor integration

Verified successful Windows CI run 49551745543, commit 2750ac59b7ed73d7489827575f8afacca75e985a. Expected suite size 793 before this batch. All 95 original IDs are present exactly once; all 59 open closure IDs are unique and match the partial/deferred inventory exactly. No status changes: 27 implemented, 9 native equivalents, 53 partial, 6 deferred, zero missing. The six deferred game-control features remain disabled.

Recent deterministic work covers archive and patch preservation, provider retries and scheduled coordination, bounded knowledge quality review, industrial profitability alternatives, shield stress, dependency fault hypotheses, crew workload, historical activity screening, profession checks and integrated operational decision gates. Seven recent JSON advisors now have editable synthetic Planner examples. Four integration regressions exercise registered commands, template parsing, native dispatch, absent shield data and independent example copies. Expected suite size 797; 203 native operations unchanged. These examples are not actual gameplay evidence and do not automatically execute.

Remaining work: reconcile all outstanding closure criteria with actual supported Windows/model/audio/hardware testing, approved live provider responses and licensing, actual game observation and physical LAN crew tests. Further implementation may be required where observations expose gaps. Manual readiness and historical evidence remain distinct; no live fit, physics, actual contract availability or departure authority established. No personal acceptance, independent security review or external-provider testing performed. The current worksheet remains 89 original checks plus 11 system checks not run, six deferred. Use the newest successful artifact for personal acceptance; publisher remains unsigned.

## Pre-testing software review — build #182 and successor

Build #182 (49568992327, b858f873ed15d8912dd8bfb23e08d5ae7feb5cef) completed successfully, expected 820 regression tests. The eleven pre-testing improvements have passed CI: setup guidance, planner input gate, expanded forms (13), installation checklist, recognition file checks, industrial/crew forms, integrated decision form, GPU draft validation, independent verbosity, snapshot recovery, and non-recording voice diagnostics. 203 planner operations unchanged. The successor closes the inconsistent desktop full-import paths: verified HTTPS downloads use the same backup-first local replacement; legacy desktop unverified import redirects to the verified route. Both explicit replacement paths check for queued acquisition/deltas. Two additional synthetic HTTPS regressions; expected 822 tests, CI pending. No new feature status promotions. This is a targeted pre-testing review, not a comprehensive independent security audit or proof of absence of defects. Lower-level library/CLI import APIs retain prior behavior. Settings file and database writes remain separate; disk failures can produce partial saves. Backup retention is manual. Voice diagnostic checks do not prove hardware operation. Physical GPU placement, FPS and actual inference remain unverified.

Recommended personal sequence: (1) download newest successful artifact, verify installer hash, install standard-user with protections enabled; (2) use synthetic profile and verify backup/recovery before original snapshot import; (3) offline command and graphical draft checks; (4) local model with cloud disabled and actual server device mapping verified, Light then Balanced outside gameplay; (5) reviewed push-to-talk, voice playback, wake trials; (6) paired dual-GPU workload benchmarks; (7) authorized provider and real game observation; (8) two-host signed crew synchronization; (9) independent security/release trust review. Use the build-bound acceptance worksheet and do not mark unperformed checks as passed. 95 requirements: 27 implemented, 9 desktop equivalents, 53 partial, 6 deferred, 0 missing; 89 feature checks and 11 system checks remain unexecuted. Six automated control requirements stay disabled. No personal acceptance performed.
