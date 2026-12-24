# Handoff notes

State of Nexus as of 2026-12-23, written so another assistant (or person) can pick up the work without the earlier
conversations. [`CLAUDE.md`](../CLAUDE.md) holds the rules; this file holds the state and the history behind them.

## Where things stand

- **0.9.43** has PRs #196 (hangar timer, server status, settings backup), #197 (fleet summary, shopping list, guns against armor), #198 (mining and money answers, blueprint list) and claude/voice-handy (say that again, voice speed and volume, to-do list). Not tried on the owner's PC, by voice or in the game.
- **Fleet summary, shopping list and guns against armor (owner request 2026-12-24: what other Star Citizen tools have; branch claude/fleet-and-shopping, no version bump).**
  `fleet_summary.py` answers about the player's whole hangar; the Loadout page lists where to buy the changed parts, with a total and Copy list; `gun_ask.armor_reply` gives a
  hand weapon's damage after light, medium or heavy armor. Checked on real 4.10.3 Wiki records in a Linux container. Not tried on Windows, by voice or in the game.
  Player note for the next version: "Ask about your whole fleet or what it is missing, ask what a gun does against heavy armor, and the Loadout page now makes a shopping list."
- **Best refinery (owner allowed the cloud to reach UEX for it, 2026-12-24; branch claude/best-refinery, no version bump).** `refinery_yields.py` saves UEX
  `refineries_yields` and `refineries_methods` in the knowledge database, from the automatic sync's market step (weekly) or `/refinery-yields`.
  Checked against the real lists of 2026-12-24 (215 rows) in a cloud container; not tried on Windows, by voice or in the game.
  Player note for the next version: "Ask where to refine an ore and I'll name the stations with the best yield."
- **Trading and mining quick answers (owner request 2026-12-24: compare with other Star Citizen tools; branch claude/mining-money-answers, no version bump).**
  `scan_ask.py` (scan signature to ore and rock count), `split_ask.py` (payout split), load value in `item_value.load_reply`,
  `blueprints_owned.py` (`DATA/blueprints_owned.json`, fed by a new `blueprint` game-log event). The signature table is community
  figures (sources in the module). The "Received Blueprint:" message wording is taken from another tool (T3SoD/NexusApp, MIT)
  and has not been seen in the owner's log. Not tried by voice or in the game.
  Player note for the next version: "Tell me a scan number and I'll name the ore. I can value a load, split a payout, and keep track of your blueprints."
