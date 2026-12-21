"""Bug-report bundle: one JSON file the player can review and send back after a play-test.

What goes in: app and platform facts (`release.diagnostic_report`), the telemetry connection log and the last couple of
minutes of sanitized telemetry snapshots (session memory, sampled once a second), play-test results, the Diagnostics
pane tail, the startup error type, non-text settings, and the player's own description.

What never goes in: the telemetry passphrase or any token, character handles, file paths, emails, raw Game.log lines,
chat (unless the player ticks it), and location/contract fields (unless the player ticks them). Every text value is
scrubbed, and the finished file is checked again for each known secret before it is written.
"""
import json
import math
import os
import re
import tempfile
import threading
import time
from collections import deque
from pathlib import Path

SNAPSHOT_LIMIT=120          # about two minutes at one sample a second
SAMPLE_INTERVAL=1.0
STATUS_LIMIT=50
TEXT_LIMIT=200
DESCRIPTION_LIMIT=4000
PANE_LINES=80
CHAT_LINES=40
BUNDLE_LIMIT=1024*1024
# Keys that are personal or secret whatever their value. Always dropped.
SECRET_KEY=re.compile(r'(?i)(pass(word|phrase)?|token|secret|auth|bearer|api_?key|handle|nickname|player|account|balance|email|wallet|uuid|geid)')
# Where the player is and what they are doing (actor_situation.KEYS and travel watch). Dropped unless the player opts in.
SITUATION_KEY=re.compile(r'(?i)(location|jurisdiction|armistice|crime|destination|contract|threat|qt_eta|qt_remaining|qt_state)')
CONTROL=re.compile(r'[\x00-\x08\x0b-\x1f\x7f-\x9f]')
PATTERNS=(
    (re.compile(r'(?i)\bbearer\s+\S+'),'Bearer <redacted>'),
    (re.compile(r'(?i)\b(passphrase|password|passwd|token|secret|api[_-]?key|authorization)\b\s*[:=]\s*("[^"]*"|\'[^\']*\'|\S+)'),r'\1=<redacted>'),
    (re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}'),'<email>'),
    (re.compile(r'\\\\[^\s"\'<>|]+'),'<path>'),
    (re.compile(r'\b[A-Za-z]:[\\/][^\s"\'<>|]*'),'<path>'),
    (re.compile(r'(?<![\w.])(?:~|/home|/Users|/root|/mnt|/tmp|/var|/opt|/private)/[^\s"\'<>|]*'),'<path>'),
    # Long opaque letter+digit runs look like keys; plain 64-hex digests (schema SHA-256) and underscored ship ids are kept.
    (re.compile(r'(?<![\w+/-])(?![0-9a-f]{64}\b)(?=[A-Za-z0-9+/-]*\d)(?=[A-Za-z0-9+/-]*[A-Za-z])[A-Za-z0-9+/-]{32,}={0,2}'),'<redacted>'),
)


def scrub(text,secrets=(),limit=TEXT_LIMIT):
    """Remove known secrets, credentials, paths and emails from one text value, then bound it."""
    if not isinstance(text,str):return ''
    text=CONTROL.sub(' ',text)
    for secret in sorted((s for s in secrets if isinstance(s,str) and s),key=len,reverse=True):
        text=text.replace(secret,'<redacted>')
    for pattern,replacement in PATTERNS:text=pattern.sub(replacement,text)
    return text[:limit]


def known_secrets(passphrase=None):
    """Values that must never appear in a bundle: the passphrase and the Windows/OS user name."""
    secrets=[]
    if isinstance(passphrase,str) and passphrase:secrets.append(passphrase)
    names=set()
    try:
        import getpass;names.add(getpass.getuser())
    except Exception:pass
    for var in ('USERNAME','USER','LOGNAME'):names.add(os.environ.get(var) or '')
    try:names.add(Path.home().name)
    except (RuntimeError,OSError):pass
    # Short or generic names would redact ordinary words; only distinctive ones are treated as secret.
    secrets+=[n for n in names if len(n)>=4 and n.lower() not in {'user','root','admin','runner','home','test'}]
    return tuple(secrets)


def clean_value(value,secrets=()):
    if isinstance(value,bool) or value is None:return value
    if isinstance(value,int):return value
    if isinstance(value,float):return round(value,4) if math.isfinite(value) else None
    if isinstance(value,str):return scrub(value,secrets,100)
    if isinstance(value,(list,tuple)):return [clean_value(v,secrets) for v in value[:8] if isinstance(v,(str,int,float,bool))]
    return None


def clean_values(values,*,situation=False,secrets=()):
    """Telemetry values safe for a report: scalar and short list values only, secret keys always dropped."""
    kept={}
    for key,value in (values or {}).items():
        if not isinstance(key,str) or len(key)>64 or SECRET_KEY.search(key):continue
        if SITUATION_KEY.search(key) and not situation:continue
        cleaned=clean_value(value,secrets)
        if cleaned is not None or value is None:kept[key]=cleaned
    return kept


