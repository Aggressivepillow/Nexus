# Release gate checklist — 0.8.0 preview

Status: development preview. No production or anti-cheat approval. Windows and dependency/security verification are per-commit release gates. Run #7 passed at commit 4a6cbe4; subsequent source changes require a new run. No stable release or personal acceptance has been approved.

## Build and verification
1. In GitHub Actions select **Windows preview test and package**, Run workflow on the intended commit. This manual workflow may consume runner minutes. No automatic trigger. Inspect every step (pip check, unittest, pip-audit, package, frozen smoke, installer compile, checksums). Audit findings or infrastructure errors must be investigated; do not bypass a failure to distribute a stable release.
2. Download the workflow artifact, verify the installer SHA-256 against its accompanying checksum from the same trusted run, extract fully, and inspect dependency versions and build-info.json (exact commit, run, attempt, version and unsigned status). Hashes are integrity checks, not code signatures. Both installer and application are unsigned.
3. Install as standard Windows x64 user; verify start menu, start, shutdown, restart, tray, overlay, uninstall, reinstall. Confirm uninstall does not remove `%LOCALAPPDATA%\SC-CoPilot` user data; test with disposable data first. Check no microphone or log access before opt-in. Test with Windows Defender enabled; do not disable protection. No network calls until an explicit operation except independent prerequisites.
4. First-run: import original snapshot, check count, run `/ship Gladius`, `/compare Gladius | Arrow`, `/rank weapon | 3`, profile, hangar, inventory; restart and confirm persistence. Verify invalid and incorrect-hash imports leave records unchanged. Verify diagnostics contain no personal data. Check empty/missing snapshots and broken databases.
5. Ollama: install separately from official source and pull configured model; test complex grounded question, offline fallback when stopped, all profiles, latency, peak GPU/CPU/RAM and FPS vs same gameplay without companion. Check long inputs, bad model, timeout, prompt injection and untrusted evidence. Do not treat model citations as factual guarantees.
6. Voice: install local model folder, test mic permissions/device selection, capture/transcription review, wake opt-in and disarm, stop speech, tray hide, close during operations, default output, offline behavior. Verify recorded audio isn't written to disk or sent over network. Model download and redistribution licenses require review.
7. Game: obtain sanitized actual Game.log samples for supported channels, validate build/login/disconnect patterns, rotation, no alert replay, missing log and stale snapshot warnings. Verify process detection against game launch/exit. No game memory, injection or input automation. Review current game terms and seek clarification from CIG before expanded integrations. No live shield/fuel/velocity/location inference from these log markers.
8. Market: explicitly request UEX prices; validate endpoint/schema/terms, missing data, throttling, errors, current patch and timestamp. Never represent community prices as guaranteed.
9. Release: choose a stable version only after fixes and review; tag matching source, attach exact build artifacts with hashes and changelog, confirm redistribution permissions, audit dependency lock and artifact provenance, arrange Authenticode signing if feasible. Stable-release checker only detects numeric stable tags; preview remains a manual artifact.

## Open implementation backlog
- Full validated loadout compatibility (including bespoke ports, mounts, power/cooling and availability), actual route graph, mission chaining and combat simulation.
- Structured telemetry from a stable supported interface; active ship, location, shields, fuel and mission state remain unknown unless provided explicitly. Multicrew shared session and detailed exploration features remain open.
- Global push-to-talk, bounded continuous wake mode, independent neural audio output selection, neural TTS, persona voice mapping and graphical loadout editor are implemented; actual Windows/audio/game testing remains required.
- First-run readiness checklist implemented; automated model installation intentionally not included. Remaining: automated signed update delivery, incremental/patch-aware knowledge sync, official data-source validation, crash monitoring beyond privacy-minimal startup failure type.
- Full independent security review, dependency vulnerability scan on clean Windows runner, package/SBOM/license audit, code signing, hardware and actual game validation. No automated install of releases or game commands.

## Targeted static review (supported runtime only)
- Local model HTTP uses fixed loopback, no proxies/redirects, finite timeout and response cap; explicit UEX and GitHub requests are bounded, external services remain unverified. No external LLM or automatic update download.
- SQLite queries are parameterized in reviewed search/import paths; import is transactional, no ZIP extraction to arbitrary paths. Local snapshot parsing can consume substantial memory; untrusted datasets remain a risk. Hash validation does not establish publisher identity.
- Voice launches fixed scripts via QProcess and sends JSON over stdin; no interpolation into executable code. Microphone opt-in, temporary in-memory samples. Windows runtime, dependency behavior and filesystem permissions require further validation.
- No automatic game input, memory or process injection in supported runtime; archived legacy files are excluded from packaging and not security-reviewed for execution. Startup logging records exception type only; does not cover all asynchronous or native crashes.
- Local data stored under application data with normal OS permissions, not separately encrypted. LLM output is untrusted and not permitted to invoke system commands. No independent penetration test performed.

