"""End-of-speech detection for hands-free capture (synthetic PCM; no microphone)."""
import math
import struct
import unittest

from sc_copilot.voice_endpoint import Endpointer, rms, FRAME, RATE


def tone(ms, amplitude):
    n=RATE*ms//1000
    return struct.pack('<%dh'%n,*(int(amplitude*math.sin(2*math.pi*220*i/RATE)) for i in range(n)))

def noise(ms, amplitude):
    n=RATE*ms//1000
    return struct.pack('<%dh'%n,*((amplitude if i%2 else -amplitude) for i in range(n)))


class EndpointerTests(unittest.TestCase):
    def feed(self, endpointer, *chunks, block=640):
        data=b''.join(chunks)
        for start in range(0,len(data),block):
            if endpointer.feed(data[start:start+block]):return start+block
        return None

    def test_stops_soon_after_speech_in_quiet_room(self):
        e=Endpointer(silence_ms=700)
        stopped=self.feed(e,noise(300,40),tone(1500,6000),noise(3000,40))
        self.assertTrue(e.done);self.assertEqual(e.reason,'speech ended')
        seconds=stopped/2/RATE
        self.assertGreater(seconds,1.8+0.6);self.assertLess(seconds,1.8+1.0)   # about 0.7 s after the talking stops

    def test_short_pauses_between_words_do_not_end_capture(self):
        e=Endpointer(silence_ms=700)
        self.feed(e,noise(300,40),tone(600,6000),noise(400,40),tone(600,6000))
        self.assertFalse(e.done)

    def test_loud_constant_game_noise_is_learned_as_background(self):
        e=Endpointer(silence_ms=700)
        self.feed(e,noise(1500,700),tone(1200,6000),noise(2000,700))
        self.assertTrue(e.done);self.assertEqual(e.reason,'speech ended')

    def test_talking_straight_after_the_wake_word_still_counts(self):
        e=Endpointer(silence_ms=700)
        self.feed(e,tone(1500,6000),noise(1500,40))
        self.assertTrue(e.done);self.assertEqual(e.reason,'speech ended')

    def test_no_speech_gives_up(self):
        e=Endpointer(no_speech_ms=2000)
        self.feed(e,noise(2500,40))
        self.assertTrue(e.done);self.assertEqual(e.reason,'no speech')

    def test_click_is_not_speech(self):
        e=Endpointer(no_speech_ms=2000)
        self.feed(e,noise(300,40),tone(40,9000),noise(2000,40))
        self.assertEqual(e.reason,'no speech')

    def test_validation_and_rms(self):
        with self.assertRaises(ValueError):Endpointer(silence_ms=50)
        self.assertEqual(rms(b''),0.0)
        self.assertAlmostEqual(rms(struct.pack('<4h',100,-100,100,-100)),100.0)
        self.assertEqual(FRAME,480)


if __name__=='__main__':unittest.main()
