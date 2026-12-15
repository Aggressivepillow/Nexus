# Crew workload and handoffs

Use /crew-workload followed by JSON, or the native Planner entry Schedule crew workload and role handoffs.

Example synthetic scenario:

```json
{"minutes":60,"crew":[{"name":"A","skills":{"pilot":80},"equipment":["kit"],"available":[[0,60]],"max_minutes":30,"rest":5},{"name":"B","skills":{"pilot":80},"equipment":["kit"],"available":[[0,60]],"max_minutes":30,"rest":5}],"tasks":[{"name":"First watch","role":"pilot","start":0,"end":30,"minimum":50,"equipment":["kit"],"required":true,"priority":10},{"name":"Second watch","role":"pilot","start":30,"end":60,"minimum":50,"equipment":["kit"],"required":true,"priority":10}]}
```

Enter 1–8 crew, 1–12 fixed-window tasks, and a horizon of up to 10,080 minutes. Times are relative to the declared start; intervals are half-open. Each task uses one person for its entire window. A crew member needs sufficient declared skill, all individually available equipment, a containing availability interval, enough remaining workload allowance and the declared minimum rest between tasks. The exact bounded search maximizes required task coverage, then total covered priority, minimizes maximum workload and summed squared workload, then maximizes declared skill. It rejects scenarios exceeding 100,000 search states rather than returning a partial optimum.

Adjacent same-role tasks with different assigned people produce handoff review leads. Gaps, simultaneous same-role slots, shared equipment, travel between stations, transition time, dependencies and continuous coverage outside entered task windows are not modeled. A HOLD indicates incomplete required coverage, not actual departure authority. Nothing is saved, transmitted or executed in game.
