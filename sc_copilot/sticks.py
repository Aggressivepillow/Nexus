"""Flight stick order (js1 / js2) from the player's own Star Citizen keybind files. Read-only toward the game.

Star Citizen numbers joysticks js1, js2... in the order Windows lists them, so with two sticks plugged in the left and
right stick can trade places between sessions. Bindings follow the number, not the stick, which reverses the controls.

Both the exported layout (``Controls\\Mappings\\layout_<name>_exported.xml``) and the game's active profile
(``Profiles\\default\\actionmaps.xml``) record which product was at each number:
``<options type="joystick" instance="1" Product=" VKBsim Gladiator EVO R  {0200231D-0000-0000-0000-504944564944}"/>``.
The GUID's first 8 hex digits are the USB product id then the vendor id (231D is VKB). Nexus compares the two files
and the player's chosen left stick to tell whether the order changed.

Fixes, both started by the player:
- The game's own console command ``pp_resortdevices joystick 1 2`` (press the ~ key in the Universe or Arena
  Commander). Nexus only copies the text; it never types into the game.
- A corrected copy of the exported layout with js1 and js2 swapped, saved as a new file that the player imports in
  Options > Keybindings > Control Profiles. Nexus never overwrites a file and never writes actionmaps.xml.
"""
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

HELP='/sticks - which flight stick is js1 and js2, and whether they are swapped (read-only)'
STATE_NAME='sticks.json'
MAX_STICKS=8
VKB_VID='231D'
GUID=re.compile(r'\{([0-9A-Fa-f]{4})([0-9A-Fa-f]{4})-0000-0000-0000-504944564944\}')
OPTIONS=re.compile(r'<options\b[^>]*>',re.S)
ATTR=re.compile(r'([A-Za-z_:][\w:.\-]*)\s*=\s*"([^"]*)"')
LEFT=re.compile(r'(?<![A-Za-z0-9])(l|lh|left|lefthand)(?![A-Za-z0-9])',re.I)
RIGHT=re.compile(r'(?<![A-Za-z0-9])(r|rh|right|righthand)(?![A-Za-z0-9])',re.I)
VENDORS={VKB_VID:'VKB','044F':'Thrustmaster','06A3':'Logitech/Saitek','0738':'Mad Catz/Saitek','3344':'Virpil',
         '046D':'Logitech','1234':'vJoy'}
STATUS_TEXT={'ok':'Sticks in the expected order.','swapped':'Sticks are swapped.','same':'Both sticks report the same name.',
             'unknown':'Not enough information yet.','none':'No joysticks found in your keybind files.'}


@dataclass(frozen=True)
class Stick:
    instance:int
    name:str
    vid:str=''
    pid:str=''
    side:str=''          # 'left', 'right' or '' when the name does not say

    @property
    def key(self):
        """Stable identity: USB ids plus the product name (VKB sticks can share ids when configured alike)."""
        return f'{self.vid}:{self.pid}:{self.name.casefold()}'

    @property
    def js(self):return f'js{self.instance}'

    def label(self,side=''):
        side=side or self.side
        vendor=VENDORS.get(self.vid,'')
        ids=f'{vendor+" " if vendor else ""}VID {self.vid} PID {self.pid}' if self.vid else 'no USB id'
        return f'{self.js}: {self.name or "unnamed joystick"}{" ("+side+" stick)" if side else ""} [{ids}]'


def parse_product(text):
    """' VKBsim Gladiator EVO R  {0200231D-...-504944564944}' -> ('VKBsim Gladiator EVO R', '231D', '0200')."""
    text=text if isinstance(text,str) else ''
    m=GUID.search(text)
    name=re.sub(r'[\x00-\x1f\x7f]','',(text[:m.start()] if m else text)).strip()
    name=re.sub(r'\s+',' ',name)[:80]
    return (name,m.group(2).upper(),m.group(1).upper()) if m else (name,'','')


def side_of(name):
    """Left/right from the product name: VKB names end in L/R (e.g. 'Gladiator EVO L SEM'), others say LH/Left."""
    text=re.sub(r'[\-_]',' ',name or '')
    left,right=bool(LEFT.search(text)),bool(RIGHT.search(text))
    return 'left' if left and not right else 'right' if right and not left else ''


def _decode(raw):
    from .keybinds import _text
    return _text(raw)


