import tempfile,unittest
from sc_copilot.official_telemetry import Action
from sc_copilot.conversation import handle,kind,parts,clarify_question
from sc_copilot.session_memory import SessionMemory
from sc_copilot.persona_lines import Voice
from sc_copilot.clarify import vocabulary
from test_fact_check import kb_with_ships

NAMES='''v_toggle_landing_system v_deploy_landing_system v_retract_landing_system v_power_on v_power_off v_lights
v_invoke_ping v_power_toggle_shields v_toggle_scm_mode v_self_destruct'''.split()
CATALOG=tuple(Action(n,'c',False) for n in NAMES)
WORDS=vocabulary(['Checkmate','Rustville','Railen'])

class ConversationTests(unittest.TestCase):
    def test_multi_part_commands(self):
        m=SessionMemory()
        self.assertEqual(parts('switch to scm mode and put all the power into shields'),['switch to scm mode','put all the power into shields'])
        self.assertIsNone(parts('turn on the lights'))
        self.assertIsNone(parts('what is scm mode and why'))
        self.assertEqual(parts('lights on, ping, gear down and lights off'),'too_many')
        result=handle(m,'Nexus, switch to SCM mode and put all the power into shields',catalog=CATALOG)
        self.assertEqual(result[0],'actions');self.assertEqual([a.name for a in result[1]],['v_toggle_scm_mode','v_power_toggle_shields'])
        result=handle(m,'turn on the lights and open the frobnicator',catalog=CATALOG)
        self.assertEqual(result[0],'reply');self.assertIn('Nothing sent',result[1])
        self.assertIn('more than 3',handle(m,'lights on, ping, gear down and lights off',catalog=CATALOG)[1])
        self.assertIsNone(handle(m,'switch to scm mode and put all the power into shields'))   # no game list: not handled here
        self.assertEqual(kind(m,'switch to scm mode and ping',CATALOG),'multi')

    def test_undo_and_what_did_you_do(self):
        m=SessionMemory()
        self.assertIn('nothing to undo',handle(m,'undo that',catalog=CATALOG)[1])
        m.record_action('v_power_off','voice')
        result=handle(m,'Undo that',catalog=CATALOG);self.assertEqual((result[0],result[1].name),('undo','v_power_on'))
        self.assertIn('power off',handle(m,'what did you just do?',catalog=CATALOG)[1])

    def test_notes_and_fleet_confirmation(self):
        m=SessionMemory();voice=Voice('balanced','Vega')
        result=handle(m,"I've got the Railen, it's part of my fleet",voice=voice)
        self.assertIn('Say yes or no',result[1]);self.assertTrue(m.expects())
        self.assertEqual(kind(m,'yes please'),'reply')
        self.assertEqual(handle(m,'yes please'),('fleet','railen'))
        self.assertFalse(m.expects())
        handle(m,"I've got the Railen, it's part of my fleet")
        self.assertIn('scrapped',handle(m,'no')[1])
        self.assertIn('75,600 aUEC',handle(m,'I just bought an ATLS for 75,600')[1])
        self.assertIn('atls',handle(m,'what have I bought')[1])
        self.assertIn('forgotten',handle(m,'forget this session')[1]);self.assertEqual(m.purchases,[])

    def test_clarify_then_yes_or_spelling(self):
        m=SessionMemory()
        question=clarify_question(m,'plot a route to rustvile',WORDS)
        self.assertIn('Did you mean Rustville',question);self.assertEqual(m.misheard,1)
        self.assertEqual(handle(m,'yes',words=WORDS),('redo','plot a route to Rustville'))
        clarify_question(m,'plot a route to rustvile',WORDS)
        self.assertEqual(handle(m,'romeo uniform sierra tango',words=WORDS),('redo','plot a route to Rustville'))
        clarify_question(m,'melvet',WORDS)
        self.assertIsNone(handle(m,'yes',words=WORDS))   # nothing to run: the question just lapses
        self.assertIn('Railen',handle(m,'romeo alpha india lima',words=WORDS)[1])

    def test_recap_and_cargo_followup(self):
        m=SessionMemory()
        self.assertEqual(handle(m,'good night'),('recap',''))
        with tempfile.TemporaryDirectory() as folder:
            kb=kb_with_ships(folder)
            self.assertIn('640 SCU',handle(m,'how much cargo does the Railen hold',kb=kb)[1])
            question='How many contracts can I stack at once?'
            self.assertIn('What ship are you hauling in',handle(m,question,kb=kb)[1])
            self.assertEqual(handle(m,'the Railen',kb=kb),('redo',question+" (I'm flying the Railen)"))
            self.assertEqual(m.ship,'Railen')
            self.assertIsNone(handle(m,question,kb=kb))     # ship known now: goes on to the advisors and model
            self.assertIn('640 SCU',handle(m,'how much cargo can my ship hold',kb=kb)[1])

    def test_ordinary_questions_pass_through(self):
        m=SessionMemory()
        for text in ('what is the best mining ship','status report','turn on the lights','','/trade 96 | 5000 | how many cargo','I want to buy a Cutlass, which is best?','I have two contracts, what next?'):
            self.assertIsNone(handle(m,text,catalog=CATALOG),text)

if __name__=='__main__':unittest.main()
