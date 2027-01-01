"""Personality packs: every pack points at real persona, voice and effect keys, and its lines keep the reply intact."""
import tempfile
import unittest
from pathlib import Path

from sc_copilot.intelligence import PERSONAS
from sc_copilot.kokoro_voice import VOICES, BLENDS, parts, british
from sc_copilot.personality_packs import PACKS, DEFAULT_PACK, chosen, get
from sc_copilot.persona_lines import Voice
from sc_copilot.voice_fx import EFFECTS

STOCK={'af_bella','af_heart','af_nicole','af_sarah','am_fenrir','am_onyx','am_michael','am_puck','bf_alice','bf_emma','bf_isabella',
       'bf_lily','bm_daniel','bm_fable','bm_george','bm_lewis','af_nova','af_river','am_echo','af_sky','jf_alpha','jf_nezumi'}


class PackTests(unittest.TestCase):
    def test_packs_reference_known_settings(self):
        self.assertIn(DEFAULT_PACK,PACKS);self.assertGreaterEqual(len(PACKS),4)
        for key,pack in PACKS.items():
            self.assertEqual(pack.key,key);self.assertIn(pack.persona,PERSONAS);self.assertIn(pack.voice,VOICES);self.assertIn(pack.effect,EFFECTS)
            self.assertLessEqual(len(key),20)
            for kind in ('note','clarify','undo'):self.assertTrue(pack.openers.get(kind),(key,kind))
            self.assertNotIn('status',pack.openers)
        self.assertEqual(len({p.voice for p in PACKS.values()}),len(PACKS))   # each character sounds different

    def test_blends_use_stock_voices_and_sum_to_one(self):
        for voice,mix in BLENDS.items():
            self.assertTrue(all(part in STOCK for part,_ in mix),voice)
            self.assertAlmostEqual(sum(w for _,w in mix),1.0,places=6)
        self.assertEqual(parts('bf_emma'),(('bf_emma',1.0),))
        self.assertTrue(british('nexus_signature'));self.assertTrue(british('bf_emma'));self.assertFalse(british('rook'))

    def test_chosen_pack(self):
        self.assertEqual(chosen({}),DEFAULT_PACK);self.assertEqual(chosen({'pack':'custom'}),'custom');self.assertEqual(chosen({'pack':'wingman'}),'wingman')
        self.assertEqual(chosen({'pack':'../x'}),'custom');self.assertEqual(chosen(None),DEFAULT_PACK);self.assertIsNone(get(''))

    def test_pack_lines_keep_text_and_numbers(self):
        text='Hydrogen fuel 42.5 percent, 3 SCU free.'
        for key in PACKS:
            v=Voice('technical','Vega',key)
            self.assertTrue(v.flavoured)
            for kind in ('status','note','clarify','undo'):self.assertIn(text,v.wrap(text,kind))
            line=v.action_sent('v_shield_raise_level_front')
            self.assertTrue(line.startswith('Boosting front shields'));self.assertNotIn('success',line.lower())
            self.assertIn('Vega',v.goodnight(''))
            self.assertIn('Character:',v.prompt_rule())

    def test_packs_differ(self):
        lines={key:Voice('balanced','',key).wrap('Done.','note') for key in PACKS}
        self.assertGreater(len(set(lines.values())),3)
        self.assertEqual(Voice('balanced','','wingman').wrap('Done.','note'),'Wilco. Done.')
        self.assertEqual(Voice('balanced','','wingman').action_sent('v_ifcs_toggle_vtol'),'Toggling VTOL.')

    def test_no_pack_keeps_old_behaviour(self):
        self.assertEqual(Voice('technical','Vega','').wrap('Done.','status'),'Done.')
        self.assertNotIn('Character:',Voice('balanced','','').prompt_rule())

    def test_preference_validation(self):
        from sc_copilot.core import Knowledge
        from sc_copilot.intelligence import preferences
        with tempfile.TemporaryDirectory() as folder:
            kb=Knowledge(Path(folder)/'kb.sqlite')
            preferences(kb,'pack','ghost');self.assertEqual(preferences(kb)['pack'],'ghost')
            preferences(kb,'pack','custom');self.assertEqual(chosen(preferences(kb)),'custom');self.assertIsNone(get('custom'))
            with self.assertRaises(ValueError):preferences(kb,'pack','nope')


if __name__=='__main__':unittest.main()
