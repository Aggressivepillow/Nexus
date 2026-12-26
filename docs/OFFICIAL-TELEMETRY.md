# Official game telemetry and confirmed game actions

Nexus can connect to CIG's official Star Citizen 5.0 telemetry API
([CIG documentation](https://developers.robertsspaceindustries.com/sc/sdk/5.0.0/telemetry/)). The client is written
for the SDK 5.0.4 schema. Nexus is an unofficial fan project, and CIG/RSI have not endorsed or reviewed it.

## What it does

| Part | Behaviour |
|---|---|
| Transport | gRPC (plaintext HTTP/2, the only kind CIG offers) to the fixed address `127.0.0.1:2942`. No proxy, no other host. |
| Auth | `authorization: Bearer <passphrase>` on each call. The passphrase is pasted into a password field (asked once at launch when none is stored), saved encrypted with Windows DPAPI for your account, never logged, and forgotten when the game rejects it; Nexus then asks for the current one (Cancel stops). |
| Stream | `TelemetryStream` frames (about 20 a second). Repeated frames are dropped. If the sequence stalls for 3 s, the state is marked frozen. Advisors get at most 4 frames a second. The connection retries with backoff (1 s to 15 s) while the game is unreachable. A rejected passphrase stops it, and Nexus asks for the new one. |
| Alerts | The existing session trackers, now selectable before you connect: shield/hull change, low fuel, engineering warning panel (power, weapons, thrusters, shields, cooling, quantum, radar, proximity, **incoming hit**, **incoming missile**), atmosphere/survival, gameplay events (spawn, death, seat entry/exit, respawn, downed), and optional local history. |
| Combat coach | On by default since 0.9.12, own switch under Operations. Uses speed, coupled flight (`settings.ifcs_coupled`), boost, missile light, flares and chaff, flight mode, weapon and shield power, shields and hull of your own ship for one short tip at a time, and the death event for one lesson. No enemy data exists, so it never comments on a target. |
| Combat watch | On by default since 0.9.11 (untick it under Operations; it can be changed while connected). Speaks shields at 50, 25 and 0 percent, hull at 75, 50 and 25, major cooling, power, weapon and thruster lights, empty flares or chaff, spent boost, and one short power tip; downed, death and respawn events get a line. Critical callouts cut into Nexus's own speech, others are at least 4 seconds apart. Enemies, kills, weapon heat, ammunition and the power split are not in the telemetry. Treats incoming-hit or missile lights, or a fast shield or hull loss (10 shield points in 3 s), as an engagement on your own ship. Speaks "Missile warning" with the flares and chaff the game reports, calls out a weak shield face (25% or lower with another face 40 points stronger: "Turn your front side toward the threat"), and after 30 s without warnings or losses announces the end of the engagement and posts an after-action summary (duration, lowest shields and hull, hull lost, warning-light onsets, countermeasures used, weakest faces) with a post-combat systems check (repair, shield recovery, countermeasure restock, warning lights still on, fuel). **Review combat watch and after-action** shows the session's engagements. When telemetry stops, the session debrief lists every engagement and measured quantum jump, and speaks a one-line summary. Session only; it never sends anything to the game. |
| Situation | **Review current location, quantum travel and contract** shows the star-map location and jurisdiction, armistice zone, CrimeStat, quantum travel destination, ETA and distance, and the tracked contract's title, next objective, objectives done and time left. It also looks the contract up in the knowledge base (by contract id, then title and giver) and shows reward, reputation, chain or one-time flags and typical time, warning when your CrimeStat breaks the contract's limits. Contract details arrive once per revision, so every frame is read for them even when advisors are rate-limited. Kept in memory only; never recorded to history or logged. |
| Trade from here | `/trade-here exact patch \| cargo SCU \| budget or balance \| fees \| max source age min` fills the location (and `balance`) from the latest frame, then ranks cached UEX buys at your location, on the same planet or moon, then in the same system, and flags sells in another system. UEX location names are now kept in the price cache; caches fetched before this version match terminal names only. |
| Trade loops from here | `/trade-loop exact patch \| cargo SCU or ship \| budget or balance \| fees per leg \| max source age min \| quantum fuel % or live \| QT fuel % per jump` fills the location, `balance`, `live` (quantum fuel percent) and `ship` (cargo capacity of the telemetry ship class from ship knowledge) from the latest frame, then pairs an outbound cached UEX trade with a return trade that sells at or next to your location, or an empty run home. Jumps are counted from UEX location names, not distances; loops that fit your fuel above a 20% reserve are ranked by aUEC per jump and stop, and up to two higher-paying loops are listed as needing a refuel. |
| Travel watch | Opt-in. Learns quantum fuel use from your own completed jumps this session (percent per Gm, per ship class, median of the last 10 jumps over 1,000 km), announces each jump's fuel use and the range left, and warns at the start of a jump when the learned rate says the tank may not cover it. Also notes entering or leaving an armistice zone, CrimeStat rises and clears, and, on arriving somewhere, reads any unexpired `/threat-report` you saved for that place or a parent body. **Review quantum fuel use and range** shows the learned rates. Session only; nothing is saved. |
| Flight warnings | **Use official game telemetry** in the Flight warnings window feeds the Geiger ticks (`actor.environment.ambient_radiation_rate`) and the altitude, sink and gear callouts from the official stream, with no Telemetry Deck token. |
| Glance strip | Under the header: a level badge (OFF, NO SIGNAL, OK, CAUTION, CRITICAL), a headline naming what is wrong, and fixed tiles for shields, hull, H2 fuel, QT fuel and lit warning lights. Caution starts at your HUD warning limits (ship-status settings; defaults shields 25%, hull 50%, fuel 20%), critical at half the shield/hull limit or 10% fuel. Incoming missile, hit and proximity lights are always critical. A minor (amber) weapons light, or a minor shields light while the shield percentage is above your limit, is listed on the lights tile and in the headline as "light (minor)" but does not turn the badge CAUTION (play-test P25: the game lit both at 100% shields); other minor lights still do. Every state has a word as well as a colour. **Glance view** (Ctrl+G) hides the tabs and enlarges the tiles: their text grows with the window width (about 4.5% of it, 44 to 110 px), and **A−** / **A+** (Ctrl+- / Ctrl+=) step it from 75% to 200%, remembered across restarts. Spoken notices use the existing alert voice when voice input is idle. |
| Actions | `ListTriggerableActions` and `TriggerGameAction`, only through the confirmation gate below. |
| Self-test | **Diagnostics > Run self-test** (`official_telemetry.probe`) only opens the same fixed loopback channel to see whether the game is listening. It sends no request and no passphrase. When you are connected it also reads `ListTriggerableActions` once. It never triggers an action. |

## Setup in the game

**Operations > Set up telemetry in Star Citizen for me** does steps 1 to 3 after a yes: it writes the three settings and a passphrase into
the game's `user.cfg` (plain text, where the game reads it), keeps a copy of the file, and connects. Restart the game afterwards. Not yet
tried against a real game. Or do it by hand:

1. Options: set **Game Telemetry** to Yes and keep **Local Services Access** on **Local Only**.
2. Click **Game Telemetry Passphrase** to copy it.
3. For actions, also set **Game Telemetry Actions** to Yes. These settings are off by default. You can also set them in
   `user.cfg` (`server.game.telemetry.enabled`, `server.game.telemetry.trigger.actions.enabled`).

In Nexus, open **Operations**, tick the alerts you want, then click **Connect official game telemetry** and paste the
passphrase. With **Connect game telemetry when Nexus opens** on (the default), Nexus asks for it at launch the first
time and reconnects on its own after that. The alert choices are locked while you are connected. Disconnect to change them.

## Game actions

- Click **List game actions the game allows**, or type `/actions`. Nexus shows what the running game offers, minus
  everything it refuses.
- Request an action:
  - Type `/action <action_id>`, or `/action <action_id> hold <ms> ms` for holdable actions (10,000 ms at most).
  - Or say or type a bound phrase. The defaults cover only action ids that CIG's SDK names:
    - "toggle landing gear" sends `v_toggle_landing_system`.
    - "lower landing gear" and "extend landing gear" send `v_deploy_landing_system`.
    - "activate scanner ping" and "scanner ping" send `v_invoke_ping`.
    - "reset g meter" sends `v_ifcs_reset_gmeter_max`.
  - To add your own phrases, use **Bind a voice phrase to a game action**. Bindings are saved to
    `game-action-bindings.json` in the data folder.
  - Or just say or type it in plain words: "turn on the lights", "open the doors", "lower the gear", "flight ready".
    Nexus matches your words against the actions the game listed (after `/actions`). If several fit, it lists them
    as `/action` commands instead of guessing. Questions ("how do I turn on the lights?") are never treated as
    requests.
  - If no words match and a local model is configured, the model may pick **one** id from the same allowed list.
    Its answer is checked against the list. Since 2026-12-26 (owner decision) that pick runs without asking, unless it
    is irreversible or fires a weapon, the speech was uncertain, or the switch is off; then you confirm it. A
    description ("it's pitch black") reaches the model only when you say "Nexus" first.
- **Since 0.8.8 (owner decision 2026-12-20) a request runs at once**: one request sends one action, and the output
  says what it is doing (for example "Lowering the landing gear"). Two exceptions wait for "confirm action" (or **Confirm pending game action**) within 15 seconds:
  self-destruct, eject, emergency exit, jettison, and an AI pick as described above. "cancel action" drops a pending one; a new request replaces it.
  Settings > Alerts > **Game actions from voice or chat** can switch back to always asking, or to never asking.
  Speech Whisper marks as uncertain is never sent as an action.
- Limits: one request (or confirmation) sends one action. The same action can't be sent again within 1 s, and no more than 10
  actions go out per minute. The game adds its own 200 ms limit.
- **Combat actions:** since 2026-12-19 (owner decision) Nexus allows every action the game lists, including weapon,
  missile, countermeasure, targeting, turret, gimbal, ejection and self-destruct ids. They follow the same rule as
  every other action (except that self-destruct, eject, emergency exit and jettison always ask first) and count against the same limits. Only malformed ids are refused.
- **Never:** loops, timers, macros, sequences, or actions triggered by telemetry, alerts or a model on its own. The
  model's only role is to pick one id for a request you made, as described above. This follows
  CIG's Developer Terms section 4: "Send only documented commands that the player deliberately initiates… A display
  may update automatically in response to telemetry. That update must never trigger a gameplay action."

## What the API does not provide

- **Kills.** The events feed has only spawn, death, seat entry/exit, respawn and downed. Destroyed ships are read from `Game.log` while that switch is on (`game_log.py`); the older achievements kill counter
  still reads `Game.log`.
- **Targets or missile locks.** The warning panel shows incoming missile and hit lights. It does not say who is
  locking you, from where, or what you have targeted. Target-cycling actions can be sent (with confirmation) but
  the stream does not report the result.
- **Zero values.** Proto3 drops zero-valued scalars from the message. Nexus never treats a missing field as zero, so
  a tank at exactly 0.0 shows as unknown rather than empty.

## Tested and not tested

- **Tested in Linux CI-style runs:**
  - The schema loads and the existing field projections read official messages.
  - Frames are deduplicated, rate-limited and checked for freezes.
  - A fake gRPC game server on an ephemeral loopback port covers the auth header, a rejected passphrase, action
    listing with validation, and trigger status and hold handling.
  - The confirmation gate covers TTL, single use, replacement, rate limits and blocked ids.
  - The `source_security.py` exception is checked to be narrow.
  - The desktop proposal and confirm flow is tested offscreen.
  - Combat watch with synthetic frames: engagement start and end, missile and shield-face callouts with cooldowns,
    stale callouts dropped, gaps and ship changes, the systems check, voice priority, and shield faces projected
    from an official message.
  - Location, law, quantum travel and contract projection from official messages, contract details kept across
    rate-limited frames, and the trade-from-here tiers on cached reports with and without UEX location names.
  - Travel watch with synthetic frames: rate learning, early-stopped jumps, shortfall warning, gaps and ship changes,
    arrival debounce, armistice and CrimeStat notices, threat report lookup and voice priority.
- **Not tested:**
  - Against a running Star Citizen 5.0 client.
  - On Windows hardware.
  - With real voice input.
  - Combat watch thresholds in real fights. The 10-point shield drop, 30 s quiet period and face thresholds are
    first guesses to tune after playing.
  - That UEX location names match the game's star-map display names in every case (spacing and case are ignored;
    different spellings will fall back to the next tier or not match).
  - That the game's remaining-distance and quantum fuel readings give stable per-jump rates, and that saved threat
    report names match the game's location names.
  - That the defaults match the game's live action ids. They come from CIG's SDK docs and samples.

CIG states that the API may change between releases without backward compatibility. When CIG publishes a new SDK,
update `third_party/starcitizen-sdk-*` and run `python scripts/build_official_schema.py` (needs `grpcio-tools`).

## Licence note

The vendored proto files are unmodified copies from the Star Citizen SDK 5.0.4, under the Star Citizen Developer
Terms and Licence (`third_party/starcitizen-sdk-5.0.4/LICENSE`). That licence permits free, non-commercial Star Citizen
tools. Section 4 requires the developer who builds or distributes a connecting tool to be at least 18 and to accept
those terms, and requires a player-facing explanation and a privacy contact before any public distribution.
