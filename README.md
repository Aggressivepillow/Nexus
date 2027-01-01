# Nexus

A personal, local-first desktop companion for Star Citizen on Windows. Formerly named Krypt_Stalker (and before
that, SC Co-Pilot). Unofficial fan project, not affiliated with or endorsed by Cloud Imperium Games. Nexus's own code is MIT licensed ([`LICENSE`](LICENSE); the Star Citizen SDK parts keep CIG's terms).
Third-party licences and the open items before a public release: [`docs/THIRD-PARTY-LICENCES.md`](docs/THIRD-PARTY-LICENCES.md).

> **Status: preview 0.9.85, unsigned, not a stable release.** CI builds and tests the app on Windows. No live game,
> local AI, audio or GPU hardware acceptance, independent security audit, or signed release is claimed.
> See [Personal-only release review](docs/PERSONAL-RELEASE-REVIEW.md) and [Release gates](docs/RELEASE-GATES.md).

## What it does

Nexus runs entirely on your PC. It uses a local SQLite knowledge base, a local [Ollama](https://ollama.com) model
for conversation (no paid AI API), and deterministic offline advisors that work even with no model installed.

- **Ships and equipment:** stats, comparisons, loadouts, hardpoint fit candidates, weapon, shield and signature
  advisors, CCU paths.
- **Missions and economy:** player-reported mission history and aUEC analytics, contract comparison by net per
  hour, mission gear checks, shopping routes, trade and fuel planning that learn from your confirmed trips.
- **Fleet, hangar and inventory:** hangar availability, inventory by location and ship compartment, crafting and
  material planning.
- **Loadout page:** the local fitter opens first. Filter by group, undo changes, or open Erkul Live in a separate temporary browser. In the fitter, pick a ship, see its stats and hardpoints, choose a part for each one and watch damage, shields,
  quantum travel and the rest change. A shopping list says where to buy what you changed, what it costs, and copies to the clipboard. Built on Nexus's own saved records; parts with only older figures are marked.
- **Trading and hauling (0.9.57):** price sync downloads every UEX commodity price at once. Runs leave out illegal
  goods unless asked, skip boxes your ship or the terminals can't handle, and show estimated minutes and profit an hour.
  Also: "mixed load from here", "multi stop trade run", "where can I sell 300 SCU of gold", "price history of gold",
  "loading plan for 96 SCU", "mark Lorville as dangerous". Operations can add a hauling contract from a screenshot
  (Windows text recognition, on this PC) and send one terminal price to UEX under your own account.
- **Crime mode (0.9.60):** say or type "I would like to perform crime" or "how about we turn evil" for the best saved
  run with illegal goods and the illegal contracts.
  Tried against live UEX prices on Linux; not tried on Windows, by voice or in the game.
- **Your fleet added up:** "tell me about my fleet", "what is my fleet worth" (standard pledge prices), "how much cargo can my ships
  carry" and "what is my fleet missing", from your hangar list and the saved ship records.
- **Guns against armor:** "what does the P4-AR do against heavy armor" gives damage per shot and per second after what that armor
  weight takes off. It does not count shots to kill, because the records have no head or limb figures.
- **Outfit page:** pick armor and clothing for each place on the body by picture, see each piece's figures, the shop
  price, carrying space and weight of the whole outfit and where to buy it, and save outfits. Pictures are loaded from the
  Star Citizen Wiki while the page is open and kept on this PC; **Show pictures** turns that off. Real pictures and Windows
  are not yet tried.
- **3D view:** original hull schematics based on recorded dimensions, plus ships and characters converted on your own PC, with sockets for weapons and gear,
  their figures, build totals, saved builds and a hologram look. Nexus ships no game models and opens no game files. Not yet tried on Windows.
- **HUD window** (Ctrl+H, or the HUD button above the live displays): On foot, Flight and Map pages for a second screen, with a
  large warning when the game's missile light comes on (it gives no direction or distance). On the Map page, type `/showlocation`
  in the game chat and press **Mark this spot** to keep your own markers. Ground markers are Stanton only and may drift after a patch. The reference chart in Loadout and the HUD covers Stanton, Pyro and Nyx.
  Not tried on Windows or in the game. Markers are not sent to anyone.
- **Live shield hologram:** on the Ship tab of the live displays (and its pop-out window), the ship you are in is shown as a
  hologram with each shield side as a ring around it. Exact local models take priority over labelled schematics.
  The flat outline remains if data or graphics support is missing. Lean and climb are estimates.
- **Planner and dashboards:** a searchable catalog of 100+ local operations, expeditions, crew roles and
  objectives (personal planning records only), after-action review.
- **Voice (optional):** push-to-talk transcription with faster-whisper, Windows speech output, wake word. Since 0.8.5 voice is on by default: co-pilot mode (wake-phrase listening plus spoken replies and alerts) starts when Nexus opens, including after an upgrade. Turn it off in Settings > Alerts > Start co-pilot mode when Nexus opens. Settings > Listening > **Download Whisper model** fetches an English model (`base.en`, 145 MB, or `small.en`, 484 MB) from Hugging Face after you confirm, checks its SHA-256 and selects it. When no Whisper folder is set, Nexus downloads `base.en` this way when it opens (turn that off in Settings > Listening). Whisper runs on the CPU.
  **Faster, natural voice (0.8.9):** after the wake word Nexus stops listening about 0.7 s after you stop talking (Settings > Listening > Stop listening after a pause; the 8 s limit stays), asks the AI for a short spoken answer and starts speaking the first sentence while the rest is still being written. Settings > Voice > **Download Kokoro voice** (about 196 MB from the kokoro-onnx GitHub release, SHA-256 checked) adds Kokoro-82M, a local neural voice that sounds far less robotic than the Windows voices; it runs on the CPU and falls back to Piper or the Windows voice when its files are missing. Diagnostics > **Voice timings** shows where each voice answer spent its time. Tested in CI and the Linux container only (Kokoro measured at about 0.5 s per short sentence on a 4-core cloud CPU); not yet tested with a real microphone, speaker or the game.
  Voice never auto-executes commands; you review the draft first.
- **Achievements and sounds:** local achievements and an opt-in kill-feedback sound that reads new
  `Game.log` lines while enabled.
- **Your own crew:** add as many crew members as you like, each with a name, voice, job and story. Call them by name or job ("Mira, how are
  my shields?"); everyone else's words stay with the ship computer, and ship actions keep the same confirmations.
  Switches on their page decide what each of them may do; everything is on until you switch it off.
- **Traffic controller:** Marlow, a second character with their own voice, answers "Control", "Tower" or "ATC", places your landing or
  departure call when you ask, and calls out your hangar. They only report what the game accepted or the game log showed. Not tried in the game yet.
- **Reactions:** Nexus comments in character on contracts, zones, injuries, money, arrivals, kills and lost ships, from the
  telemetry and from `Game.log` (contracts, injuries, kills, lost ships), which it reads live and never changes. CIG has not
  approved log reading; it is on by default and has its own switch under Settings > Star Citizen.
- **Ship remarks:** board a ship and Nexus says a word about it from the saved records: role, a figure, or a quoted line about
  its looks or use. Once per ship, not in a fight, with its own switch. Not tried in the game yet.
- **Radio chatter:** off unless you turn it on. Now and then two made-up pilots have a short call over a radio sound.
  Quiet in fights, during warnings, while landing and while you or Nexus talk; "radio chatter off" stops it. Not tried in the game yet.
- **Your own phrases:** "when I say going dark, turn off the lights". One phrase stands for one thing Nexus already understands, or for a line it says back.
- **Say again, voice speed and a list:** "say that again" repeats the last thing Nexus said, warnings included. "Speak slower",
  "speak faster", "speak up" and "lower your voice" move the speed and volume sliders one step. "Add quantum fuel to my list",
  "what's on my list", "tick off quantum fuel" and "clear my list" keep a to-do list on this PC. Not tried with a real microphone.
- **Music:** "pause the music", "next song" and "what song is this?" through Windows' own media controls. No key is pressed and no account is needed. Not tried with a real player yet.
- **Faces for the crew:** pick a picture for each crew member, shown in the chat and the crew editor.
- **Your own sounds:** pick a sound file for events such as a destroyed ship, a finished contract or a missile warning.
- **Official game telemetry (opt-in):** read-only connection to CIG's Star Citizen 5.0 telemetry API on this computer,
  feeding shield/hull, low-fuel, engineering warning panel (including incoming missile and hit indicators), atmosphere
  and gameplay event alerts, plus a combat watch, on by default (missile, shield, hull, cooling and countermeasure callouts, short power advice, downed/death/respawn lines, engagement end,
  after-action summary and post-combat systems check), and a situation readout (location, jurisdiction, armistice,
  CrimeStat, quantum travel ETA, tracked contract progress and time left).
- **Stop talking:** say "stop talking", "stop" or "be quiet" while Nexus speaks and it drops the rest of that answer. Later
  warnings still speak, and it never sends or cancels a game action. Works in always-listening co-pilot mode; a headset
  works best, because through speakers the microphone also hears Nexus. Not yet tested with a real microphone.
- **Combat coach:** short spoken dogfighting tips for a pilot who is still learning, during a fight and one after it, with
  its own switch. Terms such as matching a vector or strafing are explained the first time. It only knows your own ship, never
  where an enemy is. Ask "how do I match their vector?" or "give me combat tips", or use `/dogfight [topic]`.
- **How to fight one ship:** "how do I fight a Gladius?", "can my Sabre beat a Cutlass Black?" or "how do I escape a Mantis?"
  compares the saved ship records with the ship you're flying and says where to be, what to watch for and when to leave.
- **Travel watch (opt-in):** learns quantum fuel per jump from your own jumps, tells you the range left, warns when a
  jump may be too long for the tank, and reads your saved threat reports when you arrive somewhere.
- **Hangar and CCUs:** import a HangarXPLOR `shiplist.json` or `.csv` (one row per ship, pledge LTI and warbond
  kept locally), then `/ccu-value Aurora MR | Cutlass Black` or `/ccu-hangar Cutlass Black` for standard CCU costs
  from the knowledge base's pledge prices.
- **Mining and refinery:** `/refinery-add ARC-L1 | 2h 15m` starts a refinery job timer that Nexus announces when it is
  done; `/rock mass | ore percent, ... | yield` estimates a rock's value from ore prices and kg per SCU you save with
  `/ore-set`. See the user guide.
- **Best refinery:** "where should I refine Quantainium?" (add "in Stanton" to narrow it) names the stations with the best
  yield, and "which refining method is cheapest?" reads UEX's ratings. Fetched with knowledge sync once a week, or with
  `/refinery-yields`.
- **Scan signatures:** "what is a 9510 signature?" names the ore and how many rocks; "what's the signature of Quantainium?"
  gives the figures. A fixed table of community figures, not yet checked in the game.
- **Load value and crew split:** "what is 30 SCU of RMC worth?" uses the best saved UEX sell price; "split 600k four ways
  after 50k costs" works out each share.
- **Your blueprints:** blueprints you receive are noted from the game log; ask "what blueprints do I have?" or "do I have the
  P4-AR blueprint?", and say "I have the P4-AR blueprint" for older ones. The log message is not yet seen in the owner's game.
- **Trade from here:** `/trade-here 4.5 | 96 | balance | 0 | 120` ranks cached UEX trades that buy at your current
  location first, then on the same planet or moon, then in the same system. With official telemetry connected, the
  location and `balance` come from the game; otherwise type the location as a sixth field.
- **Ask for a trade run:** say or type "best run from here with 96 SCU" (or "best trade route from Area18 with 96 SCU and 200k").
  Nexus answers from the UEX prices it has already saved, starting with buys at your location, and says how old the prices
  are. No cargo size uses your ship's hold; no budget uses your balance. Nothing is fetched. Tested with sample data only.
- **One plan for the session:** ask "plan my next two hours" or "plan a cargo run with refuel stops". Nexus orders the best saved
  trade runs near you, refuel stops when your quantum fuel needs them, and your best past contract into one timed plan.
  `/run-plan` does the same with the contracts you have open (place, pay, minutes, cargo). It uses your saved legs and learned
  trips first and marks every travel time or fuel figure it had to guess. Not tested in the live game.
- **Missions or trade:** ask "should I run missions or trade?" or "what pays best for the next hour?". Nexus compares the pay
  and time of contracts you finished with the best saved trade run from here. Past results only, not available contracts.
- **Best ship for a job:** "best fighter", "fastest ship", "best solo mining ship". Ranked by one number from the ship records,
  which the answer names. Short questions are answered straight from the records, without the AI model.
- **Stealth and signatures:** "how do I stay hidden?", "how stealthy is my ship?", "what is EM signature?". Plain-word advice from
  saved Wiki ship records and which systems telemetry reports as on; not live signature readings or detection distances.
- **Station services, claims, contracts and FPS weapons:** "nearest clinic", "nearest repair station", "how long is the claim on my
  Carrack?", "what racing contracts are there?", "best sniper rifle". From saved Wiki records; not live availability.
- **Executive hangar and server status:** "is the executive hangar open?", "are the servers up?", "what server am I on?" and
  "start a keycard timer" (also compboard and red keycard). The hangar time comes from the community tracker
  [Exec-Hangar](https://github.com/ArkanisCorporation/Exec-Hangar) or from you ("the executive hangar just opened"); status
  from RSI's status page. Both are fetched only when you ask. The server comes from the game log. Not tried in the game.
- **Settings backup:** "back up my controls" keeps a dated copy of your keybinds, game settings and saved characters.
  Operations > Restore a settings backup puts one back with the game closed. Tried on made-up files only.
- **Day and night:** tell Nexus once "the sun is setting at Lorville" and it can answer "is it night at Lorville?" or "when is
  sunrise?" for the places it knows on that planet or moon in Stanton. It never guesses before a sighting. Not tried in the game yet.
- **Event calendar:** "what events are coming up?", "when is Invictus?", "XenoThreat contracts". Dates are the usual ones from past
  years until you save CIG's real dates with `/event-set`. Nexus cannot see which events are on.
- **Trading with other players:** say "I sold a P4-AR to a player for 12k" to keep a record, `/deals` for totals, `/transfer-plan`
  to split a large payment, and `/player-price` to ask UEX what players charge (one internet request, only when you type it).
- **Org operations:** `/op-add` plans an operation with roles; sign-ups, attendance, a spoken reminder 30 minutes before and
  `/op-split` for the pay shares. Kept on this PC only; nothing is sent to other players.
- **Base projects:** `/base-add` tracks materials for a future base or any big build, with trips and saved prices. Base building is
  not in the game yet and no costs are published, so you enter the amounts.
- **Trade loops from here:** `/trade-loop 4.5 | ship | balance | 0 | 120 | live | 10` pairs a cached UEX trade that
  buys near you with a return trade that sells back at your location (or an empty run home), sized to your cargo, and
  ranks loops that fit your quantum fuel (keeping a 20% reserve) by aUEC per jump. UEX gives no distances, so jumps are
  counted from location names (same place 0, same planet or moon 0.5, another body 1, another system 3) and the seventh
  field is your own estimate of QT fuel % per jump. With official telemetry, `ship` (cargo from ship knowledge), `balance`,
  `live` quantum fuel and the location come from the game; otherwise type numbers and the location as an eighth field.
  Not tested against the live game or real UEX data yet.
- **Session log and earnings:** while official telemetry is connected, Nexus tracks time played, aUEC earned and
  spent (from your wallet balance) and contracts finished, and speaks a short recap when you log off (no frames for
  2 minutes), stop monitoring or close Nexus. `/session` shows the session so far, `/session-log` your saved sessions,
  `/session-end` ends and saves one now. Only the tracked contract is visible to Nexus. See the
  [User guide](docs/USER-GUIDE.md#session-log-and-earnings).
- **Money log:** every wallet change Nexus sees while telemetry is connected, kept between sessions on this PC. It cannot see what you bought
  or sold, so you say it ("I sold 96 SCU of Agricium for 250k") and can then ask "what did I spend money on this week?". See the
  [User guide](docs/USER-GUIDE.md#money-log). Not yet tested in the live game.
- **Confirmed game actions (opt-in):** voice, typed or button requests for actions the game allows (landing gear,
  scanner ping, lights, countermeasures, target cycling and similar), including plain words like "turn on the lights". Since
  0.8.8 each request sends one action at once; self-destruct, eject, emergency exit and jettison always ask for "confirm action". The local AI
  can pick which listed action you meant and run it (switch in Settings; say "Nexus" first to describe a problem). Combat actions
  are allowed too, with the same confirmation; never automated.
- **AI on a second GPU:** Settings > Hardware > **AI runs on its own GPU** keeps the model loaded and stops RAM/CPU
  protection from shrinking it while you play. See [Running the AI on a second GPU](docs/USER-GUIDE.md#running-the-ai-on-a-second-gpu).
- **Power plans:** say "travel power", "combat power", "stealth power" or "mining power" and Nexus sends only the
  steps not already in place (weapons off; SCM, weapons and shields on; stealth mode and weapons off; weapons off for
  the mining or salvage tool), from the game's own action list. Power tips suggest one when it fits (weapons still
  powered in quantum, weapons off after dropping into SCM, taking fire with weapons or shields off); say "yes" within
  30 seconds to run it. Nothing changes without your word. Not yet tried in game.
- **Proactive co-pilot tips:** with official telemetry connected, Nexus speaks short heads-ups before things happen:
  about 20 seconds before quantum arrival (with a nudge if you're still in NAV or shields are low), landing gear still
  down while spooling, each contract objective done and what's next, 10 and 3 minutes left on a contract, and a refuel
  reminder when you land in an armistice zone with low quantum fuel (using this session's learned fuel rate when travel
  watch is on). Settings > Alerts > Proactive co-pilot tips: Off, Quiet, Normal (default) or Chatty (adds a departure
  check when you take the pilot seat). Tips come from fixed phrasings filled with telemetry numbers, never the AI, and
  never send anything to the game. Each fires once per situation, spoken tips are at most one a minute, and a tip that
  misses its moment is dropped. Phase 2 adds landing approach callouts (gear still up, sink rate, fast approach), an
  idle nudge after 15 quiet minutes, reputation check-ins from the rank you tell it ("I'm junior with Covalex"), and
  "stop suggesting that" to mute a kind of tip ("resume tips" undoes it). Untested in a live game so far; timings
  may need tuning. See
  [docs/PROACTIVE-TIPS.md](docs/PROACTIVE-TIPS.md).
- **Co-pilot mode:** one switch for hands-free play (always listening for commands with no wake word by default, or wake phrase first in Settings > Listening > Co-pilot listening; spoken replies and alerts). Ask "status report",
  "run a pre-flight check" (doors, locks, power, fuel, hull, gear, lights), "is my landing gear up?", "are my doors locked?", "how fast am I going?" (yes or no first, from live telemetry; a question never sets off an action), "how's my fuel", "where am I", "am I wanted", "turn on the lights", "what should I do next", "tell me a rumor" or
  "session recap". Status answers come straight from live telemetry, not the AI. If Nexus hears you but drops what you
  said, the output says why and Nexus asks out loud ("did you mean...", NATO spelling). Set a callsign; say "switch to SCM mode and
  power to shields" (up to 3 actions), "undo that", "I just bought an ATLS for 75,600" or "good night" for a recap. "Remember that my org is Red Wind" is kept on
  this PC for next time (Settings > Memory > What Nexus remembers). See
  [Conversation, memory and personality](docs/USER-GUIDE.md#conversation-memory-and-personality), which also covers writing your own
  character (name, backstory and attitude). Alerts are spoken while it waits for the wake phrase, and the game's action list loads
  when telemetry connects. Every AI answer also knows your
  ship, location, law status, contract and hangar without being told, and ends with a heads-up for anything urgent. See the
  [User guide](docs/USER-GUIDE.md#co-pilot-mode-hands-free).
- **Local AI off notice:** when Ollama is not running, a line above the glance strip and one spoken sentence say so, with a
  **Start Ollama** button. Nexus never starts or stops Ollama by itself.
- **Local AI setup:** Settings > Local AI > **Set up local AI** checks Ollama and the model, offers to download it
  through Ollama, and sends one test message, asking before each step. Reasoning models (qwen3, deepseek-r1) are asked
  not to think so their reply fits the budget.
- **Pull-up and proximity warnings:** spoken automatically from official telemetry; walls are only known from the ship's own
  proximity light. Not yet tested in flight.
- **Flight warnings and incident review:** optional altitude, sink-rate, gear and radiation (Geiger) callouts from the
  official telemetry or the local [SC Telemetry Deck](https://github.com/Sokren/sc-telemetry-deck) web app, and
  manual review of a selected `Game.log` or crash log.
- **Knowledge updates:** public Star Citizen Wiki data downloads at first launch. After that, at most once every 7
  days, Nexus makes one version request and fetches only what can have changed (game data after a new Wiki game version,
  lore monthly) and writes only new or changed entries; **Update all knowledge** checks at once, and the Knowledge tab
  shows how much is downloaded; off switch in the Knowledge tab. UEX prices and persistent sync stay opt-in.
  Version checks and rollback apply to both.
- **Play-test checklist and Report bug:** a 59-step in-game walk through every live feature with pass/fail/skip,
  notes, re-test marks for fixed steps, voice timings on voice steps and a scrubbed Markdown **Export report**
  ([checklist](docs/PLAYTEST.md)), and a Report bug button (Ctrl+Shift+B) that saves one scrubbed JSON file
  with recent telemetry, connection status, diagnostics and play-test results. The passphrase is never included.
- **Self-test:** Diagnostics > Run self-test checks this PC in one click: Ollama, how much of the model sits in GPU
  memory, a real chat answer, the knowledge database, Windows speech (and Whisper, if set), the game telemetry port,
  frames and action list. Each check shows pass, warn, fail or skip with its time, fills the play-test steps the code
  can settle, and saves a scrubbed report to share (also copied to your Desktop).
- **Misheard names and room talk:** ship and place names that speech recognition broke up ("crew sader") are put right (`misheard.py`), and
  always-on listening leaves talk for somebody else alone (`room_talk.py`).
- **In your own words:** when no fixed wording fits, your local model picks which of Nexus's read-only lookups you mean, and follow-ups such as
  "and what about the Taurus?" repeat the last question with the new name (`understand.py`). It never picks a game action.
- **Check answers:** Diagnostics > Check answers puts 76 common questions with known good answers through Nexus. First it
  checks, without the AI model, that typed and spoken wordings reach the right records and that those hold the answer. Then
  your own Ollama model answers about 30 of them and each reply is graded: right answer, answer first, in-universe, no ship
  that was not in its records. A pass covers these questions only. Your chat history is not read or changed.
- **Long voice check:** Diagnostics > Long voice check has the Windows voice read sentences to Whisper without sound for
  about five hours and follows each to the part of Nexus that takes it: about 240 fixed questions and commands, then questions
  about the names in your records, then the same again read faster and slower. It runs by itself and sends nothing to the game.
- **StarStrings installer:** Diagnostics > Install / update StarStrings fetches MrKraken's community
  [StarStrings](https://github.com/MrKraken/StarStrings) text pack from GitHub, backs up your `global.ini` and
  `user.cfg`, installs it into the LIVE folder and adds `g_language = english`. Unless you switch it off, Nexus also adds
  weapon, ship part, missile and ship stats and crafting recipes from your saved knowledge to the item texts, and labels the
  parts StarStrings leaves plain, from those records and from the BeltaKoda and ExoAE packs. Optional update check (and auto-install) at start-up, and one-click restore. See the [User guide](docs/USER-GUIDE.md#starstrings-community-text-pack).
- **Updates itself when you agree:** Nexus tells you about a new version on the public Releases page, downloads and checks it, and installs it after
  your click. The installers are not signed. See the [User guide](docs/USER-GUIDE.md#updating-nexus).
- **Patch-day helper:** Diagnostics > Patch-day helper, after a game update, clears the Star Citizen shader cache
  (with a separate yes before anything is deleted), updates StarStrings and refreshes the knowledge database in one
  run. Nexus also tells you in the Command deck when the game build has changed since the last run (local check, no
  network). See the [User guide](docs/USER-GUIDE.md#patch-day-helper).
- **Ship controls cheat sheet:** Operations > Ship controls cheat sheet opens a window for the second monitor that
  reads your exported Star Citizen keybinds and shows the ship controls grouped by the game's own sections, with
  mining or salvage sections only for ships that do that work. It follows the ship in live telemetry. Read-only:
  it never presses keys or changes game settings. Also `/keybind-sheet [ship]`. See the
  [User guide](docs/USER-GUIDE.md#ship-controls-cheat-sheet).
- **MFD layouts per ship:** say "save MFD layout left shields, right power" in a ship (or add "for the Cutlass Black")
  and Nexus reminds you of that layout each time you board it. Star Citizen 5.0 offers apps no MFD actions, so Nexus
  cannot change MFD pages itself; asking it to ("switch the left MFD to shields") gets your own MFD keybinds instead.
  See the [User guide](docs/USER-GUIDE.md#mfd-layouts-per-ship).
- **Flight sticks (left/right swap check):** Star Citizen numbers joysticks js1 and js2 in the order Windows lists
  them, so dual sticks can trade places between sessions and reverse your controls. Operations > Flight sticks shows
  which stick (by name and USB id) has which number in your exported layout and in the game's active profile, says when
  they look swapped (also at launch and when the game rewrites its profile), copies the game's own console fix
  `pp_resortdevices joystick 1 2`, and can save a corrected copy of your layout as a new file for you to load in game.
  The cheat sheet then says "Left stick" and "Right stick". Also `/sticks` or "are my sticks swapped?". See the
  [User guide](docs/USER-GUIDE.md#flight-sticks).

Detailed instructions for each feature are in the [User guide](docs/USER-GUIDE.md).

**Performance tab (0.9.58):** change the game's saved graphics settings from Nexus, or let it try them one launch at a time
and keep what is clearly faster ([how](docs/USER-GUIDE.md#performance-tab-finding-the-best-graphics-settings)). Not yet tried on a real game install.

## Quick start (Windows)

1. Install Python 3.12 and, if you want conversation, [Ollama](https://ollama.com). Then use Settings > Local AI > Set up
   local AI, or run `ollama pull qwen2.5:3b` yourself.
2. `python -m pip install -r requirements.txt` (add `-r requirements-voice.txt` for voice).
3. `python launch.py`
4. The knowledge base downloads in the background the first time Nexus opens (about 5–10 minutes) and refreshes at
   later launches. To do it by hand, or import your original knowledge ZIP, use the **Knowledge** tab.
5. In **Command deck**, try `/help`, `/ship Gladius` or `/compare Gladius | Arrow`. Choose the `offline`
   performance profile in **Settings** to use the advisors without a model.

Prebuilt installers come from the [Windows workflow](.github/workflows/windows.yml) artifacts. Verify the SHA-256
against the run's `SHA256SUMS.txt`. The installer is per-user and keeps your existing data across upgrades.

## Gameplay commands

`/ship Gladius`, `/compare Gladius | Arrow`, `/loadout Gladius`, `/rank weapon | 3`, `/missions salvage`,
`/mining 1`, `/salvage 2`, `/trade 100 | 50000 | 100 | 200 | 500`, `/hangar-add Gladius | Area18`, `/hangar`,
`/inventory-set Medpen | 5`, `/inventory`, `/route Aberdeen | Hurston`, `/profile`, `/prices Gold`.

Voice reminders: say or type "remind me in 20 minutes to check my refinery" (or `/remind 20m check refinery`,
`/reminders`, `/remind-cancel 1`). Nexus shows and speaks the reminder when it is due, and keeps it across a
restart. See [Voice reminders](docs/USER-GUIDE.md#voice-reminders).

`/prices` makes an explicit request to the public UEX API. All other commands use local data. Snapshot values are
versioned, not verified current. Fit reports don't certify compatibility, mission suggestions don't certify
availability, and prices don't guarantee stock.

## Game telemetry

Star Citizen 5.0 adds an official local telemetry API from CIG (gRPC on `127.0.0.1:2942`, passphrase protected, with
an optional action API). See the [official telemetry documentation](https://developers.robertsspaceindustries.com/sc/sdk/5.0.0/telemetry/).
Nexus connects to it directly, using the SDK 5.0.4 schema vendored in `third_party/starcitizen-sdk-5.0.4`.
See [Official game telemetry and actions](docs/OFFICIAL-TELEMETRY.md) for setup, limits and what was tested.
In short:

- **Read-only stream.** In the game, set Game Telemetry to Yes, keep Local Services Access on Local Only and copy
  the Game Telemetry Passphrase. In Nexus, choose alerts under **Operations**, then **Connect official game
  telemetry**, or just open Nexus: with **Connect game telemetry when Nexus opens** on (default) it asks for the
  passphrase once at launch. The passphrase is saved encrypted for your Windows account (DPAPI) and goes only to
  `127.0.0.1:2942`. If the game ever rejects it (you regenerated it), Nexus forgets it and asks for the new one.
- **Game actions.** Also set Game Telemetry Actions to Yes. **List the allowed game actions**, then type
  `/action v_invoke_ping` or say a bound phrase such as "toggle landing gear". Nexus shows the pending action; it
  is sent only when you say "confirm action" or press **Confirm the waiting action** within 15 seconds.
  Every action the game lists is allowed, combat and targeting included; self-destruct, eject, emergency exit and jettison always wait for a confirmation.
- The official stream has no kill events, so the achievements kill counter still reads `Game.log`. The stream
  reports incoming missile and hit warning lights, but not who is targeting you.

The SC Telemetry Deck bridge still works as an alternative source for Flight warnings.

**Second monitor.** While connected, the glance strip under the header shows a level badge (OK, CAUTION,
CRITICAL, NO SIGNAL) and large tiles that follow your situation, in flight for shields, hull, fuel and warning lights. **Glance view** (Ctrl+G)
hides the tabs for an upper monitor and fills the space with the live display, and Nexus reopens where you last closed it (falling back to a connected screen).
Rendered offscreen in CI only; not yet checked on real multi-monitor Windows hardware.

**Tabs (owner request 2026-12-20):** the main screen keeps the header, glance strip, Glance view and
Co-pilot mode; Play-test and Report bug (Ctrl+Shift+B still works) moved to **Diagnostics**. Knowledge downloads,
automatic sync, Wiki/UEX schedules, deltas and rollback moved from Diagnostics to their own **Knowledge** tab. Both
tabs share one results log and progress bar, which moves to whichever of the two you open.

**Live displays** are built into the **Command deck**, above the chat (drag the bar between them to resize).
**Pop out** (or Ctrl+L) also opens them in a separate window for a second monitor. Five tabs, drawn in Nexus's own style:
**Ship** (a plan view of your ship inside a compass ring that turns with your real heading, shield arcs per face,
hull and shield bars, gear, lights, doors, boost and warning chips), **Quantum** (spool and calibration rings, then a
tunnel with time and distance left, then an arrival flash), **Body** (a figure tinted by overall health, a heartbeat
trace at the reported rate, condition tags such as low oxygen, too cold, hungry or intoxicated pointing at the body,
and vitals) and **Status** (CrimeStat, armistice and jurisdiction, and the game's FPS, frame times, GPU, video memory,
ping, packet loss and server FPS with short history lines). With **Auto-switch tabs** on, it jumps to the
tab that fits when you start quantum travel, leave your seat, get downed, fly, fight, mine, salvage or scan; the
badge and effects (mining beam, salvage beams, scan rings, combat reticle) change with the activity.
**Displays that follow you.** The four glance tiles change with the situation too: shields, hull and fuel in flight;
weakest shield side and decoys in combat; speed, height, sink rate and gear with the gear down; doors when landed or in a
hangar; time and distance left in quantum travel; health, oxygen, food and water on foot. The badge and headline keep
watching shields, hull and fuel while other tiles show. Changes fade over about a third of a second. Danger and quantum
travel switch at once, other changes must last about a second, and combat stays for 8 seconds after the last hit. The box
beside Glance view follows you, never switches, or pins one view ("combat view", "automatic view" by voice). **Settings > Display >
Motion: Reduced** stops fades and moving effects; Match Windows follows Windows' Animation effects setting. The ship outline follows
its role in the knowledge base. Tested offscreen only: how the game names hangars, and frame-rate cost on the owner's PC,
are unconfirmed.
**Movement.** Dials, gauges and shield arcs glide between telemetry frames (about four a second) instead of jumping; percentages
in words always show the reported value at once. Displays draw up to 60 times a second and slow down to 30 or 20 by themselves when
drawing takes too long. A shield side that just lost strength flashes, critical tiles breathe, tabs and buttons fade, and pages glide
under the mouse wheel. The mark beside the name shows whether Nexus is ready, listening, hearing you, thinking or speaking; it follows
Nexus's state, not the sound level. **Motion: Reduced** turns all of this off.
What it cannot show: the game sends no pitch, roll or position, so climb angle and bank are estimates from vertical
speed and turn rate and are labelled as such, and it reports overall health only, not injuries per body part.
Performance needs the game's telemetry debug info (`server.game.telemetry.debug.displayinfo` in `user.cfg`).
Mining, salvage and scanning are recognized from the seat's operator mode; the stream has no laser or rock data.
The **Tools** tab (it opens by itself when you start mining or salvaging) shows each mining laser, salvage head and
tractor beam on your ship with its module slots: laser power and range, extraction, modifiers (resistance, instability,
charge window, inert materials and so on), active modules with their uses and duration, scraper modules with their
speed, radius and efficiency, and tractor range and force. Each tool has its own animated head and beam colour, and
the Ship tab's mining beam uses that colour. Parts come from, in order: names the game reports in its weapons list
(not yet confirmed to include mining or salvage heads), **Edit my fit** (your choice per mount, saved in
`tool_fits.json` in the data folder), then the knowledge base's stock loadout. Stats are knowledge-base data; laser
power with modules and summed modifiers are estimates, not the game's exact stacking. Salvage modules are shown one by
one, not combined. When the ship has a mining laser, a **Gadget** box picks the hand-placed mining gadget you put on the
rock (BoreMax, Okunis, OptiMax, Sabir, Stalwart, Waveshift, from the knowledge base's mining items). Its modifiers are
added to each laser's figures (an estimate, like the modules), it blinks on the drawn rock, and the footer repeats the
game's warning: one gadget per rock. The pick is not saved; Nexus cannot see which gadget you placed. For 4.10.3 the
Wiki's raw modifier numbers differ from the in-game description for some gadgets (for example OptiMax resistance -25%
in the data, -30% in the text); Nexus shows the data values.
Rendered offscreen in tests only; not yet checked in a live game.

## Death screen

When you die (telemetry) or lose your ship (live game log), Nexus shows a short full-screen message with a sound, a different
one each time (owner request 2026-12-27). A death also shows a quote about war or survival, with its source (100 of them), or one
of 20 joke lines written for Nexus (owner request 2026-12-31; switch on the same card). Deaths take turns between "WASTED" (with a flash) or "YOU DIED" and 18 funny headlines. Two looks, seven sounds computed by Nexus itself, your own words and sound files,
a choice of monitor and Preview buttons, all under Settings > Voice > Death screen, where it can be switched off.

The WASTED screen is a lowercase "wasted", white over deep red or red over a greyed scene, drawn by Nexus (owner request
2027-01-01). "Choose my WASTED sound" and "Choose my YOU DIED sound" copy a sound file of yours into Nexus's data folder and play it with
that screen. With your own sound the word "wasted" lands 2.4 seconds in, after the file's build-up. Set Look to "Only WASTED
and YOU DIED" to leave out the funny headlines.

It is an ordinary always-on-top window that clicks and keys pass through. Nothing is injected, no game memory or screen is
read, and no other game's art, fonts or audio are included. It does not show over a game in exclusive Fullscreen; use
Borderless. CIG has not approved it; no statement allowing or banning such a window was found. Not yet tried on Windows or
over the game.

## Current scope and retired features

This is a single-user build. These earlier features are retired from the supported app:

- Peer sharing, LAN crew exchange, network listeners and remote reporting.
- Unofficial game telemetry adapters and game endpoint probes (only CIG's official API is used, see above).
- The old automatic `Game.log` watcher (replaced by the live reader under Reactions, which you can switch off).
- Overlays inside the game (the one window over it is the optional death screen below), key sequences and macros.

Game actions use the official API with one optional exception. [Countermeasure keys](docs/USER-GUIDE.md#optional-countermeasure-keys)
can send one Windows key press per clear voice request. New desktop profiles start with H for decoy and J for noise. Turn them off in Operations > Game actions > Countermeasure keys. No timed holds or automatic repeats.

## Privacy and security

- Local AI by default: Ollama over loopback, no proxy, no redirects; cloud-labelled model names are rejected.
- Optional: sign in with your own ChatGPT Plus or Pro plan (Settings > Local AI) and ChatGPT writes the answers to open questions. Off until you
  sign in, never used in private mode, and each such answer says so and lists what was sent. Tested against a stand-in for OpenAI only, not yet with a real account.
  A second switch, off by default, lets ChatGPT also work out which Nexus lookup a new wording means. It can't pick a ship action.
  A third switch, also off by default, lets ChatGPT search the web for open questions, or when you say "search the web for ...". The question and the search words go online
  through OpenAI; the answer shows the words that were used and the pages. Never in private mode. Not tried with a real account either.
- No background network calls except these launch checks, each with an off switch: the knowledge base downloads from
  the Star Citizen Wiki if it is empty, and at most once every 7 days fetches only what can have changed: game data after
  a new Wiki game version, lore monthly (Knowledge tab), and Whisper `base.en` downloads if no voice model is set (Settings > Listening). Price lookups
  happen only when you ask, or when you enable persistent knowledge sync or the StarStrings start-up check.
- No game memory reading or input injection. The only game files Nexus changes are the StarStrings `global.ini` and
  the `g_language` line in `user.cfg`, when you install StarStrings (backed up first).
- The patch-day helper deletes only the build folders inside `%LOCALAPPDATA%\Star Citizen` (the shader cache),
  after you confirm, and never follows links or touches anything outside that folder.
- No raw log lines, file paths, handles or tokens are stored. Private mode stops tracking and history.
- Local data is stored unencrypted in `%LOCALAPPDATA%\Nexus`. Use Windows disk encryption.

See the [Threat model](docs/THREAT-MODEL.md).

## Development

```bash
python -m unittest discover -s tests -v   # ~1,090 tests; Qt tests skip without PySide6
python scripts/run_tests.py --max-skips 0 # what CI runs: fails if Qt or gRPC tests would be skipped
python scripts/run_tests.py --shard 2/3   # one of three equal parts (Windows CI runs the 3 parts on 3 runners)
python scripts/source_security.py         # source policy gate
```

The Tests workflow runs on every pull request and every push to `main`: the full suite with headless Qt and a coverage floor plus
the desktop and old-data smoke tests on Linux, and the full suite plus the real Windows speech engine (rendered to
a WAV file, since runners have no speakers) on Windows. Still manual: the live game, a real microphone and
speakers, Piper, a real Ollama model and the installed app on your own PC. The chat request path itself (prompt,
streaming, missing-model and not-running messages, no proxy or redirects) is tested against a fake Ollama server on
`127.0.0.1:11434`, so a real model's answer quality and speed are what remain unverified.

The Windows workflow runs the tests with Qt, a strict dependency audit, PyInstaller packaging, a frozen-app smoke
test, the Inno Setup installer and an upgrade check. It runs on manual dispatch or when a push to `main` changes
`.github/build-request.txt`. See [CLAUDE.md](CLAUDE.md) for conventions.

## More documentation

- [User guide](docs/USER-GUIDE.md)
- [Proactive co-pilot tips](docs/PROACTIVE-TIPS.md)
- [In-game play-test checklist](docs/PLAYTEST.md)
- [Feature acceptance matrix](docs/FEATURE-ACCEPTANCE.md) and [Remaining gaps](docs/REMAINING-FEATURE-GAPS.md)
- [Technical review](docs/TECHNICAL-REVIEW.md)
- [Historical phase notes](docs/PHASE-NOTES.md)

The original prototype scripts (`legacy/`) were removed in December 2026 and remain in git history.

Data references: [Star Citizen Wiki API](https://api.star-citizen.wiki/developers),
[UEX API](https://uexcorp.space/api/documentation/id/get_commodities_prices/).
