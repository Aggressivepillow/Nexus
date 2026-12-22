# Proactive co-pilot tips

Nexus can speak short heads-ups from official game telemetry before something happens, instead of only reacting
after it went wrong. Logic: `sc_copilot/anticipation.py`; Qt glue: `Window.proactive_tick` in `desktop.py`.

## Tips

| Tip | When | Level |
|---|---|---|
| Quantum arrival | ETA between 25 and 6 seconds, once per jump. Mentions NAV mode and shields under 90%; says "Say SCM mode" as a hint. Skipped when already in SCM with shields up (except Chatty). | Quiet |
| Gear down | Quantum aligning or spooled while not landed and the gear is deployed. | Quiet |
| Contract step | Objective count goes up (with the next objective), all objectives done, objective text changes, or a new contract is tracked. The first frame after connecting is only a baseline. | Normal |
| Contract clock | 10 and 3 minutes left, once each; if first seen under a mark, only the lowest mark fires. | Normal |
| Refuel | Landed in an armistice zone with quantum fuel under 30 Gm of range at this session's learned rate (travel watch on), or under 25% when no rate is known. Under 10% it counts as a safety tip and also fires on Quiet. Adds hydrogen under 30%. Once per landing. | Normal |
| Departure check | Seated as pilot while landed: hydrogen, quantum, warning lights and next objective. Once per landing. | Chatty |
| Landing: gear up | Below 150 m radar altitude, descending, gear retracted or retracting, under 150 m/s (faster is a low pass). Once per approach. Safety tip. | Quiet |
| Landing: sink rate | Below 100 m and descending at 12 m/s or more. Once per approach. Safety tip. | Quiet |
| Landing: fast | Below 60 m, gear down, descending, speed 50 m/s or more. Once per approach. Safety tip. | Normal |
| Idle nudge | 15 minutes with nothing changing (landed, quantum, master mode, seat, contract, location, speed over 3 m/s) and nothing said or typed to Nexus. Mentions your session goal or tracked contract when known. Once, then again only after activity. | Normal |
| Reputation check-in | Every 3rd finished contract (all objectives done) from a contract giver whose organisation you told Nexus your rank with. On Chatty, also when a new contract from that giver is tracked. | Normal |

### Landing approach details

Units come from the comments in CIG's SDK 5.0.4 `types.proto`: `radar_altitude` and `altitude` in meters,
`speed` and `vertical_speed_indicator` in meters per second (climb positive). They are not yet confirmed in a live
game. Guards against wrong assumptions:

- Callouts need the planet `altitude` field, which the game only sets near a planet, so a zero radar altitude in space
  never looks like the ground. A radar altitude under 0.5 m is ignored.
- "Descending" needs the vertical speed instrument to say so and the radar altitude not to have risen since the last
  frame, so a flipped sign would silence callouts instead of making false ones.
- No callouts for 20 seconds after leaving the ground, or during quantum travel. Climbing above 500 m starts a new
  approach.

A gear callout says "Say landing gear down" as a hint; Nexus never lowers the gear itself.

### Reputation

Telemetry has no reputation or rank. When you say "I'm junior with Covalex", Nexus keeps that rank, the date and a
count of finished Covalex contracts in `reputation.json` in the data folder (up to 30 organisations, kept between
sessions). The contract giver name the game reports is matched against the organisation you named. Saying your rank
again resets the count. Nothing is kept in private mode. "Forget my reputation" deletes the file. The AI prompt gets
these as "player said earlier (unverified)".

## Muting a tip

Say or type "stop suggesting that" (also "stop that", "no more of those", "mute that tip") right after a tip and
Nexus stops that kind of tip for good, for example all landing approach callouts. It uses the last spoken tip from
the past 3 minutes, else the last one shown. Muted kinds are saved (setting `proactive_muted`). "Resume tips" brings
them all back. With uncertain speech recognition the command is ignored, like other commands that change things.

## Throttling

- Once per situation (jump, contract step, contract mark, landing).
- Every tip is shown in the output as `Co-pilot tip: ...`. At most one is spoken per tick through the shared notice
  speech gate (speak alerts on, not talking, recording, answering or waiting on a follow-up).
- Spoken tips: at most one per 60 seconds and six per 10 minutes. Safety tips skip the 60-second gap.
- Tips expire (arrival tips before arrival, contract tips after 30 s, refuel after 2 min) and are never said late.
- Hit or missile warning lights drop every non-safety tip.
- Never spoken while a game action waits for confirmation, and never spoken in the same tick as a reactive alert.
- Muted kinds never fire (see below).
- Urgent reactive alerts (survival, missile, major engineering lights, quantum fuel shortfall, critical fuel,
  CrimeStat rise) may now cut ahead of the 30-second alert cooldown, but not within 8 seconds of the last spoken alert.

## Power plans (owner request 2026-12-21)

`power_plans.py` defines four plans, each at most three game actions:

| Plan | Say | Steps (skipped when already in place) |
|---|---|---|
| Travel | "travel power", "power plan travel" | weapons off |
| Combat | "combat power" | SCM mode, weapons on, shields on |
| Stealth | "stealth power" | weapons off; stealth mode by hand (no action for it in the owner's 0.9.14 list) |
| Mining / salvage | "mining power", "salvage power" | weapons off, so the tool gets the power |

"What power plans do you have" lists them. Power tips (kind `power`, mute with "stop suggesting that"):

- Quantum spooling or travelling with weapons powered: "Say yes and I'll power them down" (travel plan), once per jump.
- Dropping from NAV into SCM outside an armistice zone with weapons off: offers combat power, once per mode change.
- Hit or missile warning with weapons or shields off, or still in NAV: safety tip offering combat power, once per fight.

Answering "yes" within 30 seconds runs the plan the tip named; "no" or silence runs nothing. The plan is worked out
again from the telemetry at that moment, so a step you already did by hand is skipped. Nexus never changes power on
its own: CIG's acceptable use bans automation, and `CLAUDE.md` forbids actions from telemetry or timers. Ids come from
the game's own list; set-on/off ids are used first, and a toggle only when telemetry reports the current state, so a
toggle never flips a system the wrong way. Steps the game offers no id for are named in the reply. Power states come
from the SDK's `VehiclePowerState`; which shield and master-mode ids the live game lists is not yet confirmed.

## Safety

Tips are advice only (a power tip's "yes" is the player's own request, handled by `desktop.run_power_plan`). The module never imports the game action or telemetry transport code and never creates a
proposal; acting on a tip means saying the command yourself, which goes through the normal game action path. Game
names (destinations, contract titles, objectives) are cleaned to letters, digits and basic punctuation and clipped
before display or speech. Tip memory is per session; only muted kinds and stated ranks are saved.

## Not tested

Unit tested with synthetic telemetry frames only. Not yet tried in a live game, so the 25-second arrival window,
the fuel thresholds, the landing heights and speeds and the 15-minute idle time may need tuning. Landing units are
from the SDK comments, not measured. Whether the game keeps a contract tracked long enough to report all objectives
done (which drives the reputation count) is not confirmed. The game does not report cargo, reputation or rank.
