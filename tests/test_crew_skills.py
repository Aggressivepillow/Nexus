"""What each crew member may do: the switches, how they are kept, and that a skill that is off can't be reached (no game, audio or model)."""
import importlib.util
import sqlite3
import unittest
from dataclasses import replace
from unittest.mock import patch

from sc_copilot import crew_members as crew,crew_skills as skills
from sc_copilot.copilot_voice import route
from sc_copilot.core import answer
from sc_copilot.intelligence import route_question
from sc_copilot.planner_catalog import ENTRIES
from sc_copilot.sprint import TOOLS,model_evidence
import test_crew_members as made

member=made.member


def only(*on):return tuple(k for k in skills.SKILLS if k not in on)


class RuleTests(made.Base):
    def test_everything_is_on_until_switched_off(self):
        m=crew.save(self.kb,member());self.assertEqual(m.off,());self.assertNotIn('skills',m.sheet())
        for sheet in (None,m.sheet()):
            self.assertTrue(all(skills.allowed(sheet,k) for k in skills.SKILLS));self.assertTrue(skills.tool_allowed(sheet,'/never-heard-of'));self.assertEqual(skills.prompt(sheet),'')
            self.assertIsNone(skills.uses(sheet))

    def test_what_is_off_is_kept(self):
        m=crew.save(self.kb,member(off=['trade','nonsense','actions',3]));self.assertEqual(m.off,('actions','trade'));self.assertEqual(crew.load(self.kb)[0].off,('actions','trade'))
        self.assertEqual(m.sheet()['skills'],only('actions','trade'));self.assertEqual(crew.save(self.kb,replace(m,off=())).off,());self.assertEqual(crew.load(self.kb)[0].off,())

    def test_a_crew_saved_by_an_older_version_still_loads_and_can_be_changed(self):
        with self.kb.connect() as db:
            db.execute('CREATE TABLE crew_members (id INTEGER PRIMARY KEY, name TEXT NOT NULL, job TEXT NOT NULL, title TEXT NOT NULL, voice TEXT NOT NULL, '
                       'enabled INTEGER NOT NULL, backstory TEXT NOT NULL, attitude TEXT NOT NULL, manner TEXT NOT NULL)')
            db.execute("INSERT INTO crew_members VALUES (4,'Mira','engineer','','af_heart',1,'You fixed things.','','gruff')")
        old,=crew.load(self.kb);self.assertEqual((old.id,old.name,old.off,old.backstory),(4,'Mira',(),'You fixed things.'))
        crew.save(self.kb,replace(old,off=('trade',)));crew.save(self.kb,member('Dax','gunner'))
        self.assertEqual([(m.id,m.name,m.off) for m in crew.load(self.kb)],[(4,'Mira',('trade',)),(5,'Dax',())])

    def test_every_tool_and_command_has_a_skill(self):
        self.assertEqual([v for v,_,_ in TOOLS.values() if skills.verb_skill(v) not in skills.SKILLS],[])
        self.assertEqual([e.verb for e in ENTRIES if e.verb.startswith('/') and skills.verb_skill(e.verb) is None],[])
        for table in (skills.VERBS,skills.CATEGORIES,skills.ROUTES,skills.TALK,skills.USES,dict(skills.RECORDS)):self.assertLessEqual(set(table.values()),set(skills.SKILLS))
        sheet=member(off=['trade']).sheet();self.assertFalse(skills.tool_allowed(sheet,'/never-heard-of'));self.assertTrue(skills.tool_allowed(sheet,'/reminders'));self.assertNotIn('price',skills.uses(sheet))

    def test_the_refusal_names_somebody_who_can(self):
        mira=replace(member(off=['trade','lore']),id=1);dax=replace(member('Dax','gunner'),id=2);bram=replace(member('Bram','quartermaster'),id=3)
        self.assertEqual(skills.helper('trade',mira,[crew.marlow(),mira,dax,bram]),'Bram');self.assertEqual(skills.helper('lore',mira,[mira,dax]),'Dax')
        self.assertEqual(skills.helper('trade',mira,[crew.marlow(),mira,replace(bram,enabled=False),replace(dax,off=('trade',))]),'')
        self.assertEqual(skills.refusal('trade','Bram'),'Trading isn\'t my department. Ask Bram or your ship computer.');self.assertEqual(skills.refusal('trade'),'Trading isn\'t my department. Ask your ship computer.')


