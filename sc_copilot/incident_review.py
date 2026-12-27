"""Selected log tail only. Return structured findings, never arbitrary log lines."""
from collections import deque
from pathlib import Path
import re
from . import eastern

DEATH = re.compile(r"<Actor Death>\s*(?:CActor::Kill:\s*)?'([^']{1,100})'", re.I)
STAMP = re.compile(r'^<([0-9T:.+Z -]{10,36})>')
CRASH = re.compile(r'\b(EXCEPTION_ACCESS_VIOLATION|EXCEPTION_STACK_OVERFLOW|EXCEPTION_ILLEGAL_INSTRUCTION|DXGI_ERROR_DEVICE_(?:HUNG|REMOVED|RESET))\b',re.I)


def review(lines, handle):
    handle = handle.strip().casefold()
    findings = deque(maxlen=40)
    registered = False
    for line in lines:
        if len(line)>8192:
            continue
        if '<Register Service>' in line and 'sc.game.telemetry.v1.GameTelemetryService' in line:
            registered = True
        stamp = STAMP.match(line)
        when = eastern.shown(stamp[1], True) if stamp else 'Time unknown'
        death = DEATH.search(line)
        if death and handle and death[1].casefold() == handle:
            damage = re.search(r"\b(?:damage\s*type|DamageType)\s*[:=]?\s*['\"]?([\w.-]{1,60})", line, re.I)
            weapon = re.search(r"\busing\s+'([\w. -]{1,100})'",line,re.I)
            killer = re.search(r"\bkilled by\s+'([^']{1,100})'",line,re.I)
            source = ('self' if killer[1].casefold()==handle else 'another entity') if killer else 'unknown'
            detail = damage[1] if damage else 'cause unknown'
            if weapon:
                detail += ' · ' + weapon[1]
            findings.append(f'{when} · Character death · {detail} · source {source}')
        crash = CRASH.search(line)
        flag = re.search(r'Is (GPU crash|out of system memory|out of video memory|fatal error|out of memory)\s*:\s*Yes\b',line,re.I)
        if crash or flag:
            findings.append(f'{when} · Client diagnostic · {(crash or flag)[1]}')
    status = 'Telemetry registration seen in log (historical only).' if registered else 'No telemetry registration marker in excerpt.'
    return '\n'.join([status, *findings, 'Client errors do not establish an in-game cause of death.'] if findings else
                     [status, 'No matching death or crash markers. Cause unknown.'])


def read_log(path, handle):
    with Path(path).open('rb') as stream:
        start = max(0,stream.seek(0,2)-8*1024*1024)
        stream.seek(start)
        raw = stream.read(8*1024*1024)
    if start:
        raw = raw.partition(b'\n')[2]
    return review(raw.decode('utf8','replace').splitlines(),handle)
