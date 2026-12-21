# In-game play-test checklist

Generated from `sc_copilot/playtest.py` for Nexus 0.8.9; regenerate with `python -m sc_copilot.playtest > docs/PLAYTEST.md`.

One walk through every live feature. In Nexus, press **Play-test** under the glance strip (or Diagnostics >
**Play-test checklist**) to record pass, fail or skip with a short note per step; results stay in
`playtest-results.json` in the data folder. When a step fails, press **Report bug for this step** so the report
carries that step and the recent telemetry. **Report bug** (Ctrl+Shift+B) works any time; see the user guide.

**Diagnostics > Run self-test** fills in P03, P08, P14, P17, P31 and P32 when its checks settle them (notes start
"Self-test:"), without changing results you recorded yourself.

The other steps record what you saw in the game. They are not automated and do not prove game mechanics. Skip anything
unsafe for your character or ship (P25 to P27 can cost you a ship).

## Before the game

| Step | Check | Do | Expect |
|---|---|---|---|
| P01 | Window on the upper monitor | Start Nexus, move it to the upper monitor, close it and start it again. | It reopens on the upper monitor at the same size. The glance strip says OFF and "Not connected". |
| P02 | Glance view | Press Ctrl+G, then Ctrl+G again. Restart Nexus once while glance view is on. | Tabs hide and the tiles get bigger, then come back. Glance view is still on after the restart. |
| P03 | Offline knowledge | Type /ship Gladius (or a ship you own) and /lore Hurston in the Command deck. | Both answer from the local database with no internet request. If the database is empty, run Knowledge > Acquire initial knowledge first. |
| P04 | Spoken output | Ask any question with speech on, then press Stop speech while it is talking. | You hear the reply on the right device, and Stop speech cuts it off at once. |
| P05 | Voice input | Hold to talk (or Ctrl+Enter) and say "what is a Gladius". | The transcript matches what you said and waits for you to send it. Nothing runs on its own. |

## Connect

| Step | Check | Do | Expect |
|---|---|---|---|
| P06 | Game telemetry settings | In the game: Options > Game Telemetry = Yes, Local Services Access = Local Only, Game Telemetry Actions = Yes. Click Game Telemetry Passphrase to copy it. | The game shows the settings and copies a passphrase. |
| P07 | Wrong passphrase is refused | Operations > Connect official game telemetry, and paste a wrong passphrase on purpose. | Nexus says the game rejected the passphrase and stops. It does not keep retrying. |
| P08 | Connect and receive frames | Tick the alerts you want (shield/hull, fuel, engineering, survival, gameplay events, combat watch, travel watch). Connect again with the real passphrase. | Within a few seconds the glance badge changes from OFF to OK (or CAUTION/CRITICAL if something is wrong) and the status says frames are arriving. |

## Ship

| Step | Check | Do | Expect |
|---|---|---|---|
| P09 | Shields and hull tiles | Sit in the pilot seat and power on. Compare the Shields and Hull tiles with the in-game HUD. | The numbers match the HUD to within a few percent. Ship name is right. |
| P10 | Fuel tiles | Compare the H2 fuel and QT fuel tiles with the HUD fuel gauges. | Both match the HUD to within a few percent. |
| P11 | Seat and gameplay events | Leave the seat, then sit down again. Operations > Review gameplay event receipts. | Seat exit and seat entry are listed, in order. |
| P12 | Flight warnings | Open Flight warnings, tick Use official game telemetry, and fly a landing approach with gear up, then lower it. | Altitude and sink callouts while descending, a gear-up warning near the ground, and silence once the gear is down. |
| P13 | Glance readable from the game seat | From your normal seat, glance up at Nexus during flight. | You can read the badge word and the tiles without leaning in. CAUTION and CRITICAL stand out. |

## Game actions

| Step | Check | Do | Expect |
|---|---|---|---|
| P14 | List actions | Type /actions. | A list of every action the running game offers, combat and targeting actions included. |
| P15 | Confirmed landing gear | Say or type "toggle landing gear". Then say or type "/action v_self_destruct" and say "cancel action". | The gear moves once, straight away (no confirmation since 0.8.8). Self-destruct only shows a pending action, and nothing is sent after cancel. |
| P16 | Cancel and expiry | Request self-destruct (/action v_self_destruct) and say "cancel action". Request it again and wait 20 seconds without saying "confirm action". | Nothing is sent in either case. The pending action is dropped after 15 seconds. |
| P17 | Combat ids still need confirmation | Type /action with a combat id from /actions (for example a countermeasure or target-cycle id), then wait 15 seconds without confirming. | A pending action prompt appears; nothing is sent, and the proposal expires after 15 seconds. |

