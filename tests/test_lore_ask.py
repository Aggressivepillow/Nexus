"""Lore questions use the article about the named topic as evidence (play-test 2026-12-21, "the lore on Stanton")."""
import json
import tempfile
import unittest
from pathlib import Path

from sc_copilot.core import Knowledge
from sc_copilot.lore import lookup, picks, subject


def article(ident, title, text):
    return {'id': ident, 'title': title, 'detail': {'id': ident, 'title': title, 'translations': text}}


class LoreAskTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); cls.addClassCleanup(cls.tmp.cleanup)
        path = Path(cls.tmp.name) / 'kb.json'
        path.write_text(json.dumps({'galactapedia_details': [
            article('a', 'Stanton System', 'Sold to four [megacorporations](/x).'), article('b', 'Chris Roberts', 'Stanton Stanton Stanton lore.'),
            article('c', 'Carrack', 'An explorer.')], 'ships': [{'name': 'Carrack'}]}))
        cls.kb = Knowledge(Path(cls.tmp.name) / 'kb.sqlite3'); cls.kb.ingest(path)

    def test_subject(self):
        for text, want in (("What's the lore on Stanton?", ('Stanton', True)), ('lore about the Banu', ('Banu', True)), ('who are the Banu', ('Banu', False)),
                           ('tell me about Vanduul history', ('Vanduul', True)), ('best cargo ship', None), (None, None)):
            self.assertEqual(subject(text), want, text)

    def test_named_article_comes_first(self):
        rows = picks(self.kb, "What's the lore on Stanton?")
        self.assertEqual(rows[0][:3], ('galactapedia_details', 'Stanton System', 'Sold to four megacorporations.'))
        self.assertIsNone(picks(self.kb, 'what is a Carrack'))              # the ship, not its article
        self.assertEqual(picks(self.kb, 'lore on the Carrack')[0][1], 'Carrack')
        self.assertIsNone(picks(self.kb, 'lore on Narnia'))
        self.assertIn('Sold to four', lookup(self.kb, 'Stanton'))


if __name__ == '__main__':
    unittest.main()
