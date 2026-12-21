"""Which display fits what the player is doing now, and when to switch to it. Pure logic, no Qt.

A scene is `live_displays.activity` plus landing, landed, hangar and ground vehicle. `Follower` turns the raw scene of
each telemetry frame into a steady one: danger and quantum travel show at once, everything else has to last a moment,
and combat stays up for a while after the last hit so the display never flips back and forth in a fight.
Hangar is read from the location names the game reports ("hangar" in one of them); that wording is unverified in game.
"""
import math
import re
from dataclasses import dataclass
from .live_displays import ACTIVITY_LABEL,ACTIVITY_TAB,activity,distance_text,eta_text,pct,quantum_phase,shield_faces

GEAR='VEHICLE_COMPONENT_DEPLOYMENT_STATE_'
SHIP_TILES=('shield_pct','hull_pct','hydrogen_fuel_pct','quantum_fuel_pct')
# Four tiles per scene. Shields and hull keep the first two places wherever they are shown, fuel the last two.
SCENE_TILES={
    'combat':('shield_pct','hull_pct','weak_side','countermeasures'),
    'landing':('speed','height','sink','gear'),
    'landed':('doors','hull_pct','hydrogen_fuel_pct','quantum_fuel_pct'),
    'quantum':('qt_progress','qt_distance','hydrogen_fuel_pct','quantum_fuel_pct'),
    'ground':('shield_pct','hull_pct','hydrogen_fuel_pct','speed'),
    'on_foot':('health','oxygen','hunger','thirst'),
    'eva':('health','oxygen','heart','temperature'),
}
SCENE_TILES['hangar']=SCENE_TILES['landed']
SCENE_TILES['downed']=SCENE_TILES['dead']=SCENE_TILES['eva']
AUTO,FIXED='auto','fixed'
PINS=('flight','combat','landing','landed','quantum','mining','salvage','ground','on_foot','eva')
MODES=(AUTO,FIXED)+PINS
RANK={'dead':4,'downed':3,'quantum':2,'combat':1}   # A higher rank shows at once; the order is strict, so two can never alternate.
HOLD={'combat':8.0,'quantum':1.5}   # Seconds a scene stays after its last frame (quantum: long enough for the arrival flash).
SETTLE=1.0;SEAT=0.5;GAP=3.0
SHAPES_BY_ROLE=(('hauler',re.compile(r'freight|cargo|transport|haul',re.I)),('industrial',re.compile(r'mining|salvage|refuel|repair|construction|industrial',re.I)),
                ('fighter',re.compile(r'fighter|interceptor|interdict|racing|bomber',re.I)))


def tab(scene):return ACTIVITY_TAB.get(scene,'ship')
def label(scene):return ACTIVITY_LABEL.get(scene,'Flight')
def tiles(scene):return SCENE_TILES.get(scene,SHIP_TILES)


def scene_of(values,life=None):
    """The scene one frame suggests, before any smoothing."""
    kind=activity(values,life)
    if kind=='quantum' and values.get('qt_state') not in ('aligning','traveling') and values.get('landed') is True:kind='flight'
    if kind!='flight':return kind
    if values.get('landed') is True:
        names=values.get('location_names') or ()
        return 'hangar' if any(isinstance(n,str) and 'hangar' in n.casefold() for n in names) else 'landed'
    if values.get('vehicle_type') in ('ground','gravlev'):return 'ground'
    return 'landing' if values.get('landing_gear') in (GEAR+'DEPLOYED',GEAR+'DEPLOYING') else 'flight'


class Follower:
    """Steady scene from raw ones. `update` is called once per frame; `current` is None until the first."""
    def __init__(self):self.reset()
    def reset(self):self.current=None;self.seen=None;self.pending=None;self.since=None;self.last=None

    def update(self,raw,now):
        gap=self.last is None or not 0<=now-self.last<=GAP;self.last=now
        if self.current is None or gap or raw==self.current:
            self.current=raw;self.seen=now;self.pending=None;return raw
        if raw!=self.pending:self.pending=raw;self.since=now
        seat=raw in ('on_foot','eva')   # Leaving the seat is a reported fact: do not hold a ship display for it.
        hold=SEAT if seat else HOLD.get(self.current,SETTLE)
        if RANK.get(raw,0)>RANK.get(self.current,0) or now-self.seen>=hold and now-self.since>=(SEAT if seat else SETTLE):
            self.current=raw;self.seen=now;self.pending=None
        return self.current


def shown(mode,scene):
    """The scene whose layout is shown: pinned, the fixed flight layout, or the followed one."""
    return mode if mode in PINS else 'flight' if mode==FIXED or scene in (None,'offline') else scene


def ship_shape(record):
    """Outline for a knowledge-base ship record by its role, or None for the general ship outline."""
    role=record.get('role') if isinstance(record,dict) else None
    return next((shape for shape,pattern in SHAPES_BY_ROLE if pattern.search(role)),None) if isinstance(role,str) else None


@dataclass(frozen=True)
class Reading:
    """One scene tile. Level 'info' is a plain reading without a judgement; `alert` False keeps it off the banner."""
    label:str
    value:str='—'
    level:str='off'
    alert:bool=True


