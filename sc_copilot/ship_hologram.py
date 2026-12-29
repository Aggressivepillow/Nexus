"""The live shield hologram's facts: which converted model is the ship you are in, and where its shield sides go (no Qt).

Owner request 2026-12-26. The ship comes from the official telemetry's class name; the model is one the owner's separate
add-on converted into DATA/models (see model_view.py). Exact names only, so a variant never borrows another ship's shape.
The model is read on a thread of its own, so boarding never stalls the window.
"""
import math
import threading

from . import model_view

SPANS = {4: ((-45, 90), (135, 90), (225, 90), (45, 90)),   # front, back, left, right: (first angle, width), 0 is the nose
         2: ((-90, 180), (90, 180)), 1: ((0, 360),)}


def find(ship_class, listing):
    """The converted ship with exactly this class name (any letter case), or None."""
    wanted = str(ship_class or '').casefold()
    return next((m for m in listing if m['kind'] == 'ship' and m['id'].casefold() == wanted), None) if wanted else None


def build(folder, entry, listing):
    """The ship with the items chosen on the 3D view page, without pictures (a hologram does not use them)."""
    items = {m['id']: m for m in listing if m['kind'] == 'item'}
    picks = model_view.chosen(entry, model_view.read_choices(folder), items)
    attached = []
    for point in entry['points']:
        ident, item = picks.get(point['name'], ''), None
        if ident:
            try:
                item = model_view.load(items[ident]['path'])
            except (OSError, ValueError):
                pass               # that gun is left off; the ship is still shown
        attached.append((point, ident, item))
    model = model_view.compose(model_view.load(entry['path']), attached)
    return {**model, 'images': {}, 'draws': [{**d, 'textures': {}} for d in model['draws']]}


def ring(model):
    """(centre, radius) of the flat shield ring around a model: in its own x/z plane, a little outside hull and wings."""
    low, high = model['low'], model['high']
    centre = tuple((a + b) / 2 for a, b in zip(low, high))
    return centre, max(high[0] - low[0], high[2] - low[2]) / 2 * 1.08


def arc_points(centre, radius, first, width, step=5):
    """Points of a ring piece. Converted ships face -z with +x to their right, so 0 degrees is the nose and 90 the right."""
    count = max(1, math.ceil(abs(width) / step))
    return [(centre[0] + radius * math.sin(math.radians(first + width * i / count)), centre[1],
             centre[2] - radius * math.cos(math.radians(first + width * i / count))) for i in range(count + 1)]


class Loader:
    """The model for the ship you are in. `get` answers at once: the model, or None while it loads or when there is none."""

    def __init__(self, folder, start=None):
        self.folder, self.ship, self.model, self.lock = folder, None, None, threading.Lock()
        self.start = start or (lambda work: threading.Thread(target=work, name='ship-hologram', daemon=True).start())

    def get(self, ship_class):
        with self.lock:
            if ship_class == self.ship:
                return self.model
            self.ship, self.model = ship_class, None
        if ship_class:
            self.start(lambda: self.read(ship_class))
        with self.lock:
            return self.model

    def read(self, ship_class):
        try:
            listing = model_view.listing(self.folder)
            entry = find(ship_class, listing)
            model = build(self.folder, entry, listing) if entry else None
        except (OSError, ValueError, MemoryError):
            model = None           # a damaged model leaves the flat outline
        if model is None:
            from .hull_schematic import from_local
            model = from_local(self.folder, ship_class)
        with self.lock:
            if ship_class == self.ship:
                self.model = model
