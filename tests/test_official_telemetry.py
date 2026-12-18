import threading
import time
import unittest
from concurrent import futures
from importlib.util import find_spec

from sc_copilot import official_telemetry as official
from sc_copilot.live_telemetry import LiveState


def frame(sequence,**kw):
    cls=official.response_class();msg=cls()
    msg.header.sequence=sequence
    if 'shield' in kw:msg.vehicle.state.shields.level=kw['shield']
    if 'ship' in kw:msg.vehicle.state.class_name=kw['ship']
    if 'fuel' in kw:msg.vehicle.state.flight.instruments.hydrogen_fuel=kw['fuel']
    if 'radiation' in kw:msg.actor.environment.ambient_radiation_rate=kw['radiation']
    if 'missile' in kw:msg.vehicle.state.annunciators.misl=kw['missile']
    for kind in kw.get('events',()):msg.events.events.add().type=kind
    return msg


class Clock:
    def __init__(self):self.now=100.0
    def __call__(self):return self.now


class SchemaTests(unittest.TestCase):
    def test_embedded_schema_matches_vendored_sdk(self):
        from sc_copilot.official_schema import SDK_VERSION
        self.assertEqual(SDK_VERSION,'5.0.4')
        names=set(official.classes())
        self.assertEqual(names,{'TelemetryStream','TriggerGameAction','ListTriggerableActions'})
        request,response=official.classes()['TelemetryStream']
        self.assertEqual(response.DESCRIPTOR.full_name,'sc.game.telemetry.v1.TelemetryStreamResponse')
        self.assertEqual(len(request.DESCRIPTOR.fields),0)

    def test_existing_projection_reads_official_fields(self):
        from sc_copilot.live_telemetry import project
        values=project(frame(1,ship='RSI_Aurora_MR',shield=.5,fuel=.25,missile=5))
        self.assertEqual(values['ship_class'],'RSI_Aurora_MR')
        self.assertEqual(values['shield_pct'],50)
        self.assertEqual(values['hydrogen_fuel_pct'],25)
        self.assertEqual(values['warning_missile'],'ANNUNCIATOR_STATE_MAJOR_FLASHING')

    def test_passphrase_rules(self):
        self.assertTrue(official.valid_passphrase('a'*128))
        for bad in ('','a'*129,'tab\there','naïve',None,'line\n'):self.assertFalse(official.valid_passphrase(bad))
        self.assertEqual(official.metadata('pass word'),(('authorization','Bearer pass word'),))
        with self.assertRaises(ValueError):official.metadata('')

    def test_explain_never_retries_rejected_passphrase(self):
        class Code:
            def __init__(self,name):self.name=name
        self.assertFalse(official.explain(Code('UNAUTHENTICATED'))[1])
        self.assertTrue(official.explain(Code('UNAVAILABLE'))[1])
        self.assertTrue(official.explain(Code('RESOURCE_EXHAUSTED'))[1])


class ForwarderTests(unittest.TestCase):
    def test_repeats_dropped_rate_limited_and_events_kept(self):
        clock=Clock();state=LiveState(gameplay_events=True)
        fwd=official.Forwarder(state,clock=clock)
        self.assertTrue(fwd.handle(frame(1,ship='X',shield=.9)))
        self.assertFalse(fwd.handle(frame(1,ship='X',shield=.1)))  # repeat
        clock.now+=.05
        self.assertFalse(fwd.handle(frame(2,ship='X',shield=.8,events=[2])))  # within forward interval
        clock.now+=.3
        self.assertTrue(fwd.handle(frame(3,ship='X',shield=.7)))
        self.assertEqual(state.snapshot(clock.now)[1]['shield_pct'],70)
        self.assertEqual([e.kind for e in state.drain_gameplay_events(clock.now)],['GAME_EVENT_TYPE_ACTOR_DEAD'])

    def test_glance_line(self):
        clock=Clock();state=LiveState();fwd=official.Forwarder(state,clock=clock)
        fwd.handle(frame(1,ship='RSI_Aurora_MR',shield=.42,fuel=.8,missile=5))
        line=state.glance(clock.now)
        for part in ('RSI_Aurora_MR','Shields 42%','H2 80%','WARN: MISSILE'):self.assertIn(part,line)
        self.assertEqual(state.glance(clock.now+5),'Telemetry: Receiving frames')

    def test_frozen_stream_clears_state(self):
        clock=Clock();state=LiveState();fwd=official.Forwarder(state,clock=clock)
        fwd.handle(frame(5,ship='X',shield=.5))
        clock.now+=4;fwd.handle(frame(5,ship='X',shield=.5))
        self.assertIn('frozen',state.snapshot(clock.now)[0])
        self.assertEqual(state.snapshot(clock.now)[1],{})

    def test_sections_feed_flight_warnings_with_deck_shape(self):
        from sc_copilot.flight_watch import Watch
        clock=Clock();state=LiveState();fwd=official.Forwarder(state,clock=clock)
        fwd.handle(frame(1,ship='X',radiation=2.5))
        vehicle,actor=state.sections(clock.now)
        self.assertEqual(Watch().update(vehicle,actor,clock.now)[0],2.5)
        self.assertIsNone(state.sections(clock.now+2))

    def test_history_records_only_history_fields(self):
        rows=[]
        class History:
            def record(self,digest,values):rows.append((digest,values))
        clock=Clock();fwd=official.Forwarder(LiveState(),history=History(),digest='a'*64,clock=clock)
        fwd.handle(frame(1,ship='X',shield=.5,fuel=.5))
        self.assertEqual(rows,[('a'*64,{'ship_class':'X','shield_pct':50})])


