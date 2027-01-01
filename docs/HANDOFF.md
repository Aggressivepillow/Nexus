# Handoff notes

State of Nexus as of 2026-12-31, written so another assistant (or person) can carry on with **no access to earlier
conversations, notes or files**. [`CLAUDE.md`](../CLAUDE.md) holds the rules and the module map; this file holds the
state, the owner's decisions and what is still open. What each release changed is in `sc_copilot/whats_new.py` and on the
GitHub Releases page; older detail is in this file's Git history (`git log -p docs/HANDOFF.md`). Replace outdated text here,
do not add a section per release.

This repository is public. Never put names, e-mail addresses, local paths, device ids or secrets in it.

## Start here

1. Work from the latest `main`. Before building something new, read "Owner decisions" and "Ruled out or on hold".
2. **Current version: 0.9.86** (owner request 2026-12-31, "nexus itself I want running from ram so it's fast"): the unpacked records load when
   Nexus opens instead of when the game does, `stay_resident.Hold` asks Windows not to page Nexus out (given up below 2 GB free), and the
   database is read with `mmap_size`. Measured on a Windows CI machine with made-up records of the owner's size, no game: eight questions 1.9 s before,
   0.7 s after; under memory pressure the hold kept its size and without it Nexus shrank to a third. Not measured on the owner's PC. 0.9.85 (owner request 2026-12-31, "make sure it's always running"): the model on its own GPU stays loaded the whole
   time Nexus is open. `MemoryKeeper.keep_ai` asks Ollama every 30 s, renews the stay and loads it again when it is gone (not after an unload by hand,
   until it is used again). The cause of the unload in game was a spoken remark sent with the light profile's `keep_alive` 0; a new caller of the model
   must pass `DEDICATED_KEEP_ALIVE` when `ai_own_gpu`. Every request that can load it also sends `core.LOAD_OPTIONS` (`use_mmap` false), because free system
   memory fell 6 to 9 GB with the model loaded; the gain is not measured on the owner's PC yet: compare a new performance record. 0.9.84 (owner request 2027-01-01): the WASTED death screen was redrawn to match other games' screenshots
   the owner showed (drawn by Nexus; white on deep red or red on a grey veil), and "Choose my WASTED sound" / "Choose my YOU DIED sound" copy
   their own files into `DATA/death_sounds/`; with a WASTED one the word lands `death_screen.HIT` (2.4 s) in, timed to their recording. Look "Only WASTED and YOU DIED" leaves out the funny ones. Their sounds
   and any other game's art or font stay out of the repository and installers, although they asked for the WASTED one to be added:
   they are not ours to publish. Not tried on Windows or in game. 0.9.82: a second Hikari voice, `hikari_japanese`, beside the unchanged default; its
   own pitch and phrasing are in `kokoro_voice.MANNERS`. 0.9.81 (owner report 2026-12-31): the title bar of the main window stays on the screen
   (`Window.keep_title_reachable`); checked on Linux with Qt, not on Windows. 0.9.80 (owner request 2026-12-31): Hikari is Japanese American, with a mostly Japanese voice blend,
   a light accent (`japanese_accent.py`) and new lines. A strong Japanese accent was merged first and its release stopped:
   the owner wanted Japanese American. Rendered on Linux and checked with speech recognition, not by ear. 0.9.79 tidied the pages: a new button
   that is not for everyday use goes in with `button(kl.more(),...)`.
3. **Next step:** nothing approved. Collect the owner's results listed under "Open work".

**Offered to the owner and not approved** (do not build without a yes): a tablet or network view of the HUD (needs a network
listener, which the security rules forbid, and changes the "no phone or second PC" decision); a "glance" layout for the HUD;
a "got him" phrase for a kill sound.

## Working with the owner

- One person uses Nexus, on Windows 11 with PowerShell 7 and GitHub Desktop. Defaults can suit them. They know IT and
  cybersecurity well and are new to software engineering and to Star Citizen combat. Explain in short, plain words.
