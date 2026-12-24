"""Glanceable second-monitor readout: fixed tiles and one alert level from the latest telemetry frame.

Pure logic (no Qt) so it is unit tested; `glance_qt.GlanceStrip` renders it. Levels are never colour-only:
every tile and the banner also carry a word (OK, CAUTION, CRITICAL, NO SIGNAL, OFF).
"""
import math
import re
from dataclasses import dataclass
from .condition_events import THRESHOLDS
from .fuel_advisor import LOW as FUEL_LOW,CRITICAL as FUEL_CRITICAL
from .flight_fields import ANNUNCIATORS

LEVELS=('off','stale','ok','caution','critical')   # ascending severity for the banner
WORDS={'off':'OFF','stale':'NO SIGNAL','ok':'OK','caution':'CAUTION','critical':'CRITICAL'}
# The flight layout. Other scenes swap tiles (situations.SCENE_TILES), but these four always count towards the banner.
TILES=(('shield_pct','Shields'),('hull_pct','Hull'),('hydrogen_fuel_pct','H2 fuel'),('quantum_fuel_pct','QT fuel'))
DEFAULT_LIMITS={**THRESHOLDS,'hydrogen_fuel_pct':FUEL_LOW,'quantum_fuel_pct':FUEL_LOW}
URGENT_LIGHTS=frozenset(('hit','missile','proximity'))   # incoming-fire and collision lights are always critical
MAX_LIGHTS=4
# Glance view text size: scales with the window width, times the user's size step (Smaller/Larger, window.ini).
SCALES=(0.75,1.0,1.25,1.5,1.75,2.0)


@dataclass(frozen=True)
class Tile:
    key:str
    label:str
    value:str
    level:str   # one of LEVELS, or 'info' for a plain reading without a judgement
    alert:bool=True   # False: never raises the banner


@dataclass(frozen=True)
class Readout:
    level:str
    headline:str
    ship:str
    tiles:tuple
    warnings:tuple   # (name, level) for lit annunciators, most severe first
    crime:object=None   # CrimeStat from the latest frame, or None when the game has not said

    @property
    def word(self):return WORDS[self.level]


def worst(levels):
    return max(levels,key=LEVELS.index,default='ok')


def percent_level(key,value,limits):
    """Caution at the user's warning limit; critical at half of it (shields/hull) or the fuel reserve."""
    limit=limits.get(key,DEFAULT_LIMITS[key])
    critical=FUEL_CRITICAL if key in ('hydrogen_fuel_pct','quantum_fuel_pct') else limit/2
    if value<=critical:return 'critical'
    if value<=limit:return 'caution'
    return 'ok'


def number(value):
    return type(value) in (int,float) and math.isfinite(value) and 0<=value<=100


def lit(values):
    out=[]
    for name in ANNUNCIATORS.values():
        state=values.get('warning_'+name)
        if not isinstance(state,str):continue
        if '_MAJOR_' in state or name in URGENT_LIGHTS and '_MINOR_' in state:out.append((name,'critical'))
        elif '_MINOR_' in state:out.append((name,'caution'))
    out.sort(key=lambda item:-LEVELS.index(item[1]))
    return tuple(out)


