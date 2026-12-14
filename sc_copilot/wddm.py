"""Read-only WDDM counters. No GPU capacity or device identity is inferred."""
import json,math,os,re,subprocess
from pathlib import Path

LUID=r'luid_0x[0-9a-f]{8}_0x[0-9a-f]{8}'
MEMORY=re.compile(r'^('+LUID+r')_phys_(\d+)$',re.I)
ENGINE=re.compile(r'^pid_\d+_('+LUID+r')_phys_(\d+)_eng_(\d+)_engtype_[A-Za-z0-9_]+$',re.I)
SCRIPT=r"""
$ErrorActionPreference='Stop'
$m=@(Get-CimInstance -ClassName Win32_PerfFormattedData_GPUPerformanceCounters_GPUAdapterMemory | Select-Object Name,DedicatedUsage)
$e=@(Get-CimInstance -ClassName Win32_PerfFormattedData_GPUPerformanceCounters_GPUEngine | Select-Object Name,UtilizationPercentage)
@{memory=$m;engines=$e} | ConvertTo-Json -Compress -Depth 4
"""

def parse(payload):
    if not isinstance(payload,dict) or set(payload)!={'memory','engines'}:raise ValueError('Invalid WDDM sample')
    if not isinstance(payload['memory'],list) or not isinstance(payload['engines'],list) or len(payload['memory'])>128 or len(payload['engines'])>8192:
        raise ValueError('WDDM sample exceeds bounds')
    memory={};engines={};seen=set()
    for row in payload['memory']:
        if not isinstance(row,dict) or not isinstance(row.get('Name'),str):raise ValueError('Invalid GPU memory row')
        match=MEMORY.fullmatch(row['Name'])
        if not match:continue
        adapter,node=match[1].lower(),int(match[2]);used=row.get('DedicatedUsage')
        if type(used) is not int or not 0<=used<=2**44 or (adapter,node) in seen:raise ValueError('Invalid GPU memory counter')
        seen.add((adapter,node));memory[adapter]=memory.get(adapter,0)+used
    for row in payload['engines']:
        if not isinstance(row,dict) or not isinstance(row.get('Name'),str):raise ValueError('Invalid GPU engine row')
        match=ENGINE.fullmatch(row['Name'])
        if not match:continue
        value=row.get('UtilizationPercentage')
        if type(value) not in (int,float) or not math.isfinite(value) or not 0<=value<=100:raise ValueError('Invalid engine utilization')
        key=(match[1].lower(),int(match[2]),int(match[3]))
        engines[key]=engines.get(key,0)+value
    return [{'adapter':adapter,'dedicated_used_bytes':used,
             'busiest_engine_percent':min(100,max((v for k,v in engines.items() if k[0]==adapter),default=0)) if any(k[0]==adapter for k in engines) else None}
            for adapter,used in sorted(memory.items())]

def sample():
    if os.name!='nt':return []
    try:
        import ctypes
        buf=ctypes.create_unicode_buffer(32768)
        n=ctypes.windll.kernel32.GetSystemDirectoryW(buf,len(buf))
        if not 0<n<len(buf):return []
        exe=Path(buf.value)/'WindowsPowerShell'/'v1.0'/'powershell.exe'
        if not exe.is_file():return []
        result=subprocess.run([str(exe),'-NoLogo','-NoProfile','-NonInteractive','-Command',SCRIPT],
                              capture_output=True,timeout=8,check=True,creationflags=subprocess.CREATE_NO_WINDOW)
        if len(result.stdout)>2*1024*1024:return []
        return parse(json.loads(result.stdout.decode('utf-8-sig')))
    except (OSError,ValueError,AttributeError,subprocess.SubprocessError,RecursionError):return []
