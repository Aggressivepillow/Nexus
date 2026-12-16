"""Player-confirmed gameplay checklists, not a current patch feature registry."""
from .engineering import decode
from .mission_economy import label

# Each entry is (preflight, execution, completion, debrief).
WORKFLOWS={
    'mining':('Confirm fitted extraction tools, ore storage and refinery access.','Verify displayed ore composition and tool limits; record extraction time and yield.','Confirm storage transfer, refinery order or direct sale and return access.','Record yield, losses, processing fees, transport time and sale proceeds; compare /industry-cycle.'),
    'salvage':('Confirm contract or permitted wreck access, recovery tools and material storage.','Record displayed recovery progress, material quantities and crew workload.','Confirm cargo transfer, sale eligibility and actual payment.','Record recovered material, contract fees, loading and return time; compare /industry-cycle.'),
    'medical':('Confirm in-game rescue request, transport capacity, medical facilities and crew roles.','Use only the supported in-game patient interaction and transport prompts; coordinate pickup.','Confirm patient handoff or contract completion in the game.','Record response time, transport result and equipment used; distinguish failed and abandoned attempts.'),
    'bounty':('Confirm accepted in-game contract, target identity, ship equipment and return route.','Follow current game objective markers; distinguish verified targets from unknown contacts.','Confirm contract completion and payment in the game before recording success.','Review game replay, expenditure, damage and recorded practice results.'),
    'hauling':('Confirm cargo type, available SCU, pickup/delivery access and deadlines.','Check cargo manifest and record loading, travel and unloading durations.','Verify delivered quantity and contract payout; record rejected or missing cargo.','Compare actual income and expenses with /mission-trade-plan and /activity-record.'),
    'trade':('Confirm current quotes, terminal access, available cargo space and purchase capital.','Check actual stock and price before purchase; preserve fuel reserve.','Confirm sale quantity and actual proceeds before counting profit.','Compare realized proceeds with cached estimates using /cached-trade-fuel-plan.'),
    'exploration':('Choose a versioned location lead, confirm access and reserve fuel for return.','Record displayed observations separately from unverified leads; use /survey-add.','Confirm visited location and record actual findings or missing evidence.','Review the survey board; do not equate no detected contact with no resource.'),
    'racing':('Confirm available course, rules, ship configuration and timing method.','Run repeatable practice laps under comparable conditions.','Record completed laps, missed gates and any penalties.','Compare consistency, completion rate and time using /practice-compare.'),
    'towing':('Confirm supported towing interaction, permitted target, attachment capability and route.','Coordinate with consenting crew; verify game prompts and target state.','Confirm destination handoff and detach status in the game.','Record elapsed time, equipment issues and actual payment.'),
    'engineering':('Verify in-game component condition, repair materials and access to engineering interfaces.','Record one supported repair or allocation change at a time; monitor displayed resource state.','Confirm restored function and remaining damage; arrange service if unsupported.','Compare observed before/after state with /engineering-timeline or /repair-material-plan.'),
    'boarding':('Confirm permitted in-game objective, access, crew assignments and exit plan.','Follow supported game interactions and objective markers; distinguish confirmed from unknown crew status.','Confirm objective state and return to agreed in-game rendezvous.','Record objective outcome, equipment loss and communication issues.'),
    'hacking':('Confirm actual in-game mission authorization, supported interface and required equipment.','Follow current in-game interaction prompts; record progress without external automation.','Verify game-reported objective completion or failure.','Record time, item costs and payout; do not infer success from lore.'),
    'data running':('Verify this exact activity is playable in the selected build before committing resources.','If available, follow the actual contract pickup and data delivery interfaces.','Confirm delivery and reward in game; record unavailable mechanics separately.','Record actual interface, prerequisites and result; never substitute announced mechanics.'),
    'base building':('Verify playable construction interfaces, permissions, location and required materials.','If available, follow the actual in-game construction workflow and track materials.','Verify the game recognizes the completed structure or objective.','Record consumed materials, time, failure conditions and unsupported functions.'),
    'insurance':('Confirm ship identity, actual claim status, applicable fees and current displayed conditions.','Use supported in-game claim or recovery interface manually.','Verify actual recovered ship and equipment status; do not infer inventory restoration.','Compare actual duration and expenses with the manual /claims timer.'),
    'org operations':('Confirm participating crew, roles, permissions and shared objectives.','Use local crew board and verified peer communications; record manual objective updates.','Confirm task handoff, completion and participant acknowledgement.','Review assignment gaps, outcomes and costs without treating peer reports as game telemetry.'),
    'seasonal events':('Confirm event is actually active in the selected build and account prerequisites are met.','Follow current in-game event objectives and record progress manually.','Verify completed objectives, rewards and any expiry shown by the game.','Record event-specific outcomes; do not assume past event rules still apply.'),
}
COMMON={
    'availability':'Activity actually available in selected game patch',
    'objective':'Objective, permissions and prerequisites confirmed',
    'equipment':'Installed equipment and capacity confirmed',
    'access':'Required locations and supported interfaces confirmed',
    'return':'Fuel, return or recovery plan confirmed',
    'costs':'Expenses, time and reward conditions understood',
}
SPECIAL={
    'mining':('processing','Refinery or direct sale workflow confirmed'),
    'salvage':('storage','Recovered material storage and sale access confirmed'),
    'medical':('handoff','Patient pickup, transport and handoff confirmed'),
    'bounty':('identity','In-game contract target identity confirmed'),
    'hauling':('manifest','Cargo manifest, capacity and delivery deadline confirmed'),
    'trade':('quotes','Actual quotes, stock and demand checked'),
    'exploration':('survey','Observation objective and location identity confirmed'),
    'racing':('course','Course rules and timing method confirmed'),
    'towing':('attachment','Supported towing attachment and target eligibility confirmed'),
    'engineering':('repair','Supported repair interaction and materials confirmed'),
    'boarding':('crew','Crew coordination and permitted game objective confirmed'),
    'hacking':('interface','Supported game interaction and equipment confirmed'),
    'data running':('interface','Actual data delivery mechanic confirmed'),
    'base building':('construction','Actual construction interface and permissions confirmed'),
    'insurance':('claim','Actual ship claim conditions and costs confirmed'),
    'org operations':('crew','Crew roles and shared objective acknowledgement confirmed'),
    'seasonal events':('event','Current event window and objective requirements confirmed'),
}

