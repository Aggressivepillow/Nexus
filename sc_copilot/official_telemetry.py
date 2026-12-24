"""Client for CIG's official Star Citizen 5.0 local telemetry API (SDK 5.0.4 schema).

Scope approved by the owner on 2026-12-18:
- Read-only TelemetryStream from the game on this computer only (fixed loopback target, no proxy).
- ListTriggerableActions / TriggerGameAction only when called for one action the player confirmed
  (see game_actions.Gate). Nothing in this module loops, schedules or retries an action.
The passphrase is held in memory by the caller and sent only as gRPC metadata to 127.0.0.1.
"""
import base64
import math
import re
import threading
import time
from dataclasses import dataclass
from functools import lru_cache

TARGET='127.0.0.1:2942'
SERVICE='sc.game.telemetry.v1.GameTelemetryService'
MAX_MESSAGE=1024*1024
FORWARD_INTERVAL=0.25   # Frames arrive at ~20 Hz; advisors need at most 4 per second.
STREAM_LIMIT=24*3600    # One connection lasts at most this long; then Nexus connects again.
FROZEN_AFTER=3.0        # Header sequence not increasing for this long means the game stopped building frames.
ACTION_TIMEOUT=2.0
MAX_ACTIONS=500
ACTION_NAME=re.compile(r'[a-z][a-z0-9_]{0,79}\Z')
CATEGORY=re.compile(r'[A-Za-z0-9 _./&-]{0,60}\Z')


def valid_passphrase(value):
    """Up to 128 printable ASCII characters, as the game generates or accepts in user.cfg."""
    return isinstance(value,str) and 1<=len(value)<=128 and all(32<=ord(c)<=126 for c in value)


@lru_cache(maxsize=1)
def classes():
    """Message classes from the vendored, unmodified SDK 5.0.4 descriptor set."""
    from google.protobuf import descriptor_pb2,descriptor_pool,message_factory
    from .official_schema import DESCRIPTOR_SET_B64,SHA256
    import hashlib
    raw=base64.b64decode(''.join(DESCRIPTOR_SET_B64),validate=True)
    if hashlib.sha256(raw).hexdigest()!=SHA256:raise ValueError('Embedded telemetry schema digest mismatch.')
    desc=descriptor_pb2.FileDescriptorSet();desc.ParseFromString(raw)
    pool=descriptor_pool.DescriptorPool()
    for file in desc.file:pool.Add(file)
    service=pool.FindServiceByName(SERVICE)
    methods={m.name:m for m in service.methods}
    stream=methods['TelemetryStream']
    if stream.client_streaming or not stream.server_streaming:raise ValueError('Unexpected telemetry stream shape.')
    for name in ('TriggerGameAction','ListTriggerableActions'):
        if methods[name].client_streaming or methods[name].server_streaming:raise ValueError('Unexpected action method shape.')
    get=message_factory.GetMessageClass
    return {name:(get(m.input_type),get(m.output_type)) for name,m in methods.items()}


def response_class():
    return classes()['TelemetryStream'][1]


def open_channel():
    """Plaintext HTTP/2 to the game's loopback-only server. CIG's API offers no TLS; the target is fixed."""
    import grpc
    return grpc.insecure_channel(TARGET,options=[
        ('grpc.enable_http_proxy',0),('grpc.enable_retries',0),
        ('grpc.max_receive_message_length',MAX_MESSAGE),('grpc.max_send_message_length',4096),
        ('grpc.primary_user_agent','Nexus-companion')])


def probe(timeout=1.5,*,channel_factory=open_channel):
    """Whether the game's telemetry server accepts a connection. Sends no request and no passphrase (self-test only)."""
    import grpc
    channel=channel_factory()
    try:
        grpc.channel_ready_future(channel).result(timeout=timeout);return True
    except grpc.FutureTimeoutError:return False
    finally:channel.close()


def metadata(passphrase):
    if not valid_passphrase(passphrase):raise ValueError('Paste the Game Telemetry Passphrase from the game (up to 128 printable characters).')
    return (('authorization','Bearer '+passphrase),)


WAITING='Telemetry not reachable.'   # all the banner says while there is no game to connect to (owner request 2026-12-23)


def explain(code):
    """User-facing message and whether reconnecting can help. Never includes the passphrase."""
    name=getattr(code,'name',str(code))
    if name=='UNAUTHENTICATED':return 'The game rejected the passphrase, or it was regenerated. Copy the current Game Telemetry Passphrase and connect again.',False
    if name=='RESOURCE_EXHAUSTED':return 'The game is briefly refusing logins after wrong passphrases. Retrying shortly.',True
    if name=='UNAVAILABLE':return 'Game telemetry not reachable. Start Star Citizen, set Game Telemetry to Yes and keep Local Services Access on Local Only.',True
    if name=='CANCELLED':return 'Telemetry stopped.',False
    return 'Telemetry stream interrupted ('+name+').',True


