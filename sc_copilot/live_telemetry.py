"""Experimental local game telemetry. Only TelemetryStream; no game actions.
Community-observed protocol, not a CIG-supported API contract.
https://github.com/Sokren/sc-telemetry-deck/blob/main/docs/api/game-telemetry-api.md
"""
import hashlib
import math
import re
import time
from pathlib import Path

ENDPOINT='127.0.0.1:2942'
SERVICE='sc.game.telemetry.v1.GameTelemetryService'
RPC='/'+SERVICE+'/TelemetryStream'
MAX_SCHEMA=1024*1024
MAX_FRAME=1024*1024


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
        if type(value) in (int,float) and math.isfinite(value) and 0<=value<=1:
            values[key]=round(value*100,4)
    from .flight_fields import project as project_flight
    values.update(project_flight(frame,present))
    from .equipment_fields import project as project_equipment
    values.update(project_equipment(frame,present))
    from .actor_fields import project as project_actor
    values.update(project_actor(frame,present))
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


def _sample_transport(path,*,seconds=5):
    """Explicit bounded diagnostic. Samples one stream, retains no raw frames."""
    import grpc
    if type(seconds) is not int or not 1<=seconds<=10:raise ValueError('Sample duration 1–10 seconds.')
    cls,digest=schema(path)
    count=0;latest={};last=None
    end=time.monotonic()+seconds
    status='sample ended'
    with grpc.insecure_channel(ENDPOINT,options=[('grpc.enable_http_proxy',0),('grpc.max_receive_message_length',MAX_FRAME)]) as channel:
        call=channel.unary_stream(RPC,request_serializer=lambda _:b'',response_deserializer=cls.FromString)(b'',timeout=seconds)
        try:
            for frame in call:
                count+=1
                values=project(frame)
                latest=values;last=time.monotonic()
                if count>=256 or time.monotonic()>=end:break
        except grpc.RpcError as exc:
            status=exc.code().name
        finally:call.cancel()
    fresh=last is not None and time.monotonic()-last<=3
    lines=['Experimental local telemetry sample (read-only; community schema, game build compatibility unverified).',
           'Descriptor SHA-256: '+digest,f'Stream frames received: {count}; status: {status}.']
    if not fresh or not latest:lines.append('No fresh recognized observation; ship state unknown.')
    else:
        from .flight_fields import FIELDS
        from .equipment_fields import FIELDS as EQUIPMENT_FIELDS
        from .actor_fields import FIELDS as ACTOR_FIELDS
        lines.extend(f'{k}: {latest.get(k,"unknown")}' for k in ('ship_class','shield_pct','hull_pct',*FIELDS,*EQUIPMENT_FIELDS,*ACTOR_FIELDS))
        lines.append('Latest recognized frame only; missing values unknown. Percentage conversions use community-documented or observed fraction units; verify in game.')
    lines.append('Local receipt time only; no persisted frames, gameplay actions, credentials or remote network requests.')
    return '\n'.join(lines)


