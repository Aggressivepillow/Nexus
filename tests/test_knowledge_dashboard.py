import importlib.util,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from sc_copilot.core import Knowledge
from sc_copilot.knowledge_sync import audit_snapshot

class DashboardTests(unittest.TestCase):
    def test_snapshot(self):
        with tempfile.TemporaryDirectory() as d:
            kb=Knowledge(Path(d)/'test.sqlite')
            with kb.connect() as db:
                db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('comm_links_index','Example','{"id":42}','test','Unknown'))
            with patch('urllib.request.build_opener',side_effect=AssertionError):
                data=audit_snapshot(kb)
            self.assertGreater(data['database'],0)
            self.assertEqual(data['cache'],0)
            self.assertIn('ships',data['empty'])
            self.assertEqual(next(r for r in data['details'] if r['target']=='comm_links_details')['missing'],1)

    @unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt required')
    def test_dashboard_and_modes(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from PySide6.QtGui import QImage
        from sc_copilot import desktop
        from sc_copilot.assisted_review import load_image
        from sc_copilot.knowledge_dashboard import Dashboard
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d,patch.object(desktop,'DATA',Path(d)):
            w=desktop.Window()
            try:
                self.assertEqual(w.operating_mode.currentIndex(),0)
                self.assertFalse(w.operating_mode.model().item(2).isEnabled())
                w.operating_mode.setCurrentIndex(2)
                self.assertEqual(w.operating_mode.currentIndex(),0)
                w.operating_mode.setCurrentIndex(1)
                self.assertFalse(w.review_image_button.isHidden())
                path=Path(d)/'fixture.png'
                image=QImage(32,32,QImage.Format.Format_RGB32)
                image.fill(0)
                self.assertTrue(image.save(str(path)))
                self.assertEqual(load_image(path).width(),32)
                path.write_bytes(b'bad image')
                with self.assertRaises(ValueError):load_image(path)
                panel=Dashboard(w)
                panel.render(json.dumps(audit_snapshot(w.kb)))
                self.assertEqual(panel.coverage.rowCount(),3)
                self.assertIn('0 records',panel.summary.text())
                self.assertGreater(panel.jobs.rowCount(),0)
                panel.close()
            finally:w.close()
