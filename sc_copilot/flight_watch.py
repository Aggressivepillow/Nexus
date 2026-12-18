"""Session-only advisory readings via the local SC Telemetry Deck web app."""
import io
import math
import re
import struct
import urllib.error
import urllib.request
import wave
from .core import NoRedirect, strict_small_json

BASE = 'http://127.0.0.1:8743/api/v1/'
HEIGHTS = (500, 200, 100, 50, 30, 20, 10, 5)
GEAR = 'VEHICLE_COMPONENT_DEPLOYMENT_STATE_'


def fetch(token, section):
    if section not in ('actor', 'vehicle', 'access/me'):
        raise ValueError('Unsupported section')
    if not re.fullmatch(r'sct_ext_[a-zA-Z0-9_\-.]{8,512}', token):
        raise ValueError('Use an external read token')
    path = section if section == 'access/me' else 'telemetry/' + section
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    req = urllib.request.Request(BASE + path, headers={'Authorization':'Bearer ' + token})
    try:
        with opener.open(req, timeout=0.6) as response:
            body = response.read(524289)
    except urllib.error.HTTPError as exc:
        if exc.code == 404 and section != 'access/me':
            return {}
        if exc.code in (401,403):
            raise PermissionError('Check external token and read permissions.') from exc
        raise
    if len(body) > 524288:
        raise ValueError('Oversized section')
    data = strict_small_json(body.decode('utf8'))
    if not isinstance(data, dict):
        raise ValueError('Invalid section')
    return data


def poll(token, first):
    if first:
        rights = fetch(token,'access/me').get('can', {})
        if not all(rights.get(k) is True for k in ('read.telemetry','read.ship','read.character')):
            raise PermissionError('Allow telemetry, ship and character reads.')
    return fetch(token,'vehicle'), fetch(token,'actor')


def value(obj, *keys):
    for key in keys:
        if not isinstance(obj,dict):
            return None
        camel = re.sub('_([a-z])',lambda m:m[1].upper(),key)
        obj = obj.get(key,obj.get(camel))
    return obj


def number(v):
    return type(v) in (float,int) and -1e9 <= v <= 1e9


def click_wav():
    # A short damped impulse, no recorded samples.
    audio = io.BytesIO()
    with wave.open(audio,'wb') as stream:
        stream.setparams((1,2,44100,0,'NONE',''))
        for i in range(480):
            signal = (math.sin(i*.47)+.55*math.sin(i*1.29))*math.exp(-i/58)
            stream.writeframesraw(struct.pack('<h',int(11500*signal)))
    return audio.getvalue()


class Watch:
    def __init__(self):
        self.previous = None
        self.stamp = None
        self.last = {}
        self.called = set()

    def update(self, vehicle, actor, now):
        raw = value(actor,'environment','ambient_radiation_rate')
        radiation = raw if number(raw) and raw > 0 else 0
        flight = value(vehicle,'state','flight')
        height = value(flight,'instruments','radar_altitude')
        gear = value(flight,'state','gear')
        landed = value(flight,'state','is_landed')
        messages = []
        if not number(height) or height < 0 or landed is True:
            self.previous = self.stamp = None
            self.called.clear()
            return radiation, None, None, messages
        old, stamp = self.previous, self.stamp
        self.previous, self.stamp = height, now
        if stamp is None or not 0.1 <= now-stamp <= 1.5:
            self.called.clear()
            return radiation, height, None, messages
        sink = (old-height)/(now-stamp)
        self.called = {h for h in self.called if height < h+max(4,h*.2)}
        if sink <= .2 or height > 500:
            return radiation, height, sink, messages
        def emit(key, text, interval):
            if now-self.last.get(key,-100) >= interval:
                messages.append(text)
                self.last[key] = now
        if sink >= 5 and height <= sink*3:
            emit('pull','Pull up!',2)
        elif sink >= 8 and height <= 150:
            emit('sink',f'Sink rate. {sink:.0f} meters per second.',4)
        if height <= 100 and gear not in (3,GEAR+'DEPLOYED'):
            emit('gear','Check gear.',8)
        crossed = {h for h in HEIGHTS if height <= h < old and h not in self.called}
        if crossed:
            self.called.update(crossed)
            messages.append(f'{height:.0f} meters.')
        return radiation, height, sink, messages
