"""Ship controls cheat sheet from the player's own Star Citizen keybind files. Read-only: nothing is sent to the game.

Sources, per RSI support article 360000183328: Options > Keybindings > Advanced Controls Customization > Control
Profiles > save writes ``LIVE\\USER\\Client\\0\\Controls\\Mappings\\layout_<name>_exported.xml``. The game also keeps
the active rebinds in ``LIVE\\USER\\Client\\0\\Profiles\\default\\actionmaps.xml``. Both use
``<actionmap name=...><action name=...><rebind input="kb1_lalt+n" .../></action></actionmap>``. These files hold
your rebinds; the game's defaults live inside Data.p4k, which Nexus does not open. If you extract
``defaultProfile.xml`` yourself (for example with unp4k), choose it as the defaults file and the sheet fills in
every default key, with labels from ``global.ini`` when they can be resolved.

Untrusted input: files are size-capped, DTDs/entities are refused before parsing, names and inputs are validated,
and only the file name (never the full path) is shown. Bindings are grouped by the game's own action maps, so new or
renamed actions in a patch still appear with a readable name instead of being dropped.
"""
import html
import json
import re
import sqlite3
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

from . import safe_store

HELP='/keybind-sheet [ship] - ship controls from your exported Star Citizen keybinds (read-only)'
STATE_NAME='keybinds.json'
MAX_STATE=16*1024
MAX_XML=8*1024*1024
MAX_INI=96*1024*1024
MAX_ACTIONS=20000
MAX_FILES=50
NAME=re.compile(r'[A-Za-z0-9_.\-]{1,120}\Z')
INPUT=re.compile(r'(kb|mo|js|gp)(\d{1,2})_([A-Za-z0-9_+\-. ]{0,80})\Z')
DEVICES={'kb':'Keyboard','mo':'Mouse','js':'Joystick','gp':'Gamepad'}
SHIP_MAPS=('spaceship_','seat_general','lights_controller','turret_','vehicle_mfd','mfd_')
TITLES={'spaceship_general':'Ship systems','seat_general':'Seat and exit','lights_controller':'Lights',
        'spaceship_movement':'Flight movement','spaceship_quantum':'Quantum travel','spaceship_docking':'Landing and docking',
        'spaceship_power':'Power','spaceship_weapons':'Weapons','spaceship_missiles':'Missiles','spaceship_defensive':'Countermeasures',
        'spaceship_targeting':'Targeting','spaceship_targeting_advanced':'Targeting (advanced)','spaceship_radar':'Radar',
        'spaceship_scanning':'Scanning','spaceship_mining':'Mining','spaceship_salvage':'Salvage','spaceship_view':'Camera and view',
        'spaceship_hud':'HUD','spaceship_auto_weapons':'Automated weapons','spaceship_target_hailing':'Hailing'}
ORDER=('spaceship_general','seat_general','spaceship_movement','spaceship_power','spaceship_quantum','spaceship_docking',
       'lights_controller','spaceship_scanning','spaceship_radar','spaceship_targeting','spaceship_weapons','spaceship_missiles',
       'spaceship_defensive','spaceship_mining','spaceship_salvage')
ROLE_MAPS={'mining':('mining',),'salvage':('salvage',)}
ROLE_SHIPS={'mining':('prospector','mole','arrastra','golem','roc','orion','expanse'),
            'salvage':('vulture','reclaimer','salvation','fortune')}
KEYS={'lalt':'Left Alt','ralt':'Right Alt','lshift':'Left Shift','rshift':'Right Shift','lctrl':'Left Ctrl','rctrl':'Right Ctrl',
      'space':'Space','backspace':'Backspace','tab':'Tab','enter':'Enter','escape':'Esc','capslock':'Caps Lock','insert':'Insert',
      'delete':'Delete','home':'Home','end':'End','pgup':'Page Up','pgdn':'Page Down','up':'Up','down':'Down','left':'Left',
      'right':'Right','mwheel_up':'Wheel up','mwheel_down':'Wheel down','maxis_x':'Mouse X','maxis_y':'Mouse Y',
      'minus':'-','equals':'=','comma':',','period':'.','slash':'/','backslash':'\\','semicolon':';','apostrophe':"'",
      'lbracket':'[','rbracket':']','grave':'`'}
MODES={'double_tap':'double tap','double_tap_nonblocking':'double tap','delayed_press':'hold','delayed_press_quicker':'hold',
       'delayed_press_medium':'hold','delayed_press_long':'long hold','hold':'hold','delayed_hold':'hold','delayed_hold_long':'long hold',
       'hold_toggle':'hold or toggle','smart_toggle':'tap toggle, hold momentary','all':''}


