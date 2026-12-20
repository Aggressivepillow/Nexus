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

## Throttling

- Once per situation (jump, contract step, contract mark, landing).
- Every tip is shown in the output as `Co-pilot tip: ...`. At most one is spoken per tick through the shared notice
  speech gate (speak alerts on, not talking, recording, answering or waiting on a follow-up).
- Spoken tips: at most one per 60 seconds and six per 10 minutes. Safety tips skip the 60-second gap.
- Tips expire (arrival tips before arrival, contract tips after 30 s, refuel after 2 min) and are never said late.
- Hit or missile warning lights drop every non-safety tip.
- Never spoken while a game action waits for confirmation, and never spoken in the same tick as a reactive alert.
- Urgent reactive alerts (survival, missile, major engineering lights, quantum fuel shortfall, critical fuel,
  CrimeStat rise) may now cut ahead of the 30-second alert cooldown, but not within 8 seconds of the last spoken alert.

## Safety

Tips are advice only. The module never imports the game action or telemetry transport code and never creates a
proposal; acting on a tip means saying the command yourself, which goes through the normal game action path. Game
names (destinations, contract titles, objectives) are cleaned to letters, digits and basic punctuation and clipped
before display or speech. Session memory only; nothing is saved.

## Not tested

Unit tested with synthetic telemetry frames only. Not yet tried in a live game, so the 25-second arrival window and
the fuel thresholds may need tuning. The game does not report cargo, reputation or rank, so there are no tips about
those yet.