def text_sizes(width,large,scale=1.0):
    """Pixel sizes (value, label, word, banner) for the tiles. Normal view grows on wide monitors; glance view grows with the
    window width (about 4.5% of it, 44 to 110 px) and the user's size step, capped at 200 px."""
    scale=scale if type(scale) in (int,float) and SCALES[0]<=scale<=SCALES[-1] else 1.0
    width=width if type(width) is int and width>0 else 0
    if not large:
        # Reserve space for the chat on smaller displays. Keep the dedicated glance scale separate.
        step=max(0,min(8,(width-1000)//150))
        return {'value':30+2*step,'label':15+min(step,6),'word':13+step,'banner':18+step}
    value=max(24,min(200,round(max(44,min(110,width*0.045))*scale)))
    return {'value':value,'label':max(13,value//2),'word':max(13,value//3),'banner':max(22,value//2)}


def step_scale(scale,direction):
    """Next size step up (direction>0) or down, staying inside SCALES."""
    index=SCALES.index(scale) if scale in SCALES else SCALES.index(1.0)
    return SCALES[max(0,min(len(SCALES)-1,index+(1 if direction>0 else -1)))]


def readout(status,values,fresh,limits=None,scene='flight'):
    """Build the readout from `LiveState.snapshot()`; `limits` are the user's HUD warning limits and `scene` picks the tiles.
    The banner always watches shields, hull and fuel, also while the scene shows other tiles."""
    from .situations import reading,tiles as scene_tiles
    names=dict(TILES)
    limits=DEFAULT_LIMITS if limits is None else limits
    status=status if isinstance(status,str) and status else 'Not connected'
    if not fresh or not values:
        receiving=status=='Receiving frames'
        level='stale' if receiving else 'off'
        headline='No fresh telemetry for 3 s; check the game is focused and telemetry is on.' if receiving else status[:120] if status.startswith('Telemetry') else 'Telemetry: '+status[:120]
        return Readout(level,headline,'',tuple(Tile(k,names.get(k) or reading(k,{},None).label,'—',level) for k in scene_tiles(scene)),())
    ship=values.get('ship_class')
    on_foot=not any(isinstance(k,str) and k.startswith(('shield','hull','hydrogen','quantum')) for k in values)
    ship=ship[:60] if isinstance(ship,str) and ship else 'On foot' if on_foot else 'Ship'
    ship_tiles={}
    for key,label in TILES:
        value=values.get(key)
        ship_tiles[key]=Tile(key,label,f'{value:.0f}%',percent_level(key,value,limits)) if number(value) else Tile(key,label,'—','off')
    tiles=[]
    for key in scene_tiles(scene):
        if key in ship_tiles:tiles.append(ship_tiles[key]);continue
        r=reading(key,values,lambda value:percent_level('shield_pct',value,limits))
        tiles.append(Tile(key,r.label,r.value,r.level,r.alert))
    watched=[*ship_tiles.values(),*(t for t in tiles if t.key not in ship_tiles and t.alert)]
    warnings=lit(values)
    # P25: in play-test the game lit minor (amber) shields and weapons lamps with shields at 100%, which turned the
    # banner CAUTION. A minor weapons light, or a minor shields light while the shield percentage is fine, now stays on
    # the lights tile as a note but no longer raises the banner. Other minor lights and all major lights still do.
    shields_ok=ship_tiles['shield_pct'].level=='ok'
    note=lambda name,lvl:lvl=='caution' and (name=='weapons' or name=='shields' and shields_ok)
    level=worst([t.level for t in watched if t.level not in ('off','info')]+[lvl for name,lvl in warnings if not note(name,lvl)])
    alerts=[f'{t.label} {t.value}' for t in watched if t.level in ('caution','critical')]
    alerts+=[name.replace('_',' ').upper()+(' light (minor)' if lvl=='caution' else ' light') for name,lvl in warnings[:MAX_LIGHTS]]
    if len(warnings)>MAX_LIGHTS:alerts.append(f'+{len(warnings)-MAX_LIGHTS} more')
    headline=ship+'  ·  '+(', '.join(alerts) if alerts else 'all monitored systems nominal')   # the badge carries the level word
    crime=values.get('crime_stat')
    return Readout(level,headline,ship,tuple(tiles),warnings,crime if type(crime) is int else None)


# Spoken or typed view changes, so glance view works while the game has focus (play-test P02). Whole phrases only.
LEAD=re.compile(r"^(?:(?:hey |ok |okay )?(?:nexus|copilot|co-pilot)[, ]+)?(?:please |can you |could you )*")
VIEW=(('on',re.compile(r"^(?:(?:show|open|start|enter|go to|switch to|turn on|bring up|give me)(?: me)? )?(?:the )?glance (?:view|mode)(?: on)?$|^switch (?:on )?(?:the )?glance (?:view|mode)(?: on)?$")),
      ('off',re.compile(r"^(?:close|exit|leave|hide|stop|turn off|switch off)(?: the)? glance (?:view|mode)$|^glance (?:view|mode) off$|^turn (?:the )?glance (?:view|mode) off$"
                        r"|^(?:(?:show|open|go to|go back to|switch to|switch back to|back to|return to)(?: me)? )?(?:the )?(?:normal|full|standard) view$")),
      ('bigger',re.compile(r"^(?:make|turn) (?:the |my )?(?:glance )?(?:tiles?|numbers|view) (?:bigger|larger)$|^(?:bigger|larger) (?:glance )?(?:tiles|numbers)$")),
      ('smaller',re.compile(r"^(?:make|turn) (?:the |my )?(?:glance )?(?:tiles?|numbers|view) smaller$|^smaller (?:glance )?(?:tiles|numbers)$")))


def view_request(text):
    """'on', 'off', 'bigger' or 'smaller' for a glance-view phrase, else None. Pure."""
    if not isinstance(text,str) or len(text)>80:return None
    phrase=LEAD.sub('',' '.join(text.casefold().strip().rstrip('.?!').split()),count=1)
    return next((kind for kind,pattern in VIEW if pattern.match(phrase)),None)
