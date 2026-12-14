"""Explicit synthetic diagnostic session; no player database or automatic download."""
import time
from .core import Ollama,available_memory_bytes,validate_local_model
from .model_policy import installed,GIB
from .model_diagnostics import residency,lifecycle,evaluate,evaluate_pipeline,allocation_delta
from .intelligence import PROFILES


def run(model,mode,*,inventory=None,observe=None,available=None,snapshot=None,factory=None,cleanup=None):
    validate_local_model(model)
    if mode not in ('light','balanced'):raise ValueError('Use Light or Balanced for the bounded diagnostic session.')
    inventory=installed() if inventory is None else inventory
    if model not in inventory:raise ValueError('Select an exact installed model.')
    size=inventory[model]
    if type(size) is not int or not 0<size<=8*GIB:raise ValueError('Select a model file of at most 8 GiB.')
    available=available or available_memory_bytes
    free=available()
    if type(free) is not int or free<size+12*GIB:
        raise ValueError('Insufficient measured RAM headroom for this diagnostic (model size plus 12 GiB).')
    observe=observe or residency
    if observe()['models']:raise ValueError('Stop other Ollama clients and unload resident models first.')
    if snapshot is None:
        from .gpu_identity import report
        snapshot=lambda:report()['adapters']
    factory=factory or (lambda n,m:Ollama(n,m,cpu_threads=4))
    cleanup=cleanup or (lambda n:lifecycle(n,False,inventory=inventory))
    before=snapshot()
    result={'model':model,'mode':mode,'model_file_bytes':size,'initial_available_ram_bytes':free,
            'quality':None,'retrieval':None,'resident_after_quality':None,'adapter_deltas':None,
            'cleanup_acknowledged':False,'idle_after_cleanup':False}
    start=time.perf_counter()
    # Build the provider before entering cleanup ownership. No server operation yet.
    provider=factory(model,mode)
    try:
        result['quality']=evaluate(provider)
        active=observe()['models']
        result['resident_after_quality']=active
        result['adapter_deltas']=allocation_delta(before,snapshot())
        if any(r['name']!=model for r in active):
            result['stopped']='Another model appeared during diagnostics; retrieval skipped.'
        elif result['quality']['cases'] and 'error' in result['quality']['cases'][-1]:
            result['stopped']='Quality request failed; retrieval skipped.'
        else:
            remaining=available()
            if type(remaining) is not int or remaining<8*GIB:
                result['stopped']='Measured RAM headroom fell below 8 GiB; retrieval skipped.'
            else:result['retrieval']=evaluate_pipeline(provider)
    except (OSError,ValueError,TypeError,KeyError,RecursionError) as exc:
        result['error']=type(exc).__name__
    finally:
        try:
            cleanup(model)
            result['cleanup_acknowledged']=True
        except (OSError,ValueError,TypeError,KeyError,RecursionError) as exc:
            result['cleanup_error']=type(exc).__name__
        try:
            result['idle_after_cleanup']=not observe()['models']
        except (OSError,ValueError,TypeError,KeyError,RecursionError):pass
    result['elapsed_ms']=round((time.perf_counter()-start)*1000,2)
    result['scope']='Up to seven synthetic prompts, one installed model, no player data. Idle observations and allocation deltas are not exclusive device affinity or an inter-client lock. Cleanup only requests release of the selected model. No FPS, general accuracy or actual gameplay acceptance.'
    return result
