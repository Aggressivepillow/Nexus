import tempfile,unittest
from pathlib import Path

from launch import hold_smoke


class HoldSmoke(unittest.TestCase):
    def test_waits_only_while_the_file_is_there(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'hold';path.write_text('');waits=[]
            def sleep(seconds):
                waits.append(seconds)
                if len(waits)==3:path.unlink()
            hold_smoke(str(path),sleep=sleep);self.assertEqual(len(waits),3)
            hold_smoke(str(path),sleep=sleep);hold_smoke(None,sleep=sleep);self.assertEqual(len(waits),3)

    def test_gives_up_after_the_limit(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'hold';path.write_text('')
            hold_smoke(str(path),limit=0,sleep=lambda _:self.fail('waited past the limit'))
