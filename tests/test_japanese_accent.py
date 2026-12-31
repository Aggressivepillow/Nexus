"""Hikari's accent: sounds change the Japanese way, words and punctuation stay, warnings keep plain English."""
import importlib.util
import unittest
from types import SimpleNamespace

from sc_copilot import japanese_accent
from sc_copilot.japanese_accent import apply
from sc_copilot.kokoro_voice import ACCENTED,VOCAB,VOICES

HAS_NUMPY=importlib.util.find_spec('numpy') is not None
VOICE_DEPS='n/a on this platform: voice dependencies (misaki, numpy) are installed and tested on Windows CI'


class AccentTests(unittest.TestCase):
    def test_sounds_change_the_japanese_way(self):
        for plain,accented in (('ɹˈIt','ɾˈaito'),('lˈIt','ɾˈaito'),       # right and light sound the same
                               ('θɹˈi','sɾˈi'),('vˈɛɹi','bˈeɾi'),('ðə','za'),('fjˈuᵊl','fjˈɯaɾɯ'),
                               ('kˈɑɹɡO','kˈaːɡoː'),('hˈɪɹO','hˈiɾoː'),('sˈi','ɕˈi')):
            self.assertEqual(apply(plain),accented,plain)

    def test_little_words_and_final_n_get_no_extra_vowel(self):
        self.assertEqual(apply('æt'),'at');self.assertEqual(apply('ænd'),'and');self.assertEqual(apply('dˈWn'),'dˈaɯn')

    def test_words_spaces_and_punctuation_stay(self):
        text='ʃˈildz ɑɹ ˈʌp, kˈæptᵊn! fˈɔɹTi tˈu pəɹsˈɛnt… “ɹˈɛdi”?'
        out=apply(text);marks=' ,!?…“”'
        self.assertEqual([c for c in out if c in marks],[c for c in text if c in marks]);self.assertEqual(len(out.split()),len(text.split()))
        self.assertEqual(apply(''),'')

    def test_every_symbol_is_in_the_kokoro_vocabulary(self):
        made=''.join(new for _,new in japanese_accent.VOWELS)+''.join(new for _,new,_ in japanese_accent.SOFT)+''.join(japanese_accent.ADDED.values())
        made+=''.join(chr(v) if isinstance(v,int) else v for v in japanese_accent.CONSONANTS.values())
        self.assertEqual({c for c in made if c not in VOCAB},set())

    def test_accented_voices_exist(self):self.assertTrue(ACCENTED<=set(VOICES))

    @unittest.skipUnless(HAS_NUMPY,VOICE_DEPS)
    def test_only_hikari_has_it_and_never_in_a_warning(self):
        import numpy as np
        from sc_copilot.kokoro_voice import KokoroEngine
        engine=KokoroEngine.__new__(KokoroEngine);engine.np=np;engine.voice='hikari';engine.input='tokens';engine.lean={}
        engine.styles={v:np.zeros((510,1,256),dtype=np.float32) for v in ('hikari','rook')}
        engine.g2p=SimpleNamespace(phonemize=lambda text:'ɹˈIt');sent=[]
        engine.session=SimpleNamespace(run=lambda _,feed:(sent.append(feed['tokens'][0].tolist()),[np.ones(4096,dtype=np.float32)])[1])
        ids=lambda text:[0,*(VOCAB[c] for c in text),0]
        for voice,mood,said in (('hikari','calm','ɾˈaito'),('hikari','urgent','ɹˈIt'),('hikari','alert','ɹˈIt'),('rook','calm','ɹˈIt')):
            engine.synth('Right.',voice=voice,mood=mood);self.assertEqual(sent[-1],ids(said),(voice,mood))


if __name__=='__main__':unittest.main()
