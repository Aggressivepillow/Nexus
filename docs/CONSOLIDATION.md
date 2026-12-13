# Consolidation and release-readiness review — December 13, 2026

Baseline: Windows Build #6, commit `14ec2dd9a9d6717eddbba15afb289d958fbeae56`, [GitHub run 49171686092](https://github.com/Aggressivepillow/sc-co-pilot/actions/runs/49171686092). All 222 regression tests passed on Windows in 26.03 seconds; the mandatory dependency audit reported no known vulnerabilities at build time. Frozen startup, installer compilation and artifact publication passed. Subsequent source changes in this pass are not included in that installer. Retain v0.8.0 as a development preview; do not publish a stable tag or claim final acceptance.

## Ten-phase disposition

| Phase | Evidence and disposition |
|---|---|
| 1. Original requirements | Compared every line in the supplied 95-entry checklist with F001–F095; exact text and sequence match. Updated stale evidence rows. 27 implemented, 9 desktop equivalents, 51 partial, 8 gated; no promotions on the strength of a build. |
| 2. Planner consolidation | All 118 unique commands moved to a single catalog, seven categories; title/verb/category/effect search, `/planner-help`, stable selection under filtering. 84 local advisors, 32 local record changes, one internet lookup and one internet lookup with local caching. Local advisors may initialize their own empty database tables. This is a catalog audit, not proof of full behavioral coverage. |
| 3. Implementation gaps | Corrected JSON-tail argument splitting, bounded structured JSON nesting and duplicate/non-finite fields, prevented unintended model calls in offline mode, bounded recent context SQL reads, added deterministic signature and redundancy query routes. Full original gameplay gaps still tracked in acceptance matrix. |
| 4. Desktop UX | Search/category filters, operation effect display, examples never prefill arguments, empty search results cannot dispatch another advisor. New Qt tests are in source; local Qt is unavailable. |
| 5. AI reasoning | Stubbed-provider tests for offline boundary, bounded history, strict tool plans and deterministic read-only routing. Actual model quality, grounding, memory usefulness and inference latency remain untested. |
| 6. Performance | Recent message projection benchmark below. GPU/VRAM, actual app CPU and in-game FPS not measured; keep light mode as conservative default. |
| 7. Security | Targeted AST review and strict parser tests. 55 supported runtime Python files scanned for direct eval, exec, os.system, pickle load/loads, subprocess.getoutput/getstatusoutput and literal shell=True; no matches. Not a full source, dependency, alias, dynamic-call or penetration audit. New dependency scan pending fresh build. |
| 8. External integrations | Official LIVE build match and public API docs checked. Actual direct Wiki and UEX probes both returned URLError. No live response, quote accuracy, structured telemetry or external provider completeness established. |
| 9. Documentation | Updated user guide, acceptance matrix, release gates and README baseline. Retain historical phase reports as historical evidence. |
| 10. Compile candidate | Existing manual workflow is available; dispatch on the new main commit, not an old rerun. Connected tools do not expose new dispatch. No new installer or signed stable release produced in this pass. |

## Local evidence

- `python -m unittest discover -s tests -q`: 229 total, 228 pass, 1 Qt skip. `python -m compileall -q sc_copilot tests launch.py` passed. Local cryptography 46.0.4 differs from the required Windows version; no claim that local dependencies are release-safe. Windows run #6's strict audit is historical evidence only.
- Original snapshot import: 19,139 rows in 9.07 s, 108 categories; representative Gladius search succeeded. Non-destructive audit: 159 identical duplicate rows, 730 same-version name-collision groups, zero conflicting identity groups, missing identity rows or category/type mismatches according to that audit. Collisions are not automatically duplicates. Preserve original records and use reviewed reconciliation only.
- Synthetic recent-history test with four stored exchanges, each 10,000 question characters and 1,000,000 answer characters. Previous `history()` query allocated 4,041,912 peak traced Python bytes, 1.113 ms; new `recent_context()` allocated 3,976 bytes, 0.502 ms. The previous prompt path loaded four complete exchanges and used two; the new query returns only those two bounded excerpts. This measures Python allocations and query time, not SQLite native memory, total process RAM, GPU, VRAM or gameplay FPS. Full stored history is unchanged. Reproduce by creating a temporary Knowledge DB, inserting four synthetic exchanges with `remember`, and measuring `history` and `recent_context` individually with `tracemalloc` and `time.perf_counter`.

## External source check

- [Official RSI LIVE deployment](https://status.robertsspaceindustries.com/issues/2026-11-12_live-deployment/index.html): 4.10.3-live.13165946 deployed November 16, 2026. Version agreement alone does not validate imported statistics.
- [Wiki developer quickstart](https://api.star-citizen.wiki/developers): documented version and index approach; honor attribution and verify each response before applying changes.
- [UEX commodity API documentation](https://uexcorp.space/api/documentation/id/get_commodities/) and [item prices](https://uexcorp.space/api/documentation/id/get_items_prices/): public schemas are documented. These are not an end-to-end test of this app's adapters. The explicit `probe_providers('Gold')` reported URLError for both services here. Do not infer service downtime from a development environment's network restriction.

## Remaining acceptance queue (do not promote without evidence)

1. Data completeness and correctness (F009–F017, F095): current provider access, exact patches, reviewed detail records, units, stale/missing IDs, lore licensing and update/rollback tests using real responses.
2. Game systems (F026–F034, F038–F044, F065–F066, F080–F082, F085–F086, F090–F092): actual ship fits, verified physics, navigation and profession mechanics; current contracts and quotes; inventory-aware purchase optimization; complete installed configuration and resource graph. Current calculators explicitly depend on snapshot or entered assumptions.
3. Awareness and control (F036–F038, F046–F050, F053–F058): sanitized current Game.log fixtures, supported telemetry schema and permission. No memory access, input injection or automatic game commands; intentional gating remains until official support/permission is established.
4. Audio, persona, UI and contextual reasoning (F003–F004, F020–F025, F051, F072, F088): local Ollama, Whisper/Piper and Windows audio hardware; review all workflows, graphical compatibility picker, overlay/tray, opt-in lifecycle, actual latency and quality. No simulated test replaces real hardware acceptance.
5. Player state and crew (F060–F063, F084, F089): real normalized export fixtures, manual records versus account data, two Windows peer devices on private LAN, authentication and interruption tests. No automated account sync.
6. Release: run fresh Windows CI, inspect full logs/artifacts, verify installer checksum, package dependency inventory/licensing and signing, independent security review and personal acceptance on disposable data before stable release. See RELEASE-GATES.md. No paid API or new service introduced by this pass.

The authoritative per-requirement classification remains FEATURE-ACCEPTANCE.md. These groupings are an engineering verification queue, not additional feature promises.
