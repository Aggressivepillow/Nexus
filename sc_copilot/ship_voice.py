"""Exact local companion commands. No controls are sent to the game."""
from . import eastern
from .game_input_policy import normalized
from .manual_awareness import LABELS
from .hud_history import FIELDS, HudHistory, ShipStore
from .hud_profiles import Profiles
from . import ship_callsigns
from .manual_awareness import load_limits
from . import warning_presets as presets


def parse(text):
    from .ship_preflight import parse_preflight
    from .ship_postflight import parse_postflight
    from .mission_lifecycle import parse_mission
    phrase = normalized(text)
    lifecycle = parse_mission(phrase)
    if lifecycle:
        return lifecycle
    postflight = parse_postflight(phrase)
    if postflight:
        return postflight
    preflight = parse_preflight(phrase)
    if preflight:
        return preflight
    if phrase in ('report flight advice', 'give me flight advice', 'report flight recommendations'):
        return 'advice', ''
    if phrase in ('report ship performance', 'report ship performance summary'):
        return 'performance', ''
    if phrase in ('list callsigns', 'list ship callsigns', 'list call signs', 'list ship call signs'):
        return 'callsigns', ''
    if phrase in ('list saved ships', 'list ship profiles'):
        return 'list', ''
    if phrase in ('which ship is selected', 'report selected ship'):
        return 'current', ''
    for prefix in ('select ship ', 'switch to ship ', 'switch ship to '):
        if phrase.startswith(prefix):
            name = phrase[len(prefix):]
            if 1 <= len(name) <= 64 and all(c.isalnum() or c in " -_'" for c in name) and any(c.isalnum() for c in name):
                return 'select', name
            return None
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


def ship_names(data, settings, current='', callsigns=None):
    if callsigns is None:
        callsigns = ship_callsigns.read(data)
    saved = (Profiles.ships(data/'hud-profiles.sqlite3')
             + ShipStore(data/'hud-history.sqlite3').ships() + (presets.ships(settings) if settings is not None else []))
    saved.extend(ship for _, ship in callsigns.values())
    if current:
        saved.append(current)
    return sorted({name.casefold(): name for name in saved}.values(), key=str.casefold)


def switch_ship(owner, data, settings, name):
    """Load the destination before discarding any readings or pending scans."""
    if name.casefold() == owner.hud_history.ship.casefold():
        return False
    from .mission_lifecycle import ledger_for
    if ledger_for(owner).active:
        raise ValueError('Close or abandon the active mission record before switching ships.')
    history = HudHistory(data/'hud-history.sqlite3', name) if name else owner.session_history
    limits = presets.selected(settings, name) or load_limits(settings)
    owner.stop_screenshot_watch()
    owner.manual_awareness.clear()
    owner.manual_awareness.set_limits(limits)
    if not name:history.start_session()
    owner.hud_history = history
    owner._preflight_checklists = None
    owner._postflight_checklists = None
    owner.ship_button.setText('HUD ship · '+(name.replace('&','&&') or 'Session only'))
    return True


def selection_response(owner, data, settings, command):
    action, name = command
    current = owner.hud_history.ship
    if action == 'performance':
        return (current or 'Current session')+'. '+owner.hud_history.performance().replace(' pp',' percentage points')
    if action == 'current':
        return f'Selected ship is {current}.' if current else 'Session only. No ship selected.'
    try:
        callsigns = ship_callsigns.read(data)
        if action == 'callsigns':
            entries = [f'{label} for {ship}' for label,ship in callsigns.values()]
            if not entries:
                return 'No callsigns saved. Open Ship callsigns in Operations.'
            extra = f' and {len(entries)-10} more' if len(entries)>10 else ''
            return 'Ship callsigns. '+', '.join(entries[:10])+extra+'.'
        names = ship_names(data, settings, current, callsigns)
        if action == 'list':
            if not names:
                return 'No saved ships. Choose a HUD ship and save a profile, preset or reading first.'
            extra = f' and {len(names)-10} more in the HUD ship menu' if len(names)>10 else ''
            return 'Available ships include '+', '.join(names[:10])+extra+'.'
        matches = ship_callsigns.matches(names, callsigns, name)
        if not matches:
            return 'No matching saved ship. Say “list saved ships” to hear available names.'
        if len(matches)>1:
            return 'Multiple ships match. Use a full name from '+', '.join(sorted(matches)[:5])+'.'
        target = next(iter(matches))
        from .mission_lifecycle import ledger_for
        if ledger_for(owner).active and target.casefold()!=current.casefold():
            return 'Close or abandon the active mission record before switching ships.'
        if not switch_ship(owner, data, settings, target):
            return f'{target} is already selected.'
        return (f'Selected {target}. {presets.preset_name(owner.manual_awareness.limits)} warnings. '
                'Current readings cleared. Folder monitoring is off.')
    except (ValueError, OSError):
        return 'Ship profiles unavailable. Selection unchanged.'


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
        if name:
            try:
                data = history_path.parent
                callsigns = ship_callsigns.read(data)
                if name in callsigns:
                    names = ship_names(data, settings, ship, callsigns)
                    matches = ship_callsigns.matches(names, callsigns, name)
                    if len(matches)!=1:
                        return 'Multiple ships match. Use a full ship name or edit your callsigns.'
                    name = next(iter(matches)).casefold()
            except (ValueError,OSError):
                return 'Saved ship profiles are unavailable.'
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
        return (f'{match}. Historical screenshot confirmed {stamp:%Y-%m-%d} at {eastern.clock(stamp)}. '
                + ', '.join(readings)+'. Current conditions unknown.')
    if action == 'preset':
        limits = ', '.join(f'{LABELS[key]} {store.limits[key]}%' for key in FIELDS)
        return f'{ship or "Current session"}. {presets.preset_name(store.limits)} warnings. {limits}.'
    if action != 'set':
        return None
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