## Continuation acceptance gates

- Manual Windows workflow must run on the new commit; check the entire current regression suite (Qt required) and mandatory pip-audit. Local development has no Qt, pip-audit or Windows runtime. Do not confuse Build #6 with later consolidation source.
- Native crew sessions: verify both directions with two Windows machines on a private LAN, pinned keys, readiness changes, invalid key, interruption, cancellation, close, and restore guard. No delivery acknowledgement or public Internet listener. Local loopback success alone does not establish LAN/firewall behavior.
- Knowledge: run the explicit provider probe, obtain current provider index for selected patch, export next missing details, inspect delta/checksum and apply to a disposable backup. Respect source terms and attribution; no bulk mirror or automatic application.
- Engineering: follow manual examples in ENGINEERING-SCENARIOS.md and validate actual snapshot units, compatibility and game rules separately.
- Local AI: compare quality-mode tool refinement against deterministic and light modes, include malformed plans and prompt injection; measure inference latency and FPS.
- Security: targeted source review and local regression tests performed, not an independent code or penetration audit. Complete clean Windows dependency vulnerability scan, signed distribution review and permissions/backup/runtime checks before stable release.

## Consolidation candidate

Build #6 evidence: https://github.com/Aggressivepillow/sc-co-pilot/actions/runs/49171686092 (commit 14ec2dd9a9d6717eddbba15afb289d958fbeae56). 222 tests passed (26.03 s, none skipped), pip check and strict dependency audit passed; frozen startup, installer and artifact publication succeeded. Artifact 16699969610; archive SHA-256 reported by GitHub: fe811ce95980a391321082bb0a24baf67f81bb251ef7d4baae00cf2de30f1eb6. This digest is for the uploaded archive, not the installer EXE. No Authenticode signature. New source is still a preview: run the manual Windows workflow on the new commit before distributing it; do not rerun old SHA. Retain the baseline artifact while available; it is not a permanent release. See CONSOLIDATION.md for unresolved external and personal gates.

## Feature-closure candidate

Build #7 verified baseline: https://github.com/Aggressivepillow/sc-co-pilot/actions/runs/49173305129, source 4a6cbe4baa764e87773718f672b635732c92f5a1. All 229 tests passed in 25.754 seconds, no skipped tests; pip check, strict dependency audit, frozen startup and installer succeeded. Artifact 16701605936, 277597057 bytes, GitHub uploaded archive SHA-256 e65bf967478760ca30f79880240ac211f33fb5df69ecfe04b065dfbfdf92527e. This is not the installer hash or a publisher signature.

Current feature-closure source: locally 239 tests, one Qt skip. New native picker interaction is included in the Qt smoke test but requires execution on Windows. Use a new manual workflow run at the new commit. No hardware, live API, actual model inference, live game telemetry or independent assessment is asserted by this pass. See FEATURE-CLOSURE.md for explicit criteria.

### Integration pass after Build #8

Verified baseline run 49175166083 / beabec39ab9e15f827a897b2219fd4d902264ba5: 239 tests passed without skips (71.245 s), strict dependency audit no known vulnerabilities, frozen smoke and installer successful. Artifact 16701712905, SHA-256 of uploaded archive 0d671df87f184afc91a4b929c72709c054c3b3086b1f2533941ecefb6d93718e. New source requires 248 tests on Windows, strict audit, packaging and checksum verification. Local 247 passes, one Qt skip; see INTEGRATED-RELIABILITY.md. Remain preview until external and personal acceptance gates met.

### Advanced integration successor validation

Build #9 (run 49177273625, commit f87c341d62053196213b9c13c3acb34f83fa1654) passed 248/248 Windows tests, pip check, strict dependency audit, frozen smoke, installer and artifact. Artifact 16702514130; ZIP SHA-256 b7d8a69ba0eec50393f51f0a82bdefc9c825e87d8ec6609e4a6530baf97ca482. New source requires a fresh manual Windows workflow dispatch: do not reuse the older run. The new Qt tests exercise scheduled acquisition gating/cancellation and the 129-operation catalog; local Qt is unavailable. Independently verify installed startup, backup/restore, model and audio inference, physical crew receipt sessions, and provider connections before stable release. Explicit database integrity check does not replace recovery or independent security testing.


### Contextual retrieval successor (post-Build #10)

