import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sc_copilot.resource_view import adapter_rows, snapshot, dedicated_headroom, policy_view, GIB
from sc_copilot.resource_monitor import pressure, SessionMonitor

GAME='luid_0x00000000_0x00000001'
AI='luid_0x00000000_0x00000002'
PROFILE={'workload':'gameplay','performance':'deep','gpu_adapter':AI,'gpu_bound':'on',
         'ram_reserve':'16','vram_total':'12','vram_reserve':'2','cpu_threads':'12',
         'gpu_layers':'-1','hybrid':'off'}


def fixture():
    return {'ram_bytes':48*GIB,'cpu_percent':20,'app_rss_bytes':512*1024**2,
            'adapters':[{'name':'AMD Radeon RX 9070 XT','adapter':GAME,'software':False,
                         'capacity_bytes':16*GIB,'dedicated_used_bytes':12*GIB,'busiest_engine_percent':99},
                        {'name':'AMD Radeon RX 6700 XT','adapter':AI,'software':False,
                         'capacity_bytes':12*GIB,'dedicated_used_bytes':2*GIB,'busiest_engine_percent':20}]}


class ResourceViewTests(unittest.TestCase):
    def test_two_adapters_remain_distinct(self):
        sample=snapshot(fixture())
        self.assertEqual([r['adapter'] for r in sample['adapters']],[GAME,AI])
        self.assertEqual([r['free_bytes'] for r in sample['adapters']],[4*GIB,10*GIB])
        self.assertEqual([r['configured_gib'] for r in sample['adapters']],[16,12])
        view=policy_view(PROFILE,sample)
        self.assertEqual(view['selected'],AI)
        self.assertEqual(view['gpu_headroom'],8*GIB)
        self.assertEqual(view['ram_headroom'],32*GIB)
        self.assertEqual((view['mode'],view['threads']),('balanced',4))
        self.assertEqual(view['warnings'],[])

    def test_absent_or_invalid_counter_is_unknown_not_zero(self):
        raw=fixture()
        raw['cpu_percent']=float('nan');raw['ram_bytes']=True
        raw['adapters'][1]['dedicated_used_bytes']=13*GIB
        raw['adapters'][1]['busiest_engine_percent']=101
        sample=snapshot(raw)
        self.assertIsNone(sample['cpu_percent']);self.assertIsNone(sample['ram_bytes'])
        ai=sample['adapters'][1]
        self.assertIsNone(ai['free_bytes']);self.assertIsNone(ai['busiest_engine_percent'])
        view=policy_view(PROFILE,sample)
        self.assertIsNone(view['gpu_headroom'])
        self.assertTrue(any('unavailable' in text for text in view['warnings']))

    def test_duplicate_identity_and_software_adapter_not_selectable(self):
        raw=fixture()['adapters']
        with self.assertRaises(ValueError):adapter_rows(raw+[dict(raw[0])])
        with self.assertRaises(ValueError):adapter_rows([{'adapter':'not-a-luid'}])
        raw[0]['software']=True
        raw[1]['capacity_bytes']=2*GIB
        self.assertEqual(len(adapter_rows(raw)),1)
        self.assertFalse(adapter_rows(raw)[0]['selectable'])

    def test_draft_ceiling_and_workload_limits(self):
        sample=snapshot(fixture())
        self.assertEqual(dedicated_headroom(12*GIB,2*GIB,8,3),3*GIB)
        self.assertEqual(dedicated_headroom(12*GIB,8*GIB,8,2),0)
        self.assertIsNone(dedicated_headroom(12*GIB,2*GIB,8,8))
        sample['cpu_percent']=90
        self.assertEqual(policy_view(PROFILE,sample)['threads'],2)
        draft={**PROFILE,'workload':'manual','gpu_bound':'off'}
        self.assertIn('Manual mode',policy_view(draft,sample)['warnings'][0])
        draft={**PROFILE,'gpu_bound':'off'}
        self.assertTrue(any('not been independently confirmed' in w for w in policy_view(draft,sample)['warnings']))

    def test_pressure_uses_configured_vram_and_invalid_recovery_is_not_healthy(self):
        p={**PROFILE,'vram_total':'8','vram_reserve':'2'}
        raw=fixture();raw['adapters'][1]['dedicated_used_bytes']=6*GIB
        self.assertEqual(pressure(raw,p)[0],2)
        mon=SessionMonitor();mon.add(raw,p,now=1)
        raw=fixture();raw['adapters'][1]['busiest_engine_percent']=float('nan')
        self.assertEqual(mon.add(raw,p,now=2)['level'],2)
        self.assertEqual(mon.add(raw,p,now=3)['level'],2)
        self.assertEqual(mon.add(fixture(),p,now=4)['level'],2)
        self.assertEqual(mon.add(fixture(),p,now=5)['level'],1)


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
class ResourceViewDesktopTests(unittest.TestCase):
    def test_picker_meters_draft_and_monitor_toggle(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication,QProgressBar
        from sc_copilot import desktop
        from sc_copilot.intelligence import preferences
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as temp,patch.object(desktop,'DATA',Path(temp)):
            w=desktop.Window()
            try:
                self.assertFalse(w.gpu_picker.isEnabled())
                w.render_hardware_sample(json.dumps(fixture()))
                self.assertEqual(w.gpu_picker.count(),3)
                self.assertEqual(w.gpu_adapter.text(),'')
                self.assertFalse(w.gpu_bound.isChecked())
                w.select_gpu_adapter(w.gpu_picker.findData(AI))
                self.assertEqual(w.gpu_adapter.text(),AI)
                self.assertEqual(w.resource_fields['vram_total'].value(),12)
                self.assertEqual(w.resource_fields['vram_reserve'].value(),6)
                self.assertFalse(w.gpu_bound.isChecked())
                w.workload.setCurrentText('gameplay')
                w.performance.setCurrentText('deep')
                w.resource_fields['vram_reserve'].setValue(2)
                self.assertIn('8.00 GiB',w.hardware_budget_note.text())
                self.assertIn('Balanced',w.hardware_budget_note.text())
                self.assertEqual(sorted(b.value() for b in w.gpu_cards.findChildren(QProgressBar)),[17,75])
                self.assertNotIn('gpu_adapter',preferences(w.kb))
                w.gpu_bound.setChecked(True)
                w.select_gpu_adapter(w.gpu_picker.findData(GAME))
                self.assertFalse(w.gpu_bound.isChecked())
                self.assertEqual(w.resource_fields['vram_total'].value(),16)
                w.save_settings()
                self.assertEqual(preferences(w.kb)['gpu_adapter'],GAME)
                self.assertEqual(preferences(w.kb)['gpu_bound'],'off')
                w.render_hardware_sample('Operation failed: OSError')
                self.assertFalse(w.gpu_picker.isEnabled())
                self.assertEqual(w.gpu_adapter.text(),GAME)
                self.assertEqual(w.gpu_cards.findChildren(QProgressBar),[])
                self.assertIn('Unknown',w.hardware_budget_note.text())
                with patch.object(w,'sample_resources') as start:
                    w.hardware_monitor.setChecked(True)
                    self.assertTrue(w.resource_monitor_enabled.isChecked())
                    self.assertTrue(w.resource_timer.isActive())
                    start.assert_called_once()
                    w.resource_monitor_enabled.setChecked(False)
                    self.assertFalse(w.hardware_monitor.isChecked())
                    self.assertFalse(w.resource_timer.isActive())
                # Exercise the real queued worker-to-GUI handoff with no machine reads.
                from PySide6.QtTest import QTest
                import time
                with patch('sc_copilot.resource_monitor.collect',return_value=fixture()):
                    w.hardware_monitor.setChecked(True)
                    deadline=time.monotonic()+3
                    while w.resource_worker is not None and time.monotonic()<deadline:
                        QTest.qWait(20)
                    self.assertIsNone(w.resource_worker)
                    self.assertEqual(len(w.hardware_sample['adapters']),2)
                    self.assertIn('unknown (incomplete readings)',w.resource_status.text())
                    w.hardware_monitor.setChecked(False)
            finally:
                w.close();w.deleteLater();app.processEvents()
