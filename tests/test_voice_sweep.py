import json
import tempfile
import unittest
import wave
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch

from sc_copilot import answer_check as ac
from sc_copilot import voice_sweep as sweep
from sc_copilot import voice_sweep_names as names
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
        kinds = ('action ', 'state', 'body', 'blackbox', 'stop', 'music', 'timer', 'web', 'model')
        asked = [c for c in sweep.cases() if c[0].startswith(kinds) and c[0] != 'model']
        results = sweep.check(self.path, sentences=asked)
        self.assertEqual([(r['question'], r['problems']) for r in results if r['status'] != ac.GOOD], [])

    def test_a_misheard_sentence_is_told_apart_from_one_nexus_does_not_take(self):
        results = sweep.check(self.path, hear=lambda s: 'turn on the nights', sentences=[('action v_lights_on', 'Lights', 'turn on the lights'),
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

    def test_questions_about_saved_names_follow_the_list_until_the_time_is_up(self):
        records = self.folder / 'r.json'
        records.write_text(json.dumps({'ships': [{'name': n, 'version': '4.10.3-LIVE.1'} for n in ('MISC Prospector', 'Aurora Mk II', 'Ares Star Fighter Ion Wikelo Sneak Special')]}))
        kb = Knowledge(self.path)
        kb.ingest(records)
        self.assertEqual(sorted(names.records(kb)['ship']), ['Aurora', 'Prospector'])
        extra = names.extra(kb, 1)
        self.assertEqual(len(extra), len({e[2] for e in extra}))
        self.assertNotEqual([e[2] for e in extra], [e[2] for e in names.extra(kb, 2)])
        ticks = iter(range(0, 10000, 10))
        kept = []
        results = sweep.check(self.path, sentences=[('stop', 'S', 'be quiet')], extras=True, seconds=200, keep=lambda out: kept.append(len(out)), clock=lambda: next(ticks))
        self.assertEqual([r['extra'] for r in results[:2]], [False, True])
        self.assertLess(len(results), len(extra) + 1)
        self.assertIn('Questions about saved names', sweep.summary(results))

    def test_time_left_over_has_the_list_read_faster_then_slower(self):
        heard = []

        def hear(sentence, pace=0):
            heard.append(pace)
            return sentence
        items = [('stop', 'S', 'be quiet'), ('stop', 'S', 'stop talking')]
        results = sweep.check(self.path, hear=hear, sentences=items, paces=sweep.PACES)
        self.assertEqual(heard, [0, 0, 3, 3, -3, -3])
        self.assertEqual([r['pace'] for r in results], heard)
        self.assertFalse(any(r['extra'] for r in results))
        text = sweep.summary(results)
        self.assertIn('Read faster: 2 of 2', text)
        self.assertIn('Read slower: 2 of 2', text)
        self.assertEqual(len(sweep.check(self.path, sentences=items, paces=sweep.PACES)), 2)   # written words only: once

    def test_another_name_heard_with_another_answer_is_a_fault(self):
        item = ('answer', 'Ship names', 'how much is a Gladius', 'Gladius')
        with patch.object(sweep, 'follow', lambda kb, text, actions, provider: ('answer', text)):
            results = sweep.check(self.path, hear=lambda s: 'how much is a Gladiator', sentences=[item])
        self.assertIn('Heard another name', results[0]['problems'][0])

    def test_a_long_list_of_faults_is_cut_on_screen(self):
        rows = [{'question': f'q{i}', 'status': ac.BAD, 'problems': ['x']} for i in range(sweep.SHOWN + 5)]
        self.assertIn('and 5 more', sweep.summary(rows))

    def test_the_hour_long_run_saves_one_report_and_drops_the_unfinished_one(self):
        from sc_copilot.answer_check_qt import work_long
        said = []
        with patch.object(sweep, 'LIST', 'stop|Stop\n' + '\n'.join(f'be quiet {i}' for i in range(101))), patch.object(sweep, 'SECONDS', 600):
            text = work_long(self.path, '', self.folder, said.append, Event(), desktop=self.folder)
        self.assertIn('Report saved', text)
        self.assertEqual([p.name for p in (self.folder / 'reports').iterdir() if 'unfinished' in p.name], [])
        self.assertTrue(any('minutes left' in line for line in said))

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
