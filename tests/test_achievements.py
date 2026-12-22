import importlib.util
import io
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import wave

from sc_copilot.achievements import Progress, mission_event, KillReader, tone
from sc_copilot.mission_lifecycle import MissionLedger
from sc_copilot.manual_awareness import ManualAwareness

LINE = "<2026-12-18T12:00:00Z> <Actor Death> CActor::Kill: 'Target' [1] in zone 'space' killed by 'Pilot' [2] using 'Gun'\n"


class AwardTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/'progress.sqlite'
        self.log = Path(tmp.name)/'Game.log'
        self.log.write_text(LINE)

    def test_unique_milestones_and_preferences(self):
        store = Progress(self.path)
        self.assertFalse(store.settings()['kill'])
        store.setting('kill',1)
        store.setting('volume',20)
        record = dict(id='1',kind='Mining',outcome='Record closed',result='Successful',
                      revenue=110000,expenses=10000)
        self.assertEqual(store.record([mission_event(record)]),(['First contract','In the black'],0))
        store = Progress(self.path)
        self.assertEqual(store.settings(),dict(kill=1,chime=1,volume=20))
        self.assertEqual(store.record([mission_event(record)]),([],0))
        self.assertEqual(store.state()[0]['wins'],1)
        self.assertIsNone(mission_event(dict(record,outcome='Abandoned')))
        self.assertIsNone(mission_event(dict(record,result='Failed')))

    def test_new_kills_only(self):
        reader = KillReader(self.log,'PILOT')
        self.assertEqual(reader.poll(),[])
        with self.log.open('a') as f:
            f.write(LINE.replace('Pilot','Pilot2') + LINE.replace('Target','Pilot') + LINE[:40])
        self.assertEqual(reader.poll(),[])
        with self.log.open('a') as f:
            f.write(LINE[40:]+LINE)
        store = Progress(self.path)
        self.assertEqual(store.record(reader.poll()),(['First strike'],1))
        self.assertEqual(reader.poll(),[])
        self.log.write_text('')
        with self.assertRaises(OSError):
            reader.poll()
        self.assertNotIn(b'Target',self.path.read_bytes())

    def test_audio(self):
        for kind,duration in [('kill',.23),('chime',1.28)]:
            with wave.open(io.BytesIO(tone(kind))) as audio:
                self.assertAlmostEqual(audio.getnframes()/audio.getframerate(),duration,places=3)
                self.assertGreater(len(set(audio.readframes(2000))),10)

    @unittest.skipUnless(importlib.util.find_spec('PySide6'), 'Qt required')
    def test_panel(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication, QWidget, QPushButton, QCheckBox, QPlainTextEdit
        from sc_copilot.achievements_qt import Awards
        app = QApplication.instance() or QApplication([])
        owner = QWidget()
        owner.private_conversation = QCheckBox()
        owner.output = QPlainTextEdit()
        owner.mission_ledger = MissionLedger()
        owner.manual_awareness = ManualAwareness()
        owner.hud_history = SimpleNamespace(ship='Test')
        owner.event_sounds = SimpleNamespace(uses=lambda key:False)
        panel = owner.awards = Awards(owner,self.path,QPushButton(owner))
        panel.open_panel()
        panel.handle.setText('Pilot')
        panel.start(self.log)
        with patch.object(panel,'play') as play:
            with self.log.open('a') as f:
                f.write(LINE)
            panel.poll()
            play.assert_called_once_with('chime')
            panel.options['kill'].setChecked(True)
            with self.log.open('a') as f:
                f.write(LINE.replace('00Z','01Z'))
            panel.poll()
            play.assert_called_with('kill')
            ledger = owner.mission_ledger
            ledger.act(owner,'prepare',0,'Mining')
            ledger.act(owner,'depart',1)
            ledger.act(owner,'arrive',30)
            ledger.active.result='Successful'
            ledger.act(owner,'complete',31)
            play.assert_called_with('chime')
            self.assertIn('First contract',owner.output.toPlainText())
        owner.private_conversation.setChecked(True)
        self.assertFalse(panel.timer.isActive())
        self.assertIsNone(panel.reader)
        self.assertFalse(panel.handle.text())
        owner.close()
