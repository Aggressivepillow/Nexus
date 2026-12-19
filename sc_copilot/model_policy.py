"""Estimated resource policy; no claim of reserved memory or guaranteed GPU placement."""
import re
import math
from .core import NoRedirect,strict_small_json
import urllib.request

GIB=1024**3
DEDICATED_RAM_RESERVE=4   # GiB kept free for the system when the model lives in a second GPU's VRAM


def ram_reserve(profile):
    """System RAM to keep free. With the AI on its own GPU the model sits in VRAM, so the game-sized default is too strict."""
    reserve=int(profile.get('ram_reserve',DEFAULTS['ram_reserve']))
    return min(reserve,DEDICATED_RAM_RESERVE) if profile.get('ai_gpu')=='dedicated' else reserve
MODELS={'light':('qwen2.5:3b',4),'balanced':('qwen2.5:7b',7),
        'quality':('qwen2.5:14b',12),'deep':('qwen2.5:32b',24)}
MODES=('offline','light','balanced','quality','deep')
DEFAULTS={'workload':'manual','ram_reserve':'16','vram_reserve':'6','vram_total':'16',
          'gpu_adapter':'','cpu_threads':'4','gpu_layers':'-1','hybrid':'off','gpu_bound':'off'}

def validate_configuration(adapter,bound,capacity,reserve):
    """Check draft consistency; never assert actual Ollama device placement."""
    if not isinstance(adapter,str) or (adapter and not re.fullmatch(r'luid_0x[0-9a-fA-F]{8}_0x[0-9a-fA-F]{8}',adapter)):
        raise ValueError('Enter a sampled WDDM adapter LUID or leave it blank.')
    if type(bound) is not bool or (bound and not adapter):
        raise ValueError('Select an adapter before confirming Ollama placement.')
    if type(capacity) is not int or type(reserve) is not int or not 1<=capacity<=128 or not 0<=reserve<capacity:
        raise ValueError('GPU memory reserve must be below configured capacity.')
    return True

def installed(*,opener=None):
    opener=opener or urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    with opener.open('http://127.0.0.1:11434/api/tags',timeout=5) as response:
        raw=response.read(2*1024*1024+1)
    if len(raw)>2*1024*1024:raise ValueError('Model inventory too large')
    data=strict_small_json(raw.decode('utf-8'))
    if not isinstance(data,dict) or not isinstance(data.get('models'),list) or len(data['models'])>512:
        raise ValueError('Invalid model inventory')
    return {m['name']:m['size'] for m in data['models'] if isinstance(m,dict) and isinstance(m.get('name'),str)
            and type(m.get('size')) is int and 0<m['size']<=2**44}

def selectable_models(*, inventory=None):
    """List validated installed names; local names do not attest server configuration."""
    from .core import validate_local_model
    names=[]
    for name in installed() if inventory is None else inventory:
        try:names.append(validate_local_model(name))
        except ValueError:continue
    return sorted(set(names),key=str.casefold)