# ---- parsing ---------------------------------------------------------------------------------------------------

def _text(raw):
    if not isinstance(raw,(bytes,bytearray)):raise ValueError('Keybind file must be read as bytes.')
    if len(raw)>MAX_XML:raise ValueError('Keybind file is larger than 8 MB.')
    if raw[:7]==b'CryXmlB':raise ValueError('This is a binary CryXML file. Convert it to text XML first (for example with unforge).')
    utf16=raw[:2] in (b'\xff\xfe',b'\xfe\xff')   # the game's built-in layouts are UTF-16
    text=raw.decode('utf-16' if utf16 else 'utf-8-sig',errors='replace')
    if re.search(r'<!\s*(DOCTYPE|ENTITY)',text,re.I):raise ValueError('Keybind file contains a DTD or entity, which Nexus refuses.')
    return text


def mode_label(attrs):
    mode=attrs.get('activationMode') or ''
    if attrs.get('multiTap')=='2':return 'double tap'
    if not NAME.match(mode):return ''
    return MODES.get(mode,mode.replace('_',' ')) if mode else ''


def parse_rebinds(raw):
    """Exported layout or actionmaps.xml -> {(map, action): {device_prefix: (input, mode)}}. Empty input means cleared."""
    root=ET.fromstring(_text(raw));out={};count=0
    for amap in root.iter('actionmap'):
        mname=amap.get('name') or ''
        if not NAME.match(mname):continue
        for action in amap.iter('action'):
            aname=action.get('name') or ''
            if not NAME.match(aname):continue
            count+=1
            if count>MAX_ACTIONS:raise ValueError('Keybind file has too many actions.')
            for rb in action.iter('rebind'):
                m=INPUT.match(rb.get('input') or '')
                if not m:continue
                device=m.group(1)+m.group(2);key=m.group(3).strip()
                out.setdefault((mname,aname),{})[device]=(key,mode_label(rb.attrib))
    return out


def parse_defaults(raw):
    """Text defaultProfile.xml -> ({(map, action): {device: (input, mode)}}, {(map, action): ui label key}).

    Defaults use attributes (keyboard="n" mouse="mouse1" joystick="button1" gamepad="a") or child elements with an
    input attribute; both are read. Device instance 1 is assumed, as in the game's own default profile."""
    root=ET.fromstring(_text(raw));binds={};labels={};count=0
    tags={'keyboard':'kb1','mouse':'mo1','joystick':'js1','gamepad':'gp1'}
    for amap in root.iter('actionmap'):
        mname=amap.get('name') or ''
        if not NAME.match(mname):continue
        for action in amap.iter('action'):
            aname=action.get('name') or ''
            if not NAME.match(aname):continue
            count+=1
            if count>MAX_ACTIONS:raise ValueError('Defaults file has too many actions.')
            key=(mname,aname);mode=mode_label(action.attrib)
            ui=action.get('UILabel') or ''
            if re.fullmatch(r'@[A-Za-z0-9_.\-]{1,120}',ui):labels[key]=ui[1:]
            for tag,device in tags.items():
                values=[action.get(tag)]+[c.get('input') for c in action if c.tag==tag]
                for v in values:
                    if isinstance(v,str) and v.strip() and re.fullmatch(r'[A-Za-z0-9_+\-.]{1,80}',v.strip()):
                        binds.setdefault(key,{})[device]=(v.strip(),mode_label(next((c.attrib for c in action if c.tag==tag),{})) or mode);break
    return binds,labels


def merge(defaults,rebinds):
    """Rebinds win per device; an empty rebind clears that device's default."""
    out={k:dict(v) for k,v in defaults.items()}
    for key,devices in rebinds.items():out.setdefault(key,{}).update(devices)
    return out


def load_labels(ini_path,keys):
    """Resolve UI label keys from global.ini. Streams the file with a size cap; returns only the keys asked for."""
    want={k.casefold() for k in keys};found={}
    if not want or not ini_path:return found
    try:
        if Path(ini_path).stat().st_size>MAX_INI:return found
        with open(ini_path,encoding='utf-8-sig',errors='replace') as fh:
            for line in fh:
                k,sep,v=line.partition('=')
                if sep and k.strip().casefold() in want:
                    v=re.sub(r'[\x00-\x1f]','',v.strip())[:80]
                    if v:found[k.strip().casefold()]=v
                    if len(found)==len(want):break
    except OSError:return {}
    return found


