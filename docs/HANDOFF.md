# Handoff notes

State of Nexus as of 2026-12-28, written so another assistant (or person) can carry on with **no access to earlier
conversations, notes or files**. [`CLAUDE.md`](../CLAUDE.md) holds the rules and the module map; this file holds the
state, the owner's decisions and what is still open. The longer, older history of each feature is in this file's Git
history (`git log -p docs/HANDOFF.md`).

This repository is public. Never put names, e-mail addresses, local paths, device ids or secrets in it.

## Start here

1. Work from the latest main. Comm-Link sync was merged in #235.
2. **0.9.77** enables H and J for fresh profiles and keeps the off toggle and existing choices. It includes the 0.9.76 native fitter, optional Erkul Live, three-system chart and hull schematics.
3. **Next step** Verify the thinking sound on Windows and collect the remaining live results below.
4. Before building something new, read "Owner decisions" and "Ruled out or on hold".

Unmerged on purpose: `claude/scan-installer` (a one-off Defender scan of 0.9.6 and 0.9.13 previews, finished, never
meant to ship).

**Offered to the owner and not approved** (do not build without a yes):
- A tablet or network view of the HUD. It would change the 2026-12-22 "no phone or second PC" decision and need a
  network listener, which the security rules forbid today.
- A "glance" layout for the HUD.
- A "got him" phrase for a kill sound.

**Releases since 0.9.57:** 0.9.57 trading and hauling gaps; 0.9.58 Performance tab; 0.9.59 five-hour voice check;
0.9.60 crime phrases; 0.9.61 live performance test; 0.9.62 voice fixes and "max" power holds once; 0.9.63 game names
for online hearing; 0.9.64 "secret ingredient" joke; 0.9.65 death screen; 0.9.66 200-sentence hearing comparison;
0.9.67 HUD window; 0.9.68 OpenAI in the comparison; 0.9.69 one game version answers; 0.9.70 12-hour Eastern time;
0.9.71 dropped-connection fix.

## 2026-12-31: 0.9.78 (owner: "quotes about war, surviving, and other things that fit the game")

Follow-ups: 15-20 funny ones plus "the two" (GTA flash and "WASTED", Elden Ring "YOU DIED"), and 100 quotes. Built: deaths
alternate between those two (flash with an original `flash` sound; `bell`) and 18 funny headlines; `death_quotes.py` has 100
quotes and 20 joke lines, 9 s on screen, switch `death_screen_quotes`. A player file with "wasted" or "you died" in its name
plays with that screen. No game audio, fonts or art shipped. Own words in Settings still replace all headlines. Lost ships are
unchanged, no quote. The flash is skipped with reduced motion. Rendered offscreen on Linux only.

## 2026-12-31: private code and own machines (owner request, prepared only)

[`OWN-RUNNERS.md`](OWN-RUNNERS.md) has the plan, the order and what is still open. The workflows can use the owner's machines
through two repository variables, not set yet. **Do not connect a machine while the repository is public**, and ask the
owner before changing its visibility or deleting artifacts. The Windows scripts have been checked for syntax only.
`public-page/` holds the public installer page and its publishing job, tried only against a stand-in for GitHub (`tests/test_installer_page.py`).
**Next:** keep the 0.8.0 installer as a release file before 2027-03-14, then try the page for real with an older installed copy.

## 2026-12-27: online hearing results (self-test on the owner's PC)

| Service | Game names heard | Whisper on the same sentences | Time per sentence |
|---|---|---|---|
| OpenAI (0.9.70, full 200 run) | 162 of 204 | 134 of 204 | 0.6 s (Whisper 0.3 s) |
| Gemini | about 127 of 170 | not recorded | cut short by the free limit |

Computer-spoken sentences, so the owner's voice will differ. OpenAI was recommended as the hearing choice; which one
they use is not recorded. Choosing either is an existing setting.

## 2026-12-27: 0.9.71, dropped connection (PR #232)

A connection that drops mid-answer from Gemini or OpenAI now keeps Whisper's words. Not run on Windows or with a real
dropped connection.

## 2026-12-27: 0.9.70 (owner: "change the time in nexus to 12 hour eastern")

