"""Read-only hardware samples; unavailable metrics are never fabricated."""
import csv
import math
import os
import subprocess
import time
from pathlib import Path


def cpu_ticks():
    if os.name!='nt':return None
    try:
        import ctypes
        from ctypes import wintypes
        idle,kernel,user=[wintypes.FILETIME() for _ in range(3)]
        call=ctypes.WinDLL('kernel32',use_last_error=True).GetSystemTimes
        call.argtypes=[ctypes.POINTER(wintypes.FILETIME)]*3
        call.restype=wintypes.BOOL
        if not call(ctypes.byref(idle),ctypes.byref(kernel),ctypes.byref(user)):return None
        return tuple((v.dwHighDateTime<<32)|v.dwLowDateTime for v in (idle,kernel,user))
    except (OSError,AttributeError,ValueError):return None


def cpu_percent(first,second):
    if first is None or second is None:return None
    idle,kernel,user=(b-a for a,b in zip(first,second))
    total=kernel+user
    if min(idle,kernel,user)<0 or total<=0 or idle>total:return None
    return 100*(total-idle)/total


def system_cpu():
    first=cpu_ticks()
    if first is None:return None
    time.sleep(.2)
    return cpu_percent(first,cpu_ticks())


def parse_gpu_csv(raw):
    if len(raw)>16384:raise ValueError('GPU sample exceeds limit')
    result=[]
    for row in csv.reader(raw.splitlines()):
        if len(row)!=4 or len(result)>=16:raise ValueError('Invalid GPU sample')
        index,util,used,total=(float(v.strip()) for v in row)
        if not all(math.isfinite(v) for v in (index,util,used,total)) or not (
                index.is_integer() and 0<=index<=255 and 0<=util<=100 and 0<=used<=total and total>0):
            raise ValueError('Invalid GPU metrics')
        if any(g[0]==int(index) for g in result):raise ValueError('Duplicate GPU index')
        result.append((int(index),util,used,total))
    return result


def nvidia_gpus():
    """Explicit diagnostics only. No PATH lookup, shell, or driver installation."""
    if os.name!='nt':return []
    try:
        import ctypes
        buf=ctypes.create_unicode_buffer(32768)
        count=ctypes.windll.kernel32.GetSystemDirectoryW(buf,len(buf))
        if not 0<count<len(buf):return []
        system=Path(buf.value)
        candidates=[system/'nvidia-smi.exe']
        # The standard native installation directory, not a user-supplied executable.
        drive=system.anchor
        if drive:candidates.append(Path(drive)/'Program Files'/'NVIDIA Corporation'/'NVSMI'/'nvidia-smi.exe')
        exe=next((p for p in candidates if p.is_file()),None)
        if exe is None:return []
        output=subprocess.run([str(exe),'--query-gpu=index,utilization.gpu,memory.used,memory.total',
                               '--format=csv,noheader,nounits'],capture_output=True,timeout=3,
                              check=True,creationflags=subprocess.CREATE_NO_WINDOW)
        return parse_gpu_csv(output.stdout.decode('ascii'))
    except (OSError,ValueError,AttributeError,subprocess.SubprocessError):return []


def cpu_cap(mode,percent):
    """Conservative cap under high system CPU; no upgrade."""
    modes=('offline','light','balanced','quality','deep')
    if percent is None or not math.isfinite(percent) or not 0<=percent<=100:return mode
    if percent>=95:return modes[min(modes.index(mode),1)]
    if percent>=85:return modes[min(modes.index(mode),2)]
    return mode


def gpu_cap(mode,devices):
    """Opt-in conservative NVIDIA cap, not proof of Ollama device assignment."""
    modes=('offline','light','balanced','quality','deep')
    cap=modes.index(mode)
    for _,util,used,total in devices:
        free=total-used
        if util>=95 or free<512:cap=min(cap,1)
        elif util>=85 or free<1024:cap=min(cap,2)
    return modes[cap]