# Original decision support: explicit player observations, not a patch-specific tutorial.
ADVANCED={
 'mining':(
  'Choose the extraction method for the displayed material and equipment. Compare fitted head and storage limits; plan processing before accepting a long trip.',
  'If the displayed extraction envelope is unstable or equipment is unsuitable, stop input and reassess the target rather than escalating power blindly.',
  'If refinery or sale access fails, preserve the material where the game permits and recalculate the return budget.',
  '/material-discovery, /mining, /industry-cycle, /industry-options, /fuel-round-trip-estimate'),
 'salvage':(
  'Compare recovery equipment, collection capacity, target permissions and the intended output before spending on a contract.',
  'If storage fills or a recovery interface fails, pause recovery and verify transfer options. Do not assume the remaining wreck is recoverable.',
  'If expected sale or processing fails, verify cargo type and terminal acceptance before moving again.',
  '/salvage, /material-discovery, /industry-cycle, /industry-options'),
 'hauling':(
  'Separate mission cargo from purchased cargo; reserve enough capacity for the entire confirmed manifest and identify any loading constraints.',
  'When time or capacity changes, recalculate delivery feasibility before accepting another leg. Verify actual cargo identity and quantity at every handoff.',
  'If a delivery is rejected, check the objective and manifest against the in-game contract; do not mark it complete manually until verified.',
  '/mission-trade-plan, /fuel-round-trip-estimate, /cargo-risk'),
 'trade':(
  'Choose a budget with a loss reserve, inspect source timestamps and compare stock, demand and terminal access separately.',
  'When quotes or capacity change, redo the arithmetic using actual prices and include fees. Do not commit based solely on a cached spread.',
  'If a terminal rejects cargo or demand falls, verify alternatives and return costs before buying more.',
  '/cached-trade-shortlist, /material-discovery, /cached-trade-fuel-plan, /cargo-basket'),
 'bounty':(
  'Compare mission requirements with confirmed ship readiness, ammunition and recovery options; verify target identity in the game.',
  'When the objective changes, the target is uncertain or your ship condition deteriorates, reassess the contract and consider withdrawing.',
  'After loss of contact or disconnect, check the actual contract state before recording success or starting a replacement mission.',
  '/ship-readiness, /combat, /mission-board, /activity-debrief'),
 'medical':(
  'Confirm the rescue request, agreed patient pickup, medical equipment, destination and transport capability.',
  'If access, patient status or security changes, coordinate an alternate handoff using supported game mechanics rather than assuming recovery is possible.',
  'If transfer fails, verify patient and contract status; record the result accurately and revise the recovery plan.',
  '/find-facility, /ship-readiness, /crew-board, /activity-debrief'),
 'exploration':(
  'Select a specific observation objective and exact-version location; allocate return fuel and distinguish source claims from player observations.',
  'If a resource or destination cannot be confirmed, record uncertainty and preserve enough fuel for the planned return.',
  'When access or navigation is unavailable, choose another verified lead; do not label an unvisited location discovered.',
  '/location-info, /exploration-leads, /material-discovery, /survey-board'),
 'engineering':(
  'Identify installed components rather than stock assumptions; inspect power, cooling, damage and repair supplies in game.',
  'If the actual fault is unclear, isolate one supported change at a time and verify the result before proceeding.',
  'If function does not recover, reassess the fault and arrange repair or recovery; a theoretical resource budget does not prove serviceability.',
  '/resources, /engineering-faults, /repair-material-plan, /engineering-timeline'),
}

