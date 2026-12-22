import unittest
from sc_copilot.reply_polish import for_ears,stock,tidy
from sc_copilot.speech_stream import SentenceStream
from sc_copilot.voice_review import reply_for_speech


class PolishTests(unittest.TestCase):
    def test_stock_sentences(self):
        for text in ('Smooth sailing, Captain.','Enjoy your voyage, Captain.','Fly safe!','Good luck out there.','Safe travels, pilot.','Not bad for a workhorse of the skies.',
                     "Looks like you\u2019re set for hauling heavy freight."):
            with self.subTest(text=text):self.assertTrue(stock(text))
        for text in ('Safe landings need a clear pad.','Fly safe distances from the 600i.','You are set to land at pad 4.','Enjoy your 24 SCU of cargo.','The Vulture is a beast.','Happy to help.'):
            with self.subTest(text=text):self.assertFalse(stock(text))

    def test_facts_stay_and_sign_offs_go(self):
        self.assertEqual(tidy('A Carrack crews 6 to 12 people.\nEnjoy your voyage, Captain. Hire good hands.'),'A Carrack crews 6 to 12 people.\nHire good hands.')
        plain='- Nomad:  24 SCU [1]\n\n- Titan: 8 SCU';self.assertEqual(tidy(plain),plain)   # written replies keep layout and source marks
        self.assertEqual(tidy('Hold B. [1] Then jump [2].',spoken=True),'Hold B. Then jump.')
        self.assertEqual(tidy('Fly safe.'),'Fly safe.')   # never an empty reply

    def test_notes_under_a_reply_are_not_read_aloud(self):
        reply='The Nomad holds 24 SCU.\n\nHeads-up: low fuel.\n\nKnowledge freshness: old.\n\nRetrieved sources:\n[1] x\n\nLeft out to fit the model: 2 more records or notes.'
        self.assertEqual(for_ears(reply),'The Nomad holds 24 SCU.\n\nHeads-up: low fuel.');self.assertEqual(reply_for_speech(reply),for_ears(reply))

    def test_streamed_speech_skips_sign_offs_of_the_model_only(self):
        text='The Nomad holds 24 SCU of cargo. Smooth sailing, Captain. '
        model=SentenceStream(model=True);self.assertEqual(model.feed(text)+model.finish(),['The Nomad holds 24 SCU of cargo.'])
        own=SentenceStream();self.assertEqual(len(own.feed(text)+own.finish()),2)


if __name__=='__main__':unittest.main()