# ---- formatting ------------------------------------------------------------------------------------------------

def key_label(token):
    t=token.strip().casefold()
    if t in KEYS:return KEYS[t]
    if m:=re.fullmatch(r'np_(\w+)',t):return 'Numpad '+m.group(1).replace('_',' ')
    if m:=re.fullmatch(r'mouse(\d)',t):return 'Mouse '+m.group(1)
    if m:=re.fullmatch(r'button(\d{1,3})',t):return 'button '+m.group(1)
    if m:=re.fullmatch(r'hat(\d)_(up|down|left|right)',t):return f'hat {m.group(1)} {m.group(2)}'
    if re.fullmatch(r'f\d{1,2}',t):return t.upper()
    if len(t)==1:return t.upper()
    return t.replace('_',' ')


def input_label(device,key,mode='',names=None):
    """('kb1','lalt+n','double tap') -> 'Left Alt + N (double tap)'. Joysticks keep their instance number, or the
    stick's side from sticks.names_for ({'js1': 'Left stick'}) when known."""
    if not key:return 'cleared'
    prefix,num=device[:2],device[2:]
    text=' + '.join(key_label(p) for p in key.split('+') if p)
    if prefix=='js':text=f'{(names or {}).get(device) or "Joystick "+num}: {text}'
    elif prefix=='gp':text='Gamepad: '+text
    return text+(f' ({mode})' if mode else '')


def action_label(action,labels=None,key=None):
    if labels and key in labels:return labels[key]
    name=re.sub(r'^(v|vehicle|ship|ui)_','',action)
    name=name.replace('ifcs_','').replace('qdrive','quantum drive').replace('_',' ').strip()
    return name[:1].upper()+name[1:]


def section_title(mname):
    if mname in TITLES:return TITLES[mname]
    name=re.sub(r'^spaceship_','',mname).replace('_',' ')
    return name[:1].upper()+name[1:]


def ship_roles(ship,record=None):
    """Roles that unlock extra sections. From the ship name, plus any role-like text in its knowledge record."""
    text=(ship or '').casefold()
    if isinstance(record,dict):
        for field in ('role','focus','foci','career','type','description'):
            v=record.get(field)
            if isinstance(v,str):text+=' '+v.casefold()[:500]
            elif isinstance(v,list):text+=' '+' '.join(str(x).casefold()[:80] for x in v[:10])
    roles=set()
    for role,names in ROLE_SHIPS.items():
        if role in text or any(re.search(r'\b'+n+r'\b',text) for n in names):roles.add(role)
    return roles


def is_ship_map(mname):return mname.startswith(SHIP_MAPS)


def sections(binds,ship='',roles=None,labels=None,devices=('kb','mo','js','gp'),names=None):
    """Ordered [(title, [(label, [input text, ...]), ...]), ...] plus the role sections hidden for this ship."""
    roles=set(roles or ());hidden=set();groups={}
    for (mname,aname),by_device in binds.items():
        if not is_ship_map(mname):continue
        role=next((r for r,keys in ROLE_MAPS.items() if any(k in mname for k in keys)),None)
        if role and ship and role not in roles:
            hidden.add(section_title(mname));continue
        inputs=[input_label(d,k,m,names) for d,(k,m) in sorted(by_device.items()) if d[:2] in devices and k]
        if not inputs:continue
        groups.setdefault(mname,[]).append((action_label(aname,labels,(mname,aname)),inputs))
    rank={m:i for i,m in enumerate(ORDER)}
    out=[(section_title(m),sorted(rows,key=lambda r:r[0].casefold())) for m,rows in sorted(groups.items(),key=lambda kv:(rank.get(kv[0],len(ORDER)),kv[0]))]
    return out,sorted(hidden)


EMPTY_HINT=('No ship bindings found. Export your controls in game (Options > Keybindings > Advanced Controls Customization > '
            'Control Profiles > save), then reload.')
DEFAULTS_HINT=('Shows your rebinds only. Unlisted actions use the game default: check Options > Keybindings, or choose an '
               'extracted defaultProfile.xml as the defaults file.')


@dataclass
class Sheet:
    ship:str=''
    source:str=''
    groups:list=field(default_factory=list)
    hidden:list=field(default_factory=list)
    manual:tuple=()
    notes:list=field(default_factory=list)
    defaults_used:bool=False

    def headline(self):
        return f'Ship controls{" - "+self.ship if self.ship else ""} ({self.source or "no keybind file"})'