def workflow(job):
    job=label(job).casefold()
    if job not in WORKFLOWS:raise ValueError('Choose a listed profession from /profession-workflow.')
    return job,WORKFLOWS[job]

def requirements(job):
    key,desc=SPECIAL[job]
    return {**COMMON,key:desc}

def guide(job):
    job,steps=workflow(job)
    lines=[f'{job.title()} — player-verified workflow, not a release-status claim.',
                      *(f'{phase}: {step}' for phase,step in zip(('Preflight','Execution','Completion','Debrief'),steps)),
                      'Required readiness checks:',
                      *(f'  {k}: {v}' for k,v in requirements(job).items()),
                      'Use /profession-check with exact patch and player-confirmed check states. No automatic game actions.']
    if job in ADVANCED:
        prep,decision,contingency,tools=ADVANCED[job]
        lines.extend(['Advanced preparation: '+prep,'Operating decision: '+decision,'Contingency: '+contingency,'Related local advisors: '+tools])
    return '\n'.join(lines)

def review(obj):
    if not isinstance(obj,dict) or set(obj)!={'profession','patch','checks'}:raise ValueError('Expected profession, patch and checks.')
    job,_=workflow(obj['profession']);patch=label(obj['patch'])
    if patch.casefold() in ('any','unknown','unversioned'):raise ValueError('Enter exact known game patch.')
    checks=obj['checks'];required=requirements(job)
    if not isinstance(checks,dict) or set(checks)-set(required) or any(not isinstance(v,str) or v not in ('confirmed','blocked','unknown') for v in checks.values()):
        raise ValueError('Use listed check keys with confirmed, blocked or unknown.')
    states={k:checks.get(k,'unknown') for k in required}
    status='BLOCKED' if 'blocked' in states.values() else 'UNRESOLVED' if 'unknown' in states.values() else 'PLAYER CHECKLIST COMPLETE'
    lines=[f'{job.title()} [{patch}]: {status}.',
           *(f'  {k}: {states[k]} — {v}' for k,v in required.items())]
    if states['availability']!='confirmed':lines.append('Do not assume availability from announcements, lore or snapshot data.')
    lines.append('Player declarations only; not live eligibility, actual installed equipment or guaranteed success. No game actions or records changed.')
    return '\n'.join(lines)

def command(verb,args):
    if verb=='/profession-workflow':
        if not args:return 'Profession workflow topics: '+', '.join(WORKFLOWS)
        if len(args)!=1:raise ValueError('Use /profession-workflow profession.')
        return guide(args[0])
    if verb=='/profession-check':
        if len(args)!=1:raise ValueError('Use /profession-check JSON scenario.')
        return review(decode(args[0]))
    return None
