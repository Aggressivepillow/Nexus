# CLAUDE.md

Guidance for Claude Code (and other contributors) working in this repository.

## What this is

**Nexus** (formerly Krypt_Stalker; package, `AppId` and some build names still use `sc_copilot` /
`SC-CoPilot`) is an unofficial, single-user, local-first Windows
desktop companion for Star Citizen. It is a PySide6 (Qt) app backed by local SQLite, a local Ollama model for
chat, optional faster-whisper / Windows System.Speech voice, and a set of deterministic offline advisors
(ships, loadouts, missions, trade, fuel, inventory, crafting, etc.) driven by slash commands.

Current scope is the **personal-only preview** (always-on listening while co-pilot mode is active, owner decision 2026-12-20; since the owner's 2026-12-20 request no wake word by default: `open_mic.py`, setting `listen_mode`, the same filters as after the wake phrase) (see `docs/PERSONAL-RELEASE-REVIEW.md`): peer sharing, network
listeners, game endpoint probes, direct game telemetry, overlays and game input execution are retired. Reading `Game.log` live came back on the owner's word (2026-12-22, read only, `game_log.py`), on by default by owner decision; keep its switch and the note beside it that CIG has not approved it. Do not
reintroduce them without an explicit request. Decision (2026-12-18): the owner approved bringing back read-only telemetry plus
user-confirmed voice/button game actions through CIG's official local telemetry API for 5.0 (gRPC `127.0.0.1:2942`, passphrase auth, rate-limited action API; acceptable
use bans gameplay automation). Only via that official API: never automated, loops or timers, every
action started by the user. Decision (2026-12-19): the owner unblocked combat, targeting and destructive actions.
Decision (2026-12-20): a request runs at once, with no second confirmation, except actions that can't be undone (self-destruct, eject, emergency exit, jettison) and model-picked ids. It needs a narrow `source_security.py` exception, since `grpc` channels are banned.

## Naming

- User-facing name is **Nexus**: window title, header, assistant persona (`core.py`, `conversation_intent.py`),
  exe `Nexus.exe`, installer `Nexus-Setup-<version>.exe`.
- Keep `AppId=SC-CoPilot-AI` unchanged: it is what makes an install an upgrade.
- Owner request 2026-12-24: folders are named Nexus (`%LOCALAPPDATA%\Programs\Nexus`, Start menu `Nexus`, data `%LOCALAPPDATA%\Nexus`).
  The data folder is renamed (never copied) by `data_home.move()` at start, with a hidden junction left at `SC-CoPilot`; keep both. The installer
  moves the program from the old default folder, repoints shortcuts and removes only its own old files. Keep `RedirectionGuard=no`.
  An in-app update passes `/DIR=` with the folder Nexus runs from; `InitializeWizard` swaps the old default there. Never
  rely on the junction for a saved path (`data_home.current`): a Nexus started by Setup may not be allowed to follow it.

## Layout

