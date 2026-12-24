import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from sc_copilot import game_reader, starstrings


class GameReader(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name)
        self.program = self.data / 'Nexus-RDR.exe'
        self.program.write_bytes(b'made up')
        self.calls, self.installs = [], []

    def runner(self, code=0, note='', writes=True):
        def run(command, **options):
            self.calls.append((command, options))
            target = Path(command[2])
            if writes:
                target.write_text('{}')
            if note:
                target.with_suffix('.error.txt').write_text(note)
            return SimpleNamespace(returncode=code)
        return run

    def refresh(self, run, installed=True):
        state = {'installed': {'name': 'x'}} if installed else {}
        with mock.patch.object(starstrings, 'load_state', return_value=state), mock.patch.object(game_reader, 'load', return_value='Loaded.') as load:
            report = game_reader.refresh(None, self.data, str(self.program), extras=lambda: 'extras', run=run, live=Path('LIVE'), download=lambda kb, progress: 'Wiki done.',
                                         install=lambda *a, **k: self.installs.append(k) or 'StarStrings installed.')
        return report, load

    def test_reads_loads_then_updates_starstrings(self):
        report, load = self.refresh(self.runner())
        self.assertEqual(report, 'Wiki done.\nLoaded.\nStarStrings installed.')
        command, options = self.calls[0]
        self.assertEqual(command, [str(self.program), 'LIVE', str(self.data / 'nexus-stats.json')])
        self.assertNotIn('shell', options)
        self.assertEqual(self.installs, [{'force': True, 'extras': 'extras'}])
        load.assert_called_once()

    def test_leaves_starstrings_alone_when_nexus_did_not_install_it(self):
        report, _ = self.refresh(self.runner(), installed=False)
        self.assertIn('left alone', report)
        self.assertEqual(self.installs, [])

    def test_a_failed_read_loads_and_installs_nothing(self):
        (self.data / 'nexus-stats.json').write_text('old')
        for run, words in ((self.runner(1, 'Star Citizen is running.\n', False), 'Star Citizen is running.'),
                           (self.runner(0, writes=False), 'saved nothing'), (mock.Mock(side_effect=OSError), 'could not be started')):
            report, load = self.refresh(run)
            self.assertIn(words, report)
            load.assert_not_called()
        self.assertEqual(self.installs, [])
        self.assertFalse((self.data / 'nexus-stats.json').exists())

    def test_the_download_follows_what_is_already_saved(self):
        result, asked = {}, {}

        def check(kb, **options):
            asked.update(options)
            return dict(state='current', version='5.0', report='Knowledge base is current.')
        with mock.patch('sc_copilot.knowledge_autoupdate.run', check), \
                mock.patch('sc_copilot.refresh_coordination.coordinated', side_effect=lambda kb, job: job()):
            self.assertIn('up to date', game_reader.wiki(None, print, {'last_version': '5.0'}, result))
        self.assertEqual((asked['last_version'], result['version']), ('5.0', '5.0'))
        with mock.patch('sc_copilot.refresh_coordination.coordinated', side_effect=OSError):
            self.assertIn('were kept', game_reader.wiki(None, print, {}, {}))

    def test_only_the_reader_is_remembered(self):
        other = self.data / 'other.exe'
        other.write_bytes(b'x')
        with self.assertRaises(ValueError):
            game_reader.remember(self.data, other)
        self.assertIsNone(game_reader.saved(self.data))
        game_reader.remember(self.data, self.program)
        self.assertEqual(game_reader.saved(self.data), str(self.program))
        self.program.unlink()
        self.assertIsNone(game_reader.saved(self.data))


if __name__ == '__main__':
    unittest.main()
