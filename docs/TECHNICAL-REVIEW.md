# v0.8.0 post-build technical review

Baseline: GitHub Windows run 49160709324 on commit 0b569187cb05fcd1cf4dc74c23f85a2310cf6b13 completed successfully (full Qt/regression suite, strict dependency audit, frozen startup, installer and artifact upload). The following is a subsequent targeted review, not an independent third-party audit or another successful Windows build.

## Findings and remediation

| Finding | Correction | Validation |
|---|---|---|
| Full JSON/ZIP import accepted duplicate keys and non-finite numeric values | Reject duplicate object keys, NaN, infinities and exponent overflow before replacing records; also use strict JSON serialization | Malformed JSON and ZIP regression; original 19,139-record snapshot imported |
| Long partial Game.log lines could be truncated and parsed as valid markers | Discard complete oversized lines or the continuation of oversized partial lines until the next newline; bound retained partial line to 8 KiB | Split and initial-tail regression |
| Older conversation retrieval read unbounded full answers | Project at most 4,000 question and 600 answer characters per row in SQL; preserve stored history | Retrieval and history preservation test |
| Settings load read unbounded file and could raise on deeply nested data | Bound read to 1 MiB; invalid/deep settings fall back to safe defaults | Size, depth and normal roundtrip test |
| Crew-key decoding could accept noncanonical encodings | Require canonical 32-byte URL-safe Base64 keys before cryptographic/network operations | Valid generated and malformed keys tested |
| Authenticated crew payloads stored raw labels and unneeded fields | Store validated, normalized fields only; reject oversized numeric timestamps and deeply nested packet JSON | Group payload and large timestamp regression; existing signed peer and loopback tests |
| Backup schema check allowed unexpected triggers/views/virtual tables | Reject these objects before replacement; normal recognized FTS5 table retained | Malicious-trigger fixture and ordinary backup restoration tests |

## Local performance measurement

Synthetic local Python/SQLite workload, 500 history rows, each answer 100,000 ASCII characters. `tracemalloc` measured peak Python allocations during `fetchall()`; not total process RSS or Windows game FPS. One run: full retrieval 50,097,445 bytes / 22.6 ms; bounded SQL projection 364,482 bytes / 9.1 ms. Timings vary. Full historical data is retained in SQLite. The retrieval match now considers up to the first 4,000 characters of each stored question. Actual gameplay and model latency remain unmeasured.

Reproduce with a temporary Knowledge database, insert 500 rows in the history table and compare `SELECT id,question,answer FROM history ORDER BY id DESC LIMIT 500` to `SELECT id,substr(question,1,4000),substr(answer,1,600) FROM history ORDER BY id DESC LIMIT 500` using Python tracemalloc and perf_counter. Do not benchmark using private player records.

## Validation and limitations

- Local suite: 175 tests, 174 passed, 1 skipped (Qt unavailable). Python compileall completed. The original ZIP snapshot contained 211,880,302 uncompressed bytes; 19,139 records imported in 9.28 s in one local run and a Gladius query returned the ship. Local cryptography is 46.0.4; the GitHub dependency requirement remains >=51.0.1,<52. The new tests still need that Windows environment.
- No live provider/telemetry verification in this pass, no independent penetration test, and no new installer. Dependency security gate remains strict. The previous artifact does not contain this pass.
- No original feature statuses promoted by hardening alone. Full game-specific physics, complete source coverage/licensing, API validation, real audio and AI, permitted structured telemetry, Windows performance and signed distribution remain open. No game inputs or game injection enabled.
