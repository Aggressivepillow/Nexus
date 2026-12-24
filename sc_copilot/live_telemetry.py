"""Offline descriptor inspection and synthetic observation projection. No live transport."""
import hashlib
import math
import re
import time
from pathlib import Path

SERVICE='sc.game.telemetry.v1.GameTelemetryService'
MAX_SCHEMA=1024*1024


def schema(path):
    from google.protobuf import descriptor_pb2, descriptor_pool, message_factory
    with Path(path).open('rb') as stream:
        raw=stream.read(MAX_SCHEMA+1)
    if not raw or len(raw)>MAX_SCHEMA:raise ValueError('Descriptor set must be within 1 MiB.')
    desc=descriptor_pb2.FileDescriptorSet()
    desc.ParseFromString(raw)
    if not 1<=len(desc.file)<=32:raise ValueError('Invalid descriptor file count.')
    pending={f.name:f for f in desc.file}
    if len(pending)!=len(desc.file):raise ValueError('Duplicate descriptor names.')
    pool=descriptor_pool.DescriptorPool()
    while pending:
        ready=[n for n,f in pending.items() if not any(d in pending for d in f.dependency)]
        if not ready:raise ValueError('Unresolved descriptor dependencies.')
        for n in ready:pool.Add(pending.pop(n))
    method=pool.FindMethodByName(SERVICE+'.TelemetryStream')
    if method.client_streaming or not method.server_streaming or method.input_type.fields:
        raise ValueError('Expected empty request and server-streaming telemetry method.')
    if method.output_type.full_name!='sc.game.telemetry.v1.TelemetryStreamResponse':
        raise ValueError('Unexpected stream response type.')
    return message_factory.GetMessageClass(method.output_type),hashlib.sha256(raw).hexdigest()


def present(message,path):
    """Only explicitly present fields. Proto3 absent zero is not inferred."""
    parts=path.split('.')
    for i,key in enumerate(parts):
        fields={f.name:v for f,v in message.ListFields()}
        if key not in fields:return None
        message=fields[key]
        if i<len(parts)-1 and not hasattr(message,'ListFields'):return None
    return message


def project(frame):
    values={}
    ship=present(frame,'vehicle.state.class_name')
    if isinstance(ship,str) and re.fullmatch(r'[A-Za-z0-9_./-]{1,100}',ship):
        values['ship_class']=ship
    for key,path in [('shield_pct','vehicle.state.shields.level'),('hull_pct','vehicle.state.health')]:
        value=present(frame,path)
        if value is None and key=='shield_pct' and present(frame,'vehicle.state.shields') is not None:value=0.0   # a level of 0 is left out: shields are down
        if type(value) in (int,float) and math.isfinite(value) and 0<=value<=1:
            values[key]=round(value*100,4)
    from .combat_watch import faces
    values.update(faces(list(present(frame,'vehicle.state.shields.faces') or ())))
    from .flight_fields import project as project_flight
    values.update(project_flight(frame,present))
    from .equipment_fields import project as project_equipment
    values.update(project_equipment(frame,present))
    from .actor_fields import project as project_actor
    values.update(project_actor(frame,present))
    from .actor_situation import project as project_situation
    values.update(project_situation(frame,present))
    from .live_displays import project as project_displays
    values.update(project_displays(frame,present))
    from .ship_state import project as project_ship_state
    values.update(project_ship_state(frame,present))   # readings for direct questions only (one 'ship_state' key)
    from .combat_coach import project as project_coach
    values.update(project_coach(frame,present))
    return values


def inspect_schema(path):
    from .flight_fields import coverage
    cls,digest=schema(path)
    lines=['Descriptor inspection only; no connection or live compatibility guarantee.','SHA-256: '+digest]
    lines.extend(f'{key}: {"structurally compatible" if ok else "missing/incompatible"}' for key,ok in coverage(cls.DESCRIPTOR))
    from .equipment_fields import coverage as equipment_coverage
    lines.extend(f'{key}: {"structurally compatible" if ok else "missing/incompatible"}' for key,ok in zip(('weapon entries','countermeasure entries','weapon preset index'),equipment_coverage(cls.DESCRIPTOR)))
    from .actor_fields import coverage as actor_coverage
    lines.extend(f'{key}: {"structurally compatible" if ok else "missing/incompatible"}' for key,ok in actor_coverage(cls.DESCRIPTOR))
    from .gameplay_events import compatible as events_compatible
    lines.append('gameplay events: '+('structurally compatible' if events_compatible(cls.DESCRIPTOR) else 'missing/incompatible'))
    return '\n'.join(lines)


