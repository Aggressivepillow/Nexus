"""Natural spoken wording for official game action ids: v_shield_raise_level_front -> "Raising front shields".

The game lists its own action ids (snake_case), so common ones have hand-written lines and the rest are rewritten by
rule: the verb goes first as an -ing word and known abbreviations are spelled out. A line says what Nexus is doing,
never that it worked; the game's result arrives later.
"""
SPOKEN={
    'v_toggle_landing_system':'Toggling the landing gear','v_deploy_landing_system':'Lowering the landing gear',
    'v_retract_landing_system':'Raising the landing gear','v_invoke_ping':'Pinging the scanner',
    'v_ifcs_reset_gmeter_max':'Resetting the G meter','v_flightready':'Getting her flight ready',
    'v_power_on':'Powering up','v_power_off':'Powering down','v_power_toggle':'Toggling ship power',
    'v_power_toggle_shields':'Toggling shield power','v_power_toggle_thrusters':'Toggling thruster power',
    'v_lights_on':'Turning on exterior lights','v_lights_off':'Turning off exterior lights',
    'v_light_amplification_on':'Enabling night vision','v_light_amplification_off':'Disabling night vision',
    'v_power_toggle_weapons':'Toggling weapon power','v_lights':'Toggling the lights','v_lights_toggle':'Toggling the lights',
    'v_open_all_doors':'Opening all doors','v_close_all_doors':'Closing all doors','v_lock_all_doors':'Locking all doors',
    'v_door_lock_all':'Locking all doors','v_unlock_all_doors':'Unlocking all doors','v_door_unlock_all':'Unlocking all doors',
    'v_doors_cargo':'Cycling the cargo doors','v_doors_cockpit':'Cycling the cockpit door','v_eject':'Ejecting',
    'v_self_destruct':'Starting the self-destruct','v_ifcs_toggle_vtol':'Toggling VTOL',
    'v_ifcs_toggle_cruise_control':'Toggling cruise control','v_ifcs_toggle_vector_decoupling':'Toggling decoupled mode',
    'v_toggle_qdrive_engagement':'Engaging the quantum drive','v_toggle_mining_mode':'Toggling mining mode',
    'v_toggle_scm_mode':'Switching between SCM and NAV mode','v_toggle_missile_mode':'Toggling missile mode',
    'v_weapon_countermeasure_launch':'Requesting the selected countermeasure','v_weapon_launch_countermeasure':'Requesting the selected countermeasure',
    'v_weapon_countermeasure_decoy_launch':'Launching flares','v_weapon_countermeasure_noise_launch':'Launching chaff',
    'v_launch_missile':'Firing a missile','v_countermeasure_decoy_launch':'Launching decoys',
    'v_countermeasure_noise_launch':'Launching noise','v_lock_target':'Locking the target',
    'v_target_cycle_hostile_fwd':'Targeting the next hostile','v_target_cycle_hostile_back':'Targeting the previous hostile',
    'v_atc_request_landing':'Requesting landing from ATC','v_atc_request':'Calling ATC','v_gimbal_lock':'Toggling gimbal lock','v_weapon_fire':'Firing','v_attack1':'Firing','v_shield_reset_level':'Resetting the shields',
}
WORDS={'qdrive':'quantum drive','qt':'quantum','ifcs':'','v':'','vtol':'VTOL','scm':'SCM','nav':'NAV','esp':'ESP','atc':'ATC',
       'gmeter':'G meter','fwd':'forward','back':'back','prev':'previous','cw':'clockwise','ccw':'anticlockwise','mfd':'screen',
       'hud':'HUD','emp':'EMP','qed':'QED','pip':'PIP','fps':'FPS','max':'','min':'minimum','level':'','system':'',
       'decoupling':'decoupled mode','ping':'scanner ping','lights':'the lights','gear':'the landing gear'}
VERBS={'toggle':'Toggling','open':'Opening','close':'Closing','lock':'Locking','unlock':'Unlocking','deploy':'Deploying',
       'retract':'Retracting','cycle':'Cycling','reset':'Resetting','increase':'Increasing','decrease':'Decreasing',
       'raise':'Boosting','lower':'Lowering','launch':'Launching','fire':'Firing','invoke':'Activating','enable':'Enabling',
       'disable':'Disabling','request':'Requesting','engage':'Engaging','disengage':'Disengaging','activate':'Activating',
       'deactivate':'Deactivating','select':'Selecting','switch':'Switching','set':'Setting','start':'Starting','stop':'Stopping',
       'accept':'Accepting','cancel':'Cancelling','arm':'Arming','eject':'Ejecting','boost':'Boosting','focus':'Focusing',
       'trigger':'Triggering','spool':'Spooling','exit':'Exiting','enter':'Entering','zoom':'Zooming','dock':'Docking'}
SIDES=('front','back','left','right','top','bottom')


def say(action):
    """Sentence-case phrase for an action id, without a full stop."""
    action=str(action)
    if action in SPOKEN:return SPOKEN[action]
    tokens=[t for t in action.lower().split('_') if t]
    if tokens[:1]==['v']:tokens=tokens[1:]
    if tokens[:2]==['shield','raise'] and tokens[-1] in SIDES:return f'Boosting {tokens[-1]} shields'
    verb=next((t for t in tokens if t in VERBS),None)
    rest=[t for t in tokens if t!=verb]
    words=' '.join(w for w in (WORDS.get(t,t) for t in rest) if w).strip()
    if words.startswith('power ') and verb in ('increase','decrease','raise','lower','boost'):words='power to '+words[6:]
    if verb is None:return ('Triggering '+words) if words else 'Sending that'
    return (VERBS[verb]+' '+words).strip()


def lower_first(text):
    """For the second part of a joined line: "Raising the gear" -> "raising the gear" (keeps VTOL, SCM...)."""
    first,_,rest=text.partition(' ')
    return (first.lower() if not first.isupper() else first)+(' '+rest if rest else '')


def say_all(actions):
    """"Raising front shields and lowering the landing gear" for up to a few actions."""
    parts=[say(a) for a in actions]
    if not parts:return ''
    parts=[parts[0]]+[lower_first(p) for p in parts[1:]]
    return parts[0] if len(parts)==1 else ', '.join(parts[:-1])+' and '+parts[-1]
