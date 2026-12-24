"""Automatic "Pull up" and collision callouts from official telemetry (play-test 2026-12-21: neither was ever heard).

Before this, "Pull up!" existed only inside the Flight warnings window with its own two switches, and the proximity light
was only drawn. This runs whenever telemetry is connected and "Speak advisory alerts" is on. Advice only: nothing here
sends an action.

What the telemetry can and cannot tell: radar altitude is the height above the ground straight below, and the vertical
speed is climb or descent, so a dive or ground rising under the ship is seen. There is no direction or distance to an
obstacle ahead. For that the only signal is the ship's own proximity warning light. Units come from the SDK 5.0.4 comments
(meters, meters per second). Thresholds are Nexus's own and not yet tuned in flight.
"""
from collections import deque
import math

WINDOW=1.2               # seconds of radar readings used for the closure rate
CEILING=1500             # no ground warning above this radar altitude
SINK,SECONDS=8,4         # flying: closing at least this fast with less than this many seconds to the ground
LANDING_SINK,LANDING_SECONDS=12,2.5   # gear down and slow: only for a descent that is really too fast
LANDING_SPEED=60
CONFIRM=2                # consecutive samples, so one jump in the terrain reading says nothing
PULL_REPEAT=4            # seconds between callouts while the danger lasts
NEAR_SPEED=30            # from this speed the light is called a collision warning, below it (hangar, docking) a proximity warning
NEAR_MOVING=1            # standing still next to a wall says nothing
HANGAR_REPEAT=20         # a light that flickers between hangar walls is not repeated sooner
NEAR_REPEAT=10
NEAR_CLEAR=3             # the light must be out this long before it counts as a new warning
DOWN='VEHICLE_COMPONENT_DEPLOYMENT_STATE_DEPLOYED'


def _number(value,low=-1e6,high=1e7):
    return type(value) in (int,float) and math.isfinite(value) and low<=value<=high


class TerrainWatch:
    def __init__(self):self.reset()
    def reset(self):
        self.heights=deque();self.danger=0;self.pulled=None;self.near_lit=None;self.near_said=None;self.near_on=False

    def closure(self,height,vs,speed,now):
        """Meters per second towards the ground: the faster of the instrument and the radar readings of the last second."""
        while self.heights and not 0<=now-self.heights[0][0]<=WINDOW:self.heights.popleft()
        self.heights.append((now,height));start,first=self.heights[0]
        rate=max(0.0,-vs) if _number(vs) else 0.0
        if now-start>=0.4:
            rising=(first-height)/(now-start)
            rate=max(rate,min(rising,speed) if _number(speed,0) else rising)   # a cliff edge can't close faster than the ship flies
        return rate

    def pulling(self,now):
        """The ground warning is still going: it repeats, so nothing else should start in between."""
        return self.danger>=CONFIRM and self.pulled is not None and 0<=now-self.pulled<PULL_REPEAT+1

    def update(self,values,now):
        """The callout to say now, or None. values: the latest fresh telemetry, {} when stale."""
        if not isinstance(values,dict) or not values or values.get('landed') is not False or values.get('vehicle_type') not in (None,'spaceship') or values.get('qt_state')=='traveling' or not _number(now,0,math.inf):
            self.reset();return None
        return self.ground(values,now) or self.near(values,now)

    def ground(self,values,now):
        height=values.get('radar_altitude_raw');speed=values.get('speed_raw')
        # Altitude is only sent near a planet or moon; without it a zero radar altitude is just empty space.
        if not _number(values.get('altitude_raw')) or not _number(height,0.5,CEILING):
            self.heights.clear();self.danger=0;return None
        rate=self.closure(height,values.get('vertical_speed_indicator_raw'),speed,now)
        landing=values.get('landing_gear')==DOWN and _number(speed,0) and speed<=LANDING_SPEED
        sink,seconds=(LANDING_SINK,LANDING_SECONDS) if landing else (SINK,SECONDS)
        self.danger=self.danger+1 if rate>=sink and height<=rate*seconds else 0
        if self.danger<CONFIRM or self.pulled is not None and now-self.pulled<PULL_REPEAT:return None
        self.pulled=now
        return 'Pull up! Pull up!'

    def near(self,values,now):
        state=values.get('warning_proximity');speed=values.get('speed_raw')
        if not isinstance(state,str) or not ('_MAJOR_' in state or '_MINOR_' in state):
            if self.near_lit is not None and now-self.near_lit>=NEAR_CLEAR:self.near_on=False
            return None
        self.near_lit=now
        fast=_number(speed,NEAR_SPEED)
        if self.near_on or not _number(speed,NEAR_MOVING) or self.near_said is not None and now-self.near_said<(NEAR_REPEAT if fast else HANGAR_REPEAT):return None
        self.near_on=True;self.near_said=now
        return 'Collision warning!' if fast else 'Proximity warning. Something is close.'
