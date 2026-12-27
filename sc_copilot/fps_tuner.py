"""Finding the graphics settings with the best frame rate on this PC (owner request 2026-12-26).

Only the values already in the game's own settings file (attributes.xml, what Options > Graphics saves) are changed, and only
while the game is closed. Nothing is sent to the game: the player starts it and plays, Nexus reads the frame rate the game's
telemetry reports, and after the player closes it writes the next combination. One setting is tried at a time; it stays
changed only when the frame rate is clearly better, so the picture is not made worse for nothing.
"""
import re
from pathlib import Path

from . import safe_store
from .keybinds import _walk

STATE_NAME='fps_tuner.json'
MAX_FILE=8*1024*1024
WARMUP=120          # seconds of frame rate ignored while the place loads
MEASURE=180         # seconds then measured
MIN_SAMPLES=30
LIVE_TIMES=(15,60,15)   # live test: seconds ignored after "measure now", seconds measured, fewest readings
GAIN=0.03           # a change stays only when it is at least this much faster; smaller differences are play-to-play noise
LEVELS={'1':'Low','2':'Medium','3':'High','4':'Very high'}
SWITCH={'0':'Off','1':'On'}
# In the order they are tried: the ones that usually cost the most first. Names as the game saves them (read from the owner's
# own file, 2026-12-26).
KNOWN={
    'SysSpec_PlanetVolumetricClouds':('Planet clouds',LEVELS),
    'SysSpec_GasCloud':('Gas clouds',LEVELS),
    'SysSpec_ObjectViewDistance':('Object view distance',LEVELS),
    'SysSpec_ObjectDetail':('Object detail',LEVELS),
    'SysSpec_ShadowMaps':('Shadows',LEVELS),
    'SysSpec_ShadowScreenSpace':('Screen space shadows',LEVELS),
    'SysSpec_Fog':('Fog',LEVELS),
    'SysSpec_PlanetScatter':('Planet scatter',LEVELS),
    'SysSpec_Shading':('Shading',LEVELS),
    'SysSpec_PostProcessing':('Post processing',LEVELS),
    'SysSpec_Particles':('Particles',LEVELS),
    'SysSpec_WaterSim':('Water',LEVELS),
    'SysSpec_WaterCaustics':('Water caustics',LEVELS),
    'SysSpec_PlanetTerrainVirtualTextures':('Terrain textures',LEVELS),
    'SysSpec_TextureQuality':('Texture quality',LEVELS),
    'SysSpec_TextureDetail':('Texture detail',LEVELS),
    'SysSpec_TextureGround':('Ground textures',LEVELS),
    'SysSpec_TextureFiltering':('Texture filtering',LEVELS),
    'SysSpec_VideoComms':('Video calls',LEVELS),
    'VSync':('VSync',SWITCH),
    'MotionBlur':('Motion blur',SWITCH),
    'ChromaticAberration':('Chromatic aberration',SWITCH),
    'FilmGrain':('Film grain',SWITCH),
}
# The game's numbers for these have no known meaning here, so only values the player has picked in the game are ever tried.
NAMED={'Upscaling':'Upscaling','UpscalingTechnique':'Upscaling method'}
# Never offered as learned settings: not about frame rate, only make sense in pairs, or Nexus and the game depend on them.
NOT_GRAPHICS=re.compile(r'Audio|Video(?!Comms)|Track|Tobii|Sensitivity|LookAhead|Telemetry|Flight|Weapon|Turret|Pilot|Aim|Input|Crosshair|Overscan|Shake|GForce|Zoom|Speed|FOV|Width|Height|Resolution|Window|AutoDetect|HDR|AspectModifier|^SysSpec$')
ATTR=re.compile(rb'(<Attr\s+name="([A-Za-z0-9_.\-]{1,80})"\s+value=")([^"<>]{0,80})(")')
NUMBER=re.compile(r'\d{1,3}(?:\.\d{1,4})?')


def settings_file(live):
    return _walk(live,'user','client','0','profiles','default','attributes.xml') if live else None


def _bytes(path):
    with Path(path).open('rb') as stream:data=stream.read(MAX_FILE+1)
    if len(data)>MAX_FILE:raise ValueError('The game settings file is unexpectedly large; not touched.')
    return data


def read(path):
    """{name: value} for every saved setting."""
    out={m[2].decode('ascii'):m[3].decode('utf-8','replace') for m in ATTR.finditer(_bytes(path))}
    if not out:raise ValueError('No settings found in the game settings file. Start the game once, change any graphics option and close it.')
    return out


def changed(data,changes):
    """data with these values put in; every other byte stays. Settings the file doesn't have are never added."""
    def put(match):
        value=changes.get(match[2].decode('ascii'))
        if value is None:return match[0]
        if not NUMBER.fullmatch(value):raise ValueError('Not a setting value.')
        return match[1]+value.encode('ascii')+match[4]
    return ATTR.sub(put,data)


def write(path,changes):
    """Put the values into the settings file in one step. The caller makes sure the game is closed and a copy exists."""
    from .starstrings import _atomic_write
    data=_bytes(path);new=changed(data,changes)
    if new!=data:_atomic_write(path,new)


def load(data_dir):
    try:return safe_store.read(Path(data_dir)/STATE_NAME,limit=256*1024)
    except OSError:return {}


def save(data_dir,state):
    import json
    safe_store.write(Path(data_dir)/STATE_NAME,json.dumps(state),limit=256*1024)


