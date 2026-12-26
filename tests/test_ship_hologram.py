import os
import tempfile
import unittest
from importlib.util import find_spec

from sc_copilot import model_view, ship_hologram
from test_model_view import glb, put


class ShipHologramTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

    def test_only_the_exact_ship_is_used(self):
        put(self.temp.name, 'aegs_gladius')
        put(self.temp.name, 'anvl_arrow', 'item', type='x', size=1)
        listing = model_view.listing(self.temp.name)
        self.assertEqual(ship_hologram.find('AEGS_Gladius', listing)['id'], 'aegs_gladius')
        for other in ('AEGS_Gladius_Valiant', 'AEGS', 'ANVL_Arrow', '', None):
            self.assertIsNone(ship_hologram.find(other, listing))

    def test_fitted_guns_are_put_on_and_pictures_left_out(self):
        move = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 10, 0, 0, 1]
        put(self.temp.name, 'ship', points=[{'name': 'Nose', 'type': 'gun', 'matrix': move, 'fitted': 'gun'}],
            data=glb(texture=b'picture'))
        put(self.temp.name, 'gun', 'item', type='gun', size=1, data=glb((('Gun', 0.0),)))
        listing = model_view.listing(self.temp.name)
        model = ship_hologram.build(self.temp.name, ship_hologram.find('ship', listing), listing)
        self.assertEqual(model['high'][0], 11)
        self.assertEqual(model['images'], {})
        self.assertFalse(any(d['textures'] for d in model['draws']))

    def test_the_ring_starts_at_the_nose_and_goes_round_to_the_right(self):
        nose, = ship_hologram.arc_points((0, 1, 0), 2, 0, 0)[:1]
        right = ship_hologram.arc_points((0, 1, 0), 2, 90, 0)[0]
        self.assertEqual([round(v, 6) for v in nose], [0, 1, -2])
        self.assertEqual([round(v, 6) for v in right], [2, 1, 0])
        self.assertEqual([first + width / 2 for first, width in ship_hologram.SPANS[4]], [0, 180, 270, 90])
        self.assertEqual(ship_hologram.ring({'low': (-4, 0, -1), 'high': (4, 2, 1)}), ((0, 1, 0), 4 * 1.08))

    def test_loader_reads_once_and_drops_a_ship_you_have_left(self):
        put(self.temp.name, 'one')
        work = []
        loader = ship_hologram.Loader(self.temp.name, start=work.append)
        self.assertIsNone(loader.get('one'))
        self.assertIsNone(loader.get('one'))
        self.assertEqual(len(work), 1)
        work[0]()
        self.assertEqual(loader.get('one')['triangles'], 4)
        self.assertIsNone(loader.get('two'))
        work[0]()                                   # the first ship's read, finishing late
        self.assertIsNone(loader.get('two'))
        work[1]()
        self.assertIsNone(loader.get('two'))
        self.assertIsNone(loader.get(None))

    def test_a_damaged_model_gives_none(self):
        put(self.temp.name, 'bad', data=b'not a model')
        loader = ship_hologram.Loader(self.temp.name, start=lambda work: work())
        self.assertIsNone(loader.get('bad'))


@unittest.skipUnless(find_spec('PySide6'), 'PySide6 is not installed')
class ShipHologramDisplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def draw(self, hologram):
        from sc_copilot.live_telemetry import LiveState
        from sc_copilot.live_displays_qt import ShipView
        state = LiveState()
        values = {'ship_class': 'AEGS_Gladius', 'heading_raw': 10.0, 'speed_raw': 100.0, 'hull_pct': 40.0, 'shield_front_pct': 80.0,
                  'shield_back_pct': 20.0, 'shield_left_pct': 100.0, 'shield_right_pct': 0.0}
        state.update(values, 100.0, events=())
        view = ShipView(hologram=hologram)
        view.resize(900, 560)
        view.set_view(state.live_view(100.0), 100.0)
        self.assertFalse(view.grab().isNull())
        return view

    def hologram(self, renderer):
        from sc_copilot.ship_hologram_qt import Hologram
        model = model_view.parse(glb())
        hologram = Hologram('.', loader=type('Ready', (), {'get': lambda self, ship: model})())
        hologram.renderer = renderer
        return hologram

    def test_a_converted_ship_is_drawn_from_behind_and_not_again_while_still(self):
        from PySide6.QtGui import QImage, QMatrix4x4
        drawn = []

        class Fake:
            lens = QMatrix4x4()

            def show(self, model):
                pass

            def draw(self, width, height, yaw, pitch, *rest, **more):
                drawn.append((yaw, pitch, more['holo']))
                return QImage(width, height, QImage.Format.Format_RGB32)
        view = self.draw(self.hologram(Fake()))
        self.assertFalse(view.grab().isNull())
        self.assertEqual(drawn, [(0.0, 34.0, True)])

    def test_without_3d_drawing_the_flat_outline_stays(self):
        class Broken:
            def show(self, model):
                raise RuntimeError('no drawing surface')
        hologram = self.hologram(Broken())
        self.draw(hologram)
        self.assertTrue(hologram.broken)
        self.assertFalse(hologram.ready('AEGS_Gladius'))


if __name__ == '__main__':
    unittest.main()
