"""Inner ship ports (turret guns, missile racks, tool arms) read from each ship's own Wiki page."""
import copy
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from sc_copilot import ship_ports, tool_fit
from sc_copilot.core import Knowledge
from sc_copilot.reconciliation import export

IDS = ['00000000-0000-4000-8000-00000000000%d' % i for i in range(1, 9)]


def outer(name, kind='ToolArm'):
    """An outer port as the Wiki's ship list returns it: inner ports are null."""
    return {'name': name, 'type': kind, 'sizes': {'min': 1, 'max': 1}, 'compatible_types': [{'type': kind, 'sub_types': []}],
            'editable': False, 'editable_children': True, 'equipped_item': {'uuid': 'x', 'name': '', 'type': kind}, 'ports': None}


def ship(uid, version='v1', **extra):
    return {'uuid': uid, 'name': 'Ship ' + uid[-1], 'version': version, 'web_url': 'https://example.invalid/' + uid,
            'ports': [outer('arm'), outer('shield', 'Shield')], **extra}


INNER = [{'name': 'head', 'type': 'SalvageHead', 'position': 'left', 'sizes': {'min': 2, 'max': 2}, 'compatible_types': [{'type': 'SalvageHead'}],
          'equipped_item': {'uuid': 'h', 'name': 'Baler Salvage Head', 'type': 'SalvageHead', 'size': 2, 'description': {'en_EN': 'long ' * 500}},
          'ports': [{'name': 'mod1', 'type': 'SalvageModifier', 'compatible_types': [], 'equipped_item': {'name': 'Abrade Scraper Module', 'type': 'SalvageModifier'}, 'ports': None},
                    {'name': 'screen', 'type': 'Display', 'equipped_item': None, 'ports': None}]},
         {'name': 'lamp', 'type': 'Light', 'ports': None}]


class Opener:
    def __init__(self, change=None):
        self.asked, self.change = [], change or {}
    def open(self, request, timeout):
        uid = request.full_url.split('/')[-1].split('?')[0]
        self.asked.append(uid)
        answer = self.change.get(uid, {})
        if isinstance(answer, Exception):
            raise answer
        page = ship(uid); page['ports'][0]['ports'] = copy.deepcopy(INNER)
        page['ports'].append({'name': 'hidden', 'type': 'Misc', 'ports': copy.deepcopy(INNER)})
        page.update(answer)
        return io.BytesIO(json.dumps({'data': page}).encode())


