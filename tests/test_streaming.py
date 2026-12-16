import io,json,threading,unittest
from sc_copilot.streaming import read_stream,GenerationCancelled
class StreamingTests(unittest.TestCase):
    def stream(self,*rows):
        return io.BytesIO(b''.join(json.dumps(r).encode()+b'\n' for r in rows))
    def test_done_and_progress(self):
        event=threading.Event(); seen=[]
        result,row=read_stream(self.stream({'message':{'content':'Hello '},'done':False},{'message':{'content':'world'},'done':True}),event,seen.append)
        self.assertEqual(result,'Hello world');self.assertTrue(seen)
    def test_cancel_and_incomplete(self):
        event=threading.Event();event.set()
        with self.assertRaises(GenerationCancelled):read_stream(self.stream(),event)
        event.clear()
        with self.assertRaises(ValueError):read_stream(self.stream({'message':{'content':'partial'}}),event)
