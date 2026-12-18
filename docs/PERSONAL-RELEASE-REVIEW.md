# Nexus (formerly Krypt_Stalker) 0.8.1 — personal release review

Scope: one Windows user, no account service, no peer transfer, no external LLM selected by the application. Public Wiki/UEX/GitHub requests and explicit trusted HTTPS snapshot download remain possible. No direct game integration. Historical documents and original 95-item feature classifications are retained for traceability, not claims about the current runtime.

| Area | Code and automated evidence | Residual validation |
|---|---|---|
| Personal isolation | Peer modules, listeners, file exchange and remote advisors retired. Local planning remains; old peer tables ignored. Negative regression tests. | Fresh install and upgrade must pass; existing backups may contain retired records. |
| Network | Fixed loopback Ollama, proxy-free HTTPS provider requests, no redirect following in reviewed paths, bounded JSON and trusted-hash snapshot imports; direct socket/gRPC calls forbidden by focused source gate. | Audit actual provider responses and permissions; verify Ollama cloud disabled independently. Source gate is not a comprehensive network sandbox. |
| Local data | Explicit verified backup/restore, schema and integrity checks, private conversation controls; diagnostics count retired rows without contents. | Database and backups are plaintext at application level; use OS disk encryption and restrictive account permissions. Do not share backups. No automatic historical data purge. |
| AI trust | Untrusted evidence and conversation excerpts, bounded context, exact-version filtering, offline fallback, synthetic adversarial quality tests. | Run real local model quality and adversarial tests; citations do not guarantee correctness. |
| Knowledge | Scoped acquisition schedules, exact identity/patch checks and coverage diagnostics. Missing refreshed blueprint fields no longer inherit stale recipe claims. | Live public source coverage, licenses, response formats and player-build matching remain unverified. |
| Runtime | Bounded resource monitor, managed inference limits, wake and playback authorization, one-turn reference, warning rearm on recovery/expiry. CI synthetic query/soak benchmark. | Real audio, GPU mapping, long-running memory/FPS and shutdown tests on target PC. |
| Packaging | 0.8.1 preview version, strict dependency scan, frozen smoke, per-user install/uninstall, historical upgrade, full artifact manifest, SHA-256 and build-bound acceptance worksheet. | Must pass clean Windows CI. Unsigned publisher; hashes are not authentication. No stable release yet. |

## Release disposition

Do not mark CI or physical acceptance passed without evidence. Download only the successful matching-commit GitHub workflow artifact. Verify its build-info and checksum; keep previous installer and protected local backup. Use the acceptance worksheet and the current scope override. No need to test retired multi-user or live game features. If the local model, audio, provider or GPU checks fail, preserve the offline/manual fallback and fix or document the limitation. CIG authorization for live game telemetry or controls has not been established.

The old data store is retained for recovery; retired board rows are not read by advisors. Legacy source is historical and not packaged. The user may request an explicit separate cleanup after creating a verified backup. This review is targeted code hardening, not independent penetration testing, compliance certification or a complete inventory of current game entities.
