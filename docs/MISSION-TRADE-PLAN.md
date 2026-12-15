# Mission and trade round-trip comparison

Use the native Planner's **Mission and cached trade round-trip comparison**, or the command `/mission-trade-plan JSON scenario`.

The planner compares a player-confirmed mission-only round trip with the same trip carrying one commodity from a declared origin terminal to a declared destination terminal. It uses the locally recorded directed fuel network and explicitly cached UEX observations. It does not contact the game, purchase cargo, accept contracts or fetch market data automatically.

## Illustrative scenario

Create the recorded fuel legs A → B and B → A first (10 minutes and 3 fuel ticks each), and provide fresh matching commodity observations. A and B are synthetic names, not actual game locations.

```json
{
  "patch": "v1",
  "origin": "A",
  "destination": "B",
  "mission": "Delivery",
  "confirmed": true,
  "reward": 1000,
  "mission_cost": 100,
  "operating_cost": 100,
  "budget": 1000,
  "cargo": 10,
  "capacity": 10,
  "fuel": 10,
  "reserve": 2,
  "mission_minutes": 10,
  "mission_fuel": 1,
  "mission_deadline": 40,
  "return_deadline": 60,
  "commodity": "Gold",
  "buy_terminal": "Terminal A",
  "sell_terminal": "Terminal B",
  "trade_fee": 5,
  "load_minutes": 5,
  "unload_minutes": 5,
  "quote_age": 60
}
```

All monetary inputs are whole aUEC; cached unit prices may be fractional. Cargo is available SCU after mission cargo is accounted for. Capacity, fuel, reserve and mission fuel use the same player-defined whole tick unit as the recorded legs. Durations, deadlines and quote age are minutes. Deadlines run from the beginning of the trip. Load before departure; unloading and mission work are conservatively counted together before the mission completion deadline. The route returns to the origin with the requested reserve. The player must confirm eligibility, terminal mapping, available cargo space and local access.

Reserve mission cost, full round-trip operating cost and trade-specific fee before calculating the affordable purchase quantity. Do not count the same expense twice. Enter fuel, refueling, repairs, service and other expenses in the appropriate category. The mission reward is not available to finance the initial purchase. No separate fuel charge or cargo loss model is assumed; include additional handling fuel in mission fuel if necessary. Quotes must be retrieval-fresh, within the specified observation age, exact-patch and unambiguous. They may change or expire before arrival.

For the synthetic example with buy 10 and sell 20 aUEC/SCU and adequate stock and demand, mission only estimates 800 aUEC net in 30 minutes (1600/hour); combined estimates 895 aUEC net in 40 minutes (1342.50/hour). More total profit need not mean better hourly income.

No complete market search, multi-mission scheduling, alternative return destination, route-dependent expenses, probability of loss, verified live eligibility or actual game acceptance is claimed. A missing or incompatible trade option leaves the feasible mission-only estimate available. A failed mission-only route withholds both. The feature remains partial until authorized data and real game observations validate its inputs.