def choose(profile,available,devices,models,cpu=None):
    """Pick an installed bounded model, or offline. Estimates are not enforcement."""
    p={**DEFAULTS,**profile}
    workload=p['workload'];maximum=p.get('performance','light')
    if workload not in ('gameplay','desktop') or maximum not in MODES:raise ValueError('Invalid managed workload')
    own_gpu=p.get('ai_gpu')=='dedicated'
    # Its own GPU doesn't share VRAM with the game, so gameplay may use Quality (14b) if the VRAM estimate fits.
    cap=min(MODES.index(maximum),(3 if own_gpu else 2) if workload=='gameplay' else 4)
    if cpu is not None:
        if type(cpu) not in (int,float) or not math.isfinite(cpu) or not 0<=cpu<=100:return None,'invalid CPU sample'
        if not own_gpu:
            if cpu>=95:cap=min(cap,1)
            elif cpu>=85:cap=min(cap,2)
    reserve=ram_reserve(p)*GIB
    vram=int(p['vram_total'])*GIB
    vreserve=int(p['vram_reserve'])*GIB
    adapter=p['gpu_adapter'].lower()
    matches=[d for d in devices if d['adapter']==adapter] if adapter and p['gpu_bound']=='on' else []
    # Require an explicit adapter even if only one counter instance is visible.
    # The configured capacity belongs to the selected adapter, not every GPU.
    device=matches[0] if len(matches)==1 else None
    # Prefer measured DXGI capacity; configured capacity is only an upper bound.
    actual=device.get('capacity_bytes') if device else None
    if actual is not None:
        if type(actual) is not int or actual<=0:return None,'invalid adapter capacity'
        vram=min(vram,actual)
    used=device.get('dedicated_used_bytes') if device else None
    util=device.get('busiest_engine_percent') if device else None
    if device and (device.get('software') is True or (used is not None and (type(used) is not int or not 0<=used<=(actual if actual is not None else vram)))):
        return None,'invalid or non-hardware adapter sample'
    if util is not None and (type(util) not in (int,float) or not math.isfinite(util) or not 0<=util<=100):
        return None,'invalid adapter engine sample'
    gpu_free=max(0,vram-used-vreserve) if device and used is not None else None
    if device and util is not None and util>=90:
        cap=min(cap,1)
    if workload=='gameplay' and device and util is None:
        return None,'AI GPU engine pressure unavailable'
    if type(available) is not int or available<=reserve:return None,'RAM headroom unavailable or below reservation'
    ram_free=available-reserve
    hybrid=workload=='desktop' and p['hybrid']=='on'
    layers=int(p['gpu_layers']);threads=int(p['cpu_threads'])
    if workload=='gameplay':
        threads=min(threads,4)
        if cpu is not None and cpu>=85:threads=min(threads,2)
    if vreserve>=vram:return None,'GPU reservation must be below configured capacity'
    for mode in reversed(MODES[1:cap+1]):
        name,estimate=MODELS[mode]
        if name not in models or type(models[name]) is not int or not 0<models[name]<=2**44:continue
        from .model_estimates import estimate_memory
        need=estimate_memory(models[name],mode,p,estimate)['estimate_bytes']
        dedicated=p.get('ai_gpu')=='dedicated' and gpu_free is not None and layers!=0
        # On a dedicated AI GPU the weights and KV cache go to VRAM; system RAM only needs the reserve above.
        if need>ram_free and not dedicated:continue
        if gpu_free is not None and need<=gpu_free and layers!=0:
            return (name,mode,threads,layers),f'estimated {need/GIB:.2f} GiB within RAM and dedicated GPU headroom'
        # A layer count alone does not establish memory placement or KV-cache size.
        # Until measured per-model allocation is available, admit CPU-only fallback;
        # positive GPU layer requests must pass the full dedicated-memory estimate above.
        if hybrid and layers==0:
            return (name,mode,threads,layers),f'explicit desktop CPU-only allocation; estimated {need/GIB:.2f} GiB, actual RAM usage unverified'
    return None,'no installed model fits estimated headroom; select adapter or lower reservations only after checking hardware'

def managed_budget(performance,profile):
    """Reduce optional generation work during gameplay, never enlarge the admitted context."""
    ctx,predict,_=performance
    if profile.get('workload')=='gameplay':
        # Text verbosity is distinct from TTS verbosity; retain evidence context.
        cap={'low':180,'medium':350,'high':650}.get(profile.get('verbosity'),350)
        predict=min(predict,cap)
    return ctx,predict,0

def choose_sample(profile,sample,models,level=None):
    """Apply the same pressure and admission rules to diagnostics and inference."""
    from .resource_monitor import pressure
    p=dict(profile)
    if p.get('workload')=='gameplay':
        if level is None:level=pressure(sample,p)[0]
        if level==2:return None,'critical gameplay resource pressure'
        if level==1:p['performance']=MODES[min(MODES.index(p.get('performance','light')),1)]
    return choose(p,sample['ram_bytes'],sample['adapters'],models,sample['cpu_percent'])


def resolve(profile,monitor=None):
    from .core import available_memory_bytes
    from .resources import system_cpu
    from .gpu_identity import report
    from .model_diagnostics import residency
    try:
        # Existing allocations cannot be safely attributed to this client or a physical adapter.
        if residency()['models']:
            return None,'Ollama already has resident models; review residency and allow them to expire or explicitly unload before managed inference'
        cached=monitor.latest(profile,max_age=10) if monitor is not None else None
        if cached is None:
            if monitor is not None:
                from .resource_monitor import collect
                sample=collect();monitor.add(sample,profile);cached=monitor.latest(profile,max_age=10)
            else:
                devices=[d for d in report()['adapters'] if not d['software'] and d['capacity_bytes']>0]
                from .resource_monitor import pressure
                sample={'ram_bytes':available_memory_bytes(),'cpu_percent':system_cpu(),'adapters':devices}
                level,reasons=pressure(sample,profile)
                cached={'sample':sample,'level':level,'reasons':reasons}
        if cached is None:return None,'resource sample expired'
        if profile.get('workload')=='gameplay' and cached['level']==2:
            return None,'critical gameplay resource pressure'
        return choose_sample(profile,cached['sample'],installed(),cached['level'])
    except (OSError,ValueError,TypeError,KeyError,RecursionError):
        return None,'resource or local model inventory unavailable'
