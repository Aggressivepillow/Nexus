"""GPL-free Kokoro text-to-phoneme step (kokoro_g2p) and the in-house Kokoro runner (kokoro_voice): fake model only."""
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sc_copilot import kokoro_g2p
from sc_copilot.kokoro_g2p import tag_words

VOICE_DEPS='n/a on this platform: voice dependencies (misaki, numpy) are installed and tested on Windows CI'
HAS_NUMPY=importlib.util.find_spec('numpy') is not None
if HAS_NUMPY:
    # Import now, at collection: other tests wrap code in patch.dict('sys.modules'), which drops modules first imported
    # inside it, and numpy's C core cannot be imported twice in one process.
    import numpy  # noqa: F401
HAS_MISAKI=HAS_NUMPY and importlib.util.find_spec('misaki') is not None and importlib.util.find_spec('num2words') is not None


class TaggerTests(unittest.TestCase):
    def tags(self,text,homograph=None):return [(w,t) for w,t,_ in tag_words(text,homograph)]

    def test_punctuation_numbers_and_proper_nouns(self):
        self.assertEqual(self.tags('Set course for Port Olisar, 40 km.'),
                         [('Set','NN'),('course','NN'),('for','IN'),('Port','NNP'),('Olisar','NNP'),(',',','),('40','CD'),('km','NN'),('.','.')])
        self.assertEqual(self.tags('The SCU is full.')[1],('SCU','NNP'))
        self.assertEqual([w for w,_ in self.tags("Xi'an don't")],["Xi'an","don't"])

    def test_hyphen_inside_a_word_is_not_a_pause(self):
        self.assertEqual(self.tags('in-game')[1],('-','HYPH'))
        self.assertEqual(self.tags('ready - go')[1],('-',':'))

    def test_straight_quotes_open_and_close(self):
        self.assertEqual([t for w,t in self.tags('say "hi" now') if w=='"'],['``',"''"])

    def test_homographs_follow_context(self):
        h=lambda w:w in ('use','close')
        self.assertEqual(self.tags('Use it.',h)[0][1],'VB')
        self.assertEqual(self.tags('I will use it.',h)[2][1],'VB')
        self.assertEqual(self.tags('The use of it.',h)[1][1],'NN')
        self.assertEqual(self.tags('Stay close.',h)[1][1],'XX')

    def test_whitespace_is_kept_for_rejoining(self):
        self.assertEqual([s for _,_,s in tag_words('Hi, you.')],['',' ','',''])