@unittest.skipUnless(find_spec('grpc'),'grpcio not installed')
class LoopbackServerTests(unittest.TestCase):
    """A fake game server on an ephemeral loopback port, reached through channel_factory."""
    PASS='correct horse'

    def setUp(self):
        import grpc
        self.grpc=grpc
        classes=official.classes();self.classes=classes;self.triggered=[]
        def authed(context):
            if dict(context.invocation_metadata()).get('authorization')!='Bearer '+self.PASS:
                context.abort(grpc.StatusCode.UNAUTHENTICATED,'bad passphrase')
        def stream(request,context):
            authed(context)
            for i in range(1,4):
                yield frame(i,ship='RSI_Aurora_MR',shield=.5)
                time.sleep(.3)
            while context.is_active():time.sleep(.05)
        def listing(request,context):
            authed(context);resp=classes['ListTriggerableActions'][1]()
            for name,cat,hold in (('v_toggle_landing_system','spaceship_general',False),('v_invoke_ping','spaceship_general',True),('BAD NAME','x',False),('v_toggle_landing_system','dup',False)):
                a=resp.actions.add();a.action_name=name;a.category=cat;a.holdable=hold
            return resp
        def trig(request,context):
            authed(context);self.triggered.append((request.action_name,request.hold_ms if request.HasField('hold_ms') else None))
            resp=classes['TriggerGameAction'][1]();resp.status=1 if request.action_name=='v_invoke_ping' else 3;return resp
        def unary(name,fn):
            req,resp=classes[name]
            return grpc.unary_unary_rpc_method_handler(fn,request_deserializer=req.FromString,response_serializer=resp.SerializeToString)
        req,resp=classes['TelemetryStream']
        handler=grpc.method_handlers_generic_handler(official.SERVICE,{
            'TelemetryStream':grpc.unary_stream_rpc_method_handler(stream,request_deserializer=req.FromString,response_serializer=resp.SerializeToString),
            'ListTriggerableActions':unary('ListTriggerableActions',listing),
            'TriggerGameAction':unary('TriggerGameAction',trig)})
        self.server=grpc.server(futures.ThreadPoolExecutor(max_workers=4))
        self.server.add_generic_rpc_handlers((handler,))
        self.port=self.server.add_insecure_port('127.0.0.1:0');self.server.start()
        self.factory=lambda:grpc.insecure_channel(f'127.0.0.1:{self.port}')

    def tearDown(self):self.server.stop(0)

    def test_stream_updates_state_and_stops(self):
        state=LiveState();stop=threading.Event();result=[]
        worker=threading.Thread(target=lambda:result.append(official.monitor(self.PASS,stop,state,channel_factory=self.factory)))
        worker.start()
        deadline=time.monotonic()+5
        while time.monotonic()<deadline and not state.snapshot()[1]:time.sleep(.05)
        self.assertEqual(state.snapshot()[1].get('ship_class'),'RSI_Aurora_MR')
        stop.set();worker.join(5)
        self.assertFalse(worker.is_alive())
        self.assertEqual(result,['Telemetry stopped.'])

    def test_wrong_passphrase_is_terminal(self):
        state=LiveState();stop=threading.Event()
        result=official.monitor('wrong',stop,state,channel_factory=self.factory,max_seconds=10)
        self.assertIn('rejected the passphrase',result)
        self.assertNotIn('wrong',result)

    def test_list_actions_validated_and_deduplicated(self):
        actions=official.list_actions(self.PASS,channel_factory=self.factory)
        self.assertEqual([(a.name,a.holdable) for a in actions],[('v_toggle_landing_system',False),('v_invoke_ping',True)])
        with self.assertRaises(ConnectionError):official.list_actions('wrong',channel_factory=self.factory)

    def test_trigger_reports_status_and_sends_once(self):
        self.assertEqual(official.trigger(self.PASS,'v_invoke_ping',1500,channel_factory=self.factory)[0],'OK')
        self.assertEqual(official.trigger(self.PASS,'v_toggle_landing_system',channel_factory=self.factory)[0],'MAP_INACTIVE')
        self.assertEqual(self.triggered,[('v_invoke_ping',1500),('v_toggle_landing_system',None)])
        self.assertEqual(official.trigger('wrong','v_invoke_ping',channel_factory=self.factory)[0],'ERROR')
        with self.assertRaises(ValueError):official.trigger(self.PASS,'v_invoke_ping',10001,channel_factory=self.factory)
        with self.assertRaises(ValueError):official.trigger(self.PASS,'Bad Name',channel_factory=self.factory)


class ChannelPolicyTests(unittest.TestCase):
    def test_target_is_fixed_loopback(self):
        self.assertEqual(official.TARGET,'127.0.0.1:2942')


if __name__=='__main__':unittest.main()
