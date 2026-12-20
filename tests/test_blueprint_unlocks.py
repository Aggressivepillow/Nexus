"""Which missions unlock each blueprint, read from each blueprint's Wiki page (owner request 2026-12-20)."""
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from sc_copilot.core import Knowledge
from sc_copilot.blueprint_unlocks import attach, clean, line, missions_by_id
from sc_copilot.blueprint_knowledge import report, unlock_lines
from sc_copilot.index_refresh import export_index

V = '4.10.3-LIVE.1'
A = '280f47b7-8434-410c-b854-380768fdccec'
B = '52bf8b6a-b795-4c03-aedd-80d60945ff42'
C = '017bb372-2fe2-4615-8bcb-e18020baaa4f'
M = '24ac3c24-ed16-43f5-bb1c-626f0261fcb5'
TSG = {'title': 'Tactical Strike Group Needed', 'debug_name': 'InterSec_Nyx_TSG', 'reward_scope': 'Assassination',
       'chance': 1, 'web_url': 'https://api.star-citizen.wiki/missions/' + M}
SWEEP = {'title': 'Sweep and Clear Location', 'reward_scope': 'Combat', 'chance': 0.25,
         'web_url': 'https://evil.example/missions/' + M}


class Pages:
    """Answers blueprint pages by id; ids in fail raise like a dropped connection."""
    def __init__(self, pages, fail=()):
        self.pages, self.fail, self.urls = pages, set(fail), []

    def open(self, request, timeout):
        self.urls.append(request.full_url)
        uuid = request.full_url.split('/api/blueprints/')[1].split('?')[0]
        if uuid in self.fail:
            raise OSError('connection reset')
        return io.BytesIO(json.dumps({'data': self.pages[uuid]}).encode())


def row(uuid, count, **extra):
    return {'uuid': uuid, 'name': 'Item ' + uuid[:4], 'requested_version': V, 'unlocking_missions_count': count, **extra}


class CleanTests(unittest.TestCase):
    def test_clean_keeps_validated_fields_only(self):
        out = clean([TSG, SWEEP, {'title': 'bad\x07'}, 'x', {'title': 'Odd', 'chance': 7, 'web_url': 5}])
        self.assertEqual(out[0], {'mission': {'name': 'Tactical Strike Group Needed'}, 'chance': 1, 'scope': 'Assassination',
                                  'mission_uuid': M})
        self.assertNotIn('mission_uuid', out[1])          # only the Wiki's own mission links are trusted
        self.assertEqual(out[2], {'mission': {'name': 'Odd'}})
        self.assertIsNone(clean('nope'))
        self.assertEqual(len(clean([TSG] * 400)), 100)

    def test_line_joins_local_mission_details(self):
        entry = clean([TSG])[0]
        mission = {'uuid': M, 'faction': {'name': 'InterSec'}, 'min_standing_name': 'Contractor', 'star_systems': ['Stanton', 'Nyx']}
        self.assertEqual(line(entry, {M: mission}),
                         'Tactical Strike Group Needed (Assassination; InterSec, Contractor standing; Stanton, Nyx): guaranteed')
        self.assertEqual(line(clean([SWEEP])[0]), 'Sweep and Clear Location (Combat): 25% chance')
        self.assertEqual(line('x'), 'unnamed mission')


