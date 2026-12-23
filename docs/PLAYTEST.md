# In-game play-test checklist

Generated from `sc_copilot/playtest.py` for Nexus 0.9.27; regenerate with `python -m sc_copilot.playtest > docs/PLAYTEST.md`.

One walk through every live feature. In Nexus, press **Play-test** under the glance strip (or Diagnostics >
**Play-test checklist**) to record pass, fail or skip with a short note per step; results stay in
`playtest-results.json` in the data folder, with the Nexus build each one was recorded on. When a step fails, press
**Report bug for this step** so the report carries that step and the recent telemetry. **Report bug** (Ctrl+Shift+B)
works any time; see the user guide.

The window opens on the next step to do and moves on after each result. **Show** picks all steps, only the steps
still to do, or only the features new since the 0.8.7 play-test (P37 onwards). A step that failed on 0.8.7 and has
been fixed since (P04, P11 to P13, P15, P16, P25, P33 to P36) is marked RETEST and counts as still to do.
Steps marked (voice) record the voice timings Nexus measured while the step was open: time to first spoken word and
where it went (transcribing, AI, speech). **Export report** saves a Markdown report to the `reports` folder and your
Desktop and copies it to the clipboard, scrubbed like a bug report, to paste into the project thread.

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
| P11 | Seat and gameplay events | While parked, search Operations for "seat" and press Review gameplay event receipts to enable tracking if needed. Leave the pilot seat, sit down again, then press Review gameplay event receipts again. | Seat exit and seat entry are listed, in order. |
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
| P34 | Co-pilot mode (voice) | Press Co-pilot mode and accept. Say "status report", "how is my fuel" and "where am I" (no wake word is needed while it is always listening; with Settings > Listening > Co-pilot listening = Wake phrase first, say "copilot" first). | Spoken answers that match the glance tiles and your location. Turning the mode off restores your voice settings. |
| P35 | Plain-language actions (voice) | In co-pilot mode, say "turn on the lights", then "lower the gear". | Each request runs once, straight away, and Nexus says what it is doing (for example "Lowering the landing gear"). Mumbled or uncertain speech is not sent. |
| P36 | Rumor, briefing and recap (voice) | Say "tell me a rumor", "what should I do next" and "session recap". | A rumor-style lead for your location (or a request to name a place), the briefing, and the session debrief. |

## New: voice and personality

| Step | Check | Do | Expect |
|---|---|---|---|
| P37 | Kokoro voice (Emma) | Settings > Voice > Download Kokoro voice (click it again if you downloaded Kokoro before: it adds a 3 MB pronunciation file). Pick Nexus signature and click Test Kokoro voice. Then ask "what is a Drake Cutlass Black" with speech on. | A natural British voice, not the Windows voice. Ship and maker names are said as words, not spelled out letter by letter. Note any name it says wrong. |
| P38 | Personality packs | Settings > Character > Personality pack: pick each pack (Nexus, Wingman, Chief, Ghost, Rook, Netrunner, Hikari) and click Hear this pack. Keep the one you like and press Save settings. Then click Write your own character, fill in the example, press Save and use, and ask "who are you?" and one ordinary question. | Each pack sounds clearly different (voice and short lines such as "Copy." for Wingman). Your own character answers under its own name and in its attitude, in the same voice as before, and still gets the facts right. Note any pack that sounds wrong or robotic. |
| P39 | Comms effect | Settings > Voice > Comms effect: try Off, Helmet mic, Ship comms, Long-range radio and Datalink, clicking Test Kokoro voice each time. | It starts on Off. Ship comms has a short squelch click at the start and end. Every setting is still easy to understand over game audio. |
| P40 | Banter and jokes (voice) | In co-pilot mode say "tell me a joke", then ask "are you alive?". Set Settings > Character > Banter and jokes to Off and ask for a joke again. | An original joke in the pack's style and a hidden reply. With Banter Off, actions get no funny remarks, but asking for a joke still works. |
| P41 | Always listening, no wake word (voice) | Press Co-pilot mode. Without a wake word say "status report". Then talk to a friend or play a video with speech for a minute. | "Status report" is answered without a wake word. Other talk gets no reply (the status line says "Voice not sent"), and Nexus never answers its own voice. |
| P42 | Voice answer speed (voice) | In co-pilot mode ask five things: "how is my fuel", "what is a Gladius", "where am I", "what should I do next" and one question of your own. Then open Diagnostics > Voice timings. | Status answers start within about 2 seconds of you stopping talking; AI answers start speaking before the whole answer is written. The step records the timings; note any answer that felt slow. |
| P43 | Typed answers stream | Type a question such as "what is a good starter ship for cargo" in the Command deck, with Speak replies on. | Words appear as the AI writes them, then the draft is replaced by the checked answer with sources. Speech starts before the answer is finished. Note how long the first words took. |
| P44 | Callsign, memory and home (voice) | Set Settings > Character > Your callsign. In co-pilot mode say "I'm flying the Cutlass Black", "my home is Area18", then "what do you remember", "where is home" and "forget my home". Say "good night" at the end of the session. | Nexus uses your callsign now and then, remembers the ship and home for the session, forgets the home when asked, and "good night" gives a spoken recap. |

