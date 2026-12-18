import unittest
from pathlib import Path
from scripts.acceptance_packet import make_packet


class AcceptancePacketTests(unittest.TestCase):
    def setUp(self):
        root=Path(__file__).resolve().parents[1]/'docs'
        self.matrix=(root/'FEATURE-ACCEPTANCE.md').read_text(encoding='utf-8')
        self.closure=(root/'FEATURE-CLOSURE.md').read_text(encoding='utf-8')

    def packet(self,matrix=None,closure=None):
        return make_packet(self.matrix if matrix is None else matrix,self.closure if closure is None else closure,'a'*40,'123')

    def test_all_requirements_with_no_claimed_acceptance(self):
        p=self.packet()
        self.assertEqual(len(p['requirements']),95)
        self.assertEqual(p['personal_acceptance_passed'],0)
        self.assertEqual(sum(r['result']=='not_run' for r in p['requirements']),87)
        self.assertEqual(sum(r['result']=='deferred' for r in p['requirements']),2)
        self.assertEqual(sum(r['result']=='retired' for r in p['requirements']),6)
        self.assertTrue(all(not r['observations'] and not r['evidence_reference'] for r in p['requirements']))
        self.assertEqual(p['commit'],'a'*40)
        self.assertEqual(len(p['matrix_sha256']),64)

    def test_missing_and_duplicate_requirements_rejected(self):
        with self.assertRaises(ValueError):self.packet(matrix=self.matrix.replace('| F001 |','| F096 |',1))
        with self.assertRaises(ValueError):self.packet(closure=self.closure.replace('| F003 |','| F004 |',1))

    def test_status_and_build_identity_rejected(self):
        with self.assertRaises(ValueError):self.packet(matrix=self.matrix.replace('| Implemented |','| Partial |',1))
        with self.assertRaises(ValueError):make_packet(self.matrix,self.closure,'unknown','123')

    def test_cross_system_gates_are_separate_and_unexecuted(self):
        p=self.packet()
        gates=p['system_acceptance']
        self.assertEqual([g['id'] for g in gates],[f'S{i:02d}' for i in range(1,12)])
        self.assertTrue(all(g['result']=='not_run' and not g['observations'] and not g['evidence_reference'] for g in gates))
        self.assertTrue(all(g['criterion'] and g['required_evidence'] for g in gates))
        self.assertEqual(len(p['requirements']),95)
        self.assertEqual(p['personal_acceptance_passed'],0)

    def test_personal_only_system_scope(self):
        p=self.packet();self.assertIn('multi-user sharing are retired',p['scope_override'])
        self.assertEqual(p['system_acceptance'][7]['area'],'Personal-only isolation')
        self.assertIn('no game endpoint probe',p['system_acceptance'][6]['criterion'])
        self.assertIn('127.0.0.1:2942',p['system_acceptance'][6]['criterion'])
        retired={r['id'] for r in p['requirements'] if r['result']=='retired'}
        self.assertEqual(retired,{'F048','F052','F054','F058','F072','F078'})
