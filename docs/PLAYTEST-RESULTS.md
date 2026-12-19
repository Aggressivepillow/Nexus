# Play-test results

Live in-game results, one row per step in [`PLAYTEST.md`](PLAYTEST.md). Fill this in from the in-app
**Play-test checklist** (saved locally as `playtest-results.json` in the data folder) or from notes.

- **Status:** `pass`, `fail`, `skip` or `not run`. Only record what was actually seen in the game.
- **Note:** what happened, especially for a fail. Never paste the telemetry passphrase, character handle or file paths.
- When a step fails, attach the scrubbed bug report or self-test report to the fix, and link the fix in the note.

## Session

| Field | Value |
|---|---|
| Date | |
| Nexus version | 0.8.7 |
| Star Citizen build | |
| Ollama model | |
| Whisper model | |

## Results

| Step | Phase | Check | Status | Note |
|---|---|---|---|---|
| P01 | Before the game | Window on the upper monitor | not run | |
| P02 | Before the game | Glance view | not run | |
| P03 | Before the game | Offline knowledge | not run | |
| P04 | Before the game | Spoken output | not run | |
| P05 | Before the game | Voice input | not run | |
| P06 | Connect | Game telemetry settings | not run | |
| P07 | Connect | Wrong passphrase is refused | not run | |
| P08 | Connect | Connect and receive frames | not run | |
| P09 | Ship | Shields and hull tiles | not run | |
| P10 | Ship | Fuel tiles | not run | |
| P11 | Ship | Seat and gameplay events | not run | |
| P12 | Ship | Flight warnings | not run | |
| P13 | Ship | Glance readable from the game seat | not run | |
| P14 | Game actions | List actions | not run | |
| P15 | Game actions | Confirmed landing gear | not run | |
| P16 | Game actions | Cancel and expiry | not run | |
| P17 | Game actions | Combat ids still need confirmation | not run | |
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
| P31 | Wrap-up | Bug report | not run | |
| P32 | Co-pilot and local AI | Local AI setup | not run | |
| P33 | Co-pilot and local AI | Chat answer speed | not run | |
| P34 | Co-pilot and local AI | Co-pilot mode | not run | |
| P35 | Co-pilot and local AI | Plain-language actions | not run | |
| P36 | Co-pilot and local AI | Rumor, briefing and recap | not run | |

## Extra checks

Checks added during play-testing that are not (yet) steps in `sc_copilot/playtest.py`. To make one permanent, add it
to `STEPS` and regenerate `PLAYTEST.md` (`python -m sc_copilot.playtest > docs/PLAYTEST.md`).

| Check | What was done | Status | Note |
|---|---|---|---|
| | | | |
