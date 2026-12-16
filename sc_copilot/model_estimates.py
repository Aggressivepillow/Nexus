"""Conservative file-size/context heuristics, not measurements of model allocation."""
from .inference_settings import effective
from .intelligence import PROFILES

GIB = 1024**3


def estimate_memory(size, mode, profile, floor_gib=0):
    """Keep the previous admission floor; reserve extra room for long contexts."""
    if type(size) is not int or not 0 < size <= 2**44:
        raise ValueError('Invalid installed model size.')
    if mode not in PROFILES or mode == 'offline':
        raise ValueError('Choose an inference profile.')
    if type(floor_gib) is not int or not 0 <= floor_gib <= 128:
        raise ValueError('Invalid model memory floor.')
    context, _, _ = effective(PROFILES[mode], profile)[0]
    # Runtime and KV-cache overhead vary by architecture, quantization and server.
    # Maintain at least the old 2 GiB margin even with a smaller context cap.
    margin = max(2, (context + 4095) // 4096) * GIB
    return {'size_bytes':size, 'context':context, 'margin_bytes':margin,
            'estimate_bytes':max(floor_gib * GIB, size + margin)}


def fit_report(profile, model, sample, inventory, running):
    """Read-only comparison of prospective tiers using one fresh sample."""
    from .model_policy import DEFAULTS, MODELS, MODES, choose_sample, managed_budget
    from .resource_view import snapshot, policy_view, gib
    from .core import validate_local_model
    p = {**DEFAULTS, **profile}
    mode = p.get('performance', 'light')
    if mode not in MODES:
        raise ValueError('Invalid performance profile.')
    view = policy_view(p, snapshot(sample))
    lines = ['Installed model fit — unsaved settings and current hardware sample',
             'Estimates use reported model file size, context and conservative tier floors; not measured VRAM/RAM allocations.',
             'RAM after reserve: ' + gib(view['ram_headroom']),
             'Selected GPU after reserve: ' + gib(view['gpu_headroom']),
             view['role'] + '.',
             'Managed maximum: ' + mode + ' | Draft workload: ' + p['workload'], '',
             'Managed model candidates (each at its own effective context):']
    for tier, (name, floor) in MODELS.items():
        if name not in inventory:
            lines.append(f'{name} / {tier}: not installed')
            continue
        estimate = estimate_memory(inventory[name], tier, p, floor)
        amount = estimate['estimate_bytes']
        def fits(room):
            return 'unknown' if room is None else ('fits estimate' if amount <= room else 'below estimate')
        lines.append(f"{name} / {tier}: file {gib(estimate['size_bytes'])}; "
                     f"context {estimate['context']:,}; estimated {gib(amount)}; "
                     f"RAM {fits(view['ram_headroom'])}; GPU {fits(view['gpu_headroom'])}.")
    lines.extend(['', 'Selected manual model:'])
    try:
        name = validate_local_model(model)
    except ValueError:
        lines.append('Invalid or cloud-labelled model name.')
    else:
        if name not in inventory:
            lines.append(name + ': not installed.')
        elif mode == 'offline':
            lines.append(name + ': knowledge-only profile; no inference.')
        else:
            floor = next((floor for candidate, floor in MODELS.values() if candidate == name), 0)
            estimate = estimate_memory(inventory[name], mode, p, floor)
            lines.append(f"{name}: file {gib(estimate['size_bytes'])}; context {estimate['context']:,}; "
                         f"estimated {gib(estimate['estimate_bytes'])}. Manual mode is not managed admission.")
    lines.extend(['', 'Managed recommendations with current draft limits:'])
    for workload in ('gameplay', 'desktop'):
        if running:
            lines.append(f'{workload.title()}: offline — Ollama already has resident models; wait for release and sample again.')
            continue
        draft = {**p, 'workload':workload}
        result, reason = choose_sample(draft, sample, inventory)
        if result is None:
            lines.append(f'{workload.title()}: offline — {reason}.')
            continue
        name, tier, threads, layers = result
        context, predict, _ = effective(managed_budget(PROFILES[tier], draft), draft)[0]
        layer_label = 'server default' if layers == -1 else str(layers)
        lines.append(f'{workload.title()}: {name} / {tier}; {context:,} context tokens, '
                     f'{predict:,} generation cap, {threads} CPU threads, GPU layers {layer_label}. {reason}.')
    lines.extend(['', 'The recommendations are the largest allowlisted tier admitted by the sampled policy, not accuracy or speed benchmarks.',
                  'No GPU pooling, download, inference, model unload or settings change performed. Actual placement and performance require a separate test.'])
    return '\n'.join(lines)


def review(profile, model):
    """Explicit local inspection only, no inference or model lifecycle actions."""
    from .model_policy import installed
    from .model_diagnostics import residency
    from .resource_monitor import collect
    inventory = installed()
    running = residency()['models']
    return fit_report(profile, model, collect(), inventory, running)
