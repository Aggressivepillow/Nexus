"""Original, game-only training and reference material. No game actions."""
from .gameplay import named, ship_summary
from .player_tools import label, player_records, render

GUIDES = {
    'pvp': 'Practice in Arena Commander: run a movement-only lap, track a practice target, compare hit rate and survival time across three runs, then practice breaking contact. Review recording and change one setting at a time.',
    'missile defense': 'In-game checklist: distinguish lock warning from launch warning; inspect the HUD, verify available countermeasures and your current control bindings, prioritize disengagement and review the replay. Countermeasure selection and timing depend on the current patch and missile type.',
    'stealth': 'Compare the ship’s displayed IR, EM and cross-section separately. Review available power allocations, emissions, detection indications and escape options. Do not assume lights-off makes a ship undetectable. Make changes manually and observe results.',
    'power': 'Review stock generation with /resources; identify essential systems, compare shield and quantum resource states, and check the game engineering display before changing priorities. Restore a known good setup after experiments.',
    'maintenance': 'Check in-game engineering terminal, component health, fuses, fire and repair prompts, hull damage and service availability. Verify RMC requirements and whether each repair is supported in this patch; plan station service if the interface does not permit the repair.',
    'fps vehicles': 'For Star Citizen only: inspect in-game item descriptions and vehicle armor/shield data; compare permitted anti-vehicle equipment in a practice environment. Damage, penetration and ammunition behavior are patch-dependent; no guarantee of a successful engagement.',
    'lights': 'Use your current in-game control bindings or ship interaction panel to change lights manually. No input is sent by the co-pilot.',
    'self destruct': 'The co-pilot does not initiate self-destruct. Review the in-game confirmation and cancel option; consider abandoning or recovering the ship instead. No commands are executed.',
    'hauling': 'Review cargo capacity, loading workflow, contract deadlines, route, fuel and destination requirements before accepting.',
    'mining': 'Check scanner and extraction tools, mining head fit, storage, refinery fees and return route.',
    'salvage': 'Check salvage head fit, contract access, RMC and construction-material storage, sale locations and crew workload.',
    'medical': 'Check rescue contract requirements, patient transport, available medbeds and destination access.',
    'exploration': 'Confirm location access, navigation references, fuel and return route; distinguish rumors from verified game content.',
}
LINES={
 'balanced':'From the data I have, the next step is yours.', 'military':'Flight lead, check your instruments. Confirm readiness.',
 'technical':'Systems review ready. Unknown readings remain unknown.', 'immersive':'Captain, the navigation desk is standing by.',
 'abathur':'Analysis complete. Unverified variables remain.', 'cyberpunk':'Signal acquired. Check the data before making a move.',
 'casual':'Ready when you are. Let’s check the ship.', 'engineer':'Engineering standing by. Verify the resource budget.',
 'veteran':'Steady hands, pilot. Check the instruments first.', 'netrunner':'Local link ready. No external feed assumed.',
}
HELP='/training topic; /train-ship name; /keybinds; /keybind-set action | key; /keybind-clear action; /voice-sample persona; /crew-sample'


def command(kb,verb,args):
    if verb=='/training':
        if not args: return 'Training topics: '+', '.join(GUIDES)
        if len(args)!=1 or args[0].casefold() not in GUIDES: raise ValueError('Choose a topic from /training.')
        return 'Star Citizen practice guidance (not patch-verified): '+GUIDES[args[0].casefold()]
    if verb=='/train-ship' and len(args)==1:
        row=named(kb,'ships',args[0]); return ship_summary(row)+'\n'+GUIDES['pvp']+'\nCompare your own ship using /compare; measure in-game performance rather than infer a counter from a single statistic.'
    if verb=='/keybinds' and not args: return 'Player-entered reference only; no game input execution:\n'+render(player_records(kb,'keybind'))
    if verb=='/keybind-set' and len(args)==2:
        player_records(kb,'keybind',*args); return 'Saved manual binding reference; no game settings changed.'
    if verb=='/keybind-clear' and len(args)==1:
        player_records(kb,'keybind',args[0]); return 'Removed local reference.'
    if verb=='/voice-sample' and len(args)==1:
        name=args[0].casefold()
        if name not in LINES: raise ValueError('Choose '+', '.join(LINES))
        return LINES[name]
    if verb=='/crew-sample' and not args:
        return 'Scripted practice dialogue, not observed crew state.\nPilot: Confirm ready for departure.\nGunner: Station check complete in this demo.\nEngineer: Verify resource readings before departure.'
    return None
