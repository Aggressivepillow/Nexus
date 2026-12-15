import tempfile
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import grpc
from google.protobuf import descriptor_pb2
from sc_copilot import live_telemetry as live


def fixture(path):
    files=descriptor_pb2.FileDescriptorSet()
    f=files.file.add(name='fixture.proto',package='sc.game.telemetry.v1',syntax='proto3')
    package='.'+f.package+'.'
    for n in ('TelemetryStreamRequest','TelemetryStreamResponse','Vehicle','State','Shields'):
        f.message_type.add(name=n)
    def field(msg,n,num,kind,target=None):
        item=msg.field.add(name=n,number=num,type=kind,label=1)
        if target:item.type_name=package+target
    request,response,vehicle,state,shields=f.message_type
    field(response,'vehicle',3,11,'Vehicle')
    field(vehicle,'state',2,11,'State')
    field(state,'class_name',2,9)
    field(state,'health',11,2)
    field(state,'shields',10,11,'Shields')
    field(shields,'level',1,2)
    service=f.service.add(name='GameTelemetryService')
    service.method.add(name='TelemetryStream',input_type=package+'TelemetryStreamRequest',output_type=package+'TelemetryStreamResponse',server_streaming=True)
    path.write_bytes(files.SerializeToString())
    return files


class LiveTelemetryTests(unittest.TestCase):
    def test_schema_projection_and_unknown_fields(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'fixture.desc';files=fixture(path)
            cls,digest=live.schema(path)
            self.assertEqual(len(digest),64)
            msg=cls()
            self.assertEqual(live.project(msg),{})
            msg.vehicle.state.class_name='Example'
            msg.vehicle.state.health=.5
            msg.vehicle.state.shields.level=.75
            self.assertEqual(live.project(msg),{'ship_class':'Example','hull_pct':50.,'shield_pct':75.})
            msg.vehicle.state.class_name='build ID: 123456'
            self.assertNotIn('ship_class',live.project(msg))
            msg.vehicle.state.health=0
            self.assertNotIn('hull_pct',live.project(msg))
            files.file[0].service[0].method[0].server_streaming=False
            path.write_bytes(files.SerializeToString())
            with self.assertRaises(ValueError):live.schema(path)

    def test_synthetic_local_stream(self):
        with tempfile.TemporaryDirectory() as d, ThreadPoolExecutor(max_workers=2) as pool:
            path=Path(d)/'fixture.desc';fixture(path)
            cls,_=live.schema(path)
            frame=cls();frame.vehicle.state.class_name='Example';frame.vehicle.state.health=.5
            def stream(request,context):
                self.assertEqual(request,b'')
                yield frame.SerializeToString()
            server=grpc.server(pool)
            server.add_generic_rpc_handlers((grpc.method_handlers_generic_handler(live.SERVICE,{'TelemetryStream':grpc.unary_stream_rpc_method_handler(stream)}),))
            port=server.add_insecure_port('127.0.0.1:0')
            server.start()
            try:
                with patch.object(live,'ENDPOINT',f'127.0.0.1:{port}'):
                    result=live._sample_transport(path,seconds=3)
                self.assertIn('Stream frames received: 1',result)
                self.assertIn('ship_class: Example',result)
                self.assertIn('hull_pct: 50.0',result)
                self.assertIn('shield_pct: unknown',result)
            finally:server.stop(0).wait(3)

    def test_sample_empty_frame_does_not_retain_earlier_values(self):
        with tempfile.TemporaryDirectory() as d, ThreadPoolExecutor(max_workers=2) as pool:
            path=Path(d)/'fixture.desc';fixture(path)
            cls,_=live.schema(path)
            frame=cls();frame.vehicle.state.health=.5
            def stream(request,context):
                yield frame.SerializeToString()
                yield cls().SerializeToString()
            server=grpc.server(pool)
            server.add_generic_rpc_handlers((grpc.method_handlers_generic_handler(live.SERVICE,{'TelemetryStream':grpc.unary_stream_rpc_method_handler(stream)}),))
            port=server.add_insecure_port('127.0.0.1:0')
            server.start()
            try:
                with patch.object(live,'ENDPOINT',f'127.0.0.1:{port}'):
                    result=live._sample_transport(path,seconds=3)
                self.assertIn('Stream frames received: 2',result)
                self.assertIn('No fresh recognized observation',result)
                self.assertNotIn('hull_pct: 50',result)
            finally:server.stop(0).wait(3)

    def test_live_state_freshness_and_replacement(self):
        state=live.LiveState()
        state.update({'ship_class':'Example','hull_pct':50},now=100)
        self.assertEqual(state.snapshot(103)[1]['hull_pct'],50)
        self.assertEqual(state.snapshot(103.01)[1],{})
        self.assertEqual(state.snapshot(99)[1],{})
        state.update({'shield_pct':75},now=104)
        self.assertNotIn('hull_pct',state.snapshot(104)[1])
        state.update({},now=105)
        self.assertIn('no fresh recognized ship data',state.describe(105))
        state.clear('Disconnected')
        self.assertEqual(state.snapshot(105),('Disconnected',{},False))

    def test_monitor_reconnect_backoff_and_stop(self):
        class Clock:
            now=0
            waits=[]
            def is_set(self):return len(self.waits)>=4
            def wait(self,seconds):
                self.waits.append(seconds);self.now+=seconds
        class Stream:
            def __init__(self,frames):self.frames=frames;self.cancelled=False
            def __iter__(self):return iter(self.frames)
            def cancel(self):self.cancelled=True
        class Channel:
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def unary_stream(self,*args,**kwargs):
                return lambda *args,**kwargs:next(streams)
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'fixture.desc';fixture(path)
            cls,_=live.schema(path);frame=cls();frame.vehicle.state.health=.5
            all_streams=[Stream([]),Stream([]),Stream([frame]),Stream([])]
            streams=iter(all_streams);clock=Clock();state=live.LiveState()
            from unittest.mock import Mock
            history=Mock()
            with patch('sc_copilot.live_telemetry.time.monotonic',side_effect=lambda:clock.now),patch('grpc.insecure_channel',return_value=Channel()) as connect:
                live._monitor_transport(path,clock,state,max_seconds=30,history=history)
            history.record.assert_called_once_with(live.schema(path)[1],{'hull_pct':50.0})
            self.assertEqual(clock.waits,[1,2,1,1])
            self.assertEqual(connect.call_count,4)
            self.assertTrue(all(s.cancelled for s in all_streams))
            self.assertEqual(state.snapshot(),('Monitoring stopped',{},False))

    def test_public_transport_blocked_before_connection(self):
        with patch('grpc.insecure_channel') as connect:
            with self.assertRaises(PermissionError):live.sample(None)
            with self.assertRaises(PermissionError):live.monitor(None,None,None)
            connect.assert_not_called()
