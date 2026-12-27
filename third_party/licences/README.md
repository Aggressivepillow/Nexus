# Reference licence texts

Full licence texts for bundled components whose Python packages ship no licence file of their own.
`scripts/licence_audit.py` adds them to the build's `THIRD-PARTY-NOTICES.txt` (see `FALLBACK_TEXTS`).

- `LGPL-3.0-only.txt`, `GPL-3.0-only.txt`, `Apache-2.0.txt`: unmodified SPDX texts
  (https://github.com/spdx/license-list-data, `text/`), fetched 2026-12-20.
- `star-citizen-navigation-LICENSE.txt`: MIT notice for the planet and place figures in `sc_copilot/local_time.py` and `sc_copilot/hud.py`
  (https://github.com/Valalol/Star-Citizen-Navigation, `Database.json`), fetched 2026-12-22; see `EXTRA` in the same script.
- `exec-hangar-LICENSE.txt`: MIT notice for the executive hangar cycle in `sc_copilot/verse_tools.py`, which also reads
  that project's `config.json` when asked (https://github.com/ArkanisCorporation/Exec-Hangar), fetched 2026-12-24.
- `ctranslate2-LICENSE.txt`: https://github.com/OpenNMT/CTranslate2/blob/master/LICENSE, fetched 2026-12-20.