class ShipPortsTests(unittest.TestCase):
    def test_inner_ports_are_trimmed_and_tool_fit_finds_them(self):
        rows = [ship(IDS[0])]
        self.assertEqual(tool_fit.mounts(rows[0]), [])                      # the defect: nothing to read
        line = ship_ports.attach(rows, 'v1', opener=Opener(), pause=0)
        self.assertIn('1 ships read, 0 kept', line); self.assertNotIn('unknown', line)
        head, = rows[0]['ports'][0]['ports']                                # the lamp is dropped
        self.assertNotIn('description', head['equipped_item'])
        self.assertEqual([p['name'] for p in head['ports']], ['mod1'])
        self.assertIsNone(head['ports'][0]['ports'])                        # a real leaf
        self.assertEqual(len(rows[0]['ports']), 2)                          # outer ports stay the list's own
        mount, = tool_fit.mounts(rows[0])
        self.assertEqual((mount.path, mount.kind, mount.size, len(mount.slots)), ('arm/head', 'SalvageHead', 2, 1))

    def test_dropped_inner_ports_stay_unknown_not_empty(self):
        gun = {'name': 'g', 'type': 'WeaponGun', 'ports': [{'name': 'light', 'type': 'Light'}]}
        self.assertNotIn('ports', ship_ports.trim([gun])[0])

    def test_same_version_is_reused_and_new_version_is_read_again(self):
        first = [ship(IDS[0])]
        ship_ports.attach(first, 'v1', opener=Opener(), pause=0)
        opener = Opener(); again = [ship(IDS[0]), ship(IDS[1])]
        line = ship_ports.attach(again, 'v1', first, opener=opener, pause=0)
        self.assertEqual(opener.asked, [IDS[1]]); self.assertIn('1 ships read, 1 kept', line)
        self.assertEqual(again[0], first[0])
        opener = Opener({IDS[0]: {'version': 'v2'}}); ship_ports.attach([ship(IDS[0], 'v2')], 'v2', first, opener=opener, pause=0)
        self.assertEqual(opener.asked, [IDS[0]])

    def test_failed_pages_leave_ports_unknown_and_stop_after_five(self):
        rows = [ship(u) for u in IDS]
        opener = Opener({u: ValueError('fixture') for u in IDS[1:]})
        line = ship_ports.attach(rows, 'v1', opener=opener, pause=0)
        self.assertEqual(len(opener.asked), 1 + ship_ports.GIVE_UP_AFTER)
        self.assertIn('7 unknown', line)
        self.assertIsNone(rows[1]['ports'][0]['ports']); self.assertNotIn(ship_ports.MARK, rows[1])

    def test_wrong_ship_version_or_id_is_refused(self):
        for change in ({'uuid': IDS[1]}, {'version': 'v9'}, {'ports': None}):
            rows = [ship(IDS[0])]
            ship_ports.attach(rows, 'v1', opener=Opener({IDS[0]: change}), pause=0)
            self.assertNotIn(ship_ports.MARK, rows[0])
        opener = Opener(); ship_ports.attach([ship('../missions')], 'v1', opener=opener, pause=0)
        self.assertEqual(opener.asked, [])

    def test_port_count_and_depth_are_bounded(self):
        self.assertEqual(len(ship_ports.trim([{'name': str(i), 'type': 'WeaponGun'} for i in range(5000)])), ship_ports.MAX_PORTS)
        deep = {'name': 'g', 'type': 'WeaponGun'}
        for _ in range(40): deep = {'name': 't', 'type': 'Turret', 'ports': [deep]}
        self.assertLess(json.dumps(ship_ports.trim([deep])).count('"name"'), 12)

    def test_ship_refresh_reads_them_and_a_second_refresh_changes_nothing(self):
        import hashlib
        from sc_copilot.delta import apply_delta
        with tempfile.TemporaryDirectory() as folder:
            kb = Knowledge(Path(folder) / 'kb.sqlite'); path = Path(folder) / 'p.json'; opener = Opener()
            real = ship_ports.attach
            with patch('sc_copilot.wiki_refresh.fetch_category', side_effect=lambda c, v: [ship(IDS[0])]), \
                 patch('sc_copilot.ship_ports.attach', side_effect=lambda *a: real(*a, opener=opener, pause=0)):
                self.assertFalse(ship_ports.unread(kb))
                self.assertIn('1 ships read', export(kb, ['ships'], 'v1', path))
                apply_delta(kb, path, hashlib.sha256(path.read_bytes()).hexdigest())
                self.assertFalse(ship_ports.unread(kb))
                report = export(kb, ['ships'], 'v1', Path(folder) / 'q.json')
            self.assertIn('No differences', report); self.assertEqual(opener.asked, [IDS[0]])

    def test_salvage_list_leaves_out_tractor_beams(self):
        from sc_copilot.gameplay import industry
        with tempfile.TemporaryDirectory() as folder:
            kb = Knowledge(Path(folder) / 'kb.sqlite')
            with kb.connect() as db:
                db.executemany("INSERT INTO records VALUES ('items_SalvageHead',?,?,'test','v1')",
                               [(n, json.dumps({'name': n, 'size': 3})) for n in ('SureGrip S3 Tractor Beam', 'Test Salvage Head')])
            text = industry(kb, 'salvage', 3)
            self.assertIn('Test Salvage Head', text); self.assertNotIn('Tractor', text)


if __name__ == '__main__':
    unittest.main()