## Travel

| Step | Check | Do | Expect |
|---|---|---|---|
| P18 | Location and law | Operations > Review current location, quantum travel and contract, at a station and again in space. | Location and jurisdiction match the star map. Armistice zone is yes at the station and no outside it. |
| P19 | Quantum travel | Set a quantum destination and jump. Review the situation again while traveling. | Destination, ETA and distance are shown and count down. The QT fuel tile drops after the jump. |
| P20 | Travel watch | With travel watch ticked, make two or three jumps, leave an armistice zone, then review quantum fuel use and range. | After each jump it says how much fuel was used and the range left. Leaving the armistice zone is announced. |
| P21 | Tracked contract | Accept a contract and track it. Review the situation. | The contract title, next objective and objectives done match the mobiGlas. |
| P22 | Trade from here | At a trading terminal, with a recent /prices cache, type /trade-here <patch> \| <cargo SCU> \| balance \| 0 \| 120. | Buys at your current location are ranked first, then the same planet, then the same system. |

## Combat and hazards

| Step | Check | Do | Expect |
|---|---|---|---|
| P23 | Combat watch | Take a PvE fight (a low-risk bounty). Let a missile lock on and let shields take hits. | Glance goes CRITICAL on the incoming missile or hit light, "Missile warning" is spoken with your flare and chaff counts, and a weak shield face is called out. |
| P24 | After-action | Stay out of combat for at least 30 seconds after the fight. | The end of the engagement is announced and an after-action summary appears. Operations > Review combat watch lists it. |
| P25 | Low shield and hull levels | Let shields fall below your HUD warning limit (default 25%), and hull below 50%, if it is safe to do so. | The tile turns CAUTION at the limit and CRITICAL at half of it, with the word as well as the colour. |
| P26 | Atmosphere and radiation | Go on EVA, or walk into a hazardous or radiation area with Flight warnings open. | Survival alert for the atmosphere, and Geiger ticks that speed up with radiation. |
| P27 | Death and respawn | If you die anyway, respawn and check Review gameplay event receipts. | Death and respawn are listed, and the tiles come back after you board a ship again. |

## Wrap-up

| Step | Check | Do | Expect |
|---|---|---|---|
| P28 | Game closed and reopened | Close the game while connected. Wait 10 seconds, then start it again and load in. | Glance shows NO SIGNAL within about 3 seconds of closing. Nexus keeps retrying and frames resume after loading in, without pasting the passphrase again unless the game made a new one. |
| P29 | Frame rate | Note the game's frame rate in one spot with Nexus connected, then with it disconnected. | No noticeable difference, and no stutter while Nexus speaks. |
| P30 | Stop telemetry | Operations > Stop official game telemetry. | The badge says OFF, alerts stop, and nothing more is spoken. |
| P31 | Bug report | Click Report bug, describe anything that failed, and save the report. Open the file in a text editor and search it for your passphrase. | The file saves, lists your play-test results, and does not contain your passphrase. |

## Co-pilot and local AI

| Step | Check | Do | Expect |
|---|---|---|---|
| P32 | Local AI setup | Settings > Local AI > Set up local AI. Accept the download if offered, then the test message. | Each step asks first. It ends with "Test reply received" and how long it took. Note the time. |
| P33 | Chat answer speed | Ask a plain question, for example "what is a good starter ship for cargo". Repeat once during flight. | An answer with numbered sources. Note how long it took outside and during flight, and whether the game stuttered. |
| P34 | Co-pilot mode | Press Co-pilot mode and accept. Say your wake phrase, then "status report", "how is my fuel" and "where am I". | Spoken answers that match the glance tiles and your location. Turning the mode off restores your voice settings. |
| P35 | Plain-language actions | After the wake phrase, say "turn on the lights", then "lower the gear". | Each request runs once, straight away, and Nexus says what it is doing (for example "Lowering the landing gear"). Mumbled or uncertain speech is not sent. |
| P36 | Rumor, briefing and recap | Say "tell me a rumor", "what should I do next" and "session recap". | A rumor-style lead for your location (or a request to name a place), the briefing, and the session debrief. |
