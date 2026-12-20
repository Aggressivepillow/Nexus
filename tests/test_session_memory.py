import unittest
from sc_copilot.official_telemetry import Action
from sc_copilot.session_memory import SessionMemory,price,MAX_ACTIONS,PENDING_TTL

CATALOG=tuple(Action(n,'c',False) for n in ('v_deploy_landing_system','v_retract_landing_system','v_toggle_landing_system',
                                             'v_power_on','v_power_off','v_lights','v_invoke_ping'))

class Clock:
    def __init__(self):self.now=100.0
    def __call__(self):return self.now

class SessionMemoryTests(unittest.TestCase):
    def test_contracts_purchases_rank_ship_goal(self):
        m=SessionMemory()
        kind,reply=m.note("I've taken two missions. Collect waste from Checkmate and deliver it to Rustville on Pyro 1")
        self.assertEqual(kind,'note');self.assertIn('Two contracts',reply);self.assertIn("haven't checked",reply)
        self.assertEqual(m.contracts[0]['count'],2)
        self.assertIn('75,600 aUEC',m.note('I just bought an ATLS for 75,600')[1])
        self.assertEqual(m.purchases[0],{'item':'atls','price':75600})
        self.assertEqual(m.note('I bought a coffee for 2.5k')[0],'note');self.assertEqual(m.purchases[1]['price'],2500)
        self.assertIn("can't see reputation",m.note("I'm a junior with Red Wind Linehaul")[1])
        self.assertEqual(m.ranks,{'red wind linehaul':'junior'})
        m.note("I'm flying the Railen");self.assertEqual(m.ship,'railen')
        m.note('My goal tonight is to rank up to member with Red Wind')
        self.assertEqual(m.goal,'rank up to member with red wind')
        summary=m.summary()
        self.assertTrue(summary.startswith('Player said this session (unverified):'))
        for part in ('railen','2 contracts taken','atls for 75,600 aUEC','junior with red wind linehaul'):self.assertIn(part,summary)
        self.assertIsNone(m.note('I have a question about mining'))
        self.assertIsNone(m.note('turn on the lights'))

    def test_fleet_statement_and_private_mode(self):
        m=SessionMemory()
        self.assertEqual(m.note("No, come on. I've got the Railen, it's part of my fleet"),('fleet','railen'))
        self.assertEqual(m.note('add the Carrack to my hangar'),('fleet','carrack'))
        kind,reply=m.note('I just bought an ATLS for 75,600',private=True)
        self.assertIn('Private mode',reply);self.assertEqual(m.purchases,[])
        self.assertEqual(m.note('add the Carrack to my fleet',private=True)[0],'note')
        m.add_fleet('Railen');m.add_fleet('railen');self.assertEqual(m.fleet,['Railen'])
        m.forget();self.assertEqual(m.summary(),'')

    def test_undo_finds_the_opposite_listed_action(self):
        m=SessionMemory()
        self.assertIsNone(m.undo_target(CATALOG)[0])
        m.record_action('v_deploy_landing_system','voice')
        self.assertEqual(m.undo_target(CATALOG)[0].name,'v_retract_landing_system')
        m.record_action('v_power_off','voice');self.assertEqual(m.undo_target(CATALOG)[0].name,'v_power_on')
        m.record_action('v_toggle_landing_system','voice');self.assertEqual(m.undo_target(CATALOG)[0].name,'v_toggle_landing_system')
        m.record_action('v_invoke_ping','typed')
        action,why=m.undo_target(CATALOG);self.assertIsNone(action);self.assertIn('Nothing sent',why)
        self.assertIn('4 game actions',m.describe_actions())
        for i in range(30):m.record_action(f'v_x{i}','voice')
        self.assertEqual(len(m.actions),MAX_ACTIONS)

    def test_pending_questions_expire(self):
        clock=Clock();m=SessionMemory(clock=clock)
        m.ask('fleet','railen');self.assertTrue(m.expects())
        self.assertEqual(m.take()[:2],('fleet','railen'));self.assertIsNone(m.take())
        m.ask('fleet','railen');clock.now+=PENDING_TTL+1
        self.assertFalse(m.expects());self.assertIsNone(m.take())

    def test_recall_and_recap(self):
        m=SessionMemory()
        self.assertIn("haven't told me",m.recall('what do you remember'))
        self.assertIn("haven't sent",m.recall('what did you just do?'))
        self.assertIsNone(m.recall('what is a Railen'))
        self.assertEqual(m.recap(),'')
        m.record_action('v_lights','voice');m.note("I've taken two contracts");m.note('I bought an ATLS for 75,600');m.misheard=1
        m.add_fleet('Railen')
        self.assertEqual(m.recap(),"Tonight: 1 game action sent, 2 contracts taken, bought atls, added Railen to the fleet and 1 thing I didn't catch.")
        self.assertIn('You told me',m.recall("what's my goal"))

    def test_price(self):
        self.assertEqual(price('75,600'),75600);self.assertEqual(price('75.6k'),75600);self.assertIsNone(price('0'));self.assertIsNone(price(''))

if __name__=='__main__':unittest.main()
