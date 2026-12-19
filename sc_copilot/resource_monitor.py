"""Optional, in-memory resource monitoring. No telemetry uploads or game hooks."""
from collections import deque
from threading import Lock
import math,time
GIB=1024**3


def collect():
    from .core import available_memory_bytes
    from .resources import system_cpu
    from .gpu_identity import report
    from .desktop_tools import process_memory_bytes
    start=time.monotonic()
    return {'ram_bytes':available_memory_bytes(),'cpu_percent':system_cpu(),
            'adapters':[d for d in report()['adapters'] if not d['software'] and d['capacity_bytes']>0],
            'app_rss_bytes':process_memory_bytes(),'sample_seconds':round(time.monotonic()-start,3)}


def pressure(sample,profile):
    """A busy gaming GPU alone is expected, not a reason to stop dedicated inference."""
    from .resource_view import integer,percent
    ram=integer(sample.get('ram_bytes'),0,2**50);cpu=percent(sample.get('cpu_percent'))
    from .model_policy import ram_reserve
    reserve=ram_reserve(profile)*GIB
    reasons=[];level=0
    if ram is not None:
        if ram<=reserve:level=2;reasons.append('RAM below reservation')
        elif ram<=reserve+4*GIB:level=max(level,1);reasons.append('RAM headroom tight')
    if cpu is not None:
        if cpu>=98:level=2;reasons.append('system CPU saturated')
        elif cpu>=90:level=max(level,1);reasons.append('system CPU busy')
    selected=profile.get('gpu_adapter','').lower()
    if selected and profile.get('gpu_bound')=='on':
        for gpu in sample.get('adapters',[]):
            used=gpu.get('dedicated_used_bytes');total=gpu.get('capacity_bytes')
            util=percent(gpu.get('busiest_engine_percent'))
            if gpu.get('software') is True or type(used) is not int or type(total) is not int or total<=0:continue
            if not 0<=used<=total:continue
            free=total-used
            if gpu['adapter']==selected:
                # Match admission's configured upper bound as well as physical capacity.
                free=min(total,int(profile.get('vram_total','16'))*GIB)-used
                if free<=int(profile.get('vram_reserve','6'))*GIB:
                    level=2;reasons.append('AI GPU below VRAM reservation')
                elif util is not None and util>=95:
                    level=max(level,1);reasons.append('AI GPU busy')
            elif total>=4*GIB and free<512*1024**2 and util is not None and util>=95:
                level=max(level,1);reasons.append('another dedicated adapter under memory and engine pressure')
    return level,reasons


def policy_key(profile):
    return tuple(profile.get(k,'') for k in ('gpu_adapter','gpu_bound','ram_reserve','vram_reserve','vram_total','workload'))


class SessionMonitor:
    """Thread-safe ring; immediate downgrade, two healthy samples to relax one level."""
    def __init__(self,limit=120):
        if type(limit) is not int or not 1<=limit<=240:raise ValueError('Invalid sample limit')
        self._lock=Lock();self._rows=deque(maxlen=limit);self._level=0;self._healthy=0;self._key=None
    def add(self,sample,profile,*,now=None):
        level,reasons=pressure(sample,profile)
        key=policy_key(profile)
        stamp=time.monotonic() if now is None else now
        with self._lock:
            if key!=self._key:self._level=0;self._healthy=0;self._rows.clear();self._key=key
            if level>=self._level:self._level=level;self._healthy=0
            else:
                # Missing readings cannot establish recovery from pressure.
                selected=profile.get('gpu_adapter','').lower()
                from .resource_view import integer,percent
                known=integer(sample.get('ram_bytes'),0,2**50) is not None and percent(sample.get('cpu_percent')) is not None
                if selected and profile.get('gpu_bound')=='on':
                    matches=[g for g in sample.get('adapters',[]) if g['adapter']==selected]
                    gpu=matches[0] if len(matches)==1 else {}
                    total=integer(gpu.get('capacity_bytes'),1,2**44)
                    known=known and total is not None and gpu.get('software') is not True and integer(gpu.get('dedicated_used_bytes'),0,total) is not None and percent(gpu.get('busiest_engine_percent')) is not None
                self._healthy=self._healthy+1 if known else 0
                if self._healthy>=2:self._level=max(level,self._level-1);self._healthy=0
            row={'sample':sample,'stamp':stamp,'level':self._level,'reasons':reasons}
            self._rows.append(row)
            return {'level':self._level,'reasons':reasons,'samples':len(self._rows)}
    def latest(self,profile,*,max_age=15,now=None):
        stamp=time.monotonic() if now is None else now
        key=policy_key(profile)
        with self._lock:
            if not self._rows or key!=self._key:return None
            row=self._rows[-1]
            if not 0<=stamp-row['stamp']<=max_age:return None
            return {'sample':row['sample'],'level':row['level'],'reasons':list(row['reasons'])}
    def summary(self):
        with self._lock:
            rows=list(self._rows)
        samples=[r['sample'] for r in rows]
        def numbers(key):
            return [s[key] for s in samples if type(s.get(key)) in (int,float) and math.isfinite(s[key])]
        cpu=numbers('cpu_percent');ram=numbers('ram_bytes');rss=numbers('app_rss_bytes');cost=numbers('sample_seconds')
        return {'samples':len(rows),'pressure_samples':sum(r['level']>0 for r in rows),
                'critical_samples':sum(r['level']==2 for r in rows),'max_cpu_percent':max(cpu,default=None),
                'min_available_ram_bytes':min(ram,default=None),'max_app_rss_bytes':max(rss,default=None),
                'max_sample_seconds':max(cost,default=None),'latest':rows[-1]['sample'] if rows else None,
                'scope':'Bounded in-memory observations; no FPS, temperature, power or process attribution.'}
    def clear(self):
        with self._lock:
            self._rows.clear();self._level=0;self._healthy=0;self._key=None