class ModelTests(made.Base):
    class Provider:
        def __init__(self):self.seen=[]
        def chat(self,messages):self.seen.append(messages);return '{"calls":[{"tool":"ship","args":["Gladius"]},{"tool":"practice_plan","args":["mining"]}]}'

    def setUp(self):
        super().setUp()
        with self.kb.connect() as db:
            for category,name,text in (('ships','Gladius','Gladius light fighter quokka'),('commodities_details','Quokka ore','quokka ore sells well'),('comm_links_index','Quokka','quokka legend')):
                db.execute('INSERT INTO records(category,name,body,source,version) VALUES(?,?,?,?,?)',(category,name,text,'test','4.0'))

    def test_commands_and_local_answers(self):
        sheet=member(off=only('ship')).sheet()
        for q in ('/ship Gladius','/profile-set callsign | Ace','/briefing','what should i do right now','show my hangar','best size 3 shield','can I sell a Gladius?'):self.assertIn('Ask your ship computer.',answer(q,self.kb,None,speaker=sheet),q)
        self.assertNotIn('Ask your ship computer.',answer('show my hangar',self.kb,None,speaker=member().sheet()));self.assertIsNotNone(route_question(self.kb,'show my hangar',{}))

    def test_the_model_is_only_offered_what_is_on(self):
        provider=self.Provider();sheet=member(off=only('travel')).sheet()
        found=model_evidence(self.kb,provider,'What now?',return_blocks=True,speaker=sheet);offered=provider.seen[0][0]['content']
        self.assertIn('"practice_plan"',offered);self.assertNotIn('"loadout"',offered);self.assertEqual([f.split('\n')[0] for f in found],['/practice-plan mining'])
        provider=self.Provider();self.assertEqual(model_evidence(self.kb,provider,'What now?',return_blocks=True,speaker=member(off=only('ship')).sheet()),[]);self.assertEqual(provider.seen,[])

    def prompt(self,off,question='Which quokka is safest?'):
        seen=[]
        class Provider:
            def chat(self,messages):seen.extend(messages);return 'Fine.'
        said=answer(question,self.kb,Provider(),'Shields 40 percent',situation='Flying a Gladius',heads_up=('Low hydrogen fuel',),session_notes='The player likes ore.',speaker=member(off=off).sheet())
        return said,'\n'.join(m['content'] for m in seen)

    def test_what_is_off_never_reaches_the_model(self):
        self.kb.remember('Earlier quokka question','Earlier reply')
        _,everything=self.prompt([])
        for words in ('light fighter quokka','ore sells well','quokka legend','Shields 40','Flying a Gladius','likes ore','Earlier quokka'):self.assertIn(words,everything)
        self.assertNotIn('You do not handle',everything)
        said,text=self.prompt(['ship','trade','memory'])
        for words in ('ore sells well','Shields 40','Flying a Gladius','likes ore','Earlier quokka'):self.assertNotIn(words,text)
        for words in ('light fighter quokka','quokka legend','You do not handle: the live state of the ship; trading'):self.assertIn(words,text)
        self.assertNotIn('hydrogen',said);self.assertNotIn('Quokka ore',said)


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'needs PySide6')
class WindowTests(made.WindowBase):
    def setUp(self):super().setUp();self.limit('Dax',*skills.SKILLS)

    def limit(self,name,*off):
        crew.save(self.w.kb,replace(next(m for m in self.w.crew.crew() if m.name==name),off=skills.clean(off)));self.w.crew.reload()

    # Said about each skill, and what must stay the same.
    ASKS={'actions':('turn on the lights','turn on the lights and lower the landing gear','combat power','undo that'),'ship':('how much fuel do I have?','are my shields up?','status report'),
          'trade':('best trade run with 96 SCU','can I sell this Gladius?'),'travel':('where can I refuel?','should I run missions or trade?','give me a briefing'),
          'combat':('how do I win a dogfight?',),'lore':('tell me a rumor about Aberdeen',),'memory':('remember that I like mining','what did I tell you?','session recap','how much did I spend today?','I sold my scrap for 20k')}

    def test_nothing_that_is_off_can_be_asked(self):
        self.catalog('v_toggle_all_landing_lights','v_deploy_landing_system','v_lights')
        for skill,asks in self.ASKS.items():
            for text in asks:
                for name in ('Dax','Gunner'):
                    with patch.object(self.w,'run_job',side_effect=lambda work,done:done(work()) or True):said=self.hear(f'{name}, {text}')
                    self.assertIsNotNone(said,text);self.assertEqual(said[1],'am_puck',text);self.assertIn(skills.SKILLS[skill][2],said[0],text);self.assertIn('Ask Mira',said[0],text)
        self.assertEqual(self.sent,[]);self.assertIsNone(self.w.action_gate.pending);self.assertEqual(self.w.session_memory.lasting.items,[])

    def test_the_others_and_the_ship_computer_keep_everything(self):
        self.catalog('v_lights')
        self.hear('Mira, turn on the lights');self.assertEqual(len(self.sent),1);self.assertNotIn('I don\'t work',self.hear('turn on the lights')[0])
        for start in ('','Mira, '):self.assertNotIn('department',self.hear(start+'best trade run with 96 SCU')[0])

    def test_typed_and_by_command(self):
        w=self.w;w.question.setText('Dax, how much fuel do I have?');w.ask();self.assertIn('I don\'t watch the ship\'s readings.',w.output.toPlainText())
        with patch.object(w,'run_job',side_effect=lambda work,done:done(work()) or True):w.question.setText('Dax, /ship Gladius');w.ask()
        self.assertIn('Ships and gear aren\'t my department.',w.output.toPlainText())

    def test_the_model_cannot_pick_an_action_for_them(self):
        self.catalog('v_lights')
        with patch.object(self.w,'model_action',side_effect=AssertionError('asked')):self.answered('Dax, how do I look cool?')
        with patch('sc_copilot.action_intent.model_pick',return_value=self.w.action_catalog[0]):self.answered('Mira, how do I look cool?')
        self.assertIsNotNone(self.w.action_gate.pending);self.assertEqual(self.sent,[])

    def test_every_lookup_the_model_can_pick_has_a_skill(self):
        from sc_copilot import understand
        self.assertEqual(set(understand.USES),set(skills.USES))

    def test_the_model_only_picks_lookups_they_may_do(self):
        self.limit('Mira','trade');seen=[]
        with patch.object(self.w,'understood',side_effect=lambda text,provider,profile,before,only=None,cloud=None:seen.append(only)):
            self.answered('Mira, how do I look cool?');self.answered('how do I look cool?')
        self.assertEqual(len(seen),2);self.assertNotIn('price',seen[0]);self.assertIn('refuel',seen[0]);self.assertIsNone(seen[1])

    def test_a_pending_action_can_still_be_confirmed_or_cancelled(self):
        self.catalog('v_self_destruct');self.hear('self destruct');self.assertIsNotNone(self.w.action_gate.pending)
        self.hear('Dax, cancel action');self.assertIsNone(self.w.action_gate.pending);self.assertEqual(self.sent,[])

    def test_the_tower_can_be_limited_but_keeps_landing_calls(self):
        self.catalog('v_lights','v_atc_request');self.limit('Marlow','actions');self.w.crew.enabled.setChecked(True)
        self.assertIn('I don\'t work the ship\'s controls.',self.hear('Tower, turn on the lights')[0]);self.assertEqual(self.sent,[])
        self.hear('Tower, requesting landing');self.assertEqual(len(self.sent),1)
        self.assertEqual(self.answered('Tower, how do I land?')[1]['speaker']['skills'],only('actions'))

    def test_small_talk_and_reminders_are_always_fine(self):
        self.assertIn('Dax',self.hear('Dax, who are you?')[0]);self.assertNotIn('Ask ',self.hear('Dax, remind me in 5 minutes to refuel')[0])

    def test_switches(self):
        from sc_copilot.crew_editor_qt import CrewDialog
        w=self.w;d=CrewDialog(w,w);self.addCleanup(d.deleteLater);e=d.editor;e.list.setCurrentRow(1)
        self.assertEqual(e.name.text(),'Mira');self.assertTrue(e.skills_box.isHidden());self.assertIn('everything is on',e.skills_button.text());self.assertFalse(e.changed())
        e.skills_button.click();self.assertFalse(e.skills_box.isHidden());self.assertTrue(all(s.isChecked() for s in e.skills.values()))
        e.skills['trade'].setChecked(False);self.assertTrue(e.changed());self.assertIn('7 of 8',e.skills_button.text());self.assertTrue(e.store())
        self.assertEqual(w.crew.members[0].off,('trade',));self.assertIn('Trading isn\'t my department.',self.hear('Mira, best trade run with 96 SCU')[0])
        e.list.setCurrentRow(2);self.assertFalse(any(s.isChecked() for s in e.skills.values()));e.list.setCurrentRow(0);self.assertTrue(all(s.isChecked() for s in e.skills.values()));self.assertIn('Landing',e.skills_note.text())
        e.skills['lore'].setChecked(False);self.assertTrue(e.store());self.assertEqual(w.crew.marlow().off,('lore',));e.add();self.assertTrue(all(s.isChecked() for s in e.skills.values()))


if __name__=='__main__':unittest.main()
