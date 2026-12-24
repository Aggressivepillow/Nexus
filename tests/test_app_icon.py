import os
import struct
import unittest
from importlib.util import find_spec
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


class AppIconTests(unittest.TestCase):
    def test_icon_file_holds_every_size(self):
        data=(ROOT/'installer'/'nexus.ico').read_bytes()
        reserved,kind,count=struct.unpack_from('<HHH',data);self.assertEqual((reserved,kind),(0,1))
        sizes=[]
        for index in range(count):
            width,*_,length,offset=struct.unpack_from('<BBBBHHII',data,6+16*index);sizes.append(width or 256)
            self.assertEqual(data[offset:offset+8],b'\x89PNG\r\n\x1a\n');self.assertLessEqual(offset+length,len(data))
        self.assertEqual(sizes,[16,20,24,32,40,48,64,128,256])

    def test_build_and_installer_use_it(self):
        self.assertIn('--icon installer/nexus.ico',(ROOT/'.github'/'workflows'/'windows.yml').read_text(encoding='utf-8'))
        self.assertIn('SetupIconFile=nexus.ico',(ROOT/'installer'/'SC-CoPilot.iss').read_text(encoding='utf-8'))

    @unittest.skipUnless(find_spec('PySide6'),'PySide6 is not installed')
    def test_window_and_tray_pictures_load(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import app_icon
        app=QApplication.instance() or QApplication([])
        self.assertIsNotNone(app)
        for size in app_icon.SIZES:
            picture=app_icon.icon().pixmap(size,size);self.assertFalse(picture.isNull())
        self.assertFalse(app_icon.icon().isNull())
        self.assertEqual(sorted(s.width() for s in app_icon.icon().availableSizes()),list(app_icon.SIZES))


if __name__=='__main__':unittest.main()
