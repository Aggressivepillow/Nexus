"""Asking about a screenshot: wording, file choice, the model request and the window. No real model, game or microphone."""
import base64
import importlib.util
import io
import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from sc_copilot import screenshot_ask as ask
from sc_copilot.copilot_voice import wake_command


class Reply(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *_): return False


def server(tags=(ask.MODEL,), caps=('completion', 'vision'), text='A hangar.', sent=None):
    def open_url(request, timeout=0):
        body = json.loads(request.data) if request.data else None
        if sent is not None: sent.append((request.full_url, body))
        if request.full_url.endswith('/api/tags'): return Reply(json.dumps({'models': [{'name': n} for n in tags]}).encode())
        if request.full_url.endswith('/api/show'): return Reply(json.dumps({'capabilities': list(caps)}).encode())
        return Reply(json.dumps({'message': {'content': text}, 'done': True}).encode() + b'\n')
    return open_url


class WordingTests(unittest.TestCase):
    def test_questions_about_a_screenshot(self):
        for text in ('look at my screenshot', 'Take a look at my last screenshot.', "what does this screenshot say I should do?",
                     'Nexus, can you read the screen shot I just took', 'which of these guns is better in my latest screenshot',
                     'how do I fix what is on the screenshot'):
            self.assertEqual(ask.parse(text), ('new', text), text)
            self.assertEqual(wake_command(text), 'look', text)
        self.assertEqual(ask.parse('what else is in that screenshot')[0], 'same')

    def test_other_talk_is_left_alone(self):
        for text in ('take a screenshot', 'how do I take a screenshot', 'which key takes the screenshot', 'delete my last screenshot',
                     'watch my screenshot folder', 'where is my screenshot folder', 'where is my last screenshot', 'read a screenshot',
                     'what is a Gladius', '/ship my screenshot', '', None, 'my screenshot ' * 200):
            self.assertIsNone(ask.parse(text), text)

    def test_badly_heard_words_do_not_start_a_look(self):
        self.assertIsNone(wake_command('look at my screenshot', ('low confidence',)))


class FileTests(unittest.TestCase):
    def test_newest_picture_only(self):
        with tempfile.TemporaryDirectory() as d:
            live = Path(d); shots = live / 'ScreenShots'
            self.assertIsNone(ask.folder(d, locate=lambda _: live / 'Game.log'))
            shots.mkdir()
            self.assertEqual(ask.folder(d, locate=lambda _: live / 'Game.log'), shots)
            self.assertIsNone(ask.folder(d, locate=lambda _: None))
            self.assertIsNone(ask.folder(d, str(live / 'gone')))
            self.assertEqual(ask.newest(shots), (None, 0))
            for name, when in (('old.jpg', 100), ('new.PNG', 200), ('newer.txt', 300)):
                (shots / name).write_bytes(b'x'); os.utime(shots / name, (when, when))
            self.assertEqual(ask.newest(shots), (shots / 'new.PNG', 200.0))

    def test_age(self):
        self.assertEqual([ask.age(s) for s in (5, 90, 150, 3600, 200000)], ['just now', '1 minute ago', '2 minutes ago', '1 hour ago', '2 days ago'])


