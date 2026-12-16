"""Compatibility entry point: active game endpoint probing is retired."""
def probe(connector=None):
    return 'Live game endpoint probing unavailable in the personal-only standalone build. No connection attempted.'
