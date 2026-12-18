"""Headless Qt tests for dialogs that only had manual checks: loadout draft editor and flight warnings."""
import importlib.util, json, os, tempfile, unittest
from pathlib import Path
from unittest.mock import Mock, patch

HAS_QT=importlib.util.find_spec('PySide6') is not None

SNAPSHOT={'ships':[{'name':'Test','version':'v','power':{'generation_segments':10},'ports':[{'name':'port','editable':True,'sizes':{'min':1,'max':1},
          'compatible_types':[{'type':'PowerPlant'}],'port_tags':[],'equipped_item_uuid':'old'}]}],
          'items_PowerPlant':[{'name':'Stock','uuid':'old','type':'PowerPlant','size':1,'version':'v','required_tags':[],'power_plant':{'power_segment_generation':10}},
                              {'name':'New','type':'PowerPlant','size':1,'version':'v','required_tags':[],'power_plant':{'power_segment_generation':15}},
                              {'name':'Too big','type':'PowerPlant','size':2,'version':'v','required_tags':[]}],
          'locations':[{'name':'Here'}]}


def vehicle(height,gear='RETRACTED'):
    from sc_copilot.flight_watch import GEAR
    return {'state':{'flight':{'state':{'gear':GEAR+gear,'is_landed':False},'instruments':{'radar_altitude':height}}}}


class QtCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        cls.app=QApplication.instance() or QApplication([])


@unittest.skipUnless(HAS_QT,'Qt not installed')
class LoadoutEditorTests(QtCase):
    def setUp(self):
        from sc_copilot.core import Knowledge
        from sc_copilot.editor_qt import LoadoutEditor
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.kb=Knowledge(Path(tmp.name)/'k.sqlite'); snap=Path(tmp.name)/'s.json'; snap.write_text(json.dumps(SNAPSHOT)); self.kb.ingest(snap)
        self.editor=LoadoutEditor(self.kb); self.addCleanup(self.editor.close)

    def test_create_substitute_inspect_and_remove(self):
        e=self.editor
        self.assertEqual([e.ship.itemText(i) for i in range(e.ship.count())],['Test'])
        e.draft.setText('Mine'); e.guard(e.create)
        self.assertEqual(e.build.currentText(),'Mine'); self.assertEqual(e.port.currentText(),'port')
        self.assertEqual(e.kind.currentText(),'PowerPlant'); self.assertIn('estimated generation 10',e.result.toPlainText())
        e.guard(e.find_parts)
        items=[e.item.itemText(i) for i in range(e.item.count())]
        self.assertIn('New',items); self.assertNotIn('Too big',items); self.assertIn('candidates pass',e.status.text())
        e.item.setCurrentText('New'); e.guard(e.save_part)
        self.assertIn('estimated generation 15',e.result.toPlainText()); self.assertIn('Saved substitution: New',e.status.text())
        e.guard(e.remove_part)
        self.assertIn('estimated generation 10',e.result.toPlainText()); self.assertIn('no substitution saved',e.status.text())

    def test_errors_shown_in_status_not_raised(self):
        e=self.editor; e.build.addItem('Ghost'); e.build.setCurrentText('Ghost')
        e.guard(e.load_build); self.assertEqual(e.status.text(),'Unknown build.')
        with patch('sc_copilot.editor_qt.candidates',side_effect=RuntimeError('C:\\private\\path')):
            e.guard(e.find_parts)
        self.assertEqual(e.status.text(),'Operation failed: RuntimeError')

    def test_switching_draft_clears_hardpoint_state(self):
        e=self.editor; e.draft.setText('A'); e.guard(e.create); e.draft.setText('B'); e.guard(e.create)
        e.build.setCurrentText('A')
        self.assertEqual((e.rows,e.port.count(),e.kind.count(),e.result.toPlainText()),([],0,0,''))


def make_owner():
    """A main-window stand-in with only the parts FlightWatch touches."""
    from PySide6.QtCore import QProcess
    from PySide6.QtWidgets import QCheckBox, QPlainTextEdit, QWidget
    owner=QWidget(); owner.private_conversation=QCheckBox(owner); owner.output=QPlainTextEdit(owner)
    owner.closing=False; owner.dialogue_queue=[]; owner.speech=QProcess(owner); owner.neural=None
    owner.speak=Mock(); owner.live_worker=None; owner.live_state=Mock(); owner.flight_watch=None
    return owner


