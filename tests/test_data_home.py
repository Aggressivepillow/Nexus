import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sc_copilot import data_home


def link(target,name):os.symlink(target,name,target_is_directory=True)


@unittest.skipIf(os.name=='nt','n/a on this platform: symlinks need rights on Windows; the junction is checked by scripts/verify_rename.py')
class MoveTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.base=Path(temp.name);self.new=self.base/'Nexus';self.old=self.base/'SC-CoPilot'

    def old_data(self):
        self.old.mkdir();(self.old/'knowledge.sqlite').write_bytes(b'records');(self.old/'desktop-settings.json').write_text('{}')

    def test_first_installation_uses_the_new_name(self):
        self.assertEqual(data_home.locate(self.base),self.new)
        self.assertFalse(data_home.move(self.base,link));self.assertFalse(self.new.exists());self.assertFalse(self.old.exists())

    def test_old_data_is_renamed_and_old_paths_still_work(self):
        self.old_data();(self.old/'whisper').mkdir();(self.old/'nexus.lock').write_text('stale')
        self.assertEqual(data_home.locate(self.base),self.old)
        self.assertTrue(data_home.move(self.base,link))
        self.assertEqual(data_home.locate(self.base),self.new)
        self.assertEqual((self.new/'knowledge.sqlite').read_bytes(),b'records')
        self.assertTrue((self.old/'whisper').is_dir());self.assertTrue(data_home.is_link(self.old))
        self.assertFalse(data_home.move(self.base,link),'a second start changes nothing')

    def test_an_empty_new_folder_is_no_obstacle(self):
        self.old_data();self.new.mkdir()
        self.assertTrue(data_home.move(self.base,link));self.assertEqual(data_home.locate(self.base),self.new)

    def test_another_programs_folder_is_left_alone(self):
        self.new.mkdir();(self.new/'theirs.txt').write_text('x')
        self.assertEqual(data_home.locate(self.base),self.old)
        self.old_data()
        self.assertFalse(data_home.move(self.base,link));self.assertEqual(data_home.locate(self.base),self.old)
        self.assertEqual(os.listdir(self.new),['theirs.txt'])

    def test_a_refused_rename_keeps_the_old_folder(self):
        self.old_data()
        with mock.patch.object(data_home.os,'rename',side_effect=PermissionError):
            self.assertFalse(data_home.move(self.base,link))
        self.assertEqual(data_home.locate(self.base),self.old);self.assertTrue((self.old/'knowledge.sqlite').is_file())

    def test_no_junction_means_no_move(self):
        self.old_data()
        def refuse(target,name):raise OSError('no junctions here')
        self.assertFalse(data_home.move(self.base,refuse))
        self.assertEqual(data_home.locate(self.base),self.old);self.assertFalse(self.new.exists())

    def test_a_folder_the_player_linked_elsewhere_stays(self):
        elsewhere=self.base/'elsewhere';elsewhere.mkdir();link(elsewhere,self.old)
        self.assertFalse(data_home.move(self.base,link));self.assertEqual(data_home.locate(self.base),self.old)

    def test_the_test_setting_is_never_moved(self):
        with mock.patch.dict(os.environ,{'SC_COPILOT_DATA':str(self.base)}):
            self.assertFalse(data_home.move(link=link))


class SavedPathTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.base=Path(temp.name);self.new=self.base/'Nexus';self.old=self.base/'SC-CoPilot'
        self.saved=os.path.join(str(self.old),'whisper','base.en')

    def test_a_saved_path_follows_the_rename_without_the_link(self):
        self.new.mkdir();(self.new/'setup-seen').write_text('1')
        self.assertEqual(data_home.current(self.saved,self.base),os.path.join(str(self.new),'whisper','base.en'))
        self.assertEqual(data_home.current(str(self.old),self.base),str(self.new))

    def test_other_paths_and_words_are_left_alone(self):
        self.new.mkdir();(self.new/'setup-seen').write_text('1')
        for value in ('','copilot',str(self.old)+'-backup',os.path.join(str(self.base),'models','x')):
            self.assertEqual(data_home.current(value,self.base),value)

    def test_nothing_changes_while_the_folder_still_has_its_old_name(self):
        self.assertEqual(data_home.current(self.saved,self.base),self.saved)

    def test_saved_settings_are_translated_when_they_are_read(self):
        from sc_copilot import settings
        self.new.mkdir();(self.new/'setup-seen').write_text('1')
        with mock.patch.dict(os.environ,{'LOCALAPPDATA':str(self.base),'SC_COPILOT_DATA':''}):
            self.assertEqual(settings.validate({'whisper_path':self.saved})['whisper_path'],os.path.join(str(self.new),'whisper','base.en'))


if __name__=='__main__':unittest.main()
