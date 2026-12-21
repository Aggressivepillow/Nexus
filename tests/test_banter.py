"""Banter: jokes rotate, easter eggs match whole phrases, home requests parse, remarks stay out of danger."""
import unittest

from sc_copilot.banter import JOKE, JOKES, EGGS, phrase, joke, jokes_for, egg, egg_key, home_request, remark_due, prompt_rule, valid_home
from sc_copilot.persona_lines import Voice
from sc_copilot.personality_packs import PACKS, all_greetings, pick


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


    def test_pack_eggs_override_and_take_turns(self):
        keys={key for key,*_ in EGGS};self.assertEqual(len(keys),len(EGGS))
        for pack in PACKS.values():
            self.assertTrue(set(pack.eggs)<=keys,pack.key);self.assertGreaterEqual(len(pack.eggs),7,pack.key)
            for key in ('how_are_you','name','origin','secret'):self.assertIn(key,pack.eggs,(pack.key,key))
        hikari=PACKS['hikari']
        self.assertEqual(egg('what is your name',0,hikari),hikari.eggs['name'])
        self.assertEqual(egg('how are you',0,hikari,0),hikari.eggs['how_are_you'][0]);self.assertEqual(egg('how are you',0,hikari,1),hikari.eggs['how_are_you'][1])
        self.assertIn('spreadsheet',egg('are you alive',0,PACKS['wingman']))        # not overridden: shared reply
        self.assertIn('sleep schedule',egg('are you alive',2,PACKS['rook']))
        v=Voice('balanced','','chief','some');first=v.egg('how are you');self.assertNotEqual(first,v.egg('how are you'))
        self.assertIsNone(v.egg('lower the gear'));self.assertEqual(egg_key('Nexus, tell me a secret.'),'secret')

    def test_new_eggs_match_whole_phrases_only(self):
        for text,key in (('How are you doing today?','how_are_you'),("what's your name",'name'),('where are you from','origin'),
                         ("I'm bored",'bored'),('i am scared','scared'),('roast me','roast'),('flip a coin','coin'),('roll a dice','dice'),
                         ('do you dream','dream'),("it's my birthday",'birthday')):
            self.assertEqual(egg_key(text),key,text)
        for text in ('how are you calculating fuel','who are you','hello','what is your name for this ship','introduce yourself'):
            self.assertIsNone(egg_key(text),text)                                   # introductions stay with conversation_intent
        self.assertIn(egg('flip a coin'),('Heads.','Tails.'))
        self.assertIn(egg('roll a die'),{f'You rolled a {n}.' for n in range(1,7)})

    def test_every_pack_has_plenty_of_original_lines(self):
        for pack in PACKS.values():
            self.assertGreaterEqual(len(pack.remarks),8,pack.key);self.assertGreaterEqual(len(all_greetings(pack)),4,pack.key)
            self.assertGreaterEqual(len(pack.jokes),2,pack.key);self.assertGreaterEqual(len(pack.quips),8,pack.key)
            for kind,lines in pack.openers.items():self.assertEqual(len(lines),len(set(lines)),(pack.key,kind));self.assertGreaterEqual(len(lines),5)
            self.assertEqual(jokes_for(pack)[:len(pack.jokes)],pack.jokes)
            lines=[*all_greetings(pack),*pack.jokes,*pack.remarks]+[pick(q,i) for _,q in pack.quips for i in range(3)]+[pick(e,i) for e in pack.eggs.values() for i in range(3)]
            for line in lines:self.assertTrue(line.strip() and len(line)<=160 and not any(c in line for c in '<>{}'),(pack.key,line))
        self.assertTrue(joke('rook',0).endswith(PACKS['rook'].jokes[0]))
        self.assertEqual(len({joke('ghost',i) for i in range(len(jokes_for(PACKS['ghost'])))}),len(jokes_for(PACKS['ghost'])))

    def test_quips_take_turns(self):
        v=Voice('balanced','','nexus','off')
        lines={v.action_sent('v_shield_raise_level_front') for _ in range(4)}
        self.assertEqual(len(lines),2);self.assertTrue(all(l.startswith('Boosting front shields.') for l in lines))
        self.assertEqual(pick('x',3),'x');self.assertEqual(pick(('a','b'),3),'b');self.assertEqual(pick((),0),'')


if __name__=='__main__':unittest.main()