class Recorder:
    """Session-only ring of recent telemetry samples and connection status changes. Nothing is written to disk."""
    def __init__(self,*,limit=SNAPSHOT_LIMIT,interval=SAMPLE_INTERVAL,clock=time.monotonic):
        self.lock=threading.Lock();self.clock=clock;self.interval=interval
        self.samples=deque(maxlen=limit);self.statuses=deque(maxlen=STATUS_LIMIT);self.last_sample=None;self.last_status=None

    def sample(self,values,now=None):
        now=self.clock() if now is None else now
        with self.lock:
            if self.last_sample is not None and 0<=now-self.last_sample<self.interval:return False
            self.last_sample=now;self.samples.append((now,dict(values)));return True

    def status(self,text,now=None):
        if not isinstance(text,str):return
        now=self.clock() if now is None else now
        with self.lock:
            if text!=self.last_status:self.last_status=text;self.statuses.append((now,text[:TEXT_LIMIT]))

    def export(self,*,situation=False,secrets=(),now=None):
        """Samples and statuses with ages in seconds before now (no wall-clock times), newest last."""
        now=self.clock() if now is None else now
        with self.lock:samples=list(self.samples);statuses=list(self.statuses)
        return ([{'age_s':round(max(0.0,now-t),1),'values':clean_values(v,situation=situation,secrets=secrets)} for t,v in samples],
                [{'age_s':round(max(0.0,now-t),1),'status':scrub(s,secrets)} for t,s in statuses])

    def clear(self):
        with self.lock:self.samples.clear();self.statuses.clear();self.last_sample=None;self.last_status=None


def settings_summary(settings):
    """Which settings are set, without their text: numbers and switches as-is, any text only as <set> or <empty>."""
    summary={}
    for key,value in sorted((settings or {}).items())[:200]:
        if not isinstance(key,str) or len(key)>64 or SECRET_KEY.search(key):continue
        if isinstance(value,bool) or (isinstance(value,(int,float)) and math.isfinite(value)):summary[key]=value
        elif isinstance(value,str):summary[key]='<set>' if value else '<empty>'
        elif isinstance(value,(list,dict)):summary[key]=f'<{len(value)} entries>'
    return summary


def tail(text,lines,secrets=()):
    rows=(text or '').splitlines()[-lines:]
    return [scrub(row,secrets,300) for row in rows]


def read_startup_error(data_dir):
    """launch.py writes only the exception type; read it back bounded."""
    path=Path(data_dir)/'startup-error.log'
    try:
        if path.is_file() and path.stat().st_size<=4096:return scrub(path.read_text(encoding='utf-8',errors='replace').strip(),limit=200)
    except OSError:pass
    return None


def build(*,description='',step=None,diagnostics=None,recorder=None,live_status=None,playtest_results=None,settings=None,
          diagnostics_text='',chat_text='',include_chat=False,include_situation=False,data_dir=None,extra=None,passphrase=None,now=None):
    """The report as a dict. `passphrase` is used only to redact it; it is never stored."""
    from .release import VERSION
    from . import playtest
    secrets=known_secrets(passphrase)
    samples,statuses=recorder.export(situation=include_situation,secrets=secrets,now=now) if recorder is not None else ([],[])
    results=playtest_results or {}
    report={
        'kind':'nexus-bug-report','format':1,'app_version':VERSION,
        'created_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),
        'description':scrub(description,secrets,DESCRIPTION_LIMIT),
        'playtest_step':None,
        'environment':{k:v for k,v in (diagnostics or {}).items() if isinstance(v,(str,int,float,bool,dict))},
        'telemetry':{'status':scrub(live_status or 'Not connected',secrets),'status_log':statuses,'recent_samples':samples,
                     'location_and_contract_included':bool(include_situation)},
        'playtest':{'counts':playtest.counts(results),
                    'results':{k:{'status':v['status'],'note':scrub(v.get('note',''),secrets,playtest.NOTE_LIMIT),
                                  **({'timing':scrub(v['timing'],secrets,playtest.TIMING_LIMIT)} if v.get('timing') else {})} for k,v in results.items() if k in playtest.BY_ID}},
        'settings':settings_summary(settings),
        'diagnostics_pane':tail(diagnostics_text,PANE_LINES,secrets),
        'command_deck':tail(chat_text,CHAT_LINES,secrets) if include_chat else 'not included',
        'startup_error':read_startup_error(data_dir) if data_dir else None,
        'privacy':'Passphrase, tokens, file paths, emails and the OS user name are removed. Raw Game.log lines are never included.',
    }
    if step in playtest.BY_ID:
        s=playtest.BY_ID[step];report['playtest_step']={'id':s.id,'title':s.title,'expect':s.expect}
    if extra:report['extra']={scrub(str(k),secrets,64):scrub(str(v),secrets,500) for k,v in list(extra.items())[:20]}
    return report


def render(report,passphrase=None):
    """Serialize and enforce the final checks: no known secret, bounded size (oldest samples are dropped first)."""
    body=json.dumps(report,indent=2,ensure_ascii=False)
    samples=report['telemetry']['recent_samples']
    while len(body.encode('utf-8'))>BUNDLE_LIMIT and samples:
        del samples[:max(1,len(samples)//4)];body=json.dumps(report,indent=2,ensure_ascii=False)
    if len(body.encode('utf-8'))>BUNDLE_LIMIT:raise ValueError('Bug report is too large.')
    for secret in known_secrets(passphrase):
        if secret in body or json.dumps(secret)[1:-1] in body:raise ValueError('Bug report still contained a secret; nothing was saved.')
    return body


def save(body,path):
    """Exclusive atomic write: never overwrites an existing file."""
    path=Path(path).resolve();path.parent.mkdir(parents=True,exist_ok=True)
    fd,temp=tempfile.mkstemp(prefix='.bug-report-',dir=path.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as stream:stream.write(body)
        os.link(temp,path)
    finally:Path(temp).unlink(missing_ok=True)
    return path


def default_name():
    return time.strftime('Nexus-bug-report-%Y%m%d-%H%M%S.json',time.localtime())
