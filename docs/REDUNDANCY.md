# Engineering outage and shield recovery advisors

These are read-only Star Citizen snapshot scenarios. They do not control the game, observe live sensors, establish physical redundancy, or predict actual combat outcomes.

## Commands

- `/redundancy Gladius`: enumerate each documented component's single outage (N-1).
- `/outage Gladius | hardpoint_power_plant`: model one or up to 16 distinct documented ports; use the exact port names from the report.
- `/saved-redundancy Name`: repeat the N-1 review against a saved joint candidate, only after recomputing and matching the saved optimization result.
- `/shield-recovery Gladius | 0 | 15 | 100 | 100`: start at 0% of derated capacity, simulate 15 seconds, retain 100% capacity and 100% regeneration.
- `/saved-shield-recovery Name | 0 | 15 | 100 | 100`: same scenario on a revalidated saved joint loadout.

## Assumptions

Outages remove documented full-rate Online generation and consumption from the recorded shield-state baseline. Other equipment and residual demand/generation are held fixed. The solver reports resource deficits and documented removed shield capacity; it cannot establish downstream availability, fractional allocation, network connectivity, failure probability or actual redundancy. Unknown ports remain unchanged and are disclosed. A deficit may already exist in the stock baseline.

Recovery uses documented per-shield capacity, regeneration rate and damage/downed recharge delays; it assumes last damage at t=0, no new damage, independent linear regeneration, and uninterrupted resources. Capacity and rate retention percentages are explicitly entered, not a component wear law. At zero starting HP the downed delay is used; otherwise the damage delay applies. Incomplete shield data are excluded; a zero rate cannot recharge a partially depleted shield. A full-rate resource deficit produces a warning. No shield-face geometry, resistance, actual resource allocation or live damage is modeled.

## Validation example

Original supplied snapshot 4.10.3-LIVE.13165946: all 19,139 records imported. Gladius baseline power margin -8.1 and coolant margin +31.9. A single Bracer cooler outage yields power -5.1 and coolant -2.1. Power plant outage yields power -24.1; the reported coolant arithmetic is not proof of continued cooler operation. One AllStop shield outage removes 3,168 documented HP. Both stock AllStop shields from empty, with 11.5 s recorded downed delay and 602 recorded regen each, reach 4,214/6,336 modeled HP after 15 s and full by 16.76 s, only under the uninterrupted-resource assumption. Six dedicated regression tests pass; actual Windows/game validation remains pending.

## Deficit transition review

Each outage now distinguishes newly introduced power/coolant deficits from pre-existing deficits that become worse. The N-1 report includes separate counts of modeled outages in each class; a case can belong to both. These counts apply only to documented components, not failure probabilities or proof of redundancy. Unknown or contradictory snapshot versions cannot establish a modeled component identity; conflicting component records are excluded and disclosed. The existing shield recovery model and its uninterrupted-resource assumptions remain unchanged.

## Recovery with declared component outages

`/outage-recovery Gladius | 0 | 30 | 100 | 100 | exact port name` combines an outage report with independent linear recovery for surviving documented shields. Append up to 16 distinct exact ports separated by pipes. `/saved-outage-recovery Name | 0 | 30 | 100 | 100 | exact port name` revalidates a saved joint candidate first. Failed ports remain offline throughout the scenario; their documented resource rates are removed and failed shields do not regenerate. A remaining full-rate deficit is explicitly flagged; surviving-shield recovery remains conditional on uninterrupted resources and cannot establish downstream availability. If no complete surviving shield record exists, recovery is reported as unknown, not zero whole-ship capacity. No repair timeline, power topology, live allocation or gameplay outcome is inferred.
