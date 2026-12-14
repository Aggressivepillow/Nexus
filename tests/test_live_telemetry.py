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
                    result=live.sample(path,seconds=3)
                self.assertIn('Stream frames received: 1',result)
                self.assertIn('ship_class: Example',result)
                self.assertIn('hull_pct: 50.0',result)
                self.assertIn('shield_pct: unknown',result)
            finally:server.stop(0).wait(3)
