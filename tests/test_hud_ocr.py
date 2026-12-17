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
