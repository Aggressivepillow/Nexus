"""Connection behaviour of the official telemetry client against a fake game on loopback:
game not running, game restarting the stream, login throttling and a rejected passphrase."""
import socket, threading, time, unittest
from concurrent import futures
from importlib.util import find_spec

from sc_copilot import official_telemetry as official
from sc_copilot.live_telemetry import LiveState


def free_port():
    with socket.socket() as s:  # test-only: find a loopback port with nothing listening
        s.bind(('127.0.0.1',0)); return s.getsockname()[1]


@unittest.skipUnless(find_spec('grpc'),'grpcio not installed')
class ResilienceTests(unittest.TestCase):
    PASS='correct horse'

    def serve(self,stream):
        import grpc
        from test_official_telemetry import frame
        self.frame=frame; self.calls=[]
        req,resp=official.classes()['TelemetryStream']
        def handler(request,context):
            self.calls.append(dict(context.invocation_metadata()).get('authorization'))
            yield from stream(context,len(self.calls))
        generic=grpc.method_handlers_generic_handler(official.SERVICE,{'TelemetryStream':grpc.unary_stream_rpc_method_handler(
            handler,request_deserializer=req.FromString,response_serializer=resp.SerializeToString)})
        server=grpc.server(futures.ThreadPoolExecutor(max_workers=4)); server.add_generic_rpc_handlers((generic,))
        port=server.add_insecure_port('127.0.0.1:0'); server.start(); self.addCleanup(server.stop,0)
        return lambda:grpc.insecure_channel(f'127.0.0.1:{port}')

    def run_monitor(self,factory,until,passphrase=PASS,timeout=8):
        """Run monitor in a thread until the condition holds (or timeout), then stop it."""
        state=LiveState(); stop=threading.Event(); result=[]; statuses=[]
        original=state.clear
        def clear(status): statuses.append(status); original(status)
        state.clear=clear
        worker=threading.Thread(target=lambda:result.append(official.monitor(passphrase,stop,state,channel_factory=factory)),daemon=True)
        worker.start(); deadline=time.monotonic()+timeout
        while time.monotonic()<deadline and worker.is_alive() and not until(): time.sleep(.02)
        stop.set(); worker.join(5)
        self.assertFalse(worker.is_alive(),'monitor did not stop within 5 s of stop being set')
        return result[0],statuses,state

    def test_game_not_running_retries_with_backoff_then_stops_cleanly(self):
        port=free_port(); attempts=[]
        import grpc
        def factory():
            attempts.append(time.monotonic()); return grpc.insecure_channel(f'127.0.0.1:{port}')
        result,statuses,_=self.run_monitor(factory,lambda:len(attempts)>=2)
        self.assertEqual(result,'Telemetry stopped.')
        self.assertTrue(any('not reachable' in s for s in statuses),statuses)
        self.assertEqual(len(attempts),2)  # stopped during the 2 s wait; waits about 1 s, then 2 s, ... between attempts: never a tight loop
        self.assertGreaterEqual(attempts[1]-attempts[0],0.9)

    def test_stream_ended_by_game_reconnects_and_keeps_reading(self):
        seen=[]
        def state_seen(): return len(seen)>=3      # a third stream: the client has read the second one's frame to its end
        def stream(context,n):
            seen.append(n); yield self.frame(n,ship=f'SHIP_{n}')  # game sends one frame then ends the stream
        result,statuses,state=self.run_monitor(self.serve(stream),lambda:len(self.calls)>=2 and state_seen())
        self.assertEqual(result,'Telemetry stopped.')
        self.assertGreaterEqual(len(self.calls),2)
        self.assertGreaterEqual(statuses.count('Connected to game telemetry; waiting for frames.'),2)

    def test_an_unreadable_frame_reconnects_instead_of_ending_telemetry(self):
        def stream(context,n):
            yield self.frame(n,ship='RSI_Aurora_MR')
            while context.is_active(): time.sleep(.05)
        from unittest.mock import patch
        real=official.Forwarder.handle; tries=[]
        def handle(self,frame):
            tries.append(1)
            if len(tries)==1: raise ValueError('odd frame')
            return real(self,frame)
        with patch.object(official.Forwarder,'handle',handle):
            result,statuses,_=self.run_monitor(self.serve(stream),lambda:len(tries)>=2)
        self.assertEqual(result,'Telemetry stopped.'); self.assertEqual(len(self.calls),2)
        self.assertTrue(any('unreadable frame: ValueError' in s for s in statuses),statuses)

    def test_a_restarted_game_that_counts_from_the_start_is_read_at_once(self):
        ships=[]
        def stream(context,n):
            yield self.frame(500000 if n==1 else 1,ship=f'SHIP_{n}')      # hours of frames before the restart
            if n>1:
                while context.is_active(): time.sleep(.05)
        real=LiveState.update
        def update(state,values,now=None,**kw): ships.append(values.get('ship_class')); return real(state,values,now,**kw)
        from unittest.mock import patch
        with patch.object(LiveState,'update',update): self.run_monitor(self.serve(stream),lambda:len(ships)>=2)
        self.assertEqual(ships,['SHIP_1','SHIP_2'])

    def test_a_stream_the_game_cancels_is_opened_again(self):
        import grpc
        def stream(context,n):
            if n==1: context.abort(grpc.StatusCode.CANCELLED,'shutting down')
            yield self.frame(n,ship='RSI_Aurora_MR')
            while context.is_active(): time.sleep(.05)
        self.run_monitor(self.serve(stream),lambda:len(self.calls)>=2)
        self.assertEqual(len(self.calls),2)

    def test_there_is_no_limit_on_how_long_nexus_keeps_listening(self):
        now=[0.0]
        def stream(context,n): yield self.frame(n,ship='RSI_Aurora_MR'); now[0]+=30*3600      # more than a day passes
        stop=threading.Event(); factory=self.serve(stream); result=[]
        worker=threading.Thread(target=lambda:result.append(official.monitor(self.PASS,stop,LiveState(),channel_factory=factory,clock=lambda:now[0])),daemon=True)
        worker.start(); end=time.monotonic()+8
        while len(self.calls)<2 and worker.is_alive() and time.monotonic()<end: time.sleep(.02)
        stop.set(); worker.join(5); self.assertGreaterEqual(len(self.calls),2); self.assertEqual(result,['Telemetry stopped.'])

    def test_login_throttling_is_retried_not_terminal(self):
        import grpc
        def stream(context,n):
            if n==1: context.abort(grpc.StatusCode.RESOURCE_EXHAUSTED,'slow down')
            yield self.frame(n,ship='RSI_Aurora_MR')
            while context.is_active(): time.sleep(.05)
        result,statuses,_=self.run_monitor(self.serve(stream),lambda:len(self.calls)>=2)
        self.assertEqual(result,'Telemetry stopped.'); self.assertEqual(len(self.calls),2)
        self.assertTrue(any('briefly refusing logins' in s for s in statuses))

    def test_rejected_passphrase_is_tried_once_and_never_echoed(self):
        import grpc
        def stream(context,n):
            context.abort(grpc.StatusCode.UNAUTHENTICATED,'bad passphrase'); yield
        factory=self.serve(stream); state=LiveState()
        result=official.monitor('hunter2-wrong',threading.Event(),state,channel_factory=factory,max_seconds=10)
        self.assertIn('rejected the passphrase',result); self.assertNotIn('hunter2',result)
        self.assertEqual(self.calls,['Bearer hunter2-wrong'])

    def test_session_deadline_ends_monitor(self):
        def stream(context,n):
            yield self.frame(n,ship='RSI_Aurora_MR')
            while context.is_active(): time.sleep(.05)
        start=time.monotonic()
        result=official.monitor(self.PASS,threading.Event(),LiveState(),channel_factory=self.serve(stream),max_seconds=1)
        self.assertLess(time.monotonic()-start,5); self.assertEqual(result,'Telemetry stream interrupted (DEADLINE_EXCEEDED).')


if __name__=='__main__': unittest.main()
