"""Experimental event types; no event IDs, player IDs or source timestamps."""
from collections import deque
from dataclasses import dataclass
import math
from .flight_fields import descriptor_at
from google.protobuf.descriptor import FieldDescriptor as F

LABELS={'GAME_EVENT_TYPE_ACTOR_'+key:label for key,label in (
    ('SPAWN','Spawn'),('DEAD','Death'),('ENTER_SEAT','Seat entry'),
    ('LEAVE_SEAT','Seat exit'),('RESPAWN','Respawn'),('DOWNED','Downed'))}
LIMIT=64
HISTORY=100
COOLDOWN=10

def compatible(descriptor):
    parent=descriptor_at(descriptor,'events')
    if parent is None or parent.type!=F.TYPE_MESSAGE:return False
    rows=parent.message_type.fields_by_name.get('events')
    if rows is None or not rows.is_repeated or rows.type!=F.TYPE_MESSAGE:return False
    field=rows.message_type.fields_by_name.get('type')
    return (field is not None and not field.is_repeated and field.type==F.TYPE_ENUM
            and all(name in field.enum_type.values_by_name for name in LABELS))

def project(frame,present):
    if not compatible(frame.DESCRIPTOR):return ()
    rows=present(frame,'events.events')
    if rows is None or len(rows)>LIMIT:return ()
    result=[]
    for row in rows:
        value=present(row,'type')
        member=row.DESCRIPTOR.fields_by_name['type'].enum_type.values_by_number.get(value) if type(value) is int else None
        if member is not None and member.name in LABELS and member.name not in result:result.append(member.name)
    return tuple(result)

@dataclass(frozen=True)
class Event:
    kind:str
    received:float
    def describe(self):
        return LABELS[self.kind]+' event reported by experimental telemetry; actor identity and occurrence time unknown.'

class Tracker:
    def __init__(self):
        self.history=deque(maxlen=HISTORY)
        self.pending=deque(maxlen=HISTORY)
        self.last={}
        self.received=None
    def reset_stream(self):
        self.pending.clear()
        self.received=None
    def clear(self):
        self.history.clear();self.pending.clear()
        # Preserve cooldown across clearing and reconnecting.
    def update(self,kinds,now):
        if type(now) not in (float,int) or not math.isfinite(now):return
        if self.received is not None and now<=self.received:return
        self.received=now
        if not isinstance(kinds,(tuple,list)) or len(kinds)>LIMIT:return
        for kind in kinds:
            if not isinstance(kind,str) or kind not in LABELS:continue
            if now-self.last.get(kind,-math.inf)<COOLDOWN:continue
            event=Event(kind,now)
            self.last[kind]=now;self.history.append(event);self.pending.append(event)
    def drain(self,now):
        if type(now) not in (int,float) or not math.isfinite(now):return ()
        result=tuple(e for e in self.pending if 0<=now-e.received<=3)
        self.pending.clear()
        return result
    def report(self,now):
        lines=['Experimental gameplay event receipts (session only; not an exact event count or confirmed current state).']
        for event in self.history:
            age=now-event.received
            if 0<=age and math.isfinite(age):lines.append(f'{age:.1f}s since local receipt: '+event.describe())
        if len(lines)==1:lines.append('No retained event observations.')
        lines.append('Same event type suppressed within ten seconds, including across reconnects. Genuine repeated events may be omitted; replay cannot be ruled out.')
        return '\n'.join(lines)