class LiveState:
    """Thread-safe session-only latest frame, never combines distinct observations."""
    def __init__(self,*,condition_alerts=False,fuel_alerts=False,engineering_alerts=False,survival_alerts=False,gameplay_events=False):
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
        self.condition_pending={};self.condition_last={}
        self.values={};self.received=None;self.status='Not connected'

    def update(self,values,now=None,*,events=()):
        with self.lock:
            self.values=dict(values);self.received=time.monotonic() if now is None else now
            self.status='Receiving frames'
            self.trend_tracker.update(self.values,self.received)
            self.debrief.update(self.values,self.received)
            if self.event_tracker is not None:self.event_tracker.update(events,self.received)
            if self.fuel_tracker is not None:self.fuel_tracker.update(self.values,self.received)
            if self.engineering_tracker is not None:self.engineering_tracker.update(self.values,self.received)
            if self.survival_tracker is not None:self.survival_tracker.update(self.values,self.received)
            if self.detector is not None:
                # A discontinuity invalidates queued comparisons even between identical classes.
                previous_ship,previous_stamp=self.detector.ship,self.detector.received
                for event in self.detector.update(values,self.received):
                    self.condition_pending[event.field]=event
                if previous_ship!=self.detector.ship or previous_stamp is None or self.detector.received is None or not 0<self.detector.received-previous_stamp<=3:
                    self.condition_pending.clear()
                for field in tuple(self.condition_pending):
                    if field not in self.detector.previous:self.condition_pending.pop(field,None)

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

    def drain_gameplay_events(self,now=None):
        with self.lock:
            return self.event_tracker.drain(time.monotonic() if now is None else now) if self.event_tracker is not None else ()

    def review_gameplay_events(self,now=None):
        with self.lock:
            return self.event_tracker.report(time.monotonic() if now is None else now) if self.event_tracker is not None else 'Gameplay event tracking not enabled for this session.'

    def clear_gameplay_events(self):
        with self.lock:
            if self.event_tracker is not None:self.event_tracker.clear()

    def clear(self,status):
        with self.lock:
            self.values={};self.received=None;self.status=status
            self.condition_pending.clear()
            self.trend_tracker.reset()
            if self.event_tracker is not None:self.event_tracker.reset_stream()
            if self.detector is not None:self.detector.reset()
            if self.fuel_tracker is not None:self.fuel_tracker.reset()
            if self.engineering_tracker is not None:self.engineering_tracker.reset()
            if self.survival_tracker is not None:self.survival_tracker.reset()

    def snapshot(self,now=None):
        now=time.monotonic() if now is None else now
        with self.lock:
            fresh=self.received is not None and 0<=now-self.received<=3
            return self.status,dict(self.values) if fresh else {},fresh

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
            return self.debrief.report()

    def trend_report(self,now=None):
        with self.lock:
            return self.trend_tracker.report(time.monotonic() if now is None else now)

    def describe(self,now=None):
        status,values,fresh=self.snapshot(now)
        if not fresh or not values:return 'Experimental telemetry: '+status+'; no fresh recognized ship data.'
        from .flight_fields import FIELDS
        from .equipment_fields import FIELDS as EQUIPMENT_FIELDS
        from .actor_fields import FIELDS as ACTOR_FIELDS
        return 'Experimental telemetry (community schema; latest local frame): '+', '.join(f'{k}: {values.get(k,"unknown")}' for k in ('ship_class','shield_pct','hull_pct',*FIELDS,*EQUIPMENT_FIELDS,*ACTOR_FIELDS))


def monitor(path,stop,state,*,max_seconds=3600,history=None):
    raise PermissionError('Live game telemetry is not authorized in this build.')


def _monitor_transport(path,stop,state,*,max_seconds=3600,history=None):
    """Explicit session, bounded RPCs and reconnect backoff; no game actions."""
    import grpc
    if type(max_seconds) is not int or not 1<=max_seconds<=3600:raise ValueError('Session must be 1–3600 seconds.')
    try:
        cls,digest=schema(path)
        end=time.monotonic()+max_seconds
        last_record=-math.inf
        delay=1
        while not stop.is_set() and time.monotonic()<end:
            state.clear('Connecting')
            count=0;status='Stream closed'
            with grpc.insecure_channel(ENDPOINT,options=[('grpc.enable_http_proxy',0),('grpc.max_receive_message_length',MAX_FRAME)]) as channel:
                call=channel.unary_stream(RPC,request_serializer=lambda _:b'',response_deserializer=cls.FromString)(b'',timeout=min(5,max(.01,end-time.monotonic())))
                try:
                    for frame in call:
                        if stop.is_set() or time.monotonic()>=end:break
                        count+=1
                        # An empty frame invalidates the previous frame's fields.
                        values=project(frame)
                        from .gameplay_events import project as project_events
                        now=time.monotonic();state.update(values,now,events=project_events(frame,present) if state.event_tracker is not None else ())
                        if history is not None and now-last_record>=10:
                            retained={k:v for k,v in values.items() if k in ('ship_class','shield_pct','hull_pct')}
                            if retained:
                                history.record(digest,retained)
                                last_record=now
                        if count>=2048:
                            status='Frame limit reached';break
                except grpc.RpcError as exc:
                    status=exc.code().name
                finally:call.cancel()
            state.clear(status+'; reconnect pending')
            if stop.is_set() or time.monotonic()>=end:break
            if count:delay=1
            stop.wait(max(0,min(delay,end-time.monotonic())))
            if not count:delay=min(30,delay*2)
    except Exception as exc:
        state.clear('Unavailable: '+type(exc).__name__)
        return
    state.clear('Monitoring stopped' if stop.is_set() else 'Session expired')
