# Star Citizen Co-Pilot AI — Phase 1/2 development preview
Unofficial fan project. No paid AI API required; local Ollama model by default.

## Windows quick start
Install Python 3.12 and Ollama from their official sites. Run `ollama pull qwen2.5:3b`, then `python -m pip install -r requirements.txt` and `python launch.py`. Import the original knowledge ZIP via the desktop button. Select any installed Ollama chat model. `Game.log` access is optional, read-only and limited to recent text. The application does not execute game inputs. Chat history can be cleared; data remains in the local application data directory. For offline advisors enter `/help` (no LLM required).

## Gameplay commands
`/ship Gladius`, `/compare Gladius | Arrow`, `/loadout Gladius`, `/rank weapon | 3`, `/rank shield | 1`, `/rank regen | 1`, `/missions salvage`, `/mining 1`, `/salvage 2`, `/trade 100 | 50000 | 100 | 200 | 500`, `/hangar-add Gladius | Area18`, `/hangar`, `/hangar-remove 1`, `/inventory-set Medpen | 5`, `/inventory`, `/route Aberdeen | Hurston`, `/prices Gold` (explicit internet request to public UEX community endpoint; no live test), `/fit Gladius | combat` (also sustain/stealth), `/combat Gladius | Arrow`, `/efficiency salvage`. Values from the snapshot are versioned, not verified current. Size/hardpoint reports do not certify fit. Mission suggestions do not certify availability. Route endpoint lookup is not navigation. Prices do not guarantee stock or demand.

## Tests and builds
`python -m unittest discover -s tests -v`. Build on Windows with `python -m pip install pyinstaller`, then `pyinstaller --noconfirm --windowed --name SC-CoPilot launch.py`. Keep all of `dist/SC-CoPilot`. Ollama and model weights are external prerequisites. The manual Actions workflow is included but has not run. No signing, installer or actual Windows validation yet.

## Legacy prototype
Original source supplied in separate ZIP; archived Python migration copy has portable paths and loopback-only legacy web listeners. Legacy code remains isolated and is not supported for production use. Old launchers, telemetry, game input and unused dependencies remain unverified; the supported desktop code does not invoke them. Do not commit the large snapshot, runtime data, credentials or model weights. Review redistribution rights before public release of third-party assets.

## Validation and remaining work
23 core, gameplay and planning regression tests pass in Linux. Full 19,139-record snapshot imported; representative ship, loadout, fit candidates, combat arithmetic, ranking, missions, mining, salvage, navigation and hangar commands exercised. SQLite connections close explicitly; category-filtered FTS lookup avoids scanning unrelated records. No live Ollama, Qt/Windows or authenticated API test; no claims of anti-cheat approval. Complete power/thermal/port compatibility solver, mission chaining, route graph, realistic combat simulation, structured telemetry, voice, overlay, multi-crew and update mechanisms remain open.

Data references: https://api.star-citizen.wiki/developers ; https://uexcorp.space/api/documentation/id/get_commodities_prices/
