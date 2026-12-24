"""A file another program holds must never be saved over with less than it had, and the release build uses fixed versions."""
import builtins
import io
import json
import re
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

from sc_copilot import mfd_layouts,mining,passphrase_store,pocket_voice,safe_store,session_log,starstrings,stats_file
from sc_copilot.reputation import Reputation
from sc_copilot.timed_reminders import ReminderBook
from sc_copilot.tool_fit import Fits

ROOT=Path(__file__).resolve().parents[1]


@contextmanager
def held(path):
    """What a virus scanner or a backup program does on Windows: the file exists but opening it fails."""
    real=io.open
    def opening(file,*args,**kwargs):
        if isinstance(file,(str,Path)) and Path(file)==Path(path):raise PermissionError('in use')
        return real(file,*args,**kwargs)
    with mock.patch('io.open',opening),mock.patch.object(builtins,'open',opening):yield


class LockedFile(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.data=Path(temp.name)

    def test_locked_is_not_missing(self):
        path=self.data/'a.json'
        self.assertFalse(safe_store.locked(path))
        path.write_text('{}')
        self.assertFalse(safe_store.locked(path))
        with held(path):self.assertTrue(safe_store.locked(path))

    def test_session_log_keeps_saved_sessions(self):
        path=self.data/'session_log.json'
        old=session_log.Session(started=1000.0,ended=2000.0,played=900.0)
        session_log.save([old],path)
        before=path.read_bytes()
        with held(path):
            note=session_log.record([session_log.Session(started=5000.0,ended=6000.0,played=900.0)],path=path)
            session_log.mark_shown('2026-12-23',path=path)
        self.assertIn('Could not save',note)
        self.assertEqual(path.read_bytes(),before)

    def test_session_log_that_would_be_too_large_drops_the_oldest(self):
        path=self.data/'session_log.json'
        contracts=[{'title':'x'*80,'payout':1000}]*session_log.MAX_CONTRACTS
        many=[session_log.Session(started=float(i),ended=float(i),played=900.0,contracts=contracts) for i in range(1,session_log.MAX_SESSIONS+1)]
        session_log.save(many,path)
        kept=session_log.load(path)
        self.assertTrue(0<len(kept)<len(many))
        self.assertEqual(kept[-1].started,float(session_log.MAX_SESSIONS))
        self.assertLessEqual(path.stat().st_size,session_log.MAX_FILE)

    def test_refinery_and_mfd_refuse_to_change_a_held_file(self):
        register=self.data/'refinery.json';mining.save(mining.empty(),register)
        with held(register),self.assertRaisesRegex(ValueError,'in use'):mining.load(register)
        layouts=self.data/'mfd.json';mfd_layouts.save({},layouts)
        with held(layouts):reply,changed=mfd_layouts.request('save MFD layout left radar',ship='AEGS_Gladius',path=layouts)
        self.assertIn('in use',reply)
        self.assertIsNone(changed)

    def test_reputation_merges_once_the_file_is_free(self):
        path=self.data/'reputation.json'
        first=Reputation(path);first.state('Hurston Security','member')
        before=path.read_bytes()
        with held(path):
            second=Reputation(path);second.state('Crusader Security','rookie')
        self.assertEqual(path.read_bytes(),before)
        second.save()
        self.assertEqual({e['org'] for e in Reputation(path).entries.values()},{'Hurston Security','Crusader Security'})

    def test_reminders_merge_once_the_file_is_free(self):
        path=self.data/'reminders.json'
        first=ReminderBook(path);first.add(3600,'refinery');before=path.read_bytes()
        with held(path):
            second=ReminderBook(path).load()
            second.add(7200,'claim')
        self.assertEqual(path.read_bytes(),before)
        second.save()
        saved=ReminderBook(path).load().items
        self.assertEqual({r.text for r in saved},{'refinery','claim'})
        self.assertEqual(len({r.id for r in saved}),2)

    def test_tool_fits_keep_other_ships(self):
        path=self.data/'tool_fits.json';fit={'turret':{'item':'Arbor MH1','modules':[]}}
        Fits(path).set('MISC_Prospector',fit)
        with held(path):
            second=Fits(path)
            with self.assertRaises(OSError):second.set('ARGO_Mole',fit)
        second.set('ARGO_Mole',fit)
        self.assertEqual(set(Fits(path).data),{'MISC_Prospector','ARGO_Mole'})

    def test_recorded_voices_list_is_not_replaced_while_held(self):
        folder=pocket_voice.folder(self.data);folder.mkdir(parents=True)
        key='0123456789ab';(folder/(key+'.wav')).write_bytes(b'x')
        pocket_voice._write_index(self.data,{key:'Me'})
        with held(folder/pocket_voice.INDEX):
            self.assertEqual(pocket_voice.listing(self.data),{})
            with self.assertRaisesRegex(ValueError,'in use'):pocket_voice.remove(self.data,key)
        self.assertTrue((folder/(key+'.wav')).is_file())
        self.assertEqual(pocket_voice.listing(self.data),{key:'Me'})

    def test_passphrase_save_that_fails_keeps_the_old_one(self):
        with mock.patch.object(passphrase_store,'protect',lambda data:data[::-1]):
            passphrase_store.save(self.data,'first')
            with mock.patch('os.replace',side_effect=OSError),self.assertRaises(OSError):passphrase_store.save(self.data,'second')
        self.assertEqual(passphrase_store.store_path(self.data).read_bytes(),b'tsrif')
        self.assertEqual(list(self.data.glob('*.partial')),[])


class Backups(unittest.TestCase):
    def test_the_first_backup_is_never_pruned(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            for i in range(starstrings.KEEP_BACKUPS+4):
                (root/f'20261201-{i:06d}').mkdir()
            starstrings._prune(root)
            left=sorted(p.name for p in root.iterdir())
            self.assertEqual(left[0],'20261201-000000')
            self.assertEqual(len(left),starstrings.KEEP_BACKUPS+1)


class OddStatsFile(unittest.TestCase):
    def test_wrong_shapes_do_not_raise(self):
        for factory in (None,'guns',['x'],{'guns':None,'missiles':3}):
            stats_file.armament({'factory':factory},{'weaponry':{}},{})


class PinnedBuild(unittest.TestCase):
    def test_every_requirement_has_one_exact_version(self):
        lines=[l for l in (ROOT/'constraints-windows.txt').read_text(encoding='utf-8').splitlines() if l and not l.startswith('#')]
        self.assertTrue(all(re.fullmatch(r'[a-z0-9_.-]+==[0-9][\w.]*',l) for l in lines))
        pinned={l.split('==')[0] for l in lines}
        wanted=set()
        for name in ('requirements.txt','requirements-voice.txt'):
            for line in (ROOT/name).read_text(encoding='utf-8').splitlines():
                found=re.match(r'[A-Za-z0-9][A-Za-z0-9_.-]*(?=[<>=~! ]|$)',line)
                if found:wanted.add(found[0].lower().replace('_','-'))
        self.assertEqual(wanted|{'pyinstaller','pip-audit'},(wanted|{'pyinstaller','pip-audit'})&pinned)

    def test_the_release_build_uses_them(self):
        for name in ('windows.yml','tests.yml'):
            text=(ROOT/'.github/workflows'/name).read_text(encoding='utf-8')
            for line in text.splitlines():
                if 'pip install' in line and 'requirements-voice.txt' in line:self.assertIn('-c constraints-windows.txt',line)


if __name__=='__main__':unittest.main()