## New: knowledge and setup

| Step | Check | Do | Expect |
|---|---|---|---|
| P45 | Knowledge downloads in the background | Start Nexus and open the Knowledge tab while it updates (or press the refresh button there). Keep using the chat meanwhile. | The chat says when the download starts and finishes, the total % bar moves, and buttons and voice stay usable. A launch with nothing new finishes quickly. |
| P46 | Blueprint unlocks | Type "which missions unlock the <item> blueprint" for a blueprint you want (or /blueprint <item>). | A list of missions with the chance each one drops the blueprint, from the local database. Note any blueprint with no missions listed. |
| P47 | What is it worth (voice) | Ask, typed or by voice: "can I sell a P4-AR?", "what does Quantanium sell for?", "what's a Cutlass Black worth?". | Answers from local data only: best place to sell, price new and cheapest place, or that no shop buys it. Ships give the in-game, rental and pledge price. Note any price that looks wrong against the in-game terminal. |
| P48 | Flight sticks | Operations > Flight sticks with both sticks plugged in. Ask "are my sticks swapped?". If they are, press Copy console fix and paste it in the game console (~). | Nexus names your left and right VKB stick and says whether js1 and js2 are swapped. After the console fix the left stick controls what you bound to it. |
| P49 | AI on its own GPU | Settings > Hardware: AI runs on its own GPU is ticked. Ask two questions a minute apart, then run "ollama ps" in a terminal. | ollama ps says 100% GPU. The second answer has no long model load in Diagnostics > Voice timings or the self-test. |
| P50 | Passphrase asked at launch | In the game, regenerate the Game Telemetry Passphrase, then start Nexus (or let it reconnect). | Nexus says the passphrase was rejected, asks once for the new one, saves it and connects by itself next launch. Cancel stops it asking. |

## New: in the ship

| Step | Check | Do | Expect |
|---|---|---|---|
| P51 | Live displays | With telemetry connected, watch the live displays above the Command deck chat: turn the ship, start a quantum jump, go on EVA. Press Ctrl+L to pop them out. | The Ship tab compass turns with your heading and shows shield faces, Quantum shows spool and time left, Body shows health and vitals, and the tab and glance tiles switch with activity: hangar, gear down, combat, quantum, on foot. No flicker, and the game keeps its frame rate. The pop-out window works on the other monitor. |
| P52 | Spoken pre-flight check (voice) | Landed in the pilot seat with a door open: say "run a pre-flight check", then "are my doors locked" and "is my gear down". | Nexus leads with what to fix (the open door first), then what is fine. Quick questions get one-line answers that match the ship. |
| P53 | Power plans (voice) | Say "what power plans do you have", then "travel power" and "combat power". Start spooling quantum with weapons powered and say "yes" to the tip. | Each plan sends only the steps not already in place (for example weapons off for travel). The quantum tip offers to power weapons down, and "yes" within 30 seconds does it once. |
| P54 | Co-pilot tips and muting (voice) | Make a quantum jump, then fly a landing approach with the gear up. After a tip, say "stop suggesting that". Later say "resume tips". | An arrival tip before you drop out, a gear-up callout below about 150 m, and that kind of tip stops after "stop suggesting that" until you resume tips. |
| P55 | Several actions and undo (voice) | Say "switch to SCM mode and turn on the lights", then "undo that" and "what did you just do?". | Both actions run in order; undo sends the opposite action and Nexus reads back what it sent. If one part cannot be matched, nothing is sent and Nexus says why. |
| P56 | MFD layouts (voice) | In your ship say "save MFD layout left shields, right power and centre radar". Leave the seat and board again. Ask "what's my MFD layout" and "switch the left MFD to shields". | An MFD reminder once per boarding, your saved layout read back, and an honest answer that Nexus cannot switch MFDs, with your own MFD keybinds. |
| P57 | Mining and salvage tools | Sit in a mining or salvage ship and enter mining or salvage mode. Pick a gadget in the Tools tab. | The Tools tab opens by itself and shows the right laser or salvage heads with their modules. A picked gadget changes the laser figures and blinks on the drawn rock. |
| P58 | Idle nudge and reputation | Tell Nexus "I'm junior with Covalex" (or your contract giver). Finish three of their contracts. Another time, sit landed for 15 minutes without talking to Nexus. | A reputation check-in after the third finished contract, and one idle nudge that mentions your goal or contract. |
| P59 | Wrap-up: export the report | Press Export report in this window. | A Markdown report is saved to the reports folder and your Desktop and copied to the clipboard. Paste it in the project thread. It has no passphrase or user name. |
