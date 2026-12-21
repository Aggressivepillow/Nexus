import unittest

from sc_copilot.game_input_policy import background_allowed
from sc_copilot.voice_request import folded, wanted


class VoiceRequestTests(unittest.TestCase):
    def test_questions_with_contractions_and_requests(self):
        for text in ("What's the lore on Stanton?", 'whats the lore on stanton', 'What\u2019s a Gladius?', "Who's Chris Roberts?", 'Who are the Banu?',
                     "Isn't Pyro lawless?", 'So, what is Pyro?', 'Tell me about Hurston.', 'Lore on Stanton', 'Explain quantum travel.',
                     "I'd like to know where to sell gold", 'Nexus, best mining spots', 'Hey Nexus what is Pyro'):
            self.assertTrue(wanted(text), text)
            self.assertTrue(background_allowed(text, (), assisted=False), text)

    def test_room_talk_and_commands_do_not_pass(self):
        for text in ('I like pizza', 'yeah that works', 'who cares', "can't believe it", "Don't worry about it", 'nexus', 'what', '', None,
                     'x' * 2001, '/clear', 'what is this; /clear', 'what is a | b', 'open the door'):
            self.assertFalse(wanted(text), text)

    def test_unclear_or_adjusted_speech_is_still_held(self):
        self.assertFalse(background_allowed("What's a Gladius?", ('low token likelihood',), assisted=False))
        self.assertFalse(background_allowed("What's a Gladius?", (), assisted=True))

    def test_name_is_reported(self):
        self.assertEqual(folded('Hey Nexus, what is Pyro?'), ('what is pyro', True))


if __name__ == '__main__':
    unittest.main()