def finite(value):return type(value) in (int,float) and math.isfinite(value) and abs(value)<1e9

def fall(value,caution,critical):return 'critical' if value<=critical else 'caution' if value<=caution else 'ok'


def reading(key,values,shield_level):
    """The extra tiles, beyond glance.TILES. `shield_level(percent)` applies the player's own shield limit."""
    get=values.get
    def info(name,number,fmt):return Reading(name,fmt.format(number),'info') if finite(number) else Reading(name)
    if key=='weak_side':
        faces=shield_faces(values)
        if len(faces)<2:return Reading('Weakest side')
        low=min(faces);return Reading('Weakest side',('Front','Back','Left','Right')[faces.index(low)]+f' {low:.0f}%',shield_level(low))
    if key=='countermeasures':
        counts=[n if type(n) is int else None for n in (get('decoy_amount'),get('noise_amount'))]
        if counts==[None,None]:return Reading('Decoys / noise')
        return Reading('Decoys / noise',' / '.join('—' if n is None else str(n) for n in counts),'caution' if 0 in counts else 'info')
    if key=='speed':return info('Speed',get('speed_raw'),'{:,.0f} m/s')
    if key=='height':   # The game only reports altitude near a planet or moon; radar height is meaningless without it.
        return info('Height',get('radar_altitude_raw') if finite(get('altitude_raw')) else None,'{:,.0f} m')
    if key=='sink':return info('Climb / sink',get('vertical_speed_indicator_raw'),'{:+,.0f} m/s')
    if key=='gear':
        state=get('landing_gear');word={GEAR+'DEPLOYED':'Down',GEAR+'DEPLOYING':'Moving',GEAR+'RETRACTING':'Moving',GEAR+'RETRACTED':'Up'}.get(state)
        return Reading('Landing gear',word,'info') if word else Reading('Landing gear')
    if key=='doors':
        word={'DOOR_OPEN_STATE_OPENED':'Open','DOOR_OPEN_STATE_CLOSED':'Closed'}.get(get('door_open_state'))
        return Reading('Doors',word,'info') if word else Reading('Doors')
    if key=='qt_progress':
        if quantum_phase(values) in ('spooling','calibrating'):
            name='Spool' if quantum_phase(values)=='spooling' else 'Calibration'
            return info(name,get('qt_spool_pct' if name=='Spool' else 'qt_calibration_pct'),'{:.0f}%')
        return Reading('Time left',eta_text(get('qt_eta_s')),'info') if finite(get('qt_eta_s')) else Reading('Time left')
    if key=='qt_distance':return Reading('Distance left',distance_text(get('qt_remaining_km')),'info') if type(get('qt_remaining_km')) in (int,float) else Reading('Distance left')
    if key in ('health','oxygen','hunger','thirst'):
        name={'health':'Health','oxygen':'Oxygen','hunger':'Food','thirst':'Water'}[key];value=pct(values,key)
        if value is None:return Reading(name)
        caution,critical={'health':(50,25),'oxygen':(40,20)}.get(key,(15,-1))   # Food and water never go critical or reach the banner:
        return Reading(name,f'{value:.0f}%',fall(value,caution,critical),key in ('health','oxygen'))   # their direction is unverified.
    if key=='heart':return info('Heart rate',get('actor_heart_rate_raw'),'{:.0f} bpm')
    if key=='temperature':return info('Body temp',get('actor_body_temperature_current'),'{:.1f} °C')
    raise ValueError('Unknown tile.')


# Spoken or typed: "combat view", "pin the landing view", "automatic view". Only "view" and "display", never "mode":
# "mining mode" is a game action. Whole phrases only.
NAMES={'flight':'flight|flying|ship','combat':'combat|fight','landing':'landing','landed':'hangar|parked|landed','quantum':'quantum|quantum travel','mining':'mining',
       'salvage':'salvage','ground':'ground vehicle|rover','on_foot':'on foot|body','eva':'eva|spacewalk'}
VERB=r"^(?:(?:show|open|pin|lock|keep|use|go to|switch to|bring up|give me)(?: me)? )?(?:the |my )?"
SAY=tuple((scene,re.compile(VERB+'(?:'+names+r') (?:view|displays?)$')) for scene,names in NAMES.items())+(
    (AUTO,re.compile(VERB+r"(?:automatic|auto) (?:view|displays?|switching)$|^(?:unpin|unlock)(?: the)? (?:view|displays?)$|^follow what i'?m doing$")),
    (FIXED,re.compile(VERB+r"fixed (?:view|displays?|tiles)$|^stop switching (?:the )?(?:views?|displays?)$")))


def mode_request(text):
    """The display mode a phrase asks for, else None. Pure."""
    from .glance import LEAD
    if not isinstance(text,str) or len(text)>80:return None
    phrase=LEAD.sub('',' '.join(text.casefold().replace('’',"'").strip().rstrip('.?!').split()),count=1)
    return next((mode for mode,pattern in SAY if pattern.match(phrase)),None)


def mode_name(mode):return 'Landing' if mode=='landing' else label(mode)

def mode_title(mode):
    return {AUTO:'Follow what I\'m doing',FIXED:'Fixed (never switch)'}.get(mode) or 'Pin: '+mode_name(mode)
