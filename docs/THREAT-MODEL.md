# Star Citizen Co-Pilot — security threat model

Scope: unsigned, local-first Windows preview, including the native Qt application, local SQLite data, Ollama/Whisper/Piper integration, game-log reader, optional community-provider acquisition, private LAN crew exchange and GitHub Actions packaging. This is a developer threat model, not an independent penetration test or compliance certification.

## Trust boundaries and assets

- The user controls Windows, selected executable/model paths, settings, database backups and game-log access. The application runs as the current user, not a privileged service. Local malware or another process with the same effective access is outside its isolation guarantees.
- The local Ollama API accepts bounded requests over loopback without proxying or following redirects. Explicit cloud-labelled model names are rejected, but aliases and the separately administered server can still route data outside the PC. Disable Ollama cloud functionality and verify network behavior before claiming strictly local inference.
- Imported knowledge, provider responses, model text, crew declarations and log lines are untrusted data. They do not authorize game input, filesystem writes or arbitrary model-selected commands. Provider and backup updates require explicit approval and validation.
- Private LAN sessions require explicit addresses and consent, bounded packets, authenticated encryption and, for signed exchange, out-of-band pinned identity keys. Game-account identity and player-reported facts are not attested.
- Conversation history, settings, player records, crew reports, keys and backups can contain private information. SQLite data is not encrypted by the application at rest. Use Windows account isolation and appropriate disk encryption. User-exported copies remain under user control.
- GitHub source, workflow dependencies, Python packages and build runner are supply-chain boundaries. Strict dependency auditing, build metadata, installer checksums and an exact artifact manifest are integrity measures, not proof of publisher identity.

## Threat and control register

| ID | Threat | Existing or added controls | Remaining risk / acceptance |
|---|---|---|---|
| T01 | Malicious local model or prompt injection | Bounded context, read-only advisor allowlist, untrusted-data framing, version qualification; no automated game controls | Adversarial prompt evaluation; model output remains untrusted |
| T02 | External inference despite local URL | Loopback transport, no proxy/redirect, cloud-labelled model guard | Disable and verify server cloud settings; aliases and local compromise |
| T03 | Untrusted snapshot, delta or backup | Bounded imports, trusted hashes, baseline check, transactional undo, schema/FTS checks | Independent hash provenance and malicious fixture review |
| T04 | Malicious or replayed crew message | Packet bounds, Fernet, pinned Ed25519 signature, timestamps, separate peer state, signed receipts | Real multi-host and firewall testing; group-key impersonation for legacy file sharing |
| T05 | Retained expired crew personal data | Confirmation-gated expired received board purge; active and local records retained | Copies/backups not erased; time trust and at-rest protection |
| T06 | Unwanted retention of chat data | Private conversation opt-out, explicit clear, SQLite secure_delete; `memory.json` holds only what the player asked to keep, can be listed, switched off and deleted, and room talk is asked back before saving | No guarantee of forensic erasure; other manually saved records unaffected |
| T07 | Unauthorized game actions | Only CIG's official action API; only actions named in an explicit user request (up to three in a sentence); self-destruct, eject, emergency exit and jettison (in every mode) and AI-picked ids need a separate confirmation (15 s, single use), the rest run at once (owner decision 2026-12-20); only game-listed ids (combat/targeting/destructive ids allowed since 2026-12-19); uncertain speech never sends; 1 s per-action and 10/min limits; never from timers or telemetry; the local model may only pick one allowed id for a player's own instruction to create a proposal (shown as AI-picked), never confirm or send it; no keystroke injection | Live game acceptance of every bound action; CIG may change action ids or terms between releases |
| T08 | Tampered release artifact | Full file-size and SHA-256 manifest, build metadata, strict dependency audit, SBOM | Obtain artifact via trusted run, independently verify checksum; code signing and provenance remain open |
| T09 | Installer loss of data | Per-user install, smoke, uninstall/reinstall marker checks | Actual cross-version migration, rollback and physical Windows acceptance |
| T10 | Resource exhaustion or blocking | Input and payload limits, bounded model operations, cancellation controls, optional resource guards | Fuzzing, large snapshot stress tests, actual CPU/RAM/GPU and voice profiling |
| T11 | Local database or settings theft | Current-user application paths, explicit private mode, privacy-minimal diagnostics | No app-managed encryption at rest; OS controls and backup handling |
| T12 | Supply-chain compromise | Strict pip-audit and build-environment SBOM, read-only workflow repository permissions | Review dependency pinning, action provenance, native library inventory and signing |
| T14 | Tampered or broken StarStrings download written into the game folder | Explicit button or opt-in start-up check; fixed GitHub release URL; HTTPS, no proxy, redirects followed only to GitHub asset hosts; size caps; SHA-256 checked when GitHub reports a digest; zip never extracted, only the one `global.ini` member read and checked as UTF-8 `key=value` text; `user.cfg` edit limited to the `g_language` line; backups in the data folder and one-click restore; atomic writes | Trust in the StarStrings maintainer and GitHub account; a valid but wrong text file can still show bad strings in game until restored |
| T15 | Patch-day helper deletes the wrong files | Explicit dialog plus a separate default-No delete confirmation listing the folders; only direct child folders of `%LOCALAPPDATA%\Star Citizen` whose names match game build folders; names re-validated before deletion; symlinks, junctions and reparse points never followed or removed; a linked root is refused; no files deleted at the root | Folder naming verified only against public guidance, not a live install; a user folder named like a build folder inside that root would be removed |
| T13 | Telemetry passphrase exposure | Stored encrypted with Windows DPAPI for the current user (owner decision 2026-12-20), password field, sent only as gRPC metadata to fixed `127.0.0.1:2942`, no proxy, never logged or in reports; Forget button; forgotten on rejection | Plaintext loopback HTTP/2 (CIG offers no TLS); local processes as the same user can sniff loopback; DPAPI protects at rest for the same user; game must stay on Local Only |

## Release integrity procedure

Download only from the intended GitHub Actions run and compare its commit/run metadata to the expected source. Extract to a fresh directory. Obtain a trusted copy of scripts/artifact_manifest.py from the verified source, then run python scripts/artifact_manifest.py verify <extracted-directory>. Exact file names, byte sizes and SHA-256 values must match; added, removed and modified files are rejected. The manifest excludes itself. Do not trust an unverified manifest as publisher authentication. Do not execute unknown installers just to verify them.

## Release decision

No stable release until CI gates pass for the final source, installed runtime and device acceptance are complete, known security defects are resolved, third-party redistribution rights are reviewed and signing/provenance decisions are documented. Prioritize actual vulnerabilities and evidence; no status promotion solely from this document.
