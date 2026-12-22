# Play-test results

Live in-game results, one row per step in [`PLAYTEST.md`](PLAYTEST.md). Fill this in from the in-app
**Play-test checklist** (saved locally as `playtest-results.json` in the data folder) or from notes.

- **Status:** `pass`, `fail`, `skip` or `not run`. Only record what was actually seen in the game.
- **Note:** what happened, especially for a fail. Never paste the telemetry passphrase, character handle or file paths.
- When a step fails, attach the scrubbed bug report or self-test report to the fix, and link the fix in the note.

## Self-test, 0.9.18 (2026-12-22, 8:04 Eastern, game closed)

**10 pass, 0 warn, 0 fail, 3 skip** (the telemetry checks need the game). 21,528 records; `qwen2.5:14b` 100% in GPU memory; chat answer in
3.5 s, first words after 2.2 s; Whisper heard the test sentence correctly. Reactions, game log, spoken alerts and combat callouts are on.
Nothing was tried in the game.

## Self-test, 0.9.6 (2026-12-21, 17:28 Eastern, in game)

Seated in a Sabre Raven: **12 pass, 1 warn, 0 fail, 0 skip**. The same test 10 minutes earlier with the game closed gave 9 pass, 1
warn and 3 skipped game checks.

| Check | Result |
|---|---|
| Warning | "microphone recording" was a false alarm: co-pilot mode was only waiting for speech. Fixed in 0.9.7 (PR #71), not yet re-run. |
| Telemetry frames (P08) | Fresh frames with 80 fields, ship `AEGS_Sabre_Raven` |
| Game actions (P14) | 190 listed, 190 allowed. No ids for MFD pages, weapon fire or target cycling, so those requests cannot work. |
| Chat round trip | 1.2 s warm (31 tokens/s) in game; 4.2 s with the game closed |
| Model on GPU | `qwen2.5:14b`, 8.8 GB, 100% in GPU memory, 4,096 context |

The self-test does not send game actions, so no action was tried in the game.

**Found while reading the action code (0.9.6 and 0.9.7, simulated with this action list, nothing sent to a game):** with the default
setting, `v_eject`, `v_emergency_exit` and `v_jettison_volatile_cargo` run without confirmation, and the word matching is too loose:
"open the cargo" picks `v_jettison_volatile_cargo` and "stop eject" picks `v_eject`. Fixed in 0.9.8.

## Owner's in-game notes, 0.9.6 (2026-12-21)

The owner reported: landing gear, the sink rate warning and the gear position reminder all worked.

| Step | Result | Observation |
|---|---|---|
| P12 | partial | Sink rate warning and gear reminder worked. No "pull up" or collision callout was heard while moving around in a hangar: on 0.9.6 those needed the Flight warnings window. Automatic since 0.9.10. Altitude callouts were not mentioned. |
| P15 | partial | Landing gear worked. Asking for self-destruct and then cancelling was not mentioned; test it on 0.9.8 or later. |
| P23 | fail | Arena Commander, several kills: shield and hull numbers moved, but no combat warning, power suggestion, kill sound or line on dying. The combat watch was off by default; on since 0.9.11. |
| P29 | partial | "Frame rate seems fine" with Nexus running: an impression, no numbers and no comparison with it disconnected. |

## 2026-12-21 Windows session on 0.9.0

| Step | Result | Observation |
|---|---|---|
| P04 | fail | The player heard Kokoro stop during the ten-tip Gladius answer, then reported speech again. The final answer could restart playback. Retest on 0.9.1. |
| P13 | fail | Player requested larger tiles as well as larger controls. Recheck the normal view on 0.9.2. |
| P33 | partial | Starter cargo question finished with numbered sources by 7 s. It recommended a Liberator using a lore entry and unrelated missions. Fixed in 0.9.3 (pending re-test); repeat outside and in flight. |
| P43 | pass | Draft visible and Kokoro reporting playback by 3.7 s, before the final sourced text. |
| P46 | pass | Omnisky III Cannon listed Tactical Strike Group Needed as guaranteed in the local 4.10.3 snapshot. Live drop unverified. |
| P47 | partial | No terminal price for P4-AR Rifle. Quantanium and Cutlass Black still pending. |
| P49 | pass | Dedicated setting checked. Ollama reported 100% GPU for qwen2.5:14b. Warm self-test took 0.0 s loading, 1.2 s to first words and 2.1 s overall. Physical GPU identity unverified. |

Self-test returned 10 passes, a microphone busy warning and two failures while the game was offline.
P08 and P14 were restored from the successful 0.8.9 self-test on December 20. After launch the player confirmed live ship readings (P08). Nexus listed 190 game actions (P14 pass). With tracking enabled, the Sabre Raven seat exit arrived 24.8 seconds before seat entry (P11 pass).

## Session

| Field | Value |
|---|---|
| Date | 2026-12-19 (self-test 23:47 UTC) |
| Nexus version | 0.8.7 |
| Star Citizen build | 5.0 (exact build not recorded) |
| Result counts | 13 pass, 11 fail, 0 skip, 12 not run (bug report 2026-12-19 23:58 UTC) |
| Ship used | Aegis Sabre Raven |
| Ollama model | qwen2.5:14b on Ollama 0.40.24 |
| Whisper model | set (name not in the scrubbed report; auto-download on) |

## Results

| Step | Phase | Check | Status | Note |
|---|---|---|---|---|
| P01 | Before the game | Window on the upper monitor | pass | — |
| P02 | Before the game | Glance view | pass | Owner: "works but window has to be focused" |
| P03 | Before the game | Offline knowledge | pass | Self-test: /ship X1 and /lore Hurston both answered from the local database. |
| P04 | Before the game | Spoken output | fail | Owner: "when hands free convo is on, wake word works but nothing happens after" |
| P05 | Before the game | Voice input | pass | — |
| P06 | Connect | Game telemetry settings | pass | — |
| P07 | Connect | Wrong passphrase is refused | pass | — |
| P08 | Connect | Connect and receive frames | pass | Self-test: Fresh frames with 21 fields (no ship: sit in a pilot seat to see ship fields). |
| P09 | Ship | Shields and hull tiles | pass | — |
| P10 | Ship | Fuel tiles | pass | — |
| P11 | Ship | Seat and gameplay events | fail | Owner: "i clicked it and it took me to the command deck" |
| P12 | Ship | Flight warnings | fail | Owner: "no audio or warnings" |
| P13 | Ship | Glance readable from the game seat | fail | Owner: "COULD BE BIGGER" |
| P14 | Game actions | List actions | pass | Self-test: The game lists 190 actions; Nexus allows 190, each only after you confirm it. |
| P15 | Game actions | Confirmed landing gear | fail | Owner: "showing speech failed, verify installed voice and audio device" |
| P16 | Game actions | Cancel and expiry | fail | Owner: "says the game is not offering that right now. i need to connect telemrtry with actions enabled" |
| P17 | Game actions | Combat ids still need confirmation | pass | Self-test: Combat and normal ids become proposals only; an expired or reused confirmation sends nothing, and malformed ids are refused. |
| P18 | Travel | Location and law | not run | |
| P19 | Travel | Quantum travel | not run | |
| P20 | Travel | Travel watch | not run | |
| P21 | Travel | Tracked contract | not run | |
| P22 | Travel | Trade from here | not run | |
| P23 | Combat and hazards | Combat watch | not run | |
| P24 | Combat and hazards | After-action | not run | |
| P25 | Combat and hazards | Low shield and hull levels | fail | Owner: "it says caution and is yellow for shiuelds which are at 100%, hull is at 76%" |
| P26 | Combat and hazards | Atmosphere and radiation | not run | |
| P27 | Combat and hazards | Death and respawn | not run | |
| P28 | Wrap-up | Game closed and reopened | not run | |
| P29 | Wrap-up | Frame rate | not run | |
| P30 | Wrap-up | Stop telemetry | not run | |
| P31 | Wrap-up | Bug report | pass | Owner: the "Save report…" file dialog did not open, so the report was pasted as text. Fixed in PR 29: Save report now writes to the Desktop and the data folder without a dialog. Self-test: A bug report built with the passphrase, a Bearer <redacted> and a file path leaves all three out. |
| P32 | Co-pilot and local AI | Local AI setup | pass | Self-test: Answer in 14.9 s (14.8 s in the model, 29 tokens/s, light profile). |
| P33 | Co-pilot and local AI | Chat answer speed | fail | Owner: "says transcribing locally then no ouput" |
| P34 | Co-pilot and local AI | Co-pilot mode | fail | Owner: "nothing happened" |
| P35 | Co-pilot and local AI | Plain-language actions | fail | Owner: "says it hears wake word but no ouput or aknwloedgement" |
| P36 | Co-pilot and local AI | Rumor, briefing and recap | fail | Owner: "phrase detected but no ouput" |

## Self-test, 0.8.7 (2026-12-19 23:47 UTC)

Diagnostics > Run self-test on Windows (AMD64, Python 3.12.10, SQLite 3.49.1): **13 pass, 0 warn, 0 fail, 0 skip** in
28.1 s. The report file itself stays on the PC (runtime reports are not committed).

| Check | Result |
|---|---|
| Busy workers | Nothing running, scheduled-sync lock free |
| Knowledge database | 19,797 records in 72 categories (missions 5,166, locations 2,034, ships 311) |
| Offline commands | `/ship X1` and `/lore Hurston` answered offline |
| Ollama | 0.40.24 running, `qwen2.5:14b` installed (also 3b, 7b, 32b) |
| Model on GPU | 9.57 GB, 100% in GPU memory, loaded in 10.2 s, 8,192 context |
| Chat round trip | 14.9 s total, 14.8 s in the model, 29 tokens/s, light profile |
| Windows speech | 4.1 s of speech rendered in 0.9 s (speaker output not checked; that is P04) |
| Whisper | Heard "Landing gear down. Quantum drive ready." in 0.8 s, all words matched. **The 0.8.6 PyAV fix is confirmed.** |
| Telemetry port and frames | Connected, fresh frames with 21 fields (no ship fields: not seated) |
| Game actions | 190 listed, 190 allowed, none refused |
| Confirmation | Combat and normal ids only become proposals; expired, reused or malformed confirmations send nothing |
| Report redaction | Passphrase, Bearer token and file path removed |

Observations from the report (inferences to check, not failures):

- The game's 190 actions include no weapon-fire or target-cycling ids. Combat-related ones it does offer are things like
  `v_power_set_weapons_on/off`, gimbal and PIP settings, `v_eject`, `v_self_destruct` and `v_set_guns_mode`. The
  combat confirmation check passes on synthetic ids (`v_attack1`), so "fire" or "target" by voice cannot work until CIG
  lists such actions.
- The "AI on its own GPU" setting in Settings > Hardware (`ai_gpu=dedicated`) was **off** while the model sat 100% in GPU memory. The report
  does not say which card held it; check that Ollama is pinned to the RX 6700 XT and consider turning the setting on.
- The saved `speak_alerts` and `speak_replies` settings are off; co-pilot mode turned speech on for the
  session only. If spoken alerts should survive without co-pilot mode, turn them on in Settings.
- Light profile with `qwen2.5:14b` took 14.9 s for one answer. P33 (answer speed during flight) will show whether that
  is acceptable or a smaller model / Balanced profile is better.

## Failures: triage leads for the next fix

From the owner's bug report (play-test results, telemetry log, Command deck). These are leads read from the report and
the code, not confirmed root causes. Fix, then re-run the step in game.

| Steps | Symptom | Lead |
|---|---|---|
| P15, P16, P35 | "The game is not offering v_toggle_landing_system right now", even though the self-test listed 190 actions. | The report shows `game_actions_listed: 0`: the window's `action_catalog` is filled only by a plain `/actions` (`desktop.list_game_actions`); the self-test lists actions on its own and does not fill it. The owner typed `/actions toggle landing gear`, which printed the help list instead. Fix: list actions automatically after telemetry connects (and after the self-test), or have the "not offering" message say "run /actions first". |
| P04, P33, P34, P35, P36 | Wake word is detected ("phrase detected", "transcribing locally") but nothing follows: no answer, no speech. | Whisper itself works (self-test 0.8 s). Look at the wake-to-follow-up path in co-pilot mode (`copilot_voice.py`, the wake listener and the follow-up recording/transcript hand-off in `desktop.py`/`voice.py`): the follow-up transcript seems empty or dropped. A typed "Status report" did answer. |
| P12 | No audio and no warnings in flight. | Saved `speak_alerts` is off and only co-pilot mode turns it on for the session; also known gap: alert speech (`can_speak_notice`) is held back while the wake listener is armed, which is always in co-pilot mode. |
| P15 | "Speech failed, verify installed voice and audio device". | Saved `voice` is empty (default Windows voice); the self-test renders speech to WAV but does not play it. Check playback on the default device. |
| P25 | CAUTION and yellow shield tile with shields 100% and hull 76%. | `/status` said "Warnings: weapons, shields", so the tile may follow the game's warning lights rather than the percentage, or hull 76% may cross the caution limit taken from the HUD limits in `ship-status.ini` (`glance.py`). Make the badge name the reason. **Fixed (pending re-test):** hull 76% is above the 50% default limit, so the CAUTION came from the game's minor weapons and shields lights. Those two minor lights no longer raise the badge when the shield percentage is fine; the headline names them as "light (minor)". |
| P11 | "Review gameplay event receipts" jumped to the Command deck; chat said "Gameplay event tracking not enabled for this session". | The gameplay-events alert box was probably not ticked when connecting (P08); the button should explain that in place instead of only switching tabs. **Fixed (pending re-test):** with tracking off, the button stays on Operations, ticks the box (or turns tracking on for the running connection) and says what to do next. |
| P02 | Ctrl+G works only when Nexus has focus. | Expected for a window shortcut; the game holds focus. A global hotkey or a voice command ("glance view") would fix it. **Voice command added in 0.9.4 (not yet tested in game).** |
| P13 | Glance tiles "could be bigger" from the game seat. | Raise the glance-view tile font size or add a size setting. **Fixed (pending re-test):** glance-view text grows with the window width (86 px at 1920 wide, was 44) and A−/A+ (Ctrl+-/Ctrl+=) step it up to 200%, remembered. |
| P31 | The Save report file dialog never appeared. | Fixed in PR 29: **Save report** saves straight to `reports/` in the data folder plus a Desktop copy; **Save as…** keeps the dialog. |
| Telemetry | The connection log alternates "Connected; waiting for frames" and "not reachable" 25 times (about every 15 s), with the last frames about 11 minutes before the report. | Probably the game was closed or out of a session, and `official_telemetry.monitor` kept retrying (by design, capped at 15 s). Check whether it also happens with the game running. |

## Self-tests on the owner's PC, 2026-12-22 (0.9.14)

- Game closed: 10 passed, 0 failed, 3 skipped (they need the game). `qwen2.5:14b` 100% on the GPU, 37 tokens/s, Whisper 0.7 s.
- Game running (RSI Apollo Medivac): 13 of 13 passed. 85 telemetry fields, 190 actions listed, chat round trip 3.2 s. It filled in P03, P17, P31 and P32.
- The action list has `v_power_set_shields_on`/`_off`, `v_master_mode_set_scm`, `_set_nav` and `_cycle`, but no `v_master_mode_set_stealth`.
  The stealth power plan therefore only switches weapons off and says that stealth mode is missing.
- Still open in flight: proximity, "Pull up" and "Shields down" callouts after the 0.9.14 fix.

## Extra checks

Checks added during play-testing that are not (yet) steps in `sc_copilot/playtest.py`. To make one permanent, add it
to `STEPS` and regenerate `PLAYTEST.md` (`python -m sc_copilot.playtest > docs/PLAYTEST.md`).

| Check | What was done | Status | Note |
|---|---|---|---|
| | | | |
