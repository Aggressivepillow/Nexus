# Historical activity recommendations

Use /history-recommend followed by JSON or select Screen candidate activities by matching historical performance in the native Planner.

Example synthetic query:

```json
{"patch":"v1","ship":"Vulture","location":"Stanton","minutes":60,"max_loss":100,"min_attempts":3,"min_completion":60,"candidates":[{"activity":"salvage","confirmed":true},{"activity":"hauling","confirmed":false}]}
```

Enter a specific recorded patch, ship and location. Matching ship and location names are case-insensitive; the patch is exact. Candidates are activity types from the manual activity ledger, not specific contracts. Confirmation represents the player's independent check of current availability. Minimum sample size is at least three attempts. All matching completed, failed and abandoned attempts contribute to observed net earnings, completion fraction and total elapsed time.

Exclude candidates when availability is unconfirmed, matching history is insufficient, completion fraction is below the entered threshold, worst recorded net loss exceeds max_loss, longest observed attempt exceeds minutes, or aggregate net is nonpositive. Rank remaining leads by historical aggregate net divided by total recorded elapsed time. Display median net, worst net and longest duration alongside the rate.

This is descriptive screening, not prediction, contract discovery, a probability estimate or a guarantee of time or loss limits. No automatic fallback to other patches, locations or ships. The advisor does not verify future costs, actual eligibility or live availability. No network request, game input or database write.
