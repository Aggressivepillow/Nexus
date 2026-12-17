import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from sc_copilot.hud_ocr import suggestions,LIMIT


def words(*lines):
    return ''.join(f'5\t1\t{i}\t1\t1\t{j}\t10\t10\t20\t20\t{score}\t{word}\n'
                   for i,(line,score) in enumerate(lines,1)
                   for j,word in enumerate(line.split(),1)).encode()


class OCRTests(unittest.TestCase):
    def test_percentages(self):
        data=words(('SHIELDS 84%',96.3),('Hull: 100 %',70),('Hydrogen fuel 0%',90),('Quantum Fuel 61%',88))
        self.assertEqual(suggestions(data),{'shield_pct':(84,96),'hull_pct':(100,70),
                       'hydrogen_fuel_pct':(0,90),'quantum_fuel_pct':(61,88)})

    def test_reject_ambiguous_and_low_scores(self):
        data=words(('Hull 10%',98),('Hull 11%',93),('SHIELD 80%',69.9),
                   ('Fuel 30%',99),('Quantum fuel 101%',99),('Hydrogen Fuel 60%',float('nan')),
                   ('target shield 30%',99),('Atmosphere breathable',99))
        self.assertEqual(suggestions(data),{})
        with self.assertRaises(ValueError):suggestions(b'x'*(LIMIT+1))

    def test_lowest_word(self):
        raw=words(('shield 30%',95)).replace(b'95\t30%',b'68\t30%')
        self.assertEqual(suggestions(raw),{})

    @unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt required')
    def test_confirmation_is_required(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication,QDialog,QPushButton
        from PySide6.QtGui import QImage
        from sc_copilot import assisted_review as ui
        app=QApplication.instance() or QApplication([])
        class Fake(ui.QProcess):
            def start(self,*args):
                self.finished.emit(0,self.ExitStatus.NormalExit)
            def readAllStandardOutput(self):
                return ui.QByteArray(words(('Hull 93%',91)))
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'fixture.png'
            image=QImage(32,32,QImage.Format.Format_RGB32)
            image.fill(0)
            self.assertTrue(image.save(str(path)))
            def run(dialog):
                offer=next(b for b in dialog.findChildren(QPushButton) if b.text().startswith('Use 93%'))
                dialog.findChild(ui.RegionLabel).reset()
                self.assertTrue(offer.isHidden())
                self.assertEqual(offer.text(),"")
                next(b for b in dialog.findChildren(QPushButton) if b.text()=="Rescan").click()
                self.assertTrue(offer.text().startswith("Use 93%"))
                if use:offer.click()
                return result
            with patch.object(ui,'QProcess',Fake),patch.object(QDialog,'exec',run),patch.object(Path,'is_file',return_value=True),patch.dict(os.environ,{'ProgramFiles':d}):
                for use,result,expected in [(False,QDialog.DialogCode.Accepted,{}),(True,QDialog.DialogCode.Rejected,{}),(True,QDialog.DialogCode.Accepted,{'hull_pct':93})]:
                    self.assertEqual(ui.review(None,path),expected)

    def test_multiple_regions(self):
        from collections import defaultdict
        from sc_copilot.hud_ocr import collect, resolve
        candidates=defaultdict(dict)
        collect(words(('Hull 90%',92),('Shield 70%',80)),candidates)
        collect(words(('Hull 90%',97),('Quantum Fuel 63%',95)),candidates)
        collect(words(('Hydrogen Fuel 5%',69),('Shield 80%',91)),candidates)
        self.assertEqual(resolve(candidates),({'hull_pct':(90,97),'quantum_fuel_pct':(63,95)},['shield_pct']))

    @unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt required')
    def test_batch_review(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication,QDialog,QPushButton,QLabel
        from PySide6.QtGui import QImage
        from sc_copilot import assisted_review as ui
        app=QApplication.instance() or QApplication([])
        results=[b'',b'',words(('Hull 90%',90),('Shield 80%',90)),None,
                 words(('Hull 92%',91),('Quantum Fuel 61%',93))]
        class Fake(ui.QProcess):
            def start(self,*args):
                self.raw=results.pop(0)
                self.finished.emit(int(self.raw is None),self.ExitStatus.NormalExit)
            def readAllStandardOutput(self):
                return ui.QByteArray(self.raw or b'')
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            path=root/'fixture.png'
            image=QImage(100,100,QImage.Format.Format_RGB32)
            image.fill(0)
            self.assertTrue(image.save(str(path)))
            store=ui.Profiles(root/'hud-profiles.sqlite3',100,100)
            for i in range(3):
                store.save(str(i),(i*30,0,30,50),i)
            def run(dialog):
                buttons=dialog.findChildren(QPushButton)
                def click(text):
                    next(b for b in buttons if b.text().startswith(text)).click()
                click('Scan all profiles')
                click('Stop scan')
                app.processEvents()
                self.assertEqual(len(results),3)
                click('Scan all profiles')
                from PySide6.QtTest import QTest
                for _ in range(100):
                    if not results:break
                    QTest.qWait(10)
                self.assertFalse(results)
                self.assertTrue(any('withheld for Hull' in label.text() and 'failed for 1' in label.text()
                                    for label in dialog.findChildren(QLabel)))
                self.assertEqual(sorted(b.text().split()[1] for b in buttons if b.text().startswith('Use ')),['61%','80%'])
                click('Use 61%')
                return QDialog.DialogCode.Accepted
            with patch.object(ui,'DATA',root),patch.object(ui,'QProcess',Fake),patch.object(QDialog,'exec',run),patch.object(Path,'is_file',return_value=True),patch.dict(os.environ,{'ProgramFiles':d}):
                self.assertEqual(ui.review(None,path),{'quantum_fuel_pct':61})

    @unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt required')
    def test_hidden_scan_reuses_results_and_discards_late_output(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication,QDialog,QPushButton
        from PySide6.QtGui import QImage
        from sc_copilot import assisted_review as ui
        app=QApplication.instance() or QApplication([])
        processes=[]
        class Delayed(ui.QProcess):
            def start(self,*args):
                processes.append(self)
            def readAllStandardOutput(self):
                return ui.QByteArray(words(('Hull 72%',94)))
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            path=root/'hud.png'
            image=QImage(60,40,QImage.Format.Format_RGB32)
            image.fill(0)
            self.assertTrue(image.save(str(path)))
            ui.Profiles(root/'hud-profiles.sqlite3',60,40).save('Hull',(0,0,40,30),1)
            shown=[]
            def run(dialog):
                shown.append(True)
                next(b for b in dialog.findChildren(QPushButton) if b.text().startswith('Use 72%')).click()
                return QDialog.DialogCode.Accepted
            with patch.object(ui,'DATA',root),patch.object(ui,'QProcess',Delayed),patch.object(QDialog,'exec',run),patch.object(Path,'is_file',return_value=True),patch.dict(os.environ,{'ProgramFiles':d}):
                first=ui.prepare_review(None,path)
                self.assertTrue(first.busy())
                self.assertFalse(processes[0].parent().isVisible())
                first.discard()
                processes[0].finished.emit(0,Delayed.ExitStatus.NormalExit)
                self.assertEqual(first.present(),{})
                second=ui.prepare_review(None,path)
                processes[1].finished.emit(0,Delayed.ExitStatus.NormalExit)
                self.assertFalse(second.busy())
                self.assertFalse(shown)
                self.assertEqual(second.present(),{'hull_pct':72})
                self.assertEqual(second.present(),{})
                self.assertEqual(len(processes),2)
                self.assertEqual(len(shown),1)