def joysticks(raw):
    """Joystick instances recorded in a layout or actionmaps.xml, sorted by number. Untrusted input: bounded."""
    text=_decode(raw);out={}
    for tag in OPTIONS.findall(text):
        attrs=dict(ATTR.findall(tag))
        if attrs.get('type','').casefold()!='joystick':continue
        try:n=int(attrs.get('instance',''))
        except ValueError:continue
        if not 1<=n<=16 or n in out:continue
        name,vid,pid=parse_product(attrs.get('Product',''))
        out[n]=Stick(n,name,vid,pid,side_of(name))
        if len(out)>=MAX_STICKS:break
    return [out[k] for k in sorted(out)]


def bind_counts(raw):
    """How many bindings each joystick number carries, e.g. {'js1': 42, 'js2': 37}."""
    from .keybinds import parse_rebinds
    counts={}
    for devices in parse_rebinds(raw).values():
        for device,(key,_) in devices.items():
            if device.startswith('js') and key:counts[device]=counts.get(device,0)+1
    return counts


# ---- the check -------------------------------------------------------------------------------------------------

@dataclass
class Check:
    status:str='none'
    active:list=field(default_factory=list)      # sticks in the game's current profile (actionmaps.xml)
    layout:list=field(default_factory=list)      # sticks in the exported layout the player built
    swap:tuple=()                                # (a, b) instance numbers to swap
    reason:str=''
    left_key:str=''

    @property
    def swapped(self):return self.status=='swapped'


def _pair(mapping):
    """{layout instance: active instance} -> the single (a, b) swap when exactly two sticks moved, else ()."""
    moved=sorted(k for k,v in mapping.items() if k!=v)
    if len(moved)==2 and mapping[moved[0]]==moved[1] and mapping[moved[1]]==moved[0]:return tuple(moved)
    return ()


def check(active,layout=(),left_key='',left_js=0):
    """Compare the game's current order with the layout and the player's left stick choice.

    active: sticks from actionmaps.xml; layout: sticks from the exported layout; left_key: Stick.key the player marked
    as the left stick (or '' to use the name); left_js: the js number the left stick should have (0: from the layout)."""
    active,layout=list(active),list(layout)
    result=Check(active=active,layout=layout,left_key=left_key)
    sticks=active or layout
    if not sticks:return result
    keys=[s.key for s in sticks]
    if len(set(keys))<len(keys):
        result.status='same'
        result.reason=('Two sticks report the same name and USB id, so Nexus (and the game) cannot tell them apart. '
                       'Give each stick its own name or product id in the maker\'s tool (for VKB: VKBDevCfg), then re-export.')
        return result
    by_key={s.key:s for s in active}
    if active and layout and all(s.key in by_key for s in layout):
        mapping={s.instance:by_key[s.key].instance for s in layout}
        if all(k==v for k,v in mapping.items()):
            left=next((s for s in active if s.key==left_key),None) if left_js else None
            if left is not None and left.instance!=left_js:   # the layout itself was exported in the unwanted order
                result.status='swapped';result.swap=tuple(sorted((left.instance,left_js)))
                result.reason=f'Your left stick ({left.name}) is js{left.instance}, but you want it as js{left_js}.'
                return result
            result.status='ok';result.reason='Each stick has the same js number as in your exported layout.'
        else:
            result.status='swapped';result.swap=_pair(mapping)
            moved='; '.join(f'{s.name} was js{s.instance}, now js{mapping[s.instance]}' for s in layout if mapping[s.instance]!=s.instance)
            result.reason=f'Compared with your exported layout: {moved}.'
        return result
    left=next((s for s in sticks if (s.key==left_key if left_key else s.side=='left')),None)
    if left is None or len(active)<2:
        result.reason=('Export your controls once with both sticks plugged in, or mark which stick is your left one.'
                       if len(sticks)>=2 else 'Only one joystick is recorded.')
        result.status='unknown';return result
    want=left_js or next((s.instance for s in layout if s.key==left.key),0)
    now=next((s.instance for s in active if s.key==left.key),0)
    if not want:
        result.status='unknown';result.reason=f'Your left stick ({left.name}) is js{now or "?"}. Choose which number it should have, or export your controls once.'
        return result
    if not now:
        result.status='unknown';result.reason='Your left stick is not in the game\'s current profile.';return result
    if now==want:
        result.status='ok';result.reason=f'Your left stick ({left.name}) is js{now} as expected.'
    else:
        result.status='swapped';result.swap=tuple(sorted((now,want)))
        result.reason=f'Your left stick ({left.name}) is js{now} in the game, but your bindings expect js{want}.'
    return result


