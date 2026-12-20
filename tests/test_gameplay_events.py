import tempfile
import unittest
from pathlib import Path
from test_live_telemetry import fixture
from sc_copilot import live_telemetry as live
from sc_copilot.gameplay_events import compatible,project,LABELS,LIMIT,HISTORY,Tracker

def event_fixture(path):
    files=fixture(path);f=files.file[0];prefix='.'+f.package+'.'
    response=next(m for m in f.message_type if m.name=='TelemetryStreamResponse')
    events=f.message_type.add(name='EventsFrame')
    event=f.message_type.add(name='GameEvent')
    enum=f.enum_type.add(name='GameEventType')
    enum.value.add(name='GAME_EVENT_TYPE_UNSPECIFIED',number=0)
    for i,name in enumerate(LABELS,1):enum.value.add(name=name,number=i)
    response.field.add(name='events',number=5,type=11,label=1,type_name=prefix+'EventsFrame')
    events.field.add(name='events',number=1,type=11,label=3,type_name=prefix+'GameEvent')
    event.field.add(name='type',number=1,type=14,label=1,type_name=prefix+'GameEventType')
    path.write_bytes(files.SerializeToString())

class GameplayEventTests(unittest.TestCase):
    def test_schema_and_projection(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'events.desc';event_fixture(path)
            cls,_=live.schema(path);frame=cls()
            self.assertTrue(compatible(cls.DESCRIPTOR))
            self.assertIn('gameplay events: structurally compatible',live.inspect_schema(path))
            for value in (1,1,0,99,6):frame.events.events.add(type=value)
            self.assertEqual(project(frame,live.present),('GAME_EVENT_TYPE_ACTOR_SPAWN','GAME_EVENT_TYPE_ACTOR_DOWNED'))
            for _ in range(LIMIT):frame.events.events.add(type=1)
            self.assertEqual(project(frame,live.present),())
            fixture(path);cls,_=live.schema(path)
            self.assertFalse(compatible(cls.DESCRIPTOR))
            self.assertEqual(project(cls(),live.present),())

    def test_session_lifecycle(self):
        state=live.LiveState(gameplay_events=True)
        event='GAME_EVENT_TYPE_ACTOR_DEAD'
        state.update({},1,events=(event,event))
        self.assertEqual(len(state.drain_gameplay_events(2)),1)
        state.update({},3,events=(event,))
        self.assertFalse(state.drain_gameplay_events(3))
        state.clear('Reconnecting')
        state.update({},5,events=(event,))
        self.assertFalse(state.drain_gameplay_events(5))
        state.update({},12,events=(event,))
        self.assertFalse(state.drain_gameplay_events(16))
        result=state.review_gameplay_events(16)
        self.assertEqual(result.count('Death event reported'),2)
        self.assertIn('not an exact event count',result)
        state.clear_gameplay_events()
        self.assertIn('No retained event observations',state.review_gameplay_events(16))
        state.update({},17,events=(event,))
        self.assertFalse(state.drain_gameplay_events(17))

    def test_bound_and_default_off(self):
        tracker=Tracker()
        for i in range(HISTORY+20):
            tracker.update(('GAME_EVENT_TYPE_ACTOR_SPAWN',),i*11)
        self.assertEqual(len(tracker.history),HISTORY)
        self.assertEqual(len(tracker.pending),HISTORY)
        self.assertEqual(len(tracker.drain((HISTORY+19)*11)),1)
        state=live.LiveState()
        state.update({},1,events=tuple(LABELS))
        self.assertFalse(state.drain_gameplay_events(1))
        self.assertIn('not enabled',state.review_gameplay_events(1))
        self.assertFalse(state.gameplay_events_enabled());state.enable_gameplay_events();self.assertTrue(state.gameplay_events_enabled())
        tracker=state.event_tracker;state.enable_gameplay_events();self.assertIs(state.event_tracker,tracker)
        self.assertNotIn('not enabled',state.review_gameplay_events(1))
