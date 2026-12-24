import tempfile
import unittest

from sc_copilot import model_stats
from test_loadout_board import base, gun, part


def item(ident, kind='ship_gun', name=None):
    return {'id': ident, 'kind': 'item', 'type': kind, 'name': name or ident, 'size': 2}


class ModelStatsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        rifle = part('r1', 'Long Rifle', 'WeaponPersonal', 3, mass=5, manufacturer={'name': 'Maker'},
                     personal_weapon={'damage_per_shot': 40, 'rpm': 300, 'capacity': 30, 'modes': [{'damage_per_second': 200}]})
        kb = base(temp.name, {'items_WeaponGun': [gun('g1', 'Small Repeater', 100), gun('g2', 'Big Cannon', 300, mass=20)],
                              'items_WeaponPersonal': [rifle]})
        self.records = model_stats.Records(kb)

    def test_a_thing_is_matched_by_class_name_then_by_name(self):
        self.assertEqual(self.records.match(item('test_g2', name='anything'))['name'], 'Big Cannon')
        self.assertEqual(self.records.match(item('file1', name='small repeater'))['name'], 'Small Repeater')
        self.assertIsNone(self.records.match(item('file2')))
        self.assertIsNone(self.records.match(item('test_g2', 'rifle')))

    def test_figures_come_from_the_record_and_missing_ones_are_said(self):
        rifle = self.records.match(item('test_r1', 'rifle'))
        self.assertEqual(model_stats.short(item('r', 'rifle'), rifle), '200 DPS · 40 a shot · 300 rpm · 30 rounds')
        self.assertIn('Made by Maker', model_stats.lines(item('r', 'rifle'), rifle))
        self.assertEqual(model_stats.strength(rifle), 200)
        self.assertEqual(model_stats.lines(item('x'), None), [model_stats.NO_RECORD])
        self.assertEqual(model_stats.short(item('x'), None), '')

    def test_a_build_is_added_up_against_what_it_came_with(self):
        small, big = self.records.match(item('test_g1')), self.records.match(item('test_g2'))
        lines = {line['name']: line for line in model_stats.totals([('ship_gun', big), ('ship_gun', None)], [('ship_gun', small)])}
        dps = lines['Gun damage per second']
        self.assertEqual((dps['value'], dps['was'], dps['good']), ('300', '100', True))
        self.assertIn('1 of 2', dps['note'])
        self.assertEqual(lines['Shop price of what is fitted']['note'], '2 with no shop reports')
        self.assertEqual(model_stats.totals([], []), [])


if __name__ == '__main__':
    unittest.main()
