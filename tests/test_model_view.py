import json
import os
import struct
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path

from sc_copilot import model_view


def glb(parts=(('Body', 0.0), ('Guns', 3.0)), *, stride=None, bad_index=False, uri=False, texture=b''):
    """A made-up model: one square per named part, side by side."""
    blob, views, accessors, meshes, nodes = bytearray(), [], [], [], []

    def add(data, kind, wide, count, **more):
        while len(blob) % 4:
            blob.append(0)
        views.append({'buffer': 0, 'byteOffset': len(blob), 'byteLength': len(data)})
        blob.extend(data)
        accessors.append({'bufferView': len(views) - 1, 'componentType': kind, 'type': wide, 'count': count, **more})
        return len(accessors) - 1

    corners = [(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)]
    position = add(b''.join(struct.pack('<3f', *c) for c in corners), 5126, 'VEC3', 4, min=[-1, -1, 0], max=[1, 1, 0])
    normal = add(struct.pack('<3f', 0, 0, 1) * 4, 5126, 'VEC3', 4)
    uv = add(struct.pack('<8f', 0, 1, 1, 1, 1, 0, 0, 0), 5126, 'VEC2', 4)
    order = add(struct.pack('<6H', 0, 1, 2, 0, 2, 9 if bad_index else 3), 5123, 'SCALAR', 6)
    primitive = {'attributes': {'POSITION': position, 'NORMAL': normal, 'TEXCOORD_0': uv}, 'indices': order, 'material': 0}
    for name, x in parts:
        meshes.append({'primitives': [primitive]})
        nodes.append({'name': name, 'mesh': len(meshes) - 1, 'translation': [x, 0, 0]})
    doc = {'asset': {'version': '2.0'}, 'scene': 0, 'scenes': [{'nodes': [len(nodes)]}], 'meshes': meshes,
           'nodes': nodes + [{'name': 'root', 'children': list(range(len(parts)))}], 'accessors': accessors, 'bufferViews': views,
           'materials': [{'pbrMetallicRoughness': {'baseColorFactor': [1, 0, 0, 1], 'metallicFactor': 0}}]}
    if texture:
        while len(blob) % 4:
            blob.append(0)
        views.append({'buffer': 0, 'byteOffset': len(blob), 'byteLength': len(texture)})
        blob.extend(texture)
        doc['images'] = [{'bufferView': len(views) - 1, 'mimeType': 'image/png'}]
        doc['textures'] = [{'source': 0}]
        doc['materials'][0]['pbrMetallicRoughness'] = {'baseColorTexture': {'index': 0}, 'metallicFactor': 0}
    if uri:
        doc['bufferViews'][0]['buffer'] = 1
    doc['buffers'] = [{'byteLength': len(blob)}]
    head = json.dumps(doc).encode()
    head += b' ' * (-len(head) % 4)
    blob += b'\0' * (-len(blob) % 4)
    return (struct.pack('<4sII', b'glTF', 2, 28 + len(head) + len(blob)) + struct.pack('<II', len(head), 0x4E4F534A) + head
            + struct.pack('<II', len(blob), 0x004E4942) + bytes(blob))


def put(folder, ident, kind='ship', name='Test Ship', data=None, **more):
    models = Path(folder) / model_view.FOLDER
    models.mkdir(exist_ok=True)
    (models / (ident + '.glb')).write_bytes(data or glb())
    (models / (ident + '.json')).write_text(json.dumps({'format': model_view.FORMAT, 'kind': kind, 'name': name, 'version': '5.0.0', **more}))


class ModelFileTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

    def test_lists_ships_then_outfits_and_leaves_broken_notes_out(self):
        self.assertEqual(model_view.listing(self.temp.name), [])
        put(self.temp.name, 'b', 'outfit', 'Armor')
        put(self.temp.name, 'a', 'ship', 'Gladius')
        Path(self.temp.name, 'models', 'bad.json').write_text('{')
        Path(self.temp.name, 'models', 'nomodel.json').write_text(json.dumps({'format': model_view.FORMAT, 'kind': 'ship', 'name': 'x'}))
        self.assertEqual([m['name'] for m in model_view.listing(self.temp.name)], ['Gladius', 'Armor'])

    def test_parts_placement_and_bounds(self):
        model = model_view.parse(glb())
        self.assertEqual(model['parts'], ['Body', 'Guns'])
        self.assertEqual([d['part'] for d in model['draws']], [0, 1])
        self.assertEqual((model['low'], model['high']), ((-1, -1, 0), (4, 1, 0)))
        self.assertEqual(model['triangles'], 4)

    def test_things_fit_by_type_and_size_and_choices_are_kept(self):
        move = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 10, 0, 0, 1]
        put(self.temp.name, 'ship', points=[{'name': 'Nose', 'type': 'ship_gun', 'sizes': [2, 3], 'matrix': move, 'fitted': 'gun3'},
                                            {'name': 'Nose', 'type': 'ship_gun', 'matrix': move}, {'name': 'Bad', 'type': 'x', 'matrix': [1]}])
        for ident, kind, size in (('gun3', 'ship_gun', 3), ('gun5', 'ship_gun', 5), ('rifle', 'rifle', 1)):
            put(self.temp.name, ident, 'item', ident, type=kind, size=size, data=glb((('Gun', 0.0),)))
        found = model_view.listing(self.temp.name)
        ship, items = found[0], {m['id']: m for m in found if m['kind'] == 'item'}
        self.assertEqual([p['name'] for p in ship['points']], ['Nose'])
        self.assertEqual([i for i, m in items.items() if model_view.fits(ship['points'][0], m)], ['gun3'])
        self.assertEqual(model_view.chosen(ship, {}, items), {'Nose': 'gun3'})
        model_view.write_choices(self.temp.name, {'ship': {'Nose': ''}})
        self.assertEqual(model_view.chosen(ship, model_view.read_choices(self.temp.name), items), {'Nose': ''})
        self.assertEqual(model_view.chosen(ship, {'ship': {'Nose': 'gun5'}}, items), {'Nose': ''})

        base, gun = model_view.load(ship['path']), model_view.load(items['gun3']['path'])
        both = model_view.compose(base, [(ship['points'][0], 'gun3', gun)])
        self.assertEqual(both['parts'], ['Body', 'Guns', 'Nose'])
        self.assertEqual(both['high'][0], 11)
        self.assertEqual(both['triangles'], base['triangles'] + gun['triangles'])
        self.assertEqual(model_view.compose(base, [(ship['points'][0], '', None)])['parts'], both['parts'])

    def test_damaged_files_are_refused(self):
        for data in (b'', b'nope' * 10, glb()[:200], glb(bad_index=True), glb(uri=True), glb(parts=())):
            path = Path(self.temp.name, 'x.glb')
            path.write_bytes(data)
            with self.assertRaises(ValueError):
                model_view.load(path)


