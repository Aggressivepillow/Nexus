"""Player pronunciation list: parsing and limits, phonics respelling, saving, other voices, Kokoro use and the editor."""
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from unittest import mock

from sc_copilot import pronunciations as pr
from sc_copilot.kokoro_g2p import LEXICON
from sc_copilot.kokoro_voice import VOCAB

HAS_MISAKI=importlib.util.find_spec('numpy') is not None and importlib.util.find_spec('misaki') is not None and importlib.util.find_spec('num2words') is not None
VOICE_DEPS='n/a on this platform: voice dependencies (misaki, numpy) are installed and tested on Windows CI'


class ParseTests(unittest.TestCase):
    def test_good_lines_comments_and_problems(self):
        entries,problems=pr.parse('# header\n\nQuantanium = kwon-TAY-nee-um\nOlisar=OH-lih-sar  # note\nPyro = /pˈIɹO/\n'
                                  'no equals\nTwo words = x\nX = 1abc\nY = /p<>/\nZ = /pˈIɹO\nW =\n')
        self.assertEqual(entries,{'Quantanium':('sounds','kwon-TAY-nee-um'),'Olisar':('sounds','OH-lih-sar'),'Pyro':('phonemes','pˈIɹO')})
        self.assertEqual([n for n,_ in problems],[6,7,8,9,10,11])

    def test_template_has_no_active_lines_and_limits(self):
        self.assertEqual(pr.parse(pr.TEMPLATE),({},[]))
        self.assertEqual(pr.parse('x'*(pr.MAX_BYTES+1))[1][0][0],0)
        many='\n'.join(f'Name{i} = nay' for i in range(pr.MAX_ENTRIES+3))
        entries,problems=pr.parse(many);self.assertEqual(len(entries),pr.MAX_ENTRIES);self.assertEqual(len(problems),3)
        self.assertEqual(pr.parse(None)[1],[(0,'Not text.')])
        self.assertFalse(pr.parse('A = '+'a'*90)[0])                       # spelling too long

    def test_phonics_matches_the_built_in_list(self):
        self.assertEqual(pr.to_phonemes('kwon-TAY-nee-um'),LEXICON['Quantanium'])
        self.assertEqual(pr.to_phonemes('OH-lih-sar'),LEXICON['Olisar'])
        self.assertEqual(pr.to_phonemes('LOR-vil'),LEXICON['Lorville'])
        self.assertEqual(pr.to_phonemes('PIE-roh'),'pˈIɹO');self.assertEqual(pr.to_phonemes('MY-kroh-tek'),'mˈIkɹOtɛk')
        self.assertEqual(pr.to_phonemes('dale'),'dˈAl');self.assertEqual(pr.to_phonemes('lilly'),'lˈɪli')
        self.assertEqual(pr.to_phonemes('zee-AHN'),'ziˈɑn')                  # capitals pick the stress
        for sound in ('kwon-TAY-nee-um','shoo-BIN','grim-HEX','ark corp',"o'neil"):
            out=pr.to_phonemes(sound);self.assertEqual(out.count('ˈ'),1,sound);self.assertTrue(all(c in VOCAB for c in out),sound)

    def test_respell_for_other_voices(self):
        entries,_=pr.parse('Olisar = OH-lih-sar\nPyro = /pˈIɹO/')
        self.assertEqual(pr.respell('Fly to Olisar, then OLISAR. Pyro stays.',entries),'Fly to oh lih sar, then oh lih sar. Pyro stays.')
        self.assertEqual(pr.respell('Olisars',entries),'Olisars');self.assertEqual(pr.respell('x',{}),'x')


class FileTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.dir=Path(self.tmp.name)

    def test_read_save_and_load(self):
        self.assertEqual(pr.read(self.dir),pr.TEMPLATE);self.assertEqual(pr.load(self.dir),{})
        self.assertEqual(pr.save(self.dir,'Olisar = OH-lih-sar'),[])
        self.assertEqual(pr.load(self.dir),{'Olisar':('sounds','OH-lih-sar')})
        self.assertTrue(pr.read(self.dir).endswith('\n'))
        problems=pr.save(self.dir,'broken line');self.assertTrue(problems)
        self.assertEqual(pr.load(self.dir),{'Olisar':('sounds','OH-lih-sar')})   # a bad list is never written
        pr.path(self.dir).write_text('Pyro = PIE-roh\n',encoding='utf-8')
        info=pr.path(self.dir).stat();os.utime(pr.path(self.dir),ns=(info.st_atime_ns,info.st_mtime_ns+10**9))
        self.assertEqual(pr.load(self.dir),{'Pyro':('sounds','PIE-roh')})         # edits outside Nexus are picked up

    def test_oversized_or_unreadable_file_is_ignored(self):
        pr.path(self.dir).write_bytes(b'A = b\n'*(pr.MAX_BYTES//5));self.assertEqual(pr.load(self.dir),{})
        self.assertEqual(pr.read(self.dir),pr.TEMPLATE)


@unittest.skipUnless(HAS_MISAKI,VOICE_DEPS)
class KokoroTests(unittest.TestCase):
    def test_list_overrides_and_restores_built_in_words(self):
        from sc_copilot.kokoro_g2p import Phonemizer
        p=Phonemizer()
        entries,_=pr.parse('Olisar = oh-LEE-sar\nPyro = /pˈIɹO/\nmicroTech = MY-kroh-tek')
        p.use_list(entries)
        out=p.phonemize('Fly to Olisar and olisar via microTech and Pyro.')
        self.assertEqual(out.count('Olˈisɑɹ'),2);self.assertIn('mˈIkɹOtɛk',out);self.assertIn('pˈIɹO',out)
        p.use_list({});self.assertIn(LEXICON['Olisar'],p.phonemize('Fly to Olisar.'))

    def test_engine_reads_the_list_from_the_data_folder(self):
        from sc_copilot.kokoro_voice import KokoroEngine
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        pr.save(tmp.name,'Olisar = oh-LEE-sar')
        engine=KokoroEngine.__new__(KokoroEngine);engine.data_dir=Path(tmp.name)
        g2p=mock.Mock();g2p.phonemize.return_value='';engine.phonemizers={False:g2p};engine.styles={'af_heart':[]};engine.voice='af_heart'
        import numpy;engine.np=numpy
        engine.synth('Olisar')
        g2p.use_list.assert_called_once_with({'Olisar':('sounds','oh-LEE-sar')})


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'PySide6 not installed')
class EditorTests(unittest.TestCase):
    def test_save_problems_and_hear(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from PySide6.QtGui import QTextCursor
        from sc_copilot.pronunciations_qt import PronunciationEditor
        app=QApplication.instance() or QApplication([])
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        spoken=[];editor=PronunciationEditor(tmp.name,spoken.append)
        self.assertEqual(editor.text.toPlainText(),pr.TEMPLATE)
        editor.text.setPlainText('Olisar = OH-lih-sar\nbroken')
        self.assertFalse(editor.save());self.assertIn('Line 2',editor.status.text());self.assertFalse(pr.path(tmp.name).exists())
        self.assertEqual(editor.text.textCursor().blockNumber(),1)          # cursor jumps to the bad line
        editor.text.setPlainText('Olisar = OH-lih-sar\n')
        cursor=editor.text.textCursor();cursor.movePosition(QTextCursor.MoveOperation.Start);editor.text.setTextCursor(cursor)
        editor.hear();self.assertEqual(spoken,['Olisar. Setting course for Olisar.'])
        self.assertEqual(pr.load(tmp.name),{'Olisar':('sounds','OH-lih-sar')})
        cursor.movePosition(QTextCursor.MoveOperation.End);editor.text.setTextCursor(cursor);editor.hear()
        self.assertIn('cursor',editor.status.text());self.assertEqual(len(spoken),1)
        editor.close()
        with patch('sc_copilot.pronunciations_qt.read',side_effect=PermissionError(13,'in use')):busy=PronunciationEditor(tmp.name,spoken.append)
        self.assertIn('in use',busy.status.text());self.assertFalse(busy.hear_button.isEnabled());self.assertFalse(busy.save())
        self.assertEqual(list(pr.load(tmp.name)),['Olisar']);busy.close();app.processEvents()


if __name__=='__main__':unittest.main()
