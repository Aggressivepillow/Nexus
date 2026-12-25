import sys
import unittest

from sc_copilot import keep_awake as k


class KeepAwakeTests(unittest.TestCase):
    def test_the_request_is_made_and_given_back_even_when_the_job_fails(self):
        calls = []
        with self.assertRaises(RuntimeError), k.awake(lambda flags: calls.append(flags) or 1) as held:
            self.assertTrue(held)
            raise RuntimeError
        self.assertEqual(calls, [0x80000001, 0x80000000])

    def test_a_refusal_is_not_given_back(self):
        calls = []
        with k.awake(lambda flags: calls.append(flags) or 0) as held:
            self.assertFalse(held)
        self.assertEqual(len(calls), 1)

    def test_this_system(self):
        with k.awake() as held:
            self.assertEqual(held, sys.platform == 'win32')


if __name__ == '__main__':
    unittest.main()
