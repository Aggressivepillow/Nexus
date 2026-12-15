# Engineering fault hypotheses

Use /engineering-faults followed by JSON in the native Planner.

Example synthetic scenario:
```json
{"patch":"v1","systems":[{"name":"Power","condition":null,"minimum":50,"observed":"unknown","requires":[],"weight":2},{"name":"Shield","condition":100,"minimum":50,"observed":"offline","requires":["Power"],"weight":3}]}
```

Enter 1–24 systems in dependency order. Condition is an observed percentage or null if unmeasured; minimum is the declared readiness threshold. Observed is online, offline or unknown. Weight is a manual restoration priority. Dependencies are AND gates, not a verified physical resource topology.

Measured below-threshold conditions are fixed faults. The advisor checks zero, one and two additional unknown-condition faults, showing all minimum-cardinality hypotheses consistent with entered online/offline observations (first 12 displayed). Unknown observations impose no constraint. It separately ranks individual restoration of known below-threshold systems by conditional weighted availability gain, assuming unknown conditions healthy. Multiple blockers can yield no individual gain. No causal certainty, probabilities, repair duration or material feasibility are inferred. Use /repair-plan for constrained manual repair selection. A contradiction or no consistent hypothesis requires revisiting the entered model. No network, game input or database changes.