@unittest.skipUnless(HAS_MISAKI,VOICE_DEPS)
class PhonemizerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.p=kokoro_g2p.Phonemizer()

    def test_star_citizen_names_use_the_nexus_word_list(self):
        out=self.p.phonemize('Sell Quantanium at Lorville.')
        self.assertIn(kokoro_g2p.LEXICON['Quantanium'],out);self.assertIn(kokoro_g2p.LEXICON['Lorville'],out)

    def test_british_voices_get_british_pronunciation(self):
        uk=kokoro_g2p.Phonemizer(british=True)
        self.assertNotEqual(uk.phonemize('cargo'),self.p.phonemize('cargo'))
        self.assertIn(kokoro_g2p.LEXICON['Lorville'],uk.phonemize('Lorville'))

    def test_unknown_words_are_never_silent(self):
        out=self.p.phonemize('Zxqv Brimbleton waits.')
        self.assertNotIn('❓',out);self.assertGreater(len(out.split()),2)

    def test_unknown_words_are_said_not_spelled_without_the_neural_file(self):
        # Owner report 2026-12-21: "Starmap" and "Invictus" were read out letter by letter.
        p=self.p.phonemize
        self.assertEqual(p('Invictus'),kokoro_g2p.LEXICON['Invictus']);self.assertEqual(p('STARMAP'),p('Starmap'))
        for word in ('Brimbleton','Cargodeck','Hadesian','Checkpointer'):self.assertNotIn(' ',p(word),word)
        self.assertEqual(p('Cargodeck').replace('ˌ','').replace('ˈ',''),(p('cargo')+p('deck')).replace('ˌ','').replace('ˈ',''))
        self.assertIn(' ',p('Zxq'));self.assertGreater(len(p('UEE').replace(' ','')),4)   # acronyms and vowelless codes are still spelled
        from sc_copilot.kokoro_voice import VOCAB
        self.assertEqual({c for w in kokoro_g2p.LEXICON.values() for c in w if c not in VOCAB},set())

    def test_every_symbol_is_in_the_kokoro_vocabulary(self):
        from sc_copilot.kokoro_voice import VOCAB
        out=self.p.phonemize('Hostile Vanguard inbound! Shields at 40%, use the in-game push-to-talk key; "now".')
        self.assertEqual({c for c in out if c not in VOCAB},set())

    def test_misaki_imports_without_spacy(self):
        self.assertTrue(hasattr(self.p.en,'Lexicon'))
        import importlib.metadata
        try:importlib.metadata.distribution('spacy')
        except importlib.metadata.PackageNotFoundError:
            self.assertIn('stub',(sys.modules['spacy'].__doc__ or '').lower());self.assertIsNotNone(importlib.util.find_spec('spacy'))

    def test_neural_fallback_with_fake_weights(self):
        import numpy as np
        h=8;rng=np.random.default_rng(0)
        shapes={'enc_emb':(29,h),'enc_w_ih':(3*h,h),'enc_w_hh':(3*h,h),'enc_b_ih':(3*h,),'enc_b_hh':(3*h,),'dec_emb':(74,h),
                'dec_w_ih':(3*h,h),'dec_w_hh':(3*h,h),'dec_b_ih':(3*h,),'dec_b_hh':(3*h,),'fc_w':(74,h),'fc_b':(74,)}
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'w.npz';np.savez(path,**{k:rng.standard_normal(s).astype(np.float32) for k,s in shapes.items()})
            p=kokoro_g2p.Phonemizer(path)
            self.assertIsNotNone(p.neural)
            out=p.neural.phonemes('brimbleton')
            np.savez(path,enc_emb=np.zeros((1,1)))
            self.assertIsNone(kokoro_g2p.Phonemizer(path).neural)  # wrong file: spell instead of failing
        from sc_copilot.kokoro_voice import VOCAB
        self.assertEqual({c for c in out if c not in VOCAB},set())


@unittest.skipUnless(HAS_NUMPY,VOICE_DEPS)
class RunnerTests(unittest.TestCase):
    def test_tokens_split_after_punctuation_within_the_model_limit(self):
        from sc_copilot.kokoro_voice import tokens_for,MAX_TOKENS,VOCAB
        chunks=tokens_for(('ab, '*300).strip())
        self.assertTrue(all(len(c)<=MAX_TOKENS for c in chunks));self.assertGreater(len(chunks),1)
        self.assertEqual(chunks[0][-1],VOCAB[','])
        self.assertEqual(tokens_for('❓'),[])

    def test_trim_removes_silent_edges(self):
        import numpy as np
        from sc_copilot.kokoro_voice import trim
        tone=np.sin(np.arange(24000)/5).astype(np.float32)
        audio=np.concatenate([np.zeros(12000,np.float32),tone,np.zeros(12000,np.float32)])
        out=trim(audio)
        self.assertLess(len(out),len(audio)-15000);self.assertGreaterEqual(len(out),len(tone))
        self.assertEqual(len(trim(np.zeros(4000,np.float32))),4000)

    def test_synth_feeds_tokens_style_and_speed(self):
        import numpy as np
        from sc_copilot.kokoro_voice import KokoroEngine,VOCAB
        seen={}
        class Session:
            def run(self,_,inputs):seen.update(inputs);return [np.ones((1,4800),np.float32)*0.5]
        engine=KokoroEngine.__new__(KokoroEngine)
        engine.np=np;engine.session=Session();engine.input='tokens';engine.voice='af_heart'
        engine.styles={'af_heart':np.arange(510*256,dtype=np.float32).reshape(510,1,256)}
        engine.g2p=mock.Mock(phonemize=lambda text:'hˈɛlO.')
        audio=engine.synth('hello',speed=1.1)
        ids=[VOCAB[c] for c in 'hˈɛlO.']
        self.assertEqual(seen['tokens'].tolist(),[[0,*ids,0]]);self.assertEqual(seen['tokens'].dtype,np.int64)
        self.assertEqual(seen['style'].shape,(1,256));self.assertEqual(seen['style'][0,0],(len(ids)-1)*256)
        self.assertAlmostEqual(float(seen['speed'][0]),1.1,places=5);self.assertEqual(len(audio),4800)
        with self.assertRaises(ValueError):engine.synth('x',voice='nope')


if __name__=='__main__':unittest.main()