def _method(channel,name):
    request,response=classes()[name]
    path='/'+SERVICE+'/'+name
    kind=channel.unary_stream if name=='TelemetryStream' else channel.unary_unary
    return request,kind(path,request_serializer=request.SerializeToString,response_deserializer=response.FromString)


class Forwarder:
    """Turns raw frames into LiveState updates: drops repeats, detects freezes and rate-limits forwarding."""
    def __init__(self,state,*,history=None,digest=None,clock=time.monotonic):
        self.state=state;self.history=history;self.digest=digest;self.clock=clock
        self.sequence=None;self.progress=None;self.forwarded=None;self.events=[];self.frames=0;self.frozen=False
        from .actor_situation import Contracts
        self.contracts=Contracts();self.contract={}

    def reconnected(self):
        """A new stream: a restarted game counts its frames from the start again, so the old count must not hide them."""
        self.sequence=None;self.progress=None;self.frozen=False;self.events=[];self.contracts=type(self.contracts)();self.contract={}

    def handle(self,frame):
        from .live_telemetry import present,project
        from .gameplay_events import project as project_events
        now=self.clock()
        sequence=frame.header.sequence if frame.HasField('header') else None
        if sequence is None or (self.sequence is not None and sequence<=self.sequence):
            # A repeated header is the same frame sent again; a stalled one is a frozen game.
            if self.progress is not None and now-self.progress>FROZEN_AFTER and not self.frozen:
                self.frozen=True;self.state.clear('Game telemetry frozen (no new frames). Waiting for the game.')
            return False
        self.sequence=sequence;self.progress=now;self.frozen=False;self.frames+=1
        for kind in project_events(frame,present):
            if kind not in self.events and len(self.events)<64:self.events.append(kind)
        # Contract details arrive once per revision, so read every frame, not only forwarded ones.
        self.contract=self.contracts.update(frame,present)
        if self.forwarded is not None and now-self.forwarded<FORWARD_INTERVAL:return False
        values=project(frame);values.update(self.contract)
        self.state.update(values,now,events=tuple(self.events));self.events=[];self.forwarded=now
        if hasattr(self.state,'update_sections'):
            from google.protobuf.json_format import MessageToDict
            # Only what Flight warnings reads: flight state and environment. No handle, balance or location.
            flight=frame.vehicle.state.flight if frame.HasField('vehicle') and frame.vehicle.state.HasField('flight') else None
            env=frame.actor.environment if frame.HasField('actor') and frame.actor.HasField('environment') else None
            vehicle={'state':{'flight':MessageToDict(flight,preserving_proto_field_name=True)}} if flight is not None else {}
            actor={'environment':MessageToDict(env,preserving_proto_field_name=True)} if env is not None else {}
            self.state.update_sections(vehicle,actor,now)
        if self.history is not None and self.digest:
            from .telemetry_history import FIELDS
            kept={k:v for k,v in values.items() if k in FIELDS}
            if kept:
                try:self.history.record(self.digest,kept)
                except (ValueError,OSError):pass
        return True


