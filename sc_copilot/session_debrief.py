"""Descriptive monitoring-session aggregates, not a verified gameplay session."""
import math
from .condition_trends import FIELDS

class Debrief:
    def __init__(self):
        self.frames=0
        self.first=None
        self.last=None
        self.metrics={field:[0,0] for field in FIELDS}

    def update(self,values,stamp):
        if type(stamp) not in (float,int) or not math.isfinite(stamp):
            return
        if self.last is not None and stamp<=self.last:
            return
        if self.first is None:self.first=stamp
        self.last=stamp
        self.frames+=1
        for field,threshold in FIELDS.items():
            v=values.get(field)
            if type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=100:
                continue
            self.metrics[field][0]+=1
            self.metrics[field][1]+=int(v<=threshold)

    def lesson_candidates(self):
        """Propose bounded historical checks, never infer cause or future outcome."""
        candidates=[]
        checks=(
            ('hull_pct','engineering','Hull','Review repair options and verify hull readings before departure.'),
            ('shield_pct','engineering','Shield','Review shield indicators and recovery conditions.'),
            ('hydrogen_fuel_pct','navigation','Hydrogen fuel','Verify hydrogen fuel and refueling options before travel.'),
            ('quantum_fuel_pct','navigation','Quantum fuel','Verify quantum fuel and intended route before departure.'),
        )
        for field,topic,label,guidance in checks:
            present,low=self.metrics[field]
            if present<3 or low<2:continue
            note=(f'Prior experimental monitoring: {label} was at/below the application advisory threshold in '
                  f'{low}/{present} usable frame receipts ({self.frames} total). {guidance} '
                  'Historical observations only; identity, cause and current condition unknown.')
            candidates.append((topic,note))
        return tuple(candidates)

    def report(self):
        if not self.frames:return 'Monitoring debrief: no accepted frame receipts.'
        lines=[f'Monitoring debrief: {self.frames} accepted frame receipts; {self.last-self.first:.1f}s between first and last receipt.',
               'Session-only aggregates across received frames, possibly multiple vehicles and reconnects.']
        for field,(present,low) in self.metrics.items():
            if present:
                lines.append(f'{field}: {present}/{self.frames} frames with usable values; {low}/{present} at/below application advisory threshold.')
            else:lines.append(f'{field}: no usable values.')
        lines.append('Frame counts are not distinct gameplay events or duration estimates. No inferred damage cause, performance score or current state. Not saved automatically.')
        return '\n'.join(lines)
