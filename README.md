# Star Citizen Co-Pilot AI — Phase 1–6 development preview
Unofficial fan project. No paid AI API required; local Ollama model by default.

## Windows quick start
Install Python 3.12 and Ollama from their official sites. Run `ollama pull qwen2.5:3b`, then `python -m pip install -r requirements.txt` and `python launch.py`. Import the original knowledge ZIP via the desktop button. Select any installed Ollama chat model. `Game.log` access is optional, read-only and limited to recent text. The application does not execute game inputs. Chat history can be cleared; data remains in the local application data directory. For offline advisors enter `/help` (no LLM required).

## Gameplay commands
`/ship Gladius`, `/compare Gladius | Arrow`, `/loadout Gladius`, `/rank weapon | 3`, `/rank shield | 1`, `/rank regen | 1`, `/missions salvage`, `/mining 1`, `/salvage 2`, `/trade 100 | 50000 | 100 | 200 | 500`, `/hangar-add Gladius | Area18`, `/hangar`, `/hangar-remove 1`, `/inventory-set Medpen | 5`, `/inventory`, `/route Aberdeen | Hurston`, `/prices Gold` (explicit internet request to public UEX community endpoint; no live test). Values from the snapshot are versioned, not verified current. Size/hardpoint reports do not certify fit. Mission suggestions do not certify availability. Route endpoint lookup is not navigation. Prices do not guarantee stock or demand.

## Tests and builds
`python -m unittest discover -s tests -v`. Build on Windows with `python -m pip install pyinstaller`, then `pyinstaller --noconfirm --windowed --name SC-CoPilot launch.py`. Keep all of `dist/SC-CoPilot`. Ollama and model weights are external prerequisites. The manual Actions workflow is included but has not run. No signing, installer or actual Windows validation yet.

## Legacy prototype
Original source supplied in separate ZIP; local migration copy has portable paths and loopback-only legacy web listeners. Legacy code remains isolated and is not supported for production use. Old launchers, telemetry, game input and unused dependencies remain unverified; the supported desktop code does not invoke them. Do not commit the large snapshot, runtime data, credentials or model weights. Review redistribution rights before public release of third-party assets.

## Validation and remaining work
Core and gameplay regression tests pass in Linux. Full 19,139-record snapshot imported; representative ship, loadout, ranking, missions, mining, salvage and hangar commands exercised. No live Ollama, Qt/Windows or authenticated API test; no claims of anti-cheat approval. Full compatibility optimizer, mission chaining, route graph, combat simulation, structured telemetry, voice, overlay, multi-crew and update mechanisms remain open.

Data references: https://api.star-citizen.wiki/developers ; https://uexcorp.space/api/documentation/id/get_commodities_prices/

## Phase 3/4 — contextual AI and read-only monitoring
- Natural language routes exact ship comparisons, statistics, hardpoints, fit candidates, selected equipment rankings, mission searches and inventory/hangar display to existing deterministic advisors. Complex queries use the local model with bounded retrieval and recent conversation history. The model cannot invoke actions; mutations and network market lookups require explicit slash commands.
- `/profile` shows declared player context. `/profile-set ship | Gladius`, `/profile-set location | Area18`, `/profile-set goal | salvage`, `/profile-set persona | military`, `/profile-set performance | light`. Personality: balanced, military, technical, immersive. Performance: light, balanced, quality, offline (knowledge-only); these are initial context/output limits, not measured FPS guarantees. An empty value removes that field; `/profile-clear` removes all fields. Clear memory removes chat and player profile, not inventory/hangar.
- Use **Find game log** (conventional Windows install locations, user selects channel) or **Select log** (custom path). Monitoring reads incrementally on a separate thread. Recognized build IDs, version identifiers, login markers and disconnect markers only; no raw log text is retained or passed to the model by the desktop app. Process presence is a separate Windows task-list check, not proof of an authenticated session. `/status` reports the current monitor summary and compares the observed build number with ship snapshot version tags when possible. Notifications are opt-in, rate limited and do not replay initial history. Monitor can stop at any time. No memory reading, game modifications, inputs or remote telemetry.
- Current data gaps: no reliable shield, fuel, velocity, location, live ship or mission state from these log markers. gRPC protocol is not integrated; community reports describe build-dependent access and absent official schema documentation. No claim of CIG approval. Windows/Qt and actual Ollama runtime still require validation. Synthetic parser fixtures cover common historical markers; actual current game log samples are required to validate the parser.
- Sources: https://support.robertsspaceindustries.com/hc/en-us/articles/360000065688-Send-In-Game-Files-for-RSI-Support ; https://robertsspaceindustries.com/en/eula ; https://github.com/Sokren/sc-telemetry-deck ; https://github.com/ollama/ollama/blob/main/docs/api.md


## Phase 5/6 — Voice and desktop
See [voice and desktop setup](docs/phase5-6.md) for local speech, the four desktop tabs, configuration and outstanding Windows validation.

## Phase 7 — 0.7.0 development preview
The manual Windows workflow runs regression tests, dependency checks and vulnerability scanning, builds the onedir application, smoke-tests the frozen executable, compiles an unsigned per-user installer, and generates a dependency list and SHA-256 checksum. No Windows build has yet run. See [release gates](docs/RELEASE-GATES.md) for manual validation and outstanding features. First-run setup is a checklist, not an automated model installer. Diagnostics export minimal data; the release check is explicit and never installs code. Verified knowledge updates are full local snapshot replacement, not automatic or incremental updates. No paid AI service is required. Local Ollama requests reject redirects and oversized responses. Do not distribute as stable until the release gates pass.
