"""Read-only presentation of WDDM/DXGI samples and draft admission ceilings."""
import math
import re

GIB = 1024 ** 3
LUID = re.compile(r'luid_0x[0-9a-f]{8}_0x[0-9a-f]{8}', re.I)


def integer(value, minimum, maximum):
    return value if type(value) is int and minimum <= value <= maximum else None


def percent(value):
    return value if type(value) in (int, float) and math.isfinite(value) and 0 <= value <= 100 else None


def adapter_rows(rows):
    """Keep unambiguous hardware identities. Missing/invalid counters stay unknown."""
    if not isinstance(rows, list) or len(rows) > 64:
        raise ValueError('Invalid adapter inventory.')
    result = []
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError('Invalid adapter record.')
        identity = row.get('adapter')
        if not isinstance(identity, str) or not LUID.fullmatch(identity):
            raise ValueError('Invalid adapter identity.')
        identity = identity.lower()
        if identity in seen:
            raise ValueError('Duplicate adapter identity.')
        seen.add(identity)
        total = integer(row.get('capacity_bytes'), 1, 2**44)
        if row.get('software') is True or total is None:
            continue
        name = row.get('name')
        if not isinstance(name, str) or not name.strip() or len(name) > 128 or any(ord(c) < 32 for c in name):
            name = 'Unnamed hardware adapter'
        used = integer(row.get('dedicated_used_bytes'), 0, total)
        result.append({'adapter': identity, 'name': name, 'capacity_bytes': total,
                       'dedicated_used_bytes': used,
                       'free_bytes': total - used if used is not None else None,
                       'busiest_engine_percent': percent(row.get('busiest_engine_percent')),
                       'selectable': total >= 4 * GIB,
                       'configured_gib': min(128, total // GIB)})
    return result


def dedicated_headroom(total, used, configured_gib, reserve_gib):
    """Physical capacity and a configured ceiling both constrain estimated availability."""
    if (integer(total, 1, 2**44) is None or integer(used, 0, total) is None
            or integer(configured_gib, 1, 128) is None or integer(reserve_gib, 0, 96) is None
            or reserve_gib >= configured_gib):
        return None
    return max(0, min(total, configured_gib * GIB) - used - reserve_gib * GIB)


def snapshot(sample):
    if not isinstance(sample, dict) or not isinstance(sample.get('adapters'), list):
        raise ValueError('Resource sample unavailable.')
    return {'adapters': adapter_rows(sample['adapters']),
            'ram_bytes': integer(sample.get('ram_bytes'), 0, 2**50),
            'cpu_percent': percent(sample.get('cpu_percent')),
            'app_rss_bytes': integer(sample.get('app_rss_bytes'), 0, 2**50)}


def gib(value):
    return 'Unknown' if value is None else f'{value / GIB:.2f} GiB'


def percentage(value):
    return 'Unknown' if value is None else f'{value:.0f}%'


def policy_view(profile, sample):
    """Draft estimates, not a model admission decision or measured reservation."""
    from .model_policy import MODES
    selected = profile.get('gpu_adapter', '').lower()
    matched = [row for row in sample['adapters'] if row['adapter'] == selected]
    gpu = matched[0] if len(matched) == 1 else None
    workload = profile.get('workload', 'manual')
    mode = profile.get('performance', 'light')
    cpu = sample['cpu_percent']
    threads = int(profile['cpu_threads'])
    layers = int(profile['gpu_layers'])
    reserve = int(profile['ram_reserve']) * GIB
    vram = int(profile['vram_total'])
    vreserve = int(profile['vram_reserve'])
    available = sample['ram_bytes']
    ram_headroom = max(0, available - reserve) if available is not None else None
    gpu_headroom = dedicated_headroom(gpu['capacity_bytes'], gpu['dedicated_used_bytes'], vram, vreserve) if gpu else None
    bound = profile.get('gpu_bound') == 'on'
    if workload == 'gameplay':
        threads = min(threads, 2 if cpu is not None and cpu >= 85 else 4)
        mode = MODES[min(MODES.index(mode), MODES.index('balanced'))]
    warnings = []
    if workload == 'manual':
        warnings.append('Manual mode does not enforce managed RAM/VRAM or thread limits.')
    elif mode == 'offline':
        warnings.append('Knowledge-only mode; no model inference.')
    elif workload == 'desktop' and profile.get('hybrid') == 'on' and layers == 0:
        warnings.append('Explicit desktop CPU-only fallback; measured allocation still unverified.')
    else:
        if not gpu or not gpu['selectable']:
            warnings.append('No eligible selected GPU in this sample.')
        if not bound:
            warnings.append('Ollama device placement has not been independently confirmed.')
        if gpu_headroom is None:
            warnings.append('Selected GPU headroom unavailable or reservation invalid.')
        elif not gpu_headroom:
            warnings.append('No GPU room remains after the draft reservation.')
        if workload == 'gameplay' and gpu and gpu['busiest_engine_percent'] is None:
            warnings.append('AI GPU engine pressure unavailable.')
        if layers == 0:
            warnings.append('GPU layers set to zero; no managed GPU inference.')
    if ram_headroom is None:
        warnings.append('Available system RAM was not reported.')
    elif not ram_headroom:
        warnings.append('No RAM headroom remains after the draft reservation.')
    if cpu is None:
        warnings.append('System CPU pressure unavailable.')
    if vreserve >= vram:
        warnings.append('VRAM reserve must be below the configured ceiling.')
    return {'role': 'Intended AI GPU — marked verified by user; recheck after restart' if bound else 'Intended AI GPU — placement unverified',
            'selected': selected, 'mode': mode, 'threads': threads, 'layers': layers,
            'ram_headroom': ram_headroom, 'gpu_headroom': gpu_headroom, 'warnings': warnings}
