import importlib.util
import io
import os
import unittest
import wave
from unittest.mock import patch, Mock

from sc_copilot.flight_watch import Watch, click_wav, fetch, poll, GEAR
from sc_copilot.incident_review import review


def vehicle(h, gear='RETRACTED', landed=False):
    return {'state':{'flight':{'state':{'gear':GEAR+gear,'is_landed':landed},
                                'instruments':{'radar_altitude':h}}}}


class WatchTests(unittest.TestCase):
    def test_callouts(self):
        w = Watch()
        w.update(vehicle(105),{},0)
        _,h,sink,calls = w.update(vehicle(100),{},.5)
        self.assertEqual((h,sink),(100,10))
        self.assertIn('Check gear.',calls)
        self.assertIn('100 meters.',calls)
        self.assertIn('Sink rate',calls[0])
        self.assertEqual(w.update(vehicle(95),{},1)[3],[])
        self.assertEqual(w.update(vehicle(15),{},1.5)[3][0],'Pull up!')
        self.assertFalse(w.update(vehicle(0,landed=True),{},2)[3])
        self.assertFalse(w.update(vehicle(200),{},3)[3])
        self.assertFalse(w.update(vehicle(10),{},6)[3])
        self.assertNotIn('Check gear.',w.update(vehicle(9,'DEPLOYED'),{},6.5)[3])
        self.assertFalse(w.update({}, {},7)[3])

    def test_ticks(self):
        w = Watch()
        self.assertEqual(w.update({}, {'environment':{'ambientRadiationRate':2}},1)[0],2)
        for bad in (None,True,-1,float('nan'),0):
            self.assertEqual(w.update({}, {'environment':{'ambient_radiation_rate':bad}},2)[0],0)
        with wave.open(io.BytesIO(click_wav())) as audio:
            self.assertEqual(audio.getnframes(),480)
            self.assertNotEqual(set(audio.readframes(480)),{0})

    def test_read_only(self):
        with self.assertRaises(ValueError):
            fetch('sct_ext_12345678','actions')
        with self.assertRaises(ValueError):
            fetch('admin','actor')
        opener = Mock()
        opener.open.return_value = io.BytesIO(b'{}')
        with patch('sc_copilot.flight_watch.urllib.request.build_opener',return_value=opener):
            self.assertEqual(fetch('sct_ext_12345678','actor'),{})
        request = opener.open.call_args.args[0]
        self.assertEqual(request.get_method(),'GET')
        self.assertEqual(request.full_url,'http://127.0.0.1:8743/api/v1/telemetry/actor')
        with patch('sc_copilot.flight_watch.fetch',return_value={'can':{}}) as read:
            with self.assertRaises(PermissionError):
                poll('token',True)
            self.assertEqual(read.call_count,1)

    def test_incidents(self):
        death = "<Actor Death> CActor::Kill: 'Pilot' [123] in zone 'abc' killed by 'Other' [456] using 'Gun_A' [Class abc] with damage type 'Bullet'"
        result = review([death, death.replace('Pilot','Other').replace('Bullet','Blast'),
                         'Is GPU crash: Yes', 'EXCEPTION_ACCESS_VIOLATION', 'password=secret',
                         "<Register Service> Service 'sc.game.telemetry.v1.GameTelemetryService' registered"],'pilot')
        for word in ('Bullet','Gun_A','GPU crash','EXCEPTION_ACCESS_VIOLATION','registration seen'):
            self.assertIn(word,result)
        for word in ('Blast','secret','Other','123'):
            self.assertNotIn(word,result)
        self.assertNotIn('Character death',review([death],''))
        self.assertIn('unknown',review(['Disconnected'],'Pilot'))

    @unittest.skipUnless(importlib.util.find_spec('PySide6'), 'Qt required')
    def test_session_cleanup(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication,QWidget,QCheckBox
        from sc_copilot.flight_watch_qt import FlightWatch
        app = QApplication.instance() or QApplication([])
        owner = QWidget()
        owner.private_conversation = QCheckBox()
        owner.closing = False
        panel = FlightWatch(owner)
        panel.show()
        panel.key.setText('temporary')
        panel.output.appendPlainText('private')
        owner.private_conversation.setChecked(True)
        self.assertFalse(panel.isVisible())
        self.assertFalse(panel.key.text())
        self.assertFalse(panel.output.toPlainText())
        self.assertFalse(panel.timer.isActive())
        owner.close()
