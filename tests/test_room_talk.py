"""Room talk that always-on listening must leave alone (sc_copilot/room_talk.py)."""
import unittest

from sc_copilot.answer_check import CASES, SAYINGS, heard
from sc_copilot.room_talk import aimed_elsewhere


class RoomTalkTests(unittest.TestCase):
    def test_talk_for_somebody_else(self):
        for said in ('what do you want for dinner', "who's bringing the drinks tonight", 'can you pick up the kids at three', "bro I need gas before we go to my mom's", 'that contract at work is killing me',
                     'are you in the Gladius or the Arrow', 'did you claim the ship yet', 'who took the Cutlass out', 'which one of you took my charger', 'is that pirate still behind you', 'I need to go to the doctor tomorrow',
                     "what's your cargo worth man", 'how long until the pizza gets here', 'you want me to grab the cargo or are you getting it', 'are you selling that rifle', 'which rifle did you give Mike', 'did you pay the rent', 'rent is due tomorrow', 'I have to go to the store', 'can you help me with the dishes', 'have you seen my keys',
                     "who's got the insurance card", 'hey are the shields up on your end', 'what should we do with all this junk'):
            with self.subTest(said=said): self.assertTrue(aimed_elsewhere(said))

    def test_questions_for_nexus(self):
        for said in ('can you tell me about Pyro', 'what do you think of the Drake company', 'are you there', 'who are you', 'am I a wanted man', 'how is my fuel', 'do you know where Lorville is', 'can you find me a clinic',
                     'my hull is chewed up, who can patch my ship up', 'I want the fastest quantum drive I can get', 'Nexus, what do you want for dinner', 'Nexus, did you see that', 'where can I sell all this junk', 'who is in my crew', 'where can I rent a ship?', 'how much is it to rent a Prospector', 'where can I rent a Cutlass Black',
                     'how much cargo does a Cyclone truck carry', 'where is the store in Orison', 'can you help me with the cargo', 'have you seen my hull', 'give me a dad joke', 'where are you from', 'can you stop talking', "who's coming to the operation", 'how do I fight a van guard', ''):
            with self.subTest(said=said): self.assertFalse(aimed_elsewhere(said))

    def test_common_questions_are_never_dropped(self):
        for said in [a for c in CASES for a in c.asks] + [s.text for s in SAYINGS]:
            with self.subTest(said=said): self.assertFalse(aimed_elsewhere(said))

    def test_short_questions_are_heard(self):
        for said in ('Gladius vs Arrow', 'smallest ship', 'smallest ship with a bed', 'list all Aegis ships', "list Hurston's moons", 'I have 3 million, which ship should I buy', 'will there be a wipe'):
            with self.subTest(said=said): self.assertTrue(heard(said))


if __name__ == '__main__': unittest.main()