| Path | What |
|---|---|
| `launch.py` | Desktop entrypoint, plus the packaged smoke tests (`SC_COPILOT_SMOKE=1`, `SC_COPILOT_UPGRADE_SMOKE=1`). |
| `sc_copilot/desktop.py` | Main Qt `Window` (~6.1k lines). Builds the 12 tabs: Command deck (live displays above the chat), Operations, Settings, Diagnostics, Knowledge, Loadout, Outfit, 3D view, Planner, Dashboards, Voice Training, Performance. |
| `sc_copilot/*_qt.py` | Qt panels/dialogs opened from `desktop.py`. Logic lives in the matching non-`_qt` module. |
| `sc_copilot/motion.py`, `motion_qt.py`, `paint_qt.py` | How things move and are drawn: gliding values, frame-rate governor, fades, drawing kit and `Display` base for the live displays. Respect reduced motion (`still`) in anything that moves. |
| `sc_copilot/loadout_board.py`, `loadout_board_qt.py` | The Loadout page: newest record per ship and part, hardpoints, which parts fit, totals and saved choices. Stats come from saved records only; a missing figure is said, never filled in. |
| `sc_copilot/fleet_summary.py` | "Tell me about my fleet", its worth, cargo and missing jobs, from the hangar list and ship records (`route_question`). No model; pledge prices are list prices, never called what was paid. |
| `sc_copilot/outfit.py`, `outfit_qt.py` | The Outfit page: armor and clothing per place on the body, totals, shops, saved outfits (`DATA/outfits.json`), and the Wiki's item pictures cached in `DATA/item_pictures`. Pictures are never committed or shipped, and Nexus still never opens the game's data files. |
| `sc_copilot/model_view.py`, `model_view_qt.py`, `model_stats.py` | The 3D view page: the `.glb` models the owner's separate add-on converted from their own game files into `DATA/models`, on the left; item sockets (attach points) on the right with the figures of what fits from the saved records, build totals, named builds (`DATA/model_builds.json`) and a hologram look. Drawn off screen with OpenGL (no Qt Quick 3D, which is GPL). No game asset, converter or reading of the game's files belongs in this repository. |
| `sc_copilot/ship_hologram.py`, `ship_hologram_qt.py` | The live shield hologram on the Ship display: the converted model whose id is the telemetry class name, its fitted guns, and a shield ring. Read on its own thread; the flat outline stays when there is no model or no 3D drawing. |
| `sc_copilot/hud.py`, `hud_qt.py` | The HUD window (owner request 2026-12-27, Ctrl+H): On foot, Flight and Map pages and the missile warning. Own art and layout: Spooner Systems inspired the request, but it is all rights reserved, so never copy its code, art, fonts or design. Position comes only from `/showlocation` on the clipboard, read on a button press. |
| `sc_copilot/theme.py` | Colours: dark and light set, accent themes, `COLORS` (window) and `SCREEN` (live displays, always dark). Read them when drawing, never write a colour into a widget or copy one at import. |
| `sc_copilot/side_text_qt.py` | The "Text panel" button (owner request 2026-12-23, off at first): shows the chat on the Command deck and the results log on Diagnostics and Knowledge; hidden, the question box stays at the bottom. It opens by itself only for text that was asked for. A new text view beside a tab goes through it. |
| `sc_copilot/chat_qt.py` | `BoundedOutput` (capped read-only text) and `ChatLog`, which paints message cards behind the plain chat text. |
| `sc_copilot/settings_qt.py` | Main menu (`Rail`), cards for every page (`card_page`) and the Settings tab: side menu, search, one `SettingsPage` per subject, a `Card` per heading, and `Switch` (use it for check boxes there). `Slider`, `Fold` (long explanations) and `Chips` (short lists) are there too. Pages take `addRow` like a `QFormLayout`; a `heading()` row starts a new card. A card's rarely used buttons go in its closed Advanced part: `layout.more()` (`More`; the Operations search opens it). `CardColumn` fills the width with up to four columns of cards (Operations too); after showing or hiding a card, call `arrange()`. The readout tiles show on the Command deck and in glance view only. |
| `sc_copilot/core.py` | `DATA` dir, `Knowledge` (SQLite + FTS), `Ollama` provider, bounded prompts, `answer()`. |
| `sc_copilot/intelligence.py` | `route_question()`: routes natural language / slash commands to deterministic advisors. |
| `sc_copilot/gameplay.py` | Core `/ship`, `/loadout`, `/rank`, `/trade`, `/hangar`, `/inventory` ... commands. |
| `sc_copilot/planner_catalog.py` | Discovery catalog for the Planner tab (title, verb, example, category, effect). |
| `sc_copilot/self_test.py` | Diagnostics > Run self-test: checks with pass/warn/fail/skip and timings, play-test auto-fill (`PLAYTEST` map), scrubbed report. Qt glue in `self_test_qt.py` (own worker, not `run_job`). |
| `sc_copilot/perf_record.py`, `perf_record_qt.py` | The Diagnostics switch that records processor, memory, graphics cards, game frame rate, AI settings and voice timings to a Desktop file for tuning. Figures only: no chat, names or paths; nothing sent. |
| `sc_copilot/fps_tuner.py`, `fps_tuner_qt.py` | The Performance tab (owner request 2026-12-26): graphics values in the game's `attributes.xml`, by hand or tried one per launch and measured by telemetry frame rate. Written only while the game is closed, after a `game_backup` copy; never adds a setting, never sends input. |
| `sc_copilot/body_ask.py` | Questions about the player's own health, injuries, food, water and air (`Window.ship_question`). Injuries come only from the game log (`ReactionFeed.hurts`). |
| `sc_copilot/ship_commands.py` | Countermeasures, scan mode, power on/off, pips and flight ready wordings to the game's own action ids, called by `action_intent.match`. |
| `sc_copilot/black_box.py` | "What just happened?": a 10 minute record of damage from telemetry frames and `game_log` events, in memory only (`Window.black_box`, answered first in `Window.ship_question`). Neither source names a weapon or tells a missile from a torpedo: keep likely causes labelled and unknown ones unknown. |
| `sc_copilot/ship_state.py` | "Is my gear up?", "are my doors locked?": parses and answers ship-state questions from telemetry (`Window.ship_question`, before every action matcher). `asks()` also makes `action_intent` and `game_actions` refuse them. |
| `sc_copilot/answer_check.py` | Diagnostics > Check answers: `CASES` with known good answers; part 1 needs no model (also in CI), part 2 grades the player's model. Add a `Case` when an answer was wrong. |
| `sc_copilot/voice_sweep.py`, `voice_sweep_list.py` | Diagnostics > Long voice check: about five hours of sentences rendered by the Windows voice, heard by Whisper and followed to the part of Nexus that takes them; the fixed list first, then `voice_sweep_names.py` (questions about every saved name). Matches actions by name only, never proposes or sends one. Add a sentence to the list when something said in play was not understood. |
| `sc_copilot/understand.py` | New wordings and follow-ups: `follow_up` puts the new ship, place or size into the last question (no model); `resolve` lets the model name one read-only entry of `USES`, whose details must be the player's own words. Ends in an ordinary fixed question, never an action. New lookup: add it to `USES` and `wording`. |
| `sc_copilot/misheard.py` | Ship, place and goods names that speech recognition broke up, matched by sound against the records after a cue word only ("near", "how much is a"). Runs in `Window.heard_right` on spoken and typed questions, shown in the chat. Add ordinary words it takes for a name to `ORDINARY`. |
| `sc_copilot/name_slot.py` | The name in a question of a known shape ("refuel near X", "what is X worth"), tried against every saved name of that kind; called first by `misheard.repaired`. Never renames words the item records or `ORDINARY` already use. |
| `sc_copilot/heard_names.py`, `reword.py` | What Whisper wrote for saved names (used by `name_slot` only inside a known question shape; never list a word that is another saved name), and other wordings of read-only questions (never game actions). |
| `sc_copilot/room_talk.py` | `aimed_elsewhere`: talk in the room for another person, dropped by always-on listening (`Window.for_somebody_else`) and `understand.maybe`. When unsure it lets the sentence pass. Never runs for typed text, after "Nexus", or while an answer is expected. |
| `sc_copilot/early_transcript.py` | Speech recognition that starts 0.24 s into the end-of-speech pause (`Window.start_early`). The text is used only when nothing was heard after it and it is certain; otherwise the whole recording is recognized as before. |
| `sc_copilot/sound_recovery.py`, `sound_recovery_qt.py` | A lost microphone or speaker comes back (`Window.sound`): when to try again, reading the device list again, keeping the chosen microphone by name. A new place that opens a sound device reports failures there. |
| `sc_copilot/shop_ask.py`, `org_ask.py` | "Where can I buy armor?" (shops counted from the item records' price reports, called by `item_value.reply`) and questions about player orgs, guild halls and factions (called by `route_question`). No model, no network. |
| `sc_copilot/place_ask.py`, `ship_ask.py`, `armor_ask.py` | Planets, moons, stations, where an ore or gem turns up and where a named shop is; ships by maker, budget, price and size; armor by weight class. Called by `route_question`, answered from the saved records. No model, no network. |
| `sc_copilot/ship_about.py` | Crew, size, guns, fitted parts, beds and role of one named ship, from the saved record. Called by `route_question` before `stat_ask`. No model, no network. |
| `sc_copilot/stat_ask.py` | Any saved figure of one named ship or item ("pitch rate of the Gladius", "all stats for the FR-76"), read straight from the record (owner request 2026-12-23). Called by `route_question`. No model, no network. |
| `sc_copilot/ready_records.py`, `ready_records_qt.py` | Knowledge records kept unpacked in memory while the game runs (Settings > Hardware, `Window.memory_keeper`). Read a whole category with `ready_records.rows` or `entries`, which fall back to the database; never change a row you got from them. The file on disk stays the only real copy. The same look for the game keeps the local model loaded on its own GPU (`model_diagnostics.keep_loaded`: an empty request, no answer written). |
| `sc_copilot/stats_file.py` | Loads a stats file (`nexus-game-stats-v1`) from the owner's separate add-on: new records for that game version beside the Wiki's, nothing guessed, older hull health kept under `older` (`ship_pick.hull_of` says where it is from). Nexus itself never opens the game's data files; keep it that way. |
| `sc_copilot/superseded.py` | Older-version copies of a record (one UUID), listed in the table `superseded` so that lookups of the present game use one (`CURRENT` in the query). Nothing is deleted. Every writer of `records` calls `refresh`; a new lookup adds `CURRENT` unless it compares patches or asks for one version. |
| `sc_copilot/game_reader.py` | Knowledge > Update all knowledge: what is new on the Wiki first (the launch check), then runs the owner's separate `Nexus-RDR.exe` (the file they picked, no shell, only on the click), loads its file through `stats_file` and reinstalls StarStrings if Nexus installed it. Keep the reading itself out of this repository. |
| `sc_copilot/eastern.py` | Every clock time shown, spoken or given by the player: 12-hour US Eastern (owner request 2026-12-27). Never format a time with `strftime` or `localtime` for the player. |
| `sc_copilot/local_time.py` | "Is it night at Lorville?": fixed planet figures (MIT source) plus the player's own reported sunrise or sunset (`DATA/sun_sightings.json`). Never ship a guessed sun position; VerseTime's figures are GPL and can't be copied. |
| `sc_copilot/game_log.py`, `reactions.py`, `reactions_qt.py` | Live read-only `Game.log` events, and Nexus's own comments on them and on telemetry changes: a fixed factual sentence, then at most one short remark from the loaded model that `reactions.checked` accepts. Never proposes or sends an action. |
| `sc_copilot/ship_remarks.py` | The remark about a ship just boarded, built only from its saved record (figures, or quoted description sentences). No model. `ReactionFeed.board` / `say_ship` feed and speak it; keep it quiet in fights and once per ship. |
| `sc_copilot/chatter.py`, `chatter_qt.py` | Made-up radio chatter: fixed lines only, no model. A new line must pass `tests/test_chatter.py` (not a command, question, warning or clearance). Speaks through `Window.speak(radio=)`; `forget`/`cut` make it give way. |
| `sc_copilot/event_sounds.py`, `event_sounds_qt.py` | The player's own sound files per event, copied to `DATA/sounds`; fed by the `reactions_qt` timer. |
| `sc_copilot/death_screen.py`, `death_screen_qt.py` | The death screen and its sounds (owner request 2026-12-27, a change from "no overlay"): an ordinary click-through, no-focus window over the game, off switch in Settings > Voice. Headline words and built-in sounds are Nexus's own; never add another game's assets. Quotes (`death_quotes.py`) need a showable source and nothing in copyright. Sound plays through `event_sounds_qt`. |
| `sc_copilot/own_phrases.py`, `own_phrases_qt.py` | The player's own phrases (`DATA/own_phrases.json`): `Window.phrases.expand` swaps a phrase for its saved sentence before every filter, so nothing gets more rights than when said in full. One action per phrase, never one that can't be undone; several stay on hold (owner decision 2026-12-22). |
| `sc_copilot/music.py`, `music_qt.py` | "Next song": a static PowerShell script asks Windows' media controls. Only when asked; no key presses, nothing to the game, and the song title never goes to a model. |
| `sc_copilot/desktop_apps.py`, `desktop_apps_qt.py` | Open a Start-menu app or a folder, find a file by name (shown, never run), open a Spotify or TIDAL search. Only when asked; never shells, arguments, writes or key presses. |
| `sc_copilot/missions_log.py`, `telemetry_setup.py` | Open contracts from the game log (`DATA/missions.json`); the one switch that edits three telemetry lines of `user.cfg` after a yes, keeping a copy. |
| `sc_copilot/verse_tools.py`, `verse_tools_qt.py` | "Is the executive hangar open?", "are the servers up?", "what server am I on?", "start a keycard timer" (`Window.verse`). The shard is read from the log's join line; never read or show the server address. |
| `sc_copilot/game_backup.py` | Copies of the player's controls, settings and saved characters (`DATA/game_backups`), the files in `PATTERNS` only. Restore only from the Operations button after a yes, with a safety copy first. |
| `sc_copilot/scan_ask.py`, `split_ask.py`, `refinery_yields.py` | Mining scan signature to ore, splitting a payout, best refinery per ore from UEX's saved lists (`/refinery-yields`, weekly in the sync's market step). No model. |
| `sc_copilot/rock_break.py`, `hauling.py` | "Can my laser break this rock?" (community estimate, always called one) and the hauling stop list from the game log's objective lines (`DATA/hauling.json`; order is a guess from planets and moons). No model. |
| `sc_copilot/market_all.py`, `trade_facts.py`, `trade_more.py` | Every UEX commodity price at once (the knowledge sync's market step); illegal goods, box sizes, flight times and the player's danger marks; mixed loads, multi-stop runs, selling splits, price history, loading plan. No model. |
| `sc_copilot/crime_ask.py` | Playful crime phrases ("how about we turn evil"), whole sentences only: the runs carrying illegal goods and the illegal contracts, read only (`copilot_voice.route`). |
| `sc_copilot/contract_scan.py`, `price_report.py` | Hauling stops from a picked screenshot (Windows OCR, static script); one price report to UEX with the player's own keys, only after they press Send and agree. |
| `sc_copilot/blueprints_owned.py`, `handy.py` | Blueprints the player has (game log or told, `DATA/blueprints_owned.json`); "say that again", voice speed and volume, to-do list. |
| `sc_copilot/japanese_accent.py` | Hikari's Japanese American accent (owner request 2026-12-31): clear American English, and the words in `kokoro_g2p.JAPANESE` said the Japanese way, for the voices in `kokoro_voice.ACCENTED`; not for warnings. A new Japanese word in her lines goes in that list. |
| `sc_copilot/creature_voice.py` | Splicer, the one male voice (owner request 2027-01-01, as close to Abathur as possible): an original sound made from stock Kokoro voices with numpy, for the voices in `kokoro_voice.CREATURES`, weaker in warnings. Never put a recording of the game or its actor in the repository or a model; the owner's clips were only measured. The other male voices are in `kokoro_voice.RETIRED`; saved choices of them speak as Splicer (`current`). |
| `sc_copilot/portraits.py` | Crew faces (`DATA/portraits`, by name) in the editor and on chat cards (`ChatLog.face`). |
| `sc_copilot/long_memory.py` | What Nexus remembers between sessions (`DATA/memory.json`): "remember that ...", last goal, ship and purchases; recall, forget, stricter rules for speech. Dialog in `long_memory_qt.py`. |
| `sc_copilot/money_log.py` | Every wallet change and what the player says it was for (`DATA/money_log.json`, `Keeper`, fed by `reactions_qt`). Unexplained stays unexplained, the player's word stays out of the wallet totals. Dialog in `money_log_qt.py`. |
| `sc_copilot/crew_members.py`, `controller.py`, `controller_qt.py`, `crew_editor_qt.py` | The crew beside the ship computer: members the player makes (table `crew_members`), the traffic controller, `Window.crew` (who is called and who answers) and the Settings > Crew page (`Window.crew_editor`). A member only changes who says an answer, never what is allowed. Not `crew_qt.py` and the other `crew_*` planners. |
| `sc_copilot/everyday.py`, `everyday_qt.py`, `whats_new.py` | Small choices of the player (own words, stop phrases, microphone sensitivity, slow-answer line, answer size, hiding private details on screen) and the notes shown once after an update. Every release adds its player-facing notes to `whats_new.NOTES`; a test fails without them. |
| `sc_copilot/starstrings.py`, `starstrings_qt.py`, `text_stats.py` | The StarStrings text pack: download, backup, install, restore. `text_stats.add` puts stats, recipes and part labels from the saved records into it (switch `add_stats`, on by default), matched by class name only and labelled with the record's version. Never copy the pack's or the game's text into the repo. |
| `sc_copilot/buttons.py`, `buttons_qt.py` | Stick, throttle and mouse buttons for "talk" and "stop talking": `Tracker` (rules, no Windows) and `Reader` (one Raw Input thread, read only, runs only while a button is chosen). Same `Window.talk_pressed` / `talk_released` / `silence_pressed` as the keys (`hotkey.py`). Never block, change or send a button. |
| `sc_copilot/crew_skills.py` | What each crew member may do (eight switches, all on by default, only the off ones saved). Give a new slash command, route kind or tool a skill there. It only takes away: never use it to allow something. |
| `sc_copilot/chatgpt.py`, `chatgpt_signin.py`, `chatgpt_qt.py` | Optional answers from the player's own ChatGPT plan: `Plan.write` is called once, at the end of `core.answer(cloud=)`; `Reader` (own switch, off by default) works out new wordings for `understand.resolve(cloud=)`; `request` and `reading` build everything that is sent; the sign-in is OpenAI's documented flow for open-source apps. |
| `sc_copilot/web_ask.py`, `web_ask_qt.py` | Web search by OpenAI on the player's ChatGPT plan (switch `web`, off by default): which words ask for one, what the model is told, and its links as numbered sources `[w1]`. Nexus fetches no page itself. |
| `sc_copilot/self_update.py`, `self_update_qt.py` | New versions of Nexus: finds the latest GitHub release, downloads and checks its installer, and starts it as the last thing Nexus does (`Window.updater`, bar at the top of the window). The installer's side is `FromNexus` in `installer/SC-CoPilot.iss`. |
| `sc_copilot/release.py` | `VERSION` (single source of truth; CI checks the installer name against it). |
| `tests/` | ~400 `unittest` files, ~3,250 tests. |
| `docs/` | Feature specs, acceptance matrix, release gates, threat model, user guide. |
| `scripts/` | Release tooling: `source_security.py`, `artifact_manifest.py`, `acceptance_packet.py`, install/upgrade verifiers. |
| `installer/SC-CoPilot.iss` | Inno Setup per-user installer. |

## Commands

```bash
python -m pip install -r requirements.txt          # base (PySide6, grpcio, protobuf)
python -m pip install -r requirements-voice.txt    # + sounddevice, faster-whisper
python launch.py                                   # run the desktop app (Windows target)

python -m unittest discover -s tests -v            # full suite (run from repo root)
python scripts/run_tests.py --max-skips 0          # CI runner: also fails on skipped tests (missing Qt/gRPC)
python -m unittest tests.test_achievements -v      # one file; tests dir must be importable
python scripts/source_security.py                  # AST policy gate, must report 0 findings
python -m compileall -q sc_copilot tests scripts launch.py
```

- Without PySide6 installed, Qt tests skip (`skipUnless(find_spec('PySide6'))`); ~47 skips is normal on Linux.
  Qt tests set `QT_QPA_PLATFORM=offscreen`.
- Some tests import sibling test modules (`from test_provider_details import Opener`), so run via
  `discover -s tests` from the repo root.
- Never point tests at real user data. Use a temp dir and set `SC_COPILOT_DATA`.

## CI / builds

- `.github/workflows/tests.yml` runs on every PR and on pushes to `main` (a branch is tested through its PR). The Windows shards
  run only for PRs that change more than `docs/` and `*.md`, and by hand. Linux: compileall, `pip check`, `source_security.py`,
  full suite with offscreen Qt under `coverage` (`--fail-under=85`, raise it as coverage grows), `SC_COPILOT_SMOKE`
  and the synthetic old-schema `SC_COPILOT_UPGRADE_SMOKE`. Windows: full suite with voice deps as 3 shards on 3 runners
  (`run_tests.py --shard N/3`, each test in exactly one shard) plus the smoke test; `windows.yml` shards its
  regression suite the same way before the build job. Both use `run_tests.py --max-skips 0`; mark tests for another OS with a skip reason starting
  `n/a on this platform` so they don't count as skips.
- `.github/workflows/windows.yml` runs on `workflow_dispatch` or on pushes to `main` that touch
  `.github/build-request.txt` or the workflow. To request a Windows build with a change, append a short
  one-line test note to `.github/build-request.txt` (existing convention in every feature commit).
- The `publish` job in `windows.yml` (push to `main` only, the only job that may write) puts the tested installer on the public Releases page as `v<VERSION>`, and does nothing when that version is there already. So every `VERSION` bump that reaches `main` is offered to every installed Nexus.
- CI: compileall, `pip check`, full tests with Qt, `source_security.py`, `pip-audit --strict` + SBOM,
  PyInstaller (`Nexus`), frozen smoke test, Inno Setup compile, install/uninstall and cross-version
  upgrade verification, benchmarks, acceptance packet, artifact manifest.
- If you add or rename a top-level tab, update the expected tab list in `launch.py` (smoke test) too.
- If you bump `VERSION` in `sc_copilot/release.py`, the installer output name must still match.

## Code conventions

- Python 3.12 (CI). Standard library first: `sqlite3`, `json`, `urllib.request`, `dataclasses`. No new
  third-party dependency without a clear reason; they pass through `pip-audit --strict`.
- Match the existing dense style of the file you edit (compact one-liners and `;` are common). Keep new
  modules small and focused; put logic in a plain module and Qt UI in a `*_qt.py` module, and unit test the
  plain module.
- Every feature commit ships with a `tests/test_<module>.py` and, for user-visible features, a README /
  `docs/` update.
- Some tests parse docs (e.g. `test_acceptance_packet.py` counts rows in `docs/FEATURE-ACCEPTANCE.md` and
  `docs/FEATURE-CLOSURE.md`). Editing those tables can break tests.
- Commit messages: one descriptive sentence in imperative mood, e.g.
  "Group saved stock by location and ship compartment in a unified searchable inventory".

## Security and privacy rules (non-negotiable)

These are enforced by `scripts/source_security.py`, tests, or `docs/THREAT-MODEL.md`:

- **No** `eval`/`exec`, `os.system`/`os.popen`, `pickle`/`marshal` loads, `yaml.unsafe_load`, raw
  `socket` APIs, or `grpc` channels/servers. Sole exception: `grpc.insecure_channel(TARGET)` in
  `sc_copilot/official_telemetry.py` with module constant `TARGET='127.0.0.1:2942'` (checked by `source_security.py`). No listeners, except the sign-in answer on `127.0.0.1` in `chatgpt_signin.py`, open only during a sign-in (also checked). No `subprocess(..., shell=True)`. No `verify=False`.
- **Player requests only.** Owner exception 2026-12-28 in countermeasure_keys.py only. Opt-in (optionally persistent), one explicitly
  mapped key per direct clear voice command, foreground Star Citizen and fresh vehicle telemetry required. Never a sequence,
  timed hold, automatic repeat or model choice. Never read game memory or inject overlays. The normal path is
  `game_actions.Gate` -> `official_telemetry.trigger`: at most one action per explicit user request (owner decision 2026-12-20: one sentence may name up to 3, `conversation.parts` / `Window.send_chain`, all or nothing, never a destructive id), only actions the game
  lists (combat/targeting/destructive ids allowed since 2026-12-19), client rate limits. Since 2026-12-26 (owner decision, switch `run_ai_picks`, on by default) an id the local model picked runs too,
  except irreversible ids, weapon fire (`game_actions.GUESS_ASKS`), uncertain speech, or with the switch off; a statement reaches the model only
  after "Nexus" (`action_intent.described`). Since 2026-12-20 (owner decision)
  requests run without a second confirmation except self-destruct, eject, emergency exit and jettison (always, also under "never ask"; only whole explicit phrases match them, `action_intent.EXPLICIT`; `game_actions.RISKY`, `needs_confirmation`, setting
  `action_confirm`); uncertain speech never sends an action. Never call
  it from timers or telemetry handlers. The local model may only pick one id from the allowed list for the player's own
  instruction (`action_intent.model_pick`, origin `model`); that goes through the same Gate (see `run_ai_picks` below).
- Official telemetry schema: regenerate `sc_copilot/official_schema.py` with `scripts/build_official_schema.py`
  (needs `grpcio-tools`) after updating the vendored protos in `third_party/`. Keep the CIG licence alongside them.
- **Local inference by default.** Sole exception (owner request 2026-12-22): the free-form answer may come from the owner's ChatGPT plan, off until they sign in (`chatgpt.py`), and with a second switch, off by default, ChatGPT may also pick the read-only lookup for a new wording (`understand.py`, same checks as the local model's pick). That second step was proposed to the owner under their request to use their own plan ("maybe if we can integrate chatgpt or claude into it and use my own plan?") and to get Nexus on par with Wingman AI; they did not ask for it by name, so keep it off by default. Keep it that way: only OpenAI's documented sign-in and public API, never an unofficial login; nothing sent in private mode; money, `Game.log` text, raw telemetry, inventory and advisor results never sent; ship and profile only with their switches; the answer says it came from ChatGPT and what was sent; the local model is the fallback; warnings, callouts, reactions, overheard talk (`work_out_voice`), the read-only advisors and picking a game action never use it; an earlier answer made on this PC is never sent; no tools in the request except OpenAI's own `web_search`, with a third switch, off by default (owner's yes to a web search question, 2026-12-23; `web_ask.py`): a search asked for by name carries only the question and earlier ChatGPT exchanges, never uncertain speech, and the search words and pages are shown. Anthropic does not allow a Claude plan login in other apps, so don't build one.
  Ollama is reached over loopback with no proxy and no redirects (`core.NoRedirect`);
  cloud-labelled model names are rejected. Model output is untrusted and cannot trigger mutations. Changes
  happen only through explicit slash commands from the user.
- **Network is opt-in and explicit** (e.g. `/prices` to UEX, knowledge updates). No background calls. Sole exception (owner decision 2026-12-19): when no Whisper folder is set, `Window.auto_whisper` fetches `base.en` at launch via `whisper_setup` (pinned SHA-256, Hugging Face hosts only); Settings > Listening can turn it off. Second exception (owner request 2026-12-20): `Window.auto_knowledge` (`knowledge_autoupdate.py`) runs the Wiki knowledge acquisition at launch: everything when core categories are empty, else game-data targets only after a Wiki game version change (owner request 2026-12-23: nothing saved is re-downloaded for age alone; failed ones retry) and lore targets after 30 days (owner request 2026-12-23), and the check itself at most once every 7 days (owner request 2026-12-23; empty, failed or missing sets still finish at the next launch); Diagnostics can turn it off. Third exception (owner request 2026-12-20): persistent automatic knowledge sync (`Window.knowledge_sync_tick`, `knowledge_sync.py`, public Wiki and UEX) is on by default, applied once over an earlier "no" (`sync_default_applied`); the Knowledge tab's background switch keeps it off. Telemetry connects at launch (`Window.start_telemetry_on_launch`, Operations opt-out) with the stored DPAPI passphrase; when none is stored it asks once and saves it (owner request 2026-12-20). When the game rejects the passphrase (changed or regenerated), the stored one is forgotten and Nexus asks for the current one (`refresh_live_status`); Cancel stops asking. Fourth exception (owner decision 2026-12-23): `Window.updater` asks GitHub for the latest release after a start and every six hours; the switch in Settings > Updates turns it off. Download and install only after the player's click, never by themselves; keep every check in `self_update.offer`, `genuine` and `start`. Fifth exception (owner's yes to the Outfit page with pictures, 2026-12-23): while that page is open it fetches the pictures of the things on screen from `media.starcitizen.tools` only (`outfit.allowed`, no redirects, size cap); its Show pictures switch and private mode stop it. Sixth, only when the player asks (2026-12-24, comparison with other tools): `verse_tools.fetch` gets the executive hangar start from one public GitHub file and the server status from RSI's status feed; two fixed addresses, no redirects, size cap, never in private mode, never on a timer. Seventh (owner request 2026-12-26, `voice_cloud.py`): with the player's own pasted key, ElevenLabs may speak (it is sent what Nexus says aloud, never warnings, which stay local), OpenAI or Gemini may turn speech into text (only a held Talk recording or a sentence in which the PC heard a crew name; the PC's doubts are kept), and OpenAI may draw a crew face from the player's description. Run self-test also sends Gemini and OpenAI, each only when its key is saved, computer-spoken questions about game names: up to `self_test.COMPARE_SENTENCES`, paced under the free per-minute limit, stopping at any refusal (owner requests 2026-12-27; 20 since 2026-12-31, was 200 while testing). All off without a key, nothing in private mode, fixed hosts, no redirects; keys only DPAPI-encrypted. Also (owner request 2026-12-26, "plug all the gaps"): a price history question asks UEX once, and `price_report.send` posts one price report only after the player presses Send and agrees; never automatic, never in private mode, keys stored only with DPAPI.
- **Privacy:** don't log user data, raw `Game.log` lines, file paths, character handles, tokens or stack
  traces (see `launch.py`, which records only the exception type). Respect private mode. The telemetry
  passphrase may be stored encrypted with Windows DPAPI for the current user (owner decision 2026-12-20;
  see `passphrase_store.py`; the one exception is the game's own `user.cfg`, written by `telemetry_setup.py` after the player's yes,
  owner request 2026-12-26), and so may the ChatGPT sign-in (`chatgpt-signin.json`); neither is ever written in plain text, logs or reports. Keep reads bounded
  (size and line caps) and inputs validated.
- Imported knowledge, provider responses, logs and model text are untrusted data. Validate, bound, and use
  transactions for writes.
- Never commit runtime data, snapshots (`sc_absolute_complete_kb.json`), `*.sqlite*`, `.env`, model weights,
  or logs (see `.gitignore`).

## Docs honesty

README and docs deliberately avoid overclaiming: state what was tested and what was not (no live game, Ollama,
audio or Windows hardware acceptance unless actually done). Keep that tone when documenting features.