class ModelTests(unittest.TestCase):
    def test_ready_never_downloads(self):
        sent = []
        self.assertEqual(ask.ready(ask.MODEL, open_url=server(sent=sent)), '')
        self.assertIn('3.3 GB', ask.ready(ask.MODEL, open_url=server(tags=('qwen2.5:14b',), sent=sent)))
        self.assertIn('can not see', ask.ready(ask.MODEL, open_url=server(caps=('completion',), sent=sent)))
        self.assertFalse([url for url, _ in sent if 'pull' in url or 'chat' in url])
        with self.assertRaises(ValueError): ask.ready('qwen3-vl:235b-cloud', open_url=server())

    def test_request_stays_local_and_releases_the_model(self):
        sent = []
        self.assertEqual(ask.look(ask.MODEL, b'pixels', 'what is this', threading.Event(), open_url=server(sent=sent)), 'A hangar.')
        url, body = sent[0]
        self.assertEqual(url, 'http://127.0.0.1:11434/api/chat')
        self.assertEqual(body['keep_alive'], 0)
        self.assertNotIn('tools', body)
        self.assertEqual(base64.b64decode(body['messages'][1]['images'][0]), b'pixels')
        for bad in (b'', 'text', b'x' * (ask.MAX_PICTURE + 1)):
            with self.assertRaises(ValueError): ask.look(ask.MODEL, bad, 'q', threading.Event(), open_url=server())


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'Qt not installed')
class WindowTests(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PySide6.QtGui import QImage
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        self.desktop = desktop
        self.app = QApplication.instance() or QApplication([])
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        data = patch.object(desktop, 'DATA', Path(self.tmp.name)); data.start(); self.addCleanup(data.stop)
        self.w = desktop.Window(); self.addCleanup(self.close)
        self.shots = Path(self.tmp.name) / 'shots'; self.shots.mkdir()
        self.w.screenshots.folder.setText(str(self.shots))
        self.picture = self.shots / 'one.png'
        image = QImage(3840, 2160, QImage.Format.Format_RGB32); image.fill(0x203040); image.save(str(self.picture))
        self.w.speak_replies.setChecked(False)
        self.asked = []; self.problem = ''
        for target, value in (('ready', lambda model: self.problem), ('look', self.look)):
            p = patch.object(ask, target, value); p.start(); self.addCleanup(p.stop)
        warm = patch.object(self.w, 'warm_model'); self.warm = warm.start(); self.addCleanup(warm.stop)

    def close(self):
        self.w.copilot_saved = None; self.w.close(); self.app.processEvents()

    def look(self, model, picture, question, cancel, *, spoken=False, progress=None):
        self.asked.append((picture, question, spoken)); return 'You are in a hangar.'

    def settle(self):
        end = time.monotonic() + 10
        while self.w.worker is not None and time.monotonic() < end: self.app.processEvents(); time.sleep(.01)
        self.assertIsNone(self.w.worker)

    def type(self, text):
        self.w.question.setText(text); self.w.ask(); self.settle()
        return self.w.output.toPlainText()

    def test_typed_question_is_answered_from_the_newest_picture(self):
        from PySide6.QtGui import QImage
        from sc_copilot import core
        with patch.dict(core._WARM, {self.w.model.text(): (4096, None, time.monotonic() + 99)}):
            shown = self.type('look at my screenshot')
            self.assertNotIn(self.w.model.text(), core._WARM)   # the picture model may have pushed it out
        self.assertIn('You are in a hangar.', shown); self.assertIn('Read from one.png, saved just now', shown)
        sent = QImage.fromData(self.asked[0][0])
        self.assertEqual((sent.width(), sent.height()), (2048, 1152))
        self.warm.assert_called_once()
        self.assertEqual(self.w.question.text(), '')
        self.assertIn('You are in a hangar.', str(self.w.kb.history()))
        self.assertIsNone(self.w.generation_cancel)

    def test_that_screenshot_is_the_one_already_asked_about(self):
        self.type('look at my screenshot')
        other = self.shots / 'two.png'; other.write_bytes(self.picture.read_bytes()); os.utime(other, (time.time() + 5,) * 2)
        self.assertEqual(self.type('what else is in that screenshot').count('Read from one.png'), 2)
        self.assertIn('Read from two.png', self.type('look at my latest screenshot'))

    def test_a_missing_model_is_offered_with_its_size_and_not_downloaded(self):
        self.problem = ask.missing(ask.MODEL)
        with patch.object(self.desktop.QMessageBox, 'question', return_value=self.desktop.QMessageBox.StandardButton.No) as box, \
                patch('sc_copilot.ai_setup.pull') as pull:
            self.type('look at my screenshot')
            for _ in range(20): self.app.processEvents()
            self.assertIn('3.3 GB', box.call_args[0][2]); pull.assert_not_called()
        self.assertEqual(self.asked, []); self.warm.assert_not_called()

    def test_problems_are_said_plainly(self):
        self.picture.write_bytes(b'not a picture')
        self.assertIn('can not open that screenshot', self.type('look at my screenshot'))
        self.picture.unlink()
        self.assertIn('no screenshot in that folder', self.type('look at my screenshot'))
        self.w.screenshots.folder.setText(str(self.shots / 'gone'))
        self.assertIn('can not find your screenshot folder', self.type('look at my screenshot'))
        self.assertEqual(self.asked, [])

    def test_private_mode_keeps_nothing(self):
        self.w.private_conversation.setChecked(True)
        self.type('look at my screenshot')
        self.assertEqual(self.w.kb.history(), [])

    def test_cancel(self):
        def slow(model, picture, question, cancel, **_):
            cancel.wait(5); raise OSError()
        with patch.object(ask, 'look', slow):
            self.w.question.setText('look at my screenshot'); self.w.ask()
            self.w.cancel_generation(); self.settle()
        self.assertIn('Stopped looking', self.w.output.toPlainText())
        self.assertFalse(self.w.cancel_generation_button.isEnabled())

    def test_voice_question_is_spoken_back(self):
        said = []
        with patch.object(self.w, 'background_authorized', return_value=True), patch.object(self.w, 'speak', lambda text, **kw: said.append(text)):
            self.w.submit_background_voice('look at my screenshot', origin='wake'); self.settle()
        self.assertEqual(said, ['Taking a look.', 'You are in a hangar.'])
        self.assertTrue(self.asked[0][2])

    def test_open_microphone_passes_it_on(self):
        w = self.w; w.transcription_generation = w.transcript_gate.generation; w.background_capture = True; w.background_origin = 'wake'; w.open_heard = True
        with patch.object(w, 'background_authorized', return_value=True):
            w.transcript(json.dumps({'text': 'look at my screenshot', 'warnings': []}))
        self.assertEqual(w.background_pending, ('look at my screenshot', 'wake'))

    def test_button_uses_the_typed_question_and_any_file(self):
        self.w.question.setText('what is this')
        with patch('sc_copilot.screenshot_ask_qt.QFileDialog.getOpenFileName', return_value=(str(self.picture), '')):
            self.w.screenshots.choose(); self.settle()
        self.assertEqual(self.asked[0][1], 'what is this')

    def test_settings_are_kept(self):
        from sc_copilot.settings import load
        self.w.screenshots.model.setText('gemma3:4b'); self.w.save_settings()
        saved = load(self.w.settings_path)
        self.assertEqual((saved['vision_model'], saved['screenshot_folder']), ('gemma3:4b', str(self.shots)))


if __name__ == '__main__': unittest.main()