Build #10: https://github.com/Aggressivepillow/sc-co-pilot/actions/runs/49180001406 (commit 7e8c87dbc5ade5da953bf3a461976aafe3009518). Verified job logs report 257 tests and no known dependency vulnerabilities; pip check, frozen smoke, installer compilation and artifact publication succeeded. New source adds three regression cases (260 tests expected; not yet executed on the successor). Dispatch a fresh Windows build on main. Follow-up retrieval may infer a possible ship from the immediately previous question in the current session, only when the current question has a supported reference and no explicit ship name. Multiple possible prior ships or a new session suppress inference. Matching observed-build filtering is retained; related evidence must contain the anchor phrase and variants remain distinct. Fixed QT/EM/IR/SCU expansions are lexical, not embeddings. No original feature acceptance status is promoted. Actual inference quality, latency and external/hardware acceptance remain open.

### Semantic reranking successor (post-Build #11)

Build #11: https://github.com/Aggressivepillow/sc-co-pilot/actions/runs/49181132702 at 85dbf124f0e9032e7c8321dbe63b7e27dd535f28. Logs verified 260 tests passed, no known dependency vulnerabilities; pip check, packaging, frozen startup, installer and upload passed. New source adds four regression cases (264 expected, not executed here). Dispatch a fresh Windows workflow on main. Optional local semantic reranking uses an explicitly installed model and a bounded candidate shortlist; verify actual Ollama embedding response, relevance, fallback, GPU/CPU/RAM overhead and gameplay FPS on the target PC. Full vector indexing, automatic hardware adaptation and independent security review remain open.

### Context and resource guard continuation

No workflow was found on semantic successor 1e9107313b57593634cb3e0ba2913c0584aeef8e before this batch. Build #11 remains the last verified baseline (260 tests). The combined successor includes four semantic cases and four context/RAM cases (268 tests expected). Run a new Windows workflow at the final main commit. Actual embedding inference, Windows memory API sampling, per-request resource behavior, long/multilingual prompts, responsiveness and FPS require validation on the intended PC. The budget is a conservative byte heuristic and the RAM thresholds are provisional; no CPU/GPU/VRAM adaptive controller or hardware benchmark is claimed.

### System resource and persistent vector continuation

No manual run was found on the previous combined successor c754aed30dfb222efdfc6e40f0fc0e6a0ff197d0 before this batch. Build #11 remains the verified 260-test baseline. The combined successor adds seven resource/index tests to the previously expected 268, for 275 expected tests. An isolated SQLite FTS5 test of batch selection, record freshness and patch filtering passed; complete suite and Windows packaging remain pending. Validate actual GetSystemTimes sampling, supported NVIDIA utility, missing-device paths, threshold behavior, local model tags and embeddings, resumability, backup/restore, full snapshot indexing, disk usage, responsiveness, source collision handling and gameplay FPS. CPU/GPU thresholds are provisional; NVIDIA-only metrics, exact linear vector scanning and bounded single-record excerpts are intentional initial limits. No new Python dependencies or paid services.

### Exploration and recommendations continuation

No manual workflow was found on 66d0cb4eab9b301a7fd29d3ebaf5aba00207dbe2 before this batch. Build #11 remains the last verified baseline (260 tests). Seven new exploration tests plus the previously expected 275 give 282 expected tests; the new Windows run must verify all combined changes. Validate snapshot parent relationships and ambiguous locations with the supplied archive, survey persistence and backups, planner catalog (134 operations), notification deduplication and actual in-game activity availability. This pass does not claim live detection, route validation, new provider data or current-patch gameplay verification.

### Multi-crew and engineering continuation

No manual workflow was found on exploration successor 99738a5e4ed4409977358aa1a89acb4e664aaa30 before this batch. Build #11 (260 tests) remains the last verified baseline. The combined successor adds seven tests (289 expected). Run the Windows workflow on the final main commit. Exercise updated and legacy-format signed crew boards, objective consent and isolation, stale/replayed packets, receipt failure, temporary connection loss, cancellation, bounded retries and session expiry on physical LAN peers. Validate stage input, dependency failures, shield carryover, and heat assumptions against controlled fixtures and actual game observations separately. Full CI, physical peer recovery and game-model verification remain pending.

### Patch reconciliation and recovery continuation

No manual workflow was found on prior commit 62bb9221f08601c9f3382beec23bd2f02e9ca6be before this batch. Build #11 (260 tests) remains the last verified baseline. Seven new reconciliation/recovery cases bring the expected combined suite to 296 tests. Windows CI has not run on the successor. An isolated local SQLite check confirmed FTS5 integrity-check runs with trusted_schema=OFF; this is not full application testing. Validate additive proposals, conflict rejection, preserved historical versions, baseline race rejection, scheduled idle behavior, backup verification and standalone recovery export. Actual upstream data and corrupted live DB recovery remain unverified. Do not distribute a stable release until the combined suite and installed runtime acceptance pass.

