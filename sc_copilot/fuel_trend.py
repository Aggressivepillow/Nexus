"""Short-term projections from player confirmation times for the current ship."""
from collections import deque
from dataclasses import dataclass

from .fuel_advisor import LOW

WINDOW = 300
MIN_SPAN = 60
WARN_MINUTES = 5


@dataclass(frozen=True)
class Estimate:
    rate: float
    minutes_to_low: float
    threshold: int = LOW

    @property
    def approaching(self):
        return 0 < self.minutes_to_low <= WARN_MINUTES

    def describe(self, label):
        text = f'{label} estimated use {self.rate:.1f} percentage points/min.'
        if self.approaching:
            interval = 'under a minute' if self.minutes_to_low < 1 else f'about {self.minutes_to_low:.1f} min'
            text += (f' Low fuel warning. At this pace, {self.threshold}% in {interval} from the last report.'
                     ' Check the gauge and plan a refuel.')
        return text


class FuelTrend:
    def __init__(self):
        self.samples = deque(maxlen=64)

    def add(self, now, value, ttl):
        if self.samples:
            last, previous = self.samples[-1]
            if not 0 < now-last <= ttl or value > previous:
                self.samples.clear()
        while self.samples and now-self.samples[0][0] > WINDOW:
            self.samples.popleft()
        self.samples.append((now, value))

    def estimate(self, threshold=LOW):
        if len(self.samples) < 3:
            return None
        start, initial = self.samples[0]
        end, latest = self.samples[-1]
        span = end-start
        if span < MIN_SPAN or latest >= self.samples[-2][1]:
            return None
        # One isolated drop (for example, a single quantum jump) is insufficient.
        if len({value for _, value in self.samples}) < 3 or initial-latest < 2:
            return None
        rate = (initial-latest)*60/span
        return Estimate(rate, max(0, latest-threshold)/rate, threshold)