`eastern.py` is the one place for clock times: everything shown or spoken is 12-hour US Eastern, and reminder and org
operation times the player gives are read as Eastern. The daylight saving rule is computed (Windows has no zone data for
Python; no `tzdata` dependency). Saved records, JSON reports, CSV-like exports and file names keep their formats. In-game
planet time (`local_time`) is 12-hour but not Eastern. New code that shows a time must use `eastern`. Not tried on Windows.

## 2026-12-27: 0.9.69, two game versions answered as one (owner: release it)

Self-test 0.9.66 failed with "found 2" for `/ship X1`: the Wiki published 5.0.0 and the database keeps 4.10.3 beside it
(by design), and only stats-file copies were hidden. `superseded.py` now lists the older copy of each UUID in its own table
and present-game lookups skip it; no record is changed or deleted. A new lookup over `records` must add `CURRENT` unless it
compares patches or asks for one version. The first start after the update works the list out once (about 25 s measured
read-only through a VM on the owner's database; faster natively is a guess). Not run on Windows. Five "PYAM Exec" names are
two different ships each and still ask which.

## 2026-12-27: 0.9.68 (owner: "lets add the functionality but ill set it up later", OpenAI in the speech comparison)

`self_test.speech_compare` asks each online service that has a saved key (Gemini, OpenAI) and stops each on its own. The
owner has since saved an OpenAI key (results above). First Gemini run (0.9.66): 94 of 123 names to Whisper's 83,
0.6 s to 0.3 s, stopped by a 429 after 119 sentences.

## 2026-12-27: 0.9.67 (owner request "copy the HUDs as closely as you can", then map, markers, beacons, social)

`hud.py`, `hud_qt.py`: a second-screen HUD window with On foot, Flight and Map pages and a missile warning. The owner linked
Spooner Systems (and an Android port of it). Its licence is all rights reserved and bars presenting its design as your own, so
everything here is Nexus's own; the owner was told. Body positions are from the MIT database already credited. Markers come
from `/showlocation` on the clipboard, read only on a button press. Not tried on Windows, in the game, or with a real
`/showlocation` line or missile light. Social system and sending beacons to other players: not built; the owner was asked how
(Discord webhook recommended, a party server, or not at all) and chose "No social part": markers stay on the PC.
Telemetry gives no missile direction or distance, no weapons on your back and no position.

## 2026-12-27: 0.9.66 (owner request, "utilize a major portion of the daily allowance" while testing)

`self_test.speech_compare` is one check, run last: `COMPARE_SENTENCES` (200) sentences at `COMPARE_PER_MINUTE` (24). Lower the
first once testing is over. Google's free limits for `gemini-transcribe-1`: 30 a minute, 300 a day. Not run on Windows or
against Google.

## 2026-12-27: 0.9.65 (owner request "a different sound each time", GTA and Elden Ring style death screens)

`death_screen.py`, `death_screen_qt.py`: on `death` (telemetry) or `ship-lost` (game log) a click-through, no-focus,
always-on-top window shows for 6 s in one of two looks with one of six computed sounds or the owner's own files (shuffle,
no repeat in a row). The other games' audio, fonts, art and wording are not shipped; the owner can type their own words.
On by default, switch and Preview in Settings > Voice. RSI's support page on overlays discusses crashes and conflicts only;
no CIG statement allowing or banning such a window was found. Not tried on Windows, over the game, or with real death
events. Exclusive Fullscreen hides it.

## 2026-12-27: 0.9.63 (owner question "can't we give it the same knowledge base?")

