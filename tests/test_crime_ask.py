import tempfile
import time
import unittest
from pathlib import Path

from sc_copilot import crime_ask
from sc_copilot.community_cache import save_quotes
from sc_copilot.copilot_voice import route, wake_command
from sc_copilot.core import Knowledge


class PhraseTests(unittest.TestCase):
    def test_playful_phrases_are_heard_typed_or_spoken(self):
        for said in ('I would like to perform crime.', 'how about we turn evil', "Let's do some crimes!", 'Crime time',
                     'Nexus, activate villain mode', "I'm feeling criminal today", 'let’s turn to the dark side',
                     'time to break the law', "let's smuggle something", "I'm entering my villain arc", 'ok I want to be a criminal'):
            with self.subTest(said=said):
                self.assertTrue(crime_ask.parse(said))
                self.assertEqual(route(said), ('crime', None))
                self.assertEqual(wake_command(said), 'shortcut')

    def test_ordinary_talk_about_crime_is_left_alone(self):
        for said in ('what is a crimestat', 'how do I clear my crime stat', 'turn the engines off', 'he turned evil in that movie',
                     'are smuggling runs illegal', 'crime', 'best illegal trade run from Area18 with 96 SCU', ''):
            with self.subTest(said=said):
                self.assertIsNone(crime_ask.parse(said))


class ReplyTests(unittest.TestCase):
    def test_only_runs_with_illegal_goods_and_only_illegal_contracts(self):
        now = time.time()
        with tempfile.TemporaryDirectory() as tmp:
            kb = Knowledge(Path(tmp) / 'kb.sqlite')
            for name, illegal, sell in (('Gold', False, 500), ('WiDoW', True, 50)):
                rows = [{'commodity_name': name, 'game_version': '4.5', 'date_modified': now - 3600, 'illegal': illegal,
                         'star_system_name': 'Stanton', 'planet_name': 'ArcCorp', **row} for row in (
                            {'terminal_name': 'TDD Area 18', 'price_buy': 10, 'scu_buy': 500, 'city_name': 'Area18'},
                            {'terminal_name': 'Admin Elsewhere', 'price_sell': sell, 'scu_sell': 500})]
                save_quotes(kb, name, rows, now=now - 600)
            live = {'location_names': ('Stanton', 'ArcCorp', 'Area18')}
            text = crime_ask.reply(kb, {**live, 'ship_class': None}, now=now, pick=lambda options: options[0])
            unknown = crime_ask.reply(kb, {}, spoken=True, now=now)
        self.assertTrue(text.startswith('Crime it is.'), text)
        self.assertIn('How much cargo', text)
        self.assertIn('I have no released illegal contracts in my records', text)
        self.assertIn('CrimeStat', text)
        self.assertIn('name the place', unknown)

    def test_illegal_only_keeps_nothing_legal(self):
        from sc_copilot.trade_ask import judge
        legal = (0, -900, 'Gold', 'A', 'B', 96, 900, '', '', None, 0, {}, {})
        shady = (0, -100, 'WiDoW', 'A', 'B', 96, 100, '', '', None, 0, {'illegal': True}, {})
        with tempfile.TemporaryDirectory() as tmp:
            kept, banned, _, _ = judge(Knowledge(Path(tmp) / 'kb.sqlite'), [legal, shady], {}, ['Area18'], illegal='only')
        self.assertEqual(([k[0][2] for k in kept], banned), (['WiDoW'], 0))


class SecretIngredientTests(unittest.TestCase):
    def test_the_secret_ingredient_is_crime(self):
        from sc_copilot.banter import egg
        for said in ("What is the secret ingredient?", "what's the secret ingredient", 'Nexus, what is your secret ingredient?'):
            self.assertEqual(egg(said, sarcasm=2), 'Crime.', said)
        self.assertIsNone(egg('what is the secret ingredient of a med pen'))


if __name__ == '__main__':
    unittest.main()
