import json
import os
import tempfile
import threading
import time
import unittest
from importlib.util import find_spec
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch
from sc_copilot import answer_check as ac,ready_records as rr
from sc_copilot.core import Knowledge
from sc_copilot.ship_catalog import ships
from sc_copilot.ship_facts import named,ship_list
from test_answer_check import DATA


def fill(kb,data):
    with kb.connect() as db:
        db.execute('DELETE FROM records')
        for category,rows in data.items():
            for row in rows:db.execute('INSERT INTO records VALUES (?,?,?,?,?)',(category,row.get('name') or row.get('title'),json.dumps(row),'test',row.get('version','')))


def swap(kb,category,rows):
    """What an update does: the category goes and comes back, with the same number of records."""
    with kb.connect() as db:
        db.execute('DELETE FROM records WHERE category=?',(category,))
        for row in rows:db.execute('INSERT INTO records VALUES (?,?,?,?,?)',(category,row['name'],json.dumps(row),'test',''))


class ReadyRecords(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup);self.addCleanup(rr.drop)
        self.kb=Knowledge(Path(folder.name)/'k.sqlite');fill(self.kb,DATA)

    def speeds(self):return {r['name']:r['speed']['max'] for r in ships(self.kb)}

    def test_every_answer_is_the_same_and_no_shared_record_is_changed(self):
        kb=ac.Quiet(self.kb.path,performance='offline');asks=[q for c in ac.CASES for q in c.asks]
        ask=lambda:[(t.route,t.reply,t.prompt) for t in (ac.trace(kb,q,ac.Listener('x','light',False)) for q in asks)]
        before=ask();self.assertGreater(rr.load(self.kb)[0],30)
        text=lambda:json.dumps({c:[e[3] for e in k[1]] for c,k in rr._shelf.kept.items() if c in DATA})
        kept=text();self.assertEqual(before,ask());self.assertEqual(kept,text())

    def test_questions_use_the_memory(self):
        rr.load(self.kb)
        with patch.object(rr,'_unpack',side_effect=AssertionError('unpacked again')):self.assertEqual(len(ship_list(self.kb)),len(self.speeds()))

    def test_an_update_during_play_is_in_the_next_answer(self):
        rr.load(self.kb);rows=[json.loads(json.dumps(r)) for r in DATA['ships']]
        for speed in (1234,4321):          # same number and size of records each time
            rows[0]['speed']['max']=speed;swap(self.kb,'ships',rows)
            self.assertFalse(rr.current(self.kb));self.assertEqual(self.speeds()[rows[0]['name']],speed)
        with patch.object(rr,'_unpack',wraps=rr._unpack) as unpack:
            rows[0]['speed']['max']=1111;swap(self.kb,'ships',rows);self.speeds();self.assertEqual(unpack.call_count,1)   # only the changed one
        rr.load(self.kb);self.assertTrue(rr.current(self.kb))

    def test_a_new_category_is_noticed(self):
        rr.load(self.kb);swap(self.kb,'items_New',[{'name':'Thing'}])
        with self.kb.connect() as db:self.assertIn('Thing',[e[1] for e in rr.group(db,'items_')])

    def test_an_update_that_is_rolled_back_is_never_kept(self):
        rr.load(self.kb);before=self.speeds()
        with self.assertRaises(RuntimeError):
            with self.kb.connect() as db:
                db.execute("DELETE FROM records WHERE category='ships'")
                self.assertEqual(list(rr.rows(db,'ships')),[]);raise RuntimeError
        self.assertEqual(self.speeds(),before)

    def test_chat_history_does_not_unload_anything(self):
        rr.load(self.kb);self.kb.remember('question','answer');self.assertTrue(rr.current(self.kb))

    def test_another_database_is_never_answered_from_memory(self):
        rr.load(self.kb)
        other=Knowledge(self.kb.path.with_name('other.sqlite'));swap(other,'ships',[{'name':'Only'}])
        self.assertEqual([r['name'] for r in ships(other)],['Only'])

    def test_a_question_does_not_wait_for_the_loading(self):
        rr.load(self.kb);before=self.speeds()
        swap(self.kb,'items_New',[{'name':'Thing'}])
        with rr._shelf.lock:self.assertEqual(self.speeds(),before)

    def test_limits_and_broken_records(self):
        with self.kb.connect() as db:db.execute("INSERT INTO records VALUES ('ships','Broken','{','','')")
        count=len(self.speeds());rr.load(self.kb);self.assertEqual(len(self.speeds()),count)
        rr.drop()
        with patch.object(rr,'MAX_TEXT',10):rr.load(self.kb);self.assertEqual(rr._shelf.text(),0);self.assertEqual(len(self.speeds()),count)

    def test_stopping_and_letting_go(self):
        stop=threading.Event();stop.set();rr.load(self.kb,stop);self.assertEqual(rr._shelf.count(),0)
        rr.load(self.kb);self.assertTrue(rr.drop());self.assertFalse(rr.drop());self.assertTrue(self.speeds())

    def test_when_to_load(self):
        w=rr.Watch()
        self.assertEqual([w.wanted(p,t) for p,t in ((False,0),(None,1),(True,10),(None,20),(False,30),(False,309),(None,400),(False,400),(True,500))],
                         [False,False,True,None,None,None,None,False,True])

    def test_ship_names_are_found_as_before(self):
        names={'Cutlass Black','MISC Prospector','Mole','San\u2019tok.y\u0101i'}
        for ask,want in (('is the CUTLASS black any good?',['Cutlass Black']),("the prospector's cargo",['MISC Prospector']),('how fast is the San\u2019tok.y\u0100i',['San\u2019tok.y\u0101i']),('hello',[])):
            self.assertEqual(named(names,ask),want,ask)


