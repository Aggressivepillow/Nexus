"""Hikari's accent: American English, Japanese words the Japanese way; words and punctuation stay, warnings keep plain English."""
import importlib.util
import unittest
from types import SimpleNamespace

from sc_copilot import japanese_accent
from sc_copilot.japanese_accent import apply
from sc_copilot.kokoro_g2p import LEXICON
from sc_copilot.kokoro_voice import ACCENTED,VOCAB,VOICES

HAS_NUMPY=importlib.util.find_spec('numpy') is not None
VOICE_DEPS='n/a on this platform: voice dependencies (misaki, numpy) are installed and tested on Windows CI'


class AccentTests(unittest.TestCase):
    def test_english_stays_american(self):
        for word in ('ɹˈIt','lˈIt','θɹˈi','vˈɛɹi','ðə','fjˈuᵊl','kˈæptᵊn','dˈWn'):self.assertEqual(apply(word),word)   # R, L, TH, V and endings
        self.assertEqual(apply('ɡˈO'),'ɡˈoː');self.assertEqual(apply('sˈA'),'sˈeː')                                    # no glide

    def test_japanese_words_are_said_the_japanese_way(self):
        for word,said in (('arigatou','aɾiɡˈatoː'),('sakura','sakˈɯɾa'),('sugoi','sɯɡˈoi'),('daijoubu','daiʤˈoːbɯ'),('Hikari','hikˈaɾi')):
            self.assertEqual(apply(LEXICON[word]),said,word)

    def test_words_spaces_and_punctuation_stay(self):
        text='ʃˈildz ɑɹ ˈʌp, kˈæptᵊn! fˈɔɹTi tˈu pəɹsˈɛnt… “ɹˈɛdi”?'
        out=apply(text);marks=' ,!?…“”'
        self.assertEqual([c for c in out if c in marks],[c for c in text if c in marks]);self.assertEqual(len(out.split()),len(text.split()))
        self.assertEqual(apply(''),'')

    def test_every_symbol_is_in_the_kokoro_vocabulary(self):
        made=''.join(map(apply,LEXICON.values()))+''.join([*japanese_accent.SOUNDS.values(),*japanese_accent.ENGLISH.values()])
        self.assertEqual({c for c in made if c not in VOCAB},set())

    def test_accented_voices_exist(self):self.assertTrue(ACCENTED<=set(VOICES))

    @unittest.skipUnless(HAS_NUMPY,VOICE_DEPS)
    def test_only_hikari_has_it_and_never_in_a_warning(self):
        import numpy as np
        from sc_copilot.kokoro_voice import KokoroEngine
        engine=KokoroEngine.__new__(KokoroEngine);engine.np=np;engine.voice='hikari';engine.input='tokens';engine.lean={}
        engine.styles={v:np.zeros((510,1,256),dtype=np.float32) for v in ('hikari','rook')}
        engine.g2p=SimpleNamespace(phonemize=lambda text:'ɡˈO');sent=[]
        engine.session=SimpleNamespace(run=lambda _,feed:(sent.append(feed['tokens'][0].tolist()),[np.ones(4096,dtype=np.float32)])[1])
        ids=lambda text:[0,*(VOCAB[c] for c in text),0]
        for voice,mood,said in (('hikari','calm','ɡˈoː'),('hikari','urgent','ɡˈO'),('hikari','alert','ɡˈO'),('rook','calm','ɡˈO')):
            engine.synth('Right.',voice=voice,mood=mood);self.assertEqual(sent[-1],ids(said),(voice,mood))

    def test_the_second_hikari_has_her_own_manner_but_not_in_warnings(self):
        from sc_copilot.kokoro_voice import MANNERS,BLENDS,mannered
        from sc_copilot.voice_mood import tone
        self.assertTrue(set(MANNERS)<=set(VOICES));parts={part for mix in BLENDS.values() for part,_ in mix}
        self.assertTrue(all(lean in parts for *_,(lean,_) in MANNERS.values()))      # only parts of a blend are loaded
        calm=tone('calm');own=mannered(calm,'hikari_japanese','calm')
        self.assertGreater(own.pitch,calm.pitch);self.assertEqual(own.lean,('jf_alpha',0.5));self.assertEqual(own.pace,calm.pace)
        self.assertEqual(mannered(calm,'hikari','calm'),calm)
        for mood in ('alert','urgent'):self.assertEqual(mannered(tone(mood),'hikari_japanese',mood),tone(mood))
        self.assertEqual(mannered(tone('calm',0),'hikari_japanese','calm',0),tone('calm',0))


if __name__=='__main__':unittest.main()