def sheet(binds,ship='',roles=None,labels=None,source='',defaults_used=False,manual=(),notes=(),names=None):
    groups,hidden=sections(binds,ship,roles,labels,names=names)
    return Sheet(ship,source,groups,hidden,tuple(manual),list(notes),defaults_used)


def render(s):
    """Plain text for the Command deck and voice-free use."""
    lines=list(s.notes)+[s.headline()+'; read-only, nothing is sent to the game.']
    if not s.defaults_used:lines.append(DEFAULTS_HINT)
    for title,rows in s.groups:
        lines+=['',title.upper()]+[f'  {label}: {" / ".join(inputs)}' for label,inputs in rows]
    if s.manual:lines+=['','YOUR NOTES (/keybind-set)']+[f'  {n}: {v}' for n,v in s.manual]
    if not s.groups and not s.manual:lines.append(EMPTY_HINT)
    if s.hidden:lines+=['','Hidden for this ship: '+', '.join(s.hidden)+'.']
    return '\n'.join(lines)


def render_html(s,columns=3):
    """Large, column-packed HTML for a second monitor. Every value is escaped."""
    esc=html.escape;cells=[]
    for title,rows in s.groups+([('Your notes',[(n,[v]) for n,v in s.manual])] if s.manual else []):
        body=''.join(f'<tr><td class="a">{esc(label)}</td><td class="k">{esc(" / ".join(inputs))}</td></tr>' for label,inputs in rows)
        cells.append((f'<h3>{esc(title)}</h3><table>{body}</table>',len(rows)+2))
    columns=max(1,min(4,int(columns)));per=[[] for _ in range(columns)];sizes=[0]*columns
    for cell,weight in cells:   # greedy: next section goes to the shortest column
        i=sizes.index(min(sizes));per[i].append(cell);sizes[i]+=weight
    grid='<table width="100%"><tr>'+''.join(f'<td valign="top" width="{100//columns}%">{"".join(col)}</td>' for col in per)+'</tr></table>'
    notes=''.join(f'<p class="n">{esc(n)}</p>' for n in s.notes)
    hint='' if s.defaults_used else f'<p class="n">{esc(DEFAULTS_HINT)}</p>'
    empty='' if cells else f'<p>{esc(EMPTY_HINT)}</p>'
    hidden=f'<p class="n">Hidden for this ship: {esc(", ".join(s.hidden))}.</p>' if s.hidden else ''
    return (f'<h2>{esc(s.headline())}</h2>{notes}{grid if cells else empty}{hidden}{hint}')


# ---- files and state -------------------------------------------------------------------------------------------

def _child(parent,name):
    """Case-insensitive child lookup (Windows ignores case; tests run on Linux)."""
    try:
        for entry in Path(parent).iterdir():
            if entry.name.casefold()==name.casefold():return entry
    except OSError:pass
    return None


def _walk(base,*parts):
    p=Path(base)
    for part in parts:
        p=_child(p,part)
        if p is None:return None
    return p


def find_sources(live):
    """Exported layouts (newest first), then the active actionmaps.xml. Paths, newest first, capped."""
    if not live:return []
    found=[]
    mappings=_walk(live,'user','client','0','controls','mappings')
    if mappings is not None:
        try:found=[e for e in mappings.iterdir() if e.suffix.casefold()=='.xml' and e.is_file()][:MAX_FILES*4]
        except OSError:found=[]
    active=_walk(live,'user','client','0','profiles','default','actionmaps.xml')
    if active is not None and active.is_file():found.append(active)
    def stamp(p):
        try:return p.stat().st_mtime
        except OSError:return 0
    return sorted(found,key=stamp,reverse=True)[:MAX_FILES]


def read_state(data_dir):
    """Saved choices. Raises OSError when the file exists but can't be read, so a save never drops the other choice."""
    value=safe_store.read(Path(data_dir)/STATE_NAME,limit=MAX_STATE)
    return {k:v for k,v in value.items() if k in ('file','defaults') and isinstance(v,str) and len(v)<=400}


def load_state(data_dir):
    try:return read_state(data_dir)
    except OSError:return {}


def set_option(data_dir,key,value):
    if key not in ('file','defaults'):raise ValueError('Unknown keybind option.')
    state=read_state(data_dir)
    if value:
        p=Path(str(value))
        if p.suffix.casefold()!='.xml' or not p.is_file():raise ValueError('Choose an .xml keybind file.')
        state[key]=str(p)
    else:state.pop(key,None)
    safe_store.write(Path(data_dir)/STATE_NAME,json.dumps(state,indent=1),limit=MAX_STATE)
    return state


