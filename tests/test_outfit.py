import io
import json
import os
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from types import SimpleNamespace

from sc_copilot import outfit
from sc_copilot.core import Knowledge

HOST = 'https://media.starcitizen.tools/thumb/'
PNG = b'\x89PNG\r\n\x1a\n' + b'0' * 20


def thing(name, *, version='4.10.3-LIVE.1', price=None, picture=True, weight='Heavy', carry='8.0 µSCU', mass=7):
    row = {'uuid': name + version, 'name': name, 'version': version, 'mass': mass,
           'description_data': [{'name': 'Item Type', 'value': weight + ' Armor'}, {'name': 'Damage Reduction', 'value': '40%'},
                                {'name': 'Temp. Rating', 'value': '-75 / 105 °C'}, {'name': 'Carrying Capacity', 'value': carry}]}
    if picture:
        row['images'] = [{'thumbnail_url': HOST + name.replace(' ', '_') + '.jpg.webp'}]
    if price:
        row['uex_prices'] = {'purchase': [{'game_version': '4.10', 'price_buy': price, 'terminal_name': 'Armor Shop',
                                           'starmap_location': {'star_system_name': 'Stanton'}}]}
    return row


def base(folder, rows):
    kb = Knowledge(Path(folder) / 'kb.sqlite3')
    with kb.connect() as db:
        for category, row in rows:
            db.execute('INSERT INTO records VALUES (?,?,?,?,?)', (category, row['name'], json.dumps(row), 'test', row['version']))
    return kb


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class Opener:
    def __init__(self, data):
        self.data, self.asked = data, []

    def open(self, request, timeout):
        self.asked.append(request.full_url)
        return Response(self.data)


class OutfitTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = self.temp.name

    def test_newest_record_per_name_keeps_an_older_picture_and_skips_placeholders(self):
        kb = base(self.folder, [('items_Char_Armor_Torso', thing('Core A')),
                                ('items_Char_Armor_Torso', thing('Core A', version='5.0.0-LIVE.2', picture=False)),
                                ('items_Char_Armor_Torso', thing('PLACEHOLDER core'))])
        rows = outfit.pieces(kb, 'Core')
        self.assertEqual([(r['name'], r['version']) for r in rows], [('Core A', '5.0.0-LIVE.2')])
        self.assertEqual(rows[0]['_picture'], HOST + 'Core_A.jpg.webp')
        self.assertEqual(outfit.pieces(kb, 'Helmet'), [])

    def test_search_weight_totals_and_shopping(self):
        rows = [thing('Core A', price=1000), thing('Arms B', weight='Light', carry='2K µSCU', mass=2)]
        self.assertEqual([r['name'] for r in outfit.matching(rows, 'core a')], ['Core A'])
        self.assertEqual([r['name'] for r in outfit.matching(rows, '', 'Light')], ['Arms B'])
        worn = {'Core': rows[0], 'Arms': rows[1]}
        self.assertEqual(outfit.summary(worn), ['Shop price 1,000 aUEC, plus 1 no shop reports selling',
                                                'Carries 2.008K µSCU', 'Weighs 9 kg'])
        stops = outfit.shopping(worn)
        self.assertEqual(stops[0][0], 'Armor Shop (Stanton)')
        self.assertEqual(stops[-1], ('', [('Arms', 'Arms B', None)]))
        self.assertIn('Heavy Armor · takes 40% off damage', outfit.piece_lines(rows[0]))
        self.assertIn('No shop reports selling it', outfit.piece_lines(rows[1]))
        self.assertTrue(outfit.summary({}))

    def test_saved_outfits_round_trip_and_damage(self):
        data = {'now': {'Core': 'Core A'}, 'saved': {'Bunker': {'Core': 'Core A', 'Nose': 'x'}}, 'pictures': False}
        outfit.write(self.folder, data)
        back = outfit.read(self.folder)
        self.assertEqual(back, {'now': {'Core': 'Core A'}, 'saved': {'Bunker': {'Core': 'Core A'}}, 'pictures': False})
        Path(self.folder, outfit.OUTFITS_FILE).write_text('{broken')
        self.assertEqual(outfit.read(self.folder), {'now': {}, 'saved': {}, 'pictures': True})

    def test_pictures_only_from_the_wiki_and_only_real_pictures(self):
        for bad in ('http://media.starcitizen.tools/a.jpg', 'https://example.com/a.jpg', 'https://media.starcitizen.tools@evil.test/a',
                    'https://media.starcitizen.tools:8443/a', 'https://media.starcitizen.tools/a b', None):
            self.assertFalse(outfit.allowed(bad), bad)
        opener = Opener(PNG)
        path = outfit.fetch(self.folder, HOST + 'a.webp', opener)
        self.assertEqual(path.read_bytes(), PNG)
        outfit.fetch(self.folder, HOST + 'a.webp', opener)
        self.assertEqual(len(opener.asked), 1)
        with self.assertRaises(ValueError):
            outfit.fetch(self.folder, 'https://example.com/a.jpg', opener)
        with self.assertRaises(ValueError):
            outfit.fetch(self.folder, HOST + 'b.webp', Opener(b'<html>'))
        outfit.trim(self.folder, limit=0)
        self.assertFalse(path.exists())


@unittest.skipUnless(find_spec('PySide6'), 'PySide6 is not installed')
class OutfitPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.kb = base(self.temp.name, [('items_Char_Armor_Torso', thing('Core A', price=500)),
                                        ('items_Char_Armor_Helmet', thing('Helm B', weight='Light'))])
        self.asked, self.private = [], False

    def page(self):
        from sc_copilot.outfit_qt import OutfitPage
        owner = SimpleNamespace(kb=self.kb, private_conversation=SimpleNamespace(isChecked=lambda: self.private))
        page = OutfitPage(owner, self.temp.name, fetch=lambda folder, url: self.asked.append(url))
        self.addCleanup(page.deleteLater)
        page.refresh()
        return page

    def test_wear_save_reopen_and_delete(self):
        page = self.page()
        self.assertEqual(page.gallery.count(), 1)
        page.wear('Core A')
        self.assertIn('500 aUEC', page.totals.text())
        self.assertIn('Armor Shop', page.buy.text())
        page.saved.setEditText('Bunker')
        page.save_outfit()
        page.strip()
        self.assertEqual(page.worn(), {})
        again = self.page()
        again.open_outfit('Bunker')
        self.assertEqual(list(again.worn()), ['Core'])
        again.saved.setEditText('Bunker')
        again.delete_outfit()
        self.assertEqual(outfit.read(self.temp.name)['saved'], {})

    def test_private_mode_saves_and_fetches_nothing(self):
        self.private = True
        page = self.page()
        page.wear('Core A')
        self.assertFalse(Path(self.temp.name, outfit.OUTFITS_FILE).exists())
        self.assertFalse(page.waiting)
        self.assertEqual(self.asked, [])

    def test_details_never_scroll_sideways(self):
        # Wider fonts (Windows) once made the details wider than their panel.
        page = self.page()
        page.side.setFixedWidth(140)
        page.resize(1000, 600)
        page.show()
        for _ in range(5):
            self.app.processEvents()
        self.assertEqual(page.side.horizontalScrollBar().maximum(), 0)

    def test_wiki_thumbnails_can_be_read(self):
        from PySide6.QtGui import QImageReader
        self.assertIn(b'webp', [bytes(f) for f in QImageReader.supportedImageFormats()])


if __name__ == '__main__':
    unittest.main()