class AttachTests(unittest.TestCase):
    def pages(self, **fail):
        return Pages({A: {'uuid': A, 'game_version': V, 'unlocking_missions': [TSG, SWEEP]},
                      B: {'uuid': B, 'game_version': V, 'unlocking_missions': [SWEEP]},
                      C: {'uuid': C, 'game_version': 'other', 'unlocking_missions': [TSG]}}, **fail)

    def test_reads_pages_only_where_needed_and_reuses_stored(self):
        rows = [row(A, 2), row(B, 1), row('0' * 8 + '-0000-0000-0000-' + '0' * 12, 0)]
        stored = [dict(row(B, 1), unlocking_missions=['kept']), dict(row(A, 2), requested_version='old', unlocking_missions=['stale'])]
        pages = self.pages()
        summary = attach(rows, V, stored, opener=pages, pause=0)
        self.assertEqual([u.split('?')[0][-36:] for u in pages.urls], [A])     # B reused, zero-count row skipped
        self.assertIn('version=' + V, pages.urls[0])
        self.assertEqual([m['mission']['name'] for m in rows[0]['unlocking_missions']], ['Tactical Strike Group Needed', 'Sweep and Clear Location'])
        self.assertEqual(rows[1]['unlocking_missions'], ['kept'])
        self.assertEqual(rows[2]['unlocking_missions'], [])
        self.assertEqual(summary, 'Blueprint unlocks: 1 read, 1 kept from the last download, 1 need no mission.')

    def test_failures_stay_unknown_and_stop_after_a_streak(self):
        rows = [row(C, 1), row(A, 2)]
        summary = attach(rows, V, opener=self.pages(fail={A}), pause=0)
        self.assertNotIn('unlocking_missions', rows[0])                       # wrong game version on the page
        self.assertNotIn('unlocking_missions', rows[1])
        self.assertIn('2 unknown', summary)
        many = [row(f'{i:08d}-0000-0000-0000-000000000000', 1) for i in range(9)]
        pages = Pages({}, fail={r['uuid'] for r in many})
        self.assertIn('9 unknown', attach(many, V, opener=pages, pause=0))
        self.assertEqual(len(pages.urls), 5)                                  # gives up after 5 failures in a row

    def test_rate_limit_stops_at_once_and_bad_ids_are_not_fetched(self):
        class Limited:
            urls = []
            def open(self, request, timeout):
                self.urls.append(request.full_url)
                raise HTTPError(request.full_url, 429, 'slow down', {'Retry-After': '9999'}, io.BytesIO())
        rows = [row(A, 1), row(B, 1), dict(row(C, 1), uuid='../../etc')]
        opener = Limited()
        summary = attach(rows, V, opener=opener, pause=0)
        self.assertEqual(len(opener.urls), 1)
        self.assertIn('3 unknown', summary)

    def test_time_budget(self):
        ticks = iter([0, 0, 5000, 5000, 5000])
        summary = attach([row(A, 2), row(B, 1)], V, opener=self.pages(), pause=0, budget_s=10, clock=lambda: next(ticks))
        self.assertIn('1 read', summary)
        self.assertIn('1 unknown', summary)


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.kb = Knowledge(Path(self.dir.name) / 'kb.sqlite')

    def tearDown(self):
        self.dir.cleanup()

    def put(self, category, name, body, version=V):
        with self.kb.connect() as db:
            db.execute('INSERT INTO records VALUES (?,?,?,?,?)', (category, name, json.dumps(body), 'fixture', version))

    def test_report_names_missions_with_faction_details(self):
        self.put('missions', 'Tactical Strike Group Needed', {'uuid': M, 'title': 'Tactical Strike Group Needed',
                 'faction': {'name': 'InterSec'}, 'min_standing_name': 'Contractor', 'star_systems': ['Stanton']})
        self.put('missions', 'junk', 'not a dict')
        self.put('blueprints_index', 'Omnisky III Cannon', {'uuid': A, 'name': 'Omnisky III Cannon', 'requested_version': V, 'version': V,
                 'is_available_by_default': False, 'unlocking_missions_count': 2, 'unlocking_missions': clean([TSG, SWEEP])})
        text = report(self.kb, V, 'Omnisky III Cannon')
        self.assertIn('Unlocked by 2 missions (Star Citizen Wiki, from game files):', text)
        self.assertIn('  Tactical Strike Group Needed (Assassination; InterSec, Contractor standing; Stanton): guaranteed', text)
        self.assertIn('  Sweep and Clear Location (Combat): 25% chance', text)
        self.assertEqual(set(missions_by_id(self.kb, V)), {M})

    def test_unlock_states(self):
        self.assertEqual(unlock_lines(self.kb, V, {'is_available_by_default': True, 'unlocking_missions': []}),
                         ['Unlocked by: available by default, no mission needed.'])
        self.assertEqual(unlock_lines(self.kb, V, {'unlocking_missions': []}), ['Unlocked by: no unlocking mission recorded.'])
        self.assertIn('3 missions (names not downloaded yet', unlock_lines(self.kb, V, {'unlocking_missions_count': 3})[0])
        self.assertEqual(unlock_lines(self.kb, V, {}), ['Unlocked by: not recorded or unknown.'])
        many = unlock_lines(self.kb, V, {'unlocking_missions': clean([TSG] * 25)})
        self.assertEqual((len(many), many[-1]), (22, '  …and 5 more.'))
        with patch('sc_copilot.blueprint_unlocks.missions_by_id', side_effect=ValueError('damaged')):
            self.assertIn('guaranteed', unlock_lines(self.kb, V, {'unlocking_missions': clean([TSG])})[1])

    def test_export_index_attaches_unlocks(self):
        listing = {'data': [{'uuid': A, 'output_name': 'Omnisky III Cannon', 'game_version': V, 'unlocking_missions_count': 1}],
                   'meta': {'last_page': 1, 'total': 1, 'current_page': 1}}
        class Both(Pages):
            def open(self, request, timeout):
                if '/api/blueprints?' in request.full_url:
                    self.urls.append(request.full_url)
                    return io.BytesIO(json.dumps(listing).encode())
                return super().open(request, timeout)
        opener = Both({A: {'uuid': A, 'game_version': V, 'unlocking_missions': [TSG]}})
        out = Path(self.dir.name) / 'index.json'
        summary = export_index(self.kb, 'blueprints_index', V, out, opener=opener)
        self.assertIn('Blueprint unlocks: 1 read', summary)
        record = json.loads(out.read_text())['categories']['blueprints_index']['records'][0]
        self.assertEqual(record['unlocking_missions'][0]['mission']['name'], 'Tactical Strike Group Needed')
        out2 = Path(self.dir.name) / 'index2.json'
        self.assertNotIn('Blueprint unlocks', export_index(self.kb, 'blueprints_index', V, out2, opener=Both({}), unlocks=False))


class RouteTests(unittest.TestCase):
    def test_natural_questions_reach_the_blueprint_report(self):
        from sc_copilot.intelligence import route_question
        for question in ('Which missions unlock the Omnisky III Cannon blueprint?', 'how do I unlock the Omnisky III Cannon blueprint',
                         'where can I get the Omnisky III Cannon blueprint?'):
            with patch('sc_copilot.gameplay.command', return_value='ok') as run:
                route_question(None, question, {})
            run.assert_called_once()
            self.assertEqual(run.call_args[0][1], '/blueprint Omnisky III Cannon')


if __name__ == '__main__':
    unittest.main()