- They talk to Nexus with open listening (no wake phrase) and keep it on a second monitor (3440 x 1440).
- They like much work done in one go, without routine questions.
- **Merging and releasing:** standing yes since 2026-12-22 ("auto merge please") to merge finished work once every
  check passes, and since 2026-12-23 to publish installers on the public Releases page. Big changes in direction,
  new expenses, destructive or irreversible steps still need a question first.
- A check mark in CI is not a result from their PC. Say which was which.

## Where things stand

- **Hearing** (the owner's PC, 2026-12-27, computer-spoken sentences, so their own voice will differ): OpenAI heard 162 of 204
  game names, Whisper 134 on the same sentences, at 0.6 s against 0.3 s; Gemini about 127 of 170, cut short by its free limit.
  OpenAI was recommended; which one they use is not recorded.
- **Long voice check** (0.9.59, 8,869 of 9,918 passed): about 970 of the 1,049 misses replay as fixed since 0.9.62. The rest is
  too garbled to guess.
- **Ship commands:** the live action list has one close-all-doors id and no ramp id, and separate on and off ids for lights and
  LAMP. No countermeasure launches appeared among 190 live actions, hence the optional countermeasure keys. "Max shields"
  sends one held `_increase` action (repeated presses would be a macro under CIG's terms).
- **Knowledge:** the database keeps older game versions beside the newest by design; `superseded.py` hides them from present-game
  lookups. The Comm-Link archive outgrew the whole-category transfer limit, so it syncs article by article.
- **Installed:** the owner has run Nexus up to at least 0.9.72 on their PC. Those results cover voice, answers and the self-test;
  very little else has a result from their PC or from the game.

## Owner decisions

| Date | Decision |
|---|---|
| 2026-12-18 | App is **Nexus**, personal use only. Keep `AppId=SC-CoPilot-AI` so an install stays an upgrade. |
| 2026-12-18 | Only CIG's official local telemetry API for game data and actions; actions only when the player asks. No automation, loops or timers. The local model may only propose an action id. |
| 2026-12-19 | Combat, targeting and destructive actions unblocked. Voice on by default, co-pilot mode at launch. |
| 2026-12-20 | Actions run at once, except self-destruct, eject, emergency exit and jettison (always "confirm action") and model-picked ids. No wake word by default. |
| 2026-12-20 | Nexus's code is MIT. No GPL code; GPL projects are for ideas only. StarStrings stays despite CIG terms section 4. |
| 2026-12-21 | Answers start with the answer, stay in-universe (never "the game"), no openers like "Lovely". Comms effect off. |
| 2026-12-22 | Wingman AI is the model for how Nexus should feel. Read `Game.log` live, read only, on by default, with a switch and a note that CIG has not approved it (the owner was told the risk and kept it). |
| 2026-12-22 | No rule-breaking, no overlay, no phone or second PC. Cloud AI only on the owner's own plan (ChatGPT sign-in, off until used). No Claude plan login (Anthropic does not allow it in other apps). |
| 2026-12-23 | Nexus may update itself: it asks first and installs only when the owner agrees. Web search on the ChatGPT plan approved (its own switch, off by default). |
| 2026-12-23 | A separate add-on may read **unencrypted** game files on the owner's PC, game closed. **Decrypting is not approved.** Extracted data stays on their PC. |
| 2026-12-23 | Keep the warning voice as chosen (clean Bella for "Pull... Up" and altitude) and the pauses between sentences. Radio chatter off by default. No "unofficial fan project" or "audio is not saved" small print in the window. |
| 2026-12-24 | Folders named Nexus. Performance record on by default. |
| (preference) | Dark grey with lilac accents. Keep AI, speech and voices off the card that runs the game. |
| 2026-12-27 | Diagnostics > Track final AI request timings is on by default (owner request "turn on track final ai timings default"); memory only, off in private mode, turning it off is remembered. Not tried on Windows. |
| 2026-12-27 | Change to "no overlay" (2026-12-22): the owner asked for a death screen over the game. Only an ordinary click-through window with an off switch; injection, game memory and screen reading stay ruled out. |
| 2026-12-27 | Enable the thinking sound by default. |
| 2026-12-27 | HUD: no social part. Markers stay on the PC and nothing is sent to other players. |
| 2026-12-27 | Clock times are 12-hour US Eastern (`eastern.py`); saved records and exports keep their formats. |
| 2026-12-28 | "Close ramp" and "close rear ramp" close every exterior door. Countermeasure keys may stay on across restarts. |
| 2026-12-29 | Loadout opens the native fitter; the official Erkul site is an optional separate browser. No data copying, no shared sign-in. |
| 2026-12-31 | Nexus stays public. Private code with builds on their own machines was prepared and dropped (#241 to #244). |
| 2026-12-31 | Tidy-up approved: rare buttons under Advanced, plainer names, a 20-sentence speech comparison, and deleting the merged branches (the owner runs a script for that). |

## Ruled out or on hold

- New desktop profiles start with H for decoy and J for noise. Existing profiles keep their settings. The Countermeasure keys dialog can turn the keys off now and at startup. One mapped tap per direct clear spoken request.
  Switch changes Nexus selection only. No automatic repeats, counts, timed holds or sequences. Verify focus and bindings manually.
- **Ruled out:** other simulated key presses, overlays inside the game (the death screen window is the one exception, 2026-12-27), reading game memory, screen reading, phone or second-PC apps,
  decrypting game files, copying Erkul or SPViewer data (no permission; Erkul's terms forbid it), GPL code, using an
  unofficial sign-in, anything that acts in the game without the owner asking.
- **On hold until CIG says it is allowed:** saved phrases that run several game actions (macros), and timed pauses. CIG's
  SDK licence section 4 bans undefined "prohibited macros"; its telemetry guide says not to send actions on a timer.
  A draft question to CIG was offered to the owner and not sent. Built-in power plans (up to 3 actions) carry the same
  doubt, and the owner knows.
- **Needs a yes first:** a code-signing certificate (costs money), an Anthropic or other API key, a new free account.
- **Asked for and not built:** Spotify or TIDAL control beyond search (Spotify needs Premium and a developer app; TIDAL has no
  remote control), StarHead data (no public API terms found), plug-ins and MCP servers, other AI services for the thinking.
  The owner does not want Stream Deck, macOS, Linux or other games. Questions about a screenshot were removed on their word.

## Open work

### Known faults
- The folder-rename step of the Windows build has hung twice (35-minute limit). Cause unknown; a re-run passed.
- The local model calls Lorville "the capital of Hurston", which the records do not say. It also repeats some mistakes
  whatever the prompt says; answer those from the records without the model, as for med beds.

### Dates to remember
- None for the upgrade check any more: its 0.8.0 installer is kept in the pre-release `upgrade-test-0.8.0`. Don't delete that
  release, and keep it a pre-release: Nexus asks for the latest full release and must never be offered it.
- Now that the Wiki has 5.0.0 records, recheck the mining lists, how-to notes,
  place names and Nyx answers. Review `event_calendar.USUAL` yearly and `base_plan.STATUS` when CIG ships base building.

### Ask the owner for
- Verify Flight Ready and exterior door response from the pilot seat, including the ramp. The live catalog was checked
  read-only. Voice dispatch was simulated. Check the varied boarding welcome with speech on.
- Verify countermeasure behavior in a live cockpit. Automated tests simulate input only. The owner deferred the VKB plug-in test.
- Check live shield rings on a schematic hull in-game. No game actions in local testing. Verify charts after patches.
- Owner chose native fitting by default and the official Erkul site as an optional separate browser. No data copying or shared credentials. Use original measured schematics where an exact local model is absent. Keep Quick 3D and unused QML plugins out of the package.
- Check spoken ship variants, yaw versus roll and outpost names with a real microphone on 0.9.74.
- Listen for the cue on typed and spoken questions, then turn it off, save settings and restart to check the opt-out.
- Verify that Comm-Link coverage advances in the installed 0.9.73 build, including after restarting.
- A try of the HUD window (with a real `/showlocation`), the death screens of 0.9.78, Eastern times and crime phrases
- A `Game.log` with a purchase and a sale (the trade wording comes from public tools)
- Performance tab and live test results in the game
- Installing StarStrings from Diagnostics, and the shield hologram in a Gladius or Arrow
- A `Game.log` from a session with two or three hauling contracts (checks the stop list)
- Diagnostics > Long voice check again (about five hours since 0.9.59), and a `Nexus-performance-<date>.json` after playing
  (also for where the 5 s of an AI-model answer go).
- Whether voice still works right after an update (the 0.9.42 fix), and whether 0.9.44 moved the program to
  `Programs\Nexus`.
- Diagnostics > Check answers on their model (med bed, bed logout, landing and money notes were fixed after their last run).

### Not yet tried on the owner's PC or in the game
- **0.9.81:** whether the top of the window shows after a restart, and after un-maximizing.
- **0.9.82:** the second Hikari voice on their PC. They liked both voices in samples.
- **0.9.79:** the Advanced parts, new button names and shorter speech comparison.
- **0.9.52 to 0.9.57:** shield hologram, extra StarStrings labels, trade log wording, AI picks, apps and files,
  ElevenLabs voice and drawn faces, Windows OCR of a contract screenshot, sending a UEX price report.
- **0.9.58 to 0.9.71:** Performance tab and live test, "max" power hold, crime phrases, death screen (over the game and
  on real death events), HUD window and missile warning, newest-version lookups, Eastern times, the dropped-connection
  fix.
- **Voice and sound:** misheard-word fixes, "say that again", speed and volume by voice, to-do list, warning voice and
  resumed answers, the "proximity warning" tail-gap fix (inferred cause), own-voice recording, stick and mouse talk
  buttons while the game has focus, a headset plugged in while Nexus runs, music control.
- **Telemetry and log:** ship voice commands (countermeasure ids come from community lists), injuries by body part
  (log wording from public tools), black box, reactions and combat coach timing, pull-up and proximity thresholds,
  stealth advice (needs Sabre Raven HUD readings: signatures at rest, with weapons and shields off, at full throttle,
  and which cross-section number is which side), money log, blueprint "Received Blueprint" message.
- **New pages and tools:** Outfit page with real pictures, 3D view with their converted models (armor swapping), Text
  panel, hangar timer and server status, settings backup and restore, best refinery, fleet summary and shopping list.
- **Online:** ChatGPT sign-in, understanding and web search (only against a stand-in).
- **Older play-test:** failed and not-run steps are in [`PLAYTEST-RESULTS.md`](PLAYTEST-RESULTS.md).

### Missing features (four comparisons with other Star Citizen tools, 2026-12-24)
Nothing here is approved as the next job; the owner asked for the comparisons and most of each list is unbuilt.

- **Ship, gear and fleet tools:** several saved builds per ship compared side by side; power use and signature that
  follow part changes; a clearer two-ship comparison; weapon attachment and time-to-kill detail (the records have no
  head or limb figures); a cargo grid picture; a paint finder.
- **Trading and mining tools:** a Wikelo material planner; a crafting shopping list across blueprints.
- **Voice and companion apps:** lower the game's volume while Nexus speaks (needs their PC to test); spoken crew payout
  split including the transfer fee; magazines and consumables left, from `Game.log`; one hauling route (as above).
- **Map and utility tools:** star maps and surface navigation (telemetry gives no position), org websites, editing
  `user.cfg` for performance.
- **Older lists:** [`REMAINING-FEATURE-GAPS.md`](REMAINING-FEATURE-GAPS.md), [`FEATURE-CLOSURE.md`](FEATURE-CLOSURE.md).
- Ideas once discussed, not approved: a Codex browse page, blueprint planner work, pictures on the Loadout page, voice
  cloning beyond the current own-voice feature, Whisper vocabulary hints to cut mishearing (today they force a typed
  review), how-to notes for changing armor, attachments, surrendering and hovering.

## Releasing

1. One branch from `origin/main`. Finished branches are merged into it (merge commits, never a force-push).
2. Bump `VERSION` (`sc_copilot/release.py`), `installer/SC-CoPilot.iss` and the README status; add the player's notes to
   `whats_new.NOTES`; append a line to `.github/build-request.txt`; run
   `python -m sc_copilot.playtest > docs/PLAYTEST.md`; update this file.
3. Run the checks in `CLAUDE.md`, open a pull request, merge when the four CI checks are green.
4. The Windows build on `main` (about 20 minutes) publishes `v<VERSION>` to Releases. **Every version on `main` is
   offered to the installed Nexus, and a published version is never replaced**: batch finished work, and fix a bad
   release with a new number. Docs-only changes need no version bump.

Good to know:
- The installer is unsigned. Chrome has blocked some downloads as "dangerous" (0.9.8, 0.9.13) and let others through.
  Never suggest switching off Chrome or Defender protection; the in-app update avoids the browser.
- The repository is public, so its Actions runners are free. The private add-on repository's Actions use the account's
  allowance, which was used up as of 2026-12-23 (until the 11th of the following month, per the owner).
- A cloud session gets 403 on deleting branches and on creating or editing releases: the owner does those.

## Where things are

- **Code and releases:** this repository. **Game-file add-on:** the owner's private repository `nexus-RDR` (its `main`
  builds `Nexus-RDR.exe`; branch `3d-models` has the model conversion scripts). Never commit game data, extracted
  files or converted models to this repository; never bundle `cgf-converter` (GPL-2.0).
- **On the owner's PC:** program in `%LOCALAPPDATA%\Programs\Nexus` (still `SC-CoPilot` until updated to 0.9.44); data in
  `%LOCALAPPDATA%\Nexus` (knowledge database, settings, logs of Nexus, `models`, `reports`). After a game patch:
  run `Nexus-RDR.exe` with the game closed, load its file on the Knowledge tab, install StarStrings again.
- **Data sources:** `api.star-citizen.wiki`, `starcitizen.tools` and `media.starcitizen.tools` (Wiki), `api.uexcorp.uk`
  (prices and refineries), Hugging Face (speech model). A cloud session needs these hosts allowed to test with real
  records; downloading everything takes about 10 minutes.

## Testing notes and gotchas

- **Docs parsed by tests.** `docs/PLAYTEST.md` is generated from `sc_copilot/playtest.py`. Feature status totals are
  hardcoded in `scripts/acceptance_packet.py` (`EXPECTED`), `tests/test_acceptance_packet.py` and
  `tests/test_consolidation.py`; a new Planner entry also changes counts in `tests/test_consolidation.py`.
- **Qt tests on Linux** need `libegl1 libgl1 libxkbcommon0 libfontconfig1 libdbus-1-3 iproute2` and PySide6;
  otherwise they skip and CI's `--max-skips 0` fails.
- Fake servers in tests use fixed ports (`127.0.0.1:11434` for Ollama). Run test shards on separate machines, or each
  under `unshare -rn` with the loopback up and proxy variables unset (else `test_chatgpt` can hang). Desktop-window
  tests slow down badly as windows pile up, so sharding helps a lot.
- Windows CI differs from Linux: a closed loopback port takes over 1 s to refuse, and fonts are about 1.2x wider.
- Telemetry (SDK 5.0.4) has no kills, targets, position, signature, pips, selected countermeasure, carried items or
  damage cause. Say so, never guess. A false flag or a zero may be left out of a frame (`flight_fields.DEFINITE`);
  build telemetry tests from real frames (`RealFrameTests`). Regenerate `official_schema.py` with
  `scripts/build_official_schema.py`.
- The Wiki APIs need a User-Agent and repeat rows under offset paging. "Operation failed: ValueError" on a knowledge
  update usually means the Wiki changed something Nexus refuses; run that target against the live Wiki to see it.
- The answer model can be run in a cloud session (Ollama plus a Qwen2.5-14B Q4 file, about 35 s a question on CPU).
  Do that before asking the owner for a run, and read every reply against the records: a pass is not proof. Examples in
  a prompt get copied, so say what to do without quoting the bad phrase. When an answer was wrong, add a `Case` to
  `answer_check.py` first.
- Owner's hardware: game on an RX 9070 XT; Ollama (`qwen2.5:14b`) on a second RX 6700 XT 12 GB through Vulkan, confirmed
  by a performance record (about 116 FPS while playing). Whisper and Kokoro run on the processor.
- New JSON stores use `safe_store.write`; single settings changes use `settings.update`; long knowledge jobs use
  `knowledge_worker`, never `run_job` (it closes the microphone).
