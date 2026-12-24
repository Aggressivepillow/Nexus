"""Changing words at start-up must not move what is around them (owner report 2026-12-23: the window nudged about)."""
import importlib.util
import os
import unittest

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
class SettleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app=QApplication.instance() or QApplication([])

    def settle(self):
        for _ in range(5):self.app.processEvents()

    def test_the_connection_words_do_not_move_the_live_display_controls(self):
        from sc_copilot.live_displays_qt import LiveDisplaysPanel
        from sc_copilot.live_telemetry import LiveState
        panel=LiveDisplaysPanel(LiveState());self.addCleanup(panel.deleteLater);panel.resize(2200,900);panel.show();self.settle();panel.timer.stop()
        long='Game telemetry not reachable. Waiting for Star Citizen and trying again in a moment.'
        def places():return [(w.x(),w.width()) for w in (panel.badge,panel.auto,panel.tabs.tabBar())],panel.docked
        panel.status.setText('Not connected');self.settle();before=places()
        panel.status.setText(long);self.settle()
        self.assertEqual(places(),before);self.assertEqual(panel.status.text(),long);self.assertEqual(panel.status.toolTip(),long)

    def test_the_level_badge_is_wide_enough_for_every_word_from_the_start(self):
        from sc_copilot.glance import WORDS,readout
        from sc_copilot.glance_qt import GlanceStrip
        from sc_copilot.live_telemetry import LiveState
        strip=GlanceStrip();self.addCleanup(strip.deleteLater);strip.resize(1800,220);strip.show_readout(readout(*LiveState().snapshot(0.0)));strip.show();self.settle()
        width=strip.badge.width()
        for word in WORDS.values():
            strip.badge.setText(word);self.settle();self.assertEqual(strip.badge.width(),width,word)

    def test_long_connection_words_do_not_make_the_banner_taller(self):
        from sc_copilot.glance import readout
        from sc_copilot.glance_qt import GlanceStrip
        strip=GlanceStrip();self.addCleanup(strip.deleteLater);strip.resize(900,260);strip.show();self.settle()
        def show(status):strip.show_readout(readout(status,{},False));self.settle();return strip.headline.height(),strip.slots[0].y()
        short=show('Connecting to game telemetry.')
        long='Game telemetry not reachable. Start Star Citizen, set Game Telemetry to Yes and keep Local Services Access on Local Only.'
        self.assertEqual(show(long),short);self.assertIn('Local Only',strip.headline.toolTip())

    def test_retrying_a_closed_game_does_not_keep_changing_the_status(self):
        import socket,threading,time
        from sc_copilot import official_telemetry as official
        from sc_copilot.live_telemetry import LiveState
        if not importlib.util.find_spec('grpc'):self.skipTest('gRPC not installed')
        import grpc
        with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
        state=LiveState();stop=threading.Event();seen=[];attempts=[];clear=state.clear
        def note(status):seen.append(status);clear(status)
        state.clear=note
        def factory():attempts.append(1);return grpc.insecure_channel(f'127.0.0.1:{port}')
        worker=threading.Thread(target=official.monitor,args=('A'*32,stop,state),kwargs={'channel_factory':factory},daemon=True);worker.start()
        end=time.monotonic()+8
        while len(attempts)<3 and time.monotonic()<end:time.sleep(.02)
        time.sleep(.3);stop.set();worker.join(5)
        self.assertGreaterEqual(len(attempts),3)
        self.assertEqual(set(seen[:-1]),{'Telemetry not reachable.'},seen)

    def test_crimestat_is_on_the_banner_and_a_dash_until_the_game_says(self):
        from sc_copilot.glance import readout
        from sc_copilot.glance_qt import GlanceStrip
        strip=GlanceStrip();self.addCleanup(strip.deleteLater);strip.resize(1800,260);strip.show();self.settle()
        def show(values,fresh=True):strip.show_readout(readout('Receiving frames',values,fresh));self.settle();return strip.crime.text(),strip.crime.width()
        unknown=show({},False)
        self.assertEqual(unknown[0],'CrimeStat —')
        self.assertEqual(show({'ship_class':'RSI_Aurora_MR','crime_stat':3}),('CrimeStat 3',unknown[1]))
        self.assertEqual(show({'ship_class':'RSI_Aurora_MR','crime_stat':0}),('CrimeStat 0',unknown[1]))
        self.assertEqual(show({'ship_class':'RSI_Aurora_MR'}),('CrimeStat —',unknown[1]))
        strip.fold(True);self.settle();self.assertTrue(strip.crime.isVisible())

    def test_waiting_for_the_game_says_only_that(self):
        from sc_copilot.glance import readout
        self.assertEqual(readout('Telemetry not reachable.',{},False).headline,'Telemetry not reachable.')
