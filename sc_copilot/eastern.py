"""Every clock time Nexus shows or says, and every clock time the player gives it: 12-hour, US Eastern.

Owner request 2026-12-27. The daylight saving rule in force since 2007 is worked out here (second Sunday of March to first
Sunday of November, both at 2 AM), because Windows gives Python no time zone data and the tzdata package would be one more
dependency in the build. Saved records keep their own formats (mostly UTC); they are turned into Eastern when shown.
"""
import time
from datetime import datetime, timedelta, timezone

EPOCH = datetime(1970, 1, 1)


def _sunday(year, month, nth):
    first = datetime(year, month, 1)
    return first + timedelta(days=(6 - first.weekday()) % 7 + 7 * (nth - 1))


def wall(at):
    """Seconds since 1970 as the Eastern date and time on a clock (a datetime without a zone)."""
    utc = EPOCH + timedelta(seconds=at)
    # 2 AM standard time is 07:00 UTC; 2 AM daylight time is 06:00 UTC.
    summer = _sunday(utc.year, 3, 2) + timedelta(hours=7) <= utc < _sunday(utc.year, 11, 1) + timedelta(hours=6)
    return utc - timedelta(hours=4 if summer else 5)


def instants(moment):
    """All real instants for an Eastern clock reading, in chronological order."""
    since = (moment - EPOCH).total_seconds()
    return tuple(t for t in (since + 4 * 3600, since + 5 * 3600) if wall(t) == moment)


def epoch(moment):
    """Use the first occurrence of a repeated hour for an explicitly dated event."""
    choices = instants(moment)
    if not choices:
        raise ValueError('That Eastern time does not exist when clocks spring forward. Choose another time.')
    return choices[0]


def now():
    return wall(time.time())


def _moment(value):
    return value if isinstance(value, datetime) else wall(value)


def clock(value, seconds=False):
    """'9:05 PM' for seconds since 1970, or for a datetime that is already an Eastern clock time."""
    moment = _moment(value)
    form = '%I:%M:%S' if seconds else '%I:%M'
    return moment.strftime(form).lstrip('0') + (' PM' if moment.hour >= 12 else ' AM')


def stamp(value, seconds=False):
    """'2026-12-27 9:05 PM'."""
    moment = _moment(value)
    return f'{moment:%Y-%m-%d} {clock(moment, seconds)}'


def shown(text, seconds=False):
    """A saved UTC stamp ('... UTC' or ISO with a zone) as '2026-12-27 3:05 PM ET'. Anything else comes back unchanged."""
    if not isinstance(text, str):
        return text
    raw = text[:-4] + '+00:00' if text.endswith(' UTC') else text.replace('Z', '+00:00')
    try:
        moment = datetime.fromisoformat(raw)
        if moment.tzinfo is None:
            return text
        return stamp(moment.astimezone(timezone.utc).timestamp(), seconds) + ' ET'
    except (ValueError, OverflowError):
        return text
