# Nexus — desktop preview user guide

This unofficial Windows preview is a local companion, not an in-game HUD or verified sensor interface. Use the newest successful artifact only after deciding to begin acceptance testing. The current development source may be newer than the compiled preview.

## Setup and first launch

1. Open the successful GitHub Actions run matching the intended commit, download the preview artifact, extract it, verify the installer SHA-256 using `Get-FileHash -Algorithm SHA256 .\Nexus-Setup-<version>.exe` in the installer folder, and compare with the trusted run's `SHA256SUMS.txt`. The preview is unsigned; a hash is not a publisher signature. Keep Windows security protections enabled.
2. Install as a standard Windows user. Open the Start menu shortcut. Go to Diagnostics > Guided setup / readiness checklist. The installer includes the application Python runtime but not Ollama, model weights or the original knowledge ZIP.
3. Nexus downloads the knowledge base automatically the first time it opens, on its own background job (about 5–10 minutes; buttons and voice stay usable, the chat says when it starts and finishes, and Diagnostics lists each category). After that, at most once every 7 days, a launch makes one request for the Star Citizen Wiki's current game version and fetches only the parts that can have changed: game data (ships, locations, missions, items, crafting blueprints) only when that version changed (a category that failed last time, or that isn't stored yet, is fetched at the next launch), and lore (creatures, NPCs, Galactapedia) once a month. Everything is saved on your disk as it downloads, so closing Nexus or a crash loses nothing. Otherwise the chat says the knowledge base is up to date. Only new or changed entries are written. The Wiki API has no "changed since" query that Nexus uses, so a part that is due is downloaded whole and compared on your PC. If the Wiki can't be reached, existing knowledge is kept and it tries again next launch. Up to 3 categories download at once, Wiki requests are spaced at least 0.1 s apart (at most 10 a second), and if the Wiki answers "too many requests" Nexus waits briefly and retries, and if it keeps refusing, stops starting new categories and leaves the rest for the next run; the download time with these settings has not been measured against the live Wiki yet. Closing Nexus stops the update between categories. While it downloads or checks, a bar above the results log on the Knowledge and Diagnostics tabs shows the total % complete (by category, so a large category holds the bar for a while); automatic sync shows the same bar for how far its current cycle has got. The top of the Knowledge tab shows the percent downloaded; **Update all knowledge** there checks at once instead of waiting for the week. Turn it off with Knowledge > Download the knowledge base if missing and update it when Nexus opens. Not tested on Windows hardware or against the live Wiki yet. To run it by hand, select Knowledge > Download or refresh the Wiki records (internet). Confirm the request; it runs in the background like the launch download, so other buttons stay usable, and the same bar shows the total %. Validated ships, game locations, missions, every player-relevant item group (weapons, attachments, armor, clothing, food, medical, mining modifiers, FPS items and all vehicle items, filed as items_TYPE categories), creature/NPC indexes and the full English Galactapedia are committed independently. Review the final report and rerun if necessary; successful targets are retained. Sources are community projects (Star Citizen Wiki API and starcitizen.tools) and can lag a patch, so counts do not prove completeness. Galactapedia text is Cloud Imperium content cached on your PC for personal reference; nothing is bundled with Nexus. Use /lore topic or /lore exact title to read an article offline; /creature and /npc show a short lore excerpt when an article with the same title exists, and fall back to the Galactapedia article when the wiki has no entry. The Wiki API pages over non-unique sort keys, so location, mission and item lists are collected in several differently ordered passes and accepted only when the union matches the provider's total. Alternatively, import your original `Star_Citizen_AI_KnowledgeBase.zip` with Diagnostics > Import verified knowledge update and its trusted SHA-256. The original snapshot should yield 19,139 records. The snapshot version is not guaranteed current. Use a backup before full replacement; a full import invalidates category rollback history.
4. In Settings choose `offline` performance to use deterministic advisors without a model; Save settings. For conversational AI, install Ollama separately from its official source, review the model setup command and download a supported local model yourself (default `ollama pull qwen2.5:3b`). Start Ollama, choose Light, save and select Diagnostics > Check selected local model. Availability does not prove inference quality. Start without optional model tools or older-memory retrieval.
5. In Command deck try `/help`, `/ship Gladius`, `/compare Gladius | Arrow`, `/daily-briefing`, `/status`. Unknown or stale values should be identified as such.

## Workspaces

- Command deck: questions, slash commands, push-to-talk, optional wake and hands-free conversation, stop speech.
- Operations: log monitor, knowledge import, profile, inventory, hangar, session journal, replay, independent companion window and opt-in local reminders. Use Find game log or Select log to opt in. Stop monitoring ends the watcher.
- Settings: model, performance, personality, voice, optional model tools and older conversation retrieval. Light is a conservative starting point; it is not an FPS guarantee.
- Diagnostics: readiness, local model check, privacy-minimal health report, explicit network requests, verified knowledge updates, update history and coverage. Review patches rather than automatically trusting the newest provider version.
- Planner: search by operation title, slash command, category or operation type; choose a category to narrow results. Read the operation type (local advisor, changes local records, internet request, or internet + local cache) before running. Use the argument example as a format hint; no examples execute automatically. `/planner-help shield` searches the same catalog from Command deck. The graphical loadout editor checks snapshot compatibility separately from scenario optimization. Examples are not actual game prices or mechanics.
- Dashboards: mission board (add/change state), engineering, fleet, pledges, knowledge, backup/restore, crew networking and application CPU/disk report.

## Second monitor (glance strip and window placement)

Nexus is laid out to sit on a monitor above or beside the game and be read with a quick glance.

- **Glance strip** under the header: a badge with the overall level (OFF, NO SIGNAL, OK, CAUTION, CRITICAL), a one-line headline of what needs attention, and fixed tiles for shields, hull, H2 fuel, QT fuel and lit warning lights. The four tiles change with your situation (see Live displays); pick **Fixed (never switch)** to keep the same reading in the same spot. Thresholds follow your HUD warning limits; incoming missile, hit and proximity lights are always critical. NO SIGNAL means no frame for 3 seconds.
- **Glance view** (button or Ctrl+G) hides the tabs, enlarges the numbers and shows the live display under them when there is room; press Ctrl+G again to get the tabs back. The choice is remembered.
- **Advanced** (0.9.79): on Operations, Knowledge and Dashboards, buttons you rarely need are folded under **Advanced** at the bottom of their card. Click it to open them. The search on Operations finds them too and opens the right one.
- **Text panel** (button, off at first and remembered): every tab fills the window; press it to see the chat on the Command deck and the results on Diagnostics and Knowledge. With it off the question box stays along the bottom. It opens by itself for a typed question, a button that writes a result, or an action waiting for your yes; a dot on the button means there is new text.
- **Wide screens** (for example 3440 x 1440): with the text panel on, the chat stands beside the live displays and the Diagnostics and Knowledge buttons beside their results, pages of buttons use up to four columns, and Glance view, Co-pilot mode and the view picker move up to the banner line. It follows the window's shape by itself; drag the line between two sides to change their share.
- **Window placement** is saved when Nexus closes and restored next launch, including maximized state. If that monitor is no longer connected, Nexus opens on a connected screen instead of off-screen. On first launch it prefers a monitor above the primary (game) display.
- Only the window rectangle, maximized flag and glance-view choice are stored, in `window.ini` in the data folder.

### Live displays (Ctrl+L)

**Live displays** are built into the **Command deck**; with the text panel on, drag the bar between them and the chat to resize.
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

## Running the AI on a second GPU

If the game runs on one graphics card and Ollama on another (for example the game on an RX 9070 XT and the AI on an RX 6700 XT with 12 GB):

