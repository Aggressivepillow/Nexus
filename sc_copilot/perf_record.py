"""A record of how the PC copes while the player plays, for tuning the AI and voice settings (owner request 2026-12-23).

Plain figures only: processor, memory, graphics cards, game frame rate, answer timings, model and settings. No chat, speech, names,
file paths or anything typed. Saved as a file the player hands over themselves; nothing is sent anywhere."""
import json
import os
import platform
import tempfile
import time
from collections import deque
from pathlib import Path

EVERY=30                 # seconds between samples: one graphics card reading costs about a second of one processor core
KEEP=2880                # a day of samples; older ones go first
ANSWERS=400
GIB=1024**3


def hardware():
    """What stays the same for the whole record."""
    from .gpu_identity import inventory
    from .core import available_memory_bytes
    cards=[{'name':str(g['name'])[:80],'video_memory_gb':round(g['capacity_bytes']/GIB,1)} for g in inventory() if not g['software']]
    return {'system':platform.system()+' '+platform.release(),'processor':platform.processor()[:120],'logical_cores':os.cpu_count(),
            'memory_gb':total_memory_gb(),'graphics_cards':cards,'free_memory_gb_at_start':_gb(available_memory_bytes())}


def total_memory_gb():
    if os.name!='nt':return None
    try:
        import ctypes
        kilobytes=ctypes.c_ulonglong()
        if not ctypes.windll.kernel32.GetPhysicallyInstalledSystemMemory(ctypes.byref(kilobytes)):return None
        return round(kilobytes.value/1024**2,1)
    except (OSError,AttributeError,ValueError):return None


def _gb(value):return None if value is None else round(value/GIB,2)


def graphics():
    """Each real card's video memory in use and its busiest engine; [] where Windows gives no counters."""
    from .gpu_identity import report
    rows=[]
    for gpu in report()['adapters']:
        if gpu['software'] or not gpu['capacity_bytes']:continue
        rows.append({'name':str(gpu['name'])[:80],'busy_percent':gpu['busiest_engine_percent'],'video_memory_used_gb':_gb(gpu['dedicated_used_bytes'])})
    return rows


def loaded_models():
    """What Ollama holds in memory now (loopback only)."""
    from .model_diagnostics import residency
    try:rows=residency()['models']
    except (OSError,ValueError,KeyError,TypeError,RecursionError):return None
    return [{'model':r['name'],'size_gb':_gb(r['size_bytes']),'on_graphics_card_percent':r['reported_gpu_percent']} for r in rows]


class Meter:
    """One reading of the moving figures. Processor use is the average since the reading before."""
    def __init__(self,clock=time.monotonic,ticks=None,own=time.process_time):
        from .resources import cpu_ticks
        self.clock=clock;self.ticks=ticks or cpu_ticks;self.own=own;self.before=(self.ticks(),clock(),own())

    def read(self):
        from .core import available_memory_bytes
        from .desktop_tools import process_memory_bytes
        from .resources import cpu_percent
        ticks,at,used=self.before;now=(self.ticks(),self.clock(),self.own());self.before=now
        total=cpu_percent(ticks,now[0]);passed=now[1]-at
        return {'processor_percent':None if total is None else round(total,1),
                'nexus_processor_percent_of_one_core':round(100*(now[2]-used)/passed,1) if passed>=1 else None,
                'free_memory_gb':_gb(available_memory_bytes()),'nexus_memory_gb':_gb(process_memory_bytes()),
                'graphics_cards':graphics(),'ai_models_loaded':loaded_models()}


def _spread(values):
    values=[v for v in values if isinstance(v,(int,float))]
    if not values:return None
    values.sort()
    return {'average':round(sum(values)/len(values),1),'lowest':values[0],'highest':values[-1],'middle':values[len(values)//2]}


class Record:
    def __init__(self,settings,pc,clock=time.time):
        self.clock=clock;self.started=clock();self.settings=dict(settings);self.pc=pc;self.samples=deque(maxlen=KEEP);self.answers=deque(maxlen=ANSWERS);self.changes=[]

    def minute(self):return round((self.clock()-self.started)/60,1)

    def add(self,sample,settings=None):
        """settings: the choices in force now; a change while recording is noted, so before and after can be compared."""
        if settings is not None and settings!=self.settings:
            if len(self.changes)<100:self.changes.append({'minute':self.minute(),'changed':{k:v for k,v in settings.items() if self.settings.get(k)!=v}})
            self.settings=dict(settings)
        self.samples.append({'minute':self.minute(),**sample})

    def answer(self,timing):
        """timing: a voice_latency summary line (durations only)."""
        self.answers.append({'minute':self.minute(),'timing':str(timing)[:600]})

    def summary(self):
        """Figures over the whole record, and over the time the game was running."""
        def over(rows):
            out={'samples':len(rows)}
            for key in ('processor_percent','free_memory_gb','nexus_processor_percent_of_one_core','nexus_memory_gb','game_fps','game_frame_ms'):
                if (spread:=_spread(r.get(key) for r in rows)) is not None:out[key]=spread
            cards={}
            for row in rows:
                for card in row.get('graphics_cards') or ():cards.setdefault(card['name'],[]).append(card)
            for name,seen in cards.items():
                out['graphics: '+name]={'busy_percent':_spread(c['busy_percent'] for c in seen),'video_memory_used_gb':_spread(c['video_memory_used_gb'] for c in seen)}
            return out
        return {'minutes':self.minute(),'all':over(list(self.samples)),'while_game_running':over([r for r in self.samples if r.get('game_running')]),
                'voice_answers_timed':len(self.answers)}

    def render(self):
        return json.dumps({'nexus_performance_record':1,'summary':self.summary(),'pc':self.pc,'settings':self.settings,'settings_changed':self.changes,
                           'voice_answers':list(self.answers),'samples':list(self.samples)},indent=1)


def file_name(now=None):
    return time.strftime('Nexus-performance-%Y%m%d-%H%M%S.json',time.localtime(now))


def write(path,body):
    """Replace the record's own file in one step, so a crash never leaves half of it."""
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    fd,temp=tempfile.mkstemp(prefix='.performance-',dir=path.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as stream:stream.write(body)
        os.replace(temp,path)
    finally:Path(temp).unlink(missing_ok=True)
    return path
