"""Saved files survive damage, locks and failed writes instead of being replaced by one new entry or by defaults."""
import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from sc_copilot import (game_actions,keybinds,mfd_layouts,mining,org_play,patch_day,pronunciations,safe_store,session_log,
                        settings,starstrings,sticks,sync_settings)
from sc_copilot.reputation import Reputation
from sc_copilot.timed_reminders import ReminderBook,handle

LOCKED=PermissionError(13,'in use')


class Folder(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.root=Path(temp.name)
    def aside(self,name):return sorted(self.root.glob(name+'.damaged-*'))


class SafeStoreTests(Folder):
    def test_new_and_healthy_files_are_simply_replaced(self):
        path=self.root/'sub'/'a.json'
        self.assertIsNone(safe_store.write(path,'{"a":1}'));self.assertIsNone(safe_store.write(path,'{"a":2}'))
        self.assertEqual(json.loads(path.read_text()),{'a':2});self.assertEqual([p.name for p in path.parent.iterdir()],['a.json'])

    def test_damaged_files_are_kept_and_bounded(self):
        path=self.root/'a.json'
        for raw in (b'',b'\0'*40,b'{"a":',b'[1]',b'\xff\xfe'):
            path.write_bytes(raw);kept=safe_store.write(path,'{"a":1}')
            self.assertEqual(kept.read_bytes(),raw);self.assertEqual(path.read_text(),'{"a":1}')
        for n in range(4):path.write_text('bad');safe_store.write(path,'{}')
        self.assertEqual(len(self.aside('a.json')),safe_store.KEEP)

    def test_a_locked_file_is_never_replaced(self):
        path=self.root/'a.json';path.write_text('{"a":1}')
        with patch.object(Path,'open',side_effect=LOCKED),self.assertRaises(PermissionError):safe_store.write(path,'{}')
        self.assertEqual(path.read_text(),'{"a":1}');self.assertEqual(len(list(self.root.iterdir())),1)

    def test_a_failed_swap_leaves_no_temporary_file(self):
        path=self.root/'a.json';path.write_text('{"a":1}')
        with patch.object(safe_store.os,'replace',side_effect=LOCKED),self.assertRaises(PermissionError):safe_store.write(path,'{}')
        self.assertEqual([p.name for p in self.root.iterdir()],['a.json']);self.assertEqual(path.read_text(),'{"a":1}')


class StoreTests(Folder):
    def test_every_store_keeps_its_damaged_file(self):
        def refinery(p):data=mining.load(p);mining.add_job(data,'ARC-L1','2h');mining.save(data,p)
        cases={'log.json':lambda p:session_log.save([],p),'mining.json':refinery,'mfd.json':lambda p:mfd_layouts.save({},p),
               'bind.json':lambda p:game_actions.save_bindings({'lights':'v_lights'},p),'rep.json':lambda p:Reputation(p).state('Foxwell','junior'),
               'rem.json':lambda p:ReminderBook(p).load().add(600,'x'),'settings.json':lambda p:settings.update(p,volume=10)}
        for name,save in cases.items():
            with self.subTest(name):
                (self.root/name).write_bytes(b'{"half":');save(self.root/name)
                self.assertEqual(self.aside(name)[0].read_bytes(),b'{"half":');json.loads((self.root/name).read_text())


class FolderStoreTests(Folder):
    """Stores named by the data folder: (file, a healthy file, change one entry, read it back, what must be there after)."""
    PRESET={'format':1,'wiki':None,'market':{'catalog':True,'names':[],'minutes':30}}

    def cases(self):
        layout=self.root/'layout.xml';layout.write_text('<a/>');d=self.root
        return {'keybinds.json':({'defaults':'old.xml'},lambda:keybinds.set_option(d,'file',layout),lambda:keybinds.load_state(d),{'defaults':'old.xml','file':str(layout)}),
                'sticks.json':({'left_key':'k','left_js':2},lambda:sticks.save_state(d,notify=False),lambda:sticks.load_state(d),{'left_key':'k','left_js':2,'notify':False}),
                'patch_day.json':({'build':'b1'},lambda:patch_day.mark_done(d,'',now=5),lambda:patch_day.load_state(d),{'build':'b1','last_run':5}),
                'starstrings.json':({'installed':{'name':'n'}},lambda:starstrings.set_option(d,'check_on_launch',True),lambda:starstrings.load_state(d),{'installed':{'name':'n'},'check_on_launch':True}),
                'sync-presets.json':(self.PRESET,lambda:sync_settings.save(d/'sync-presets.json',self.PRESET),lambda:sync_settings.load(d/'sync-presets.json'),self.PRESET)}

    def test_a_change_keeps_the_other_entries_and_leaves_no_extra_file(self):
        for name,(old,change,load,want) in self.cases().items():
            with self.subTest(name):
                (self.root/name).write_text(json.dumps(old));change();self.assertEqual(load(),want);self.assertEqual(self.aside(name),[])
        self.assertEqual({p.name for p in self.root.iterdir()},{*self.cases(),'layout.xml'})

    def test_a_damaged_file_is_kept(self):
        for name,(_,change,load,_want) in self.cases().items():
            for raw in (b'{"half":',b'\0'*50,b'['*5000):
                with self.subTest(name,raw=raw[:8]):
                    (self.root/name).write_bytes(raw);change();self.assertEqual(self.aside(name)[-1].read_bytes(),raw);self.assertTrue(load())
                    for p in self.aside(name):p.unlink()

    def test_a_file_in_use_while_reading_is_not_replaced_after_it_is_free_again(self):
        real=Path.open
        for name,(old,change,_,_want) in self.cases().items():
            if name=='sync-presets.json':continue   # replaced as a whole, never read first
            with self.subTest(name):
                path=self.root/name;path.write_text(json.dumps(old));before=path.read_bytes();tries=[]
                def once(p,*a,**k):
                    if p==path and not tries:tries.append(1);raise LOCKED
                    return real(p,*a,**k)
                with patch.object(Path,'open',once),self.assertRaises(PermissionError):change()
                self.assertEqual(path.read_bytes(),before)

    def test_a_failed_swap_keeps_the_old_file(self):
        for name,(old,change,_,_want) in self.cases().items():
            with self.subTest(name):
                (self.root/name).write_text(json.dumps(old))
                with patch.object(safe_store.os,'replace',side_effect=LOCKED),self.assertRaises(PermissionError):change()
                self.assertEqual(json.loads((self.root/name).read_text()),old)
        self.assertFalse([p for p in self.root.iterdir() if p.name.startswith('.')])

    def test_a_busy_patch_day_file_is_not_a_first_sighting(self):
        patch_day.save_state(self.root,{'build':'b1','last_run':5})
        with patch.object(patch_day,'game_build',return_value=('b2',None)):
            with patch.object(patch_day,'read_state',side_effect=LOCKED):self.assertEqual(patch_day.new_build(self.root),'')
            self.assertEqual(patch_day.new_build(self.root),'b2')


class PronunciationTests(Folder):
    def setUp(self):super().setUp();self.path=pronunciations.path(self.root)

    def test_an_ordinary_list_is_replaced_and_a_damaged_one_kept(self):
        pronunciations.save(self.root,'Olisar = OH-lih-sar');pronunciations.save(self.root,'Pyro = PIE-roh')
        self.assertEqual(self.aside(self.path.name),[]);self.assertEqual(list(pronunciations.load(self.root)),['Pyro'])
        self.path.write_text('not a valid line but still the text of the player');pronunciations.save(self.root,'Pyro = PIE-roh')
        self.assertEqual(self.aside(self.path.name),[])   # plain text the editor showed: nothing is hidden from the player
        for raw in (b'\0'*80,'Olisar = OH-lih-sar'.encode('utf-16'),b'#'*(pronunciations.MAX_BYTES+1)):
            self.path.write_bytes(raw);pronunciations.save(self.root,'Pyro = PIE-roh')
            self.assertEqual(self.aside(self.path.name)[-1].read_bytes(),raw);self.assertEqual(list(pronunciations.load(self.root)),['Pyro'])
            for p in self.aside(self.path.name):p.unlink()

    def test_a_list_in_use_is_not_shown_as_the_template(self):
        self.assertEqual(pronunciations.read(self.root),pronunciations.TEMPLATE)
        pronunciations.save(self.root,'Olisar = OH-lih-sar')
        with patch.object(Path,'open',side_effect=LOCKED),self.assertRaises(PermissionError):pronunciations.read(self.root)


class SettingsTests(Folder):
    def setUp(self):
        super().setUp();self.path=self.root/'desktop-settings.json';settings.save(self.path,{**settings.DEFAULTS,'volume':33})

    def test_update_changes_one_setting(self):
        settings.update(self.path,rate=2);saved=settings.load(self.path);self.assertEqual((saved['rate'],saved['volume']),(2,33))
        settings.update(self.root/'new.json',rate=2);self.assertEqual(settings.load(self.root/'new.json')['rate'],2)

    def test_update_does_not_reset_the_rest_when_the_file_is_locked(self):
        before=self.path.read_bytes()
        with patch.object(Path,'open',side_effect=LOCKED):
            self.assertEqual(settings.problem(self.path),'locked')
            with self.assertRaises(PermissionError):settings.update(self.path,rate=2)
        self.assertEqual(self.path.read_bytes(),before)

    def test_problem(self):
        self.assertEqual(settings.problem(self.path),'');self.assertEqual(settings.problem(self.root/'none.json'),'')
        self.path.write_text('{');self.assertEqual(settings.problem(self.path),'damaged')


class ReminderTests(Folder):
    def test_a_failed_save_still_announces_the_reminder(self):
        book=ReminderBook(self.root/'r.json')
        with patch.object(safe_store.os,'replace',side_effect=LOCKED):
            self.assertIn('could not save',handle(book,'remind me in 10 minutes to check the refinery',now=0))
            self.assertEqual(len(book.due(601)),1)

    def test_a_reused_number_does_not_cancel_another_reminder(self):
        book=ReminderBook();book.add(600,'check the refinery',now=0)
        self.assertFalse(book.cancel(1,due=90000));self.assertEqual(len(book.items),1)
        self.assertTrue(book.cancel(1,due=605));self.assertTrue(book.add(600,'x',now=0) and book.cancel(2))

    def test_removing_an_old_operation_keeps_an_unrelated_reminder(self):
        from sc_copilot.core import Knowledge
        kb=Knowledge(self.root/'k.sqlite');now=1_800_000_000
        from datetime import datetime
        at=datetime.fromtimestamp(now+7200).strftime('%Y-%m-%d %H:%M')
        first=ReminderBook()
        with patch.object(org_play,'reminders',lambda:first):org_play.command(kb,'/op-add',['Raid',at,'pilot 1'],now=now)
        self.assertEqual(len(first.items),1)
        later=ReminderBook();later.add(600,'check the refinery',now=now+90000)   # numbers start again after a restart
        with patch.object(org_play,'reminders',lambda:later):org_play.command(kb,'/op-remove',['1'],now=now+90000)
        self.assertEqual(len(later.items),1)
        with patch.object(org_play,'reminders',lambda:first):
            org_play.command(kb,'/op-add',['Raid',at,'pilot 1'],now=now);self.assertEqual(len(first.items),2)
            org_play.command(kb,'/op-remove',['2'],now=now);self.assertEqual(len(first.items),1)


if __name__=='__main__':unittest.main()
