import unittest
from sc_copilot.persona_lines import Voice,valid_callsign,friendly,GOODNIGHT,NO_AUDIENCE

class PersonaLinesTests(unittest.TestCase):
    def test_callsign_validation(self):
        for good in ('','Vega','Red Leader',"O'Neil",'Ace-7'):self.assertTrue(valid_callsign(good),good)
        for bad in ('7up','x'*30,'<b>','Vega\n',None):self.assertFalse(valid_callsign(bad),bad)
        self.assertEqual(Voice('balanced','<script>').callsign,'')

    def test_wrap_keeps_text_and_numbers(self):
        voice=Voice('balanced','Vega')
        text='Hydrogen 42 percent. Quantum 87 percent.'
        self.assertEqual(voice.wrap(text),text)   # answers start with the answer: no "Lovely, here it is."
        lines=[voice.wrap(text,'note') for _ in range(6)]
        for line in lines:self.assertTrue(line.endswith(text));self.assertNotIn('chat',line.casefold())
        self.assertEqual(sum('Vega' in line for line in lines),2)   # every third reply, not every one
        self.assertGreater(len(set(lines)),1)

    def test_terse_styles_stay_plain(self):
        voice=Voice('military','Vega')
        self.assertEqual(voice.wrap('Shields at 90 percent.'),'Shields at 90 percent.')
        self.assertEqual(voice.action_sent('v_power_toggle_shields'),'Toggling shield power.')

    def test_locks_are_not_opening_or_closing_doors(self):
        from sc_copilot.personality_packs import PACKS
        for pack in PACKS:
            voice=Voice('casual','',pack)
            self.assertEqual(voice.action_sent('v_lock_all_doors'),'Locking all doors.')
            self.assertEqual(voice.action_sent('v_unlock_all_doors'),'Unlocking all doors.')
            self.assertEqual(voice.action_sent('v_close_all_doors'),'Closing all doors.')
            self.assertEqual(voice.action_sent('v_lights_off'),'Turning off exterior lights.')

    def test_action_lines_never_claim_success(self):
        voice=Voice('casual','')
        line=voice.action_sent('v_power_toggle_shields')
        self.assertTrue(line.startswith('Toggling shield power'))
        self.assertIn('rough day',line)
        self.assertEqual(friendly('v_toggle_landing_system'),'toggle landing system')
        self.assertEqual(Voice('casual','Vega').chain_sent(['v_lights','v_invoke_ping']),'Toggling the lights and pinging the scanner, Vega.')

    def test_goodnight_and_prompt_rule(self):
        self.assertEqual(Voice('veteran','Vega').goodnight('Tonight: 2 contracts taken.'),'Good night, Vega. Tonight: 2 contracts taken.')
        self.assertEqual(Voice('technical','Vega').goodnight(''),'Good night.')
        for phrase in ('good night','goodnight nexus',"alright, it's done, good night",'logging off',"i'm done for tonight"):
            self.assertTrue(GOODNIGHT.match(phrase),phrase)
        self.assertFalse(GOODNIGHT.match('good night vision mode'))
        self.assertIn('never address or mention an audience',Voice('balanced','Vega').prompt_rule())
        self.assertIn('Vega',Voice('balanced','Vega').prompt_rule())
        self.assertIn('stream',NO_AUDIENCE)

if __name__=='__main__':unittest.main()