_CACHE={}


def _parsed(path,parser):
    """Parse a file once per (path, size, mtime) so the window can re-render on ship changes without re-reading."""
    p=Path(path);st=p.stat()
    if st.st_size>MAX_XML:raise ValueError('Keybind file is larger than 8 MB.')
    key=(str(p),st.st_size,st.st_mtime_ns,parser.__name__)
    if key not in _CACHE:
        with open(p,'rb') as fh:raw=fh.read(MAX_XML+1)
        if len(_CACHE)>=8:_CACHE.clear()
        _CACHE[key]=parser(raw)
    return _CACHE[key]


def game_dir(data_dir):
    from . import starstrings
    live,_=starstrings.resolve_game_dir(starstrings.load_state(data_dir))
    return live


def build(data_dir,ship='',record=None,live=None,manual=(),*,only=()):
    """Read the chosen or newest keybind file (plus optional defaults) into a Sheet. Bad files become notes, never errors."""
    state=load_state(data_dir);live=live if live is not None else game_dir(data_dir)
    path=Path(state['file']) if state.get('file') and Path(state['file']).is_file() else next(iter(find_sources(live)),None)
    rebinds={};source='';notes=[];names={}
    if path is not None:
        try:rebinds=_parsed(path,parse_rebinds);source=path.name[:80]
        except (OSError,ValueError,ET.ParseError) as exc:notes.append(f'Keybind file not read: {exc if isinstance(exc,ValueError) else type(exc).__name__}.')
        from . import sticks
        try:names=sticks.names_for(_parsed(path,sticks.joysticks),sticks.load_state(data_dir).get('left_key',''))
        except (OSError,ValueError):names={}
    defaults,label_keys={},{}
    if state.get('defaults'):
        try:defaults,label_keys=_parsed(state['defaults'],parse_defaults)
        except (OSError,ValueError,ET.ParseError) as exc:notes.append(f'Defaults file not read: {exc if isinstance(exc,ValueError) else type(exc).__name__}.')
    if only:
        bindings={k:v for k,v in merge(defaults,rebinds).items() if k[1] in only}
        return sheet(bindings,names=names)
    labels={}
    if label_keys and live:
        from .starstrings import target_ini
        ini=target_ini(live)
        try:st=ini.stat();ckey=('labels',str(ini),st.st_size,st.st_mtime_ns,frozenset(label_keys.values()))
        except OSError:ckey=None
        resolved=_CACHE.get(ckey) if ckey else None
        if resolved is None:
            resolved=load_labels(ini,set(label_keys.values()))
            if ckey:_CACHE[ckey]=resolved
        labels={k:resolved[v.casefold()] for k,v in label_keys.items() if v.casefold() in resolved}
    return sheet(merge(defaults,rebinds),ship,ship_roles(ship,record),labels,source,bool(defaults),manual,notes,names)


def launch_hint(data_dir,kind):
    """Read the local control profile for an exact launch binding. Never substitute a burst, toggle or panic action."""
    from .ship_commands import ACTIONS
    try:controls=build(data_dir,only=ACTIONS[kind])
    except (OSError,ValueError):controls=None
    if controls:
        for _,items in controls.groups:
            for _,inputs in items:
                if inputs:return 'Your saved binding is '+inputs[0][:100]+'.'
    return 'Check Countermeasures under Keybindings in the game.'


def declared_ship(kb):
    with kb.connect() as db:
        db.execute('CREATE TABLE IF NOT EXISTS preferences (key TEXT PRIMARY KEY, value TEXT NOT NULL)')
        row=db.execute("SELECT value FROM preferences WHERE key='ship'").fetchone()
    return row[0][:80] if row else ''


def ship_record(kb,ship):
    if not ship:return None
    try:
        from .gameplay import named
        return named(kb,'ships',ship)
    except (ValueError,sqlite3.Error):return None


def manual_notes(kb):
    from .player_tools import player_records
    try:rows=player_records(kb,'keybind')
    except sqlite3.Error:return ()
    return tuple((str(n)[:80],str(v)[:80]) for n,v in rows[:100]) if isinstance(rows,list) else ()


def command(kb,verb,args):
    if verb!='/keybind-sheet':return None
    if len(args)>1:raise ValueError('Use /keybind-sheet or /keybind-sheet ship name.')
    from .core import DATA
    ship=(args[0].strip() if args else declared_ship(kb))[:80]
    return render(build(DATA,ship,ship_record(kb,ship),manual=manual_notes(kb)))
