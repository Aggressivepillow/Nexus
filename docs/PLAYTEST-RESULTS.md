# Play-test results

Live in-game results, one row per step in [`PLAYTEST.md`](PLAYTEST.md). Fill this in from the in-app
**Play-test checklist** (saved locally as `playtest-results.json` in the data folder) or from notes.

- **Status:** `pass`, `fail`, `skip` or `not run`. Only record what was actually seen in the game.
- **Note:** what happened, especially for a fail. Never paste the telemetry passphrase, character handle or file paths.
- When a step fails, attach the scrubbed bug report or self-test report to the fix, and link the fix in the note.

## Session

| Field | Value |
|---|---|
| Date | 2026-12-19 (self-test 23:47 UTC) |
| Nexus version | 0.8.7 |
| Star Citizen build | 5.0 (exact build not recorded) |
| Ollama model | qwen2.5:14b on Ollama 0.40.24 |
| Whisper model | set (name not in the scrubbed report; auto-download on) |

## Results

| Step | Phase | Check | Status | Note |
|---|---|---|---|---|
| P01 | Before the game | Window on the upper monitor | not run | |
| P02 | Before the game | Glance view | not run | |
| P03 | Before the game | Offline knowledge | pass | Self-test: /ship X1 and /lore Hurston answered from the local database (19,797 records, 72 categories). |
| P04 | Before the game | Spoken output | not run | |
| P05 | Before the game | Voice input | not run | |
| P06 | Connect | Game telemetry settings | not run | |
| P07 | Connect | Wrong passphrase is refused | not run | |
| P08 | Connect | Connect and receive frames | pass | Self-test: connected, fresh frames with 21 fields (not in a pilot seat, so no ship fields yet). |
| P09 | Ship | Shields and hull tiles | not run | |
| P10 | Ship | Fuel tiles | not run | |
| P11 | Ship | Seat and gameplay events | not run | |
| P12 | Ship | Flight warnings | not run | |
| P13 | Ship | Glance readable from the game seat | not run | |
| P14 | Game actions | List actions | pass | Self-test: the game lists 190 actions and Nexus allows all 190, each behind confirmation. |
| P15 | Game actions | Confirmed landing gear | not run | |
| P16 | Game actions | Cancel and expiry | not run | |
| P17 | Game actions | Combat ids still need confirmation | pass | Self-test: v_attack1 and v_target_cycle_hostile_fwd became proposals only; expired or reused confirmations sent nothing. Uses synthetic ids: the game's list has no weapon-fire or targeting ids. |
| P18 | Travel | Location and law | not run | |
| P19 | Travel | Quantum travel | not run | |
| P20 | Travel | Travel watch | not run | |
| P21 | Travel | Tracked contract | not run | |
| P22 | Travel | Trade from here | not run | |
| P23 | Combat and hazards | Combat watch | not run | |
| P24 | Combat and hazards | After-action | not run | |
| P25 | Combat and hazards | Low shield and hull levels | not run | |
| P26 | Combat and hazards | Atmosphere and radiation | not run | |
| P27 | Combat and hazards | Death and respawn | not run | |
| P28 | Wrap-up | Game closed and reopened | not run | |
| P29 | Wrap-up | Frame rate | not run | |
| P30 | Wrap-up | Stop telemetry | not run | |
| P31 | Wrap-up | Bug report | pass | Self-test: a report built with the passphrase, a Bearer token and a file path left all three out. |
| P32 | Co-pilot and local AI | Local AI setup | pass | Self-test: qwen2.5:14b loaded 100% on GPU (9.6 GB, 10.2 s), test answer in 14.9 s at 29 tokens/s (light profile). |
| P33 | Co-pilot and local AI | Chat answer speed | not run | |
| P34 | Co-pilot and local AI | Co-pilot mode | not run | |
| P35 | Co-pilot and local AI | Plain-language actions | not run | |
| P36 | Co-pilot and local AI | Rumor, briefing and recap | not run | |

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

## Extra checks

Checks added during play-testing that are not (yet) steps in `sc_copilot/playtest.py`. To make one permanent, add it
to `STEPS` and regenerate `PLAYTEST.md` (`python -m sc_copilot.playtest > docs/PLAYTEST.md`).

| Check | What was done | Status | Note |
|---|---|---|---|
| | | | |