def learn(seen,values):
    """Remember each value a setting has had. A setting the player changes in the game's menu (upscaling, say) has had two,
    and can then be tried here without Nexus having to know its name beforehand."""
    for name,value in values.items():
        if not NUMBER.fullmatch(value):continue
        had=seen.setdefault(name,[])
        if value not in had and len(had)<8:had.append(value)
    return seen


def tunable(values,seen):
    """[(name, label, {value: words})] that can be picked here: the known ones in the file, then ones learned from the player."""
    out=[]
    for name,(label,words) in KNOWN.items():
        if name not in values:continue
        choices=dict(words)
        if values[name] not in choices:choices[values[name]]=values[name]
        out.append((name,label,choices))
    for name,had in seen.items():
        if name in KNOWN or name not in values or not 2<=len(had)<=6 or NOT_GRAPHICS.search(name):continue
        out.append((name,NAMED.get(name,name),{v:v for v in sorted(set(had)|{values[name]},key=float)}))
    return out


def candidates(name,current,choices):
    """What is worth trying instead of the current value."""
    if name in KNOWN:
        lowest=next(iter(KNOWN[name][1]))
        return [lowest] if current!=lowest else []
    return [v for v in choices if v!=current]


def plan(values,seen,picked):
    """A new run over the picked settings."""
    queue=[];original={}
    for name,_,choices in tunable(values,seen):
        if name not in picked:continue
        found=candidates(name,values[name],choices)
        if found:original[name]=values[name];queue+=[[name,v] for v in found]
    if not queue:raise ValueError('Nothing to try: the ticked settings are already at their fastest.')
    return {'original':original,'best':dict(original),'best_fps':None,'queue':queue,'trial':None,'total':len(queue)+1,'results':[]}


def wanted(run):
    """The values the settings file should hold for the test in hand (the best so far plus the one change)."""
    out=dict(run['best'])
    if run['trial']:out[run['trial'][0]]=run['trial'][1]
    return out


def record(run,fps,reverted=False):
    """Note this test's frame rate and move on. True while there is another test."""
    trial=run['trial'];kept=False
    if trial is None:run['best_fps']=fps
    elif not reverted and fps>=run['best_fps']*(1+GAIN):run['best'][trial[0]]=trial[1];run['best_fps']=fps;kept=True
    run['results'].append({'name':trial[0] if trial else None,'value':trial[1] if trial else None,'fps':round(fps,1),'kept':kept,'reverted':bool(reverted)})
    if not run['queue']:return False
    run['trial']=run['queue'].pop(0);return True


# ---- live test: one launch, the player changes the settings in the game's menu, Nexus only measures -----------

SPOKEN={'measure':('measure','measure now','ready to measure','ready'),'skip':('skip','skip this one','skip that one'),
        'finish':('finish the test','stop the test','end the test')}


def spoken(text):
    """'measure', 'skip' or 'finish' when the whole sentence asks for it, else None. Only listened for during a live test."""
    if not isinstance(text,str) or len(text)>40:return None
    phrase=' '.join(text.casefold().replace(',',' ').split()).rstrip('.!?')
    return next((what for what,said in SPOKEN.items() if phrase in said),None)


def live_plan(values,seen,picked):
    """What to suggest changing, most useful first. Upscaling comes first: its choices have no known numbers."""
    try:queue=plan(values,seen,[n for n in picked if n not in NAMED])['queue']
    except ValueError:queue=[]
    return {'suggest':[f'{title}: a different choice' for title in NAMED.values()]+[label(*step) for step in queue],
            'best_fps':None,'results':[]}


def live_record(test,what,fps):
    """Note one measurement. True when the change should stay."""
    first=test['best_fps'] is None
    kept=not first and fps>=test['best_fps']*(1+GAIN)
    if first or kept:test['best_fps']=fps
    test['results'].append({'what':None if first else what,'fps':round(fps,1),'kept':kept})
    return kept


def live_line(result):
    if result['what'] is None:return f'Your settings as they were: {result["fps"]:g} FPS'
    return f'{result["what"]}: {result["fps"]:g} FPS ({"keep it" if result["kept"] else "put it back"})'


class Sampler:
    """Frame rate readings for one test."""
    def __init__(self,warmup=WARMUP,measure=MEASURE,least=MIN_SAMPLES):
        self.warmup=warmup;self.measure=measure;self.least=least;self.first=None;self.values=[];self.last=None

    def add(self,now,fps):
        if not isinstance(fps,(int,float)) or not 1<=fps<=1000:return
        if self.first is None:self.first=now
        if now-self.first>=self.warmup:self.values.append(float(fps));self.last=now

    def left(self,now):
        """Seconds still needed; None before the first reading."""
        return None if self.first is None else max(0,round(self.first+self.warmup+self.measure-now))

    def done(self):
        return len(self.values)>=self.least and self.last-self.first>=self.warmup+self.measure

    def score(self):
        ordered=sorted(self.values);return ordered[len(ordered)//2]


def label(name,value):
    title,words=KNOWN.get(name,(NAMED.get(name,name),{}))
    return f'{title}: {words.get(value,value)}'


def line(result):
    what=label(result['name'],result['value']) if result['name'] else 'Your settings as they were'
    note='' if not result['name'] else ' (the game put it back)' if result['reverted'] else ' (kept)' if result['kept'] else ' (no clear gain)'
    return f'{what}: {result["fps"]:g} FPS{note}'
