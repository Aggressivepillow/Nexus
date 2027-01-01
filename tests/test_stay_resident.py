"""Nexus asks Windows to keep it in memory, and lets go when memory is short."""
import sys
import unittest
from sc_copilot import stay_resident as sr

GB=1024**3


class HoldTests(unittest.TestCase):
    def setUp(self):self.asked=[];self.answer=True;self.hold=sr.Hold(lambda size:self.asked.append(size) or self.answer)

    def test_follows_what_nexus_uses_and_never_shrinks(self):
        for used in (GB,GB+1024,2*GB,GB//2,9*GB):self.hold.look(used,20*GB)
        self.assertEqual(self.asked,[GB,2*GB,sr.MOST])

    def test_the_game_goes_first(self):
        self.hold.look(GB,20*GB);self.assertEqual(self.hold.look(GB,GB),0);self.hold.look(GB,3*GB);self.assertEqual(self.asked,[GB,0])
        self.assertEqual(self.hold.look(GB,5*GB),GB)

    def test_unknown_figures_and_a_refusal(self):
        self.hold.look(None,20*GB);self.hold.look(GB,None);self.assertEqual(self.asked,[])
        self.answer=False;self.assertEqual(self.hold.look(GB,20*GB),0);self.hold.release();self.assertEqual(self.asked,[GB])

    @unittest.skipUnless(sys.platform=='win32','n/a on this platform: Windows working set')
    def test_windows_accepts_it(self):
        from sc_copilot.desktop_tools import process_memory_bytes
        self.addCleanup(sr.set_minimum,0);self.assertTrue(sr.set_minimum(process_memory_bytes()));self.assertTrue(sr.set_minimum(0))


if __name__=='__main__':unittest.main()
