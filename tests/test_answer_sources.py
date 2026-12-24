"""What the model is given for questions about a named ship, a part, how things work, and what is kept away from it."""
import unittest
from test_answer_check import Base,PATCH
from sc_copilot import evidence,field_notes,part_pick,ship_facts,voice_request
from sc_copilot.conversation_intent import introduction
from sc_copilot.copilot_voice import route,status_answer
from sc_copilot.item_value import parse


class ShipFactsTests(Base):
    def test_asked_fact_comes_first(self):
        for question,start in (('how much cargo does a C2 Hercules hold','Cargo 696 SCU'),('how fast is the Gladius','Top speed 1,193 m/s in NAV mode, combat speed 211'),
                               ('what does the Carrack hold','Cargo 456 SCU'),('who makes the Cutlass Black','Made by Drake')):
            rows,_=ship_facts.picks(self.kb,question);self.assertTrue(rows[0][2].startswith(start),(question,rows[0][2][:80]))

    def test_names(self):
        names={'Idris-M','Idris-P','Arrow','Liberator','MISC Freelancer','C2 Hercules Starlifter','Vanduul Scythe','Gladius'}
        for question,found in (('is the Idris flyable',['Idris-M','Idris-P']),('tell me about the Vanduul',[]),('the arrow points left',[]),('is the Arrow any good',['Arrow']),
                               ("what's the Freelancer's crew",['MISC Freelancer']),('Gladius or Arrow',['Gladius','Arrow']),('',[]),(None,[])):
            self.assertEqual(sorted(ship_facts.named(names,question)),sorted(found),question)

    def test_other_questions_are_left_alone(self):
        for question in ('what paint is there for the Gladius','missions for a Gladius','how do I mine',None):self.assertIsNone(ship_facts.picks(self.kb,question),question)


class PartTests(Base):
    def test_parse(self):
        for text,part,size in (('best quantum drive',0,None),("what's the best size 1 shield",1,1),('best size three gun',5,3),('best S2 cooler',3,2)):
            asked=part_pick.parse(text);self.assertEqual((asked['part'],asked['size']),(part,size),text)
        for text in ('best shield against fighters','best rifle','best route','how do shields work','/rank shield','',None):self.assertIsNone(part_pick.parse(text),text)

    def test_reply(self):
        text=part_pick.reply(self.kb,'best size 1 shield');self.assertTrue(text.startswith('Best size 1 shield: Alpha Wall (3,000 HP'),text)
        self.assertIn('Next: Beta Wall',text);self.assertIn('Ranked by shield health only',text)
        self.assertIn('I have no shield with a recorded shield health in size 4',part_pick.reply(self.kb,'best size 4 shield'))
        self.assertIsNone(part_pick.reply(self.kb,'what mining head should I use?'));self.assertIsNone(part_pick.reply(self.kb,'best gun'))


class NoteTests(unittest.TestCase):
    def test_titles(self):
        for question,title in (('how do I land','Taking off and landing'),('what is LTI','Lifetime insurance (LTI)'),('how do I get to Pyro','Jump points and other systems'),
                               ('what systems are there','Jump points and other systems'),('how do I claim my ship','Getting and claiming your ship'),('how do I mine','Mining'),
                               ('what does SCM mean','Flight modes: SCM and NAV'),('how can I earn some money','Making money as a beginner')):
            rows=field_notes.picks(question);self.assertTrue(rows,question);self.assertEqual(rows[0][1],title,question)

    def test_not_for_places_prices_or_rankings(self):
        for question in ('nearest refinery','best mining ship','how much does a Prospector cost','who are the Banu','',None):self.assertEqual(field_notes.picks(question),[],question)

    def test_every_note_has_a_source_and_fits_light_mode(self):
        for title,_,text,source,*_ in field_notes.NOTES:
            self.assertTrue(source.startswith('https://'),title);self.assertLessEqual(len(text),900,title)


class EvidenceTests(unittest.TestCase):
    def names(self,question,*hits):return [h[1] for h in evidence.trim(question,[(c,n,s,'src',PATCH) for c,n,s in hits])]

    def test_unrelated_kinds_are_dropped(self):
        self.assertEqual(self.names('how do I hide from radar',('missions','Radar Trouble','radar'),('items_Paints','Hide Livery','x'),('locations','Clinic','hide')),[])
        self.assertEqual(self.names('what bounty missions pay well',('missions','Bounty A','bounty')),['Bounty A'])

    def test_item_before_its_blueprint_and_editions(self):
        self.assertEqual(self.names('what is the P4-AR',('blueprints_index','P4-AR Rifle','x'),('items_WeaponPersonal','P4-AR "Gold" Rifle','x'),('items_WeaponPersonal','P4-AR Rifle','x')),
                         ['P4-AR Rifle','P4-AR "Gold" Rifle','P4-AR Rifle'])

    def test_ship_record_matched_only_by_a_field_name(self):
        self.assertEqual(self.names('how do shields work',('ships','ATLS','"em_shields": 900')),[])
        self.assertEqual(self.names('how do shields work',('ships','Bulwark','"description": "its shields hold"')),['Bulwark'])


class RoutingTests(unittest.TestCase):
    def test_how_to_questions_are_not_live_status(self):
        for text in ('how do I use quantum travel','how do I clear my crimestat'):
            self.assertIsNone(route(text,None),text);self.assertIsNone(status_answer(text,{},False,'telemetry not connected'),text)

    def test_spoken_fragments(self):
        for text in ('best fighter','good starter ship for cargo','compare the gladius and the arrow',"i'm new, what ship should i buy first"):self.assertTrue(voice_request.wanted(text),text)
        for text in ('best of luck','good ship','best friend ever','good luck'):self.assertFalse(voice_request.wanted(text),text)

    def test_shop_question_is_not_about_the_last_item(self):
        self.assertIsNone(parse('where can I buy armor'));self.assertIsNotNone(parse('where can I buy this armor'))
        self.assertEqual(parse('where can I rent a Cutlass Black')[0],'rent')

    def test_what_are_you(self):self.assertIn('Nexus',introduction('what are you'))


if __name__=='__main__':unittest.main()