Gemini and OpenAI hearing now get the word list Whisper gets (`hint_list`; not the database): Gemini as
`audioTranscriptionConfig.customVocabulary`, OpenAI as `keywords[]`. A 400 answer is asked once more without it. Shapes are from
the public API docs; never tried against either service (no key here).
The owner also asked for a side-by-side test: `self_test.speech_compare`, three computer-spoken sentences. The Gemini model is
now `gemini-transcribe-1` (Google's model page calls it a drop-in upgrade for `gemini-3.5-transcribe`).

## 2026-12-27: 0.9.60 (owner request "add a phrase that triggers illegal things")

`crime_ask.py`: whole-sentence playful phrases answer with the runs carrying illegal goods (`judge(illegal='only')`) and
illegal contracts. Not tried on Windows, by voice or in the game. Not added to the Long voice check's list.

## 2026-12-26, later: 0.9.56 (owner request "add ... like Wingman")

Built on `claude/wingman-features`: trades from the game log (`game_log.trade`, `money_log`), open contracts and spoken plans
(`missions_log.py`, `handy.py`), one-switch telemetry setup (`telemetry_setup.py`), apps, folders, file and song search (`desktop_apps.py`),
and AI picks that run without asking (switch on by default; the owner's "yes" and "switch on by default"). Not tried on Windows, by voice
or in the game. The trade log wording is from public tools: ask for a `Game.log` with a purchase and a sale.

Online voices (owner request, "lets build in them all"; `voice_cloud.py`, `voice_cloud_qt.py`): ElevenLabs talking, OpenAI
or Gemini hearing, drawn crew faces (OpenAI images), all off without the owner's own key. The owner accepts Gemini's free
tier using their data ("fair trade off ... as long as it works well"). None was tried against the real service: request
shapes come from public API pages, and Gemini's inline audio for the transcription model is the least certain. Also new:
`learned.py`, `thinking_sound.py`, clock requests. The screenshot request was dropped on the owner's word. The owner will "decide more" about what else to add.

Asked for and not built yet: Spotify/TIDAL playback control beyond search (Spotify needs their Premium and a developer app; TIDAL has no
remote control), StarHead data (no public API terms found yet), plug-ins and MCP servers, other AI services for the thinking (only the ChatGPT plan). The owner does not want Stream Deck, macOS, Linux or other games.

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

- **0.9.74** The owner requested varied boarding greetings with natural specialty wording, flight systems ready
  and exterior door commands. The current game lists v_flightready and v_close_all_doors, both press only.
  The owner wants direct exterior lights without the short-phrase offer, and LAMP and night vision as synonyms.
  The game listed separate on/off IDs for both. Questions remain read-only. Test on a LAMP-equipped vehicle.
  Keep lock and unlock acknowledgments literal. Check lock and open readings independently.
  No countermeasure launches appeared among 190 live actions. Give exact saved control hints where available.
  Generic countermeasure wording asks for the selected launch only where offered. Chaff means noise, flare means decoy.
  The owner explicitly chose close-all for close ramp and close rear ramp. No ramp-only ID appeared. Feedback checks the same ship after five seconds without retrying any game action.
  Questions about ship specs and nearby services now use the saved names for more wordings.
  The Wiki's ARGO_MPUV_1T is now called MPUV. Recognize its old Tractor name when the current record confirms the rename.
  Ship family costs ask for a variant. Green has a conflicting designation and some locations lack a reliable clock.
  All 41 previously missed typed cases reached local answers in an isolated replay. No new audio or game session.
- **0.9.73** Comm-Link background sync saves just the selected articles, with a transactional undo record for those IDs.
  The archive outgrew the whole-category transfer limit. Manual category deltas retain the 64 MiB limit. The local
  Comm-Link coverage scan is bounded separately at 512 MiB. A rotating schedule has no total percent complete.
  The 0.9.72 self-test passed X1 with multiple versions and finished all 200 sentences. Gemini stopped on HTTP 429.
  The background sync runs separately from the self-test.

- **0.9.72** The thinking sound defaults on with spoken replies and preserves saved choices. Multi-step commands
  reserve the full quota up front, stop unless each step returns OK and remember only confirmed steps. Earlier successes
  cannot be rolled back. Power plans with unavailable steps are held. Online hearing now explains the crew-name trigger
  and optional vocabulary. Default blueprint lookups rank game versions. Same-build ship copies prefer Wiki records
  and the superseded table is rebuilt once. Reminders use the next repeated hour and skipped spring times are invalid.
  Regression checks use synthetic data and mocked actions. Live game and audio checks remain open.

- **0.9.62** (2026-12-27, the overnight 0.9.59 check, 8,869 of 9,918): about 970 of the 1,049 misses replay as fixed. Most
  were a few words the Windows voice gets wrong ("SEU", "whole health"), the rest listed names; what is left is too garbled
  to guess ("the ship" for "the Shiv", "H" for an HDRSO outpost). Also: the Hull ships' stats were taken for the player's
  own hull, and "set a 3 minute timer" was not a timer. Third set of check sentences; the first two are fixtures in
  `tests/`. The owner said yes to "max shields" moving power (it
  switched shields on): it now sends one `_increase` action held for 2 s when the game lists
  it as holdable (their pick over repeated presses, which CIG's terms would call a macro), else one step. That a
  hold fills the system has not been tried in the game.
- **0.9.59** (2026-12-27, owner request "a 5 hour question thing"): the Long voice check runs five hours. After the fixed
  list and the name questions (about 9,200 on 4.10.3 records) it reads the same again faster, then slower
  (`voice_sweep.PACES`). Not tried on Windows.
- **0.9.57** (2026-12-26, owner request "plug all the gaps"): trading and hauling gaps. All UEX prices at once, and a
  fix: a terminal with no reported demand was never offered as a buyer (most of them). Illegal goods, box sizes, times,
  mixed and multi-stop runs, selling splits, price history, loading plan, danger marks, contract screenshot, UEX price
  report. Checked against live UEX data on Linux. Not tried: Windows OCR, sending a report, voice, the game. Left out:
  a cargo grid picture and live piracy reports (no source). Trade logging from the game log came in 0.9.56 (PR #214).
- **0.9.54** (2026-12-26, owner request "make sure 100% are accurate", then new questions): names listed as Whisper
  wrote them (`heard_names.py`, only inside a question of a known shape), other wordings (`reword.py`), and the voice
  check's second set of sentences; the first set is a fixture in `tests/sweep_first_list.py`. A replay of the 0.9.51
  run's 187 misses leaves one ("the ship" heard for "the Shiv"). The listed names come from the Windows test voice, so a
  real voice will differ. The owner said yes to "pull the gear up", "lock every door" and "start the quantum jump"
  sending their actions; the last one uses the game's quantum drive toggle, as "engage quantum drive" does.
- **0.9.53** (2026-12-26, owner request "full StarStrings coverage", "also other StarStrings packs"): `text_fill.py` adds the
  labels the BeltaKoda Remix and ExoAE packs have for names StarStrings leaves bare (106 names on the real 5.0 files), in the
  `Mil/1/A` form; only labels are taken, and neither pack states a licence, so nothing of theirs is stored. Same switch as
  the added stats. Also carries the "NYXI" fix. Not tried on Windows or seen in the game.
- **0.9.52** (2026-12-26, owner request, from seeing AuxHUD's): live shield hologram on the Ship tab
  (`ship_hologram.py`, `ship_hologram_qt.py`) for ships converted by the add-on; the flat outline otherwise. Also reads
  "hitch rate" as "pitch rate". Tried here only with a made-up model: that real converted ships face the right way
  (nose at -z) and that telemetry's class name matches the model id are unchecked in the game.
- **0.9.51** (2026-12-25, from the owner's second hour-long check, on 0.9.48): names with the same letters spaced or
  hyphenated another way ("hover quad", "300 I", "PAF2") are taken as the saved name (`name_slot.py`).
- **0.9.50** (2026-12-25, owner request): questions about a screenshot are gone ("look at my screenshot", the
  Screenshot… button, the picture model and its settings). The older HUD screenshot review and folder watch on
  Operations are a different feature and stay.
- **0.9.49** (2026-12-25, from the owner's results on 0.9.47): their self-test passed (10, 3 skipped) and the
  hour-long voice check finished (2,257 sentences: fixed list 246 of 247, name questions 1,366 of 2,010). `name_slot.py`
  tries the whole name against every saved outpost, ship, hand weapon and good in questions of a known shape; replaying
  their 2,257 heard sentences here fixes 387 of the 645 failures and renames none of the 5,083 typed ones. A missing
  gun or part on a named ship is now said, not left to the model. The other 258 are mostly names the Windows voice and
  Whisper garble beyond recognition. Not tried on their PC, and their own voice will differ.
- **0.9.48** (2026-12-25, owner request): the Long voice check keeps Windows from sleeping while it runs
  (`keep_awake.py`, `SetThreadExecutionState`; the screen may turn off). Not tried on a PC.
- **0.9.47** (2026-12-25, owner's yes): short ship names. A name without its mark resolves ("Constellation Taurus"),
  and a family or a ship with two marks asks which one, also for prices, which used to show paints or flight blades
  (`ship_aliases.stem` and `family`). On real 4.10.3 records 101 of about 3,400 typed name questions still go to the AI
  model, nearly all because the record has no such figure (ground vehicles have no quantum drive, shield or guns). Not
  tried by voice or on Windows.
- **0.9.46** (2026-12-24, owner request: "Add them all", then released on their yes): mining and hauling (PR #204). `rock_break.py`
  ("can my laser break ...", community rule mass x 0.2 / (1 - resistance), mort13 via IrregularsToolkit, MIT), `/rock` with
  downloaded prices and a rock given in SCU, and `hauling.py` (stop list and suggested order from the log's objective lines).
  The objective wording comes from covalex-relay and starglance (MIT) and has not been seen in the owner's log: ask for a
  `Game.log` from a session with two or three hauling contracts. That the scanner shows a rock's SCU is also unconfirmed.
  Not tried on Windows, by voice or in the game.
- **0.9.45** (2026-12-24, owner request): the Long voice check runs for an hour. The fixed list comes first, then
  questions about the names in the saved records (`voice_sweep_names.py`, about 4,800 on 4.10.3 records). Fixes a crash
  on "what is the damage of the <knife>". The typed half was run on real records; the spoken half not at all.
- **0.9.44** (2026-12-24): best refinery answers (PR #200), fixes for the words Whisper got wrong in the owner's first
  long voice check (PR #201), a fix so an update started inside Nexus moves the program to `Programs\Nexus` (checked on the
  Windows runner, not on the owner's PC), and this handoff.
- **0.9.43:** hangar and keycard timers, server status, settings backup, fleet summary, loadout shopping list, gun
  damage against armor, mining and money answers, blueprint list, "say that again", voice speed and volume, to-do list.
- **0.9.38 to 0.9.42:** folders renamed to Nexus, injuries by body part, character-panel 3D view, beginner how-to
  answers, black box, ship fact answers, full-window tabs with a Text panel button, long voice check, performance record
  on by default, and the fix for voice input breaking after an update (0.9.42).
- **Installed:** the owner has run Nexus up to 0.9.70 on their PC (long voice check on 0.9.59, speech comparison on
  0.9.66 and 0.9.70). Those cover voice and answers only; very little else has a result from their PC or from the game.

- **Performance tab (0.9.58, branch `claude/fps-tuner`, owner request 2026-12-26):** `fps_tuner.py` tries the game's saved
  graphics values one launch at a time. Unverified on the owner's PC: that telemetry reports the frame rate, that the game
  keeps values written to `attributes.xml`, and what the level numbers mean (names were checked against the owner's file, where
  nearly every level is already 1, so upscaling is the main thing left to test).

- **Performance live test (0.9.61, branch `claude/fps-live`, owner request 2026-12-27):** one launch; the player changes
  settings in the game's menu and Nexus only measures. Unverified: which options apply without a restart, and telemetry FPS.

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

## Open work

### Known faults
- The folder-rename step of the Windows build has hung twice (35-minute limit). Cause unknown; a re-run passed.
- The local model calls Lorville "the capital of Hurston", which the records do not say. It also repeats some mistakes
  whatever the prompt says; answer those from the records without the model, as for med beds.

### Dates to remember
- The upgrade check in `windows.yml` downloads the artifact of Actions run 49207924014, which expires **2027-03-14**.
  Release builds fail after that unless it is replaced.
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
- A try of the HUD window (with a real `/showlocation`), the death screen, Eastern times and crime phrases
- Performance tab and live test results in the game
- Installing StarStrings from Diagnostics, and the shield hologram in a Gladius or Arrow
- A `Game.log` from a session with two or three hauling contracts (checks the stop list)
- Diagnostics > Long voice check again (about five hours since 0.9.59), and a `Nexus-performance-<date>.json` after playing
  (also for where the 5 s of an AI-model answer go).
- Whether voice still works right after an update (the 0.9.42 fix), and whether 0.9.44 moved the program to
  `Programs\Nexus`.
- Diagnostics > Check answers on their model (med bed, bed logout, landing and money notes were fixed after their last run).

### Not yet tried on the owner's PC or in the game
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
- A protected session may be unable to delete branches. `claude/scan-installer` is a finished one-off the owner can delete.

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

## Pull request history

| Change | Status |
| --- | --- |
| #233 handoff for 0.9.71 | Merged |
| #234 thinking sound and five audit fixes | Merged |
| #235 incremental Comm-Link sync | Merged |
| #236 ship and place recognition, cockpit commands and boarding greetings | Merged |
| #237 Persistent countermeasure opt-in | Merged |
| #238 Native hangar, local 3D schematics and star map | Merged |
| Default H and J for new profiles | 0.9.77 release branch |

Every pull request up to #232 is merged or was closed because its commits arrived another way. `git log --merges` and
the GitHub Releases page say which version has what.
