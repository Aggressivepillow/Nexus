# Star Citizen Co-Pilot AI

Unofficial fan project, not affiliated with CIG or RSI.

## Approved direction
Windows desktop companion, local Ollama inference by default, optional cloud-provider interface for future work. No paid API required. The supplied prototype and knowledge snapshot are migration inputs, not a validated release.

## Development gates
1. Preserve and review legacy modules; remove runtime data and secrets before public publication.
2. Portable data directory, indexed offline retrieval, local chat with source references and explicit unavailable states.
3. Desktop chat, hangar, read-only game-log awareness, local voice and overlay.
4. Validate trading API, advisors and telemetry against actual game versions; no memory access, injection or automated game inputs by default.
5. Tests, Windows packaging, manual in-game verification and release checks.

The large knowledge snapshot and model weights stay outside Git. This initial commit records the approved scope; it is not a working application release.