@unittest.skipUnless(find_spec('PySide6'), 'PySide6 is not installed')
class ModelPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

    def page(self):
        from sc_copilot.model_view_qt import ModelPage
        page = ModelPage(folder=self.temp.name)
        self.addCleanup(page.deleteLater)
        page.resize(900, 600)
        page.refresh()
        return page

    def test_an_empty_folder_says_what_to_do(self):
        page = self.page()
        self.assertIn('add-on', page.view.message)
        self.assertIsNone(page.view.renderer)

    def test_a_model_opens_or_says_why_it_cannot_be_drawn(self):
        # Test machines may have no OpenGL: then the reason is on screen and nothing breaks.
        put(self.temp.name, 'a')
        page = self.page()
        page.view.grab()
        if page.view.renderer is None:
            self.assertTrue(page.view.message)
            return
        self.assertEqual([page.parts.item(i).text() for i in range(page.parts.count())], ['Body', 'Guns'])
        page.parts.item(1).setCheckState(__import__('PySide6.QtCore').QtCore.Qt.CheckState.Unchecked)
        self.assertEqual(page.view.hidden_parts, {1})

    def armed(self):
        put(self.temp.name, 'a', points=[{'name': 'Nose', 'type': 'ship_gun', 'matrix': list(model_view.IDENTITY), 'fitted': None}])
        put(self.temp.name, 'gun', 'item', 'Test gun', type='ship_gun', data=glb((('Gun', 0.0),)))
        page = self.page()
        if page.view.renderer is None:          # no OpenGL here: the sockets are only drawn once a model shows
            self.skipTest('n/a on this platform: no OpenGL')
        return page

    def test_a_socket_lists_what_fits_and_the_pick_is_remembered(self):
        page = self.armed()
        self.assertEqual([page.choices.item(i).text() for i in range(page.choices.count())], ['Empty', 'Test gun'])
        self.assertEqual(page.sockets['Nose'].text(), 'Nose\nEmpty')
        page.pick('Nose', 'gun')
        self.assertEqual(page.sockets['Nose'].text(), 'Nose\nTest gun')
        self.assertEqual(self.page().picks, {'Nose': 'gun'})

    def test_search_and_dropping_on_a_socket(self):
        page = self.armed()
        page.search.setText('nothing like it')
        self.assertEqual([page.choices.item(i).isHidden() for i in range(page.choices.count())], [False, True])
        page.drop_on('Nose', 'no-such-thing')
        self.assertEqual(page.picks, {'Nose': ''})
        page.sockets['Nose'].dropped.emit('gun')
        self.assertEqual(page.picks, {'Nose': 'gun'})
        page.sockets['Nose'].emptied.emit()
        self.assertEqual(page.picks, {'Nose': ''})

    def test_builds_are_saved_loaded_and_deleted(self):
        page = self.armed()
        page.pick('Nose', 'gun')
        page.ask_name = lambda: 'Brawler'
        page.save_build()
        page.pick('Nose', '')
        self.assertEqual(page.build.currentData(), '')
        page.load_build(page.build.findData('Brawler'))
        self.assertEqual(page.picks, {'Nose': 'gun'})
        self.assertEqual(self.page().builds, {'a': {'Brawler': {'Nose': 'gun'}}})
        page.build.setCurrentIndex(page.build.findData('Brawler'))
        page.delete_build()
        self.assertEqual(model_view.read_builds(self.temp.name), {'a': {}})

    def test_the_hologram_can_be_switched_on(self):
        page = self.armed()
        page.holo.setChecked(True)
        page.view.grab()
        self.assertTrue(page.view.holo)
        self.assertEqual(page.view.message, '')

    def test_a_damaged_model_is_named_not_fatal(self):
        put(self.temp.name, 'a', data=b'not a model')
        self.assertIn('glTF', self.page().view.message)


if __name__ == '__main__':
    unittest.main()