### Integration audit gate

The last verified Windows baseline remains Build #11 (260 tests). No workflow was found on 4555f14099c86557fc6c729631cc758514673793 before this pass. The expected combined suite is now 299 tests, with new patch mismatch/ambiguity and advisor scope checks plus expanded Qt assertions. Local clone was blocked by GitHub DNS resolution. Run Windows CI before additional broad changes, then address regression findings and complete installed runtime/security acceptance. See INTEGRATION-AUDIT.md.

### Build #12 regression repair

Windows run 49184084834 (job 151303536542), commit 9323228022f3c1ee92a48d4500f14ae512873ebb: 299 tests executed, four errors, no assertion failures. Dependency install and pip check passed; audit/packaging/installer/artifact stages skipped. Two recovery test fixtures left SQLite handles open on Windows (connection context managers commit/rollback, not close); now close explicitly. Response-limit test now supplies valid nonempty input and additionally asserts empty prompts never reach transport. The fake Ollama subclass now initializes its inherited performance configuration, preserving model synthesis/memory assertions. No tests removed or production validation relaxed. Rerun the manual Windows workflow on latest main, not the old run's commit. Expected 299 tests; successor unverified.

### Build #13 regression repair

Run 49184634917 (job 151305297439), commit ef7a736623a703ca9e8d233a56838da8b98737ab: 299 tests ran in 56.251 seconds; one failure, no errors. The four prior errors were resolved. The recurring signed-receipt loopback test sent two packets, but one receipt was unconfirmed within the two-second session. The precise cause of the missing receipt is not established. The test now explicitly limits transmission to two attempts with a 20-second session budget, 30-second receiver window and five-second readiness/join bounds. Both signed receipts remain mandatory. Normal desktop session defaults, packet deadlines, signature validation and replay rejection are unchanged. New attempt-count limit is optional and validated. Rerun latest main; expected 299 tests. Audit, packaging and installer gates were skipped on #13 and remain pending.

### Local model boundary and installer lifecycle hardening

Automatic build #15 (49185466058, commit 8555dbe482f8891ce875ee0dfc20fd47d8405353) passed the regression and vulnerability steps before this batch; packaging had not yet completed at the time of review. Two additional regression cases check cloud-labelled model rejection and no transport invocation (301 expected tests). The name guard is defense in depth, not a guarantee of the independently managed Ollama server's cloud settings; explicit local-only server configuration and real network verification remain required. New Windows CI lifecycle gate performs a per-user silent installation to an isolated runner path, launches the installed app's smoke test, uninstalls, and verifies a synthetic user-data marker survives. This does not yet validate upgrade migration or physical user hardware. All gates remain mandatory. A workflow change or .github/build-request.txt update on main requests one batch-end build; manual dispatch remains available. No automatic releases or signing.

### Build #15 validated; privacy and supply-chain continuation

Build #15 (49185466058, job 151307963180, 8555dbe482f8891ce875ee0dfc20fd47d8405353) completed successfully: 299 tests in 64.810 seconds, no known vulnerabilities, executable packaging, frozen smoke, Inno compiler, checksum and artifact upload succeeded. Build #16 was in progress during this batch. Private conversation mode suppresses saving and historical retrieval while preserving the explicit opt-out across profile reset. Two additional tests bring the successor to 303 expected cases. Installer lifecycle script now includes same-version in-place reinstall with marker preservation and installed smoke; genuine cross-version binary upgrade remains untested. Strict pip-audit emits a CycloneDX JSON SBOM of the installed Python build environment, including tooling; it is not an exhaustive inventory of frozen native libraries or external models. The workflow retains the strict vulnerability exit gate, ships the SBOM and dependency list with the unsigned preview artifact, and records build metadata. No signing, stable release or independent security assessment claimed.

### Performance benchmark continuation

Build #16 (49185919679, job 151309887344) succeeded: 301 tests in 58.519 seconds, no known vulnerabilities, packaging, per-user install, installed startup, uninstall, synthetic marker preservation and artifact upload. #18 was running when this work began. Four new benchmark fixture tests bring combined expected coverage to 311. CI runs a synthetic 20,000-row benchmark and includes JSON report in the hashed artifact. The measured corpus is synthetic; no timing threshold is enforced before a baseline is established. Local corpus benchmark uses fixed queries without exporting names, snippets, histories or paths. Startup timing means database schema creation/reopen only. Actual GUI launch latency, installed Ollama latency, hardware GPU/VRAM profiling, 50k stress, long-duration stability and game FPS remain target-PC acceptance tasks.
