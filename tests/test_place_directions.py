import tempfile
import unittest
import unittest.mock
from pathlib import Path

from sc_copilot import place_ask
from sc_copilot.core import Knowledge


class GettingToAPlanet(unittest.TestCase):
    def test_a_planet_is_not_answered_with_a_shop_named_after_it(self):
        with tempfile.TemporaryDirectory() as folder:
            kb = Knowledge(Path(folder) / 'k.sqlite')
            seen = []
            with unittest.mock.patch.object(place_ask, 'places', return_value=[{'name': 'Hurston'}]), \
                    unittest.mock.patch.object(place_ask, 'shop_reply', side_effect=lambda db, words: seen.append(words) or 'a shop'):
                self.assertIsNone(place_ask.reply(kb, 'how do i get to hurston'))
                self.assertEqual(place_ask.reply(kb, 'how do i get to cubby blast'), 'a shop')
            self.assertEqual(seen, ['cubby blast'])


if __name__ == '__main__':
    unittest.main()