1. Pin Ollama to the AI card. With AMD and Vulkan, set the Windows user variable `GGML_VK_VISIBLE_DEVICES` to that card's number (Ollama's server log lists each "inference compute" device), then restart Ollama from the tray. With NVIDIA use `CUDA_VISIBLE_DEVICES`. See [Ollama's GPU docs](https://docs.ollama.com/gpu).
2. **AI runs on its own GPU** (Settings > Hardware) is on by default. On the first launch after this change an older saved "off" is reset to on once; untick it and Save if the AI shares the game's GPU. With it on, Nexus keeps the model loaded the whole time it is open, with or without Star Citizen, and loads it again within a couple of minutes if something else unloads it (not when you press Unload the model, until you ask something or load it again). It unloads by itself within half an hour after Nexus closes. Nexus also asks Ollama not to keep a copy of the model in system memory. Tested with a stand-in for Ollama; not yet measured on a graphics card, and the optional RAM/CPU protection no longer drops the model to Light while the game is busy (it still stops below 2 GiB free RAM). In the managed Gameplay policy, the system RAM reserve drops to at most 4 GiB, CPU load no longer caps the size, and Quality (14b) is allowed if the VRAM estimate for that card fits.
3. In Settings > Local AI pick the model and profile. On 12 GB, `qwen2.5:7b` with Balanced (8K context, 650-token replies) has room to spare. `qwen2.5:14b` with Balanced fits but is close to the limit, and Quality (12K) may spill onto the CPU. Nexus sends its own context size, so Ollama's `OLLAMA_CONTEXT_LENGTH` doesn't change Nexus answers. **Reply token ceiling** under Local AI can lower the reply length; it can't go above the profile's.
4. Run **Set up local AI**, ask one question, then run `ollama ps` in a terminal: PROCESSOR should say 100% GPU.

Not tested on real hardware: Nexus can't see which GPU Ollama actually uses, so step 4 is the check.

## Answers from your ChatGPT plan (optional)

With a ChatGPT Plus or Pro plan you can let ChatGPT write the answers to open questions. Your local model stays the default until you sign in, and it answers whenever ChatGPT can't.

1. Open **Settings > Local AI**, go to **ChatGPT plan (optional)** and choose **Continue with ChatGPT**. Your browser opens OpenAI's own page; Nexus never sees your password.
2. Allow Nexus to use your plan. Nexus then lists the models your plan offers and picks the first one. Choose another under **ChatGPT model**.
3. Ask as usual. The line by the chat box says **Using ChatGPT plan**, and each answer ends with what was sent.

- **What is sent:** your question as text, matching public records, how your character speaks, and up to four earlier questions that ChatGPT answered in the last half hour. Two switches add your ship and location, or your callsign, home, profile and what Nexus remembers. Your wallet, money log, game log, inventory and voice recordings are never added. **See exactly what was sent last** shows the whole request.
- **Let ChatGPT work out what you mean** is a separate switch, off until you turn it on. When your wording is new, ChatGPT picks which Nexus lookup answers you, also in follow-ups like "is it fast?". It gets your words, the list of
  lookups, and the question before it when yours leans on it (with the start of its answer only if ChatGPT wrote that one). The answer itself still comes from Nexus, and it can never pick a ship action. The chat says each time that ChatGPT read your question.
  It adds one request to your plan per new wording. If ChatGPT is slow (about 8 seconds) or away, the local model does it. Speech that was not clearly meant for Nexus is never sent for this. It needs **Settings > Memory > Understand new wordings** on.
- **Let ChatGPT search the web** is off until you turn it on. For open questions about something recent, such as a new patch, news or a guide, OpenAI then searches the web. You can also ask for it: "search the web for mining guides",
  "look up the Idris price online", or "search the web for that" after a question. The question and the search words go online. A search you ask for sends only its words and the last few questions ChatGPT answered, never your ship or
  profile. For other open questions, what your two switches add goes to OpenAI too; ChatGPT is told to keep it out of the search words, but Nexus can't enforce that. Each answer shows the search words and numbered pages; click one to open it.
  Pages can be wrong or out of date. If your ChatGPT model can't search, Nexus says so and answers without it. A search counts toward your plan. There is no web search without the ChatGPT sign-in.
- **What never uses it:** warnings, callouts, reactions, ship commands, slash commands, the traffic controller and everything Nexus answers from saved data. In private mode nothing is sent.
- **Spoken questions** use it too. The microphone is always open in co-pilot mode, so a misheard remark can be sent; turn that switch off to keep speech on this PC.
- **Limits:** questions count toward your plan. At the limit Nexus uses the local model for half an hour, then tries again. Nexus never buys credits. If you allow paid credits in your ChatGPT settings, OpenAI decides when they are used.
- **Sign out** cancels the sign-in with OpenAI and deletes it here. You can also disconnect Nexus in your ChatGPT settings.

A Claude plan can't be used this way, because Anthropic doesn't allow it in other apps. This was tested against a stand-in for OpenAI, not yet with a real account.

## Co-pilot mode (hands-free)

Press **Co-pilot mode** next to Glance view (or use the tray menu). After one confirmation it turns on: listening (no wake word by default, see **Always listening** below), one follow-up question after a spoken answer, spoken replies and spoken alerts. The microphone session renews itself until you turn the mode off. Turning it off restores your previous voice settings and disarms the microphone. It needs a Whisper model folder (Settings > Listening) and the system tray; typed questions work without them.

What you can say or type:

- **Ship status from live telemetry** (needs official telemetry connected): "status report", "how's my fuel", "how are my shields", "hull status", "where am I", "am I wanted", "how long until we arrive", "what's my objective", "what's my balance". These answers are read from the latest frame without the AI, so they are quick and never invented. Without telemetry Nexus says so.
- **Questions about yourself**, on foot or seated: "am I hurt?", "what's my health?", "how hungry am I?", "how's my oxygen?", "can I take my helmet off?", "how do I fix my arm?". Health, oxygen, food and water come from live telemetry. Injuries per body part are not in the telemetry: they come from the game log (Settings > Reactions). They are spoken, shown on the figure in the live displays, and answered by body part and severity. Nexus only knows the ones reported since it started; a successful medical bed treatment in the log clears the treated parts, and dying clears them all. It cannot see what you carry. The AI is also told the last two ship warnings and tips shown on the Command deck (for two minutes), so you can ask about them. A spoken warning comes when health drops below half (Nexus's own limit). Not yet tried in the game.
- **Questions about your ship right now**, typed or spoken: "is my landing gear up?", "are my doors locked?", "did I leave my lights on?", "are my shields up?", "is my power on?", "are my weapons ready?", "am I low on fuel?", "how fast am I going?", "how high am I?", "am I climbing?", "what mode am I in?", "am I decoupled?", "is cruise control on?", "is my quantum drive ready?", "how many flares do I have left?", "is there a missile?", "any warning lights on?", "what ship am I flying?". Said as a statement works too ("I can't tell if my lights are on or not"). "Current status" reads hull, shields and warning lights. "What happened to my ship?" is answered by the black box below. For "what does my power look like?" the game reports only which systems are on or off, never pips, and Nexus says so. "Deploy flare" and "deploy chaff" use the game's separate launch actions; a bare "deploy countermeasure" asks which if both launch actions are available and no generic launch is listed. If the game offers no launch action, Nexus points to your saved control or the in-game Keybindings page. Countermeasure key settings are described below. "Switch to scan mode" (or "switch to radar") uses the game's set-scan-mode action. "Shields off", "weapons on", "turn off the engines", "all systems off" use the game's set-power actions; "flight ready", "let's fire it up", "start her up" and "all systems on" use flight ready; "more power to shields", "less weapon power" and "reset power" (or "add a pip to shields") move the pips one step. Coolers, life support, radar and gravity have no switch Nexus can use. Not yet tried in the game. The answer starts with yes or no, needs no AI model, and also works while a longer answer is still being written.
- **Black box:** say "what just happened", "what happened to my ship", "what hit me", "was that a missile or a torpedo" or "check the black box". Nexus says "Checking your black box data now" and then what it recorded: how long ago, shields and hull lost, warning lights, systems that switched off and injuries. It keeps the last 10 minutes in memory only, from live telemetry and, when its switch is on, the live game log. A collision or a destroyed ship is stated as fact only when the log records it. With just the warning lights it says "most likely" (missile warning: missile or torpedo; hit warning alone: gunfire; a dead stop with neither: collision), and otherwise the cause is unknown. Neither source names a weapon or damage type, and neither can tell a missile from a torpedo. The log has named attackers' hits only in one session against computer pilots. Checked against saved logs and made-up telemetry, not yet in a live fight.
  - A question never sets off an action: "are my doors locked?" only tells you, "lock my doors" locks them. A short phrase such as "gear up" or "doors locked" could be either, so Nexus says how things are and asks ("Your landing gear is down. Do you want it up?"); "yes" does it. Full commands ("raise the landing gear", "lock my doors") and phrases you saved yourself still act at once.
  - Nexus says so when your ship does not report something. It cannot see missile or ammunition counts, who is targeting you, hangar doors or gimbals, and your ship reports all its doors as one state, not one by one. Tested with frames built in the official format, not yet in flight.
- **Spoken pre-flight check** (needs official telemetry connected, sitting in the ship): "run a pre-flight check", "preflight", "are we ready to take off". Nexus leads with anything to fix (doors open or unlocked, power, engines, coolers, life support or shields switched off, hydrogen or quantum fuel under 25 percent, hull under 90 percent, warning lights, gear up while landed), then reads out what is fine (doors, power, fuel, hull, shields, gear, lights). Quick questions work too: "are my doors locked", "is my gear down", "are the lights on". The game reports doors as one combined open/locked state for the ship, not each hatch, and a field the game doesn't send is said as "not reported". Without telemetry, "run preflight" still gives the older player-reported review. Tested with synthetic frames only, not yet in game.
- **Game actions in plain words**: "turn on the lights", "open the doors", "lower the gear", "flight ready". Since 0.8.8 Nexus sends the matching action the game listed straight away. Self-destruct, eject, emergency exit and jettison always wait for "confirm action". An action the local AI picked runs too, unless it fires a weapon, the speech was uncertain, or you turn off **Run the ship action the AI picks without asking**. To have the AI act on a description, say "Nexus" first: "Nexus, it's pitch black out here". Settings > Alerts > **Game actions from voice or chat** changes this. See [Official game telemetry and actions](OFFICIAL-TELEMETRY.md).
- **What next**: "what should I do next" gives the briefing.
- **Voice reminders**: "remind me in 20 minutes to check my refinery", "remind me to sell cargo in an hour and a half", "remind me at 9:30 pm to log off". See [Voice reminders](#voice-reminders).
- **Rumor mode**: "tell me a rumor about Aberdeen" (or "any rumors" to use your current location from telemetry), and "rumor mode on" / "rumor mode off" to switch Explore framing for AI answers. Rumors are leads from imported location records, never invented discoveries.
- **Session recap**: "session recap", "debrief me" or "what did I earn today". Spoken, it gives time played, aUEC earned and spent, contracts finished, then the one-sentence combat and travel debrief; typed, the full session summary plus the monitoring debrief with combat and travel lines. See [Session log and earnings](#session-log-and-earnings).
- **In your own words**: "I'm almost out of gas, anywhere to top up by Crusader?" works like "where can I refuel near Crusader". See [In your own words](#in-your-own-words).
- Anything else goes to the advisors and the local AI as before. Settings > Memory > **Allow up to 3 read-only advisors** lets the AI call advisors (ships, loadouts, navigation and others) for a question; it stays off when an observed game build is in context, because advisor data isn't version-matched.

**Situation awareness.** Every AI answer, typed or spoken, also gets one short line about where you are right now, without you mentioning it: ship and shields, hull and fuel, location and jurisdiction, CrimeStat, quantum travel, the tracked contract with time left, balance, lit warning lights and the ships saved in your hangar. Urgent items (fuel, hull or shields below your HUD limits, CrimeStat, a contract with 10 minutes or less, warning lights) are added as a "Heads-up" at the end of the answer if the AI didn't already mention them. In the Light profile this line is kept to about 360 characters so it fits the small model's budget. It uses only telemetry and records already on this PC.

**Faster, natural voice (0.8.9).** Nexus stops listening about 0.7 seconds after you stop talking (change it in Settings > Listening > Stop listening after a pause; Off keeps the fixed 8 seconds after a wake phrase; always-listening uses 0.7 seconds). It already starts working out your words during that pause. Voice questions get a short spoken answer, and Nexus starts speaking the first sentence while the AI is still writing the rest; the full answer is still in the text output. For a natural voice, open Settings > Voice, click **Download Kokoro voice** (about 199 MB, once), pick a voice (Emma, British, is the default) and click **Test Kokoro voice**. Kokoro runs on this PC with no internet after the download. UK voices use British pronunciation. If you downloaded Kokoro before this update, click Download Kokoro voice once more: it adds only a small pronunciation file (3 MB) for unusual words, which Kokoro otherwise spells out. To fix how a name is said, see **Pronunciations** below. If its files are missing Nexus uses Piper (if enabled) or the Windows voice. To see where a slow answer spent its time, open Diagnostics > **Voice timings**. If it shows a long model load, check that Settings > "AI runs on its own GPU" is ticked (the default) so the model stays loaded.

**Comms effect, Nexus's own voice and personality packs.** Settings > Character > **Personality pack** picks a whole co-pilot character at once: Nexus (warm, quick, British, the default), Wingman (clipped flight-lead brevity on a long-range radio), Chief (gruff ship engineer on a helmet mic), Ghost (calm, softly spoken ship intelligence), Rook (cheeky, laid-back fixer), Netrunner (wired-in cyberpunk hacker on a digital datalink) and Hikari (cheerful, easygoing Japanese American co-pilot: American English with everyday Japanese words such as hai, ryoukai and ganbatte, said the Japanese way; a second voice, "Hikari, more Japanese", is higher and uses Japanese voices only: pick the Hikari pack first, then that voice in Settings > Voice > Kokoro voice). A pack sets the Personality and the Kokoro voice, and changes Nexus's short spoken lines (for example Wingman says "Copy." where Nexus says "On it."). Click **Hear this pack**, then Save settings. You can still change each setting afterwards; **Custom** keeps your own choices. Each pack's voice is a blend of Kokoro voices, so it does not sound like stock Kokoro: the default is "Nexus signature" (mostly Emma), with "Nexus soft" and "Nexus synthetic" as alternatives in Settings > Voice > Kokoro voice. If your voice was still the stock Emma default it moves to Nexus signature once. Settings > Voice > **Comms effect** makes Kokoro sound like it comes over the ship's comms. It is off by default since 0.9.7, and an earlier saved effect is switched off once on upgrade. While it is off, packs leave it off; when it is on, choosing a pack also picks that pack's style. The choices are Off, Helmet mic (light), Ship comms (with a short squelch click at the start and end of each reply), Long-range radio (heavy) or Datalink (digital and crunchy, used by Netrunner). The effect applies to Kokoro only, not Piper or the Windows voice. Tested in automated tests and with rendered samples; not yet tested in a live game session.

**Traffic controller.** Marlow is a second crew member with their own voice, on by default. No wake word or setup is needed: start with "Control", "Tower", "ATC" or "traffic control", or just say something only a controller would be asked, such as "requesting landing", "requesting departure", "am I cleared to land?" or "which hangar is mine?". Everything else stays with Nexus, and "Nexus, am I cleared to land?" gets Nexus. A landing or departure call uses the game's own action, once, because you asked; it needs telemetry with Game Telemetry Actions on, and Nexus says so when the call can't be made or fails. Marlow never says you are cleared unless the hangar message appeared in the live game log, can't see the hangar number, and forgets a call after 10 minutes or once you land or take off. Hangar and impound messages are read in Marlow's voice. Free questions ("Tower, how do I land?") go to the local AI in Marlow's character, and sentences that claim a clearance are removed before you hear them. Settings > **Crew** has them in the list, with **On duty**, the voice and **Hear them**; "turn off the traffic controller" works too. Piper and Windows voices have only one voice, so there the line starts with "Traffic control". Tested without the game, a microphone or a real model. Kokoro voices now pause at commas and between sentences; urgent warnings do not wait.

**Your crew.** Settings > **Crew** > **Add someone** lets you add as many people as you like, each with a name, a voice and a job (engineer, gunner, navigator, quartermaster, medic, first officer, science officer, or one you write yourself), plus an attitude and a backstory. **Fill in an example** gives you someone to start from, and **Hear them** plays the voice. There is still no wake word, so a crew member answers only when you call them, by name or by job: "Mira, how are my shields?", "Engineer, status report", "How do I use this gun, Dax?". A short follow-up within 30 seconds ("and the shields?", "why?", "thanks") stays with whoever just spoke; everything else goes to your ship computer. If a name is also a ship, pause after it or say "hey" first. Two people can't share a name, and nobody speaks with the ship computer's voice. "Who's on my crew?" lists them. Ask a crew member for a ship action and it works exactly as if you had asked Nexus, including the "confirm action" step for anything that can't be undone. **What they can do** has eight switches: ship controls, live ship readings, ships and gear, trading and prices, missions and travel, fighting advice, lore and people, and your history. Everything is on until you switch it off. A member turns down what is off and says who to ask instead ("Trading isn't my department. Ask Bram or your ship computer."), and your local AI isn't given those records or readings when it answers as them. The ship computer can always do everything, and reminders and small talk always work. A switch only takes something away: it never skips a confirmation. If something is off, your AI is told to pass the question on, but it can still say something about it from its own general knowledge. Warnings always come from the ship computer. Changes are kept when you press Save or Save settings, pick somebody else or leave the page; **Undo changes** goes back to what was saved. Marlow is on the list too: you can change the name, voice and story or take them off duty, but landing calls stay their job. Clearing personal memory deletes the crew. Tested without the game, a microphone or a real model.

**Write your own character.** Settings > Character > **Write your own character** opens an editor for a name, an attitude (up to 240 characters) and a backstory (up to 800), plus a style for the quick replies such as "Noted." and the lines after a ship action. **Fill in an example** shows one to start from, and **Save and use** switches to it at once. Your local AI then answers under that name and in that attitude; ask "what's your story?" to hear the backstory. She also answers to the name ("Aurora, how's my fuel?"). If the name is also a ship, say "hey Aurora" or pause after it, so "Aurora MR cargo" is still a question about the ship. The voice, comms effect and recorded warnings don't change, and the character is told never to change facts, numbers or warnings. In Light performance everyday answers use the attitude and about the first 240 characters of the backstory, so ship and lore records still fit. One character is kept on this PC; clearing memory deletes it. How well it stays in character depends on your model. Tested in automated tests only, not yet with a live model or by voice.

**How she says it (0.9.16).** A reply is calm, a joke is lighter, a heads-up is firmer and a warning such as "Hull 6 percent. Get out of there." is urgent. Warnings are played from recordings in an acted voice, so they start at once; answers, jokes and everything else are made live in the everyday Kokoro voice, so the two voices are not identical. Settings > Voice has **Emotion** (Full, Gentle, Off) for the live voice and **Acted voice for warnings** to switch the recordings off. Recordings are used only with the Nexus voices, and ignore the speech speed setting. A missile warning from the recordings leaves out the flare count, which stays on screen. **Test an urgent warning** plays the hull line.

**Banter, jokes and your home.** Say "tell me a joke" any time for an original Star Citizen joke, in the pack's style. Settings > Character > **Banter and jokes**: Sometimes (default) adds a funny remark after about one in four actions and lets the AI add the odd joke; Lots makes that about one in two and more playful; Off keeps Nexus serious (jokes still work when you ask). Chief, Rook and Netrunner are the sarcastic ones; Nexus and Wingman are dry; Ghost and Hikari are kind. There are hidden replies to find (try asking Nexus if it is alive, how it is, what its name is, to tell you a secret, or to flip a coin), and each pack answers many of them in its own way, with its own jokes and backstory. **Hear this pack** plays a different greeting each time you press it. Humour never replaces a fact, a number or a warning, and there are no jokes around ejecting or self-destruct. Say "my home is Area18" (or fill in Settings > Character > **Home location**) and Nexus remembers it: "where is home" and "take me home" answer with it, and the AI knows it too. "Forget my home" clears it; private mode does not save it. Nexus can't plot the route for you.

**Your own voice (from a recording).** Settings > Voice > **Your own voices** lets the ship computer speak with a voice copied from a short recording, on your PC. Use only your own voice, or one you have clear permission to use.

1. Press **Download voice copying** once. It is about 158 MB, and Nexus shows Kyutai's terms before it starts.
2. Turn co-pilot listening off, press **Record a new voice**, and read the text aloud for 20 seconds in a quiet room. Or press **Add a voice from a WAV file** (4 seconds or more of one person speaking; only the first 30 seconds are used).
3. Name the voice, press **Test the chosen voice**, then **Save settings**.

The Natural voice (Kokoro) switch has to be on. An own voice has no emotion or speed setting. Warnings are still played from the acted recordings (while **Acted voice for warnings** is on); turn on **Say warnings in your own voice too** to hear them in your own voice instead (off by default). Volume, comms effects and pronunciations still apply. Crew members, the traffic controller included, keep their own voices. With a comms effect on, each sentence starts later. If the voice cannot be loaded, Nexus speaks with the Kokoro voice instead. **Delete the chosen voice** removes the recording. Recordings are kept in the Nexus data folder and are never sent anywhere.

**Pronunciations.** If Nexus says a ship, place or other name wrongly, open Settings > Star Citizen > **How names are said**. Write one name per line as `Name = how it sounds`, with hyphens between syllables and the stressed syllable in capitals, for example `Quantanium = kwon-TAY-nee-um`. Put the cursor on the line and click **Hear this line** to save and hear it. Your lines win over the built-in list and work with every voice: Kokoro turns the spelling into its own phonemes, while Piper and the Windows voice read the spelling instead. Advanced: Kokoro phonemes between slashes (`Pyro = /pˈIɹO/`) work with Kokoro only. The list is `pronunciations.txt` in the Nexus data folder; bad lines are pointed out and nothing is saved until they are fixed. Tested in CI and the Linux container only, not yet by ear on Windows.

**Faster typed answers.** Typed AI answers now appear word by word as the AI writes them; when the answer is complete the draft is replaced by the checked version (citations, sources and any Unverified note). With **Speak replies** on and Kokoro downloaded, Nexus starts speaking the first sentence while the rest is still being written. Nexus also loads the model with the same context size it answers with: on the owner's PC (qwen2.5:14b, Light) a mismatch made Ollama reload the model for about 10 seconds, which was most of the 14-second answer. Tested in automated tests and with a timing script against the owner's Ollama; not yet tested in a live game session.

**Always listening, no wake word (owner request 2026-12-20).** Co-pilot mode now listens all the time by default: just say the command ("status report", "landing gear down", "how is my fuel?"), no "copilot" first. Nexus waits for someone to speak, stops about 0.7 seconds after you pause (12 seconds at most per command), transcribes it on this PC and handles it exactly like words said after the wake phrase. Talk that is not a question or a co-pilot command (chatting with friends, game audio) is ignored without a reply; the listening line shows what was last heard and why it was not sent for a minute. If a question sounded unclear, Nexus asks you to repeat it. Contractions ("what's the lore on Stanton"), "tell me about Hurston" and "lore on Stanton" count as questions since 0.9.9, and saying "Nexus" first lets any request through. Uncertain speech still never sends a game action, and self-destruct, eject, emergency exit and jettison always need "confirm action". The microphone pauses while Nexus speaks, so it does not hear itself; the one exception is **Stop talking** below. Audio is never saved. Because it hears everything, a friend or a speaker saying a clear command or question can trigger it: use headphones, or switch Settings > Listening > **Co-pilot listening** to "Wake phrase first" to go back to the wake word. Uses the microphone chosen in Settings > Listening. Tested only with synthetic audio in automated tests; not yet tested with a real microphone, background noise or the game.

**Faces.** In the crew editor, **Choose a picture** gives someone a face (PNG or JPEG). Nexus keeps a small copy on this PC and shows it on their messages in the chat. Without one you see their first letters. **Clear memory** deletes the pictures with the crew.

**A stick, throttle or mouse button to talk.** In Settings > Listening > Talk and stop keys, press **Choose button** beside *Talk button* and then the button itself. A second button can stop Nexus while it speaks. Both stay set after a restart and work while Star Citizen is in front. *Hold it while you talk* applies to the button too. The game also gets every press, so pick a button that does nothing in the game. On a mouse only the middle and side buttons can be chosen. A hat switch works only when the stick reports it as buttons. If a stick moves to another USB port, Nexus finds it again by its model, unless two of the same model are plugged in. If a mouse button does nothing in flight, check whether the game runs as administrator: Windows then hides it from Nexus. Not yet tried with a real stick or the game.

**Stop talking (0.9.15).** Say "stop talking", "stop", "be quiet", "that's enough" or "Nexus, stop" while it speaks. It drops what is being said, and the rest of an answer that is still being written. Later warnings still speak, and a game action that waits for confirmation is not touched ("cancel action" does that). "Stop mining" and similar are ordinary commands. While Nexus speaks, the chosen microphone listens only for these phrases, on this PC; anything else is thrown away and nothing is saved. Expect about a second before it stops. With a headset it hears only you. Through speakers it also hears Nexus, so say "stop talking" rather than just "stop". It works while co-pilot mode is always listening; Settings > Listening > **Stop Nexus by voice** turns it off. You can also type "stop". Tested with synthetic audio only, not with a real microphone.

**When the local AI is off (0.9.15).** Nexus asks Ollama on this PC now and then whether it is running. After two failed checks a line appears above the glance strip and Nexus says it once. Press **Start Ollama**, or start it from the Start menu; the line goes away when it answers. Warnings and answers from saved data work without it. Nothing is checked with performance set to `offline` or without a model. Not yet tested on a real Windows PC.

**What Nexus does with what it hears (0.8.8).** This is the same with and without a wake word. The phrases above are answered by Nexus itself, so they work even though they are not questions. Other speech is sent to the AI only when it is a clear question ("how", "what", "where" and so on). If it hears a wake phrase but does not send what you said, the output says what it heard and why (not a question, uncertain recognition, or voice hints turned on). "Confirm action" and reminder changes are never accepted from uncertain speech.

**Spoken alerts in co-pilot mode.** While Nexus is only waiting for you to speak (or for the wake phrase), an alert or reply pauses the listener, speaks, and listening resumes afterwards. Alerts still wait while you are speaking, while Nexus is transcribing, and during a follow-up question.

**Game actions load on connect.** When telemetry starts receiving frames, Nexus asks the game once for its action list, so "turn on the lights" or "toggle landing gear" work without typing `/actions` first. This only reads the list; it does not send anything by itself.

Tested: the phrase matching, the wake-to-answer hand-off, alert admission, status answers and mode switch run in automated tests with synthetic telemetry. Not tested: a real microphone, the wake word or speech in a live game session.

### Conversation, memory and personality

Nexus talks back like a co-pilot, without making things up. Since 0.9.9 answers stay in-universe: they say "the verse" or "check it
yourself" instead of "the game" or "in game" (`immersion.py`). Setup, telemetry and error text stays literal. The local model is told
the same, but the live draft of a typed answer can still show its wording until the finished reply replaces it.

- **Callsign and personality.** Settings > Character > **Your callsign** (for example "Vega"). Nexus uses it now and then, not in every reply, plus a short quip on actions, notes and corrections (answers start with the answer since 0.9.9) in the balanced, casual, veteran, immersive and other relaxed personalities ("Toggling shield power, Vega. Anyone lurking out here is in for a rough day."). The military and technical personalities stay terse. Quips only add words: numbers are never changed, and an action line says in plain words what Nexus is doing ("Boosting front shields", "Lowering the landing gear"), never that it worked. Nexus never talks about an audience, chat or stream.
- **Several actions at once.** "Switch to SCM mode and put all the power into shields" sends up to 3 actions the game listed, in order, through the normal rate limits. All or nothing: if one part doesn't match, or it contains an action that can't be undone (self-destruct, eject, emergency exit or jettison), or **Game actions** is set to always ask, nothing is sent and Nexus says why. Whether a given action exists (for example shield power) depends on the game's list.
- **Undo.** Nexus remembers the game actions it sent this session. "Undo that" sends the opposite listed action (power off to power on, gear down to gear up) or the same toggle again; "what did you just do?" reads them back. If the game lists no opposite, nothing is sent.
- **Tell it what you're doing.** "I've taken two contracts from Checkmate to Rustville", "I just bought an ATLS for 75,600", "I'm a junior with Red Wind", "I'm flying the Railen", "my goal tonight is to rank up to member". Nexus uses these for the session (some are also kept, below) and gives them to the local AI as your word, not game data, so its suggestions point at your goal. Ask "what do you remember" or say "forget this session". Telemetry has no cargo, reputation or rank, so Nexus says when it is going by what you told it.
- **Your fleet.** "I've got the Railen, it's part of my fleet" or "add the Carrack to my hangar": Nexus asks once, and saves the ship to your hangar only after you say yes.
- **Follow-up questions.** For a hauling plan with no ship known ("how many contracts can I stack?"), Nexus asks "What ship are you hauling in?" and answers once you name one.
- **Facts from records.** "How much cargo does the Railen hold?" is answered from the ship record, not the AI. In AI answers, any SCU, aUEC, XP or reputation number that isn't in the records or context it was given is listed as **Unverified** at the end.
- **When it didn't catch you.** Instead of going quiet after a wake phrase or a follow-up, Nexus says so out loud: "Rustvile doesn't ring a bell. Did you mean Rustville?" Say yes, or spell it in NATO letters ("romeo uniform sierra tango..."). Suggestions only come from names Nexus already has (ships, places, the game's action list). Uncertain speech still never sends an action or saves a note.
- **Good night.** "Good night" or "logging off" gives a spoken recap: actions sent, contracts and purchases you mentioned, ships added, things it didn't catch, plus the session log's time and earnings.

- **Remember it for next time.** "Remember that my org is Red Wind" is kept after Nexus closes. So are your last goal, the last ship you said you were flying, what you said you bought, and a ship you said yes to adding that has no record. Ask "what do you remember", "do you remember my org" or "where did we leave off"; "same goal as last time" picks the goal back up. When a saved line fits your question, the local AI gets it as your word, not game data.
- **Forget it.** "Forget that" drops the last thing saved, "forget about my org" the one line about it, "forget this session" what you said since Nexus started, and "forget everything" all of it after you say yes. **Settings > Memory > What Nexus remembers** lists every line: change, add or delete them there, or switch remembering off.
- **What is not kept.** The microphone hears the whole room, so speech has stricter rules than typing. Uncertain speech never changes the memory. "Remember ..." or "don't forget ..." that isn't clearly you talking about yourself, or to Nexus by name, is asked back first. A spoken purchase or ship is kept only when it is in the records, and every line you ask for is read back. Taken contracts end with the session, and passwords are refused.

What is kept between sessions is one readable file on this PC, `memory.json` in the data folder; it is not encrypted, uploaded or part of the database backup. Everything else you say here lasts until Nexus closes. In private mode nothing is kept, used or read back, but you can still delete (the list of sent actions stays, so undo still works). **Clear memory** deletes the file too. Tested automatically with typed and simulated spoken text; not yet with a real microphone or a real local model.

Tested: phrase parsing, undo mapping, multi-part sending, clarification, recap and the window hand-off run in automated tests with a fake game action service. Not tested: a real microphone, speech or a live game session.

## Common tasks

- Declare context with `/profile-set ship | Gladius`, `/profile-set location | Area18`, `/profile-set goal | salvage`. `/profile` shows declared context, not automatic detection.
- `/resources Gladius` and `/loadout Gladius` inspect recorded data. Use `/item-fields Shield` to discover comparable fields and `/item-find` with the desired field, direction, size and patch. Check units and category identity.
- Add a missions using Dashboards > Add a mission. Select a row and Change the mission state. `/progress` summarizes declared outcomes, not RSI balance.
- Use `/fuel-edge-set Aberdeen | Hurston | 5 | 30` only after measuring or choosing the inputs; `/refuel-set Hurston | 3` records a refueling stop; `/fuel-route Aberdeen | Hurston | 100 | 80 | 20` evaluates fuel ticks and time under those inputs. This is a manual graph, not verified navigation.
- `/industry-cycle mining | 20 | 70 | 1000 | 2000 | 30 | 20 | 60` models a hypothetical industrial cycle. For engineering profiles see ENGINEERING-SCENARIOS.md. Prices, compatibility and resource topology are not guaranteed.
- Use explicit UEX requests only when desired; the provider cache may be historical. Compare exact patch tags and timestamps. Use provider diagnostics before any claim of live compatibility.

## Mining and refinery

- **Refinery timers:** after you start a work order at a refinery terminal, type `/refinery-add ARC-L1 | 2h 15m | quantainium`
  with the time the terminal shows (`2h 15m`, `1:30:00` or plain minutes work). Nexus says "Refinery: Job at ARC-L1 is ready
  to collect" when the time is up, through the shared timed reminders, and only while Nexus is running. Jobs
  more than 24 hours out are listed but not announced. Voice: "is my
  refinery done?" or "show my refinery jobs" lists them with time left. `/refinery-done ID` or `/refinery-done all-ready`
  clears collected jobs and cancels their reminders. Up to 20 jobs; they are saved in `mining.json` in the data folder.
- **Rock value:** `/rock 12 scu | quantainium 18, agricium 12, inert 70 | 80` takes the rock's SCU and composition from the
  scanner and your refinery method's yield percent. Prices are the downloaded UEX sell prices, unless you saved your own with
  `/ore-set Quantainium | refined aUEC per SCU | kg of raw ore per SCU`. To give the rock as mass instead
  (`/rock 12000 | ...`), save the weight with `/ore-set` once (mined kg divided by the SCU shown in cargo): Nexus has no
  figure for it that can be trusted. It is an estimate, not a refinery quote.
- **Can my laser break it:** "can my laser break a 12,000 kg rock with 30% resistance?", or "with a Helix I and a Sabir".
  Without a named laser it uses your mining ship's fit (the Tools tab's saved fit, else the stock laser). Active modules
  count only as a suggestion. The break rule is a community estimate (mort13's Breakability Chart), not checked in game.
- **Hauling stops:** while game log reading is on, each pick-up and drop-off of a contract you accept is noted. "What are
  my hauling stops?" lists them in a suggested order, "what's my next hauling stop?" gives the first, and "clear my hauling
  list" empties it. The order is a rough guess from planets and moons, not distances. Contracts accepted while Nexus was
  closed are not known, part deliveries are not reported, and the log wording has not been checked against your own log.
- **Best refinery:** "where should I refine Quantainium?", "best refinery for gold in Stanton", "what is the fastest refining
  method?". Station yields and method ratings are UEX community figures, saved by knowledge sync at most once a week or at
  once with `/refinery-yields`; the answer says how old they are.
- **Scan signatures:** ask "what is a 9510 signature?" or "I'm getting 9510 on the scanner" for the ore and how many rocks,
  and "what's the signature of gold?" for the figures. Community figures for 4.10 and 5.0; check them against your scanner.
- **Load value:** "what is 30 SCU of RMC worth?" multiplies the best saved UEX sell price. A terminal may not take it all.
- **Crew split:** "split 600k four ways", or "split 1.2 million between 3 after 50k costs". `/op-split` still saves shares for
  an operation.
- **Blueprints:** while game log reading is on, each blueprint you receive is noted (not in private mode). Ask "what
  blueprints do I have?" or "do I have the P4-AR blueprint?"; say "I have the P4-AR blueprint" for ones you got earlier and
  "forget the P4-AR blueprint" to remove one. They are kept in `blueprints_owned.json` in the data folder. The log message is
  known from another tool and has not been seen with Nexus yet.
- Not tested in the live game yet. Timer accuracy depends on the time you type; Nexus does not read the refinery terminal.

## Voice and crew

Voice requires a complete local faster-whisper folder: `model.bin`, `config.json` and `tokenizer.json` (`preprocessor_config.json` is optional; the Systran base and small models don't include it). Use Settings > Listening > Download Whisper model (internet, confirmed; `base.en` recommended, `model.bin` is checked against a pinned SHA-256) or select a folder you downloaded yourself in Settings, choose a microphone, save and use Hold to talk; review the transcript. Windows speech uses the default device, and optional trusted Piper voice bundles use the selected neural output. Test speed, volume and Stop speech. Enable a session-only hotkey or wake/conversation mode only if desired; use Disarm when done. No recorded audio is saved by the recorder; transcripts sent to chat can be retained as conversation history.

Crew identities and group keys are secret material. Exchange individual public keys separately through a trusted channel, keep private and group keys private, and use only explicit private LAN or loopback sessions. Both endpoints can independently send/listen, with one pinned sender per listener. Stop crew sync ends the session; ten-minute sessions expire. Sent status is not a delivery acknowledgment. Remote boards are separate, names are declared, and readiness observations expire. There is no RSI account verification or discovery service. Do not expose the listener to the internet.

## Play-test checklist and Report bug

- **Play-test** (Diagnostics > Play-test checklist) opens a 59-step walk through every live feature, from window
  placement to combat watch and game actions; P37 to P59 cover what was added since the 0.8.7 play-test (Kokoro voice,
  personality packs, always listening, pre-flight check, power plans, tips, MFD layouts, flight sticks, item value,
  blueprints). Each step says what to do and what you should see. Press Pass, Fail or Skip (with an optional note) and
  it moves to the next step still to do. **Show** narrows the list to steps still to do or to the new features only.
  A step that failed before and has been fixed since is marked RETEST and counts as still to do. Steps marked (voice)
  show the voice timings Nexus measured while the step was open (time to the first spoken word, and how long
  transcribing, the AI and speech took) and save them with your result. Results are kept in `playtest-results.json`
  in the data folder, with the Nexus version, until you press Start over. The same list is in [PLAYTEST.md](PLAYTEST.md).
- **Export report** in the checklist saves `reports/Nexus-playtest-report-<date>-<time>.md` in the data folder with a
  copy on your Desktop, and copies it to the clipboard to paste into the project thread. Notes are scrubbed like a bug
  report (no passphrase, user name, paths or emails).
- **Report bug** (button, Ctrl+Shift+B, or **Report bug for this step** in the checklist) previews and then saves one
  JSON file. **Save report** writes it to `reports/Nexus-bug-report-<date>-<time>.json` in the data folder with a copy on
  your Windows Desktop, with no file dialog; **Save as…** lets you choose the place. The file holds: app version and platform, the telemetry connection log, about the last two minutes of telemetry samples
  (one a second, kept in memory only), play-test results, the last 80 lines of the Diagnostics pane, the startup
  error type, which settings are set (numbers and switches only), and your description.
- Always left out: the telemetry passphrase, tokens, file paths, emails, your Windows user name and raw `Game.log`
  lines. Location, quantum travel and contract fields, and the last 40 Command deck lines, are included only if you
  tick them. The file is checked for the passphrase again before it is written, and an existing file is never
  overwritten. Open it in a text editor before sending it if you want to check.
- Tested with synthetic data and offscreen Qt only; not yet tried in the live game.

## Performance record

**Diagnostics > Record how the PC performs while I play** is for tuning the AI and voice. It is on by default: it starts
with Nexus and, only if Star Citizen ran, saves `Nexus-performance-<date>-<time>.json` to your Desktop when you close Nexus
(rewritten about every five minutes, so a crash loses little). Each session with the game makes its own file; delete old ones
as you like, or switch it off and it stays off. Every 30 seconds it notes processor use, free memory, Nexus's own share, each graphics card's load and
video memory, the game's frame rate (with telemetry connected and the game's performance figures on), the AI models Ollama
holds, your AI settings and the timings of voice answers. No chat, speech, names or file paths are in it, and nothing is sent.
Temperatures and power draw are not read. Each reading of the graphics cards briefly starts Windows PowerShell.

## Performance tab: finding the best graphics settings

The tab lists the graphics values saved in the game's own `attributes.xml`. Pick a value and press **Apply my choices**
(game closed), or press **Find my best settings**:

1. Nexus keeps a copy of your settings, then asks you to start the game. The first test is your settings as they are.
2. Go to the same busy place each time. Nexus skips the first 2 minutes of frame rate, measures 3, then says it has the number.
3. Close the game. Nexus writes the next combination and says so. Repeat until it says it is done.

One setting is tried at a time and stays changed only when it is at least 3% faster. The frame rate comes from the game's
telemetry; if none arrives, type the number you saw. **Stop** keeps the best so far, and **Put back** restores what you had.
To add a setting that is not listed (upscaling, for instance), change it once in the game's menu, close the game and press
Reload. Not yet tried on a real game install.

**Test while playing (one launch).** With the game running, press it and stay in one spot while Nexus measures. Change one
thing in the game's Options menu, return to the spot, and press **Measure now** or say "measure now" ("skip this one" and
"finish the test" also work). Nexus says whether to keep the change or put it back. It writes nothing and presses nothing.
Which options apply without a restart is not yet known.

## Self-test

**Diagnostics > Run self-test** runs these checks on your own PC and lists each as PASS, WARN, FAIL or SKIP with the
seconds it took. It runs on its own, so it still works while another job (a question, a knowledge download) is busy,
and it tells you when one is.

| Check | What it does |
|---|---|
| Nothing holding Nexus | Names any question, voice or background job still running, and a scheduled knowledge sync holding its lock. Either makes new questions and downloads wait. |
| Knowledge database | Integrity check and record counts per category. Fails when empty. |
| Offline commands | Runs `/ship` (first ship in your database) and `/lore Hurston` without the model. |
| Ollama reachable | Version, and whether your selected model is installed. Never downloads anything. |
| Model on the GPU | Loads the model (kept for one minute), then reads `/api/ps`: PASS at 100% in GPU memory, WARN when part runs on the CPU, FAIL when it is all on the CPU. |
| Chat round trip | One real question through the same path as the Command deck, with total and model time, time to the first words, how long the model spent loading, reading the prompt and writing, and tokens per second. A load of 2 s or more is flagged. The question and answer are kept in conversation history like any other. |
| Windows speech | Renders a short phrase to a temporary WAV file with your voice, speed and volume. Speakers are not checked (P04). |
| Speech understood by Whisper | If a Whisper folder is set, transcribes that WAV and compares the words. |
| Game telemetry port | Whether the game is listening on 127.0.0.1:2942. Sends no passphrase. SKIP when the game is not running. |
| Telemetry frames | When connected: fresh frames within 4 seconds, and the ship. |
| Game action list | When connected: the `/actions` list of every action the game offers, all allowed with confirmation. Sends no action. |
| Actions wait for confirmation, report redaction | Code checks that combat and normal ids only become proposals, that an expired or reused confirmation sends nothing, and that a report drops the passphrase. |
| Speech comparison (runs last) | With a Google Gemini or OpenAI key saved and private mode off: up to 20 computer-spoken questions with game names are heard by Whisper and by each service that has a key (Gemini at most 24 a minute, so about a minute). Shows names and words right and the average time for each, with Whisper counted on the same sentences; the report lists the misses. Gemini: up to 20 of the free key's 300 daily requests. OpenAI: needs billing set up and is paid, under a cent for a run at $0.0045 a minute (2026-12). Each service stops by itself when it refuses. Computer speech is easier than yours. |

It fills in play-test steps P03, P08, P14, P17, P31 and P32 when a check settles them (pass or fail), with a note
starting "Self-test:". A result you recorded yourself is never changed. The report is saved as
`reports/Nexus-self-test-<date>-<time>.json` in the data folder, with a copy on your Windows Desktop (both paths are shown). Besides the saved settings it records what is on right now (co-pilot mode, spoken replies and alerts, wake listening, whether a Whisper folder is selected, and the AI profile), because co-pilot mode turns voice on for the session without changing saved settings. It is scrubbed with the Report bug
rules: no passphrase, tokens, paths, emails, user name, chat history or audio. Tested with fake Ollama, game and
speech engines; not yet run on your PC.

## In your own words

When none of Nexus's fixed wordings fit, your local AI model works out which of Nexus's own lookups you mean: refueling, repair,
clinics, trade runs, contracts, fighting or escaping a ship, best parts and guns, prices, insurance claims, your ship's state and
a few more. Nexus shows it as `Understood as: where can I refuel near Crusader`, then answers from its records as usual.

- **Follow-ups.** For two minutes after a question, "and what about the Taurus?", "and near Crusader?" or "and size 2?" repeats
  that question with the new ship, place or size. That needs no AI model. "Is there a hospital there too?" also works, with the model.
  "How much is it?" and "where can I get one?" work for the ship you just asked about and for the gun or ship part Nexus just put first, and "and gold?" for the next trade good.
- **Misheard names.** Speech recognition often breaks ship and place names (typing slips count too). "Where can I refuel near crew sader" is read as
  Crusader when the sound fits one known name, and the chat shows `Took "..." as: ...`. Common words are left alone.
- **What it can't do.** It only picks questions. It never sends a game action, saves a deal or changes a setting, and it only uses
  names and numbers you said. If the model isn't sure, your question is answered the way it was before.
- **Always listening.** Without the name "Nexus", a sentence such as "my hull is chewed up, who can patch my ship up?" reaches the model only
  when it asks for something and mentions flying (a ship, a place, fuel, cargo and so on). If the model doesn't take it for one of
  Nexus's questions, Nexus stays silent. Start with "Nexus, ..." for anything it lets pass.
  Talk that is clearly for somebody else ("are you in the Gladius?", "what do you want for dinner?") is ignored, and the voice
  line says so. Some room talk will still get through, and now and then it may ignore a question that was for Nexus.
- **Speed.** Warnings, callouts, commands and the fixed wordings never wait for it. A question in a new wording takes one
  extra short model call, and so do some ordinary questions.
- **Privacy.** The last question and the start of its answer stay in memory only. Private mode keeps none.
- **Turn it off** in Settings > Memory > **Understand new wordings**. Follow-ups that need no model keep working.

## Check answers

**Diagnostics > Check answers** asks Nexus 76 common questions with known good answers (starter ships, ship facts, prices,
best parts, missions or trade, refuel and clinic stops, shops, organizations, events, base building, lore, how things work, staying hidden,
ships by maker and budget, planets and moons, where to mine, your money log and crew).

1. **Records and routing, no AI model.** Every wording, typed and spoken, must be acted on, reach the same place, and hand
   the model records that hold the right answer. Takes under a minute.
2. **Your AI model.** Your selected Ollama model answers the questions that need one, one at a time. It takes a few minutes,
   depending on the model. A reply is wrong when the known good answer is missing, it opens with filler, it says "the game",
   it uses a stock phrase ("Smooth sailing, Captain"), it talks about its own records, or it names a ship that was not in its
   records. **Look** means it has a number the check could not find in the records.
3. **New wordings.** Your model gets 13 questions and follow-ups no fixed wording knows ("how am I doing on juice"), and must take each for the
   right one. Skipped when the model answered nothing in part 2.

Press the button again to stop. The questions use your settings with private mode on: your chat history is not read, nothing
is added to it, and no game action is sent. The report is saved as `reports/Nexus-answer-check-<date>-<time>.json` in the
data folder, with a copy on your Desktop. It holds these fixed questions and the replies. A pass covers these questions, not
every answer. Part 1 was run on real Alpha 4.10.3 records. Part 2 ran once on the owner's PC with
qwen2.5:14b (0.9.19): it passed every question, but reading the replies showed wrong ones, so the check became stricter. The fixes
made after that run have not been checked with a real model yet.

How-to answers come from short notes in `field_notes.py`, summarised from published guides up to Alpha 4.10 and read on
21 December 2026. They need a review when a patch changes a system.

## Long voice check

**Diagnostics > Long voice check** runs by itself for about five hours, long enough to leave overnight. It asks about 240 fixed questions and commands first,
then questions about the ships, places, goods and hand weapons in your saved records (several thousand to draw from, in a
new order each run, so one run does not reach them all). A sentence about a name also fails when Whisper hears another name
and the answer changes. If everything has been asked before the
five hours are up, the voice reads it all again faster, and then slower. The result counts the fixed list and the name
questions separately, and the faster and slower readings. While it runs, what it has so
far is kept in `reports\Nexus-voice-check-unfinished.json`. The Windows voice reads each one
into a file (nothing is played), Whisper writes down what it heard, and Nexus follows that text to the part that would take
it. The list covers prices, ship facts, parts, places, services, how-to questions, lore, questions about your ship and body,
game commands, music, reminders and more. With an AI model selected, the how-to and lore questions are also answered by it.

Game commands are only matched by name against a fixed list of action ids: nothing is sent to the game, so it can run with
the game closed. It needs a Whisper folder in **Settings > Listening**; without one only the written words are checked.
Windows is asked not to go to sleep until the check ends (the screen may still turn off); your power settings are not
changed, and this has not been tried on a PC. Press either check button to stop early; the report still covers what was asked. The result lists only the sentences that went wrong, and says whether Nexus would not take
the words even typed or misheard them. The report is saved as `Nexus-voice-check-<date>-<time>.json` in the data folder and
on your Desktop. The voice is the computer's, not yours, so a sentence that passes can still be misheard in play. The typed
half was run on real 4.10.3 records. The spoken half ran once on the owner's PC (0.9.43, 241 sentences, 25 misheard);
the corrections made for those 25 have not been run on that PC yet.

## StarStrings (community text pack)

[StarStrings](https://github.com/MrKraken/StarStrings) by MrKraken is a community English `global.ini` that adds
blueprint pools, reputation, hauling routes and component grades to in-game text. It is not made or endorsed by CIG
and has to be updated after every game patch, or contracts show blank or missing text. Nexus can install and update it:

- **Diagnostics > Install / update StarStrings** downloads the `StarStrings-LIVE.zip` asset from the release tagged
  `latest` on GitHub (checking its size and the SHA-256 GitHub reports), reads only
  `Data/Localization/english/global.ini` from it, and writes it to `LIVE\data\Localization\english\global.ini`.
  It adds `g_language = english` to your existing `user.cfg` and leaves every other line alone, as the StarStrings
  README asks. If `user.cfg` set another language, that one line is changed to English and the report says so.
- **Extra facts from Nexus** (switch **Add stats, crafting recipes and more part labels to the item texts**, on by default): before the
  pack is written, Nexus adds figures from your saved knowledge to the item and ship descriptions. Ship weapons get damage, rate of
  fire and range; personal weapons damage; missiles damage, speed and lock; shields, power plants, coolers, quantum drives and radars
  their main figures; ships shield, hull, speed, cargo and crew. Craftable items list their materials, materials say how many
  blueprints use them, and ship parts StarStrings leaves plain get a label such as `Mil/1/A`. Every block names the game version its
  figures are from, for example `Stats (4.10.3)`: they can be older than the game. The text is fixed at install time, so after a
  knowledge update install again to get newer figures. Needs downloaded knowledge; without it the figures are left out.
- **Labels from other packs** (same switch): names that are still plain get the class, size and grade, missile tracking type or
  bomb size that [BeltaKoda's Remix](https://github.com/BeltaKoda/ScCompLangPackRemix) or
  [ExoAE's pack](https://github.com/ExoAE/ScCompLangPack) gives them, written in StarStrings' own form (`Mil/1/A`). Only the
  label is taken, and only for exactly the same name, so none of their other text is installed. Both are downloaded from GitHub
  during the install; if one can't be had, the rest is installed and the report says so.
- CIG has allowed custom `global.ini` files for translations and leaves third-party packs to your own discretion. It has not said
  whether packs with added information, from StarStrings or from Nexus, are fine.
- Before changing anything it copies the current `global.ini` and `user.cfg` to `starstrings-backups\<date-time>` in
  the Nexus data folder (the last 5 are kept). **Restore files from before last StarStrings install** puts them back.
- Nexus finds the LIVE folder in the usual RSI Launcher places on every drive (`Program Files\Roberts Space
  Industries\StarCitizen\LIVE`, `<drive>:\Roberts Space Industries\StarCitizen\LIVE` and similar). If yours is
  elsewhere, use **Choose Star Citizen folder for StarStrings**.
- **Check StarStrings version** compares the installed release with GitHub, shows the game build the pack was made
  for, and warns when your game's `build_manifest.id` names a different build (that file's format is read best effort).
- Optional: **Check for a StarStrings update when Nexus starts** makes one GitHub request about 20 seconds after
  start-up and tells you in the Command deck when there is a new release. **Install StarStrings updates
  automatically** (only with the check on) also installs it, with the same backup, once you have installed StarStrings
  through Nexus at least once. Both are off by default.

Close Star Citizen before installing and restart it afterwards. Only LIVE is supported (StarStrings advises against
using it on PTU). Tested with fake GitHub responses, the real 5.0 pack file and a fake game folder; not yet seen in the game.

## Patch-day helper

After a Star Citizen update, **Diagnostics > Patch-day helper** does the usual chores in one run. Close Star Citizen
and the RSI Launcher first. The dialog shows the game build, the shader cache size, the StarStrings state and what
each step will do; untick anything you don't want, then press **Start**.

- **Clear the shader cache.** Star Citizen keeps compiled shaders in `%LOCALAPPDATA%\Star Citizen`, one folder per
  game build (names starting `sc-alpha`, `sc-` or `starcitizen`). Nexus asks a separate yes/no (default No) listing
  the folders before deleting them. Only those folders are removed: files, other folders, links and junctions are left
  alone, and nothing outside that folder is touched. The game rebuilds the cache, so the first start is slower.
- **Install / update StarStrings.** The same download, checks and backup as the StarStrings button above. Ticked by
  default only if you have installed StarStrings through Nexus before.
- **Refresh the knowledge database.** The same as **Acquire initial knowledge / refresh** (5-10 minutes).

Steps run in that order; if one fails, the report says so and the next still runs. Progress shows in Diagnostics.

About 8 seconds after start-up Nexus reads the LIVE folder's `build_manifest.id` (local only, no network). When the
build differs from the one recorded at your last patch-day run, the Command deck says so. The first build it sees is
recorded quietly.

Tested with a fake shader folder, fake game folder and fake downloads on Linux; the folder names under
`%LOCALAPPDATA%\Star Citizen` and the `build_manifest.id` format have not been checked on a real Windows install.

## Ship controls cheat sheet

**Operations > Ship controls cheat sheet** opens its own window, so you can drag it to the upper monitor. It shows the
controls for your current ship, in large text and up to four columns, from your own keybind files. It never presses
keys, never changes game settings and never opens `Data.p4k`.

- **Where the bindings come from.** In game, Options > Keybindings > Advanced Controls Customization > Control Profiles >
  save writes `LIVE\USER\Client\0\Controls\Mappings\layout_<name>_exported.xml` (RSI support article
  360000183328). Nexus also reads the game's active `LIVE\USER\Client\0\Profiles\default\actionmaps.xml`. It
  uses the newest of these, in the LIVE folder that StarStrings uses (auto-detected, or the one you chose).
  **Choose keybind file** picks a specific file; **Use newest export** goes back to automatic.
- **Your rebinds, not every default.** These files hold the bindings you changed. Actions you never rebound use the
  game default, which lives inside `Data.p4k`, and the sheet says so. If you extract `defaultProfile.xml` yourself
  (for example with unp4k and unforge, as text XML), choose it with **Choose defaults file** and the sheet shows every
  default key too, with names from your `global.ini` where they can be matched. Binary CryXML files are refused.
- **Which ship.** With **Follow live ship** on, it uses the ship class from official telemetry (checked every 5
  seconds, local only). Otherwise it uses the ship typed at the top, then your declared ship (`/profile`). Mining
  and salvage sections show only for ships that do that work (by name and knowledge record), or when no ship is known.
- **Notes.** Manual references saved with `/keybind-set action | key` appear under Your notes.
- In chat: `/keybind-sheet` or `/keybind-sheet Drake Vulture`, or say "show my ship controls".

Files are size-capped (8 MB), DTDs and entities are refused, names and inputs are validated, and only the file name is
shown. Tested with sample keybind and defaults files and a fake game folder; not yet checked against a real 5.0
export, so action names come straight from your file and some may read as internal ids.

## MFD layouts per ship

Star Citizen's multi-function displays (MFDs) cannot be switched by Nexus. CIG's official action list for 5.0 has no
MFD, screen or display actions (a published 5.0 PTU list has 191 actions, none for MFDs), and Nexus never presses MFD keys
for you. The game's own MFD keybinds only cycle pages and move the cursor anyway. What Nexus does instead:

- **Save a layout:** "save MFD layout left shields, right power and centre radar" saves it for the ship you are sitting
  in (from official telemetry), or add "for the Cutlass Black" to name the ship. Sides: left, right, centre, top,
  bottom, upper/lower left/right. Known page words (power, shields, weapons, missiles, countermeasures, self status,
  radar, scanning, comms, quantum, navigation, mining, salvage, cargo, tractor beam, coolers...) get a tidy name;
  other words are kept as you said them, since page names differ by ship. Saving again replaces that ship's layout.
- **Boarding reminder:** when telemetry shows you boarding a ship with a saved layout, Nexus writes "MFD reminder"
  in the Command deck and says the layout when it is allowed to speak a notice. Once per boarding; nothing is sent to
  the game.
- **Ask:** "what's my MFD layout" (or "MFD layout for the Gladius"), "clear MFD layout", and `/mfd` lists every saved
  layout.
- **"Switch the left MFD to shields"** gets an honest answer plus your own MFD keybinds from your keybind file (see the
  Ship controls cheat sheet), and mentions where your saved layout puts that page.
- If a future game build lists MFD actions, these requests go to the normal game action path instead.

Layouts are saved in `mfd-layouts.json` in the Nexus data folder (at most 200 ships). Tested with unit tests only;
not yet tried in game or with a real microphone.

## Flight sticks

With two sticks (HOSAS), Star Citizen calls them js1 and js2 in the order Windows lists them, and every joystick
binding follows that number, not the stick. When the order changes (for example after plugging one in first), left and
right controls trade places. **Operations > Flight sticks** helps with that. It only reads files and never presses keys
or changes game settings.

- **What it reads.** Each stick's product name and USB ids (VKB's vendor id is 231D) as the game records them in
  `<options type="joystick" instance="1" Product="...">`, both in your exported layout (Controls\Mappings, the newest
  one or the file chosen for the cheat sheet) and in the game's active `Profiles\default\actionmaps.xml`.
- **The check.** Swapped means a stick has a different number in the game's profile than in your layout, or your left
  stick does not have the number you chose under **Left stick ... should be**. The left stick is found from its name
  (VKB names end in L or R, other makers say LH or Left) or picked from the list. The window, the Command deck and a
  spoken notice (with Speak alerts on) say so once at launch and again whenever the game rewrites actionmaps.xml
  (checked every 30 seconds, local file only). **Tell me when my sticks look swapped** turns that off.
- **Fix 1, in the game (no files changed).** **Copy console fix** copies `pp_resortdevices joystick 1 2`. In the
  Universe or Arena Commander press ~, paste or type it, press Enter. Community guides report the game keeps that order
  until you reset your controls.
- **Fix 2, a corrected layout.** **Save corrected layout copy...** opens a Save dialog in the Mappings folder with a new
  name such as `layout_mine_swapped_exported.xml`. The copy trades every js1 and js2 binding and the per-stick options
  (inverts, curves stay with their stick); nothing else changes, and saving it again swaps back. Nexus never overwrites a
  file and never writes actionmaps.xml. Load it in Options > Keybindings > Advanced Controls Customization > Control
  Profiles.
- **Both sticks show the same name.** Then neither Nexus nor the game can tell them apart. Give each stick its own name
  or product id in the maker's tool (VKBDevCfg for VKB), then export your controls again.
- **Cheat sheet.** When the sides are known, the ship controls cheat sheet says "Left stick: button 3" instead of
  "Joystick 1: button 3".
- In chat or by voice: `/sticks`, "are my sticks swapped?", "which stick is js1?".

Tested with sample files in the game's format (from public VKB dual-stick layouts) and a fake game folder. Not yet
checked on a real PC: whether the game rewrites actionmaps.xml with the new order as soon as it starts, or only when
you leave the options menu or exit, is not confirmed, so the launch notice may lag one session.

## Troubleshooting and protection

- If you ask a question while a long job runs (for example **Replace knowledge from a file**; knowledge downloads run on their own job and do not block questions), the Command deck shows "Waiting: … is still running" and sends the question automatically when the job finishes. Greyed-out buttons mean a job is running; its progress is on the Diagnostics tab.

- If local model unavailable, switch to offline and check local Ollama installation and selected model. Do not disable firewall/security protections.
- If voice fails, verify complete model files, Windows microphone permission, compatible 16 kHz mono input and selected voice. Stop and disarm before changing devices.
- If the game log is unavailable, reselect the actual channel's `Game.log`; the watcher does not infer ship state, location or telemetry.
- If knowledge is stale, check the observed build, review selected provider indexes and update deltas. Preserve original archive and backups. Never accept unexplained unit/identity conflicts as valid.
- Back up my data in Dashboards; retain the checksum separately. Restore only trusted Nexus backups and restart after restore. Backup contains private conversations and player records and does not include settings or model weights. The database is not separately encrypted by the app. Use Windows account protections and appropriate drive encryption. Clear memory is not a full wipe of player or backup data.
- If an application operation hangs or reports an error, note the exact action and export privacy-minimal diagnostics. Do not include raw game logs, identity keys, chat history or account secrets in public bug reports.

See FEATURE-ACCEPTANCE.md for every original requirement, RELEASE-GATES.md for acceptance tests, and TECHNICAL-REVIEW.md for post-build changes. Actual hardware testing and integration validation remain required.

## Ship readiness and component planning

See [SHIP-ADVISORS.md](SHIP-ADVISORS.md) for role-readiness reports, stock-relative constrained shield/cooler/power plant candidate searches and eleven practice curricula. These are available in the Planner and are not live or patch-verified fit recommendations.

## Joint loadout comparison and procurement

Use the six joint-plan operations in Planner and the **Loadout comparisons** dashboard for saved, historical comparisons. See [JOINT-LOADOUT.md](JOINT-LOADOUT.md) for the objective, margin and change limits, and explicit shopping-list review workflow. No equipment is applied or purchased; review in-game availability and compatibility.

### Outage and shield recovery advisors

Use the Planner's five new redundancy/recovery operations to inspect stock or revalidated saved joint loadouts. See [Engineering outage and shield recovery advisors](REDUNDANCY.md) for exact commands, limits and assumptions. These are read-only scenarios, not live ship telemetry.

### Weapon and assembly advisors

Use the Planner's Assembly template, Parent and child compatibility, Weapon firing cycle and Stock missile rack candidates operations. The `stock` parent selector resolves an exact UUID; use a unique name or `uuid:<id>` for other proposed parents. See [Weapon advisors](WEAPON-ADVISORS.md) for command examples, assumptions and limitations. All operations are read-only, and weapon-cycle inputs are manual assumptions, not observed capacitor telemetry.

### Signature and procurement advisors

Use `/ship-signatures Gladius` for recorded stock-state signatures, `/joint-plan` with objective `stealth` to minimize the component EM-max proxy under explicit resource constraints, and `/saved-signatures Name` to compare a saved plan. Use `/equipment-prices Shield | FR-66 | 90` for patch- and age-filtered imported purchase reports and `/joint-procurement Name | 90` for a revalidated saved-plan cost comparison. These are not live prices or detection predictions. See [SIGNATURES-PROCUREMENT.md](SIGNATURES-PROCUREMENT.md).

## Recursive configurations and shared weapon scenarios

See [Custom configurations and shared capacitor scenarios](CUSTOM-CONFIGURATIONS.md). The Planner offers recursive check/save/show/export/list/remove and a shared-capacitor scenario. The Custom configurations dashboard displays saved historical metadata; show revalidates the configuration. These are explicit partial candidate trees and manual scenarios, not installed equipment or live game physics.

### Unified configuration assessment and procurement

Use `/configuration-report Name | combat` to review a saved recursive configuration alongside role-specific stock readiness. Use `/configuration-budget Name | 90 | 300000` to price all selected items using patch-bound historical quotes. `/configuration-route` additionally accepts a manually entered directed travel-cost graph. These are read-only operations; no equipment purchase or game interaction occurs. See [Configuration reports](CONFIGURATION-REPORTS.md) for limits and examples.

### Mission and economy planning

Use Planner → Patch and reputation mission shortlist, Mission chain with travel, Profession operational plan, Budget and capacity cargo basket, or Budget equipment candidate selection. The new recursive equipment editor opens from Planner and supports editable tree nodes, validated save-as-new and reopening existing local drafts. Read [Mission and economy planning](MISSION-ECONOMY.md) for complete JSON examples and constraints. Manual estimates and historical snapshot quotes are not live game data.

## Consolidation and privacy boundaries

Offline performance mode never invokes a model, even if optional model tools or older memory were previously enabled. In model-enabled modes the two most recent question/answer excerpts may be included automatically; the optional older-memory checkbox additionally retrieves relevant older stored conversations. Full conversation text remains stored locally until cleared. The command deck limits conversational questions to 8,000 characters, with a 33,000-character overall request ceiling for structured planner input; individual advisors may have stricter limits. JSON final arguments preserve literal pipe characters, although individual identifiers may still reject them. See [consolidation and release readiness](CONSOLIDATION.md).

## Feature-closure tools

- In Planner, `/knowledge-coverage 4.10.3-LIVE.13165946` reports per-category record counts and exact/other/unversioned rows. Enter your actual target version; the example is the supplied archive, not a current patch check.
- In the recursive configuration editor, enter an exact ship name, choose Find root candidates or select an existing parent and choose Find child candidates. Select the unassigned port, component type, then an exact snapshot-compatible UUID. The picker only fills the fields; use Add root or Add child to add it. Validate the entire draft before saving. Unknown or ambiguous identities are excluded. Limits: 250 candidates per selection, eight levels, 128 nodes.
- `/configuration-owned-budget Name | 30 | 300000 | [{"kind":"Shield","uuid":"exact-record-uuid","quantity":1}]` deducts explicitly declared owned components from the selected saved draft basket before evaluating historical quotes. UUID and type must match selected records; duplicates, fractional or boolean counts are rejected. Ownership is manual, no purchases or inventory updates. Gross budget and route commands are unchanged.
- Operations > Replay saved readings (JSON) reads an explicit local JSON file of at most 1 MiB and 5,000 frames. Example: `{"format":"sc-copilot-replay-v1","source":"manual practice log","frames":[{"observed":1,"values":{"shield_pct":40}},{"observed":2,"values":{"shield_pct":90,"fuel_pct":50}}]}`. Timestamp order must be strictly increasing. Allowed values: shield_pct, fuel_pct, hull_pct (0–100); ir_signature, em_signature (0–1e15). Missing fields stay unknown. The report is historical only and does not update live state or trigger alerts.

### Integration and reliability additions

See [Integrated reliability](INTEGRATED-RELIABILITY.md) for delta preview and one-shot idle application, exact-version entity lookup, named gameplay context presets, signed one-shot crew receipts, overlay opacity, resource sampling and historical replay changes. The Planner has 125 operations. The idle queue is explicitly approved and session-only; no automatic upstream acquisition. Context presets share history and inventory; clear preferences removes them. Resource samples exclude separate model/game processes; performance mode remains manual.

### Advanced integration (Build #9 successor)

- `/knowledge-search ships | 4.10.3-LIVE.13165946 | Gladius` ranks exact/phrase names and FTS5 term relevance inside a required category and version. No fallback to another version. General conversational retrieval also limits evidence to a uniquely matched observed ship-build tag when one is available. This does not patch-pin every deterministic advisor or model-selected tool; check each tool's provenance. This is lexical ranking, not semantic embeddings or current availability.
- `/session-new` establishes a persistent new-session boundary. Earlier conversations remain in local storage and backups, but both recent and optional older-memory retrieval exclude them; gameplay context and privacy settings are unchanged. `/session-summary` reports the current session's count and up to four recent question excerpts (not an AI-generated factual summary). Clear memory still deletes history and resets the boundary. Restoring an earlier database also restores its previous boundary, if present.
- Diagnostics → Schedule one reviewed Wiki acquisition: choose a single supported category, exact provider version, delay (1–10080 minutes) and new proposal filename. After the delay it runs once while visible and idle; it does not run during game monitoring, crew sessions, pending speech or other jobs, nor while an approved delta is pending. The proposal is exported for review, not applied. Cancel before start; close discards the schedule; failed acquisition does not retry automatically. Review exact provider version, returned records and checksum before applying. Provider-origin checksum is not independent authentication. No automatic acceptance of changed patches or downloaded data.
- Recurring LAN sessions now offer signed receipts, as in the one-shot exchange. Both peers must opt in, sender pins receiver public key and receiver supplies its private key. A verified receipt means the pinned peer reported acceptance of that exact packet; missing/invalid receipt means unconfirmed, not necessarily failure. Sessions remain bounded to ten minutes and private IPv4, not an unattended service. No persistent private keys.
- `/database-check` explicitly checks SQLite quick_check and FTS5 index integrity; it may take several seconds and briefly acquire a write reservation. It does not repair or transmit the database. Preserve a trusted backup if it fails. Backups created before the session-boundary migration remain readable.
- Saved configuration reports now calculate exact-stock-relative resource rate differences for supported direct leaf power plants, coolers and shields only. Unresolved/nested/other equipment is excluded and counted. No ship-wide installed totals or feasibility are inferred. Recommendations include stock readiness when the declared goal unambiguously identifies one supported role.
- Recognized log disconnect notifications are presented before build notifications within a poll; the latest same-kind notice is selected with the existing 30-second cooldown. This is log-marker prioritization, not a live hazard or game alert feed. Resource performance modes remain user-selected.

### Follow-up questions

In model-enabled modes, a question such as “What is its range?” immediately after “Tell me about Gladius” can retrieve evidence for Gladius without repeating the ship name. The inferred referent is labeled as a possibility in the model context. Multiple prior ship names, a new session, or a ship explicitly named in the current question prevent this inference. The source version filter still applies. The abbreviations QT, EM, IR and SCU expand to fixed domain search vocabulary; this is not semantic embedding search. Recent excerpts remain subject to the existing current-session rules.

### Optional local semantic reranking

1. With Ollama installed, manually run `ollama pull nomic-embed-text` in a terminal if you want the extra model. No automatic downloads or paid APIs are involved.
2. Select Balanced or Quality performance, then enter `/profile-set semantic | on` in the command deck. Turn it off using `/profile-set semantic | off`. The preference is off by default and is not a dedicated Settings checkbox.
3. Normal conversation retrieves up to 12 lexical candidates within the existing patch filter, embeds the question and candidate excerpts in one bounded loopback request, and combines lexical and vector ranks to return up to four records. Exact-name results retain priority. Follow-up ship anchors continue using the previous strict lexical approach. This is candidate reranking, not a complete vector index or full-corpus semantic search.
4. Missing/invalid embedding responses fall back to lexical ranking; Light and Offline do not call the embedding endpoint. The extra model is requested with keep-alive zero, which may increase load latency. Actual inference speed, VRAM/RAM and gameplay impact remain unmeasured. The API contract is documented at https://docs.ollama.com/api/embed.

### Context budgeting and optional RAM guard

Local model requests reserve space for output and use a conservative UTF-8 byte budget rather than a model-specific tokenizer. The complete current question and system instructions are preserved; whole optional sections are admitted in priority order (ranked evidence, log context, advisor excerpts, recent and older conversation history). Light mode uses shorter evidence excerpts. If mandatory content exceeds the budget, the app falls back to offline evidence instead of silently cutting the question. Omitted optional sections are reported and the source list reflects records included in a successful model request.

Enable the optional RAM guard with `/profile-set adaptive | on`; disable it with `/profile-set adaptive | off`. On Windows, each conversational request samples system-wide available physical RAM. Below 2 GiB the effective mode is Offline; from 2 to below 4 GiB the maximum is Light; from 4 to below 8 GiB the maximum is Balanced; at 8 GiB or above the selected mode is unchanged. The guard never upgrades above the selected profile. A downgrade suppresses optional advisor planning and semantic reranking for that request and is disclosed in the result. Unknown RAM readings leave the mode unchanged. The configured preference is retained and later requests sample again. Diagnostics now reports available physical RAM. These provisional thresholds are not measured FPS or VRAM guarantees; GPU/CPU adaptation and hysteresis remain unimplemented.

### CPU, NVIDIA GPU and persistent vector index

With the optional `adaptive` preference enabled, Windows system CPU is sampled for about 200 ms. CPU utilization at 85–below 95% caps the current request at Balanced; at 95% or above it caps at Light. This is combined with the previous RAM cap, never upgrades the selected profile, and does not measure FPS. Optionally enter `/profile-set gpu_guard | on` as well to sample NVIDIA utilization and VRAM on each eligible request. Any sampled GPU at 95% utilization or with under 512 MiB free VRAM caps at Light; at 85% or with under 1 GiB free it caps at Balanced. The GPU guard is off by default, uses only a fixed installed NVIDIA utility with a 3-second subprocess timeout, and is disabled by `/profile-set gpu_guard | off`. Diagnostics reports system CPU and supported NVIDIA GPU samples. AMD/Intel GPU metrics, Ollama device attribution, sustained-load hysteresis and validated performance targets are not implemented. Unknown readings do not impose a cap.

For persistent semantic indexing, manually install the existing optional local model (`ollama pull nomic-embed-text`). In Dashboards choose **Meaning search: status**, then **Meaning search: build the next 120** repeatedly. Each batch commits every 12 completed records and reconciles changed indexed document representations and embedding-model digest. Run builds outside gameplay. Developers running from source can use `python -m sc_copilot.vector_index build --records 50000` to process the corpus in one explicitly initiated foreground operation (stop with Ctrl+C and repeat to resume). Maximum corpus size is 50,000 records; the original snapshot is 19,139 records. The index covers one bounded category/name/body excerpt per record (first 1,500 body characters), not every word or a complete external source. Indexing may take substantial time, RAM, disk and GPU resources. The derived table is included in local database backups; use the clear-index button to remove its contents without deleting knowledge or player data. SQLite may retain allocated file space for reuse.

Select Quality mode and enter `/profile-set vector | on` to permit exact cosine search across the currently indexed subset, merged with lexical candidates. A successful corpus search skips redundant shortlist embedding. Other modes, resource downgrades and anchored ship follow-ups retain the earlier behavior. If no usable index exists, lexical retrieval remains available (optional shortlist reranking if enabled separately). Model tags/digest and current indexed text are checked; version filters are retained. Matching category/name/source/version labels are deduplicated during merge and may represent distinct records; this is not identity resolution. Coverage status counts matching representations, not validated vector quality. No model or weight download is automated. Real inference, throughput and device compatibility remain unverified.

### Exploration and survey workflow

Use /exploration-leads exact version | parent location to list up to 50 recorded direct child locations in the selected snapshot. The parent must match exactly and unambiguously; resource flags are yes/no/unknown, not live resources. Use /survey-add exact version | location | objective to create a local survey and /survey-board to inspect the latest 100. Use /survey-state ID | visited | note after manually visiting, followed by reviewed or abandoned. Planned surveys can be abandoned; reviewed/abandoned are terminal. Only the latest state note is stored, not a complete change history. /next-steps combines declared goal, local mission state, manual reminders and open surveys; the daily briefing includes it. Existing session-only Local manual-record reminders can now surface visited surveys needing review, or planned surveys at the declared location, if the declared goal is exploration-related. No game-state or actual discovery detection is implied. The Planner now contains 134 operations. /training adds scanning survey, racing, data running, base building and towing guidance; these are original checklists, not patch-verified mechanics.

### Shared objectives and engineering timelines

Use /crew-objective-add title | role to record an objective, /crew-objectives to review local entries, and /crew-objective-state ID | active/done/cancelled to update progress. Planned → active → done, or planned/active → cancelled; terminal states cannot reopen. The open-objective limit is 50 and local history is limited to 1,000. One-shot and recurring signed crew transfers explicitly ask whether to share open objectives; leave this off when exchanging with older software. Objective snapshots are authenticated by the pinned sender key, encrypted with the existing group key, and displayed separately from local assignments. A later authenticated board without objectives removes the prior displayed snapshot; completed objectives are not shared. No remote editing, automatic merge, or game-account identity verification. Recurring outbound sessions retry with exponential backoff capped at 60 seconds and count recovered interruptions; a recovery means successful transmission or verified receipt, depending on the selected receipt mode. Sessions still expire after at most ten minutes; no automatic restart after shutdown.

Use /engineering-timeline JSON scenario to evaluate up to 24 stages (total duration at most 3600 seconds). Supply a baseline matching /engineering-save and stages with name, seconds, power, cooling and conditions. Null power/cooling retains the previous budget; conditions is a mapping from system name to 0–100. Stage overrides persist until changed again. Shield state carries forward and positive excess heat accumulates; priority allocation is recomputed each stage. This is a manual model, not verified game physics, a live fault detector, or a topology simulation. The Planner now has 138 operations.

### Patch reconciliation and database recovery

On the Knowledge tab, under Advanced, use **What is missing for one patch** to identify missing exact-version records, missing UUIDs and repeated UUID groups for supported categories. This is a local coverage audit, not an upstream completeness check. **Save missing patch records to a file (internet)** fetches selected Wiki categories and builds a reviewed delta that preserves other patches, unversioned rows and same-patch entities absent upstream. Only matched exact UUIDs are updated, missing top-level fields are retained, present fields are replaced as whole values, and exact duplicate matched rows are collapsed. Conflicting matched local UUIDs block the proposal. No changes are applied until the existing verified delta workflow is explicitly approved; checksum and baseline verification are repeated. Scheduled one-shot acquisition now uses this additive path too. The older explicit category-replacement exporter remains available; review its replacement scope carefully.

In Dashboards, **Check a backup** checks the trusted SHA-256, recognized schema, SQLite quick_check and FTS5 integrity on a separate staged copy. **Save a checked recovery copy** writes a new verified database without replacing the live database, useful when normal restore cannot preserve a healthy pre-restore copy. Protect backup and recovery files because they contain private local records. Normal restore now also verifies FTS5 and reports the pre-restore backup checksum. If normal restore cannot back up the live database, it still refuses to replace it; separate recovery export is not automatic corruption repair or installation. The session-only optional **Check database integrity every 30 minutes when idle** uses the existing maintenance gate; results appear in Dashboard status, no automatic repair or external upload. Close or uncheck to stop future checks; an already running check is not interrupted.

### Integrated AI settings and patch safeguards

The Settings tab now includes semantic reranking, persistent vector retrieval, adaptive RAM/CPU protection and NVIDIA pressure protection checkboxes. Save Settings to persist the selection. Existing profile commands remain available; if changing preferences by command, reopen the app to reload the corresponding Settings controls before saving them. All four are opt-in. If a numeric observed build has no unique matching ship snapshot version, conversational retrieval withholds unscoped evidence; explicit historical advisors remain available. Model-selected optional advisors are disabled for numeric observed builds until all tools support reliable version scoping. Clear memory refuses active work, stops speech and disarms conversation, and resets advanced preferences. This does not erase backups or all other player records. Disable the periodic integrity schedule before restoring a database.

### Local AI privacy boundary

Select a locally installed model such as qwen2.5:3b. The app now refuses explicitly cloud-labelled model identifiers and malformed identifiers in chat, readiness and setup. This is a name-based safeguard, not proof of local execution: Ollama's local API can also route cloud models. To enforce local-only behavior in Ollama, set OLLAMA_NO_CLOUD=1 in the Ollama user's environment or set disable_ollama_cloud to true in ~/.ollama/server.json, restart Ollama, and verify its log reports cloud disabled. The co-pilot does not modify Ollama configuration or manage its firewall. Do not use untrusted model aliases or servers. See https://github.com/ollama/ollama/blob/main/docs/faq.mdx and https://github.com/ollama/ollama/blob/main/docs/cloud.mdx. No paid provider enabled.

### Private conversation mode

In Settings, enable Private conversation mode and Save Settings (or use /profile-set private | on). New chat exchanges are not saved to the local conversation history, and both recent and older saved conversations are excluded from model context. The opt-out survives profile reset and Clear memory. Previously saved exchanges remain until explicitly cleared; turning private mode off allows history use again. The command deck still displays conversation text in memory during the running session. Declared gameplay preferences, manually saved player records, journals and independent backups are not affected. Clear memory enables SQLite secure_delete for conversation rows; this does not guarantee forensic erasure from old backups, OS caches, filesystem copies or storage media. Private mode is not a replacement for disabling Ollama cloud features.

### Offline benchmarks

Dashboards includes Test the search speed (fixed nonpersonal search queries, median/p95/max latency, CPU time and sampled process RSS) and Database stress test (100–50,000 generated rows; temporary database, no live records changed). Run outside active gameplay. The report measures connection-open and SQLite lexical retrieval, not cold GUI startup or actual model inference, FPS or GPU overhead. CI saves a synthetic 20,000-row benchmark report. For larger runs select 50,000 rows. Timings depend on hardware, storage, cache and load; not a service-level guarantee.

### AMD GPU and local AI diagnostics

The Dashboards tab now offers Is the AI model on the graphics card?, using Ollama's loopback /api/ps endpoint. This works independently of NVIDIA tooling and reports the server's model allocation, not total GPU utilization or free VRAM. Inspect residency while a model is loaded (Balanced/Quality keep-alive); Light mode can unload immediately. RX 9070 XT has 16 GiB nominal VRAM. Ollama's hardware documentation lists RX 9070 XT for Linux ROCm, not its Windows ROCm table; Windows Vulkan is an alternative, subject to actual driver/backend support. See https://docs.ollama.com/gpu and https://docs.ollama.com/api/ps. Confirm cloud disabled and actual GPU offloading; no automatic driver changes. The existing NVIDIA pressure guard remains NVIDIA-specific. Begin with qwen2.5:3b during gameplay; compare 7B and 14B quantized models outside gameplay, subject to free VRAM, RAM and measured latency. Test the AI answers explicitly for four synthetic prompts covering grounded numbers, unknown information, injected record text and patch scope. It reports exact-format pass counts and latency, not a general accuracy score. No real player records used. Numeric citations referring to unavailable evidence now receive warnings; valid markers do not establish factual support.

### Dual AMD GPU managed inference

Target hardware example: Ryzen 7 9800X3D, 64 GiB system RAM, RX 9070 XT (16 GiB) for Star Citizen and RX 6700 XT (12 GiB) for Ollama. This is a suggested allocation, not verified GPU affinity. In Ollama's Windows Vulkan backend, identify the actual Vulkan device index in the server logs, quit Ollama, configure GGML_VK_VISIBLE_DEVICES to the verified 6700 XT index (do not assume Windows GPU numbering equals Vulkan numbering), and restart Ollama with cloud features disabled. See https://github.com/ollama/ollama/blob/main/docs/windows.mdx and https://github.com/ollama/ollama/blob/main/docs/gpu.mdx. Confirm the backend and adapter by observing actual GPU memory use; recheck after driver changes or reboot. No automatic environment, driver, BIOS or server changes are performed by Co-Pilot.

In Dashboards, Sample Windows GPU adapters lists WDDM adapter LUIDs and current dedicated usage/busiest-engine percentage; these are counters, not a model of exact physical memory availability. Correlate the LUID to the intended 6700 XT before selecting it. In Settings choose gameplay policy, Balanced ceiling, 12 GiB nominal GPU capacity, 2 GiB VRAM headroom, 16 GiB available-system-RAM headroom, 4 CPU threads, GPU layers -1 (server automatic), and confirm verified server-side adapter selection. Save Settings. The managed gameplay policy caps model selection at 7B and suppresses optional model-selected advisors/vector inference. It chooses only an installed canonical model whose conservative estimates fit; unavailable measurements or insufficient headroom can force knowledge-only mode. The legacy manual policy remains default. The selected WDDM adapter is a sampling target, not a command to Ollama. Reservations are soft decision thresholds, not OS memory allocations; shared resources, PCIe links, driver/backend limitations and competing clients still matter.

For desktop use choose Quality or Deep and optionally permit CPU/hybrid mode with explicit GPU layer count (0 CPU only). Automatic layer allocation remains a backend decision, and partial offload estimates do not guarantee fit. Deep is capped at 16,384 context and 1,500 output target; it does not automatically install a 32B model. Compare installed models outside gameplay; diagnostics skip already-resident models, evaluate four synthetic prompts per available model sequentially and request unload after each. Explicit load/unload acts on the selected installed model and may affect other Ollama clients. No model downloads occur. Two cards' memory is not a unified VRAM pool; multi-GPU inference remains an external backend configuration and is not managed by this application.

### Guided secondary-GPU setup and allocation check

Use Dashboards > List my graphics cards for DXGI adapter names, dedicated capacity and WDDM counters correlated by LUID. Set up a graphics card for the AI lets you choose the intended adapter (prefers the RX 6700 XT when listed), sets a draft Balanced gameplay ceiling, 2 GiB VRAM headroom, 16 GiB RAM headroom, four CPU threads and automatic layer allocation. It clears GPU-binding confirmation; review and save only after actual server device selection. Changing the adapter also clears confirmation. Copy the Vulkan setup steps requires the verified Vulkan index from Ollama logs; no environment changes are performed. See https://docs.ollama.com/gpu and https://docs.ollama.com/faq. The RX 6700 XT is not on the Windows ROCm list; Vulkan is the intended candidate backend. Test which graphics card the model uses uses an installed model of at most 8 GiB, requires no resident models and available GPU counters, samples before/after loading, reports Ollama residency and dedicated memory deltas by adapter, then requests unload even on observation failure. Run outside gameplay with no other clients and cloud disabled. Deltas do not prove exclusive GPU affinity; confirm server logs and actual device load independently. Acknowledged unload is not a guarantee that memory has already been released. Managed budgeting now uses the smaller of configured and DXGI-reported dedicated capacity; missing usage stays unknown. No driver/server/BIOS changes or downloads.

### Gameplay contention monitor and extended stability workload

Enable the session-only Monitor gameplay resources checkbox in Dashboards. It samples available physical RAM, system CPU, application RSS and DXGI/WDDM GPU counters every 30 seconds when the application is not performing foreground/voice work. It retains up to 120 observations in RAM, not a persistent telemetry log. Managed requests can reuse a compatible sample no older than ten seconds; otherwise they collect a fresh one. Elevated pressure caps gameplay inference to Light; critical pressure selects offline. Two consecutive fully observed healthier readings relax the cap one level at a time. A busy gaming GPU alone does not imply contention. Disabling the monitor clears its retained history; it does not disable the ordinary managed admission checks. No interruption of an already-running request or automatic unloading is claimed. Gameplay voice transcription uses one CPU thread, desktop/manual two; existing local model is reused until the thread setting/path changes. Deterministic advisors skip unnecessary model inventory and hardware preflight. Use extended synthetic retrieval soak for 1–1000 four-query cycles on a temporary 20,000-row corpus; review first/last latency windows, sampled RSS and integrity. This is not a multi-hour game/GUI/inference stability test. Run soak outside gameplay.

### Measured activity earnings and profession recommendations

Use /activity-record exact patch | salvage | Vulture | Stanton | 30 | 40000 | 5000 | completed to record a manual activity attempt. Enter all elapsed minutes and actual earned revenue and costs in aUEC; failed and abandoned attempts count too. Use /activity-history exact patch to review the latest 50 entries, /activity-compare exact patch (also available in Dashboards) to compare weighted net earnings per hour, and /activity-remove ID to correct an erroneous record. Three or more attempts and positive measured net rate are required for a historical recommendation. This threshold is a provisional heuristic, not statistical confidence. Records are segregated by exact player-entered patch label; no live availability, account sync, risk probability or future return is inferred. This ledger is separate from conversation memory and included in full database backups.

### Degradation, repair prioritization and weapon comparison

Planner > Dependency-aware degradation and repair plan accepts /repair-plan followed by a JSON object with minutes, materials and systems. For each system enter name, condition (percent), minimum readiness condition (percent), wear_per_hour (percentage points/hour), hours, repair_to (percent), repair_minutes, materials, weight and requires (names of earlier systems). Example:

```json
{"minutes":5,"materials":2,"systems":[{"name":"Power","condition":50,"minimum":60,"wear_per_hour":0,"hours":1,"repair_to":100,"repair_minutes":5,"materials":2,"weight":1,"requires":[]},{"name":"Shield","condition":90,"minimum":60,"wear_per_hour":0,"hours":1,"repair_to":100,"repair_minutes":5,"materials":2,"weight":10,"requires":["Power"]}]}
```

The exact bounded search selects indivisible repair actions maximizing the sum of ready-system weights within stated limits, then minimizes repair time and materials. Readiness requires all dependencies ready. Wear is a linear user-entered estimate, not a verified degradation mechanic. The result does not establish actual repair feasibility.

Planner > Exact-patch weapon firing comparison accepts /weapon-compare followed by a JSON object with version, seconds and weapons (up to twelve scenarios). Each scenario has weapon (exact name or uuid:ID), label, capacity (effective shots), refill (shots/s; zero is finite magazine), delay (seconds), hit (percent), damage_factor (0–1). Example:

```json
{"version":"exact recorded patch","seconds":30,"weapons":[{"weapon":"exact gun name","label":"Measured burst","capacity":30,"refill":5,"delay":2,"hit":80,"damage_factor":0.7}]}
```

The comparison reads exact-version recorded RPM and alpha, rejects ambiguous names, and ranks adjusted modeled damage using full-burst/full-refill arithmetic. Damage factor is an entered multiplier, not a simulated shield/armor resistance. No actual fit, shared capacitor, heat, projectile travel or combat outcome is inferred. Both commands are read-only and appear in the searchable native planner.

### Multi-destination expedition planner

The read-only /expedition-plan JSON scenario (Planner > Multi-destination fuel and deadline expedition) combines explicit directed travel legs, starting fuel, reserve, confirmed refueling, elapsed mission deadlines, task prerequisites and up to four alternative end locations. Example:

```json
{"start":"A","destinations":["A","C"],"minutes":30,"capacity":10,"fuel":8,"reserve":2,"legs":[["A","B",4,4],["B","C",4,6],["C","A",4,2]],"refuel":{"B":3},"tasks":[{"name":"Survey","location":"B","minutes":2,"fuel":1,"deadline":10,"net":100,"requires":[],"confirmed":true}]}
```

Use one consistent integer fuel unit (capacity at most 1000 ticks); all durations and deadlines are whole minutes from departure. Tasks are local to their stated location; explicitly enter travel as legs and include travel/refuel costs in the estimated net amounts. Refuel is a full refill with entered duration, not a verified service. At most eight tasks, twelve locations and 100000 search states. For each destination maximize confirmed task net, then minimize elapsed time, then maximize fuel remaining. Each alternative is a separate optimized route from the starting state, not a guaranteed mid-trip escape route. Replan from your actual position, remaining time, fuel and remaining task prerequisites if circumstances change. No current-patch route or service availability is inferred.

### Crew assignments and single-member contingencies

Planner > Crew skill and equipment assignment accepts /crew-assignment JSON; Crew single-member loss contingencies accepts /crew-contingencies with the same scenario. Supply up to 12 people, up to 10 simultaneous role slots and an absent list. Example:

```json
{"crew":[{"name":"Alex","available":true,"skills":{"pilot":95,"engineer":80},"equipment":["repair tool"]},{"name":"Blair","available":true,"skills":{"pilot":70},"equipment":[]}],"roles":[{"slot":"Flight","skill":"pilot","minimum":60,"required":true,"priority":10,"equipment":[]},{"slot":"Repair","skill":"engineer","minimum":70,"required":true,"priority":10,"equipment":["repair tool"]}],"absent":[]}
```

The exact assignment maximizes filled required slots first, total covered priorities second and sum of entered skill scores third. A person may fill only one simultaneous slot; missing skill or required personal gear excludes that candidate. Contingency mode repeats the optimization with each selected member individually unavailable. These are separate hypothetical absences, not automatic reassignment or actual game readiness; enter skills and equipment honestly and verify roles and gear in game. Results never change the local roster, crew objectives or remote peers. No external calls.

### Integrated operation review, fleet recommendations and scenario editing

Use /operation-review JSON with crew and expedition objects matching the existing crew assignment and expedition formats. Required crew coverage and at least one feasible endpoint are checked independently; missing required roles produce HOLD and route results remain conditional. /hangar-recommend exact patch | cargo | any ranks declared hangar entries by one recorded stock metric (cargo, shield, hull, speed, pilot_dps, sustained_dps), optionally at a declared location. It rejects absent/ambiguous exact-patch records and separately reports repeated positive historical activity rates; it does not infer the best ship for a profession or actual availability. /patch-priorities exact patch identifies categories with absent exact-tagged records or mixed local versions, prioritizing missing core categories. Use existing reviewed additive reconciliation for selected supported categories; historic retention is not a defect. No new provider fetches are automatic. Three new read-only AI advisor tools (hangar_recommend, activity_compare, patch_priorities) are subject to existing opt-in, scope and resource guards. Planner > Edit structured scenario / example opens a multiline editor for JSON-only commands, with illustrative templates for crew, expedition, repair, weapon and integrated operation review. Syntax is checked and compacted; accepting a draft does not execute it. Full scenario validation occurs when explicitly run. No new automated game actions.

### Saved expeditions and operational workspace

Use the native Planner's Create simple expedition with guided fields button to prepare a one-leg scenario without writing JSON. It fills the draft for review, not execution. More complex tasks, legs and refuel stops use the existing structured editor. Save a feasible nonempty route with /expedition-save Name | destination | JSON scenario; /expedition-list and /expedition-show Name show the original plan and manually confirmed progress. /expedition-state Name | start activates the plan, /expedition-confirm Name | 1 confirms exactly the expected next step, and the final step closes the plan. /expedition-state Name | abandon closes a planned or active plan; /expedition-remove Name removes a nonactive record. Use a new name for revised plans. Up to 100 stored plans with 500 steps each; included in full database backup, separate from conversation memory. Dashboards > Command board combines the local expedition board with mission recommendations. Natural-language aliases such as “show my expeditions” and “review saved expedition Name” are read-only. Progress is manual; planned fuel, duration and income are not actual remaining resources or realized outcomes. The guided form covers only one directed leg; advanced scenario editing still requires structured inputs.

Dashboards > Test finding and answering executes three synthetic patch-scoped questions in a temporary database, including a mismatched observed build. It scores exact-format answers and checks private-mode history retention. Run outside gameplay with a local installed model and cloud disabled. This is a small end-to-end diagnostic, not comprehensive accuracy or real-game evaluation. Patch reconciliation now blocks before provider fetch if an existing stored version tag disagrees with its record body; resolve inconsistent metadata through reviewed recovery rather than silently changing historical records.

### Graphical expedition editing and reviewed AI drafts

Planner > Open multi-leg expedition editor supports the existing expedition schema: departure and up to four final destinations, time/fuel/reserve, editable directed legs, refueling stops, and tasks with local duration, fuel, elapsed deadline, net estimate, prerequisites and explicit confirmation. Open an existing /expedition-plan draft to edit it. Semicolon-containing destination/prerequisite names require the JSON editor. Accepting the graphical form validates the schema and fills the planner argument field; it does not run the solver, save progress or initiate travel. Planner > Draft expedition from description (local AI) is an explicit one-shot request for a saved Manual workload using Balanced/Quality/Deep, an installed model, and operator-confirmed cloud-disabled Ollama outside gameplay. It sends only the description and schema, not player records. Missing-input results are displayed; completed drafts are schema-checked and all task confirmations are reset to false before graphical review. The model may still invent or mistranscribe valid-looking values; verify every field before running. No automatic execution or saving. Existing opt-in local reminders include the next pending step of up to three manually active expeditions, deduplicated using progress/update identity. Voice playback depends on existing voice settings; reminders are not live navigation.

### Operational context and readiness conversation

Ask “show my operational context” or use /operation-context for declared ship, location, role, goal, recent planned/active missions, expeditions and next planned steps, and crew role labels (not player names). “Preflight check” or /operation-preflight combines this with existing maintenance and stock resource advisors for the explicitly declared ship. It does not establish departure clearance or actual game readiness. If older conversation memory is enabled and private mode is off, immediately after “review saved expedition Name” ask “what is next for that expedition?” to review that named plan. No model-generated identity is used; ambiguous or unrelated previous requests are not resolved. Optional read-only model tools can select operational context or an exact saved expedition under existing tool, patch and resource guards. Profile slash commands now refresh the corresponding Settings widgets; changing the stored GPU adapter clears prior binding confirmation. Setup checklist distinguishes manual from managed model policy and uses the local model identifier validator. It does not load a model or independently verify cloud configuration or GPU affinity.

### Managed inference residency and timing

Managed gameplay/desktop admission now queries Ollama's loopback running-model inventory before selecting a model. If any model is already resident, or the inventory cannot be obtained, the managed request uses offline knowledge instead of allocating another model. Review the residency panel and wait for natural expiry or explicitly unload a model only if you own its workload. Managed answers request keep_alive=0 and skip optional model-selected advisors and embedding inference to avoid extra allocations; deterministic local advisors remain available. This may increase cold-start latency. The request does not prove actual release and does not lock out other Ollama clients. Positive GPU-layer allocations require the full conservative VRAM estimate; CPU-only desktop fallback remains available with explicit hybrid permission and sufficient estimated RAM. Larger partial-offload configurations require future measured allocation validation. Local quality diagnostics now report optional server-reported load, prompt and generation durations and tokens/second when valid fields are present. They do not retain prompts in the metrics object or measure gameplay FPS.

### Loading ship and part stats from a file

Knowledge > Load ship and part stats from a file takes the stats file made by the separate add-on. The figures are saved as new records marked with their game version, beside the older Wiki records, and answers use the newest ones. Newer readers also give FPS weapons, attachments, armor and clothing, which adds about a minute to the load. Only ships, parts and gear the Wiki already lists are loaded, so download the Wiki knowledge first. What the file does not state is left out: hull health comes from the older record and the answer says from which version, and a ship's gun or missile total is missing when it can't be worked out from its factory weapons. Knowledge > Undo the last update file undoes a load one category at a time. Once the Wiki has the same patch you don't need the file. Not tried inside Nexus on Windows yet.

## Loadout page

Choose **Loadout** on the left and type a ship's name. The left side lists its hardpoints with what the factory fits. Pick another part from a list to change it, or "Empty" to take it out; only parts whose type, size and tags the records say will fit are listed. The right side adds up damage, missiles, shields, power and coolant from the fitted parts, shows the factory figure next to each one you changed, and lists what the ship record states about hull, armor, flight, fuel and signature. A figure the records lack shows as a dash, and a part with only an older game version's figures is marked. Weight and signature are for the factory parts, and power use is not worked out. Your choices are saved per ship on this PC (not in private mode); **Back to factory loadout** removes them. Check the fit in game: the records can be wrong or behind.

When you change a part, a **Shopping list** appears above the figures: the cheapest shop reported for each new part, grouped by shop, with a total. Parts no shop reports are listed apart and are not in the total. **Copy list** puts it on the clipboard. It lists the lowest reported prices, not the shortest trip.

Tried with 4.10.3 Wiki records in Linux, not yet on Windows.

Knowledge > Update all knowledge: Wiki, my game files and StarStrings does everything in one click, if you have the add-on (Nexus-RDR.exe). The first time it asks where the program is. It fetches whatever is new on the Wiki (internet; knowledge you already have is not downloaded again), reads your game files, loads the figures on top, and installs StarStrings again if Nexus installed it before (internet). This takes several minutes. Everything is saved on disk; with the memory option on, a copy is also held in RAM while you play. Close Star Citizen first. CIG has not approved reading the game's files. Not tried on Windows yet.

### Knowledge-source compatibility and offline reconciliation

Knowledge > Test one Wiki category (internet) explicitly sends only the selected category and exact version to the public Wiki API, requests one sampled record, and checks the envelope, pagination, identity, version and category-specific fields. A successful sample does not prove full coverage or live availability. Mission acquisition now explicitly requests ungrouped variants. Knowledge > Compare a records file with mine accepts a normalized JSON object mapping 1–10 supported categories to nonempty record lists, an independently trusted SHA-256, and the exact source patch. It verifies the source bytes, rejects conflicting version fields, and creates a separate additive proposal without contacting the internet or changing the database. Review and apply the proposal using existing delta validation and rollback controls. Historical and absent records are retained; unversioned or unsupported categories require a separate reviewed acquisition. Database restore is blocked during active resource sampling or enabled resource monitoring in addition to previous monitoring restrictions.

Provider references reviewed: https://api.star-citizen.wiki/developers and https://skmtc.dev/starcitizenwiki/apis/star-citizen-wiki-api/docs/api/missions/get . Credit api.star-citizen.wiki. Provider documentation states commercial use is not permitted; confirm content rights and terms before redistribution. This batch validates against documented interfaces and synthetic fixtures, not successful live API calls.

### Your fleet added up

Ask **tell me about my fleet**, **what is my fleet worth?**, **how much cargo can my ships carry?** or **what is my fleet
missing?** Nexus reads your hangar list (`/hangar-add`, or a HangarXPLOR import) and the saved ship records. The worth is
today's standard pledge prices, not what you paid. A job counts as covered when a ship's listed role says so.

### Manual hangar availability

Use /hangar-availability to review local entries and /hangar-availability-set ID | available | 60 (or unavailable/unknown) to declare availability for 1–1440 minutes. Expired or missing declarations are unknown. Removing a hangar entry clears its declaration, including when SQLite reuses the row ID. /hangar-available-compare exact patch | cargo | any restricts the existing stock-metric comparison to unexpired declared available entries. The ordinary /hangar-recommend remains unfiltered. All values are manual and no claim, location, ownership or RSI account state is inferred.

### Player record history and scoped after-action review

Existing /reputation-set, /standing-set, /org-set, /pledge-set, /condition-set and /threat-report commands now record timestamped changes in the same SQLite transaction as current state. History starts with new writes; older records are not reconstructed. Use /record-history kind | subject (kind: reputation, standing, org, pledge, threat, condition; condition subject is the ship) to review up to 100 newest entries. /record-history-clear kind | subject deletes that selected history, preserving current records. The shared history limit is 10,000 entries; at capacity, writes that would add history fail until you explicitly clear unneeded history. History includes personal player-entered information and is separate from conversation memory; full backups may retain copies. /threat-report-source location | medium | 60 | personal observation | note adds a declared source to the historical report; no source authentication or live community feed is performed. /activity-debrief exact patch | ship summarizes all recorded matching activity attempts, including failed/abandoned runs and costs, with elapsed time, net earnings, weighted net/hour and recent attempts. It is not an automatically detected combat or single-session debrief. No patch attribution is inferred for existing reputation/standing/condition records. No external access.

### Quantity-aware hangar, CCU paths and material planning

Normalized hangar import additionally accepts {"format":"sc-copilot-hangar-v2","ships":[{"name":"Example","quantity":3}]}. Quantities are minimum declared counts at the imported-pledge unknown location; repeat imports are idempotent, lower counts do not delete rows, and independently entered in-game locations are not reconciled with pledges. Maximum 1000 rows after import. Legacy imports continue to deduplicate names.

**HangarXPLOR exports.** The same button reads the `shiplist.json` and `shiplist.csv` files from the HangarXPLOR browser extension (the files FleetYards also imports), checked against the extension's own export code. Each exported ship becomes one hangar row, so two of the same ship from two pledges stay two rows. Names are matched to the knowledge base by model name, then manufacturer plus model; unmatched ships are kept under the export name and listed. Pledge id, name, LTI, warbond, cost and date are kept locally for CCU and buyback planning (`hangar_pledge_items`). Re-importing the same file adds nothing. Prefer the JSON: the CSV's Ship column shows your custom ship name when you set one. Tested with fixtures built from the extension's code, not with a real exported hangar.

/ccu-chain JSON accepts currency, start, target, credit, ships (name and value), and upgrades (from, to, price, kind, confirmed). Kind is owned (zero additional price), credit-eligible, or cash-only. Enter at most 64 ships and 256 options with strictly increasing declared ship value. Prices use the same currency and at most two decimals. Only confirmed edges are considered. Minimizes new cash after declared credit; ties favor lower total new price, then shorter retained paths. Search limits fail without approximate results. This is not an RSI quote, an entitlement check, a buyback redemption model or a purchase. Taxes, eligibility and store restrictions must be verified separately.

/joint-owned-plan ship | regen | 0 | 0 | 0 | 0 | 3 | JSON owned list extends the existing joint optimizer with exact-patch spare equipment quantities (kind, uuid, quantity). Shared quantities constrain substitutions across ports; stock kept in place consumes no spare and removed parts are not credited. The list is explicitly entered, not automatically resolved from the name-only inventory. Identity-aware search disables unsafe cross-item pruning and retains the existing combination cap. /repair-material-plan JSON accepts scenario (the existing repair-plan object), stock (material name to quantity) and demands (every exact system name mapped to its material-use object). The existing aggregate materials/time and dependency constraints remain in force in addition to per-material limits. All are manually entered estimates; no actual materials consumed or in-game repair, purchase or fit performed.

### Scenario sensitivity and measured practice

/expedition-contingencies JSON accepts scenario (an existing expedition-plan object) and alternatives (1–4 named cases, each with name, closed_legs as [origin,destination] pairs, closed_refuel as location names, fuel_percent 100–300, and task_net mapping task names to revised net estimates). Each case independently reoptimizes from the same departure state; fuel consumption on travel legs is rounded upward, task fuel is unchanged. Reports feasible endpoint counts and lowest optimized net among feasible cases. Not one robust itinerary or mid-trip recovery guarantee.

/practice-compare JSON takes version, ship, test, baseline and variant labels, metrics (1–6 names), and pairs (3–30 objects with baseline and variant metric maps). Metrics: hit_percent, shield_remaining_percent, countermeasure_use, completion_seconds, fuel_used, ir, em, heat, power_margin, coolant_margin, net_earnings. Reports medians and paired difference ranges and counts favoring the specified metric direction; interpret tradeoffs rather than assuming an overall winner. Use only comparable in-game trials, consistent units and one changed variable where practical. No actual data or physics inferred.

/cargo-risk JSON accepts capacity, budget and scenarios (2–5 named cases with fees and items, each item name,buy,sell,stock,demand as in cargo-basket). All cases require identical commodity names. Maximizes minimum modeled profit for the same whole-SCU basket, subject to stock, demand, budget and capacity in every case. No purchase is a valid option. No live trade, packing, navigation or probabilistic forecast. Enter trip costs in fees. All three advisors are local read-only and bounded; search-limit failures do not return approximate results.

### Voice draft protection and portable recovery

Hands-free voice submission is rechecked after transcription completes: the conversation must still be armed, the window visible, no foreground operation active, no typed draft present, and the text must be a short non-command without control characters. Explore-mode changes and slash commands require review. Conflicting typed drafts are preserved unless you explicitly replace them in the review dialog. Hidden-window late transcripts are discarded. This is not a general guarantee that every natural-language request is read-only; actual audio behavior remains to be tested.

The structured scenario editor now includes synthetic editable examples for CCU chains, paired practice, common cargo risk, multi-material repair and expedition contingencies. They are not observed game data. Review all inputs before executing.

Dashboards > Save my settings to a file saves the current on-disk model identifier, speech rate, volume and overlay opacity in a separate new JSON file and reports its SHA-256. Recover settings to a new file requires the trusted checksum and creates a new desktop-settings-compatible file; active settings are unchanged. Close the app and retain your existing settings before manually replacing desktop-settings.json. Executable/model paths, microphone activation, player records and GPU attestation are not transferred; local paths and audio options return to defaults in the recovered file. Complete database backup is separate. No cross-version migration or publisher authentication is implied.

### Recovery compatibility and source safeguards

Verified database recovery now checks SQLite's actual table classifications, exact supported knowledge index layout, and optional conversation scope and privacy table shape. Unsupported schema or invalid privacy/session values stop recovery. Older core backups without optional tables can be opened by the current application after recovery to a separate file; retain originals. Strict desktop settings parsing treats duplicate keys and nonfinite JSON as invalid and loads defaults, rather than selecting an ambiguous setting. This is not an automatic cross-version installer migration. The Windows build also runs a focused static source safety policy in addition to existing regression and dependency audits; it does not constitute an independent security certification.

### Reviewed detail coverage and conversational access

Use /detail-coverage galactapedia_details or /detail-coverage comm_links_details for reviewed archive coverage against the locally imported metadata index; use /detail-coverage commodities_details | exact patch for version-scoped commodity details. Commodity coverage reports returned exact-version tags separately from requested-only records whose actual version is unverified. A returned tag is provider evidence, not independent proof. Previously acquired requested-only IDs can be explicitly fetched again with the selected Wiki details workflow; the next-missing-ID workflow still measures acquisition, not patch verification. Strict JSON parsing rejects ambiguous duplicate keys, nonfinite numbers, excessive nesting and conflicting returned version fields. Read-only natural-language aliases include “show lore coverage,” “show comm-link coverage,” “show my available ships,” “show my reputation,” and “show my organizations.” All aliases read local data; none automatically contacts providers or modifies player records.

### Native crew editor and declared ship preflight

In the Planner, choose Open crew skills and role editor. The Crew tab holds player names, availability, absence and declared equipment; Skills holds per-player skill scores; Role slots holds required/optional simultaneous positions, minimum skills, priority and equipment. Use yes/no for Boolean fields and semicolons to separate equipment labels. Equipment containing semicolons requires the structured JSON editor. Accept validates and fills the selected crew assignment or contingency draft, without executing it or changing the local roster. Run the selected operation separately. The operational preflight now resolves the declared ship uniquely before invoking stock resource, signature and maintenance advisors; an ambiguous or missing ship holds these stock-dependent checks. If a supported role is explicitly declared, it also includes the corresponding role readiness review. Stock snapshot identity is not evidence of installed fit or live readiness.

### Graphical repair and cargo forms

In Planner choose Open engineering repair / cargo form. Select repair-plan, repair-material-plan or cargo-basket. Existing selected drafts are loaded; otherwise a synthetic editable example is provided. Repair forms accept fractional condition, wear, time, and material values and earlier system dependencies separated by semicolons. The material-constrained form adds separate stock and per-system consumption tables; use exact names. Cargo accepts whole-SCU quantities and integer aUEC, including budgets up to the existing solver limit. Acceptance uses the same input validators as the calculation engines, without running the optimization or making game/player-record changes. Run the selected advisor separately. These forms do not validate actual game mechanics or live trade conditions. Other complex scenarios remain accessible through structured JSON editing.

### Expanded graphical planner forms

The Planner button Open graphical planner form now also supports ccu-chain, cargo-risk and engineering-timeline. CCU editing includes declared ship values, currency, available credit, upgrade kind and explicit yes/no confirmation. Market risk editing uses separate named case and commodity input tables with shared capacity and budget. Timeline editing uses baseline systems in priority order, sequential stage rows, and condition overrides referenced by distinct exact stage names. Blank power/cooling stage overrides retain previous values. Deleting or renaming a stage requires updating its associated condition overrides. Duplicate stage labels or dependency labels containing semicolons require the JSON editor. All examples are synthetic. Acceptance validates the draft without running the optimizer or staged timeline; timeline validation performs one bounded baseline simulation. Execution remains separate and no purchase, game action, or player-record modification occurs.

### Voice reminders

Say or type a reminder and Nexus tells you when it is due. Every clock time in Nexus, shown, spoken or given by you, is
12-hour US Eastern (daylight saving included); exported files and file names keep their own formats.

- Set: "remind me in 20 minutes to check my refinery", "remind me to check my refinery in 20 minutes", "remind me in 1 hour 30 minutes", "remind me in half an hour to eat", "remind me at 9:30 pm to log off", "set a timer for 15 minutes", or `/remind 20m check refinery` (also `/remind 1h30m ...`, `/remind at 9:30 pm ...`).
- List: "what reminders do I have", "reminders" or `/reminders` (also Operations > Show reminders).
- Cancel: "cancel reminder 2" or `/remind-cancel 2`; "cancel all reminders" or `/remind-clear`.

When a reminder is due it appears in the Command deck output straight away (and as a tray notice if tray alerts are on) and is spoken as "Reminder: check your refinery." Spoken reminders are on by default (Operations > Speak voice reminders when due). Because you asked for them they don't wait for the 30-second alert cooldown, but they never talk over a recording, a transcription, a follow-up question or other speech; they wait up to two minutes for the voice to be free and then stay text only. In co-pilot mode Nexus briefly pauses the wake-word listener to speak and re-arms it afterwards.

Reminders run from 10 seconds to 24 hours ahead, up to 20 at a time, 160 characters each. They are kept in `reminders.json` in the Nexus data folder so they survive a restart; one that came due while Nexus was closed (in the last 12 hours) is announced at the next start. They never send anything to the game. Refinery jobs can add their own reminders to the same list. Tested with unit and offscreen Qt tests only, not yet with a live microphone or in game.

### Proactive reminders and private advisor selection

Enable Local manual-record reminders for the current session. New notices are sorted by type: declared location concerns, component condition, upcoming hangar availability expiry, claim estimates, expedition steps and surveys. A matching declared ship with an unexpired available declaration can generate a reminder within five minutes of expiry. Expired declarations remain unknown, never inferred unavailable. Up to 40 new messages are displayed per batch; overflow is counted, not queued, and can be reviewed in the relevant records. Spoken notifications require the separate speech-alert option, a visible idle application, no recording/transcription, no armed wake listener or active conversation, and no other speech/dialogue. They summarize the first prioritized message and additional count; suppressed audio is not replayed. Active expedition next steps now appear in the local recommendation advisor. All notices reflect player-entered information, not live ship observations. Private conversation disables optional model-selected advisor calls and conversation retention/retrieval; explicit commands and deterministic local advisors still work, and the declared profile may still be included in the local model prompt. Private mode is not a complete record-access isolation boundary.

### Advisor context budgeting and GPU confirmation

Optional model-selected advisors still require the tools preference and are disabled in private conversation, managed inference, observed-build contexts and resource-downgraded requests. Manual Quality and Deep modes may make a second planning pass if the previous advisor evidence fits the conservative UTF-8 context budget. At most three distinct read-only advisor calls are attempted across both passes. Historical question context is optional; the current request remains intact. Individual bounded advisor excerpts are packed independently in final synthesis; omitted sections are reported and bounded advisor outputs remain visible separately. GPU placement confirmation now requires an existing valid WDDM adapter LUID; changing or clearing that identifier invalidates confirmation. Individual preference writes are serialized. Confirmation remains a player attestation, not measured proof of physical GPU residency; the full settings save is not a single transaction across files and database.

### Bounded AI diagnostic session

Diagnostics > Longer AI test combines four synthetic model checks and three isolated retrieval checks for one selected installed model. Close the game and stop other Ollama clients, and verify cloud is disabled first. Light or Balanced only; model file at most 8 GiB and measured initial free RAM at least model size plus 12 GiB. The session requires an idle server and skips retrieval after a quality transport error, another model appearing, or measured available RAM below 8 GiB. It reports observed adapter memory deltas after quality checks, server-reported residency, elapsed time, and separate unload acknowledgement and idle-after-cleanup indicators. Light mode may have already released the model before sampling. These are observations, not proof of GPU placement, an inter-client lock, or guaranteed resource reservations. No player database, actual gameplay, automatic downloads or paid inference used by the diagnostic. Keep reports private.

### Verified local lore archive acquisition

Knowledge > Compare a lore file with mine accepts authorized local JSON with one or both categories galactapedia_local and comm_links_local. Each category contains records with exactly five string fields: id (stable identifier), title, text, link (public HTTPS without credentials, query or fragment), source (declared provenance). For example, a synthetic record is {"id":"fixture-1","title":"Example lore","text":"Synthetic historical text","link":"https://example.com/lore","source":"Synthetic fixture"}. Supply an independently trusted SHA-256 and confirm usage rights. The tool produces a separate additive category delta and its checksum; review and apply through the existing verified delta workflow. Existing identical identities are retained and conflicting identities are rejected; original provider indexes/details and other categories are unchanged. Local archive entries are unversioned and do not count as provider-returned detail coverage. No network requests or embedded URL retrieval occur. Hash verification is not source authentication, licensing verification or proof of completeness. No actual archive content is bundled by this feature.

### Historical build upgrade validation

The Windows CI pipeline now includes a cross-build installer test against the archived build #48 artifact. This installs and smoke-tests the earlier binary, stages a synthetic legacy database and settings in an isolated CI directory, installs the successor over the earlier application, opens the successor against those records, and verifies preservation after uninstall. Both versions are currently labelled 0.8.0: this is an actual different-binary upgrade test, not a version-number migration or test of every historical schema. The historical artifact is pinned to run 49207924014 and commit 519992be05f5ba34a7ce04e0d42e54e63ef0a397; its installer is kept as the pre-release `upgrade-test-0.8.0`, checked by SHA-256. The special upgrade smoke mode is restricted to synthetic CI fixture directories. Back up your real database and settings before any upgrade.

Historical upgrade gate correction: Build #50 stopped on a downloaded full-tree manifest mismatch before executing the historical installer. The historical CI step now verifies the exact installer and build metadata against the pinned artifact manifest entries and build identity; it does not verify or use the old portable executable tree. Full artifact checks remain strict for new packages, and future uploads explicitly include hidden files. This does not establish the precise cause of the old mismatch. A new successful upgrade run is required before claiming cross-build compatibility.

## Pre-testing usability additions

Diagnostics > Guided setup / readiness checklist now presents seven ordered steps covering installer trust, verified knowledge import and backup, offline/local AI, optional dual GPU, voice, game/crew and build-bound acceptance. Voice file checks distinguish missing or empty required files from a nonempty folder; they do not load the model or test a microphone. The GPU instructions are a suggested starting configuration, not a verified adapter mapping. Existing recovery, GPU preparation and voice diagnostic buttons remain the actual action paths.

Planner > Open graphical planner form now supports shield stress, engineering fault review and historical activity screening, in addition to the seven earlier forms. Accepting a form validates its draft only. Structured command input is checked before confirmation/execution for missing JSON, malformed JSON, object/array shape and size. Full semantic validation remains in each advisor. More complex scenarios retain the structured JSON editor. No network requests or game actions are triggered by validation.

The graphical planner also supports /industry-options (input materials, independent processing alternatives and per-method output yield/price/demand) and /crew-workload (crew limits, skills, personal equipment, availability windows and fixed task slots). Use exact names to link rows between tabs. Accepting only prepares a validated local draft; the workload search runs only on explicit planner execution. Industrial validation calculates bounded intermediate material quantities but does not rank alternatives. Semicolons in equipment labels require the structured editor. No actual market or crew readiness verified.

Settings now includes separate written AI verbosity and spoken reply verbosity (low, medium, high). Save settings to persist them. Written verbosity guides conversational output within the selected model budget; deterministic reports are unchanged. Automatic spoken replies use bounded excerpts of 400, 1200 or 2000 characters, not a second AI summary. The full reply remains visible, and alerts are unaffected. Settings rejects malformed adapter LUIDs, binding confirmation without an adapter, and reserves at or above configured VRAM capacity before writing. Actual adapter placement still requires separate verification. The /operation-decision graphical form supports historical candidates, profession checks, fuel and required crew roles; omitted checks and blank fuel values remain unknown. Accepting validates the draft only.

## Reviewed full snapshot replacement

On the Knowledge tab, under Advanced, select Preview a knowledge file (no changes), choose a local JSON/ZIP and provide its independently trusted SHA-256. Review incoming counts, declared versions and largest categories. Then choose Replace knowledge from a file (backs up first), reselect the same file and trusted hash and confirm replacement. The import validates the staged bytes again and creates a complete private database backup before replacing knowledge and category rollback history. Keep its SHA-256 and filename from the result; use Check a backup before any full restore. Restoring the complete database also returns player records and conversations to backup time. The preview is not mandatory or a completeness guarantee. The desktop local import and verified HTTPS download now both use recovery-backed replacement; the former unverified desktop import redirects to the verified local workflow. Lower-level library and CLI import behavior is unchanged. Prefer additive reviewed category updates for routine patch changes. Protect backup files, which include private data, and manage their retention manually.

## Voice configuration diagnostic

In Settings, select your microphone, Whisper folder, wake phrase, speech backend and volume. Click Check voice configuration (no recording or playback). Diagnostics reports whether the selected/default input supports the required 16 kHz mono int16 format, whether required recognition files are nonempty, whether the wake phrase format is valid, whether the Windows speech executable or configured Piper files are present and whether volume is muted. It does not open a recording stream, load a model, execute Piper, or play audio. Refreshing audio devices retains an exact matching input index/name or output ID when available; if unavailable, the UI reports that system default is selected. Verify the selection before recording. Windows wake and Windows speech use their respective system default devices. Test short reviewed push-to-talk, Voice Training and audible playback separately before enabling hands-free interaction or alerts.

## Sectioned Settings and display accessibility

Settings now has General (personality, verbosity, privacy, overlay and interface text size), Local AI (model, performance, memory and advisor options), Hardware (workload policy, GPU and memory limits), Voice (recognition and playback), and Advanced (Piper per-personality configuration and advanced preferences). Each section scrolls independently. The Save settings button remains below the sections. General > Interface text size previews a 13–22 px size and saves it with other settings; default 15 px. Planner and Dashboards also scroll. Existing player database and saved settings are retained on normal upgrade. No Windows display settings are changed. Physical display fit still needs verification on the user's screen.

Settings sections now organize related fields into two side-by-side stacks on wider windows, with vertical stacking on narrower windows. The breakpoint accounts for logical viewport width and font size. Save remains accessible below the scrollable section. Actual monitor fit requires personal verification.

The desktop now uses a muted charcoal and lilac palette with off-white text, distinct hover/selection/focus states, and visible scrollbars and diagnostic splitter. The in-app text size remains adjustable. Native Windows window chrome and system dialogs can retain OS colors. Contrast checks cover the core text/background color pairs; physical visual comfort is not established by CI.


## Persistent knowledge synchronization
Persistent automatic knowledge sync (public Wiki and UEX requests) is on by default since 0.8.9; the switch "Keep knowledge up to date in the background" on the Knowledge tab turns it off and that choice is kept. The app processes one target at a time on its own background worker, also while co-pilot mode listens, telemetry is connected or Nexus is hidden in the tray, but never during a question or a recording, with a five-minute gap, a one-hour gap after a full cycle, and provider cooldowns. The cursor persists. Each cycle covers ships, locations, missions, creature/NPC archive indexes, all 12 documented player-relevant item groups (including shop relationships), three metadata indexes, bounded lore/commodity detail batches, and a rotating market batch. Coverage is not guaranteed; inspect diagnostics for failed targets. No requests when closed. The Star Citizen Wiki publishes data per game version and can lag a new patch (on 2026-12-20 it still offered 4.10.3 while the game was on 5.0); "no changes" means local records match the newest version the Wiki has, and Nexus switches when the Wiki adds a newer one. Wake phrase defaults to "copilot"; Operations > Connect game telemetry when Nexus opens reconnects with the stored passphrase, asks for it once at launch when none is stored, and asks again if the game rejects it. Existing local records are retained; rollback history is bounded. No full gameplay guide or authoritative live server coverage is claimed.

The installer retains the existing application ID, install directory, and local data directory for upgrade compatibility. It removes the old executable and replaces it with Nexus.exe (formerly Krypt_Stalker.exe). Knowledge > Saved patch notes lists locally indexed title matches and indicates whether detail content has been acquired; it does not certify current official patch notes.

Automatic detail acquisition rotates past failed batches and revisits missing IDs. Diagnostics reports target progress and local lore detail coverage. Conversational results without a selected observed-build match explicitly warn that local records may be historical. No authoritative live-game verification is implied.


## Standalone compliance-oriented mode
This supersedes older game-log, overlay and live-telemetry instructions. No external overlay is created. Public live telemetry entry points and game-log monitoring controls are blocked pending CIG authorization; offline schema and synthetic transport tests are retained. Manual context and historical replay remain available. Enable the session-only global hotkey (Ctrl+Alt+F9) and background voice questions in Settings > Listening, then Hide to tray. Unassisted, confident questions are answered locally with speech; uncertain transcripts are discarded. Configure optional single-key mappings for the five exact command phrases; these are session-only dry-run previews and never send keyboard input. Disable background voice or use Disarm microphone in the tray. No game interaction is approved by this software. Keep voice assist options disabled for unattended visual-free recognition.


## Voice command profiles
Settings > Commands now contains 30 exact phrases in flight/navigation, engineering/utility and cockpit/communications groups. Configure actual game bindings yourself, using a single key or modifier chord, then Save settings. The profile persists locally. Use Recognition practice or the command deck to preview commands. No input is emitted; the global recording shortcut is reserved. The profile does not authorize live telemetry or simulated game input.


### Two ways to talk without a key
- **Co-pilot mode** (recommended, on at launch): always listening, or "Wake phrase first" in Settings > Listening > **Co-pilot listening**. It renews itself until you turn it off.
- **Tray wake session**: wake phrase only, for ten minutes at a time. See below.

A game action you ask for by voice or text runs at once. Self-destruct, eject, emergency exit and jettison always wait for "confirm action" (so does an AI pick that fires a weapon, follows uncertain speech, or with the AI-picks switch off), even when Settings says never ask. Only plain requests such as "eject" or "jettison the volatile cargo" reach those four; "stop eject" or "open the cargo" never do (fixed in 0.9.8). Settings can require it for every action. One sentence can name up to three actions.

### Background wake-word session
This is separate from co-pilot mode; you don't need it when co-pilot mode is on. Enable the separate tray wake consent in Settings > Listening. Use the tray action Arm background wake conversation (10 min). This works without the global hotkey. The microphone is rearmed between responses only during the bounded session, and disarming cancels pending transcripts. This is repeated wake-word interaction, not an open-microphone continuous conversation. Physical microphone and speech validation remains required.

### Optional natural follow-up
During an explicitly armed ten-minute tray wake session, enable the separate follow-up checkbox to allow one eight-second recording after the answer to a wake-origin question. No new wake phrase is required for that single follow-up. The microphone waits until speech playback finishes, and returns to wake-word mode afterward. Use Interrupt AI speech or Disarm microphone in the tray. This session has no open microphone; co-pilot mode's always-listening does.


### Manual situational awareness and background alerts
Operations > Type in HUD readings accepts shields, hull, hydrogen fuel, quantum fuel and atmosphere flag. Values expire after 120 seconds and are never represented as verified live game state. Show typed-in readings to see ranked guidance. Enable condition warnings and spoken advisory alerts to hear newly entered warning conditions. Enable local reminders and the separate tray alerts option for spoken reminders while hidden; the shared audio gate avoids interrupting voice sessions. No game data access or game input occurs through this feature.


### Spoken HUD reports and command interpretation
Use exact statements such as “report shields 20 percent,” “report quantum fuel 8 percent,” “report atmosphere non breathable,” or “report ship status.” The readings are player declarations, not detected telemetry, and expire after 120 seconds. A few exact aliases are supported; directional requests such as lower landing gear are never treated as blind toggles. The game integration policy displays available offline providers and blocked live integration. No game inputs are sent.


### Gameplay orientation and patch references
Use `/guide` for the topic list and `/guide mining` (or cargo, salvage, medical, flight, missions, exploration, engineering, getting started, PTU) for original version-neutral guidance with an official RSI reference link. Use `/patch-notes 4.10.3 PTU` to filter local Comm-Link metadata by exact title patch and channel. Omit arguments for all local matches. Only safe RSI reference URLs are displayed; no official pages are scraped. Title matches are not verified release announcements or interpreted changes. The local archive is incomplete.


### Acquisition recovery
If an automated detail batch fails, the next attempt for that collection probes an individual record. A failed individual probe advances the rotation one record at a time; a successful attempt restores ordinary batches. Provider rate-limit deferrals preserve the cursor and recovery state. No failed record is marked as acquired. Coverage counts continue to show missing records.


### Expanded character archive
The MediaWiki character index includes eight explicitly reviewed supplementary categories covering species, faction and historical status, in addition to Characters and Mission Givers. Membership is source metadata, not a guarantee of a character's current location, availability, faction allegiance or encounter status. Existing records and curated fields remain protected. The Fauna index continues to collect the primary fauna category. See https://starcitizen.tools/Category:Characters and https://starcitizen.tools/Star_Citizen_Wiki:API . No recursive web crawl or full article collection is introduced.


### Location and facility intelligence
Use `/location-info exact-version | location` or `/find-facility exact-version | exact amenity | optional system`. Both commands read already acquired locations and require matching explicit version tags. Use the recorded amenity label (e.g. Commodity Trading); unmatched searches list available labels. Results do not establish distance, real-time access, inventory or safe routes. Source schema: https://skmtc.dev/starcitizenwiki/apis/star-citizen-wiki-api/docs/api/locations/get .


### Item shop relationships
Use `/item-shops exact-version | item name` for named shop relationships in an acquired item snapshot. This is separate from equipment quote and route advisors. No purchase price, stock, availability or sale direction is inferred from a shop association. The provider documents optional shops relationships at https://skmtc.dev/starcitizenwiki/apis/star-citizen-wiki-api/docs/api/items/%3Aidentifier/get . Actual response compatibility requires a live provider test.


### Blueprint knowledge
The launch knowledge download and automatic knowledge synchronization include the version-scoped public blueprint index (1,634 blueprints for Wiki game version 4.10.3 when checked on 2026-12-20; the Wiki may not have 5.0 blueprints yet). The three blueprints the Wiki lists without an item name are stored under their blueprint key, for example `RADR RSI S04 Polaris`, instead of failing the whole download as before. Use `/blueprint crafted item name` (newest stored version) or `/blueprint exact-version | crafted item name` to review stored ingredients (with SCU amounts), crafting duration, whether it is available by default, dismantle and unlocking relationships where present. Which missions unlock a blueprint (owner request 2026-12-20): the Wiki's blueprint list only gives a count, so after the list Nexus reads each blueprint's own Wiki page (built from the game files) for those that have unlocking missions, about 730 pages for 4.10.3, which adds several minutes to the first blueprint download of a game version; later downloads reuse the stored answer and only read pages that are new or failed. `/blueprint` then lists "Unlocked by" with each mission's reward type and drop chance, plus faction, minimum standing and systems when the mission is in your local missions download. A page that fails leaves that blueprint's unlocks unknown (retried next download), never empty. You can also ask "which missions unlock the Omnisky III Cannon blueprint?" or "how do I get the ... blueprint?". The data is the Wiki's newest game version, which can lag the live game (4.10.3 while the game was on 5.0), so check in game. Blueprints are also searchable in chat. Requested-only version records are explicitly unverified. The implementation validates response shape and preserves earlier scopes. Provider schema: https://skmtc.dev/starcitizenwiki/apis/star-citizen-wiki-api/docs/api/blueprints/get . The download was checked against the live Wiki in a test environment, not yet in the Windows app; no automated crafting occurs. stored ingredients, crafting duration, dismantle and unlocking relationships where present. Requested-only version records are explicitly unverified. The implementation validates response shape and preserves earlier scopes. Provider schema: https://skmtc.dev/starcitizenwiki/apis/star-citizen-wiki-api/docs/api/blueprints/get . Live response compatibility and acquisition counts still require validation; no automated crafting occurs.


### Crafting material calculations
Use `/craft-plan exact-version | crafted item | batches` to calculate required materials, or add a fourth argument containing an inventory JSON list, for example `[{"name":"Example material","unit":"kg","quantity":4}]`. Each material requires explicit quantities and matching units; untagged, ambiguous, tier-dependent or quality-constrained recipes are withheld rather than guessed. These are user-entered inventory quantities for this calculation, not automatic game inventory. The calculation does not establish recipe unlocks, output count, live availability or actual craftability.


### Independent knowledge refresh schedules
**Asking for a trade run (owner request 2026-12-21).** Ask casually, typed or by voice: "best run from here with 96 SCU", "what's the best trade route from Area18 with 96 SCU and 200k?", "where should I trade from Lorville?", "what should I haul?". Nexus answers from the UEX commodity prices already saved on this PC (automatic knowledge sync saves eight commodities every 30 minutes; `/market-cache name` saves one now) and never goes online for the answer. "Here" is your location from official game telemetry; without telemetry, name the place. With no SCU it uses your ship's cargo hold (from telemetry and the knowledge base); with no budget it uses your aUEC balance, or no limit when that is unknown. It uses price sets saved in the last day and UEX reports up to two days old, from the newest game version in them, ranks buys at your location first, then the same planet or moon, then the same system, and always says how long ago the prices were reported and saved. Spoken answers give the best run and the next best; typed answers list five. Each is a single trip; check prices, stock and legality at the terminal. `/trade-here` and `/trade-loop` give full control. Tested with sample data in the Linux test environment only, not in game or by voice.

**Asking for a figure (owner request 2026-12-23).** Name a ship or item and what you want: "what is the pitch rate of the Gladius?", "how much cargo can the C2 Hercules carry?", "how much protection does the Morozov core give?", "stats on the FR-76". The number comes straight from the saved record, with its game version; no AI model is used. "All stats for the FR-76" lists every saved figure. When several things fit a name, Nexus asks which one. Tested against Wiki 4.10.3 records on Linux, not in game or by voice.

**Trading and hauling, more (owner request 2026-12-26).** All from saved UEX prices; times are estimates from orbit
distances plus five minutes at each end.
- "best run from here with 96 SCU" leaves out illegal goods; "best illegal trade run ..." includes them.
- Crime mode (0.9.60): "I would like to perform crime", "how about we turn evil", "let's do some crimes", "crime time",
  "let's break the law", "let's smuggle something", "activate villain mode" or "I'm feeling criminal", typed or spoken,
  answers with the best run that carries illegal goods (from your location and ship, from telemetry) and the illegal
  contracts in the saved records. The whole sentence has to be the phrase. Without telemetry it says what it is missing;
  name the place and SCU with "best illegal trade run from Area18 with 96 SCU".
- "What is the secret ingredient?" gets the only honest answer (unless banter is off).
- "mixed load from here with 96 SCU", "multi stop trade run from here", "where can I sell 300 SCU of gold".
- "price history of gold" (asks UEX then), "loading plan for 96 SCU" or "loading plan" for your hauling stops.
- "mark Lorville as dangerous: pirates", "show my dangerous places", "unmark Lorville". These are your own notes, not
  live piracy reports.
- Operations > Trading and hauling > **Add hauling contract from screenshot**: screenshot the contract's objective list,
  pick the file, check what was read, then Yes. Not yet tried on a real screenshot from the game.
- Operations > **Report a terminal price to UEX**: needs your own UEX app token and secret key (free account), kept
  encrypted on this PC. It sends one report only when you press Send and agree.

**Asking what something is worth (owner request 2026-12-20).** Ask casually, typed or after the wake word: "can I sell this P4-AR?", "what's a Cutlass Black worth?", "do you know what Quantanium sells for?", "where can I sell Laranite?", "how much does the 5MA Chimalli Core cost?". Nexus answers from your local knowledge base without going online: item and ship prices are the UEX community quotes stored with each Star Citizen Wiki record (newest patch only), and commodity prices come from the market prices that automatic knowledge sync saves (eight commodities every 30 minutes, so a commodity may not have prices yet; `/prices name` looks one up online). It says where the best sell price is, what it costs new and where it is cheapest, or that no shop buys it back. Ships can't be sold for aUEC; Nexus gives the in-game price, rental and pledge price instead. Say "can I sell it?" right after asking about an item and it reuses that item for 5 minutes. Nexus can't see what you're holding, so with no name it asks which item. `/item-value name` and `/item-sell name` do the same as commands. Prices are community reports that can lag the live patch; check the terminal in game. Tested with sample data in the Linux test environment only, not in game.

Automatic synchronization now selects one due target at a time in rotating order while the application is visible and idle. Nothing already saved is downloaded again only because time passed: a category saved for the current game version is skipped, saved game-data details are not fetched again, lore is checked for new entries weekly and saved articles are read again after a month in case they were rewritten, and market prices still refresh because they change all day. To pick up a correction the Wiki made within a game version, use **Acquire initial knowledge / refresh**. Default attempt intervals: market batches 30 minutes; detail batches 15 minutes (Galactapedia details switch to one bulk listing download when more than eight articles are missing); Comm-Link index hourly; versioned ships, items, locations, missions, commodities and blueprints six hours; character and Galactapedia indexes daily. A target failure or rate-limit deferral does not block unrelated targets. Provider-level cooldowns still apply. The global scheduler allows at most one new attempt per minute, and status shows each target's next eligible attempt. These intervals are not guarantees of completion, freshness, or coverage. Market batches rotate up to eight commodities, not the entire catalog each interval.


### Acquisition freshness and Wiki default changes
Diagnostics now separates last attempt from last successful acquisition and its requested version. Failed, deferred, empty-index and partially successful market batches do not reset the last full-success time. A changed Wiki default version makes other version-scoped targets eligible again, without deleting older records. A successful batch does not establish completeness, current game build or currentness of every retained record. The Wiki default is not a verified LIVE release or the player's installed build.


### Advanced profession workflows
Mining, salvage, hauling, trading, bounty, medical, exploration and engineering workflows now include advanced preparation, operating decisions, contingencies and links to existing local advisors. Ask `give me a workflow for mining` or use `/profession-workflow mining`. The original readiness checks remain player-declared. `/guide crafting` covers blueprint and material planning without assuming current feature availability. Generic official references link to the verified RSI Beginner Guides hub where individual article URLs were not confirmed.


### Updating Nexus

From 0.9.25 on, Nexus looks for a new version on its public GitHub page after it opens and every six hours. When there is one, a bar at the top of the window offers it:

- **Update now** downloads the installer, checks it, closes Nexus, installs the new version and opens Nexus again. When Star Citizen is running, Nexus waits after the download until you press **Install now**.
- **Later** hides the bar until the next check. **Skip this version** hides it until there is a newer one, or until you press **Check for a new version**.

The switch and the check button are in Settings > Updates. Nothing about you is sent. Your settings and records are in another folder, which the installer does not touch.

Nexus runs the installer only when its size and SHA-256 are what GitHub reports and when GitHub's build robot uploaded it. That catches a damaged or swapped download. The installer is not signed with a certificate, so this does not protect you if someone takes over the project's GitHub account: keep two-factor sign-in on for that account.

If an update does not finish, Nexus says so the next time it opens. If Nexus does not open at all, download the installer from https://github.com/Aggressivepillow/Nexus/releases and run it; your data is kept. Versions before 0.9.25 can't update themselves, and neither can a copy that was not put in place by the installer.

### Managed gameplay inference budget
Managed gameplay caps requested Ollama CPU threads at four (two when sampled system CPU load is at least 85%). Explicit desktop mode retains the configured thread request. Gameplay generation is capped at 180 tokens for low written verbosity, 350 for medium/default and 650 for high, never above the admitted model profile. Context capacity is preserved for evidence. Speech verbosity remains independent. Managed inference requests immediate model release as before. These are runtime request limits and conservative defaults, not OS-level CPU affinity or measured FPS improvements. Physical GPU placement and supported AMD backend must be verified on the target PC.


### Dedicated GPU allocation assessment
Prepare the dedicated AI adapter in Settings, then run the explicit GPU allocation probe outside gameplay on an idle local Ollama server. The probe compares aggregate dedicated memory before load, after load and after the unload request, and checks reported residency. Results are either consistent with the selected adapter or inconclusive. The conservative heuristic tolerates up to 256 MiB of unrelated adapter change and compares selected memory growth and recovery against reported residency within 25% or 256 MiB, whichever is larger. It never sets the independent verification checkbox, changes device affinity, or proves exclusive placement. Counter lag or other applications may cause an inconclusive result; verify server configuration and placement separately.


### Follow-up microphone safeguard
An explicitly enabled background wake conversation may open one eight-second follow-up capture only after successful system speech completion or neural EndOfMedia. Failed, interrupted, muted or cancelled speech cannot grant follow-up capture. Authorization is checked again at completion and submission. The follow-up opportunity expires after 15 seconds and disarming clears it. This is a software completion signal, not proof of audible playback or speech recognition accuracy; test audio devices locally.


### Personal-only edition (supersedes earlier crew sharing instructions)
Nexus is a single-user companion. Peer identity, LAN send/listen, recurring crew synchronization, encrypted and plaintext crew-board exchange, and remote reporting are removed. Local manually declared crew roles, readiness and objectives remain personal planning records. Existing databases and backups are not erased automatically; old peer records are ignored. Local Ollama and public game-knowledge refreshes remain available. Earlier documentation about peer sharing is historical, not supported functionality.


### Mouse-wheel navigation (0.8.2)
Scrolling over a closed dropdown, numeric input or slider scrolls the surrounding form instead of changing the setting, even when that setting already has focus. Click to select or edit values; opened dropdown lists, diagnostic text, tables and normal page scrolling retain their usual behavior.


## Recently added features (moved from the README)

### Achievements and sounds

Open **Operations → Achievements and sounds** to see progress, preview both effects and adjust their volume. The achievement chime starts enabled and the short kill sound starts muted. Achievement counts and sound settings persist in the local achievements.sqlite3 database. Successful player-reported missions, positive profits on successful contracts and confirmed direct trips count. On first use, up to 1,000 retained mission records are credited silently. Repeated records do not earn duplicate awards.

Kill tracking is opt-in for each session. Enter your exact character handle, choose the current Game.log, and leave Nexus running. The panel can be closed. Tracking starts at the end of the file and counts new timestamped Actor Death records naming you as killer. It ignores self-kills, unrelated deaths and duplicate events. A game build that omits those records cannot provide kill feedback. Select the file again after rotation. A burst of kills in one poll plays one hit sound. The tracker retains event hashes and counts, with no raw log lines, file path or handle saved. Stop in the panel or enable private mode to end tracking.

## Voice training and scheduled checks in co-pilot mode

Since 0.9.13 you no longer have to turn co-pilot mode off for these. Listening pauses while you record a training phrase, add a
vocabulary name or edit corrections and voice profiles, and comes back by itself. Scheduled price, trade, patch and app-update
checks run while Nexus only waits for you to speak. They still wait while you talk, during a fight, while an action needs
confirming, and while the window is hidden.

## Your keys, your devices and your words

These are the smaller settings that came with the new Settings pages. Each one is saved as you change it. They are tested automatically
and in pictures of the window, but not yet by hand on Windows, with a real microphone or beside the game.

- **Talk key and stop key** (Settings > Listening): pick any F key except F12, or a combination with Ctrl or Alt. Plain letters, digits and arrows are
  refused because the game needs them. The talk key can be held, or pressed once to start and once to stop. The stop key makes Nexus stop talking.
- **Microphone sensitivity** (Settings > Listening): Normal is how Nexus worked before. Higher hears a softer voice and more noise, lower ignores more noise.
- **Longest sentence** (Settings > Listening): 5 to 25 seconds, 12 to begin with. Always listening answers after that long even if you are still talking.
- **Also stop talking when I say** (Settings > Listening): your own phrases, for example "zip it". They work only as a whole sentence.
- **Audio devices**: your microphone and speaker with a test for each. Nexus remembers them by name and tells you when one is missing. The microphone test
  records three seconds, says how loud it was and throws the sound away. The Windows voice always uses the Windows default speaker.
- **Star Citizen**: the game folder Nexus found, a button to choose another, the reaction and game log switches, and **Names I should recognise when you
  speak**. Up to 20 names are given to speech recognition as hints. That helps with unusual names and does not guarantee them.
- **A short line when an answer takes a while** (Settings > Alerts): after about four seconds Nexus says something like "One moment." It needs the Kokoro voice.
- **Answer size and speed** (Settings > Local AI): shows how many tokens the model read and wrote, and how fast, under each AI answer.
- **Copy and Clear** appear in the corner of the chat when the mouse is over it, and in its right-click menu. Clear empties the screen, not what Nexus remembers.
- **Hide my callsign, home, folders and ChatGPT account on screen** (Settings > Display): for streaming. It covers the chat, the results box and those settings fields. It does not
  cover other tabs, small status lines or windows that open on their own, Nexus can still say your callsign aloud, and it can't hide anything the game shows.
- **Colours** (Settings > Display): a dark or a light look, or the same as Windows, and six colour themes. Dark grey and lilac stays the default. The change shows at once.
  Warnings keep their colours, and the live displays stay dark like a cockpit screen.
- **What is new**: after an update the chat shows what changed, once. Settings > Updates turns that off or shows it again.

## Reactions

Nexus speaks up when something happens: a contract accepted, finished or failed, an armistice zone, a new jurisdiction, CrimeStat,
a fine, an injury, a hangar that is ready, money coming in or going out, the end of a quantum jump, a ship you board, destroy or
lose. The first sentence always states the fact. If your local AI model is already loaded, Nexus may add one short remark in the
personality you chose. It stays quiet about small things in a fight and leaves about 20 seconds between comments.

- Turn it off with Settings > Star Citizen > **Reactions**, or say "stop commenting" and "start commenting". Danger callouts are separate.
- Contracts, fines, injuries, hangar calls, jurisdictions and destroyed ships come from Star Citizen's `Game.log`, and are only noticed
  while Settings > Star Citizen > **Read the game log live** is on. It is on by default. CIG has not approved it: the license
  agreement bars unauthorized software that "collects information from or through the Game", and any penalty would land on your account.
  Switch it off if you don't want that risk. Nexus finds the file by itself, only reads it, and saves nothing from it except your kill count.
- Without the log, Nexus still comments on armistice zones, CrimeStat, money, arrivals, ships you board, food and water.
- If the game is not found, choose its LIVE folder at the top of that page. The log must be in English.
- Trades are noticed as money leaving or entering your wallet, not by what was bought or sold.

### Ship remarks

When you board a ship, Nexus welcomes you aboard and says one thing about it: what it is for, then a figure (speed, cargo, crew or
shields) or a line quoted from the ship's description, including what it says about its looks. Everything comes from the saved
ship records, so a ship without a record gets no remark. Each ship is spoken about once until you close Nexus.
The greeting and specialty vary. Nexus uses short descriptions or recorded figures when available.

**Countermeasure fire**, **fire countermeasure** and **deploy countermeasure** request the generic launch if the game offers it.
Chaff and noise refer to the same defense. Flares and decoys refer to the other. Named requests require that exact launch.
Choose decoy burst size in the game. A request for a specific count cannot set that control through Nexus.
The 5.0 game checked here exposed no launch or selection action. The official interface cannot select or launch them on that build.

### Optional countermeasure keys

New desktop profiles start with **H** for flare/decoy and **J** for chaff/noise enabled at startup.
Existing profiles keep their saved choices. In **Operations → Game actions → Countermeasure keys**,
clear **Enable countermeasure keys** and save to turn them off now and at startup. You can also change either key
or clear **Keep enabled when Nexus starts** to enable them for the current session only. Match the game bindings.
Keep chat and menus closed. Read [RSI's terms](https://robertsspaceindustries.com/en/tos) before enabling. No publisher approval is implied.

- In hands-free mode say **switch to chaff** or **select decoys**. This changes only Nexus's selection.
  **Switch to countermeasures** returns to the current-selection key. No selection command sends input.
- **Fire countermeasure**, **countermeasure fire** or **deploy countermeasure** uses the selected key.
  **Release noise** and **deploy chaff** use the chaff key. **Deploy a decoy** and **fire flares** use the flare key.
- One literal command sends one key press, with no automatic repeats or timed holds. An in-game binding might itself fire a burst.
  Set the count in the game. No key is sent for **deploy 3 decoys**.
- The foreground game and fresh vehicle telemetry are required. Confirmation set to Always, uncertain or assisted speech,
  held modifiers and a pending game action block the keyboard path. Acknowledgment means Windows accepted input, not that a charge fired.

**Lights on** and **lights off** directly request exterior lighting under the default confirmation setting.
**Turn LAMP on**, **enable night vision** and **night vision on** request light amplification on supported vehicles.
Use **night vision off** to disable it. **Are my lights on?** still asks for status. Uncertain speech cannot send an action.

Say **flight ready** or **flight systems ready** to request Flight Ready. **Close exterior doors**, **close ramp** and **close rear ramp** all use the game's
close-all command. The ship controls which doors and ramps respond. Other doors may also close.
Nexus shows rejected requests and checks fresh readings five seconds after acceptance for engines or power still off
or doors still open. It does not automatically repeat an action. A sent request cannot prove that a ramp moved.

- Turn it off with Settings > Star Citizen > **Ship remarks**. It works with Reactions on or off.
- Boarding is noticed from the game log (the "You have joined channel" message) or, with telemetry, from the pilot seat.
- It stays quiet in a fight: when telemetry reports incoming fire, after a danger callout, and after a kill, injury or lost
  ship in the log. With only the log, Nexus can't see that you are being shot at before one of those happens.

## Radio chatter

Now and then you hear two to four short lines between other ships, the traffic controller or members of your crew. It is all made up,
for atmosphere: nobody is talking to you and none of it is real information. The other ships' names are invented too. Station talk is
only heard while you are landed or in an armistice zone, and crew talk only when you have made at least two crew members.

- Settings > Character > **Radio chatter** has the switch (off by default), how often, how loud, and **Hear an example**.
- Say "radio chatter off", "radio chatter on", "less radio chatter" or "more radio chatter". "Stop talking" ends the exchange you hear.
- It stays quiet in a fight, during warnings, while your gear is down for landing, and for 45 seconds after you or Nexus spoke. A warning
  cuts it off. Between lines the microphone listens again, and the exchange ends when you start to talk.
- It needs the Kokoro voices and game telemetry, because without telemetry Nexus can't tell when you are in a fight.

## Your own phrases

Say or type "when I say going dark, turn off the lights", or add it under Settings > **Commands** > **Your own phrases**. From then on "going dark" means exactly that sentence, with
the same limits and confirmations. Nexus can also say a line back: "when I say show time, answer break a leg". "What are my phrases?" lists them and "forget the phrase going dark" removes one.

- Only the whole phrase counts, so "it's going dark outside" does nothing. It needs two words or more, and can't be something Nexus already understands.
- A phrase stands for one thing. Several ship actions behind one phrase are on hold until CIG says they are allowed. Self-destruct, eject, emergency exit and jettison always have to be said in full.
- The list is in `own_phrases.json` in the data folder, up to 60 phrases. **Clear memory** keeps it, like your other settings.

## Music

"Pause the music", "play music", "next song", "previous song" and "what song is this?" go to the player Windows shows in its own media panel (beside the volume slider), such as Spotify or a
browser. Nexus presses no keys, needs no account and sends nothing to the game or the internet. It can't search for a song or change the music's volume.

## Say again, voice speed and your list

Say or type any of these. Nothing here goes to the game, a model or the network.

- "Say that again", "repeat that" or "what did you say": Nexus repeats the last thing it said, including a warning or
  callout. Radio chatter is not counted. A crew member called by name repeats their own last answer.
- "Speak slower", "speak faster", "speak up", "lower your voice": one step on the speed or volume slider, saved.
- "Add medical pens to my list" (or shopping list, to-do list, checklist), "what's on my list", "tick off medical pens"
  or "tick off number two", "clear my list". The list is kept in `checklist.json` in the data folder, up to 40 items.
  Private mode lets you hear it but not change it.

Unclear speech can ask for a repeat or read the list, never change anything. Not tried with a real microphone or speaker.

## Plans, apps, files and song searches

- "Later I need to sell my ore" or "after this I'm going to refuel" goes on your to-do list. "What am I working on?" reads the contracts
  Nexus saw you accept in the game log (not yet checked against your log) and the list.
- "Open Spotify", "open Discord", "launch the Elite app": apps from the Windows Start menu. "Open my downloads folder". "Find the file
  called keybinds" looks under Desktop, Documents and Downloads and opens its folder; nothing is run, changed or deleted.
- "Play Daft Punk on Spotify" (or TIDAL) opens that app's search; you press play. Pause and skip work as before.

## Your own sounds

Settings > Voice > **Your own sounds**: pick something that happens, then **Choose a sound** (WAV, MP3, OGG, FLAC or M4A, up to 20 MB). Nexus keeps
its own copy in its data folder, so you can move or delete the original.

- Up to 10 seconds are played, one sound at a time; a more important event cuts off a less important one. Nexus does not listen while a
  sound plays, and a sound waits up to 3 seconds for you to finish talking. It gets quieter while Nexus speaks.
- Events marked "game log" need Operations > **Read the game log live**. The rest come from game telemetry.
- Your own sound for "You destroyed a ship" replaces the kill sound under Achievements and sounds.

## Combat coach

Since 0.9.12 Nexus gives short dogfighting tips while telemetry is connected, for pilots who are still learning. It is on by
default. Turn it off with Operations > **Combat coach**, or say "combat coach off" and "combat coach on". It is separate from
**Combat watch**, which calls out danger: either works without the other, and danger callouts always go first.

- **During a fight**, it picks a tip from your own ship. Tips that can save the ship come first and may follow another tip after 8
  seconds: being shot at in NAV (shields, weapons and flares are off there), shields switched off, a missile warning (flare, or
  chaff when the flares are gone), and shields at 25 percent or less. Other tips are at least 20 seconds apart: weapons switched
  off, nearly standing still, decoupled, boost running dry.
- **When nothing is hitting you**, it suggests a basic, at most two in one fight: match their vector, strafe, aim at the pip, avoid
  jousting, get closer. A term is explained the first time, then you get a short reminder, and reminders become rarer.
- **After a fight, or after you die in one**, one line about what to do differently: leave sooner, use flares, don't switch to NAV
  under fire, keep moving. After a clean fight it may say so, at most once every 10 minutes.
- **"What does that mean?"** or "how do I do that?" within 45 seconds of a tip explains that tip.
- **When you ask**: "how do I match their vector?", "how do I aim?", "how do I fight two ships?", "someone's on my tail, what do I
  do?", "how do I dodge missiles?", "give me combat tips", or `/dogfight` with vector, jousting, strafe, decoupled, range, boost,
  missiles, power, shields, escape, esp, nav, aim, many or chased. Keys it names are the usual ones; yours may differ.

The game's telemetry has no enemies, so the coach cannot tell you where a target is or how it moves. The advice follows CIG's
Master Modes guide, its SDK 5.0.4 notes and community guides for Alpha 4.6 to 4.10 (listed in `combat_coach.py`). It has only been
tested with made-up telemetry, not in a real fight.

### How to fight one ship

Ask "how do I fight a Gladius?", "what's the weakness of the Constellation?", "can my Sabre beat a Cutlass Black?", "I'm fighting
a Mantis, what do I do?" or "how do I escape a Buccaneer?", by voice or typed, or use `/dogfight Gladius`. No AI model is needed.

- Nexus compares the two saved ship records: combat speed, turn rate, shields and hull, guns, turrets, missiles, EMP and gear
  that blocks quantum jumps. It says whether to take the fight, where to be, what to watch for and how to leave.
- Your side is the ship you name ("in my Gladius"), else the one you're flying while telemetry is connected, else the one saved
  with `/profile-set ship | Gladius`. Otherwise it compares with an ordinary single-seat fighter and says so.
- It uses what your own ship can do against that enemy: EMP, missiles, blocking their jump, and turrets if someone sits in them.
- When you're flying it, your ship's state counts too: damage lowers the odds, and Nexus first tells you about a weak hull or
  shields, weapons or shields that are switched off, or being in NAV.
- Asked aloud in the middle of a fight ("I'm fighting a Mantis, what do I do?"), the answer is a few short sentences without the
  comparison: what to do now, and when to leave. Typed, you get the full answer.
- "Cutlass" alone means the Cutlass Black, and Nexus says which version it used.

The numbers are for factory equipment, so another pilot's ship can differ. The odds are a rough guide from guns, shields and hull.
Nexus cannot see enemy ships, and none of this has been tested in a real fight.

### Pull-up and proximity warnings

Since 0.9.10 these run whenever telemetry is connected and Settings > Alerts > **Speak advisory alerts** is on; no window has to be open.

- **"Pull up! Pull up!"** near a planet or moon, when you dive at the ground or the ground rises under you and about four seconds are
  left (2.5 with the gear down at landing speed). It cuts into Nexus's own speech and repeats every four seconds while it lasts.
- **"Collision warning!"**, or **"Proximity warning"** below 30 m/s such as in a hangar, when the ship's own proximity light turns on.

Star Citizen's telemetry has no distance or direction to walls, ships or asteroids, so that light is the only signal. When it turns
on, and whether these limits feel right, has not been tested in flight.

### Flight warnings and incident review

Open **Operations → Flight warnings and incident review**. Test Geiger ticks without a game connection. If official game telemetry is connected (see [Official game telemetry and actions](OFFICIAL-TELEMETRY.md)), click **Use official game telemetry**: no token is needed. Otherwise, for actual readings, run the [SC Telemetry Deck web app](https://github.com/Sokren/sc-telemetry-deck) on the same PC with its game feed working. Use an external **Read** token with character, ship and raw telemetry permissions. Paste it only into the masked field. The app uses GET on the fixed loopback web API, keeps the token in memory for this session and disconnects on close or private mode. Never enter an admin token or game password.

- Enable speech in the panel for spoken callouts. Voice capture, wake listening or busy speech may suppress audio. Text remains available. No overlay.
- Radar altitude is assumed to be meters. Terrain closure includes changing ground elevation. Descending callouts cross 500, 200, 100, 50, 30, 20, 10 and 5 m. Below 100 m, check gear unless deployment is confirmed. Sink warning starts at 8 m/s below 150 m. Pull up takes priority at 5 m/s or more with at most three seconds of clearance. These are experimental game cues. Verify instrument units in your build.
- Positive ambient radiation triggers a relative click rate. Absent data means unknown. No real-world dose conversion.
- Enter the exact character handle and select a Game.log or crash log. Review covers the last 8 MiB and displays up to 40 structured markers. A registration marker is historical. Client failures and character deaths are separate. Closing the panel clears the report. No automatic monitoring, log uploads or new files containing personal history.


### Local AI configuration

In **Settings → Local AI**, use **Refresh installed models** to read the local Ollama inventory (no download or inference). Select a listed model or type its exact identifier, then save. Manual selection does not override managed gameplay/desktop model admission. Cloud-labelled model names are excluded; disable Ollama cloud features separately because an installed name alone cannot attest the server configuration.

The context and reply-token ceilings default to the selected performance profile. A smaller ceiling and temperature (0–100%, default 20% / 0.20) can be saved for typed and voice conversations. These settings cannot increase an admitted context/output budget or override knowledge-only and resource guard modes. Smaller contexts can omit optional evidence, and an overly small reply cap can truncate responses. Synthetic diagnostics and structured drafts keep their standard test/task budgets. No GPU placement is inferred from these values.

### Installed-model fit recommendations

In **Settings → Local AI**, select **Review installed model fit** to compare the current installed model sizes, effective context caps, and estimated RAM and selected GPU headroom after reservations. Results open in Diagnostics and use the unsaved draft settings. Managed gameplay and desktop recommendations use the same admission rules as the runtime, including pressure and the selected profile maximum. Existing resident models prevent a fresh recommendation until released. Custom installed models can be estimated for manual use but are not added to the managed allowlist.

The estimate is a file-size heuristic: at least the previous tier floor and a 2 GiB margin, increasing to 3–4 GiB at 12K–16K context. Actual allocation depends on model architecture, KV cache, quantization and server settings. The report does not measure allocation, pool GPU memory, load or download a model, or save preferences. Memory fit does not establish model speed or answer quality.

### AI latency and guarded benchmarking

In **Diagnostics**, **Track final AI request timings** is on unless you turn it off (your choice is remembered). It collects up to 120 in-memory observations of typed and voice model requests. **Show session AI latency summary** displays median request and preparation-to-model-completion times, model load, prompt evaluation, generation and generated tokens per second where the local server reports them. Failed attempts are counted separately, and missing metrics remain unknown. Private mode, disabling tracking, clearing the history or exiting invalidates in-flight observations; no request or response text, timestamp, database record or automatic upload is added.

Use **Compare the speed of my models** from the Dashboard outside gameplay, with Ollama cloud disabled and no other inference clients. The benchmark uses the draft desktop resource reservations, profile maximum, context and output ceilings, and checks headroom and residency before each synthetic request. It requests release after each request and stops if idle cannot be confirmed. The fastest observed candidate must pass all four small synthetic exact-format checks; this is not a general accuracy, FPS or speed prediction. No automatic settings change or model download occurs. Measure on the actual PC before changing runtime limits.

### Hardware selection and resource visibility

In **Settings → Hardware**, refresh the Windows hardware readings to list each dedicated-memory adapter by name and DXGI LUID, with reported dedicated VRAM usage, physical capacity, estimated free memory, and busiest engine. Select the intended AI adapter deliberately; this updates the draft LUID and detected capacity but leaves memory reservations intact. Selection is not a change to Ollama device affinity. Verify local-only server configuration and device placement independently, recheck after reboot, then save.

For dual-GPU gameplay, the hardware budget displays the draft RAM and selected-GPU headroom after configured reservations. The managed gameplay ceiling never exceeds Balanced or four CPU threads (two under CPU pressure), and actual admission may be lower or offline. Manual workload does not enforce managed limits. The optional session-only 30-second resource monitor updates the same cards when idle; no counters are invented, and a failed sample or missing reading is marked unavailable. GPU metering is system-wide, not proof of model placement or per-process usage. Use the explicit allocation probe outside gameplay to gather evidence before marking placement verified.

## Session log and earnings

While official game telemetry is connected, Nexus keeps a log of each play session: time played, aUEC earned and spent, net change, and contracts finished. It needs no setup beyond connecting telemetry.

- **When a session ends:** when the game stops sending frames for 2 minutes (you closed the game or logged off), when you stop monitoring, when you close Nexus, or when you type `/session-end`. Nexus then prints the summary, saves it, and speaks a one-sentence recap if spoken alerts are on, for example "Session recap. You played 1 hour 45 minutes, earned 120,000 and spent 20,000 aUEC, net plus 100,000. 2 contracts finished."
- **Commands:** `/session` (the session so far), `/session-night` (tonight), `/session-week` (last 7 nights), `/session-log` (last 10 saved sessions and totals), `/session-end` (end and save now), `/session-log-clear` (delete the saved log; the session in progress continues). These are about game sessions; `/session-new` and `/session-summary` are still about AI conversations.
- **How it is counted:** earned and spent are the rises and drops in the wallet balance the game reports, so trade sales, payouts, purchases, repairs and fines all count. Time played is time with telemetry frames arriving; gaps over 30 seconds (loading, reconnecting) are left out. A balance of 0 is ignored, because the game also sends 0 before your wallet is known.
- **Contracts:** the game only reports the contract you track. A contract counts as finished when all its objectives were shown complete, or when tracking it stopped and your balance rose within 60 seconds (that rise is shown as its payout). Contracts you never tracked are not seen, and an unrelated sale within a minute of switching tracked contracts can be counted as a payout.
- **Tell Nexus what you finished.** The game only reports the contract you track, so say "I just finished the bounty contract for 25k" or "I turned in the salvage job" (typed or spoken). Nexus logs it in the current session (starting one if telemetry isn't connected) as your word: it is listed separately and never added to the wallet totals. Private mode does not log it.
- **Nightly summary.** A night runs from 6 AM to 6 AM, so play after midnight counts to the evening it started. `/session-night` shows tonight so far (every saved session plus the one in progress), `/session-week` the last 7 nights. Ask by voice: "nightly summary", "how much have I made tonight?", "how long have I been playing?", "how many contracts have I finished tonight?". Saying "good night" speaks the whole night (time, earnings, contracts) after the conversation recap and shows the typed summary. The next time Nexus opens, it shows last night's summary once if you didn't get it at "good night".
- **Privacy:** the log is saved only on this PC as `session_log.json` in the Nexus data folder (last 200 sessions; no handle, location or ship). Nothing is saved in private mode.

Tested with unit tests and synthetic telemetry only, not yet in the live game.

## Money log

Shop and cargo terminal trades are read from the game log when it is on. With telemetry connected the wallet confirms them; without it they
are kept as "likely" and left out of the wallet totals. The log wording comes from public tools and has not been seen in your log yet.

The session log keeps totals. The money log keeps every single wallet change, and what it was for when that is known.

What Nexus can see:

- **Each change of your wallet**, to the aUEC, with the time and place, while telemetry is connected.
- **Contract payments**, when the contract you track shows all objectives done, or the live log reports one complete. If the
  tracked contract only disappeared before the money came, the entry says "likely".
- **Fines**, when the live log names the amount and exactly that amount leaves your wallet.

What it cannot see: what you bought or sold, how much of it, in which shop, or who paid you. Those changes are listed as unexplained
until you say what they were. Changes while telemetry is off are missed.

- **Tell Nexus:** "I sold 96 SCU of Agricium for 250k", "I bought a P4-AR for 5k", "I paid 5k for repairs", "I got paid 30k for the escort".
  Right after a change, "that was for a P4-AR" is enough. If your wallet moved by about that much (within 3%) in the last 10 minutes, Nexus uses
  the wallet's exact figure. If not, it keeps your word in a separate total that is never mixed with the wallet figures.
- **Ask:** "what did I spend money on this week?", "how much did I make from Agricium?", "what did I sell yesterday?", "what was my last sale?", or
  `/money`, `/money today`, `/money month`, `/money all`. Without a period you get the last 7 days. Days run from 6 AM to 6 AM.
- **Change or delete:** **Settings > Memory > Money log**. Double-click a reason to change it. "Take that out of my money log" undoes your last words.
- **Speech:** uncertain recognition logs nothing. If the item is not in the records and no wallet change fits, Nexus asks first.
- **Privacy:** one readable file on this PC, `money_log.json` in the data folder, not encrypted or uploaded. It includes place names.
  Private mode logs nothing. It holds 3,000 entries; older ones are folded into totals. **Clear memory** does not delete it; the Money log window does.

Tested with synthetic telemetry and typed or simulated spoken text only, not yet in the live game. The wording of the log's "contract complete" and fine
messages has not been seen in a real log yet.

## Finding controls on a second monitor

Use the section picker at the top of Operations or type a word like **seat**, **fuel** or **sticks**.
Search shows whole sections so related controls stay together. Clear the search to show everything.
For seat changes, press **Show seat and gameplay events** to enable tracking before leaving the seat.
The last two seat changes appear in **Seat and gameplay events**. Press Review again for the full Command deck report.

The main pages are in the menu down the left side of the window. In the chat your own words are on lilac cards, Nexus answers on grey ones and the
traffic controller on green ones; plain lines are notes from the program.

**Settings** has a menu on the left: Character, Voice, Listening, Alerts, Memory, Local AI, Hardware, Display, Commands, Advanced and Updates. Type
in **Find a setting** to search every page at once; it matches titles, labels, switches and buttons. In a narrow window the menu shows icons only and
the search box is hidden. The readout tiles show on the Command deck and in glance view; on the other pages the banner stays. On a wide window the cards on Settings, Operations, Planner, Dashboards and Voice Training stand in two columns. **Save settings** saves all pages.

Under **Settings > Display > Interface text size**, choose 13 to 22 pixels and press **Save settings**.
Normal-view telemetry tiles grow with window width. New profiles start at 19 pixels. Existing profiles keep their saved size.

## Asking for a starter or cargo ship

Ask **what is a good starter ship for cargo**, **what is the best cargo ship** or **best starter ship for mining**.
Nexus ranks the ship records saved on this PC and lists up to four, with cargo when you asked about it and the reported
in-game price (or the real-money price when there is none). A short question is answered straight from the records; a
longer one with more wishes goes to your AI model with those records as numbered sources. Only flight-ready ships with a
quantum drive count. A starter is a ship the Wiki labels Starter, or one with a pledge price up to $65.

Prices and stats come from community records and can lag the live patch. Tested with real Wiki records, not in the game.

## Glance view by voice and refuel stops

Say or type **glance view**, **normal view**, **make the tiles bigger** or **make the tiles smaller**. With co-pilot mode
on this works while the game has focus. It only changes the Nexus window.

Ask **where can I refuel?**, **refuel stations in Pyro** or **where can I refuel near Lorville**. Without a place, Nexus uses
your location from game telemetry. It lists stations whose saved Wiki record mentions refueling, first around the same
planet, then in the same system. The records have no distances, and other places may refuel ships too, so check the
starmap. Tested with real Wiki records, not yet in the game.

For a trip, ask **where can I refuel between Hurston and microTech** or **any gas stations on the way to Area18**. Nexus
names stops around both ends, and the jump gateway station when the trip crosses systems. `/route Lorville | Orison`
lists the same stops. When fuel is low, Nexus's own heads-up now names stops near you.

## One plan for contracts, trade runs and refuel stops

Ask **plan my next two hours**, **plan my evening** or **plan a cargo run with refuel stops**, typed or by voice. The plan
starts where telemetry says you are and uses your ship's cargo space, balance and quantum fuel. It picks trade runs from the
saved UEX prices, adds a refuel stop only when you would drop under the 20% reserve, and fills the rest of the time with the
contract that paid you best per hour before. "Plan my evening" plans two hours. Nexus does not know where a past contract
was, so contracts come after the trade runs and use the time you usually track for them.

To plan contracts you have open, give their places and pay:

```
/run-plan 120 | Lorville | 96 | 200000 | 72 | Boxes @ Lorville > Area18, 45000, 10, 16; Bounty @ Everus Harbor, 30000, 20
```

The fields are minutes, start, cargo SCU, budget, quantum fuel, and up to four contracts separated by `;` (or `none`). A
contract is `Name @ Place, pay, work minutes`, or `Name @ Pickup > Dropoff, pay, work minutes, SCU` with an optional deadline
in minutes from now. Pay is what you keep after entry costs. Two optional last fields set fuel and minutes per jump.

- Your `/fuel-edge-set` legs and `/leg-set` times come first, then learned trips and ship estimates. Anything else is
  counted in jumps from location names (10% fuel and 8 minutes each unless you say otherwise) and marked as guessed.
- Fuel is in percent and saved legs are read the same way. If you save legs in another unit, give fuel and tank size in that
  unit, for example `127/200`. The spoken plan always reads saved legs as percent.
- Contracts and trade cargo share the hold. One trade cargo is carried at a time and contract pay is not spent on cargo.
- Loading takes 5 minutes per stop and refueling 5 minutes unless you saved a time with `/refuel-set`. Fuel and repair costs
  and the trip back are not included. Not tested in the live game; check prices, stock and fuel before you go.

## Missions or trade: what pays you best

Ask **should I run missions or trade?**, **what pays best for the next hour?** or **which contract pays the most**, typed
or by voice. Nexus compares:

- **Your contracts:** the ones you finished with game telemetry connected. It uses the pay it saw within a minute of
  finishing and the time the contract was your tracked contract. Time is recorded from 0.9.5 on, so older entries have pay only.
- **The best trade run from here:** saved UEX prices, your ship's cargo space and your balance. It gets an hourly rate only
  when Nexus knows the travel time: from `/leg-set` or from at least three timed direct trips. Otherwise Nexus tells you how
  quickly you'd have to finish the run to beat your best contract.
- **Your activity records** (`/activity-record`), if you keep them.

It also says when to refuel first. These are your past results, not a forecast. Nexus cannot see which contracts are on
offer, and time spent before you tracked a contract is not counted. Not yet tested in a live game.

## Best fighter, fastest ship and other rankings

Ask **what's the best fighter?**, **best solo light fighter**, **fastest ship**, **ship with the most shields** or **longest
quantum range**. Nexus ranks the ship records saved on this PC and always says which number it ranked by. No AI model is needed:

- Fighters: the pilot's sustained weapon damage times hull plus shield health, with the default loadout. Missiles, turrets,
  handling and price are not in the ranking.
- Mining: ore capacity. Salvage and hauling: cargo. Exploration: quantum range. Racing: SCM speed. Medical: best bed tier.
  Interception and data running: top speed.

One number never settles "best", so the answer lists several ships with their figures. When the best one needs a crew,
it also names the best one to fly alone. Tested with the live Wiki records,
not in the game.

## Clinics, refineries and other station services

Ask **nearest clinic**, **where can I refine ore?**, **refineries in Stanton**, or **where can I restock missiles?** Without a place, Nexus uses your location from game telemetry. It lists
stations whose saved Wiki description names the service, nearest planet first, because the records have no distances.
Cities such as Area18 have no service list in those records.

**Nearest repair station**, **where can I get my ship repaired?** or **distance to repair stations around me** (0.9.9) names
the likely nearest stops the same way. The records say where ships can refuel, not where they can be repaired, and the answer
says so. Star Citizen's telemetry gives your planet and place by name but no coordinates, so exact distances are not available.

## Shops

Ask **where can I buy armor?**, **who sells ship weapons in Pyro?**, **cheapest heavy armor** or **what can I buy at Area18?**
Nexus counts the items each shop is reported to sell and names the shop with the widest choice, others per system, and the
price range. The shops come from the UEX community price reports inside the downloaded item records, so a shop nobody reported
is missing, and the reply gives the patch and date of the reports. Nexus does not know which shop is closest to you: name a
place or system instead. Tested on real Alpha 4.10.3 records, not at the shops themselves.

## Places, mining spots, ships by budget and armor

These are answered from the downloaded records without the AI model:

- **What planets are in Stanton?**, **what moons does Hurston have?**, **what stations are in Pyro?**
- **Where can I mine Quantanium?**, **where can I find Hadanite?**, **what can I mine on Daymar?** The lists cover planets and
  moons, not asteroid fields. **What is the most valuable ore?** needs saved commodity prices.
- **Where is Cubby Blast?** names the places that shop is reported at. Nexus has no distances between places and says so.
- **What does Drake make?**, **what ship can I buy with 2 million aUEC?**, **most expensive ship**, **smallest ship with a bed**.
- **What's the best armor?**, **what's the damage of the P4-AR?**, **how much is a size 3 shield?**

Tested on real Alpha 4.10.3 records, not in play on 5.0.

## Organizations

Ask **how do I join an org?**, **how do I make an org?**, **how many orgs can I join?** or **what are guild halls?** The answers
are short summaries of RSI's help page, the Star Citizen Wiki and a community guide, read on 22 December 2026. Nexus has no list
of player orgs and cannot see yours. **What gangs are in Pyro?** and **what factions are there?** list the groups named in the
downloaded Galactapedia, which does not cover every group. The names of your own saved orgs stay under `/orgs`.

## Insurance claims

Ask **how long is the claim on my Cutlass Black?** or **what does it cost to claim a Carrack?** Nexus gives the claim
time from the ship record. Since Alpha 4.8 you can no longer pay to shorten a claim: the factory loadout is free and takes the
full time, and getting your insured loadout back costs aUEC with a shorter wait. Nexus does not know that price, so it does not
quote one (0.9.5 still quoted the old fee). The game's own terminal decides.

## Day and night

Ask **is it night at Lorville?**, **what's the local time at Area18?**, **when is sunrise at New Babbage?** or **how long is a day
on Daymar?** With telemetry connected, **is it night here?** works too.

The first time, Nexus says it doesn't know yet. When you next see the sun touch the horizon, say **the sun is setting at Lorville**
(or **rising**). From then on it works out day and night for every place it knows on the same planet or moon. Each planet and moon
needs its own sighting. This is because updates move the sun, and no openly licensed source says where it stands now. If you
report another sunrise or sunset later, Nexus tells you how far off it was and uses the new one.

Answers are good to about 5 minutes if you report the moment well; mountains and buildings near you hide the sun earlier. After 14
days Nexus warns that the sighting is old. It covers 16 planets and moons in Stanton. Pyro, Nyx and space stations are not
covered. Sightings are kept in `sun_sightings.json` on your PC, and private mode saves none. `/local-time Lorville` gives the same answer.

## Contracts by activity

Ask **what racing contracts are there?**, **any medical missions in Stanton?** or **what missions are there for boarding?**
Activities: racing, medical, data, boarding, refueling, repair, courier, ground combat, bounty, salvage, mining, hauling and
investigation. Nexus shows the recorded pay, typical time, systems and standing. Many records have no pay, and they don't say
what a contract terminal offers right now.

## Stealth and signatures

Ask **how do I stay hidden?**, **how stealthy is the Sabre Raven?**, **how do I lower my EM signature?** or **what is infrared
signature?** Nexus explains the three signatures (infrared is heat, electromagnetic is noise from powered systems, cross-section is
how big you look), says which part of the ship is loudest, and what to do. With telemetry connected it uses the ship you are in and
mentions weapons, shields or radar that are switched on.

Numbers come from the saved Wiki ship record: factory loadout, everything powered. Telemetry has no signature or detection
values, so compare with your HUD. Nexus gives no detection distance. Asking changes nothing on the ship.

## FPS weapons

Ask **best sniper rifle**, **what SMG should I use?** or **best FPS weapon**. Snipers, crossbows and launchers are ranked by
damage per shot, the rest by damage per second. Recoil, spread and armor are not in the ranking.

Ask **what does the P4-AR do against heavy armor?** for its damage per shot and per second after what light, medium or heavy
armor takes off. Every gun loses the same share to a given armor weight (stun aside), so armor does not change which gun is
best. Head and limb hits are not in the records, so Nexus does not count shots to kill.

## Event calendar

Ask **what events are coming up?**, **when is Invictus?**, **is IAE on?** or **are there Luminalia contracts?** Nexus lists the
yearly events with their usual dates, taken from past years. CIG announces the real dates each time. When it does, save them:

    /event-set Invictus Launch Week | 2027-05-14 | 2027-05-28 | free-fly
    /events
    /event-remove Invictus Launch Week

At launch Nexus names an event once when it is on or a week away. XenoThreat, Jumptown, Nine Tails Lockdown and Siege of Orison
have no season, so Nexus says it cannot tell whether they are on. It lists contracts that carry an event's name in the saved
records, which is not proof that they are offered now.

## Trading with other players

Say or type **I sold a P4-AR to a player for 12k** and Nexus saves the deal and shows how to undo it. Speech it is unsure about,
and private mode, save nothing. You can also type it:

    /deal-add sold | P4-AR | 1 | 12000 | Bob
    /deals P4-AR
    /deal-remove 3

- **What do players charge for a P4-AR?** answers from your own deals, saved shop prices and UEX averages you fetched before.
- `/player-price P4-AR` asks UEX once over the internet for its player marketplace averages and keeps the answer. Nothing asks UEX
  for this in the background.
- **How do I send 5 million to a friend?** or `/transfer-plan 5m` splits a payment. The limits (about 1 million aUEC per transfer
  and 20 million a day) come from player reports for 4.8.1, not from CIG, and may change.

The game has no player shops or auction house yet, and Nexus cannot trade or send money for you. `/player-price` was tested with
sample answers built from UEX's documentation, not with the live service.

## Org operations

    /op-add Mining night | 2026-12-27 8:00 PM | pilot 2, gunner 3, medic 1
    /op-join 1 | Bob | gunner
    /op-join 1 | Ana | medic
    /op-came 1 | Bob, Ana
    /op-share 1 | Ana | 2
    /op-split 1 | 900000 | 50000

`/ops` lists operations and `/op 1` prints a sheet you can paste into Discord. Ask **when is our next op?** or **who's coming to
the op?** Nexus says a reminder 30 minutes before if it is open. `/op-split` shares income minus costs by shares and says how many
transfers each payment needs. The records stay on this PC; Nexus does not read your org's roster or message anyone.

## Base projects

Ask **can I build a base yet?** Base building is not in the game as of December 21, 2026 (Alpha 5.0), and CIG has published no
build costs. Nexus can still track materials for a base, or any big build, with amounts you enter:

    /base-add My outpost | Hurston
    /base-need My outpost | Steel | 200
    /base-blueprint My outpost | item name | 5
    /base-stock My outpost | Steel | +50
    /base My outpost | 96

`/base-blueprint` adds the ingredients of a real crafting blueprint. `/base` shows what is left, trips for your cargo space and the
cost from saved UEX prices. Ask **what do I still need for my outpost?** at any time.

## What the knowledge download now includes (0.9.5)

- Salvage heads, ship modules, life support units, ground vehicle missile launchers and removable chips. The Wiki lists them
  outside its item groups, so earlier versions never had them and `/salvage` found nothing.
- What is mounted inside turrets, missile racks and tool arms. The Wiki's ship list leaves this out, so **My tool fits** stayed
  empty for ships such as the Vulture and Prospector and `/loadout` listed no turret guns. Nexus now reads each ship's own page: about 300 pages, a few minutes in the
  background, once per game version.

Existing installs fetch both the first time 0.9.5 opens.

## Nexus stays in memory

Settings > Hardware > **Keep Nexus and my knowledge in memory** (on by default). Soon after it opens, Nexus loads its records from the
disk into memory once, and answers from there. It also asks Windows not to move Nexus itself (the records, speech recognition and voice)
out to the disk when a game wants more memory. The line under the switch says what it is doing.

- It took about 450 MB with the 4.10.3 records. Nothing is loaded with less than 4 GB free, and it lets go of both when less than 2 GB is left.
- The file on your disk stays the real copy. Nothing is saved only in memory, so a crash loses nothing.
- An update of the records during play is in the next answer.
- In a cloud Linux test with the real 4.10.3 records, looking up 166 questions took 12 ms instead of 133 ms at the median. That is the
  lookup only: hearing you, the AI model and the voice take as long as before. Not measured on Windows or beside the game.

## When memory runs low

With the optional RAM/CPU protection on, Nexus used to switch to a smaller AI context when memory was short, which made
Ollama reload the model (about 10 seconds). While the model is loaded it now only shortens the answer. A model that isn't
loaded still starts with the smaller settings, and below 2 GB of free memory Nexus still answers from saved knowledge only.
Tested with a stand-in for Ollama.

## If a file is damaged or something goes wrong

- **Damaged files:** if a settings, bindings, mining job, reminder, reputation, session log, tool fit, MFD layout or play-test
  file can't be understood, Nexus keeps a copy beside it named `<file>.damaged-<time>` (the newest five) before saving a new
  one. If another program has the file locked, Nexus says so and saves nothing.
- **Reminders:** if a reminder can't be saved, it still runs until you close Nexus, and the reply tells you so.
- **One copy at a time:** opening Nexus twice shows "Nexus is already running", because two copies would both answer you and
  could send a ship action twice.
- **Errors:** a start-up failure shows a message instead of nothing. Unexpected errors while running appear in the Command
  deck by type only, with no file paths or personal details.
- **Telemetry:** one unreadable message no longer ends the connection, and Nexus tells you if the connection stops on its own.
- **Database not encrypted:** the self-test shows `"app_database_encrypted": false`. That is expected. Your Nexus data is
  protected by your Windows account; turn on BitLocker or device encryption to protect it if the PC is stolen. Only the
  telemetry passphrase is encrypted by Nexus itself.

## Executive hangar, server status and timers

- **"Is the executive hangar open?"** says open or closed, how long until it changes and how many of the five lights should
  be green. The start time comes from the community tracker [Exec-Hangar](https://github.com/ArkanisCorporation/Exec-Hangar),
  asked at most every six hours and only when you ask. If it is wrong on your server, say **"the executive hangar just
  opened"** (or closed) and Nexus counts from that.
- **"Start a keycard timer"** (15 minutes), **"start a compboard timer"** or **"start a red keycard timer"** (30 minutes)
  sets a reminder. The times are the tracker's figures.
- **"Are the servers up?"** reads RSI's status page.
- **"What server am I on?"** reads the shard of the last server you joined from the game log.

## Backing up your controls and settings

Say **"back up my controls"**, or press **Operations > Back up game settings**. Nexus copies your
keybinds (active and exported), game settings, saved characters and `user.cfg` into a dated folder in its own data folder.
To put one back, close Star Citizen and press **Operations > Restore game settings…**. The files there now are backed
up first. Do this before a big patch or a reinstall. Restoring has not been tried with a real install yet.

## Online voices and other small things (0.9.56)

**Online voices** (Settings > Voice) use your own accounts. Everything is off until you paste a key, and a key is stored
encrypted for your Windows user.

- **Google Gemini hearing:** create a free key at https://aistudio.google.com/apikey, paste it, then choose Google Gemini
  under "Turn speech into text with". Google may use free-tier recordings to improve its products.
- **OpenAI hearing:** needs a paid API key; ChatGPT Plus is billed separately.
- **ElevenLabs talking:** paste your key, press "Load my ElevenLabs voices", pick one under "Ship computer speaks with"
  and save. Natural voice (Kokoro) must be on. What Nexus says aloud is sent to ElevenLabs.

Only a recording made while you hold Talk, or a sentence in which your PC already heard "Nexus" or a crew member, is sent.
With the recording goes the short list of words your PC is told to expect (game names and your own words), so names come
through better. Warnings stay on your PC. Private mode sends nothing. If a service fails, Nexus uses your PC. None of the three has been
tried against the real service yet.

**Also new:** "what time is it", "what's today's date", a soft
thinking sound (switch), and "Draw a face" for crew members with your OpenAI key (paid per picture). When the AI model
picks the same control for the same words three times, Nexus remembers them; say "forget the learned commands" to clear it.

## Ship fitting and star map

**Loadout → Ship fitting** opens locally. Pick a ship, filter the groups or choose Changed only.
Click an attachment ring on a supported Arrow or Gladius to focus its component. **Undo** reverses a change
for that ship during the session. Changes use the existing saved loadouts unless private mode is on.
The Planner and named builds under 3D view keep their own separate choices. The shopping list flags missing prices.

**3D view** and the HUD use exact local models when possible. The label *schematic* means the exterior dimensions
come from records and the shape is an original approximation. It cannot locate actual equipment or damage.
The flat outline remains available when the record or graphics support is missing.

**Loadout → Star map** or **HUD → Map → Star map** offers Stanton, Pyro and Nyx.
Type a name into either selector or right-click the origin and click the destination. Drag to pan. Scroll to zoom.
Changing systems resets both endpoints. The dashed line measures direct distance within the selected system.
It does not account for obstacles, fuel or quantum routes. Locations are reference points and may change by patch.
The separate Stanton markers tab retains your existing saved markers and manual position workflow.

**Erkul Live** opens offline. Press **Load Erkul** to visit the official site. Erkul and its service providers
receive normal browser requests. This temporary session lasts until you click **Close site** or quit Nexus.
Switching tabs leaves it open. The site and native editor have separate loadouts. Use **Open in browser** for
sign-in, downloads or external links. Nexus does not import the site data or upload your native build.
