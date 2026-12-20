"""Sentence streaming for speech: splitting, cleaning and the speech budget."""
import unittest

from sc_copilot.speech_stream import SentenceStream, clean, boundary


class SentenceStreamTests(unittest.TestCase):
    def run_stream(self, text, verbosity='medium', step=3):
        s=SentenceStream(verbosity);out=[]
        for i in range(0,len(text),step):out+=s.feed(text[i:i+step])
        return out,s.finish(),s

    def test_sentences_come_out_as_soon_as_they_end(self):
        s=SentenceStream()
        self.assertEqual(s.feed('The Railen holds 640 SCU. It is a'),['The Railen holds 640 SCU.'])
        self.assertEqual(s.feed(' Gatac hauler.'),[])          # no whitespace after the stop yet
        self.assertEqual(s.feed(' '),['It is a Gatac hauler.'])
        self.assertEqual(s.finish(),[])

    def test_short_opener_is_joined_and_abbreviations_kept(self):
        out,rest,_=self.run_stream('Sure. Dr. Vance says e.g. three jumps. Done')
        self.assertEqual(out,['Sure. Dr. Vance says e.g. three jumps.']);self.assertEqual(rest,['Done'])

    def test_markdown_citations_and_links_are_not_read_aloud(self):
        self.assertEqual(clean('**Fuel** is low [2] see https://x.example/a [unverified reference].'),'Fuel is low see.')
        out,rest,_=self.run_stream('- First item.\n- Second item\n')
        self.assertEqual(out+rest,['First item.','Second item'])

    def test_budget_caps_speech(self):
        text=' '.join(f'Sentence number {i} is here.' for i in range(60))
        out,rest,s=self.run_stream(text,'low')
        spoken=out+rest
        self.assertTrue(s.truncated);self.assertEqual(spoken[-1],'Full response is in the text output.')
        self.assertLessEqual(sum(len(x) for x in spoken[:-1]),400)

    def test_run_on_text_still_starts(self):
        s=SentenceStream()
        out=s.feed('word '*100)
        self.assertEqual(len(out),1);self.assertLessEqual(len(out[0]),360)

    def test_bad_input(self):
        with self.assertRaises(ValueError):SentenceStream('loud')
        s=SentenceStream();self.assertEqual(s.feed(None),[]);self.assertEqual(s.finish(),[]);self.assertEqual(s.finish(),[])
        self.assertIsNone(boundary('no end here'))


if __name__=='__main__':unittest.main()
