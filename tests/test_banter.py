"""Banter: jokes rotate, easter eggs match whole phrases, home requests parse, remarks stay out of danger."""
import unittest

from sc_copilot.banter import JOKE, JOKES, phrase, joke, egg, home_request, remark_due, prompt_rule, valid_home
from sc_copilot.persona_lines import Voice
from sc_copilot.personality_packs import PACKS


class BanterTests(unittest.TestCase):
    def test_joke_requests(self):
        for text in ('Tell me a joke.','tell me another joke','got any jokes? '.replace('got any','do you know any'),'make me laugh','joke','give me a dad joke'):
            self.assertTrue(JOKE.fullmatch(phrase(text)),text)
        for text in ('this is no joke','what is a joke ship'):self.assertFalse(JOKE.fullmatch(phrase(text)),text)
        seen={joke('nexus',i) for i in range(len(JOKES))};self.assertEqual(len(seen),len(JOKES))
        self.assertTrue(joke('wingman',0).startswith('Joke inbound.'))

    def test_eggs(self):
        self.assertIn('spreadsheet',egg('Are you sentient?'))
        self.assertIn('sleep schedule',egg('are you alive',sarcasm=2))
        self.assertEqual(egg('what is the meaning of life',sarcasm=2),egg('what is the meaning of life'))   # no snarky variant
        self.assertIsNone(egg('are you sentient about the fuel'));self.assertIsNone(egg('lower the gear'))
        self.assertIsNotNone(egg('Nexus, do a barrel roll'))

    def test_home(self):
        self.assertEqual(home_request('My home is Area18.'),('set','Area18'))
        self.assertEqual(home_request('set my home location to Port Tressler'),('set','Port Tressler'))
        self.assertEqual(home_request('I live in New Babbage'),('set','New Babbage'))
        self.assertEqual(home_request("where's home?"),('ask',None));self.assertEqual(home_request('take me home'),('go',None))
        self.assertEqual(home_request('forget my home'),('forget',None));self.assertIsNone(home_request('home screen'))
        self.assertTrue(valid_home("Everus Harbor"));self.assertFalse(valid_home('<script>'));self.assertFalse(valid_home('x'*60))

    def test_remarks_and_prompt(self):
        self.assertTrue(remark_due('lots',2,'v_lights'));self.assertFalse(remark_due('off',4,'v_lights'))
        self.assertFalse(remark_due('lots',2,'v_self_destruct'));self.assertFalse(remark_due('some',4,'v_eject'))
        self.assertEqual(prompt_rule('off',2),'');self.assertIn('sarcasm',prompt_rule('some',2))
        self.assertIn('never replaces',prompt_rule('lots',0));self.assertIn('Area18',prompt_rule('off',0,'Area18'))

    def test_voice_adds_remarks_at_the_set_rate(self):
        v=Voice('balanced','','rook','lots')
        lines=[v.action_sent('v_lights') for _ in range(4)]
        self.assertEqual(sum(any(r in l for r in PACKS['rook'].remarks) for l in lines),2)
        self.assertTrue(all(l.startswith('Toggling the lights.') for l in lines))
        quiet=Voice('balanced','','rook','off');self.assertFalse(any(any(r in quiet.action_sent('v_lights') for r in PACKS['rook'].remarks) for _ in range(4)))
        self.assertNotEqual(v.joke(),v.joke())

    def test_every_pack_has_remarks_and_sarcasm_level(self):
        for pack in PACKS.values():
            self.assertTrue(pack.remarks);self.assertIn(pack.sarcasm,(0,1,2))
        self.assertIn('hikari',PACKS);self.assertEqual(PACKS['hikari'].persona,'balanced')


if __name__=='__main__':unittest.main()
