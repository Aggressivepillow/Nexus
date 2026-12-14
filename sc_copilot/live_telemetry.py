"""Experimental local game telemetry. Only TelemetryStream; no game actions.
Community-observed protocol, not a CIG-supported API contract.
https://github.com/Sokren/sc-telemetry-deck/blob/main/docs/api/game-telemetry-api.md
"""
import hashlib
import math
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
    if isinstance(ship,str) and 0<len(ship)<=100 and not any(ord(c)<32 for c in ship):
        values['ship_class']=ship
    for key,path in [('shield_pct','vehicle.state.shields.level'),('hull_pct','vehicle.state.health')]:
        value=present(frame,path)
        if type(value) in (int,float) and math.isfinite(value) and 0<=value<=1:
            values[key]=round(value*100,4)
    return values


def sample(path,*,seconds=5):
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
                if values:
                    latest=values;last=time.monotonic()
                if count>=256 or time.monotonic()>=end:break
        except grpc.RpcError as exc:
            status=exc.code().name
        finally:call.cancel()
    fresh=last is not None and time.monotonic()-last<=3
    lines=['Experimental local telemetry sample (read-only; community schema, game build compatibility unverified).',
           'Descriptor SHA-256: '+digest,f'Stream frames received: {count}; status: {status}.']
    if not fresh:lines.append('No fresh recognized observation; ship state unknown.')
    else:
        lines.extend(f'{k}: {latest.get(k,"unknown")}' for k in ('ship_class','shield_pct','hull_pct'))
        lines.append('Latest recognized frame only; missing values unknown. Shield and hull use community-documented fraction units.')
    lines.append('Local receipt time only; no persisted frames, gameplay actions, credentials or remote network requests.')
    return '\n'.join(lines)
