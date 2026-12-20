import json
import tempfile
import unittest
from pathlib import Path

from sc_copilot.reputation import FORGET, MAX_ORGS, Reputation


def store(d,day='2026-12-20'):
    return Reputation(Path(d)/'reputation.json',today=lambda:day)


class ReputationTests(unittest.TestCase):
    def test_state_match_complete_and_reload(self):
        with tempfile.TemporaryDirectory() as d:
            r=store(d)
            self.assertTrue(r.state('covalex','junior'))
            self.assertIsNone(r.match('Crusader Security'))
            self.assertEqual(r.match('Covalex Shipping')['rank'],'junior')
            self.assertEqual(r.completed('Covalex Shipping')['done'],1)
            again=store(d,'2026-12-21')
            self.assertEqual(again.match('covalex')['done'],1)
            self.assertEqual(again.match('covalex')['since'],'2026-12-20')
            # Saying the rank again starts the count again.
            again.state('Covalex','member')
            self.assertEqual((again.match('covalex')['rank'],again.match('covalex')['done']),('member',0))
            self.assertIn('unverified',again.summary());self.assertIn('member with Covalex',again.summary())

    def test_private_mode_keeps_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            r=store(d);r.private=True
            self.assertFalse(r.state('covalex','junior'))
            self.assertFalse((Path(d)/'reputation.json').exists())
            r.private=False;r.state('covalex','junior');r.private=True
            self.assertIsNone(r.completed('Covalex'))
            self.assertEqual(store(d).match('covalex')['done'],0)

    def test_forget_and_phrases(self):
        with tempfile.TemporaryDirectory() as d:
            r=store(d);r.state('covalex','junior')
            self.assertTrue(r.forget())
            self.assertFalse((Path(d)/'reputation.json').exists())
            self.assertEqual(store(d).entries,{});self.assertEqual(r.summary(),'')
        for text in ('forget my reputation','clear my ranks','delete all my rank notes'):
            self.assertTrue(FORGET.match(text),text)
        self.assertIsNone(FORGET.match('forget this session'))

    def test_bad_files_and_bounds(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'reputation.json'
            for raw in ('not json','[]','{"orgs":"x"}',json.dumps({'orgs':[{'org':'A','rank':'r','since':'yesterday'},{'org':'','rank':'r','since':'2026-01-01'},7]})):
                path.write_text(raw,encoding='utf-8')
                self.assertEqual(store(d).entries,{},raw)
            path.write_bytes(b' '*(70*1024))
            self.assertEqual(store(d).entries,{})
            r=store(d)
            for i in range(MAX_ORGS+5):r.state(f'org {i}','member')
            self.assertEqual(len(r.entries),MAX_ORGS)
            r.state('<script>Evil</script> Corp','rookie')
            self.assertNotIn('<',json.dumps(r.entries))
            self.assertFalse(r.state('','member'));self.assertFalse(r.state('Org',''))


if __name__=='__main__':
    unittest.main()
