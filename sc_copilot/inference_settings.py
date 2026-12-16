"""User inference ceilings; never expand the selected/admitted profile."""

OPTIONS = {
    'context_cap': (0, 4096, 8192, 12288, 16384),
    'generation_cap': (0, 128, 256, 350, 650, 1000, 1500),
}
DEFAULTS = {'context_cap': 0, 'generation_cap': 0, 'temperature_percent': 20}


def validate(key, value):
    """Validate persisted canonical integer strings; empty deletes a preference."""
    if key not in DEFAULTS:
        raise ValueError('Unknown inference setting.')
    if value == '':
        return
    if not isinstance(value, str) or not value.isascii() or not value.isdecimal() or len(value) > 5:
        raise ValueError('Invalid inference setting.')
    number = int(value)
    if str(number) != value or (key in OPTIONS and number not in OPTIONS[key]) or (key == 'temperature_percent' and not 0 <= number <= 100):
        raise ValueError('Inference setting outside supported range.')


def values(profile):
    """Treat absent or corrupt values as defaults, not an expanded budget."""
    result = DEFAULTS.copy()
    for key in result:
        value = profile.get(key, '')
        try:
            validate(key, value)
            if value:
                result[key] = int(value)
        except ValueError:
            pass
    return result


def effective(performance, profile):
    ctx, predict, keep = performance
    settings = values(profile)
    return (min(ctx, settings['context_cap'] or ctx),
            min(predict, settings['generation_cap'] or predict), keep), settings['temperature_percent'] / 100