- **0.9.42** (PR #195, published 2026-12-24 16:02 UTC) fixes voice input failing after an update (installer `RedirectionGuard=no`; paths saved under the old data folder name are translated). Passed on the Windows runner; not yet on the owner's PC.
- **0.9.41** (PR #194, published 2026-12-24 15:33 UTC) has PRs #192 (long voice check) and #193 (performance record on by default, owner request). Neither has run on the owner's PC.
- **0.9.40** (PR #191, published 2026-12-24 15:02 UTC) has PR #190 (med bed and bed logout answers) and clearer output from the folder-rename CI check. The 0.9.39 build failed that check once for an unknown reason and passed on a re-run.
- **0.9.39** (PR #189, published 2026-12-24 11:35 UTC) has PRs #186 (everyday ship questions from the records), #187 (tabs fill the window, Text panel button) and #188 (black box for recent ship damage). Not tried on the owner's PC or in a fight.
- **Tabs fill the window, text panel at the side (owner request 2026-12-23, branch claude/full-width-tabs).** New "Text panel" button (`side_text_qt.py`), off at first: chat and results log show only when wanted; card pages use up to four columns. Seen only offscreen on Linux at 3440 and 1280.
  Player note for the next version: "Each tab now fills the window. Press Text panel to see the chat and results at the side; with it off, the question box stays at the bottom."
- **0.9.38** (PR #182, published 2026-12-24 09:05 UTC) has PRs #180 (installed folders renamed to Nexus; the Windows upgrade from 0.9.36 passed in CI) #181 (banner jumping, CrimeStat; two Windows-only failures fixed in the release: a slow refusal no longer reads as connected, and CrimeStat is drawn smaller) #183 (injuries by body part, read from the game log) and #184 (3D view as a character panel; tried with made-up models only), plus #185 (beginner how-to notes and four answer fixes). Not tried on the owner's PC.
- **0.9.37** (PR #178, published 2026-12-24 05:37 UTC) has PRs #177 (3D view page) and #179 (tier 1 med bed answer). Not tried on Windows or with the converted models.
- **Beginner how-to answers (owner request 2026-12-24: keep finding things to improve; branch claude/beginner-answers, no version bump).** About 110 beginner questions were run through the answer routing on real 4.10.3 records. Many how-to
  questions reached the model with no note, so it had nothing to answer from. `field_notes` now has 19 more notes (first session, contracts, seats, storing, inventory, death, food, armistice, weapons, targeting, cargo, doors, renting,
  G-force, EVA, routes, selling ore), dated to guides up to 5.0. Fixed: the keys note gave R for flight ready and C for cruise control (now Right Alt+R and Left Alt+C); "how do i buy a ship" asked which ship armor; "where can i sell my gems"
  answered about the Starfarer Gemini; "how do i get to Hurston" answered with a shop. The notes rest on community guides and have not been checked in the game or with the owner's model.
  Player note for the next version: "Ask me how to do the everyday things, like taking a contract, getting out of a seat or what happens when you die, and I have notes to answer from."
- **Everyday ship questions from the records (same request, 2026-12-24, second pull request from claude/beginner-answers, no version bump).** `ship_about.py` answers crew, flying alone, size, guns, fitted parts, beds and role of a named ship without the model. "How many crew does the
  Constellation Andromeda need" had answered about its armor. Checked on the real 4.10.3 records; not tried by voice.
  Player note for the next version: "Ask how many can crew a ship, how big it is, what guns or parts it comes with or whether it has a med bed, and I read it from my records."
- **0.9.37** has PRs #177 (3D view page) and #179 (tier 1 med bed answer). Not tried on Windows or with the converted models.
- **Ship and character builder (owner request 2026-12-23, branch claude/model-builder).** The 3D view is now laid out like a character panel: the model on the left with a ring on each socket (click one), the sockets on the right, what fits the chosen socket with figures from the saved records, totals against what the model came with, named builds and a hologram look. Items are matched to records by class name, else exact name (`model_stats.py`). Looked at in Linux on a virtual screen with made-up shapes and records only; not with the converted models or on Windows. Swapping armor pieces needs no viewer change (socket types `helmet`, `torso`, `arms`, `legs`, `undersuit`), but the converter has to export a bare body and each piece as its own item first, which is not done.
  Player note for the next version: "The 3D view now works like a character panel. Pick a socket on the right or on the model, choose or drag in what goes there, right-click to empty it, see its figures and your build's totals, save builds by name and try the hologram look."
- **3D view (owner request 2026-12-23, branch claude/model-viewer).** New tab showing ships and outfits the owner's add-on converted on their PC (`DATA/models/<id>.glb` + `<id>.json`, format `nexus-model-v1`; root nodes are the parts with switches; a note's `points` and notes of kind `item` give pick lists for what goes where, saved in `DATA/model_choices.json`). Looked at in Linux on a virtual screen with made-up test models only; not yet with the converted models or on Windows. The conversion scripts are on branch `3d-models` of the private nexus-RDR repository, run by hand on the owner's PC; a button in Nexus that runs them is not built. CIG's licence bars reading the files; the owner was told and chose to test, then to go on.
  Player note for the next version: "There's a new 3D view page. It shows the ships and outfits your add-on has converted, and you can turn them, switch parts off and pick what goes on each spot."
- **Black box (owner request 2026-12-23, branch claude/black-box, not yet in a release).** `black_box.py`: "what just happened?" says "Checking your black box data now" and recounts recent damage from telemetry frames and the log. `game_log.py` now also reads `<FatalCollision>` and, matched to the owner's own handle, `[OnHandleHit]`. Looked for in the owner's 15 saved logs (read with their permission, not kept in the repo): destroyed reasons are only Collision or Combat, no line names a missile, torpedo or damage type, and hit lines appear only in one session against computer pilots. Collisions and destroyed ships replayed correctly from those logs. The telemetry rules (missile/hit lights, dead stop) are tried with made-up frames only; 40 m/s between frames as "dead stop" is a guess to check in play.
  Player note for the next version: "Ask me what just happened and I'll check the black box: what you lost, and whether it looks like a missile, gunfire or a collision. When I can't tell, I'll say so."
- **0.9.36** (PR #176, published 2026-12-24 05:00 UTC) has PRs #164 (two card columns), #166 (safer saved files, pinned build), #167 (voice commands and status), #168 (lighter and quicker), #169 (answers with 5.0 stats), #170 (Outfit page), #171 (warning voice and speech), #172 (knowledge progress, weekly updates), #173 (performance record), #174 (start-up nudging) and #175 (ship remarks). Not tried on Windows by hand or in the game.
- **Start-up twitch, telemetry line, CrimeStat (owner requests 2026-12-23, branch claude/steady-headline).** The owner's recording showed the top line wrapping to two lines and back each time the closed game was retried. The status now stays "Telemetry not reachable." until something changes, connection words never wrap, and CrimeStat is on the banner on every tab ("—" until the game reports it). Not tried on Windows or with the game.
  Player note for the next version: "The screen no longer jumps while I wait for the game, and your CrimeStat is at the top of every page."
- **0.9.36** has PRs #164 (two card columns), #166 (safer saved files, pinned build), #167 (voice commands and status), #168 (lighter and quicker), #169 (answers with 5.0 stats), #170 (Outfit page), #171 (warning voice and speech), #172 (knowledge progress, weekly updates), #173 (performance record), #174 (start-up nudging) and #175 (ship remarks). Not tried on Windows by hand or in the game.
- **Fixes from checking real 5.0 stats and the 0.9.34 reports (2026-12-23, branch claude/bug-hunt-0934, in 0.9.36).** The owner's own `nexus-stats.json` was loaded onto the current Wiki records in a cloud container and about 475 questions compared with and without it. Fixed: the live hull estimate and the best-fighter line dropped hull (the older figure is now used and named); the signature answer lost a stealth hull's cut; an unarmed ship's "damage" read out armor multipliers; "who makes the Cutlass Black" is answered from the record (the model failed it in the owner's answer check). The Windows self-update check failed at random because the smoke-test Nexus could end before the check looked: it is now held open (`SC_COPILOT_SMOKE_HOLD`, `launch.hold_smoke`). Not tried on Windows by hand.
  Player note for the next version: "With 5.0 stats loaded, hull figures show again and are marked as the older ones."
- **Faster and lighter (owner request 2026-12-23, branch claude/lighter-and-quicker, in 0.9.36).** The live displays draw 20 frames a second while there is nothing live, 30 while another window has focus, 60 as before when Nexus has focus
  and data. Drawn in software in a Linux container at 3440 wide, the idle window went from 30 % to 11 % of one core. History sent back to the model leaves out the screen footers; with the AI on its own GPU the fixed part of a spoken answer's prompt is read
  when co-pilot mode starts; voice timings now name "wording worked out" and how long the model read. The owner's 0.9.34 timings (2026-12-23): median 1.1 s to first spoken word, the two answers from the model about 5 s. Where those 5 s go is not yet known:
  ask for Diagnostics voice timings after this ships. Startup measured 1.7 s to window with the real 4.10.3 records, left as it was. Not tried on Windows or beside the game.
  Player note for the next version: "I use less of your processor while nothing is happening, and my AI answers have a little less to read before they start."
- **Download tracker and weekly updates (owner request 2026-12-23, branch claude/knowledge-tracker, in 0.9.36).** `knowledge_progress.py`: the Knowledge tab opens with a percent bar (the sets "Update all knowledge" fetches; Comm-Link and commodity article texts are listed apart) and that button, moved there from the bottom.
  Automatic updates are spaced 7 days apart (launch check `knowledge_checked`, sync cadences, settled article sets); the button checks at once; empty, failed or missing sets still finish at the next launch; market prices keep their half-hour refresh (our reading, the owner was told). A new game patch can therefore wait up to 7 days.
  "Update all knowledge" and "Load ship and part stats from a file" now run on the knowledge worker, so listening stays on (cause found by the bug hunt for "doesn't listen"). Without a chosen reader the button still checks the Wiki. `starstrings` install and restore share a lock. Not tried on Windows or by voice.
  Player note for the next version: "The Knowledge tab shows how much is downloaded. Nexus now updates itself from the Wiki once a week, Update all knowledge gets it now, and you can keep talking while it runs."
- **Outfit page (owner request 2026-12-23, branch claude/outfit-page, in 0.9.36).** Their own take on Hangar Works' FashionWorks: a new Outfit tab (`outfit.py`, `outfit_qt.py`) with a picture gallery per place on the body, per-piece figures, shop price, carrying space, weight, where to buy, and saved outfits. Pictures come from the Wiki's `media.starcitizen.tools` links. Looked at in Linux with 4.10.3 records and stand-in pictures: the cloud container cannot reach that host, so real pictures have not been seen, and the page has not been tried on Windows. No 3D: the owner chose "Outfit pictures now, check 3D", which approves only listing which model files in their install are locked. Nothing is converted or extracted.
  Player note for the next version: "There's a new Outfit page: try armor and clothes together by picture, see the price and where to buy it, and save outfits."
- **Performance record (owner request 2026-12-23, branch claude/performance-record, in 0.9.36).** `perf_record.py` / `perf_record_qt.py`: a switch in Diagnostics takes a reading every 30 s (processor, memory, GPUs through the existing WDDM
  counters, game FPS from telemetry, loaded models, AI settings, voice timings) and saves JSON to the Desktop for tuning. Owner request 2026-12-24 (branch claude/record-performance-by-default, not yet in a release): on by default, starts with Nexus, writes a file only if the game was seen running, and switching it off is remembered. Tried in a Linux container with stand-ins only: the Windows readings have not run on the owner's PC.
  Player note for the next version: "The performance record is now on by default. After you play, a file is saved to your Desktop; switch it off in Diagnostics if you don't want it."
- **Warning voice and speech (owner requests 2026-12-23, branch claude/warning-voice-and-speech, in 0.9.36).** "Pull up" is a new cockpit-style
  recording in the Nexus voice (`scripts/make_pull_up.py`; the owner picked the voice from samples and asked for a crisp "Pull ... Up"), played with every
  voice. A warning that cuts off an answer now keeps the rest and says it afterwards (`interrupted.py`, `Window.hold_answer` / `resume_answer`; "stop
- **Start-up nudging (owner report 2026-12-23, branch claude/startup-settle, in 0.9.36).** The connection words beside the live display tabs had no fixed width, so each change while connecting moved the tabs' corner controls; the level badge also changed width with its word. Both now hold still (`tests/test_startup_settle.py`). "(no wake word needed)" removed from the listening line and the Settings choice. Found by test in Linux; not seen on the owner's screen, so ask whether anything still moves.
- **Ship remarks (owner request 2026-12-23, branch claude/ship-remarks, in 0.9.36).** Boarding a ship gets one remark from the saved record (`ship_remarks.py`): warm welcome (the owner likes "She has missed you"; keep it), line of work, then a figure or a quoted description line (looks only when the description mentions them). Noticed from the log's "You have joined channel 'Ship : owner'" message (format from other tools' captured 4.10/5.0 lines, not from the owner's own log; only the ship name is kept) or the telemetry pilot seat. Once per ship per run, quiet in fights, own switch. Not tried in the game.
  Player note for the next version: "Board a ship and I'll tell you a little about it, from my records. Switch it off under Settings > Star Citizen."
- **0.9.35** (PR #165, published 2026-12-24 03:44 UTC) has PRs #162 (Loadout page, already in main) and #163 (app icon). Not tried on Windows by hand.
- **Loadout page (owner request 2026-12-23, branch claude/loadout-planner, PR #162, in 0.9.35).** `loadout_board.py` / `loadout_board_qt.py`: pick a ship, a part per hardpoint, figures update; saved in `DATA/loadouts.json`. Own design on saved records only (no Erkul data or code). Looked at in Linux with 4.10.3 Wiki records; not seen on Windows or with the owner's 5.0 stats file. Power use, and weight and signature for changed parts, are not worked out.
- **Nexus icon (owner request 2026-12-23, branch claude/app-icon, in 0.9.35).** Exe, installer, window, taskbar and tray show an N of joined points (`scripts/build_icons.py` draws it into `installer/nexus.ico` and `icons_rc.py`). Not seen on Windows.
  Player note for the next version: "I have my own icon now, on the taskbar, by the clock and on my shortcuts."
- **Screen polish (owner request 2026-12-23, branch claude/polish-screens, in 0.9.36).** `settings_qt.CardColumn` shows cards in two columns when there is room (Settings, Operations, Planner, Dashboards, Voice Training); the readout tiles show on the Command deck and in glance view only; on narrow Diagnostics and Knowledge the buttons get more height. Looked at with pictures in Linux (Selawik font) at 3440x1390, 1920x1040, 1280x860 and 780x720, dark theme, with no live data; not seen on the owner's screen.
  Player note for the next version: "Pages use a wide screen better: cards stand in two columns, and the readout tiles stay on the Command deck."
- **0.9.34** (PR #161, published 2026-12-24 01:57 UTC) has PRs #153 (the one button fetches only new Wiki knowledge), #156 (lore read again monthly), #157 (FPS gear from the reader), #158 (any ship or item figure from the records), #159 (name lookups after a stats file is loaded) and #160 (Settings > Updates page). Not tried on Windows by hand.
- **Figures straight from the records (owner request 2026-12-23, branch claude/stat-lookup, in 0.9.34).** `stat_ask.py` answers any saved figure of a named ship or item without the model, and lists every figure on "all stats for ...". Not tried by voice or on the owner's PC. A browsable table was not asked for.
  Player note for the next version: "Ask for any figure of a ship or item, like the Gladius pitch rate, and I read it straight from my records. Say 'all stats for' to hear the lot."
- **Monthly lore refresh (owner request 2026-12-23, branch claude/monthly-lore, in 0.9.34).** The launch check re-reads all lore every 30 days (was 7); the automatic sync looks for new entries weekly and reads saved Comm-Link articles again after a month. Not tried on the owner's PC.
  Player note for the next version: "Lore is read again once a month in case it was rewritten; new entries are still looked for every week."
- **FPS gear from the reader (owner request 2026-12-23, branch claude/fps-gear-stats, in 0.9.34).** The reader (nexus-RDR) now writes FPS weapons, attachments, armor and clothing in a separate `gear` list, from the same open files (nothing decrypted); `stats_file` loads it. On the owner's 5.0.0 files: 4,798 ships and gear loaded in the test (57 s in a Linux container), weapon rate, magazine and range matched the Wiki's 4.10.3 on all 298 matched guns. Clothing radiation and temperature differ from 4.10.3 more than expected and are not verified in the game. Not tried on Windows.
- **Update controls moved (owner request 2026-12-23, branch claude/updates-page, in 0.9.34).** The version check, its switch and the what's-new notes are on a new page, Settings > Updates, not Display. Player note: "Checking for a new version has its own page: Settings > Updates."
- **0.9.33** (PR #155, published 2026-12-24 00:46 UTC, build 51474075042) has PRs #152 (knowledge downloaded again only when the game version changes), #153 (one button: Wiki, game file reader, StarStrings) and #154 (answers the owner's answer check got wrong). Not tried on Windows by hand.
- **Download only what changed (owner request 2026-12-23, branch claude/download-only-changes, PR #152, in 0.9.33).** Saved knowledge is no longer re-downloaded for age alone: game data only on a new Wiki game version
  (launch check and automatic sync; failed categories retry), saved article details are not revisited, lore indexes weekly, market prices as before. Wiki corrections within one version need the manual refresh.
  api.star-citizen.wiki sends no usable "changed since" answer (checked 2026-12-23). Not tried on the owner's PC.
  Player note for the next version: "Nexus no longer downloads knowledge it already has. It fetches game data again only when the game version changes."
- **One button for the game file reader (owner request 2026-12-23, branch claude/reader-button, PR #153, in 0.9.33).** `game_reader.py`: Knowledge > Update all knowledge: Wiki, my game files and StarStrings. It fetches only what is new on the Wiki (0.9.33 as published still downloads every category on each press; this fix came after that release), asks once where Nexus-RDR.exe is, runs it on the LIVE folder StarStrings uses,
  loads the file and reinstalls StarStrings when Nexus installed it before. The reader now leaves the reason for a failure in `nexus-stats.error.txt`. Tested with a stand-in program only: not run from Nexus on Windows.
- **0.9.32** (PR #151, Windows build 51464613125, published as `v0.9.32` on 2026-12-23) has PR #150 (wide-screen layout, less small print). Not seen on the owner's screen.
- **Wide-screen layout (owner request 2026-12-23, branch claude/wide-screen-layout, PR #150, in 0.9.32).** The owner keeps Nexus on an upper 3440 x 1440 monitor and found it scrunched and cluttered, and asked for the "unofficial fan project" and "audio is not saved" wording to go.
  On a wide window (`window_placement.is_wide`) `Window.arrange` puts the chat beside the live displays, the Diagnostics and Knowledge buttons beside their results and the window buttons on the banner line; narrower windows look as before. CIG's Fankit and Fandom FAQ asks for its
  notice on fan sites and pages, so it stays in the README (the GitHub page) and the installer notice, not in the app. Looked at with pictures in a Linux container only; not seen on the owner's screen or at Windows display scaling.
  Player note for the next version: "On a wide screen the chat now sits beside the live displays, and there is less small print."
- **0.9.31** (PR #149, Windows build 51454038854, published as `v0.9.31` on 2026-12-23) has PR #148 (more ship gun totals from a stats file). A stats file loaded in 0.9.30 has to be loaded once more. Not tried on Windows by hand or with the owner's own database.
- **More ship totals from the stats file (2026-12-23, branch claude/stats-totals, PR #148, in 0.9.31; follows PR #146).** The add-on now states fire rate, charged and beam guns and sustained damage by the same rules as the Wiki's own tool, and
  `stats_file.armament` adds a ship's gun totals up from the older record's lists of guns (pilot, turrets the pilot can fire, crewed turrets). On a test copy of the Wiki 4.10.3 records with the real file: pilot damage for 221 of 245 ships (was 165),
  turret damage for 73 of 98 (was 50), missiles unchanged at 193 of 203. Fixed: 0.9.30 carried the older damage figures inside a ship's `turrets` list into the new version's record; no answer reads them. Loading a file again replaces those records.
  Twenty guns state two fire rates in the files; the Wiki's choice is used and best-gun answers say "fire rate not verified". Not tried: on the owner's PC with their own database, or against real damage in the game.
- **0.9.30** (PR #147, Windows build 51418509557, published as `v0.9.30` on 2026-12-23) has PR #146 (load ship and part stats from a file). Not tried on Windows by hand or with the owner's own database.
- **Stats file import (owner request 2026-12-23, branch claude/stats-file, PR #146, in 0.9.30).** `stats_file.py` and Knowledge > Load ship and part stats from a file. The file comes from a separate add-on on
  the owner's PC, which is not in this repository; Nexus only reads its result. Tried with a real file against a test copy of the Wiki 4.10.3 records: 817 ships and parts loaded in about 3 s. Of the ships with recorded totals, pilot damage could be
  carried over for 165 of 245, turret damage for 50 of 98 and missile damage for 193 of 203; the rest are left out and rankings by guns skip them. Hull health is not in the file, so answers give the older figure and name its version.
  Not tried: the button on the owner's PC with their own database. When the Wiki has the same patch, its records are used instead and loading a file says so.
- **0.9.29** (PR #145, Windows build 51414577598, published as `v0.9.29`) has PRs #142 (the local AI stays loaded while playing), #144 (one combined StarStrings text pack with stats and recipes) and a last correction to the answers (PR #141). Not tried on Windows by hand or beside the game.
- **Combined text pack (2026-12-23, branch claude/text-pack-stats, PR #144, in 0.9.29).** The owner asked for one default pack with the most info, StarStrings and Smart Citizen combined. Smart Citizen is a separate
  program without a command line, so Nexus adds the same kind of facts itself: `text_stats.py` writes stats, recipes, material uses and missing part labels from the saved records into StarStrings while installing. Switch in Diagnostics, on by default. The patch-day helper now
  refreshes knowledge before the pack. On the real 5.0 pack with Wiki 4.10.3 records: 1,107 descriptions, 914 recipes, 53 materials, 57 labels, about 1 s. Figures stay 4.10.3 until newer records are saved. Smart Citizen's other changes (such as its own mission text) are not copied. Not seen in the game.
- **AI kept loaded while playing (2026-12-23, branch claude/keep-ai-loaded, PR #142, in 0.9.29).** Ollama unloaded the model after 30 minutes without a question. With "AI runs on its own GPU" on,
  `model_diagnostics.keep_loaded` renews that half hour while the game runs and loads the model once when the game is first seen without it; when the game closes the renewals stop and Ollama unloads by itself. It follows the last context size, and a manual unload is respected.
  Tested with a stand-in only; which card the AI runs on is still not confirmed on the owner's PC.
- **0.9.28** (PR #143, Windows build 51412666886, published as `v0.9.28` on 2026-12-23) has PRs #138 (StarStrings notes kept out of contract names), #139 (knowledge updates that failed after changes on the Wiki), #140 (knowledge kept in memory while playing) and #141 (answers the second answer check got wrong). Not tried on Windows by hand or beside the game.
- **StarStrings contract names (2026-12-23, branch claude/starstrings-names, no version bump, for the next version).** The pack adds "<EM4>[150 Rep] [BP]*</EM4>" to contract names; `actor_situation.plain` takes that and other colour tags out of the
  live log's and telemetry's contract names and objectives, so Nexus doesn't speak them or save them in the money log. Checked against every title in the 5.0 pack; not seen in a real log or telemetry with the pack installed.
- **Three knowledge updates that failed with `ValueError` (reported by the owner on 0.9.27, fixed 2026-12-23, branch claude/fix-lifeforms-sync, no version bump, meant for 0.9.28).** All three came from changes on the wiki. (1) `lifeforms`: starcitizen.tools
  renamed "Mission Givers" to "Mission givers" on 2026-12-22 and the character subcategories likewise; titles are case-sensitive and an unknown one answers with an empty list. `lifeform_index.WIKI_TITLES` maps our stored labels to the current titles; only
  Fauna and Characters are required now. (2) `commodities_index`: three commodities without a name are left out. (3) `comm_links_index`: the list carries full article texts (about 120 MB), so it asks for English only. Every sync target was run against the live
  wiki in a container; not yet run on the owner's PC. **Watch:** `comm_links_details` keeps all languages and could reach the 64 MB category limit once thousands of articles are stored.
- **Knowledge in memory (2026-12-23, branch claude/knowledge-in-memory, PR #140, in 0.9.28).** The owner asked to keep the knowledge on disk and load it into RAM while playing. Measured on the real
  4.10.3 records (19,360, 183 MB file) with the 166 wordings of the answer check, in a cloud Linux container: a copy of the database in memory, or `mmap_size`, gained nothing; unpacking the JSON of whole categories again for every question
  was the cost. `ready_records.py` keeps them unpacked while the game runs (445 MB): median 133 to 12 ms, 90th percentile 413 to 82 ms, all 166 answers identical. `ship_facts.named` also built two patterns per ship name on every question
  (now skipped when the name is not in the text), which helps without the memory too: 133 to 101 ms. Not tried on Windows or beside the game.
- **0.9.27** (PR #137, Windows build 51335799550, published as `v0.9.27` on 2026-12-23) is a fix release with PRs #135 (follow-ups after a recommendation, questions that 0.9.26 took for room talk) and #136 (bug hunt over 0.9.24 to 0.9.26). Not tried on Windows by hand or beside the game.
- **Bug hunt over 0.9.24 to 0.9.26 (2026-12-23, branch claude/bug-hunt-0926, no version bump, meant for 0.9.27; player notes are in the pull request).** Read: self-update with its installer and publish job, web search and the ChatGPT request, own phrases,
  music, faces, the crew page, the combat coach, sound and telemetry recovery and the new record answers. Nothing serious in the self-updater, and `self_update.offer` takes the real `v0.9.26` release as newer than 0.9.25. Fixed: (1) `chatgpt.request` reused the name
  `asked` in a loop, so with web search on every question after the first told ChatGPT that the player had asked for a search; (2) Stop pressed while a finished download was being checked was ignored and Nexus still closed to install; (3) Update now
  during a check did nothing and said nothing; (4) a remembered speaker that was missing at launch was not picked when it came back (`SoundRecovery.find_speaker`); (5) a web search by voice while Nexus was busy got no spoken reply; (6) the empty-crew line named the
  old settings page. Found, left to the loose-wording work: `room_talk` drops real questions such as "where can I rent a ship?". Not tried on Windows, with a real account, real sound devices or a real update inside Nexus.
- **0.9.26** (PR #134, Windows build 51288870532, published as `v0.9.26` on 2026-12-23) has PRs #129 (more answers from the records), #130 (long sessions, lost headsets), #131 (crew page), #132 (combat coach) and #133 (loose wording, misheard names, room talk). It is the first version an installed 0.9.25 can offer
  and install by itself. Not tried on Windows by hand, with real sound devices, in a real fight or beside the game.
- **Long sessions (2026-12-23, branch claude/long-session, no version bump, meant for 0.9.26).** Hours of play were simulated at 30 times speed in a cloud Linux container: the real window, telemetry over
  real gRPC, a growing `Game.log`, a fake Ollama server, and made-up microphone, speaker, speech recognition and voice. Memory, threads, open files, window objects, processor use and saved files
  stayed level or within their limits; figures are in the pull request. Fixed: (1) one failed playback turned the Kokoro voice off until a restart, and a lost microphone was retried against a device list PortAudio reads
  only once; `sound_recovery.py` and `sound_recovery_qt.py` (`Window.sound`) now notice a microphone that sends nothing for 3 s, read the devices again after 3 s and then less often, follow Windows'
  plug-in events, keep the chosen microphone by name and use the Windows default while it is gone; (2) after a game restart the frame counter starts over, and every frame was dropped until it passed the old count (hours);
  `Forwarder.reconnected`; (3) telemetry ended for good after 24 hours, or when the game cancelled the stream; (4) a replaced Kokoro player kept its threads and model (`Speaker.close`);
  (5) unclear speech was recognized up to six times (`voice.TRIES`: two at most now). On 24 deliberately unclear clips the longest recognition went from 2.1 to 0.8 s with the same number right (6). An unsure early
  result is followed by a second full run, so this can add up to the 4.15 s seen once; that exact answer was not reproduced. Not tried: real Windows sound devices, a headset being unplugged, the game, or a real session of hours.
  Known limit, left as it was: after 10,000 saved exchanges the chat history takes no new ones and says so.
- **Crew page and a check of the newer screens (2026-12-23, branch claude/crew-page, on top of 0.9.25, no version bump).** The crew editor moved from a pop-up to Settings > Crew, as agreed with the owner's restyle; the traffic controller's own
  three rows under Character are gone, because the same person is in the crew list. Edits are saved by Save, Save settings, picking somebody else, leaving the page and closing Nexus; what can't be saved stays in the fields with the reason
  beside Save settings (not kept after closing). Every Settings page, the update bar, money log, memory and own-character windows were looked at in a Linux container (Inter font) at 1280x860 and 780x720, dark and light. Fixed: long buttons
  were cut on both sides (`Flow.fold` breaks the words), a chosen entry was cut mid-letter (`PageComboBox`), slider tracks were nearly invisible in the light look, pale hint text, gaps under short notes, table words against the lines. Not seen
  on Windows. Player notes for the next version are in the pull request, not in `whats_new.NOTES`.
- **0.9.25** (PR #128, Windows build 51276068290, published as `v0.9.25`, link sent 2026-12-23) has PRs #126 (web search through the ChatGPT plan, off by default) and #127 (Nexus updates itself from the public Releases page, owner's yes on 2026-12-23). The publish job worked;
  the owner has to install it by hand once, later versions are offered inside Nexus. Not tried: a real ChatGPT account with web search, and an update from one published version to the next (needs 0.9.26).
- **Web search (owner's yes on 2026-12-23, branch claude/web-search, on top of 0.9.24, no version bump).** `web_ask.py`, `web_ask_qt.py` and a third ChatGPT switch, off by default. OpenAI's `web_search` runs on the owner's plan, so there is
  no new account or cost; Tavily and Ollama's search were left out because both need a new account and key. OpenAI's preview page lists web search as supported on this route, "subject to model and account/workspace policy". Tested against a
  stand-in only: whether the owner's models accept the tool, how long a search takes and how good the answers are is open. A refused tool is dropped and the question asked again without it (`Plan.no_web`). `tool_choice` is not sent,
  because the route's pages don't mention it, so ChatGPT can answer without searching; the answer then says so. Notes are under 0.9.25 in `whats_new.NOTES`; move them if another version ships this.
- **0.9.24** (PR #124, Windows build 51232994837, link sent 2026-12-23) has PRs #120 (own phrases, music control, crew faces), #121 and #125 (faster spoken replies), #122 (fixes from a bug hunt in 0.9.21 to 0.9.23) and #123 (ChatGPT may work
  out new wordings, own switch, off by default). Not tried on Windows by hand, with real sound devices, a music player, a ChatGPT account or in the game.
- **Own phrases, music and crew faces (owner request 2026-12-22 to reach Wingman's level, branch claude/own-phrases, no version bump).** `own_phrases.py` (one phrase, one request or one
  fixed line; taught by voice or in Settings > Commands), `music.py` (Windows media controls through PowerShell, only when asked) and `portraits.py`. Also fixed: "tell me a joke" was dropped by the
  open microphone (`copilot_voice.joke_asked`; the P40 step asks for it). Notes for 0.9.24 are in `whats_new.NOTES`; move them if another version ships this. Open: music control with a real player on the
  owner's PC (CI only shows that the script runs on Windows), and phrases with a real microphone. Still missing next to Wingman and why: overlay, simulated keys, phone or second PC (ruled out by the owner), saved
  multi-step phrases (on hold), made-up portraits from an image model (needs a second large model).
- **Faster spoken replies (owner request 2026-12-22: on par with Wingman AI; branch claude/faster-replies, no version bump).** `early_transcript.py` starts Whisper 0.24 s into the
  0.7 s pause instead of after it (at most two early runs per sentence, not with automatic mic gain); the pause is not shorter. Whisper loads when co-pilot mode starts
  (`warm_listening`), Ollama reads the fixed part of the "understand" prompt ahead (`understand.warm`), the audio device opens while Kokoro makes the first sentence, and the end-of-speech check runs
  every 30 ms. Voice timings now count from the real end of speech, so they include the pause: **do not compare them with numbers from 0.9.23 and older.** Measured in a cloud container
  (4-core Xeon, no GPU, synthetic speech, real Whisper base.en, Kokoro and Wiki records, 11 questions answered without the AI model): end of speech to first sound, median 2.09 s before and 1.63 s after;
  to finished text 1.11 s and 0.70 s. What is left is mostly the 0.7 s pause and Kokoro making the first part of the answer; choosing the answer takes 0.1 s or less
  when no model is needed. With Ollama 0.40.25 a prompt read once is kept even when another one comes in between, so `OLLAMA_NUM_PARALLEL` gains nothing. Not measured: the owner's PC, a real
  microphone or speaker, beside the game, and the gain from opening the audio device early. Owner decision 2026-12-23, after two clips: a long
  first sentence is made and spoken up to a comma, colon or semicolon first (`kokoro_voice.opening`; pause lengths unchanged; not for warnings, recordings or the player's own voice). With it the median to
  first sound was 1.30, 1.39 and 1.52 s in three runs; one answer in the slowest run took 4.15 s; the likely cause was found later (repeated recognition tries, see the long-session entry). A pause in the middle of a sentence now costs an extra Whisper run.
- **Bug hunt in the 0.9.21 to 0.9.23 features (2026-12-23, branch claude/bug-hunt-0923, no version bump, for 0.9.24).** Fixed: the sound device list was read once, so a headset plugged in later was never found
  (`voice.rescan`, only while no stream is open; streams open and close through `voice.opened` / `closed`); WASAPI devices refused 16 and 24 kHz (`voice.options` lets Windows convert); recording an own voice was
  refused while co-pilot mode listened, which is always (now `hold_listening`); radio chatter failed when a big crew had taken nearly all voices; an update from before 0.9.20 showed only the newest notes
  (`whats_new.BEFORE`, `Window.first_start`); a stick whose arrival Windows did not announce was ignored (`Reader.refused`); ChatGPT requests called themselves Python-urllib, and a token reply without `scope` was refused.
  Checked: data written by the real 0.9.11, 0.9.14, 0.9.19 and 0.9.21 code opens in this version with settings, profile, memory, crew and money log kept; 10,000 made-up telemetry frames through reactions, chatter and sounds.
  Not checked: real Windows sound devices, a real stick, a real ChatGPT sign-in, the game. The device, stick and ChatGPT fixes come from reading the code, not from a reported failure.
- **0.9.23** (PR #119, Windows build 51181819671, link sent 2026-12-22) has PR #116 (voices from the player's own recording). Not tried on Windows by hand, with a real microphone or beside the game.
- **0.9.22** (PR #118, Windows build 51180221762) has PRs #108 (understanding new wordings), #109 (stick buttons), #110 (radio chatter and own sounds), #111 (what each crew member can do), #112 (day and
  night), #113 (Wingman's smaller settings), #114 (ChatGPT plan, off until sign-in), #115 (colour themes) and #117 (asking about a screenshot). Joined here: a crew member's switches also limit what the model may look up
  (`Crew.uses`), and hiding private details covers the ChatGPT account. Not tried on Windows by hand, with a real ChatGPT sign-in, a stick or in the game.
- **Day and night at a place (owner request 2026-12-22, branch claude/local-time, no version bump).** `local_time.py`, slash `/local-time`, route kinds `sun` and
  `sighting` (saved, so never from uncertain speech or in private mode). No source for the sun's current position holds up for 5.0: VerseTime's correction angles are
  GPL-3.0, last changed 2026-07-10, and the update before that (for 4.7) moved Hurston by 35 degrees, about 15 minutes. So the player reports one sunrise or sunset per planet and the rest is worked out.
  Day lengths, coordinates and sun height come from an MIT database (2022/23); day lengths match the Wiki's pages for the 14 bodies that list one, and the geometry matched
  VerseTime's to within 3 minutes below 85 degrees latitude (423 comparisons). Open: not tried in the game, so day lengths and sun height in 5.0 are unconfirmed; two sightings on one
  planet, some days apart, would confirm them. Pyro and Nyx have no source Nexus may use.
- **Radio chatter and the player's own sounds (owner request 2026-12-22: Wingman's features, "maybe improve on them"; branch claude/radio-chatter-and-sounds, on top of
  0.9.21, no version bump).** `chatter.py` holds our own written lines and picks speakers and voices; `chatter_qt.ChatterFeed` decides when to be quiet (its own
  `combat_watch.Tracker`, so it works with callouts off) and says one line at a time through `Window.speak(radio=)`, so the microphone reopens between lines. Lines are fixed instead of
  model-written, so none can pass for a command, a warning or a clearance; the tests check each one. `Window.transcript` drops an echo of the last line. On by default was Claude's choice; the owner heard a sample
  on 2026-12-22 and called it okay.
  `event_sounds.py` turns the same log events and telemetry into 19 events through a `Reactor` of its own; files are copied to `DATA/sounds`, so no path is saved.
  Open: not tried with a microphone, speakers or the game; whether the pace suits the owner; the lines will become familiar, so more can be added.
- **0.9.21** (PR #107, Windows build 51174730708, link sent 2026-12-22) has PRs #103 (Settings restyle), #104 (your own crew), #105 (main menu, chat and the other pages) and #106 (money log). Not seen
- **Voices from a recording (owner request 2026-12-22, branch claude/voice-cloning, no version bump).** `pocket_voice.py` (Pocket TTS int8 ONNX, WAV reading,
  voice store in DATA/own_voices), `pocket_setup.py` (pinned download, about 158 MB, button only), `own_voice_qt.py` (Settings > Voice > Your own voices),
  settings `own_voice` and `own_voice_warnings` (off: warnings keep the acted recordings, owner decision 2026-12-22). Ship computer only; Kokoro stays loaded and takes over if the own voice fails. Checked in a cloud Linux container on a slow 4-core Xeon
  with 2 threads: real download, first sound 0.4 to 0.5 s, no gaps, about 650 MB of memory, Whisper read the lines back, and the speaker-similarity score of a
  copy to its synthetic source was 0.76 to 0.84. Not checked: the owner's PC, beside the game, a real microphone, a real person's voice, or anyone listening.
  on Windows by hand or tried in the game.
- **Wingman's smaller settings (owner request 2026-12-22, branch claude/wingman-settings, on top of the 0.9.21 branch, no version bump).** The owner sent videos of every Wingman
  setting and wants the same or better. Built: talk and stop keys (`hotkey.py`, `keys_qt.py`), pages Audio devices and Star Citizen, and the rest in `everyday.py`,
  `everyday_qt.py` and `whats_new.py` (`Window.everyday`). `save_settings` now uses `settings.update`, so a setting saved by `remember_choice` survives Save. Own words go
  to Whisper as hints without forcing a review (`transcription_hints` stays for the session list). The slow-answer line opens the Kokoro stream (`begin_stream`) and
  `stream_filler` tells `end_stream_speech` that nothing of the answer was said yet. `ReactionFeed` moved from Operations to Settings > Star Citizen with its CIG note.
  Notes for 0.9.22 are already in `whats_new.NOTES`; adjust them if another version ships this. Not tried on Windows, with a microphone or in the game. Next: colour themes and a light mode.
- **Stick, throttle and mouse buttons (owner request 2026-12-22, branch claude/stick-buttons, on top of claude/wingman-settings, no version bump).** `buttons.py` reads
  them with Windows Raw Input (`RIDEV_INPUTSINK`, one thread, message-only window), so the game keeps every press; mouse buttons 3 to 5 are polled every 15 ms. `buttons_qt.py` has the
  picker rows in Settings > Listening > Talk and stop keys. Settings `talk_button`, `silence_button`. In co-pilot mode a talk press during play is handled like always listening
  (no `tray_voice` needed). Open: only the start, device list and stop were run on Windows (CI, no stick attached); decoding real stick reports and use beside the game are not tested.
- **Known misses of the wording test (branch claude/understand-misses, on top of 0.9.26, no version bump).** `understand.recommended`: "where do I buy one" and "how much is it" after "best sniper rifle" or "best size 2 cooler" mean the
  first item of that answer; a pick per size or per class leaves it open. "Strongest size 3 shield" no longer reads the ship's own shields (`copilot_voice.GENERAL`). Two noted misses were none: "good sidearm" already ranks pistols and
  "damage to my wallet" already reads the money. Tried against the real Wiki records, not by voice or on the owner's PC.
- **Looser wordings, misheard names and room talk (owner request 2026-12-23, branch claude/understand-more, on top of 0.9.25, no version bump).** `misheard.py` (names by sound, after a cue word), `room_talk.py`
  (talk for somebody else) and fixes in `understand.py`: a detail nobody said is left out instead of losing the whole question, `base_ship` for comparing families, follow-ups for price, shop and trade goods. Measured with qwen2.5:14b in a cloud container
  against 0.9.24: the 74 practice sentences went from 57 to 70 understood, 21 misheard ones from 6 to all, 20 follow-ups were 18 before. On sentences kept aside until the fixes were in: 48 of 56, 16 of 16 and 14 of 15; most of
  those misses were fixed afterwards. Of 40 room sentences the old filters took 21 for a question, now none; of 20 kept aside 4 got through, fixed since.
  Sentences and speech mistakes were written by hand, so real Whisper mistakes, a microphone and the owner's PC are not tested. Player notes are in the pull request text, not yet in `whats_new.NOTES`.
- **Understanding new wordings (owner request 2026-12-22, branch claude/understand-you, no version bump).** `understand.py`: `follow_up` swaps the ship, place or size
  in the last question without a model; `resolve` asks the local model to name one read-only entry of `USES`, checks every detail against the player's own words and returns a
  fixed question, which goes through the ordinary helpers. It cannot reach a game action, a deal or a setting. `only=` limits the entries (for crew members). On by default:
  Settings > Memory > Understand new wordings. With open listening, `maybe` lets a sentence through to the model only when it asks for something and is about flying, and nothing is said
  unless the model takes it for a fixed question (`Window.work_out_voice`). `copilot_voice.SEEKS`: "almost out of gas, anywhere to top up?" is no longer answered with the fuel gauge.
  Check answers has a third part for this (`SAYINGS`). Measured with qwen2.5:14b on a CPU in the build container: the model's own choice was right for 22 of 24 new wordings, and 26 of
  26 ordinary questions were left alone; all 57 model questions of Check answers stay unchanged. The wording list was also used to write the prompt; of 13 other sentences 11 were taken right ("what is the damage to my wallet" still reads the hull; "new guns ... who sells them" was fixed after). Not tried on the owner's PC, by microphone or in the game.
- **What each crew member can do (owner request 2026-12-22, "all the same features/settings" as Wingman AI; branch claude/crew-skills, no version bump).** `crew_skills.py`
  has eight skills and maps slash verbs, `copilot_voice.route` kinds, `conversation.kind` kinds and record categories to them. Only what is off is saved (column `off` of
  `crew_members`, added to older tables on the next save). `Crew.floor` remembers who was called (`asked`), and `crew.denied(skill)` refuses in the window's handlers before anything
  is proposed, saved or read; `core.answer` leaves the same things out of the prompt and `sprint.model_evidence` out of the tool list. The ship computer, confirmations and
  Marlow's landing calls are never limited. New slash commands need a skill in `VERBS` or a Planner category; a test checks it. `USES` is for `understand.py` (PR #108):
  pass `only=crew_skills.uses(sheet)` to `understand.resolve`. Open: how well a small model keeps to the line about what is not its job; tests use no real model.
- **Colour themes and light look (same request, branch claude/colour-themes, on top of claude/wingman-settings, no version bump).** `theme.py` holds a dark and a light set; `tinted` makes the other
  themes by turning the hue at equal luminance, so contrast stays the same (`tests/test_theme.py` checks every theme in both looks). `COLORS` and `SCREEN` change in place, so never copy a
  colour at import. Live displays use `SCREEN` and stay dark. `Window.change_colours` applies a change at once. Arrow and tick pictures for the light look come from
  `scripts/build_icons.py`. Seen in offscreen pictures only; the window's title bar still follows Windows.
- **Settings restyle (owner request 2026-12-22, branch claude/settings-restyle, no version bump).** The owner wants the interface to look more like Wingman AI
  V3. Settings is now a side menu with search, one subject per page and cards (`settings_qt.py`); original design in Nexus's own colours, nothing taken from
  Wingman. The old General page became Character, Memory and Display, and Voice became Voice, Listening and Alerts. The readout tiles fold away on that tab (`Window.fold_glance`).
  Checked in offscreen pictures at 860, 1280 and 1920 px and text size 19; not yet seen on Windows. The owner
  picked this look on 2026-12-22 and asked for the rest to match.
- **Ask about a screenshot (owner request 2026-12-22, branch claude/ask-screenshot, no version bump, ships with the next build).** `screenshot_ask.py`
  (`parse`, newest file, one `/api/chat` request with the picture and `keep_alive` 0) and `screenshot_ask_qt.py` (`Window.screenshots`: settings, button,
  answer). Only on request, only a file the player saved; no capture, no folder watching, no tools or actions from the answer. The default model
  `qwen3-vl:4b-instruct` (3.3 GB) can't share the owner's 12 GB card with `qwen2.5:14b`, so Ollama swaps them and `reload_chat` loads the chat model
  back. Checked with the real model on Ollama 0.40.23, CPU only, on a picture of Nexus's money log (not a game screenshot): 4 of 4 answers right,
  4.7 GB in memory, released after each answer. An earlier prompt made it claim "crime stat 0" for a picture that shows none, hence the wording of `RULES`. Open: real speed, graphics memory and reading quality on the RX 6700 XT (Vulkan), and the voice route with a real microphone.
- **Interface restyle (same request, branch claude/interface-restyle, on top of the settings branch, no version bump).** The tabs are now a menu down the left
  (`settings_qt.Rail`; `Window.tabs` is still the `ClickTabWidget`, its bar is hidden). Operations, Diagnostics, Knowledge, Planner, Dashboards and Voice Training use the same cards
  (`card_page`, `CardColumn`) and switches. The chat draws message cards behind plain text (`chat_qt.ChatLog`; who spoke is the block's user state). The
  living mark moves beside the buttons in glance view (`Window.move_brand`). **Motion** moved from the top row to Settings > Display. Not yet seen on Windows or beside the game.
- **0.9.20** (PR #102, Windows build 51113842267, link sent 2026-12-22) has PR #101 (corrected answers from the owner's first answer check, which ran on 0.9.19). The check has to be run again on the
  owner's own model to confirm them.
  Also: a kill callout went unsaid when the kill sound took over 3 seconds to start, since it was stamped before the sound.
- **0.9.19** (PR #100, Windows build 51065314211, installed 2026-12-22) has PR #99 (traffic controller Marlow, real pauses in speech). The owner heard samples of both voices and
  likes them. Not tried in the game.
- **0.9.18** (PR #98, Windows build 51060976083, installed 2026-12-22, self-test 10 pass and 3 skipped with the game closed) has PRs #95 (reactions and the live game log),
  #96 (memory between sessions) and #97 (write your own character). `scripts/run_tests.py` now deletes closed test windows after each test, which cut the
  Linux check from 12 to under 3 minutes. None of it has been tried in the game.
- **0.9.17** (PR #94, Windows build 51051156730, link sent 2026-12-22, not yet confirmed installed) has PRs #84 to #86 and #88 to #93. The owner
  approved merging finished work once every check passes (2026-12-22); big changes in direction still need a question first.
- **Your own crew (owner request 2026-12-22, branch claude/own-crew, no version bump, ships with the next build).** `crew_members.py` (rules, table `crew_members`,
  `address`, job prompts), `crew_editor_qt.py` (`CrewEditor` fills Settings > Crew) and `controller_qt.py` (`Window.crew`). The microphone is always
  open, so a member answers only when called by name or job, or in a short follow-up (`still`, 30 s). `submit_background_voice` and `ask` take the name off and
  then run the same handlers as before inside `crew.floor(who)`, so the action gate and confirmations are untouched; `floor` only picks whose instant lines and voice are used.
  Traffic controller answers are still checked before they are spoken; other members' answers stream, and `add_stream_speech` drops a sentence that claims a clearance. The controller is
  the row with job `control` once edited; its switch and voice stay the settings `controller` and `controller_voice`. Both are changed on the
  Crew page, or by voice. Open: how reliably Whisper writes unusual names, and how well a small model keeps the characters apart; tests use no microphone or model.
- **Traffic controller, the first crew member (owner request 2026-12-22, branch claude/traffic-controller, built on the 0.9.18 branch, no version bump).** `controller.py`
  (`parse` decides who is meant, `Desk` holds what was really seen, `checked` strips made-up clearances from model answers) and `controller_qt.py` (`Window.crew`:
  switch, voice, hail). Not `crew*.py`: those are the crew-role planners. A hail goes through `action_gate` and `send_pending_action` like any request; `result` marks it as
  asked only after "Sent to the game." `core.answer(speaker=)` answers in the character; those answers are never streamed, because they are checked first.
  `Speaker.say(voice=)` changes the voice for one line and keeps the ready-made warnings. Open: the id of the game's traffic control action is unknown (`hail_action`
  accepts names with `atc`, or `landing` and `request`), the hangar log messages have not been seen in a real log. The owner picked voice B (`controller_bright`) "for now".
  Same branch: the owner heard the lines as one run-on sentence. The punctuation was intact; Kokoro gave commas almost no time and `trim` cut the silence off each
  sentence, for the ship computer too. `kokoro_mood.pausable` adds a least length per symbol to the model in memory, `voice_mood.PAUSES` sets comma and sentence pauses
  per mood (urgent warnings and recordings have none). Measured on audio (commas 0.2 to 0.45 s, sentences 0.45 to 0.65 s); the owner has not heard it yet.
- **Memory between sessions** (owner request 2026-12-22, branch claude/lasting-memory, no version bump, ships with the next build). `long_memory.py`:
  explicit "remember that ..." facts plus the last goal, ship, purchases and confirmed ships, in `DATA/memory.json` through `safe_store`; dialog in
  `long_memory_qt.py`. `SessionMemory.lasting` holds the store, so `conversation.kind` and `handle` both reach it. Nothing is inferred by the model.
  Open mic: `clearly_meant` decides save or ask back, `known_item` / `one_ship` guard purchases and ships, and `wake_command` checks `saves` first so
  uncertain speech never changes the file. `LongMemory.prompt` gives the model at most 170 of its 400 characters of notes. Open: how often
  room talk triggers "Should I remember this", and whether a small model uses the notes well; tests use no microphone or model.
- **Reactions and the live game log (owner requests 2026-12-22, branch claude/live-reactions, built on the 0.9.17 branch, no version bump).** The owner named
  Wingman AI as the example and approved reading `Game.log` live (read only). After seeing that CIG gives no permission for it (EULA section I bars
  unauthorized software that "collects information from or through the Game"), the owner kept it and chose on by default, with a switch and a note (`game_log`, `reactions_qt.NOTE`). `game_log.py` turns visor messages and `<Vehicle Destroyed>` lines into
  typed events; `reactions.py` picks one line at a time from them and from telemetry changes (CrimeStat, armistice, wallet, arrival, boarding, food and
  water); `reactions_qt.ReactionFeed` ticks twice a second. The fact is a fixed sentence; the loaded model may add a remark, which `checked` refuses when it
  holds a number, a new name, advice or a question. Kills come from the log, so they are called out and counted only while it is on. Parsed correctly on 14 of the owner's
  logs. Seen in them: contract accepted, armistice, monitored space, jurisdiction, emergency services, kills, lost ships. Not seen yet, wording taken from
  the English text file: contract complete, failed and shared, objectives, injuries, bleeding, hangar, fines, impounding. Buying and selling is only seen as
  wallet changes. Not tried in play or with a real model. Wingman AI Core is GPLv3: ideas only, never its code, prompts or log rules.
- **Write your own character (owner request 2026-12-22, branch claude/write-your-own-character, no version bump, ships with the next build).**
  `own_character.py` (rules, table `own_character`, prompt notes) and `own_character_qt.py` (editor). Preference `pack`=`own`; `pack()` turns
  the character into a `personality_packs.Pack`, so `persona_lines.Voice` takes a key or a Pack. It never sets the voice. "Who are you?" goes to the model
  without records (`about_self`). `called()` turns "Aurora, ..." into "Nexus, ..." once, in `Window.transcript` and `ask`, so new `*_ask` modules need only know Nexus; it is strict because
  ships share such names. In Light the backstory is cut to 240 characters and `core.answer` counts ASCII character notes at a quarter byte in the prompt budget. Open: try it with the owner's model and by voice.
- **One session plan (F040 to F042, F044; branch claude/run-plan, version set by the next release).** `run_plan.py`: `/run-plan` and "plan my next two hours"
  (`work_ask.parse` adds `plan`, then `run_plan.session`) search one route over entered contracts, saved trade runs and refuel stops, with
  shared cargo, budget, time and a 20% fuel reserve. Unmeasured legs are jump counts from names (8 min, 10% each) and are
  marked as guessed. Open: live check of travel times and fuel per jump against a real session; tests use fixtures only.
- **Combat coach for beginners, second round** (branch claude/coach-beginners, no version bump). `combat_coach.Coach`: `URGENT` tips
  (NAV under fire, shields off, missile, leave at 25 percent) wait 8 s instead of 20; general tips stop 15 s after the last hit, two
  per fight; reminders double their wait; `LESSONS` after a fight or a death (`dead=` from `live_state.life`); `explain` answers "what
  does that mean?"; `watched=` skips what the combat watch just said. `fight_ask` mode `now` is the short spoken answer under fire.
  Open: thresholds and timing in a real fight, and whether the death event arrives in Arena Commander.
- **How to fight one ship** (branch claude/enemy-ship-tips, F027, no version bump, ships with the next build). `fight_ask.py` answers
  "how do I fight a Gladius?" from two saved ship records (the enemy's, and the player's: named, else telemetry, else the profile ship,
  else the median single-seat fighter), plus live damage, power and NAV state of the ship being flown, through `copilot_voice.route` like the other `*_ask` modules. `parse` is pure and can't tell a
  ship from "a cold", so `reply` returns None when no ship is named and the question goes on as usual. `odds` is guns times staying power
  on both sides; its limits (`EDGE`, `EVEN`, `AVOID`) are a judgement, not measured. Tried on the live Wiki records (4.10.3), not in a fight.
- **0.9.16** (PRs #84 and #85; built but not sent, because it told jokes in the emergency voice; owner request: the hull warning sounded flat). Each spoken line has a mood
  (`voice_mood.py`, `Window.speak(mood=)`); `kokoro_mood.py` adds pitch and effort inputs to the Kokoro ONNX in memory.
  Warnings (not jokes or the lines after a death: owner found them over the top) play from `voice_clips.zip` (`voice_clips.py`, recorded by `scripts/record_voice_clips.py`); the
  owner picked this "new voice" from samples and kept the everyday voice (a closer blend sounded like yelling).
  Not yet heard on the owner's PC or in game.
- **0.9.15** (PRs #82 and #83, Windows build 50960500911, not yet confirmed installed). `stop_talking.py`: while Nexus speaks in always-listening co-pilot mode, a second microphone stream
  looks only for "stop talking" and similar (`Window.stop_tick`, setting `voice_stop`); it calls `interrupt_voice_reply`, so later warnings and a pending
  action are untouched. It shares the Whisper model through `Transcriber.lock`. `ollama_watch.py`: banner, one spoken line and a **Start Ollama** button when
  Ollama does not answer; `start()` runs only from that button. Tested with fakes only.
- **Play-test 2026-12-22 on 0.9.11:** "Hull 6 percent. Get out of there." was spoken; the proximity light lit without a voice (fixed in 0.9.14, below); the owner finds
  the callouts flat (separate work on voice emotion). Ollama was not running after the update, which only the self-test said.
- **0.9.14** (PR #79) is the build with PRs #78 (security and reliability), #79 (displays that follow the situation), #80 (stealth answers)
  and #81 (answer check). None of it is live-tested.
- **Silent proximity, pull-up and "shields down" callouts (play-test 2026-12-22, ships in 0.9.14).** The game leaves a false flag or a
  zero out of its frames, and the reader took that for "unknown", so `landed` was never false and `terrain_watch` never ran
  in flight. `flight_fields.DEFINITE` (landed, power systems), a shield level of 0 and a countermeasure amount of 0 are now read as such when their block
  arrived; a missing block stays unknown. Build new telemetry tests from real frames (`RealFrameTests`), not dictionaries. Not yet flown.
- **Ship-state questions (owner request 2026-12-22, PR #83, for 0.9.15).** `ship_state.py` answers "is my landing gear up?", "are my doors
  locked?", speed, power, mode and similar from telemetry, yes or no first, without the model. `Window.ship_question` runs first in `ask` and
  `submit_background_voice`, and `ship_state.asks` makes both action matchers refuse a question (`NeverAnActionTests` holds the question and command
  pairs; add one for every new wording). Spoken "gear up" and "gear up?" look alike, since the question mark is Whisper's guess: `short_reply`
  says the state and offers the change, and only "yes" sends it. Its filled-in readings sit under the separate `ship_state` key; alerts and displays
  have had their own since the "Missing readings" change below. Tested with synthetic frames in the official format; not yet with the live game or a microphone.
- **Missing readings, the rest of the 0.9.14 fault** (branch claude/missing-readings, no version bump). A left-out "no" or zero now counts, when its
  block arrived, for lights, `spooled`, boost, hydrogen fuel, speed, climb rate, air density, heading (`flight_fields.DEFINITE`), breathable air, radiation,
  outside temperature, vitals (`actor_fields.ZEROES`), weapon flags and the first weapon group. Before, the "air not breathable" warning could never fire and
  an empty hydrogen tank or 0% oxygen vanished from alerts and displays. Doors, gear, quantum state and quantum fuel were already right. Still unknown on
  purpose: a wallet of 0 (sent before the wallet is known), radar altitude 0 (no ground below), hydrogen 0 in ground vehicles, gravlevs and boats (may have no tank), an
  empty gauge. Tests: `test_missing_readings.py`, frames in the official format sent as bytes; not flown. Check live: whether the "air not
  breathable" alert (opt-in) also fires while seated in a sealed cockpit. Also fixed: `anticipation.arrival` read
  `quantum_spooled` as "a jump is spooling", but the SDK says it means the master mode has finished switching, so "gear is still down" could come
  on any landing. It now needs quantum state `aligning`.
- **Safe file saving finished** (branch claude/safe-settings-files, no version bump). Key bindings, sticks, pronunciations, patch day,
  sync presets and StarStrings now save through `safe_store.write`. A store that changes one entry must read with a function that
  raises when the file is in use (`safe_store.read`, each module's `read_state`); `load_state` hides that and is for display only. The
  pronunciation editor no longer shows the starter template when the list is in use. StarStrings' game files and backups keep their own
  one-step write (`_atomic_write`), since they are not Nexus stores. Tested with simulated locks and damage on Linux, not on the owner's PC.
- **Security and reliability review** (branch claude/security-reliability, no version bump, ships with the next build). Fixed:
  damaged or locked files overwritten with defaults, reminders lost on a failed save, a removed operation or refinery job
  cancelling another reminder, telemetry ending silently after 4 hours or one bad frame, "Confirmation received." when nothing
  was waiting, silent start-up and uncaught errors, and two copies running at once (`nexus.lock`). New JSON stores should use
  `safe_store.write`; single settings changes use `settings.update`, never load then save. Tested on Linux and CI only, not on the owner's PC. It does not
  replace the independent review a public release needs. The 15 s confirmation window includes Nexus speaking the prompt.
- **0.9.13** (branch claude/copilot-jobs): voice training, vocabulary and corrections, the crew briefing and the scheduled price,
  trade, patch and app-update checks work while co-pilot mode waits for speech. `idle_for_checks` (not during a fight),
  `hold_listening` pauses listening while a voice dialog is open. `idle_for_maintenance` still guards queued knowledge updates and
  the integrity check. Tested with a fake microphone only.
- 0.9.12 (PR #76): `combat_coach.py`, dogfighting tips for a new pilot (owner request): `Coach` picks a tip
  from the player's own ship state, `reply`/`topic` answer basics before the model, `/dogfight`, setting `combat_coach` (on),
  "combat coach off" by voice. Reads `ifcs_coupled` and `ifcs_esp`. Thresholds and advice are untested in a real fight.
- 0.9.11 (PR #75): the owner heard no combat callouts in Arena Commander because the combat watch was
  opt-in and had to be ticked before each connection. `combat_callouts` setting (on), `Tracker.callouts`, `Speaker` (spacing,
  critical first), `Life` (downed, dead, respawn events), `Window.combat_tick` four times a second. The owner confirmed that shield
  and hull numbers move in Arena Commander; its events are unconfirmed. The kill sound reads `Actor Death` lines that players
  report were removed from Game.log, and telemetry has no kills. The owner approved live log reading on 2026-12-22; ship kills come from `<Vehicle Destroyed>` lines while its switch is on (`game_log.py`).
- 0.9.10 (PR #74): `terrain_watch.py` speaks "Pull up" and the ship's proximity light four times a
  second whenever telemetry runs (`Window.terrain_tick`); before, "Pull up" needed the Flight warnings window and proximity was
  only drawn. Thresholds and when the proximity light turns on are unverified in flight. No telemetry field locates walls.
- `main` has every pull request through #77 (**0.9.13**, merged 2026-12-21). 0.9.9 (PR #73) fixes the
  owner's in-game reports on 0.9.6: `voice_request.wanted` accepts "what's", "tell me about", "lore on" (only "what is" counted
  before, so the question was dropped silently); every drop keeps its reason in the listening line (`voice_note`) and pauses say
  why (`show_not_listening`); the learned background carries over quiet cycles; `kokoro_g2p.Sound` says unknown words instead of
  spelling them when the g2p_en file is missing; answers have no opener ("Lovely, here it is."); `immersion.in_universe` removes
  "the game" from shown and spoken replies; `service_ask` answers repair stops (telemetry has no position, so no distances);
  `lore.picks` puts the named article first. Not yet tried with a real microphone or in game.
- 0.9.8:
  self-destruct, eject, emergency exit and jettison always need "confirm action", also under "never ask", and are matched only by
  whole explicit phrases (`action_intent.EXPLICIT`, tests/test_destructive_actions.py holds the live 190-id list); a verb must
  suit the id (`_fits`), so "lock target" or "stop mining mode" send nothing. 0.9.7 turned the
  comms effect off by default (`comms_off_applied` switches off a saved effect once; packs leave it off) and stops always-listening
  from counting as a recording (`Window.voice_in_use`: self-test warning, loadout and configuration editors, resource
  monitor, local reminders). 0.9.6 added
  the event calendar, player deals, org operations and base projects below. 0.9.5 is the
  "everything that doesn't need me in the game" batch below. See PLAYTEST-RESULTS.md for the December 21 Windows run of
  0.9.0. The owner approved merging once CI passes (2026-12-21).
- Almost everything from PR #32 on is tested only in CI: the next step is the owner's in-game run of the guided
  play-test (59 steps, Play-test tab, PR #62) and pasting its exported report into the project thread.
- Star Citizen 5.0 is out and the owner is play-testing on Windows. Live results go in
  [`PLAYTEST-RESULTS.md`](PLAYTEST-RESULTS.md).
- Live-confirmed so far: on 0.8.5 telemetry connected and the game listed 190 actions, but Whisper failed with a PyAV 19
  `TypeError`. The **0.8.7 self-test on the owner's PC (2026-12-19) passed 13 of 13 checks**, confirming the Whisper fix,
  GPU model loading (`qwen2.5:14b`, 100% GPU, 29 tokens/s), telemetry frames and all 190 actions behind confirmation.
  The owner's manual play-test the same evening: 13 pass, 11 fail, 12 not run. Results, owner notes and triage leads
  are in `PLAYTEST-RESULTS.md`.
- Everything else is tested only in CI and the Linux container: no live game, real Ollama model, microphone or
  speaker acceptance unless `PLAYTEST-RESULTS.md` says otherwise. Keep the docs honest about that.

## Owner decisions that shape the code

| Date | Decision |
|---|---|
| 2026-12-22 | Wingman AI is the example for how Nexus should feel. Read `Game.log` live, read only, on by default, with a switch and a note that CIG has not approved it (`game_log.py`). Simulated key presses and overlays stay out. Cloud AI only as the owner's own plan (later the same day): ChatGPT through OpenAI's sign-in, off until used; Anthropic allows no plan login in other apps. |
| 2026-12-23 | Nexus may update itself: installers are published on the public GitHub page, Nexus tells the player and installs only when they agree. |
| 2026-12-21 | Divide controls into labeled sections and enlarge text and normal-view telemetry tiles for second-monitor use. |
| 2026-12-21 | Answers start with the answer (no "Lovely") and stay in-universe: no "the game". Setup and errors stay literal. |
| 2026-12-18 | App renamed to **Nexus**. Keep `AppId`, install dir and the `SC-CoPilot` data dir for upgrades. Personal use only. |
| 2026-12-18 | Official CIG telemetry API (gRPC `127.0.0.1:2942`, passphrase) read-only, plus game actions the user asks for and then confirms. No automation, loops or timers. |
| 2026-12-18 | The local model may *propose* one allowed action id from the player's own words; never confirm or send. |
| 2026-12-19 | Combat, targeting and destructive actions unblocked, same single-use confirmation (PR #28). |
| 2026-12-21 | Self-destruct, eject, emergency exit and jettison always wait for "confirm action" (supersedes the next game-action row for those ids). |
| 2026-12-20 | Game actions run straight from the player's request, no second confirmation, except self-destruct and model-picked ids (PR #32, setting `action_confirm`). |
| 2026-12-20 | Co-pilot mode listens without a wake word by default (`open_mic.py`, `listen_mode` 'always'/'wake'); speech goes through the same filters as after the wake phrase, other talk is ignored quietly. Not yet tested with a real mic or game. |
| 2026-12-19 | Voice on by default; co-pilot mode starts at launch (Settings opt-out). Saved choices are never overwritten on upgrade. |
| 2026-12-19 | `base.en` Whisper model downloads at launch when no Whisper folder is set (pinned SHA-256, Hugging Face hosts only). |
| 2026-12-18 | Nexus runs on the upper (second) monitor while the game is on the main one: design for glanceable tiles and spoken alerts, no in-game overlay. |
| 2026-12-20 | Kokoro voice without GPL: Misaki G2P with British pronunciation, Emma (`bf_emma`) the default voice (PR #51); Nexus licensed MIT (PR #54). |
| 2026-12-20 | Assistants may merge their own PRs once there are no conflicts and every check passes (merge commits; GitHub auto-merge is off). Anything outside that still needs the owner. |

## Owner's hardware (for Local AI advice)

Game on an RX 9070 XT; Ollama on a second RX 6700 XT 12 GB via Vulkan (no ROCm on Windows for either card), pinned
with `GGML_VK_VISIBLE_DEVICES`. Settings > Hardware has the "AI on its own GPU" option (PR #14), on by default since 2026-12-20 (a missing value means on; an old saved "shared" is reset once at first launch, marker `ai_gpu_default_applied` in desktop-settings.json). The default model is
`qwen2.5:3b`; the owner chose a larger model (`qwen2.5:7b` to `14b`) for the second card.

## Open work

- **Hangar timer, server status and settings backup (owner request 2026-12-24: compare with every other Star Citizen app and build what is missing; branch claude/verse-tools, no version bump).** `verse_tools.py` and `game_backup.py` (`Window.verse`).
  The hangar start comes from ArkanisCorporation/Exec-Hangar (MIT) or the player's own sighting. Restoring a backup writes `actionmaps.xml` and `attributes.xml`, only from the Operations button after a yes; `sticks.py` still never writes them.
  Looked at and not built: star maps and surface navigation (needs a position the telemetry does not give), in-game overlays (ruled out), org websites, editing `user.cfg` for performance, a hauling stop planner (left to the trading comparison).
  **Open:** not tried on Windows, with the real tracker or status page from Nexus, with a real join line or a real game folder.
  Player note for the next version: "Ask if the executive hangar is open, whether the servers are up or which server you're on, say \"start a keycard timer\", and say \"back up my controls\" to keep a copy of your keybinds, settings and characters."
- **Security and data safety pass (owner request 2026-12-23: fine tune and update; branch claude/security-data-safety, no version bump).** Saved files another program holds are no longer saved over with less
  (session log, reputation, reminders, tool fits, refinery register, MFD layouts, recorded voices; `safe_store.locked`); the passphrase is written in one step; StarStrings keeps the first backup (the player's own
  files) for good; Whisper downloads are pinned to one revision; the Windows build uses `constraints-windows.txt`. Looked at and left as they are: self-update checks, ChatGPT sign-in, secrets in bug reports and
  logs, the reader launch (no shell, only the picked `Nexus-RDR*.exe`, only on a click). **Open:** the pinned versions have not built a Windows installer yet. The upgrade check in `windows.yml` downloads the
  artifact of run 49207924014, which expires 2027-03-14; release builds fail from then unless it is replaced. Playtest results and the mining tool's last pick can still be lost the old way (nothing else depends on them).
  Player note for the next version: "Your saved records are safer when a virus scanner or backup program has a file open, and your own game text files are always kept."

- **Nexus updates itself (owner decision 2026-12-23: "Yes, let it update itself", with installers on the public GitHub page; branch claude/self-update, no version bump, meant for 0.9.25).** `self_update.py`,
  `self_update_qt.py`, `FromNexus` in the installer script, and the `publish` job (`scripts/publish-release.sh`, `release_contents.py`, `release_notes.py`). It replaces the opt-in release check in Diagnostics. The first version with
  it has to be installed by hand. `scripts/verify_self_update.py` runs the real installer on the Windows runner: Nexus still closing, and Nexus that never ends. **Open:** the publish job and an update from one published version to the
  next can only be seen once two versions are published; not tried on the owner's PC. A code-signing certificate costs money, so it needs the owner's OK. An installation cut off halfway (power loss) can leave a mix of files; the way out is
  running the installer again.

- **ChatGPT works out new wordings (proposed under the owner's requests of 2026-12-22 to use their own ChatGPT plan and to match Wingman AI, not asked for by name; branch claude/chatgpt-understand, no version bump).** `chatgpt.Reader` is asked by `understand.resolve(cloud=)` before the
  local model; switch "Let ChatGPT work out what you mean" in the ChatGPT card, off by default, independent of the switch for answers. Its reply passes the same `checked` as the local
  model's. Kept back: an earlier answer made on this PC (it can hold money or place), an earlier spoken question when speech is not to be sent, and overheard talk. When something was kept back
  and ChatGPT finds nothing, the local model is asked too. Waits about 8 seconds (up to about 14 when the connection stalls), and rests 5 minutes after a slow one. Works when the "gameplay" workload bars the local model. Also fixed:
  "what is the damage to my wallet" gave the hull. **Open:** tested against a stand-in only, so how well and how fast a real ChatGPT model picks is unknown. OpenAI's page for this sign-in names no field
  for less reasoning, so none is sent.
- **Answers from the owner's ChatGPT plan (owner request 2026-12-22, branch claude/chatgpt-plan, no version bump).** `chatgpt_signin.py` (OpenAI's flow for open-source apps
  that run locally, https://developers.openai.com/siwc/token-sharing-open-source: no app registration, key or approval; Nexus qualifies as MIT and local), `chatgpt.py`
  (`Plan`, `request`) and `chatgpt_qt.py` (card in Settings > Local AI, line by the chat box). One call in `core.answer`, after every matcher and tool; `None` means the local model
  goes on as before. Choices are in `chatgpt.json`, tokens encrypted in `chatgpt-signin.json`. Tested against a stand-in only. **Open:** the first real sign-in on the
  owner's PC (whether OpenAI accepts a random callback port at first registration is not stated in its docs; its example uses 1455), answer speed by voice, and which plan the owner
  has. The button has no ChatGPT logo; OpenAI's guidelines ask for its approved button formats. The model list is read at sign-in and on request only.

- **Money log (owner request 2026-12-22, branch claude/money-log, no version bump, not live-tested).** `money_log.py`: `Keeper` gets telemetry and live-log events from
  `ReactionFeed.tick` (also with reactions off) and the player's words from `Window.conversation_command`. Telemetry has only the balance and the tracked contract, so
  goods, quantity, shop and payer are never seen. `matching` ties words to a wallet change (3%, 10 minutes, either order). `SessionMemory.money` lets `wake_command`
  judge speech without side effects (`hears`). It replaces nothing: `session_log` keeps its totals, `player_market` its deals (spoken ones go to both).
  Live check: whether the balance moves in one step per sale, whether a loading screen shows a false balance, and the contract and fine messages.
- **Displays that follow the situation (owner request 2026-12-21, 0.9.14, branch claude/adaptive-displays, not live-tested).**
  `situations.py`: scenes on top of `live_displays.activity` (landing, landed, hangar, ground), `Follower` (instant for danger
  and quantum, 8 s hold after combat, otherwise 1 s), tiles per scene, spoken view names ("view", never "mode": those are game
  actions). `motion_qt.Fade` cross-fades. `LiveState.follower` feeds both the glance tiles and the panel. The banner always
  watches shields, hull and fuel, whatever the tiles show. Live check: P51, whether "hangar" appears in the location names,
  whether `is_landed` is sent, and the frame-rate cost. The wider UI polish the owner
  first postponed is below.
- **Interface and animation polish (owner request 2026-12-21, branch claude/ui-polish, no version bump, not live-tested).**
  `motion.py` (pure): `Glide` springs that behave the same at any frame rate, `Pacer` (60, 30 or 20 frames a second by paint time).
  `motion_qt.py`: fades, hover glow, wheel gliding, `CHROME` motion switch. `paint_qt.py`: drawing kit and `Display` base (subclasses
  override `draw`, never `paintEvent`; the wide glow is cached in `background`). `core_mark_qt.py`: header state mark, fed by
  `Window.mark_state`. `icons_rc.py` is generated by `scripts/build_icons.py`. Glance view moves the one live panel under the tiles
  (`move_live_panel`, `SpareRoom`). Drawing took 1 to 4 ms a frame at 1896x406 in the Linux container. Live check: smoothness and
  frame-rate cost next to the game, text fit with Windows fonts, and the Motion setting.
000. **Answer check (owner request 2026-12-21).** `answer_check.py` holds `CASES`, common questions with known good answers. Part 1
    (`check_sources`, no model, also in CI on made-up records in `test_answer_check.py`) checks spoken acceptance, routing and the
    records in the prompt; part 2 (`check_model`) grades the owner's model. `Quiet` keeps the player's rows read-only and hides
    history. On the real 4.10.3 records 13 of the first 41 questions came out right before the fixes and all 41 after; two stealth questions came with PR #80. **Part 2 ran once on the
    owner's PC** (2026-12-22, 0.9.19, qwen2.5:14b): all passed, but nine replies were poor or wrong. Fixed since: `reply_polish.py` (sign-offs,
    [1] in speech, notes not read aloud), clearer ship and how-to records, more records per prompt (`core.instruction_cost`), stricter
    checks. **It ran again on 0.9.27** (2026-12-23, qwen2.5:14b): 30 of 33 model answers and 12 of 13 new wordings passed, but about ten of the
    passed ones were wrong or ended in a quip. Fixed for 0.9.28 (branch claude/answer-check-3): "best ship for salvage" is no longer taken for a
    mining laser, the first how-to note or article reaches the model whole (it was cut at 440 characters), equal ships are named as equal with the
    cheaper one first, the best ship to fly alone is named beside one that needs a crew, `core.LAST_FACT` stops the closing jokes on answers from
    records (free talk and the "lots" humour setting keep them), clearer notes, stricter checks. Asked again with qwen2.5:14b on a CPU in the build
    container, on the light profile; not yet on the owner's PC. **The owner ran it on 0.9.31** (2026-12-23): all passed, but the model still
    misread the lists (the Blade "most durable" with the least hull, "cheaper" without saying in which money), missed that a med bed has to be set
    as your regeneration point, said interdiction stops leaving a system, and the send-money note named an old app (MO.Trader; it is the Wallet app now,
    starcitizen.tools/MobiGlas). Since branch claude/answer-check-4, short ship picks ("best fighter", "good starter ship for cargo") are written from the
    records by `ship_pick.reply` without the model; longer ones still go to it. When an answer is wrong in play, add a
    `Case` first. **The owner ran it on 0.9.39** (2026-12-24): all passed, but the model
    said that a med bed, and a bed logout, set your respawn point. Since branch claude/answer-check-5 plain med bed and bed logout questions are
    answered from the note without the model (`field_notes.said`), and the landing and money notes are reworded (the model had left out the landing
    gear; both asked again with qwen2.5:14b on a CPU). New sources in `core.answer`: `ship_facts` (named ship), `part_pick` (best part, no model), `field_notes`
    (how-to notes from guides up to 4.10, recheck after patches), `evidence.trim` (drops unrelated hits). Shops
    ("where can I buy armor?", `shop_ask.py`) and organizations (`org_ask.py`) were added 2026-12-22, also without the model.
    2026-12-23 (branch claude/answer-check-2): 26 more questions, 76 in all, all right on the real 4.10.3 records without a model. New answers from the records:
    `place_ask.py`, `ship_ask.py`, `armor_ask.py`, `gun_ask.named_reply`, `part_pick.price_reply`; 11 how-to notes (`field_notes`).
    The mining lists name planets and moons only, and come from 4.10.3: recheck them and the notes once 5.0 records are out (Nyx I opened in 5.0). M80 has a bed only by its record.
    The org texts carry a read date and need a recheck when in-ship org tools arrive (planned for release 1.0).
    **Long voice check (owner request 2026-12-24, branch claude/long-check).** Diagnostics > Long voice check: `voice_sweep.py`, sentences in
    `voice_sweep_list.py`, all 236 right as written on the 4.10.3 records. Fixed what it found: "put the gear down/up" was not a command,
    "what happens to my gear when I die" was answered as a gear reading, "all stats for ..." and "pitch rate of ..." were dropped by always-on
    listening, and a few ship, shop and hospital wordings went to the model. The voice half needs Windows: no result from the owner's PC yet.

- Check new Operations search, seat event summary and larger text on the upper monitor in 0.9.2.

- Retest P04 on 0.9.1 during long typed and spoken replies. Confirm final text arrives silently and the next
  question still speaks. Run Diagnostics with the game closed and then connected to verify P08/P14.

- Retest P33 on 0.9.3 outside and during flight. `ship_pick.py` recognises starter and cargo ship questions and gives the
  model up to four ranked ship records (cargo, role, crew, prices) instead of text search hits. Starter means the Wiki's
  Starter role or a pledge price up to $65. Checked against the 311 live Wiki ship records, not with a real Ollama model.
  "Best fighter" and similar questions are ranked since 0.9.5 (below).

000. **The four missing categories (0.9.6, owner request 2026-12-21, not yet live-tested).** The Wiki has no records for these, so
    they use published dates and the player's own entries. CIG still lists in-game org tools, player trading and base building as
    upcoming (checked 2026-12-21), so nothing here reads or controls a game system.
    - `event_calendar.py`: usual yearly dates (`USUAL`), player dates (`/event-set`), one launch line per event and year.
      Review `USUAL` once a year.
    - `player_market.py`: deals by voice or `/deal-add`, transfer splitting (limits are player reports), `/player-price` (explicit
      UEX GET, no key; UEX was unreachable from the dev container, so check one live request on the owner's PC).
    - `org_play.py`: operations, sign-ups, attendance, pay split, reminder through `ReminderBook`.
    - `base_plan.py`: status text with its check date (`CHECKED`, `STATUS`; update when CIG ships base building) and material projects.
    - `claim_ask.py` corrected: Alpha 4.8 removed paying to shorten a claim; 0.9.5 still quotes the old fee.
000. **Offline batch (0.9.5, owner request 2026-12-21, not yet live-tested).** Checked against live Wiki data for 4.10.3
    (311 ships, 2,034 locations, 5,166 missions, 1,634 blueprints, 1,480 lore articles all downloaded), not in the game.
    - `work_ask.py`: missions or trade, from finished contracts (`session_log` entries now keep `seconds`) and saved prices.
    - `refuel_ask.py`: stops between two places, on the way, in `/route` and in the low-fuel heads-up.
    - `ship_pick.ranked`: "best fighter", "fastest ship" and so on by one stated measure.
    - `service_ask.py`, `claim_ask.py`, `contract_ask.py`, `gun_ask.py`: station services, insurance claims, contracts by
      activity, FPS weapons. Base building, org play, seasonal events and player economy followed in 0.9.6 (above).
    - **Knowledge gaps found and fixed:** five item types are in no Wiki item group (`wiki_refresh.UNGROUPED_ITEMS`; `/salvage`
      never had data), and the ship list omits everything inside turrets, racks and tool arms, so `tool_fit` found no mounts
      in downloaded data. `ship_ports.attach` reads each ship's page once per game version. `missing_extra` makes existing
      installs fetch both at the next launch.
    - **Resource guard reloads:** `Ollama.eased` keeps a loaded model's context and only lowers the reply cap; `core._WARM`
      tracks what this app last loaded. Tested with a fake server, not real Ollama.
000. **Glance view by voice and refuel stops (0.9.4, not yet live-tested).** `glance.view_request` / `Window.view_command`:
    "glance view", "normal view", "make the tiles bigger/smaller", typed or spoken, so P02 no longer needs window focus.
    `refuel_ask.py`: "where can I refuel?", "refuel stations in Pyro", "nearest gas station near Lorville", from Wiki
    location descriptions that mention refueling (42 stations in the 4.10.3 records; amenities are empty in the list API).
    No distances, so it goes by planet, then system. Landing zones are not listed because their records do not say.
000. **Nightly summary and player-reported contracts (owner request 2026-12-21, not yet live-tested).** Built on
    `session_log.py` (telemetry session log) instead of a new store: `Tracker.report` keeps contracts the player says they
    finished ("I finished the bounty contract for 25k", parsed in `session_memory.FINISHED`, returned by `conversation.handle`
    as `('finished', (title, payout))`) as `Session.reported`, the player's word, never in earned/spent; it starts a session
    when telemetry is off. Nights run 06:00-06:00 local (`night_of`). `/session-night`, `/session-week`; voice "nightly
    summary", "how much have I made tonight", "how long have I been playing", "how many contracts have I finished"
    (`copilot_voice.NIGHT`, read-only kind). "Good night" now speaks the whole night and marks it shown (`shown` in
    `session_log.json`); `Window.show_last_night` prints last night's summary once at launch. Private mode saves nothing.
000. **MFD voice help and per-ship layouts (owner request 2026-12-21, not yet live-tested).** The official 5.0 action
    list has no MFD actions (checked a published 5.0 PTU `ListTriggerableActions` dump, 191 actions), so Nexus cannot
    switch MFD pages. `mfd_layouts.py`: "switch the left MFD to shields" answers with the player's MFD keybinds
    (`keybinds.build`); "save MFD layout left shields right power [for <ship>]" saves `mfd-layouts.json`; boarding a ship
    with a saved layout shows/speaks it once (`Window.mfd_boarding`, from `proactive_tick`, advice only). Hooked in
    `Window.conversation_command` (typed and voice) and `copilot_voice.wake_command` (`mfd_help` read-only, saves need clear
    speech). If the game ever lists ids with `mfd`/`screen`, change requests fall through to the action path. Live check:
    `/actions` on the current live build for any MFD ids.
000. **Spoken pre-flight check (owner request 2026-12-21, not yet live-tested).** `telemetry_preflight.py`, routed through
    `copilot_voice.topic`/`status_answer` (so typed, wake word and follow-up all reach it, read-only, no model call):
    "run a pre-flight check" / "preflight" / "are we ready to take off" reads doors+locks (one combined state in SDK 5.0.4),
    power groups, H2/QT fuel (<25 % flagged), hull (<90 %), shields, warning lights, gear (up while landed flagged), lights,
    issues first. "are my doors locked", "is my gear down", "are the lights on" answer one item. Mission preflights and the
    player-confirmed checklist stay in `ship_preflight`; without a live frame "run preflight" falls through to that review.
000. **Trade run questions (owner request 2026-12-21, PR #60, not yet live-tested).**
    `trade_ask.py` answers "best run from here with 96 SCU" (typed, or voice via `copilot_voice.route` -> ('trade', ...)
    handled in `Window.copilot_route`) from the saved `market_cache` only: caches saved in the last 24 h, UEX reports up to
    48 h old, newest game version in them, ranked with `trade_here.search` (buy here, same body, same system). Says report
    and saved age. No SCU -> ship cargo from `ship_class`; no budget -> balance, else unlimited. `trade_here` split into
    `cached`/`search` (report output unchanged). Sync saves 8 commodities per 30 min, so coverage grows over ~12 h.
000. **Casual item value questions (owner request 2026-12-20, PR #53, not yet live-tested).**
    `item_value.py` answers "can I sell this?", "what's a P4-AR worth?", "where can I sell Quantanium?" (typed, or after
    the wake word as a read-only voice shortcut via `copilot_voice.route`) from local data only: `uex_prices` stored in
    Wiki item and ship records (newest patch only), and the commodity `market_cache` filled by knowledge sync. "It"/"this"
    reuses the last item for 5 minutes (memory only); with none, Nexus asks for the name (telemetry has no held item).
    Also `/item-value` and `/item-sell`. Item sell prices are sparse in UEX data; Wiki data can lag the live patch.
000. **Public-release prep (2026-12-20, PRs #49, #51, #54).** `scripts/licence_audit.py` audits the
    bundled dependency closure and writes `licenses/THIRD-PARTY-NOTICES.txt` (Windows build runs it before PyInstaller;
    `--strict` is the public-release gate; the Windows build runs it). Kokoro no longer uses kokoro-onnx/phonemizer/espeak-ng
    (GPL): `kokoro_g2p` (Misaki lexicon, rule tagger instead of spaCy, Nexus `LEXICON` of Star Citizen names, g2p_en GRU
    fallback from `kokoro_setup`, else letter spelling) and an in-house ONNX runner in `kokoro_voice.KokoroEngine`. UK voices
    use British pronunciation; default voice Emma (`bf_emma`, old default Heart moved once, `kokoro_emma_applied`). The build now leaves
    out PyAV (FFmpeg linked with GPL x264/x265; `voice.whisper_model_class` stubs it) and NVIDIA's `cudnn64_9.dll`. The
    installer shows `installer/INSTALL-NOTICE.txt` first (CIG terms section 4) and installs the licences. Owner decisions
    2026-12-20: Nexus's own code is MIT (`LICENSE`, SDK parts excluded); StarStrings stays despite CIG section 4. Still open:
    a real support/privacy contact (now GitHub issues). Details in [`THIRD-PARTY-LICENCES.md`](THIRD-PARTY-LICENCES.md).
    Windows build and installer passed on PR 51 (not installed on real hardware).
000. **Flight sticks (owner request 2026-12-21, PR #58, not yet live-tested).** Owner has dual VKB
    SCG Premium sticks; Star Citizen sometimes swaps js1/js2. `sticks.py` reads each stick's name and USB ids from
    `<options type="joystick" instance= Product=>` in the exported layout and the active actionmaps.xml, reports swaps
    (layout vs active, or the player's chosen left stick and js number in `sticks.json`), copies the game's console fix
    `pp_resortdevices joystick a b`, and writes a js-swapped layout copy only as a new file via a Save dialog (never
    overwrite, never actionmaps.xml). Operations > Flight sticks (`sticks_qt.py`), `/sticks`, chat phrases, launch +
    30 s actionmaps.xml mtime check (`Window.sticks_tick`), cheat sheet says Left/Right stick. Unconfirmed: when the
    game rewrites actionmaps.xml after enumerating sticks. Live check: unplug both, plug right first, start game, Reload.
000. **Comms effect, signature voice, personality packs (owner request 2026-12-20, PR #52, built on PR #51).** `voice_fx.py` (numpy FFT band-pass, presence bump, tanh drive, seeded hiss, squelch click/release; presets helmet/ship/radio/datalink (bitcrush); setting `comms_effect`, default `off` since 0.9.7), applied per sentence on the Kokoro synth thread; `Speaker.close_reply` queues the release burst after a reply's last sentence (`KokoroPlayback.end`). `kokoro_voice.BLENDS`: weighted style-vector mixes; accent follows the first part; default `nexus_signature` (Emma 0.7 + Isabella 0.3), stock Emma moved once (`kokoro_signature_applied`). `personality_packs.py`: 7 packs incl. Netrunner and Hikari (persona, voice, effect, model tone, openers, quips, good night); kb preference `pack` (missing = `nexus`, `custom` = none); `persona_lines.Voice(style,callsign,pack)` and `core.answer` prompt use it; Settings > Character > Personality pack + Hear this pack (`Window.apply_pack`, `pack_sample`). `banter.py`: jokes on request, easter eggs (sarcastic variants for pack sarcasm 2), action remarks every 4th/2nd action at banter some/lots (none around eject/self-destruct), model humour rule; kb preferences `banter` (default some) and `home` ("my home is X", `Window.banter_command`, not saved in private mode). Not tested live in game or on Windows audio.
000. **Faster answers (owner request 2026-12-20, PR #48).** Measured on the owner's PC (Ollama 0.40.25, qwen2.5:14b, Light, `scripts/measure_chat_latency.ps1`): Ollama loads a model warmed with no options at ctx 8192, so the first 4096-context chat reloaded it (~9.8 s of the 14 s); any later num_ctx switch reloads again. With a steady context a 725-token prompt takes 1.4 to 2.2 s fresh, ~30 ms when repeated, and replies stream at ~29 tok/s. Fixes: `lifecycle(num_ctx=)` for `warm_model` and the Diagnostics load button, the self-test load uses the chat context, `action_intent.model_pick` keeps the answer's context, `sprint.model_evidence` caps planning at `PLAN_PREDICT` (160). Typed replies stream into `BoundedOutput` (`beginLive`/`appendLive`/`endLive`, negative `live_token`) and, with Speak replies + Kokoro, into the same `SentenceStream` path as voice (`Window.typed_speech_stream`). Written replies get `core.WRITTEN_LEAD` (answer first). Self-test now reports first-words time and load/prompt/writing split. The Resource guard no longer switches the context of a loaded model (0.9.5).
000. **Voice-pack polish and pronunciation list (owner request 2026-12-21, not yet heard on Windows).** Every pack in
    `personality_packs.py` now has 5 openers per kind, 8+ remarks, rotating quips (`pick`), extra greetings ("Hear this
    pack" takes turns), its own jokes and its own easter-egg replies (`Pack.eggs`, keys from `banter.EGGS`, which gained
    how are you, name, origin, secret, dream, bored, scared, roast, coin/dice and more; who are you and hello stay with
    `conversation_intent`). All lines original. `pronunciations.py`: the player's `pronunciations.txt` in the data folder
    (`Name = kwon-TAY-nee-um`, or `/phonemes/` for Kokoro), phonics rules turn the spelling into Kokoro phonemes
    (`kokoro_g2p.Phonemizer.use_list`, re-read when the file changes), Piper/Windows voices get the spelling swapped in
    (`respell` in `Window.speak`). Editor: Settings > Star Citizen > How names are said (`pronunciations_qt.py`).
000. **Power plans (owner request 2026-12-21, not yet live-tested).** `power_plans.py`: travel, combat, stealth and
    mining plans by voice ("combat power"), plus power tips in `anticipation.py` (weapons powered in quantum, weapons off
    after dropping to SCM, taking fire with weapons/shields off). "Yes" within 30 s runs the tip's plan via
    `Window.run_power_plan` -> `send_chain`; nothing applies automatically (CIG no-automation). See
    [`PROACTIVE-TIPS.md`](PROACTIVE-TIPS.md). Live check: spool quantum with weapons on, say yes; check `/actions` lists
    `v_power_set_shields_on`/`v_master_mode_set_scm`.
000. **Proactive tips phase 2 (owner request 2026-12-20, not yet live-tested).** `anticipation.py` adds landing approach
    callouts (gear up, sink rate, fast; units from SDK proto comments, unmeasured), an idle nudge after 15 quiet minutes,
    reputation check-ins (`reputation.py`, player-stated ranks saved in `reputation.json`, none in private mode) and
    "stop suggesting that" / "resume tips" (`conversation.tip_request`, setting `proactive_muted`). See
    [`PROACTIVE-TIPS.md`](PROACTIVE-TIPS.md). Live check: land with gear up from 300 m; say "stop suggesting that".
00. **0.8.9 faster, natural voice (owner request 2026-12-20, not yet live-tested).** Goal: sound and respond like the AI in
    the owner's reference video. Delay found in code: a fixed 8 s capture after the wake word, the full reply generated
    before any speech, a new PowerShell + old SAPI voice per reply, Whisper on 2 threads. Changes:
    `voice_endpoint.Endpointer` (energy end-of-speech, 700 ms default, 8 s ceiling kept) polled by `Window.check_endpoint`;
    `core.answer(spoken=True, on_text=...)` adds `SPOKEN_STYLE` and caps `num_predict` at `SPOKEN_PREDICT` (220) and
    streams deltas; `speech_stream.SentenceStream` cuts them into sentences; `kokoro_voice.Speaker` / `kokoro_qt` speak them
    with Kokoro-82M (`kokoro_setup` download, explicit button, pinned SHA-256, GitHub hosts); `voice_latency` timings in
    Diagnostics; co-pilot start pre-loads Kokoro and, with "AI on its own GPU", the Ollama model (30 m keep-alive);
    Whisper threads 2/4 (gameplay/desktop). Kokoro text-to-phoneme is `kokoro_g2p` (no GPL code, see item 000). Whisper stays on the CPU: CTranslate2 GPU is CUDA-only.
    Live check: Diagnostics > Voice timings after a few wake-word questions; aim for under 3 s from end of speech to
    first word.
0. **0.8.8 (PR #32, not yet live-tested):** wake-word speech now reaches the deterministic co-pilot handlers
   (`copilot_voice.wake_command`) instead of being dropped by `game_input_policy.background_allowed`; dropped speech
   is explained in the output; co-pilot mode speaks alerts and replies while the listener only waits for the phrase
   (`Window.wake_listening_only`, `conversation_busy`); Nexus cutting off its own speech no longer shows "Speech failed";
   the game action list loads once when telemetry frames arrive (`auto_list_actions`); and the DPAPI passphrase store
   from PR #31 is now actually used by `ask_telemetry_passphrase` (it was added but never wired in). Re-run P04, P12,
   P15, P16 and P33 to P36 in game.
1. **Fix the 11 failed play-test steps** (P04, P11, P12, P13, P15, P16, P25, P33 to P36). Each has the owner's note and a
   triage lead in `PLAYTEST-RESULTS.md`. Most likely first: the window's action list is empty until a plain `/actions`
   runs (P15, P16, P35), and wake word to follow-up gives no answer in co-pilot mode (P04, P33 to P36).
2. **Finish the play-test**: 12 steps (P18 to P24, P26 to P30) are still "not run". The checklist now has 59 steps:
   P37 to P59 cover the features from PRs 40 to 59 (voice, packs, always listening, pre-flight, power plans, tips,
   MFD, sticks, item value, blueprints). Fixed fails (`playtest.RETEST`) show as RETEST until run on 0.8.8 or later;
   voice steps save the `voice_latency` timings measured while open; **Export report** gives a scrubbed Markdown
   report (`reports/Nexus-playtest-report-*.md`, Desktop, clipboard) to paste into the project thread. Also follow up the self-test
   observations (no weapon-fire or targeting ids in the game's list; "AI on its own GPU" was off).
3. **Always-on wake phrase (owner request 2026-12-20).** Implemented in this pass:
   - Manual Arm wake / Arm (10 min) / Disarm / Hold to talk buttons removed from the Command deck.
   - Co-pilot mode keeps the wake listener re-arming continuously (deadline refreshed while the mode is on).
   - Wake-origin status questions ("how's my fuel", "status report", etc.) now force a telemetry answer even if the general background filter would discard them.
   - Docs and HANDOFF updated. "No audio is saved" unchanged.
   Remaining: full live verification of the wake-to-follow-up path on Windows with a real mic.
4. **Remember the telemetry passphrase (owner request 2026-12-20)** across Nexus updates and game sessions.
   **Implemented:** `sc_copilot/passphrase_store.py` uses Windows DPAPI (`CryptProtectData`/`CryptUnprotectData` via
   `ctypes`) to store the passphrase encrypted for the current user in `telemetry_passphrase.dpapi` under the data
   dir. `ask_telemetry_passphrase` loads it automatically when present and valid; a Forget button clears it.
   CLAUDE.md and THREAT-MODEL.md updated to record the owner decision (reverses "memory only"). Scrubbing in reports
   unchanged. Unit tests in `tests/test_passphrase_store.py`.
5. **Stealth / signature advice (owner request 2026-12-21, not yet live-tested; no version bump, ships in the first release
   after 0.9.13).** `signature_ask.py` answers "how do I stay hidden", "how stealthy is my ship" and "what is EM signature".
   SDK 5.0.4 has no signature or contact fields, and the Wiki records were still 4.10.3 data. The 5.0.0 patch notes list no change
   to how signatures work (only that disabled ships now drop EM to zero). No detection distance: the only formula found is from
   2024. Readings that would confirm it, Sabre Raven, HUD signature numbers shown:
   (a) IR/EM/CS sitting still with everything on, against 3,774 / 12,595 / up to 7,528;
   (b) EM with weapons off, then shields off too; (c) all three before and after stealth master mode, set by hand if
   the ship has it: the owner's 0.9.14 action list (Apollo Medivac) has no `v_master_mode_set_stealth`, and "stealth power" says so;
   (d) CS seen by another ship from the nose, side and top (expected 1,882 / 5,495 / 7,528; which axis is which is inferred);
   (e) IR at rest and at full throttle. If (c) or (e) show a clear effect, add it to `ACTION`.
6. Known gap: alert speech is held back while the wake listener is armed, so co-pilot mode speaks ordinary alerts rarely.
7. The partial-feature backlog in [`REMAINING-FEATURE-GAPS.md`](REMAINING-FEATURE-GAPS.md) and
   [`FEATURE-CLOSURE.md`](FEATURE-CLOSURE.md).

## Gotchas not obvious from the code

- **Docs parsed by tests.** `docs/PLAYTEST.md` is generated from `sc_copilot/playtest.py` (`STEPS`). After editing
  steps run `python -m sc_copilot.playtest > docs/PLAYTEST.md`, or a test fails. Feature status totals are hardcoded in
  `scripts/acceptance_packet.py` (`EXPECTED`), `tests/test_acceptance_packet.py` and `tests/test_consolidation.py`;
  adding a Planner entry also means bumping counts in `tests/test_consolidation.py`.
- **Bump `VERSION`** in `sc_copilot/release.py` for every release, so self-test and bug reports identify the build.
- **Windows build:** append a one-line test note to `.github/build-request.txt` in feature commits; the Windows workflow
  runs on pushes to `main` that touch it (or on manual dispatch).
- **Qt tests on Linux** need `apt-get update && apt-get install libegl1 libgl1 libxkbcommon0 libfontconfig1 libdbus-1-3`
  plus `pip install PySide6`; without them about 47 Qt tests skip, and CI's `--max-skips 0` would fail.
- **Telemetry protos** come from the `cig-oss/starcitizen-sdk` GitHub release (SDK 5.0.4). They carry no kill events and
  no target/lock data. Regenerate `official_schema.py` with `scripts/build_official_schema.py`.
- **Knowledge DB** is downloaded at runtime from `api.star-citizen.wiki` and `starcitizen.tools` (nothing bundled, for
  licensing). Those APIs need a User-Agent and repeat rows under OFFSET paging; see PR #5.
- **Whisper** runs on CPU (int8). Systran `base.en`/`small.en` ship no `preprocessor_config.json`; that is fine.
- Fake Ollama servers in tests bind `127.0.0.1:11434` and skip when something already listens there. So run
  `run_tests.py --shard` parts on separate machines (as CI does), never as parallel processes on one PC.
- **Windows CI is sharded** (3 runners, `run_tests.py --shard N/3`): one job took 5.5 to 9 minutes; in the container the
  3 shards took 34 to 41 s each against 234 s for one process, because desktop-window tests slow down as windows pile up.
- **Diagnostics > Run self-test** fills P03, P08, P14, P17, P31 and P32 and saves a scrubbed report to
  `DATA/reports/Nexus-self-test-<stamp>.json` (a copy also goes to the Desktop). Ask for that file when debugging.

## Pull request history

| PR | What it added |
|---|---|
| 1 | CLAUDE.md, rename to Nexus, README cleanup, legacy prototypes removed |
| 2, 5, 13 | Full offline knowledge database, acquisition fixes, live progress |
| 3 | Official CIG telemetry client, alerts, confirmed game actions |
| 4 | CI on every push and PR, coverage floor, smoke tests |
| 6 | Feature checklist refresh, `Retired` status |
| 7 | Second-monitor glance strip, glance view (Ctrl+G), remembered placement |
| 8, 9, 12 | Combat watch, trade-from-here, travel watch, HangarXPLOR import, CCU pricing, session debrief |
| 10, 14, 15 | Local AI setup, chat game actions, co-pilot mode, AI-on-second-GPU, queued questions |
| 11, 16 | Play-test checklist, Report bug, one-click self-test |
| 17, 21 | StarStrings installer, patch-day helper |
| 18 | Ship controls cheat sheet from exported keybinds |
| 19, 20, 22, 23 | Trade loops, refinery timers and rock values, session earnings, voice reminders |
| 24, 25, 26 | Whisper download and fixes, voice on by default (0.8.5, 0.8.6) |
| 27, 28 | Refused action ids listed, then all game-listed actions allowed with confirmation (0.8.7) |
| 29, 30 | Handoff notes, play-test results, bug reports saved to the Desktop |
| 31 | Always-on wake listening, DPAPI-encrypted telemetry passphrase |
| 32 | Co-pilot voice, alerts and actions fixed; requested actions run without a second confirmation (0.8.8) |
| 33, 36, 47 | Proactive tips (arrival, contract steps, low fuel), then landing callouts, idle nudge, reputation, "stop suggesting that" |
| 34 | End-of-speech detection, streamed replies, local Kokoro voice (0.8.9) |
| 35 | Callsign, session memory with undo, spoken clarification, multi-part commands |
| 37, 41, 43, 50 | Knowledge base downloads when missing and refreshes at launch; blueprints; parallel downloads |
| 38 | Update check points at the renamed Nexus repository |
| 39 | Events button, shields CAUTION and glance size play-test fixes |
| 40, 41, 44 | AI on its own GPU by default, wake phrase "copilot", telemetry passphrase prompt and auto-connect |
| 42, 45, 46 | Live displays (Ship, Quantum, Body, Status, Tools) in the Command deck; mining gadgets, blueprint unlocks |
| 48 | Faster answers: streamed typed replies, no 10 s model reload |
| 49, 51, 54 | Licence audit, GPL-free Kokoro (Misaki, British, Emma), MIT licence |
| 52, 64 | Comms effect, personality packs, banter; more pack lines, easter eggs, pronunciation list |
| 53 | Casual item value and selling questions |
| 55 | Spoken pre-flight check from telemetry |
| 56 | Always listening without a wake word |
| 57 | Power plans (travel, combat, stealth, mining) |
| 58 | Flight stick left/right (js1/js2) swap detection and fix |
| 59 | Voice MFD help and per-ship MFD layout reminders |
| 60 | Trade run questions from saved prices |
| 61 | Nightly session summary, player-reported contracts |
| 62 | Guided play-test: new steps, re-test marks, voice timings, report export |
| 63 | Windows CI tests split into 3 shards |
| 66 | 0.9.1 fixes for speech replay and offline telemetry diagnostics; 0.9.2 searchable Operations sections, seat summary, larger text |
| 67 | 0.9.3 starter and cargo ship questions answered from ranked ship records |
| 68 | 0.9.4 glance view and tile size by voice; refuel stops from saved location records |
| 69 | 0.9.5 missions or trade, trip refuel stops, ship and weapon rankings, station services, claims, contracts by activity; missing item types and inner ship ports downloaded; no guard reloads |
| 70 | 0.9.6 event calendar, player deals and transfer plans, org operations, base material projects; insurance claim answer corrected |
| 71 | 0.9.7 comms effect off by default, saved effect switched off once; waiting for speech no longer counts as recording |
| 72 | 0.9.8 destructive game actions always confirmed and matched only by explicit words |
| 73 | 0.9.9 dropped voice questions, spelled-out words, in-universe answers without openers, repair stops, lore evidence |
| 74 | 0.9.10 automatic pull-up and proximity warnings; landing gear and flight warning results recorded |
| 75 | 0.9.11 combat callouts on by default, power advice, downed/death/respawn lines |
| 76 | 0.9.12 combat coach: dogfighting tips and basics for a new pilot |
| 77 | 0.9.13 voice training, vocabulary and scheduled checks work in co-pilot mode |
| 78 | Security and reliability review: safe file saving, single instance, visible errors, telemetry recovery |
| 79 | 0.9.14 displays that follow the situation, with fades, pinned views and reduced motion |
| 80 | Stealth and signature answers from ship records and live power states |
| 81 | Answer check: 43 common questions with known good answers, and fixes for the wrong ones |
| 82 | 0.9.15 "stop talking" while Nexus speaks, and a notice with a start button when Ollama is off |
| 85 | 0.9.16 urgent, calm and light delivery, with recorded acted warnings |
| 92 | Jokes and lines after a death stay in the everyday voice |
| 83 | Ship-state questions answered from live telemetry; a question can never set off an action |
| 84 | Interface and animation polish: gliding displays, compact header with a state mark, live display in glance view |
| 88 | Left-out "no" and zero readings (air, fuel, boost, speed, vitals, lights, weapons) read as such when their block arrived |
| 91 | Safe saving for key bindings, sticks, pronunciations, patch day, sync presets and StarStrings settings |
| 96 | Memory between play sessions, with a list to change or delete |
| 93 | How to fight one ship, from its record and the ship being flown |
| 89 | One session plan: contracts, trade runs, travel time and refuel stops |
| 86 | Stealth power says to switch stealth mode by hand when the ship lists no action |
| 90 | Where to buy gear, and questions about organizations |
| 99 | Traffic controller: a second crew member with their own voice, for landing calls and hangar news |
| 97 | Write your own co-pilot character: name, backstory and attitude |
| 94 | 0.9.17 release with PRs #88 to #93 |
| 95 | Reactions to what happens in play, and the live read-only game log |
| 98 | 0.9.18 release with PRs #95 to #97, and test windows freed after each test |
| 100 | 0.9.19 release |
| 101 | Corrected answers from the first answer check on the owner's PC, and more records in each prompt |
| 111 | Switches for what each crew member can do, everything on by default |
| 112 | Day or night, local time, sunrise and sunset at places in Stanton, from a sunrise or sunset the player reports |
| 106 | Money log: every wallet change kept between sessions, and what the player says it was for |
| 104 | Your own crew: members with a name, voice and job, called by name or job |
| 102 | 0.9.20 release, and kill callouts said even when their sound starts slowly |
| 103 | Settings rebuilt with a side menu, search, cards and switches |
| 105 | Main menu on the left, message cards in the chat, and matching cards on every page |
| claude/radio-chatter-and-sounds | Radio chatter between other ships and the crew, and the player's own sounds on events |
| 107 | 0.9.21 release |
| 108 | Questions in the player's own words, and follow-ups |
| 109 | Stick, throttle and mouse buttons for talk and stop talking |
| 110 | Radio chatter and the player's own event sounds |
| 113 | Wingman's smaller settings: keys, devices, game folder, own words, privacy |
| 114 | Open questions through the player's own ChatGPT plan |
| 115 | Colour themes and a light look |
| 117 | Asking about a screenshot, read by a picture model on this PC |
| 116 | Voices made from the player's own recording |
| 118 | 0.9.22 release |
| 119 | 0.9.23 release |
| 120 | Own phrases, music control by voice and crew faces |
| 121 | Spoken replies start sooner |
| 122 | Fixes for sound devices, own voice, big crews, update notes, sticks and ChatGPT |
| 123 | ChatGPT may work out new wordings, off by default |
| 125 | Long first sentences start with their first part |
| 124 | 0.9.24 release |
| 126 | Web search through the ChatGPT plan, off by default |
| 127 | Nexus updates itself from the public Releases page |
| 128 | 0.9.25 release |
| 129 | More answers from the records: places, mining, ships by maker and budget, armor, how-to notes |
| 130 | Long sessions: lost sound devices, game restarts, telemetry past 24 hours |
| 131 | The crew's own Settings page, and fixes for cut-off buttons |
| 132 | Combat coach for beginners: sooner, less repetition, a lesson after a death |
| 133 | Better understanding of loose wording, misheard names put right, room talk ignored |
| 134 | 0.9.26 release |
| 135 | Follow-ups after a recommendation, and questions wrongly taken for room talk |
| 136 | Bug hunt over 0.9.24 to 0.9.26 |
| 137 | 0.9.27 release |
| 138 | StarStrings notes kept out of contract names |
| 139 | Knowledge updates that failed after changes on the wiki (lifeforms, commodities, comm links) |
| 140 | Knowledge kept in memory while Star Citizen runs |
| 141 | Corrections from the second answer check, fewer closing quips |
| 142 | The local AI stays loaded while Star Citizen runs |
| 143 | 0.9.28 release |
| 144 | One combined StarStrings text pack: stats, crafting recipes, part labels |
| 145 | 0.9.29 release |
| 146 | Ship and part stats from a file |
| 147 | 0.9.30 release |
| 148 | More ship gun totals from a stats file |
| 149 | 0.9.31 release |
| 150 | Wide-screen layout and less small print |
| 151 | 0.9.32 release |
| 152 | Knowledge downloaded again only when the game version changes |
| 153 | One button to update all knowledge |
| 154 | Short ship picks from the records, and corrected money, med bed and interdiction notes |
| 155 | 0.9.33 release |
| 156 | Saved lore read again once a month |
| 157 | FPS gear and armor figures from the game files |
| 158 | Any ship or item figure read from the records |
| 159 | /ship and /loadout find names again after a stats file is loaded |
| 160 | Update checks on their own Settings page |
| 161 | 0.9.34 release |
| 162 | Loadout page |
| 163 | Nexus's own icon |
| 164 | Two card columns on wide screens |
| 165 | 0.9.35 release |
| 166 | Saved files safe when held by another program; pinned release build |
| 167 | Voice commands and status questions from real play |
| 168 | Lighter beside the game, quicker AI start |
| 169 | Answers with 5.0 stats loaded; self-update check |
| 170 | Outfit page with item pictures |
| 171 | Cockpit pull-up voice, speech fixes, quieter radio chatter |
| 172 | Knowledge download progress and weekly updates |
| 173 | Performance record switch |
| 174 | No screen nudging at start-up |
| 175 | Ship remarks on boarding |
| 176 | 0.9.36 release |
| 177 | 3D view page for converted ships and outfits |
| 179 | Tier 1 med bed answer corrected |
| 178 | 0.9.37 release |
| 180 | Installed folders renamed to Nexus |
| 181 | Banner stops jumping; CrimeStat on every tab |
| 183 | Injuries by body part |
| 184 | 3D view as a character panel |
| 185 | Beginner how-to answers |
| 182 | 0.9.38 release |
| 186 | Everyday ship questions from the records |
| 187 | Tabs fill the window; Text panel button |
| 188 | Black box for recent ship damage |
| 189 | 0.9.39 release |
| 190 | Med bed and bed logout answers |
| 191 | 0.9.40 release |
| 192 | Long voice check |
| 193 | Performance record on by default |
| 194 | 0.9.41 release |
| 197 | Fleet summary, loadout shopping list, gun damage against armor |
| 198 | Scan signature, load value, crew split and blueprint list answers |
| 195 | 0.9.42 release |
| 196 | Hangar timer, server status, settings backup |
| 197 | Fleet summary, shopping list, guns against armor |
| 198 | Mining and money answers, blueprint list |
| 200 | Best refinery answers |