@unittest.skipUnless(find_spec('PySide6'),'PySide6 is not installed')
class Keeper(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication,QFormLayout,QWidget
        self.app=QApplication.instance() or QApplication([])
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup);self.addCleanup(rr.drop)
        self.owner=QWidget();self.owner.kb=Knowledge(Path(folder.name)/'k.sqlite');fill(self.owner.kb,DATA)
        self.warmed=[];self.owner.model=SimpleNamespace(text=lambda:'m:7b');self.owner.warm_model=lambda:self.warmed.append(1)
        self.owner.closing=False;self.saved={};self.owner.remember_choice=self.saved.__setitem__
        self.playing=True;self.owner.live_state=SimpleNamespace(snapshot=lambda:('',{},self.playing))
        from sc_copilot import ready_records_qt as q
        self.q=q;self.keeper=q.MemoryKeeper(self.owner,QFormLayout(self.owner),{'ready_records':True});self.addCleanup(self.settle);self.addCleanup(self.keeper.close)
        for p in (patch.object(q,'available_memory_bytes',lambda:self.free),patch('sc_copilot.awareness.process_status',lambda:'not observed')):p.start();self.addCleanup(p.stop)
        self.free=40*1024**3

    def look(self):
        self.settle();self.keeper.looked=None;self.keeper.tick()      # a look the switch started comes first, or this one would not run
        self.settle();self.keeper.tick();return self.keeper.status.text()

    def settle(self):
        if self.keeper.worker:self.keeper.worker.join(10)

    def test_loads_while_playing_and_lets_go_afterwards(self):
        self.assertIn('Ready: ',self.look());self.assertTrue(rr.current(self.owner.kb))
        self.playing=False;self.assertIn('Ready: ',self.look())
        self.keeper.watch.seen=time.monotonic()-1000
        self.assertEqual(self.look(),self.q.WAITING);self.assertIsNone(rr._shelf)

    def ai(self):
        """A stand-in for Ollama: self.there says what it has loaded. Returns the mock that renews."""
        from sc_copilot import core,model_diagnostics as m
        core._HELD.clear();self.addCleanup(core._HELD.clear);self.keeper.enabled.setChecked(False);self.settle();self.keeper.wake=False;self.keeper.woken=None;self.warmed.clear()
        self.playing=False;self.there=[];load=Mock();keep=m.keep_loaded
        def running():
            if self.there is None:raise OSError('off')
            return {'models':[{'name':n} for n in self.there]}
        for p in (patch.object(m,'residency',running),patch.object(self.q,'keep_loaded',lambda a,b:keep(a,b,load=load))):p.start();self.addCleanup(p.stop)
        self.forget=core._HELD.clear;self.hold=lambda seconds:core._HELD.__setitem__('m:7b',(8192,None,time.monotonic()+seconds))
        return load

    def later(self):self.keeper.woken-=self.q.AGAIN

    def test_the_ai_stays_loaded_without_the_game(self):
        load=self.ai()
        self.look();self.look();self.assertEqual(self.warmed,[1])              # loaded, and not asked again every half minute
        self.there=['m:7b'];self.hold(1800);self.later();self.look();load.assert_not_called();self.assertEqual(self.warmed,[1])
        self.hold(100);self.look();self.assertEqual(load.call_count,1);self.assertEqual(self.warmed,[1])      # renewed before it runs out

    def test_the_ai_comes_back_whatever_unloaded_it(self):
        self.ai();self.hold(1800);self.look();self.assertEqual(self.warmed,[1])      # Nexus thought it was there, Ollama says it is gone
        self.there=['m:7b'];self.forget();self.later()
        self.look();self.assertEqual(self.warmed,[1,1])                              # there, but about to go

    def test_the_ai_is_left_alone(self):
        from sc_copilot.intelligence import preferences
        self.ai();self.there=None;self.look();self.assertEqual(self.warmed,[])       # Ollama is off
        self.there=[];self.owner.worker=object();self.look();self.assertEqual(self.warmed,[]);self.owner.worker=None
        self.keeper.unloaded='m:7b';self.look();self.assertEqual(self.warmed,[])     # unloaded by hand
        self.there=['m:7b'];self.hold(1800);self.look();self.assertEqual(self.keeper.unloaded,'')      # used again
        self.there=[];preferences(self.owner.kb,'ai_gpu','shared');self.look();self.assertEqual(self.warmed,[])

    def test_switch_and_little_memory(self):
        self.free=1024**3;self.assertEqual(self.look(),self.q.SHORT);self.assertIsNone(rr._shelf)
        self.free=5*1024**3;self.assertEqual(self.look(),self.q.SHORT)
        self.free=None;self.assertIn('Ready: ',self.look())
        self.free=5*1024**3;self.assertIn('Ready: ',self.look())
        self.free=2*1024**3;self.assertEqual(self.look(),self.q.SHORT);self.assertIsNone(rr._shelf)
        self.free=None;self.look()
        self.keeper.enabled.setChecked(False);self.assertEqual(self.look(),self.q.OFF);self.assertIsNone(rr._shelf);self.assertIs(self.saved['ready_records'],False)


if __name__=='__main__':unittest.main()
