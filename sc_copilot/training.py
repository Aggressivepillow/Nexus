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
    'exploration': 'Before departure, select an exact recorded patch and location with /exploration-leads or /entity-lookup; verify the destination and access in game. Confirm fuel, equipment and return options. Record a specific objective using /survey-add. During the visit, distinguish actual observations from unverified leads. Use /survey-state to mark visited only after arrival, then reviewed after checking findings. Never assume recorded resource flags guarantee availability.',
    'scanning survey': 'Choose a repeatable search area in game. Record the patch, ship, location, instrument mode and search objective. Compare displayed returns under comparable conditions; note what was observed, what was not found and what remains unknown. Confirm contacts through the game interface before recording a discovery. A missing return does not prove an empty area.',
    'racing': 'Select a practice course actually available in your build. Complete a baseline lap, record completion time and missed gates, then change one handling variable at a time. Compare several clean attempts under similar conditions; use the current game controls and review replay if available.',
    'data running': 'Confirm whether the intended data mission is available in the current build. Check contract instructions, prerequisites, required equipment, destination, deadline and delivery confirmation in game. If the gameplay loop is unavailable, record it as unavailable rather than substituting invented mechanics.',
    'base building': 'Treat announced or unverified building systems as planning topics, not available gameplay. Confirm current release support, permissions, location constraints, materials and actual interaction prompts before making a plan. Track unsupported mechanics separately.',
    'towing': 'Verify the contract and supported towing equipment, target state, attachment conditions, destination access and payment terms in game. Plan a return or disengagement option. Record the outcome manually; do not infer successful attachment or completion from snapshot data.',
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
    from .combat_coach import BASICS,command as coach_command
    if verb=='/dogfight' and len(args)==1 and args[0].casefold() not in BASICS:
        from .fight_ask import command as fight_command   # /dogfight Gladius
        fought=fight_command(kb,args[0]) if args[0].strip() else None
        if fought is not None:return fought
    coached=coach_command(verb,args)
    if coached is not None:return coached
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