def console_fix(swap):
    """The game's own device re-sort command, for the player to type in the console (~)."""
    a,b=swap if swap else (1,2)
    return f'pp_resortdevices joystick {int(a)} {int(b)}'


def summary(c):
    lines=[STATUS_TEXT.get(c.status,c.status)+(' '+c.reason if c.reason else '')]
    for title,sticks in (("Game's current profile (actionmaps.xml)",c.active),('Your exported layout',c.layout)):
        if sticks:
            lines.append(title+':')
            lines+=['  '+s.label('left' if s.key==c.left_key else '') for s in sticks]
    if c.swapped:
        lines+=['Fix (pick one):',
                f'  1. In the game, press ~ to open the console and type: {console_fix(c.swap)} (the game remembers it until you reset your controls).',
                '  2. Or open Operations > Flight sticks and save a corrected copy of your layout, then load it in Options > Keybindings > Control Profiles.']
    lines.append('Read-only: Nexus never presses keys or changes game settings. Restart the game after plugging sticks in or out.')
    return '\n'.join(lines)


# ---- corrected layout copy ---------------------------------------------------------------------------------------

def _encoding(raw):
    if raw[:2] in (b'\xff\xfe',b'\xfe\xff'):return 'utf-16'
    return 'utf-8-sig' if raw[:3]==b'\xef\xbb\xbf' else 'utf-8'


def swap_layout(raw,a=1,b=2,name_suffix='sticks swapped'):
    """A layout with joysticks a and b traded: every jsA_/jsB_ input and the per-stick <options> blocks. Everything else
    (axes curves, keyboard, comments) is kept byte for byte, in the file's own encoding."""
    a,b=int(a),int(b)
    if a==b or not (1<=a<=16 and 1<=b<=16):raise ValueError('Choose two different joystick numbers.')
    text=_decode(raw);trade={str(a):str(b),str(b):str(a)}
    if not re.search(r'<ActionMaps\b',text):raise ValueError('This is not a Star Citizen layout file.')
    text=re.sub(r'(\binput\s*=\s*")js(\d{1,2})_',lambda m:m.group(1)+'js'+trade.get(m.group(2),m.group(2))+'_',text)
    def options(m):
        tag=m.group(0)
        if not re.search(r'\btype\s*=\s*"joystick"',tag,re.I):return tag
        return re.sub(r'(\binstance\s*=\s*")(\d{1,2})"',lambda n:n.group(1)+trade.get(n.group(2),n.group(2))+'"',tag,count=1)
    text=OPTIONS.sub(options,text)
    def rename(m):
        old=m.group(2)
        new=re.sub(r'\s*\((?:sticks swapped)\)$','',old) if old.endswith('(sticks swapped)') else f'{old} ({name_suffix})'
        return m.group(1)+new.replace('"','')[:100]+'"'
    text=re.sub(r'(\bprofileName\s*=\s*")([^"]*)"',rename,text,count=1)
    text=re.sub(r'(<CustomisationUIHeader\b[^>]*?\blabel\s*=\s*")([^"@]*)"',rename,text,count=1)
    enc=_encoding(raw)
    out=text.encode(enc) if enc!='utf-16' else text.encode('utf-16')   # utf-16 adds the BOM back
    joysticks(out)   # validates the result parses the same way
    return out


def copy_name(source):
    """layout_mine_exported.xml -> layout_mine_swapped_exported.xml (the game lists files named layout_*_exported.xml)."""
    stem=Path(str(source)).name
    m=re.fullmatch(r'(?i)layout_(.+?)_exported\.xml',stem)
    base=m.group(1) if m else Path(stem).stem
    base=re.sub(r'[^A-Za-z0-9_\-]','_',base)[:60] or 'nexus'
    base=base[:-8] if base.endswith('_swapped') else base+'_swapped'
    return f'layout_{base}_exported.xml'


def save_copy(raw,dest):
    """Write a new file only: never overwrites, never the game's actionmaps.xml."""
    dest=Path(dest)
    if dest.suffix.casefold()!='.xml':raise ValueError('Save the layout as an .xml file.')
    if dest.name.casefold()=='actionmaps.xml':raise ValueError('Nexus never writes the game\'s actionmaps.xml.')
    with open(dest,'xb') as fh:fh.write(raw)   # 'x' refuses an existing file
    return dest


