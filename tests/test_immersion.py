"""Nexus stays in-universe (owner request 2026-12-21: 'make it not say "the game"')."""
import unittest

from sc_copilot.immersion import PROMPT, in_universe
from sc_copilot.speech_stream import SentenceStream


class ImmersionTests(unittest.TestCase):
    def test_answers_do_not_mention_the_game(self):
        for text, want in (
                ("Base building isn't in the game yet.", "Base building isn't available yet."),
                ('Check the terminal in game.', 'Check the terminal yourself.'),
                ('Experimental fuel assessment; verify in game.', 'Experimental fuel assessment; verify it yourself.'),
                ('In game it costs 5,200 aUEC.', 'In the verse it costs 5,200 aUEC.'),
                ('The game is not reporting that right now.', "The ship's computer is not reporting that right now."),
                ('Sent to the game.', 'Sent.'),
                ('In-game reading. It is the best fighter in the game.', 'Reading. It is the best fighter in the verse.'),
                ('An in-game reading.', 'A reading.'),
                ("The game's economy moved 5.2 percent.", 'The economy moved 5.2 percent.')):
            self.assertEqual(in_universe(text), want)

    def test_setup_quotes_and_data_stay_literal(self):
        for text in ('Set Game Telemetry Actions to Yes in the game options.', 'Copy the passphrase from the game.', 'Heard "the game room".',
                     '{"note":"in the game"}', 'The mining laser is hot.', '', None):
            self.assertEqual(in_universe(text), text)

    def test_only_the_literal_sentence_is_kept(self):
        self.assertEqual(in_universe('Connect telemetry in the game. Prices in the game vary.'), 'Connect telemetry in the game. Prices in the verse vary.')

    def test_streamed_speech_is_covered(self):
        stream = SentenceStream('high')
        self.assertEqual(stream.feed('Stanton is the richest system in the game. ') + stream.finish(), ['Stanton is the richest system in the verse.'])

    def test_model_is_told(self):
        self.assertIn('never say "the game"', PROMPT)
        self.assertIn('not available yet', PROMPT)
        self.assertIn('Lovely', PROMPT)


if __name__ == '__main__':
    unittest.main()
