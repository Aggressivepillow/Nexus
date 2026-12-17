import os
import tempfile
import unittest
from pathlib import Path
from sc_copilot.screenshot_watch import ScreenshotWatch


class ScreenshotTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        self.watch=ScreenshotWatch(self.root)

    def test_stable_only(self):
        old=self.root/'old.png'
        old.write_bytes(b'old')
        self.watch.poll()
        self.watch.poll()
        self.assertIsNone(self.watch.take())
        new=self.root/'ship.JPEG'
        new.write_bytes(b'a')
        self.watch.poll()
        new.write_bytes(b'ab')
        self.watch.poll()
        self.assertIsNone(self.watch.take())
        self.watch.poll()
        self.assertEqual(self.watch.take(),new)
        self.watch.poll()
        self.assertIsNone(self.watch.take())
        old.write_bytes(b'replaced')
        self.watch.poll()
        self.watch.poll()
        self.assertEqual(self.watch.take(),old)

    def test_latest_and_stale(self):
        self.watch.poll()
        a,b=self.root/'a.png',self.root/'b.JPG'
        a.write_bytes(b'abc')
        os.utime(a,(1600000000,1600000000))
        b.write_bytes(b'xyz')
        self.watch.poll()
        self.watch.poll()
        self.assertEqual(self.watch.take(),b)
        self.assertIsNone(self.watch.take())
        b.write_bytes(b'new file')
        self.watch.poll()
        self.watch.poll()
        b.unlink()
        self.assertIsNone(self.watch.take())

    def test_filters_and_stop(self):
        self.watch.poll()
        (self.root/'log.txt').write_bytes(b'x')
        (self.root/'empty.png').touch()
        (self.root/'folder.jpg').mkdir()
        (self.root/'folder.jpg'/'sub.png').write_bytes(b'x')
        self.watch.poll()
        self.watch.poll()
        self.assertIsNone(self.watch.take())
        (self.root/'stop.jpg').write_bytes(b'x')
        self.watch.poll()
        self.watch.poll()
        self.watch.stop.set()
        self.assertIsNone(self.watch.take())

    def test_folder_loss(self):
        self.root.rmdir()
        self.watch.run()
        self.assertTrue(self.watch.error)
