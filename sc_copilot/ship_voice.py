"""Exact local companion commands. No controls are sent to the game."""
from .game_input_policy import normalized
from .manual_awareness import LABELS
from .hud_history import FIELDS, ShipStore
from . import warning_presets as presets


def parse(text):
    phrase = normalized(text)
    if phrase in ('report ship status', 'report current ship status', 'what is my reported ship status'):
        return 'status', ''
    if phrase in ('report warning preset', 'what is my warning preset'):
        return 'preset', ''
    if phrase.startswith('report ship status for '):
        name = phrase[len('report ship status for '):]
        if 1 <= len(name) <= 64 and all(c.isalnum() or c in " -_'" for c in name):
            return 'status', name
    if phrase == 'use shared warning limits':
        return 'set', presets.SHARED
    for name in presets.PRESETS:
        key = name.casefold()
        if phrase in (f'use {key} warning preset', f'switch to {key} warning preset',
                      f'set warning preset to {key}'):
            return 'set', name
    return None


def current_status(store, ship, now):
    fresh = store.fresh(now)
    lines = [f'{ship or "Current session"}. {presets.preset_name(store.limits)} warnings.']
    if not fresh:
        return ' '.join(lines + ['No current reports. Confirm new HUD readings.'])
    for field, (value, age) in fresh.items():
        reading = ('breathable' if value else 'non-breathable') if field=='environment_breathable' else f'{value:g}%'
        lines.append(f'{LABELS[field]} {reading}, reported {int(age)} seconds ago.')
    missing = [LABELS[field] for field in FIELDS if field not in fresh]
    if missing:
        lines.append('Unknown or expired readings for '+', '.join(missing)+'.')
    lines.extend(store.message(row,now) for row in store.warnings(now))
    return ' '.join(lines)


def respond(command, store, ship, settings, history_path, now):
    action, name = command
    if action == 'status':
        if not name or name == ship.casefold():
            return current_status(store,ship,now)
        try:
            history = ShipStore(history_path)
            match = next((s for s in history.ships() if s.casefold()==name),None)
            rows = history.load(match) if match else []
        except OSError:
            return 'Saved ship history is unavailable.'
        if not rows:
            return 'No saved screenshot report for that ship. The selected ship is unchanged.'
        stamp, values = rows[-1]
        readings = [f'{LABELS[key]} {value:g}%' for key,value in zip(FIELDS,values) if value is not None]
        return (f'{match}. Historical screenshot confirmed {stamp:%Y-%m-%d at %H:%M}. '
                + ', '.join(readings)+'. Current conditions unknown.')
    if action == 'preset':
        limits = ', '.join(f'{LABELS[key]} {store.limits[key]}%' for key in FIELDS)
        return f'{ship or "Current session"}. {presets.preset_name(store.limits)} warnings. {limits}.'
    if not ship:
        return 'Select a HUD ship first. Shared warning settings are unchanged.'
    from PySide6.QtCore import QSettings
    inherit = name == presets.SHARED
    limits = presets.save(settings, ship, presets.PRESETS.get(name), inherit)
    store.set_limits(limits)
    scope = 'Shared limits' if inherit else name+' warning preset'
    reply = f'{scope} applied to {ship}.'
    if settings.status()!=QSettings.Status.NoError:
        reply += ' Could not save these limits to disk.'
    return reply
