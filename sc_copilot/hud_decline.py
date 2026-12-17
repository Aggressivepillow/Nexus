"""Short-lived threshold estimates from confirmed HUD reports for one ship."""
from collections import deque
from dataclasses import dataclass

MIN_SPAN = 10
MAX_GAP = 30
HORIZON = 60


@dataclass(frozen=True)
class Decline:
    threshold: int
    rate: float
    seconds: float

    @property
    def approaching(self):
        return self.seconds <= HORIZON

    def describe(self, label):
        text = f'{label} declined by {self.rate:.2f} percentage points/s across recent reports.'
        if self.approaching:
            interval = 'under a second' if self.seconds < 1 else f'about {self.seconds:.0f} seconds'
            text += (f' At that pace, {label.lower()} could reach {self.threshold}% '
                     f'in {interval} from the last report. Check the HUD now.')
        return text


class ConditionTrend:
    def __init__(self, threshold):
        self.threshold = threshold
        self.samples = deque(maxlen=64)

    def add(self, now, value):
        if self.samples:
            stamp, previous = self.samples[-1]
            if not 0 < now-stamp <= MAX_GAP or value >= previous:
                self.samples.clear()
        while self.samples and now-self.samples[0][0] > HORIZON:
            self.samples.popleft()
        self.samples.append((now, value))

    def estimate(self, now):
        if len(self.samples) < 3:
            return None
        start, first = self.samples[0]
        end, last = self.samples[-1]
        if (last <= self.threshold or end-start < MIN_SPAN or first-last < 2
                or not 0 <= now-end <= MAX_GAP):
            return None
        rate = (first-last)/(end-start)
        seconds = (last-self.threshold)/rate
        # A projected crossing never becomes an observed low reading.
        if now-end >= seconds:
            return None
        return Decline(self.threshold, rate, seconds)