def monitor(passphrase,stop,state,*,max_seconds=None,history=None,channel_factory=open_channel,clock=time.monotonic):
    """Stream until stop is set, the passphrase is rejected or max_seconds pass (None: no limit). Returns the final status."""
    import grpc
    from .official_schema import SHA256
    meta=metadata(passphrase);request_class,_=classes()['TelemetryStream']
    deadline=clock()+max(1,float(max_seconds)) if max_seconds is not None else math.inf;delay=1.0;status='Telemetry stopped.'
    forwarder=Forwarder(state,history=history,digest=SHA256,clock=clock)
    # The status only changes when something did: a retry keeps the last words, or the screen would swap between
    # "connected" and "not reachable" every time the closed port is tried again.
    state.clear(WAITING)
    while not stop.is_set() and clock()<deadline:
        channel=channel_factory();done=threading.Event();forwarder.reconnected()
        lock=threading.Lock();announced=threading.Event()
        def announce(lock=lock,announced=announced):
            with lock:
                if not announced.is_set():announced.set();state.clear('Connected to game telemetry; waiting for frames.')
        # Open for a second is not enough: Windows can take longer than that to refuse a closed port.
        ready=threading.Event()
        def note(connectivity,ready=ready):
            if connectivity is grpc.ChannelConnectivity.READY:ready.set()
        subscribe=getattr(channel,'subscribe',None)
        if subscribe:subscribe(note)
        else:ready.set()
        try:
            _,stream=_method(channel,'TelemetryStream')
            call=stream(request_class(),metadata=meta,timeout=max(1,min(STREAM_LIMIT,deadline-clock())))
            def watch(done=done,call=call,announce=announce,ready=ready):
                waits=0
                while not done.is_set():
                    if stop.wait(0.2):call.cancel();return
                    waits+=1
                    if waits>=5 and ready.is_set() and not done.is_set():announce()      # open for a second: the game answered
            threading.Thread(target=watch,name='telemetry-stop',daemon=True).start()
            for frame in call:
                if stop.is_set():break
                announce()
                if forwarder.handle(frame):delay=1.0
            status='Telemetry stream ended by the game.';state.clear(status)
        except grpc.RpcError as exc:
            if stop.is_set():break
            status,retry=explain(exc.code())
            if getattr(exc.code(),'name','')=='UNAVAILABLE':status=WAITING      # the set-up steps are on the Operations page
            if getattr(exc.code(),'name','')=='CANCELLED':status,retry='Telemetry stream ended by the game.',True   # not by us: the game is closing
            state.clear(status)
            if not retry:return status
        except (ValueError,TypeError,KeyError,AttributeError,OSError,ArithmeticError) as exc:
            # One frame Nexus can't read must not end telemetry for the rest of the session: reconnect after the delay.
            status='Telemetry stream interrupted (unreadable frame: '+type(exc).__name__+').';state.clear(status)
        finally:
            done.set()
            if subscribe:channel.unsubscribe(note)
            channel.close()
        if stop.wait(delay):break
        delay=min(delay*2,15.0)
    state.clear('Telemetry stopped.' if stop.is_set() else status)
    return 'Telemetry stopped.' if stop.is_set() else status


@dataclass(frozen=True)
class Action:
    name:str
    category:str
    holdable:bool


def list_actions(passphrase,*,channel_factory=open_channel):
    """Actions the running game currently allows clients to trigger, validated and bounded."""
    import grpc
    channel=channel_factory()
    try:
        request,call=_method(channel,'ListTriggerableActions')
        try:response=call(request(),metadata=metadata(passphrase),timeout=ACTION_TIMEOUT)
        except grpc.RpcError as exc:raise ConnectionError(explain(exc.code())[0]) from None
    finally:channel.close()
    seen={}
    for row in list(response.actions)[:MAX_ACTIONS]:
        if ACTION_NAME.fullmatch(row.action_name) and CATEGORY.fullmatch(row.category) and row.action_name not in seen:
            seen[row.action_name]=Action(row.action_name,row.category,bool(row.holdable))
    return tuple(seen.values())


STATUS={
    'TRIGGER_GAME_ACTION_STATUS_OK':'Sent to the game.',
    'TRIGGER_GAME_ACTION_STATUS_UNKNOWN_ACTION':'The game does not know this action.',
    'TRIGGER_GAME_ACTION_STATUS_MAP_INACTIVE':'Not available in your current situation (for example, not in a seat that has it).',
    'TRIGGER_GAME_ACTION_STATUS_RATE_LIMITED':'The game rate-limited this action. Wait a moment.',
    'TRIGGER_GAME_ACTION_STATUS_FAILED':'The game could not perform the action.',
    'TRIGGER_GAME_ACTION_STATUS_HOLD_NOT_ALLOWED':'This action cannot be held.',
    'TRIGGER_GAME_ACTION_STATUS_FILTERED':'The game is blocking actions right now (menu, cutscene or incapacitated).',
}


def trigger(passphrase,action_name,hold_ms=0,*,channel_factory=open_channel):
    """Send exactly one action. Callers must pass a confirmed game_actions.Proposal; this is never retried."""
    import grpc
    if not isinstance(action_name,str) or not ACTION_NAME.fullmatch(action_name):raise ValueError('Invalid action name.')
    if type(hold_ms) is not int or not 0<=hold_ms<=10000:raise ValueError('Hold must be 0 to 10000 ms.')
    channel=channel_factory()
    try:
        request_class,call=_method(channel,'TriggerGameAction')
        request=request_class(action_name=action_name)
        if hold_ms:request.hold_ms=hold_ms
        try:response=call(request,metadata=metadata(passphrase),timeout=ACTION_TIMEOUT)
        except grpc.RpcError as exc:return 'ERROR',explain(exc.code())[0]
    finally:channel.close()
    name=response.DESCRIPTOR.fields_by_name['status'].enum_type.values_by_number.get(response.status)
    name=name.name if name is not None else 'TRIGGER_GAME_ACTION_STATUS_UNSPECIFIED'
    return name.removeprefix('TRIGGER_GAME_ACTION_STATUS_'),STATUS.get(name,'The game returned no status.')