@unittest.skipUnless(HAS_QT,'Qt not installed')
class FlightWatchDialogTests(QtCase):
    def setUp(self):
        from sc_copilot import flight_watch_qt
        self.mod=flight_watch_qt; self.owner=make_owner()
        self.watch=flight_watch_qt.FlightWatch(self.owner)
        self.watch.geiger.setChecked(False)  # no audio device on CI
        self.addCleanup(self.watch.stop); self.addCleanup(self.owner.deleteLater)

    def official(self,running=True):
        self.owner.live_worker=Mock(); self.owner.live_worker.isRunning.return_value=running

    def feed(self,*heights):
        """One official telemetry frame per height, half a second apart, so sink rate can be computed."""
        for i,h in enumerate(heights):
            self.owner.live_state.sections.return_value=(vehicle(h),{})
            with patch.object(self.mod.time,'monotonic',return_value=1000+i*.5): self.watch.step()

    def test_official_needs_connected_telemetry(self):
        self.watch.use_official()
        self.assertFalse(self.watch.official); self.assertIn('Operations first',self.watch.status.text())

    def test_official_stream_drives_callouts_and_speech(self):
        self.official(); self.watch.voice.setChecked(True); self.watch.use_official()
        self.assertTrue(self.watch.official); self.assertTrue(self.watch.timer.isActive()); self.assertFalse(self.watch.key.isEnabled())
        self.feed(105,100)
        self.assertIn('Radar height 100.0 m',self.watch.readings.text()); self.assertIn('Official telemetry',self.watch.status.text())
        self.assertIn('Check gear.',self.watch.banner.text()); self.assertIn('Check gear.',self.watch.output.toPlainText())
        self.owner.speak.assert_called_once()
        self.owner.live_state.sections.return_value=None; self.watch.step()
        self.assertEqual(self.watch.readings.text(),'Waiting for fresh data…')
        self.owner.live_worker.isRunning.return_value=False; self.watch.step()
        self.assertFalse(self.watch.official); self.assertEqual(self.watch.status.text(),'Official game telemetry stopped.')

    def test_speech_waits_while_voice_busy(self):
        self.official(); self.watch.voice.setChecked(True); self.owner.dialogue_queue=['busy']; self.watch.use_official()
        self.feed(105,100)
        self.assertIn('Check gear.',self.watch.banner.text()); self.owner.speak.assert_not_called()

    def test_private_mode_blocks_and_stops(self):
        self.owner.private_conversation.setChecked(True); self.official(); self.watch.use_official(); self.watch.toggle()
        self.assertFalse(self.watch.official); self.assertIsNone(self.watch.pool)
        self.owner.private_conversation.setChecked(False); self.watch.use_official()
        self.owner.private_conversation.setChecked(True); self.watch.step()
        self.assertFalse(self.watch.official); self.assertEqual(self.watch.status.text(),'Disconnected')

    def run_deck(self,result):
        """Connect to the SC Telemetry Deck bridge with poll() faked, then process one response."""
        calls=[]
        def poll(token,first):
            calls.append((token,first))
            if isinstance(result,Exception): raise result
            return result
        with patch.object(self.mod,'poll',poll):
            self.watch.key.setText(' sct_ext_token '); self.watch.toggle()
            self.assertEqual(self.watch.key.text(),''); self.assertEqual(self.watch.token,'sct_ext_token')
            self.watch.pending.result(timeout=5) if not isinstance(result,Exception) else self.watch.pending.exception(timeout=5)
            self.watch.step()
            if self.watch.pending: self.watch.pending.exception(timeout=5)
        return calls

    def test_deck_bridge_reading_and_follow_up_poll(self):
        calls=self.run_deck((vehicle(250),{'environment':{'ambientRadiationRate':0}}))
        self.assertEqual(calls,[('sct_ext_token',True),('sct_ext_token',False)])
        self.assertIn('Radar height 250.0 m',self.watch.readings.text()); self.assertIn('Connected · vehicle present',self.watch.status.text())
        self.watch.toggle()
        self.assertEqual((self.watch.token,self.watch.pool,self.watch.status.text()),('',None,'Disconnected'))

    def test_deck_bridge_errors_disconnect_without_detail(self):
        for error,text in ((PermissionError('403 token=abc'),'Access denied'),(OSError('refused'),'No usable response')):
            with self.subTest(error=type(error).__name__):
                self.run_deck(error)
                self.assertIn(text,self.watch.status.text()); self.assertNotIn('abc',self.watch.status.text())
                self.assertIsNone(self.watch.pool); self.assertEqual(self.watch.token,'')

    def test_delayed_deck_response_discarded(self):
        clock=iter([0.0])  # request sent at t=0, every later reading at t=10 s
        with patch.object(self.mod.time,'monotonic',lambda:next(clock,10.0)):
            self.run_deck((vehicle(100),{}))
        self.assertEqual(self.watch.readings.text(),'Delayed response discarded.')

    def test_show_watch_respects_private_mode_and_reuses_dialog(self):
        self.owner.private_conversation.setChecked(True); self.mod.show_watch(self.owner)
        self.assertIsNone(self.owner.flight_watch); self.assertIn('unavailable in private mode',self.owner.output.toPlainText())
        self.owner.private_conversation.setChecked(False)
        with patch.object(self.mod,'FlightWatch') as dialog:
            self.mod.show_watch(self.owner); self.mod.show_watch(self.owner)
        dialog.assert_called_once_with(self.owner); self.assertEqual(dialog.return_value.show.call_count,2)

    def test_log_review_reads_selected_file(self):
        with patch.object(self.mod.QFileDialog,'getOpenFileName',return_value=('game.log','')), \
             patch.object(self.mod,'read_log',return_value='No deaths found.') as read:
            self.watch.handle.setText('Pilot'); self.watch.review()
        read.assert_called_once_with('game.log','Pilot'); self.assertIn('No deaths found.',self.watch.output.toPlainText())
        with patch.object(self.mod.QFileDialog,'getOpenFileName',return_value=('game.log','')), patch.object(self.mod,'read_log',side_effect=OSError):
            self.watch.review()
        self.assertIn('Could not read selected log.',self.watch.output.toPlainText())


if __name__=='__main__': unittest.main()
