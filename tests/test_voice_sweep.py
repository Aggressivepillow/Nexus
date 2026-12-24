import tempfile
import unittest
import wave
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch

from sc_copilot import answer_check as ac
from sc_copilot import voice_sweep as sweep
from sc_copilot.action_intent import match
from sc_copilot.core import Knowledge


class SweepTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.path = self.folder / 'k.sqlite3'
        Knowledge(self.path)

    def test_the_list_is_long_and_has_no_sentence_twice(self):
        sentences = [c[2] for c in sweep.cases()]
        self.assertGreater(len(sentences), 200)
        self.assertEqual(len(sentences), len(set(sentences)))

    def test_every_named_action_is_in_the_list_of_ids(self):
        names = {a.name for a in sweep.catalog()}
        for expected, _, sentence in sweep.cases():
            if expected.startswith('action '):
                self.assertIn(expected.split()[1], names, sentence)

    def test_commands_and_questions_that_need_no_records_go_where_they_should(self):
        kinds = ('action ', 'state', 'body', 'blackbox', 'stop', 'music', 'timer', 'screenshot', 'web', 'model')
        asked = [c for c in sweep.cases() if c[0].startswith(kinds) and c[0] != 'model']
        results = sweep.check(self.path, sentences=asked)
        self.assertEqual([(r['question'], r['problems']) for r in results if r['status'] != ac.GOOD], [])

    def test_a_misheard_sentence_is_told_apart_from_one_nexus_does_not_take(self):
        results = sweep.check(self.path, hear=lambda s: 'turn on the nights', sentences=[('action v_lights', 'Lights', 'turn on the lights'),
                                                                                       ('stop', 'Stop', 'purple monkey')])
        self.assertIn('Misheard as "turn on the nights"', results[0]['problems'][0])
        self.assertIn('Even typed', results[1]['problems'][0])
        self.assertIn('0 of 2', sweep.summary(results))

    def test_stop_ends_it_and_a_broken_sentence_does_not(self):
        cancel = Event()

        def hear(sentence):
            if sentence == 'lights':
                raise OSError('no voice')
            cancel.set()
            return sentence
        results = sweep.check(self.path, hear=hear, cancel=cancel, sentences=[('action v_lights', 'L', 'lights'), ('stop', 'S', 'be quiet'), ('stop', 'S', 'shut up')])
        self.assertEqual([r['status'] for r in results], [ac.BAD, ac.GOOD])
        self.assertIn('OSError', results[0]['problems'][0])

    def test_speech_is_read_from_the_file_windows_writes(self):
        def run(command, input, **options):
            with wave.open(str(self.folder / 'sentence.wav'), 'wb') as audio:
                audio.setnchannels(1)
                audio.setsampwidth(2)
                audio.setframerate(16000)
                audio.writeframes(b'\x01\x00' * 100)
            return SimpleNamespace(returncode=0)
        windows = patch('sc_copilot.voice.render_command', return_value=('powershell', []))   # the real one exists on Windows only
        windows.start()
        self.addCleanup(windows.stop)
        self.assertEqual(sweep.speak('hello', self.folder, '', 0, 80, run=run), b'\x01\x00' * 100)
        with self.assertRaises(OSError):
            sweep.speak('hello', self.folder, '', 0, 80, run=lambda *a, **k: SimpleNamespace(returncode=1))

    def test_the_gear_can_be_put_up_and_down(self):
        self.assertEqual(match('put the gear down', sweep.catalog())[1].name, 'v_deploy_landing_system')
        self.assertEqual(match('put the landing gear up please', sweep.catalog())[1].name, 'v_retract_landing_system')
        for text in ("don't put the gear down", 'should i put the gear down', 'put the gear down and open the doors'):
            self.assertIsNone(match(text, sweep.catalog()), text)

    def test_what_whisper_heard_on_the_players_pc_is_put_right(self):
        from sc_copilot.misheard import repaired
        known = {'place': {}, 'ship': {}, 'good': {}}
        for heard, meant in (('How much is AC2 Hercules?', 'How much is a C2 Hercules?'), ('How fast is the gladiest?', 'How fast is the Gladius?'),
                             ('who makes the cutless black.', 'who makes the Cutlass black.'), ('What is the crew size of the karak?', 'What is the crew size of the Carrack?'),
                             ('What is the best size to, quantum drive?', 'What is the best size 2 quantum drive?'), ('What is a tear to medbed?', 'What is a tier 2 medbed?'),
                             ('MI thirsty.', 'am I thirsty.'), ('Speaks lower.', 'speak slower.'), ('Launch players', 'Launch flares'), ('Launch Chief', 'Launch chaff'),
                             ('Where do I sell my door?', 'Where do I sell my ore?')):
            with self.subTest(heard=heard):
                self.assertEqual(repaired(heard, known), meant)

    def test_room_talk_is_not_turned_into_an_order(self):
        from sc_copilot.misheard import repaired
        known = {'place': {}, 'ship': {}, 'good': {}}
        for text in ('shoot players', 'we should launch players into the sun', 'the chief said to launch', 'she speaks lower than him', 'he is mad at the bed'):
            with self.subTest(text=text):
                self.assertEqual(repaired(text, known), text)


if __name__ == '__main__':
    unittest.main()