# ---- files and saved choice ----------------------------------------------------------------------------------------

def load_state(data_dir):
    try:
        raw=(Path(data_dir)/STATE_NAME).read_bytes()
        value=json.loads(raw.decode('utf-8')) if len(raw)<=8*1024 else {}
    except (OSError,ValueError):return {}
    return clean_state(value) if isinstance(value,dict) else {}


def save_state(data_dir,**changes):
    state=load_state(data_dir)
    for k,v in changes.items():
        if k not in ('left_key','left_js','notify'):raise ValueError('Unknown stick option.')
        state[k]=v
    state=clean_state(state)
    path=Path(data_dir)/STATE_NAME;path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(state,indent=1),encoding='utf-8');os.replace(tmp,path)
    return state


def clean_state(value):
    out={}
    if isinstance(value.get('left_key'),str) and len(value['left_key'])<=200:out['left_key']=value['left_key']
    if isinstance(value.get('left_js'),int) and not isinstance(value['left_js'],bool) and 0<=value['left_js']<=16:out['left_js']=value['left_js']
    if isinstance(value.get('notify'),bool):out['notify']=value['notify']
    return out


def active_file(live):
    from .keybinds import _walk
    p=_walk(live,'user','client','0','profiles','default','actionmaps.xml') if live else None
    return p if p is not None and p.is_file() else None


def layout_file(data_dir,live):
    """The keybind file chosen for the cheat sheet, else the newest exported layout (never actionmaps.xml)."""
    from . import keybinds
    chosen=keybinds.load_state(data_dir).get('file')
    if chosen and Path(chosen).is_file() and Path(chosen).name.casefold()!='actionmaps.xml':return Path(chosen)
    return next((p for p in keybinds.find_sources(live) if p.name.casefold()!='actionmaps.xml'),None)


def mappings_dir(live):
    from .keybinds import _walk
    return _walk(live,'user','client','0','controls','mappings') if live else None


def _read(path,parser):
    from .keybinds import _parsed
    return _parsed(path,parser)


@dataclass
class Report:
    check:Check
    active_path:object=None
    layout_path:object=None
    counts:dict=field(default_factory=dict)
    notes:list=field(default_factory=list)


def build(data_dir,live=None):
    """Read both files and run the check. Bad files become notes, never errors."""
    from .keybinds import game_dir
    import xml.etree.ElementTree as ET
    live=live if live is not None else game_dir(data_dir)
    state=load_state(data_dir);notes=[];active=layout=[];counts={}
    apath,lpath=active_file(live),layout_file(data_dir,live)
    if apath is not None:
        try:active=_read(apath,joysticks)
        except (OSError,ValueError) as exc:notes.append(f'actionmaps.xml not read: {exc if isinstance(exc,ValueError) else type(exc).__name__}.')
    if lpath is not None:
        try:layout=_read(lpath,joysticks);counts=_read(lpath,bind_counts)
        except (OSError,ValueError,ET.ParseError) as exc:notes.append(f'Layout not read: {exc if isinstance(exc,ValueError) else type(exc).__name__}.')
    if live is None:notes.append('Star Citizen folder not found. Set it under Operations > StarStrings (game folder).')
    return Report(check(active,layout,state.get('left_key',''),state.get('left_js',0)),apath,lpath,counts,notes)


def names_for(sticks,left_key=''):
    """{'js1': 'Left stick', 'js2': 'Right stick'} for the cheat sheet, when the sides are known; else {}."""
    sticks=list(sticks)
    if left_key and len(sticks)==2 and any(s.key==left_key for s in sticks):
        return {s.js:('Left' if s.key==left_key else 'Right')+' stick' for s in sticks}
    out={s.js:s.side.capitalize()+' stick' for s in sticks if s.side}
    return out if len(set(out.values()))==len(out) else {}


def render(report):
    text=summary(report.check)
    if report.layout_path is not None:text+=f'\nLayout: {Path(report.layout_path).name[:80]}'
    if report.counts:text+='\nBindings per stick in that layout: '+', '.join(f'{k} {v}' for k,v in sorted(report.counts.items()))
    return '\n'.join(report.notes+[text])


def command(kb,verb,args):
    if verb!='/sticks':return None
    if args:raise ValueError('Use /sticks.')
    from .core import DATA
    return render(build(DATA))
