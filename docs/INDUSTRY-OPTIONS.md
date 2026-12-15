# Multi-material industrial cycle comparison

Use the native Planner operation Compare multi-material industry processing options, or /industry-options followed by JSON.

Example (synthetic, not live mining statistics):

```json
{"activity":"mining","patch":"v1","crew":2,"budget":1000,"raw_capacity":20,"output_capacity":20,"materials":[{"name":"A","raw_scu":10},{"name":"B","raw_scu":10}],"options":[{"name":"Direct","confirmed":true,"costs":100,"work":20,"travel":5,"handling":5,"processing":0,"outputs":{"A":{"yield_pct":50,"price":100,"demand_scu":10},"B":{"yield_pct":50,"price":100,"demand_scu":10}}},{"name":"Refined","confirmed":true,"costs":200,"work":20,"travel":5,"handling":5,"processing":60,"outputs":{"A":{"yield_pct":100,"price":100,"demand_scu":10},"B":{"yield_pct":100,"price":100,"demand_scu":10}}}]}
```

Select mining or salvage, explicit patch, shared raw and recovered-output capacity (SCU), total crew count, available upfront budget and 1–16 material quantities. Supply 1–12 independent options with player-confirmed method/access, all expenses in aUEC, work/travel/handling/processing in minutes, and each material's recovery yield (0–100%), sale price per SCU and demand in SCU. All output must fit the entered storage; unsold recovered material earns zero recognized revenue. The whole entered expense must fit the upfront budget. No automatic orders or game inputs.

Direct earns 900 net in 30 minutes, 1800 per elapsed hour. Refined earns 1800 net in 90 minutes, 1200 per elapsed hour. Equal crew split is assumed; negative net is also shared. Active-hour metrics exclude processing delay only; they do not assert that waiting time is reusable or imply concurrent refinery throughput. All time inputs are nonoverlapping sequential estimates. No live availability, route, price or physics verification. Options are independent and cannot be combined without a new scenario.
