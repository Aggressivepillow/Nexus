import unittest
from sc_copilot.copilot_voice import status_answer,route,topic

LIVE={'ship_class':'Cutlass Black','shield_pct':82.4,'hull_pct':100.0,'hydrogen_fuel_pct':35.0,'quantum_fuel_pct':61.0,
      'location_names':('Stanton','Hurston','Lorville'),'jurisdiction':'Hurston Dynamics','armistice_zone':True,'crime_stat':0,
      'actor_uec_balance':125000,'qt_state':'traveling','qt_destination':'ARC-L1','qt_eta_s':42.0,
      'contract_title':'Deliver cargo','contract_total':3,'contract_done':1,'contract_objective':'Pick up 4 boxes',
      'warning_engine':'WARNING_LIGHT_MINOR_ON'}


class StatusTests(unittest.TestCase):
    def ask(self,text):return status_answer(text,LIVE,True)

    def test_the_strongest_shield_is_not_the_own_shield(self):
        for text in ('give me the strongest size 3 shield there is','tell me the toughest shield'):self.assertIsNone(topic(text),text)
        for text in ('how are my shields','is my strongest shield still up','is my shield strongest at the front'):self.assertEqual(topic(text),'shields',text)

    def test_damage_to_a_wallet_is_about_money(self):
        for text in ('what is the damage to my wallet',"what's the damage to my bank account",'how much damage did that do to our wallet'):self.assertEqual(topic(text),'money',text)
        for text in ('what is the damage to my ship','how bad is my damage','how is my hull'):self.assertEqual(topic(text),'hull',text)

    def test_spoken_answers(self):
        self.assertEqual(self.ask("how's my fuel?"),'Your hydrogen fuel is at 35 percent, and your quantum fuel is at 61 percent.')
        self.assertEqual(self.ask('what is my quantum fuel'),'Your quantum fuel is at 61 percent.')
        self.assertEqual(self.ask('how are my shields'),'Your shields are at 82 percent.')
        self.assertEqual(self.ask('hull status on my ship'),'Hull at 100 percent.')
        self.assertEqual(self.ask('where am I'),'You are at Stanton > Hurston > Lorville.')
        self.assertIn('Balance 125,000 aUEC',self.ask("what's my balance"))
        self.assertIn('No CrimeStat',self.ask('am I wanted'));self.assertIn('armistice zone',self.ask('am I wanted'))
        self.assertIn('ETA 42s',self.ask('how long until we arrive'))
        self.assertIn('Pick up 4 boxes',self.ask("what's my objective"))
        report=self.ask('status report')
        self.assertIn('Cutlass Black',report);self.assertIn('shields 82 percent',report);self.assertIn('Warnings: engine',report)

    def test_general_questions_go_to_the_advisors_or_model(self):
        for text in ('what fuel does a Cutlass use','which shields are best for a Gladius','compare hull of Arrow and Gladius','/ship Gladius','tell me about Lorville'):
            with self.subTest(text=text):self.assertIsNone(self.ask(text))

    def test_no_telemetry(self):
        self.assertIn('no live telemetry',status_answer('how is my fuel',{},False,'telemetry not connected'))
        self.assertIsNone(status_answer('tell me about Lorville',{},False))

    def test_missing_values_and_crimestat(self):
        self.assertEqual(status_answer('how are my shields',{'hull_pct':50.0},True),"This ship isn't reporting any shields.")
        self.assertIn('CrimeStat 2',status_answer('am I wanted',{'crime_stat':2},True))
        self.assertIn('Not in quantum travel',status_answer('what is our eta',{'hull_pct':50.0},True))

    def test_topic_ignores_long_text(self):self.assertIsNone(topic('my fuel '*40))


class RouteTests(unittest.TestCase):
    def test_rumor_and_explore_mode(self):
        self.assertEqual(route('tell me a rumor about Aberdeen'),('ask','/rumor aberdeen'))
        self.assertEqual(route('Nexus, any rumors',LIVE),('ask','/rumor Lorville'))
        self.assertEqual(route('rumor')[0],'reply')
        self.assertEqual(route('rumor mode on'),('ask','/explore-mode on'))
        self.assertEqual(route('turn off explore mode'),('ask','/explore-mode off'))

    def test_briefing_and_recap(self):
        self.assertEqual(route('what should I do next'),('ask','/briefing'))
        self.assertEqual(route('session recap'),('recap',None))
        self.assertEqual(route('what did I earn today'),('recap',None))

    def test_other_text(self):
        for text in ('how do rumors work in star citizen','/rumor x','turn on the lights',''):
            with self.subTest(text=text):self.assertIsNone(route(text))


if __name__=='__main__':unittest.main()


class WakeCommandTests(unittest.TestCase):
    """Words after the wake phrase that go to local co-pilot handlers instead of the strict question filter."""
    def test_advertised_copilot_phrases_are_accepted(self):
        from sc_copilot.copilot_voice import wake_command
        cases={'Status report.':'status','How is my fuel?':'status','Tell me a rumor about Lorville.':'shortcut',
               'Session recap':'shortcut','What should I do next?':'shortcut','Turn on the lights.':'instruction',
               'Toggle landing gear':'instruction','Lower the gear':'instruction','Confirm action':'confirm','cancel action':'confirm',
               'remind me in 20 minutes to check my refinery':'reminder'}
        for text,kind in cases.items():
            with self.subTest(text=text):self.assertEqual(wake_command(text),kind)

    def test_bound_phrase_is_an_action(self):
        from sc_copilot.copilot_voice import wake_command
        from sc_copilot.official_telemetry import Action
        catalog=(Action('v_toggle_landing_system','vehicle',False),)
        self.assertEqual(wake_command('deploy gear',catalog=catalog,bindings={'deploy gear':'v_toggle_landing_system'}),'action')

    def test_chatter_and_bad_input_are_not_commands(self):
        from sc_copilot.copilot_voice import wake_command
        for text in ('I like pizza','hello there','',None,'x'*300,'what fuel does a Cutlass use'):
            with self.subTest(text=text):self.assertIsNone(wake_command(text))

    def test_uncertain_speech_never_confirms_or_changes_reminders(self):
        from sc_copilot.copilot_voice import wake_command
        warn=('low confidence',)
        self.assertEqual(wake_command('status report',warn),'status')
        for text in ('turn on the lights','confirm action','cancel action','clear reminders','remind me in 5 minutes to eat'):
            with self.subTest(text=text):self.assertIsNone(wake_command(text,warn))