def sample(path,*,seconds=5):
    raise PermissionError('Live game telemetry is not authorized in this build.')


class LiveState:
    """Thread-safe session-only latest frame, never combines distinct observations."""
    def __init__(self,*,condition_alerts=False,fuel_alerts=False,engineering_alerts=False,survival_alerts=False,gameplay_events=False,combat_alerts=False,travel_alerts=False,recorder=None,session=None,black_box=None):
        import threading
        from .condition_events import Detector
        self.lock=threading.Lock()
        from .condition_trends import Tracker as TrendTracker
        self.trend_tracker=TrendTracker()
        from .session_debrief import Debrief
        self.debrief=Debrief()
        self.detector=Detector() if condition_alerts else None
        from .fuel_advisor import Tracker as FuelTracker
        self.fuel_tracker=FuelTracker() if fuel_alerts else None
        from .engineering_alerts import Tracker as EngineeringTracker
        self.engineering_tracker=EngineeringTracker() if engineering_alerts else None
        from .survival_advisor import Tracker as SurvivalTracker
        self.survival_tracker=SurvivalTracker() if survival_alerts else None
        from .gameplay_events import Tracker as EventTracker
        self.event_tracker=EventTracker() if gameplay_events else None
        from .combat_watch import Tracker as CombatTracker
        self.combat_tracker=CombatTracker() if combat_alerts else None
        from .combat_watch import Life
        self.life_calls=Life()
        from .travel_watch import Tracker as TravelTracker
        self.travel_tracker=TravelTracker() if travel_alerts else None
        self.condition_pending={};self.condition_last={}
        self.values={};self.received=None;self.status='Not connected'
        from .situations import Follower
        self.follower=Follower()   # Steady scene for the live displays and glance tiles.
        self.injuries=()   # (part, severity, tier) the game log reported (reactions_qt)
        self.life=None   # 'downed' or 'dead' from the game's events until a spawn/respawn (Live displays).
        self.sections_value=None   # Latest official vehicle/actor sections for Flight warnings (session only).
        from .bug_report import Recorder
        self.recorder=recorder if recorder is not None else Recorder()   # Recent samples for Report bug (session only).
        self.black_box=black_box   # black_box.BlackBox shared by the window across reconnects (what just happened).
        self.session=session   # session_log.Tracker shared by the window across reconnects (earnings, contracts, time played).

    def update(self,values,now=None,*,events=()):
        with self.lock:
            self.values=dict(values);self.received=time.monotonic() if now is None else now
            self.status='Receiving frames'
            from .live_displays import life_after
            from .situations import scene_of
            self.life=life_after(self.life,events)
            self.follower.update(scene_of(self.values,self.life),self.received)
            self.recorder.status(self.status,self.received);self.recorder.sample(self.values,self.received)
            self.trend_tracker.update(self.values,self.received)
            self.debrief.update(self.values,self.received)
            if self.black_box is not None:self.black_box.frame(self.values,self.received)
            if self.session is not None:self.session.update(self.values,self.received)
            if self.event_tracker is not None:self.event_tracker.update(events,self.received)
            if self.fuel_tracker is not None:self.fuel_tracker.update(self.values,self.received)
            if self.engineering_tracker is not None:self.engineering_tracker.update(self.values,self.received)
            if self.survival_tracker is not None:self.survival_tracker.update(self.values,self.received)
            if self.combat_tracker is not None:self.combat_tracker.update(self.values,self.received);self.life_calls.update(events,self.received)
            if self.travel_tracker is not None:self.travel_tracker.update(self.values,self.received)
            if self.detector is not None:
                # A discontinuity invalidates queued comparisons even between identical classes.
                previous_ship,previous_stamp=self.detector.ship,self.detector.received
                for event in self.detector.update(values,self.received):
                    self.condition_pending[event.field]=event
                if previous_ship!=self.detector.ship or previous_stamp is None or self.detector.received is None or not 0<self.detector.received-previous_stamp<=3:
                    self.condition_pending.clear()
                for field in tuple(self.condition_pending):
                    if field not in self.detector.previous:self.condition_pending.pop(field,None)

    def update_sections(self,vehicle,actor,now):
        with self.lock:self.sections_value=(vehicle,actor,now)

    def sections(self,now=None):
        """(vehicle, actor) dicts if received within 1.5 s, else None. Same shape as the Telemetry Deck sections."""
        with self.lock:
            if self.sections_value is None:return None
            vehicle,actor,stamp=self.sections_value
            now=time.monotonic() if now is None else now
            return (vehicle,actor) if 0<=now-stamp<=1.5 else None

    def condition_batch(self,now=None):
        """Drain admitted events and copy the corresponding latest frame atomically."""
        with self.lock:
            now=time.monotonic() if now is None else now
            events=[]
            for field,event in self.condition_pending.items():
                if 0<=now-event.received<=3 and now-self.condition_last.get(field,-math.inf)>=15:
                    events.append(event);self.condition_last[field]=now
            self.condition_pending.clear()
            return tuple(events),(self.status,dict(self.values),self.received),now

    def drain_condition_events(self,now=None):
        return self.condition_batch(now)[0]

    def drain_fuel_notices(self,now=None):
        with self.lock:
            if self.fuel_tracker is None:return ()
            return self.fuel_tracker.drain(self.values,self.received,time.monotonic() if now is None else now)

    def drain_engineering_notices(self,now=None):
        with self.lock:
            if self.engineering_tracker is None:return ()
            return self.engineering_tracker.drain(self.values,self.received,time.monotonic() if now is None else now)

    def drain_survival_notices(self,now=None):
        with self.lock:
            if self.survival_tracker is None:return ()
            return self.survival_tracker.drain(self.values,self.received,time.monotonic() if now is None else now)

    def drain_combat_notices(self,now=None):
        with self.lock:
            now=time.monotonic() if now is None else now
            return self.life_calls.drain(now)+self.combat_tracker.drain(now) if self.combat_tracker is not None else ()

    def set_combat(self,on):
        """Turn the combat watch on or off while connected."""
        from .combat_watch import Tracker as CombatTracker
        with self.lock:
            if on and self.combat_tracker is None:self.combat_tracker=CombatTracker()
            elif not on:self.combat_tracker=None

    def combat_report(self,now=None):
        with self.lock:
            return self.combat_tracker.report(time.monotonic() if now is None else now) if self.combat_tracker is not None else 'Combat watch is off for this session. Tick it under Operations.'

    def drain_travel_notices(self,now=None):
        with self.lock:
            return self.travel_tracker.drain(time.monotonic() if now is None else now) if self.travel_tracker is not None else ()

    def quantum_rate(self,ship):
        """This session's learned quantum fuel percent per Gm for ship, or None (travel watch off or no jumps yet)."""
        with self.lock:
            return self.travel_tracker.rate(ship) if self.travel_tracker is not None and isinstance(ship,str) else None

    def travel_report(self):
        with self.lock:
            return self.travel_tracker.report(self.values) if self.travel_tracker is not None else 'Travel watch is off for this session. Tick it before connecting telemetry.'

    def drain_gameplay_events(self,now=None):
        with self.lock:
            return self.event_tracker.drain(time.monotonic() if now is None else now) if self.event_tracker is not None else ()

    def review_gameplay_events(self,now=None):
        with self.lock:
            return self.event_tracker.report(time.monotonic() if now is None else now) if self.event_tracker is not None else 'Gameplay event tracking not enabled for this session.'

    def gameplay_events_enabled(self):
        with self.lock:return self.event_tracker is not None

    def enable_gameplay_events(self):
        """Start event tracking mid-connection (the Review button offers this when the box was not ticked)."""
        from .gameplay_events import Tracker as EventTracker
        with self.lock:
            if self.event_tracker is None:self.event_tracker=EventTracker()

    def clear_gameplay_events(self):
        with self.lock:
            if self.event_tracker is not None:self.event_tracker.clear()

    def clear(self,status):
        with self.lock:
            self.values={};self.received=None;self.status=status;self.sections_value=None;self.life=None;self.follower.reset()
            self.recorder.status(status)
            self.condition_pending.clear()
            self.trend_tracker.reset()
            if self.event_tracker is not None:self.event_tracker.reset_stream()
            if self.detector is not None:self.detector.reset()
            if self.fuel_tracker is not None:self.fuel_tracker.reset()
            if self.engineering_tracker is not None:self.engineering_tracker.reset()
            if self.survival_tracker is not None:self.survival_tracker.reset()
            if self.combat_tracker is not None:self.combat_tracker.reset()
            if self.travel_tracker is not None:self.travel_tracker.reset()

    def snapshot(self,now=None):
        now=time.monotonic() if now is None else now
        with self.lock:
            fresh=self.received is not None and 0<=now-self.received<=3
            return self.status,dict(self.values) if fresh else {},fresh

    def live_view(self,now=None):
        """What the Live displays window paints: the latest fresh frame plus downed/dead state."""
        from .live_displays import view
        status,values,fresh=self.snapshot(now)
        with self.lock:life,scene=self.life,self.follower.current
        return view(status,values,fresh,life,scene,self.injuries)

    def scene(self):
        with self.lock:return self.follower.current

    def observation(self):
        with self.lock:return self.status,dict(self.values),self.received

    def context_snapshot(self,now=None):
        """One locked receipt snapshot and its contemporaneous trend assessment."""
        with self.lock:
            stamp=time.monotonic() if now is None else now
            return (self.status,dict(self.values),self.received),self.trend_tracker.report(stamp),stamp

    def clear_debrief(self):
        with self.lock:
            from .session_debrief import Debrief
            self.debrief=Debrief()

    def lesson_candidates(self):
        with self.lock:
            return self.debrief.lesson_candidates()

    def session_debrief(self):
        with self.lock:
            text=self.debrief.report()
            for tracker in (self.combat_tracker,self.travel_tracker):
                lines,_=tracker.debrief() if tracker is not None else ([],'')
                if lines:text+='\n'+'\n'.join(lines)
            return text

    def spoken_debrief(self):
        """One short sentence for the voice debrief when monitoring stops, or '' when there is nothing to say."""
        with self.lock:
            parts=[tracker.debrief()[1] for tracker in (self.combat_tracker,self.travel_tracker) if tracker is not None]
        parts=[p for p in parts if p]
        return ('Session debrief. '+' '.join(parts)) if parts else ''

    def trend_report(self,now=None):
        with self.lock:
            return self.trend_tracker.report(time.monotonic() if now is None else now)

    def glance(self,now=None):
        """One short line for a second monitor: ship, shields, hull, fuel and active warning lights."""
        status,values,fresh=self.snapshot(now)
        if not fresh or not values:return 'Telemetry: '+status
        pct=lambda key,label:f'{label} {values[key]:.0f}%' if key in values else None
        parts=[values.get('ship_class','On foot' if not any(k.startswith(('shield','hull','hydrogen')) for k in values) else 'Ship'),
               pct('shield_pct','Shields'),pct('hull_pct','Hull'),pct('hydrogen_fuel_pct','H2'),pct('quantum_fuel_pct','QT')]
        from .flight_fields import ANNUNCIATORS
        lights=[name.replace('_',' ').upper() for name in ANNUNCIATORS.values()
                if isinstance(values.get('warning_'+name),str) and ('_MAJOR_' in values['warning_'+name] or '_MINOR_' in values['warning_'+name])]
        if lights:parts.append('WARN: '+', '.join(lights))
        return '  ·  '.join(p for p in parts if p)

    def situation(self,now=None):
        """Location, law, quantum travel and tracked contract from the latest fresh frame."""
        from .actor_situation import describe
        status,values,fresh=self.snapshot(now)
        if not fresh or not values:return 'Telemetry: '+status
        return '\n'.join(describe(values) or ['No location or contract reported in the latest frame.'])

    def describe(self,now=None):
        status,values,fresh=self.snapshot(now)
        if not fresh or not values:return 'Experimental telemetry: '+status+'; no fresh recognized ship data.'
        from .flight_fields import FIELDS
        from .equipment_fields import FIELDS as EQUIPMENT_FIELDS
        from .actor_fields import FIELDS as ACTOR_FIELDS
        return 'Experimental telemetry (community schema; latest local frame): '+', '.join(f'{k}: {values.get(k,"unknown")}' for k in ('ship_class','shield_pct','hull_pct',*FIELDS,*EQUIPMENT_FIELDS,*ACTOR_FIELDS))


def monitor(path,stop,state,*,max_seconds=3600,history=None):
    raise PermissionError('Live game telemetry is not authorized in this build.')


