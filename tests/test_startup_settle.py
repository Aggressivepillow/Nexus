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
