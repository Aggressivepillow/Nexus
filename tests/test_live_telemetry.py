import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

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

    def test_offline_frames_do_not_retain_earlier_fields(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'fixture.desc';fixture(path)
            cls,_=live.schema(path)
            frame=cls();frame.vehicle.state.health=.5
            state=live.LiveState();state.update(live.project(frame),now=100)
            self.assertEqual(state.snapshot(100)[1]['hull_pct'],50)
            state.update(live.project(cls()),now=101)
            self.assertEqual(state.snapshot(101)[1],{})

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

    def test_public_transport_blocked_before_connection(self):
        with self.assertRaises(PermissionError):live.sample(None)
        with self.assertRaises(PermissionError):live.monitor(None,None,None)
        self.assertFalse(hasattr(live,'_sample_transport'))
        self.assertFalse(hasattr(live,'_monitor_transport'))
