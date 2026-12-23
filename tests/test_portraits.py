"""Faces for the crew: storage, the drawn ones, the editor and the chat."""
import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch

from test_crew_members import WindowBase


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'needs PySide6')
class PortraitTests(WindowBase):
    def setUp(self):
        super().setUp()
        from PySide6.QtGui import QImage
        self.source=Path(self.tmp.name)/'face.png';image=QImage(300,500,QImage.Format.Format_RGB32);image.fill(0x00ff00);image.save(str(self.source));self.faces=self.w.portraits

    def middle(self,name,ratio=1.0):
        image=self.faces.face(name,40,ratio).toImage();return image.pixelColor(image.width()//2,3)

    def test_own_picture_or_first_letters(self):
        from sc_copilot.portraits import initials
        self.assertEqual((initials('Mira'),initials('Iron Jack'),initials("O'Neil")),('M','IJ','ON'))
        before=self.middle('Mira');self.faces.choose('Mira',self.source);self.assertEqual(self.middle('Mira').name(),'#00ff00');self.assertNotEqual(before.name(),'#00ff00')
        self.assertEqual(self.faces.face('Mira',40,2.0).width(),80);self.assertEqual(self.faces.face('Mira',40).toImage().pixelColor(0,0).alpha(),0)
        self.faces.rename('Mira','Myra');self.assertFalse(self.faces.has('Mira'));self.assertTrue(self.faces.has('Myra'));self.faces.remove('Myra');self.assertFalse(self.faces.has('Myra'))

    def test_a_bad_file_is_refused_and_leaves_nothing(self):
        bad=Path(self.tmp.name)/'bad.png';bad.write_bytes(b'nope')
        with self.assertRaises(ValueError):self.faces.choose('Mira',bad)
        with self.assertRaises(ValueError):self.faces.choose('..',self.source)
        self.assertFalse(self.faces.folder.exists() and any(self.faces.folder.iterdir()))

    def test_the_editor_picks_renames_and_removes(self):
        from PySide6.QtWidgets import QMessageBox
        from sc_copilot.crew_editor_qt import CrewEditor
        editor=CrewEditor(self.w);self.addCleanup(editor.deleteLater);editor.list.setCurrentRow(1);self.assertEqual(editor.name.text(),'Mira');self.assertFalse(editor.plain_button.isVisibleTo(editor))
        editor.use_picture(str(self.source));self.assertTrue(self.faces.has('Mira'));self.assertTrue(editor.plain_button.isVisibleTo(editor));self.assertFalse(editor.changed())
        editor.name.setText('Myra');self.assertTrue(editor.store());self.assertTrue(self.faces.has('Myra'));self.assertFalse(self.faces.has('Mira'))
        with patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.Yes):editor.remove()
        self.assertFalse(self.faces.has('Myra'));editor.add();self.assertFalse(editor.picture_button.isEnabled())

    def test_the_chat_shows_who_spoke(self):
        crew=self.w.crew;self.assertIsNotNone(crew.face('Mira: All good.',24,1.0));self.assertIsNotNone(crew.face('Control: Cleared.',24,1.0))
        for line in ('You: hello','All good.','Shields: fine',''):self.assertIsNone(crew.face(line,24,1.0))
        from sc_copilot.chat_qt import ChatLog
        chat=ChatLog();self.addCleanup(chat.deleteLater);chat.resize(500,400);asked=[];chat.face=lambda line,size,ratio:asked.append(line) or crew.face(line,size,ratio)
        chat.appendPlainText('Voice command: how are the shields?\nMira: All good.');chat.grab();self.assertIn('Mira: All good.',asked)


if __name__=='__main__':unittest.main()
