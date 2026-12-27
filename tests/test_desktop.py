"""Qt smoke test; Windows audio/game integration is intentionally not mocked as validated."""
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'Qt not installed')
class DesktopTests(unittest.TestCase):
    def test_find_controls_without_changing_settings(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication,QLabel
        from sc_copilot import desktop
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as folder,patch.object(desktop,'DATA',Path(folder)):
            w=desktop.Window()
            try:
                ops=w.operations
                self.assertEqual(w.ui_font_size.value(),19)
                for i in range(w.settings_sections.count()):
                    self.assertTrue(w.settings_sections.widget(i).findChildren(QLabel,'sectionHeading'))
                ops.search.setText('SEAT')
                self.assertEqual([name for name,panel in ops.groups if not panel.isHidden()],['Seat and gameplay events'])
                self.assertFalse(w.gameplay_events.isChecked())
                ops.category.setCurrentText('Game telemetry')
                self.assertFalse(ops.search.text())
                self.assertTrue(w.telemetry_launch.isVisibleTo(ops))
                ops.search.setText('no such control')
                self.assertFalse(ops.empty.isHidden())
                ops.search.clear()
                self.assertTrue(all(not panel.isHidden() for name,panel in ops.groups))
                self.assertFalse(w.gameplay_events.isChecked())
            finally:w.close();app.processEvents()

    def test_create_close_and_defaults(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        from sc_copilot.planner_catalog import ENTRIES, search
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d, patch.object(desktop,'DATA',Path(d)):
            w=desktop.Window()
            self.assertEqual(w.tabs.count(),12)
            from sc_copilot.wheel_guard import PageComboBox,PageIntegerSpinBox,ClickTabWidget
            from PySide6.QtWidgets import QComboBox,QSpinBox,QTabWidget
            for base,protected in ((QComboBox,PageComboBox),(QSpinBox,PageIntegerSpinBox),(QTabWidget,ClickTabWidget)):
                fields=w.findChildren(base)
                self.assertTrue(fields)
                self.assertTrue(all(isinstance(field,protected) for field in fields))
            from PySide6.QtWidgets import QScrollArea,QBoxLayout
            for index in (1,8,9,10):
                self.assertIsInstance(w.tabs.widget(index),QScrollArea)
                self.assertTrue(w.tabs.widget(index).widgetResizable())
            self.assertEqual([w.settings_sections.tabText(i) for i in range(w.settings_sections.count())],['Character','Crew','Voice','Listening','Audio devices','Star Citizen','Alerts','Memory','Local AI','Hardware','Display','Commands','Advanced','Updates'])
            for i in range(w.settings_sections.count()):
                self.assertIsInstance(w.settings_sections.widget(i),QScrollArea)
                self.assertTrue(w.settings_sections.widget(i).widgetResizable())
            for i in range(w.settings_sections.count()):
                area=w.settings_sections.widget(i)
                self.assertTrue(area.cards);self.assertTrue(all(card.rows for card in area.cards))
            self.assertIs(w.save_settings_button.parentWidget(),w.tabs.widget(2))
            self.assertEqual(w.diagnostics_splitter.count(),2)
            self.assertIs(w.diagnostics_splitter.widget(0),w.diagnostics_log)
            self.assertIs(w.diagnostics.parentWidget(),w.diagnostics_log);self.assertIs(w.knowledge_progress.parentWidget(),w.diagnostics_log)
            # The shared results log follows you to the Knowledge tab and back.
            w.tabs.setCurrentWidget(w.knowledge_page);self.assertIs(w.knowledge_splitter.widget(0),w.diagnostics_log)
            self.assertIs(w.knowledge_splitter.widget(1),w.knowledge_actions);self.assertEqual(w.diagnostics_splitter.count(),1)
            self.assertTrue(w.knowledge_actions.isAncestorOf(w.knowledge_launch));self.assertTrue(w.knowledge_actions.isAncestorOf(w.patch_schedule))
            self.assertTrue(w.diagnostics_actions.isAncestorOf(w.self_test_button));self.assertTrue(w.diagnostics_actions.isAncestorOf(w.report_bug_button))
            self.assertTrue(w.diagnostics_actions.isAncestorOf(w.playtest_button));self.assertFalse(w.diagnostics_actions.isAncestorOf(w.knowledge_launch))
            # Live displays are built into the Command deck, above the chat; the pop-out stays available.
            self.assertIs(w.tabs.widget(0),w.deck_splitter);self.assertIs(w.deck_splitter.widget(0),w.live_panel)
            self.assertTrue(w.deck_splitter.widget(1).isAncestorOf(w.output));self.assertIs(w.live_displays_button,w.live_panel.pop_out_button)
            w.tabs.setCurrentIndex(3);self.assertIs(w.tabs.widget(3),w.diagnostics_page);self.assertIs(w.diagnostics_splitter.widget(0),w.diagnostics_log)
            self.assertEqual(w.diagnostics_splitter.count(),2)
            w.tabs.setCurrentIndex(0)
            self.assertGreaterEqual(w.diagnostics.minimumHeight(),260)
            self.assertIs(w.diagnostics_splitter.widget(1),w.diagnostics_actions)
            self.assertIsInstance(w.diagnostics_actions,QScrollArea)
            self.assertFalse(w.diagnostics_splitter.childrenCollapsible())
            note=w.verbosity_note
            self.assertTrue(note.wordWrap())
            note.resize(320,30);note.fit_height()
            self.assertGreaterEqual(note.minimumHeight(),note.heightForWidth(320))
            self.assertGreaterEqual(note.minimumHeight(),note.fontMetrics().lineSpacing()*2)
            w.ui_font_size.setValue(19);self.assertIn('font-size: 19px;',w.styleSheet())
            w.ui_font_size.setValue(15)
            self.assertIs(w.voice_status.parentWidget(),w)
            self.assertTrue(w.voice_status.wordWrap())
            self.assertEqual(w.inference_preferences(),{'context_cap':'0','generation_cap':'0','temperature_percent':'20'})
            self.assertTrue(w.inference_tracking.isChecked())
            self.assertIsNotNone(w.inference_session.ticket())
            w.private_conversation.setChecked(True)
            self.assertFalse(w.inference_tracking.isEnabled())
            self.assertIsNone(w.inference_session.ticket())
            w.private_conversation.setChecked(False)
            self.assertTrue(w.inference_tracking.isEnabled())
            self.assertIsNotNone(w.inference_session.ticket())      # private mode's own off is not remembered
            w.inference_tracking.click()                            # the player's off is, also past private mode
            w.private_conversation.setChecked(True);w.private_conversation.setChecked(False)
            self.assertFalse(w.inference_tracking.isChecked())
            self.assertIsNone(w.inference_session.ticket())
            from sc_copilot.settings import load
            self.assertFalse(load(w.settings_path)['inference_timings'])
            w.render_installed_models('["qwen2.5:7b","test:cloud"]')
            self.assertEqual(w.installed_model.count(),2)
            self.assertEqual(w.model.text(),'qwen2.5:3b')
            w.select_installed_model(1)
            self.assertEqual(w.model.text(),'qwen2.5:7b')
            w.render_installed_models('Operation failed: OSError')
            self.assertFalse(w.installed_model.isEnabled())
            self.assertEqual(w.model.text(),'qwen2.5:7b')
            w.model.setText('qwen2.5:3b')
            w.inference_fields['generation_cap'].setCurrentIndex(w.inference_fields['generation_cap'].findData(128))
            w.temperature.setValue(35)
            w.performance.setCurrentText('balanced')
            w.dedicated_gpu.setChecked(False)
            w.save_settings()
            self.assertIn('Settings saved locally at',w.settings_status.text())
            # A deliberate untick + Save keeps the upgrade marker, so the one-time reset never undoes it.
            from sc_copilot.settings import load as load_settings
            self.assertTrue(load_settings(w.settings_path)['ai_gpu_default_applied'])
            from sc_copilot.intelligence import preferences
            self.assertEqual(preferences(w.kb)['generation_cap'],'128');self.assertEqual(preferences(w.kb)['performance'],'balanced')
            self.assertEqual(preferences(w.kb)['ai_gpu'],'shared')
            w.model.setText('');w.save_settings();self.assertTrue(w.settings_status.text().startswith('Settings not saved'));w.model.setText('qwen2.5:3b')
            self.assertEqual(preferences(w.kb)['temperature_percent'],'35')
            self.assertIn('128 generated tokens',w.inference_budget.text())
            preferences(w.kb,'temperature_percent','80')
            w.show_command_reply('/profile-set temperature_percent|80','fixture')
            self.assertEqual(w.temperature.value(),80)
            from sc_copilot.intelligence import clear_preferences
            clear_preferences(w.kb)
            w.show_command_reply('/profile-clear','fixture')
            self.assertEqual(w.temperature.value(),20)
            self.assertEqual(w.inference_fields['generation_cap'].currentData(),0)
            self.assertTrue(w.speak_replies.isChecked())   # voice output on by default since 0.8.5
            self.assertTrue(w.speak_alerts.isChecked())
            self.assertIsNone(w.recorder.stream)   # but nothing records until co-pilot mode starts from main()
            self.assertIsNone(w.watcher)
            self.assertIsNone(w.live_worker)
            self.assertFalse(w.live_timer.isActive())
            self.assertFalse(w.live_record.isChecked())
            self.assertIsNone(w.market_schedule)
            self.assertFalse(w.market_timer.isActive())
            from sc_copilot.sync_settings import save as save_preset
            from PySide6.QtWidgets import QMessageBox
            save_preset(w.sync_settings_path,{'format':1,'wiki':None,'market':{'catalog':False,'names':['Gold'],'minutes':30}})
            with patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.No):
                w.resume_sync_presets()
            self.assertIsNone(w.market_schedule)
            self.assertFalse(w.market_timer.isActive())
            with patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.Yes):
                w.resume_sync_presets()
            self.assertEqual(w.market_schedule[:2],('Gold',30))
            self.assertTrue(w.market_timer.isActive())
            w.cancel_market()

            w.market_schedule=('Gold,Laranite',30,0)
            with patch.object(w,'idle_for_checks',return_value=False),patch.object(w,'run_job') as market_run:
                w.refresh_market_when_idle();market_run.assert_not_called()
            with patch.object(w,'idle_for_checks',return_value=True),patch.object(w,'run_job',return_value=True) as market_run:
                w.refresh_market_when_idle();market_run.assert_called_once()
            self.assertGreater(w.market_schedule[2],0)
            w.cancel_market()
            self.assertIsNone(w.market_schedule)

            self.assertIsNone(w.trade_alert_config)
            self.assertFalse(w.trade_alert_timer.isActive())
            w.trade_alert_config=('v1',100,10000,100,60,500)
            w.trade_alert_due=0
            with patch.object(w,'idle_for_checks',return_value=False),patch.object(w,'run_job') as alert_run:
                w.scan_trade_alerts();alert_run.assert_not_called()
            with patch.object(w,'idle_for_checks',return_value=True),patch.object(w,'run_job',return_value=True) as alert_run:
                w.scan_trade_alerts();alert_run.assert_called_once()
            old_session=w.trade_alert_session
            w.stop_trade_alerts()
            self.assertIsNone(w.trade_alert_config)
            with patch.object(w,'output') as output:
                w.deliver_trade_alerts('[]',old_session);output.appendPlainText.assert_not_called()

            self.assertIn('ship_class: unknown',w.current_context())
            import threading
            w.live_worker=object();w.live_stop=threading.Event()
            w.live_state.update({'ship_class':'Example','shield_pct':75})
            context=w.current_context()
            self.assertTrue(context.startswith('Unified game observations'))
            self.assertIn('shield_pct: 75',context)
            self.assertIn('experimental local telemetry',context)
            w.live_stop.set()
            self.assertIn('ship_class: unknown',w.current_context())
            w.live_worker=None;w.live_stop=None
            self.assertTrue(w.stop_live_telemetry())
            self.assertFalse(w.wake_armed)
            self.assertFalse(w.hotkey_enabled.isChecked())
            self.assertFalse(w.journal_enabled.isChecked())
            self.assertFalse(w.local_reminders.isChecked())
            self.assertFalse(w.patch_schedule.isChecked())
            self.assertFalse(w.model_tools.isChecked())
            self.assertFalse(w.older_memory.isChecked())
            self.assertEqual(set(w.advanced_preferences),{'semantic','vector','adaptive','gpu_guard'})
            self.assertTrue(all(not field.isChecked() for field in w.advanced_preferences.values()))
            self.assertFalse(w.integrity_schedule.isChecked())
            self.assertFalse(w.resource_monitor_enabled.isChecked())
            self.assertFalse(w.resource_timer.isActive())
            self.assertEqual(w.workload.currentText(),'manual')
            self.assertFalse(w.gpu_bound.isChecked())
            from sc_copilot.intelligence import preferences
            preferences(w.kb,'private','on')
            with patch.object(w,'show_reply'):
                w.show_command_reply('/profile-set private|on','fixture')
            self.assertTrue(w.private_conversation.isChecked())
            preferences(w.kb,'private','off')
            with patch.object(w,'show_reply'):
                w.show_command_reply('/profile-set private|off','fixture')
            self.assertFalse(w.private_conversation.isChecked())
            self.assertFalse(hasattr(w,'overlay'))
            self.assertEqual(w.legacy_overlay_opacity,100)
            self.assertFalse(w.tray_voice.isChecked())
            self.assertFalse(w.tray_wake.isChecked())
            self.assertFalse(w.followup_voice.isChecked())
            self.assertFalse(w.background_authorized('followup'))
            w.followup_pending=True;w.followup_expires=100
            w.disarm_conversation()
            self.assertFalse(w.followup_pending)
            self.assertEqual(w.followup_expires,0)
            self.assertFalse(w.background_authorized('wake'))
            self.assertFalse(w.background_authorized('hotkey'))
            self.assertFalse(w.background_authorized('unknown'))
            from PySide6.QtCore import QProcess
            with patch.object(w,'background_authorized',return_value=True):
                w.followup_playback=('system',w.followup_generation)
                self.assertFalse(w.followup_pending)
                w.speech_finished(1,QProcess.ExitStatus.NormalExit)
                self.assertFalse(w.followup_pending)
                w.followup_playback=('system',w.followup_generation)
                w.speech_finished(0,QProcess.ExitStatus.NormalExit)
                self.assertTrue(w.followup_pending)
                w.stop_speech()
                self.assertFalse(w.followup_pending)
                w.followup_playback=('neural',w.followup_generation)
                w.neural_speech_finished(False)
                self.assertFalse(w.followup_pending)
                w.followup_playback=('neural',w.followup_generation)
                w.neural_speech_finished(True)
                self.assertTrue(w.followup_pending)
            w.disarm_conversation()
            self.assertIsNone(w.followup_playback)
            self.assertFalse(w.followup_pending)
            self.assertTrue(w.live_record.isEnabled());self.assertFalse(w.live_record.isChecked())
            # Default (owner decision 2026-12-20): actions go straight to the game, only self-destruct and model picks wait.
            from sc_copilot.official_telemetry import Action
            self.assertEqual(w.action_confirm.currentData(),'risky')
            w.action_catalog=(Action('v_invoke_ping','spaceship_general',True),Action('v_self_destruct','vehicle',False))
            w.telemetry_passphrase='secret'
            with patch.object(w,'start_action_worker') as started:
                self.assertTrue(w.game_action_command('/action v_invoke_ping','typed').startswith('Pinging the scanner.'))
                self.assertEqual(started.call_args[1],{'switch':False});self.assertIsNone(w.action_gate.pending)
                self.assertIn('Pending game action: v_self_destruct',w.game_action_command('/action v_self_destruct','typed'))
                started.assert_called_once()
            w.action_gate.cancel();w.telemetry_passphrase=None
            self.assertIn('Connect game telemetry first',w.game_action_command('/action v_invoke_ping','typed'))
            # "Always ask" restores the separate confirmation for everything.
            w.action_confirm.setCurrentIndex(w.action_confirm.findData('all'))
            w.action_catalog=(Action('v_invoke_ping','spaceship_general',True),Action('v_weapon_fire_group_1','combat',False))
            self.assertIn('confirm action',w.game_action_command('/action v_invoke_ping','typed'))
            self.assertIn('Pending game action: v_weapon_fire_group_1',w.game_action_command('/action v_weapon_fire_group_1','typed'))
            self.assertIsNone(w.game_action_command('what ship should I buy','typed'))
            # Plain-language requests become proposals too; questions and unknown verbs do not.
            w.action_catalog+=(Action('v_lights','lights',False),)
            self.assertIn('Pending game action: v_lights',w.chat_action('turn on the lights','voice'))
            # "max shields" holds the one power step; a game that can't hold it gets one step, and no other action.
            w.action_catalog+=(Action('v_engineering_assignment_shields_increase','power',True),Action('v_engineering_assignment_weapons_increase','power',False),
                               Action('v_power_set_engines_on','power',False))
            self.assertIn('held for 2 s',w.chat_action('max shields','voice'))
            self.assertIn('one step',w.chat_action('max weapons','voice'))
            self.assertIn('nothing was sent',w.chat_action('max engines','voice'))
            self.assertIsNone(w.chat_action('how do the lights work?','typed'))
            self.assertIsNone(w.chat_action('fire weapons','typed'))
            self.assertIn('local AI picked',w.propose_chat_action(w.action_catalog[2],'model'))
            self.assertIsNone(w.model_action('turn on the lights',None,{'performance':'offline'}))
            w.action_gate.cancel()
            w.game_action_command('/action v_invoke_ping','typed')
            with patch('sc_copilot.official_telemetry.trigger') as sent:
                w.telemetry_passphrase=None;w.confirm_game_action();sent.assert_not_called()
            self.assertIn('Connect game telemetry first',w.output.toPlainText())
            self.assertIsNone(w.action_worker)
            with patch('sc_copilot.desktop.QInputDialog.getText',return_value=('',False)):
                w.start_live_telemetry()
            self.assertIsNone(w.live_worker)
            self.assertIsNone(w.pending_delta)
            w.pending_delta=('not-used.json','0'*64)
            with patch.object(w,'run_job') as queue_run:
                w.apply_queued_delta();queue_run.assert_not_called() # hidden window
            w.cancel_delta();self.assertIsNone(w.pending_delta)
            self.assertIsNone(w.pending_acquisition)
            w.pending_acquisition=('ships','v','not-used.json',0)
            with patch.object(w,'run_job') as queue_run:
                w.acquire_when_idle();queue_run.assert_not_called() # hidden window
            with patch.object(w,'idle_for_maintenance',return_value=True), patch.object(w,'run_job',return_value=True) as queue_run:
                w.acquire_when_idle();queue_run.assert_called_once()
            self.assertIsNone(w.pending_acquisition)
            w.pending_acquisition=('ships','v','not-used.json',0)
            w.cancel_acquisition();self.assertIsNone(w.pending_acquisition)
            with tempfile.TemporaryDirectory() as directory:
                proposal=Path(directory)/'lifeforms.json'
                w.pending_acquisition=('lifeforms','',str(proposal),0)
                w.acquisition_repeat=60
                proposal.write_text('existing proposal')
                with patch.object(w,'idle_for_maintenance',return_value=True),patch.object(w,'run_job') as queue_run:
                    w.acquire_when_idle();queue_run.assert_not_called()
                self.assertEqual(proposal.read_text(),'existing proposal')
                proposal.unlink()
                with patch.object(w,'idle_for_maintenance',return_value=True),patch.object(w,'run_job',return_value=True) as queue_run:
                    w.acquire_when_idle();queue_run.assert_called_once()
                self.assertEqual(w.pending_acquisition[:3],('lifeforms','',str(proposal)))
                self.assertGreater(w.pending_acquisition[3],0)
                w.cancel_acquisition()
                self.assertIsNone(w.pending_acquisition)
                self.assertEqual(w.acquisition_repeat,0)
            self.assertEqual(w.plan_kind.count(),len(ENTRIES))
            self.assertEqual({w.plan_kind.itemData(i).verb for i in range(w.plan_kind.count())},{e.verb for e in ENTRIES})
            w.plan_search.setText('/joint-save')
            self.assertEqual(w.plan_kind.count(),1)
            self.assertEqual(w.plan_kind.currentData().verb,'/joint-save')
            self.assertEqual(w.plan_effect.text(),'Changes local records')
            self.assertEqual(w.plan_args.text(),'')
            w.plan_args.setText('keep draft arguments');w.plan_search.setText('joint-save')
            self.assertEqual(w.plan_args.text(),'keep draft arguments')
            from PySide6.QtWidgets import QMessageBox
            with patch.object(w,'run_command') as run, patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.No) as confirm:
                w.run_selected_plan();confirm.assert_called_once();run.assert_not_called()
                self.assertEqual(w.plan_args.text(),'keep draft arguments')
                confirm.return_value=QMessageBox.StandardButton.Yes
                w.run_selected_plan();run.assert_called_once_with('/joint-save keep draft arguments')
                self.assertEqual(confirm.call_count,2)
                w.plan_search.setText('zz-no-matching-advisor');self.assertEqual(w.plan_kind.count(),0)
                w.run_selected_plan();self.assertEqual(run.call_count,1)
                self.assertEqual(confirm.call_count,2)
                w.plan_search.setText('/crew-objectives')
                w.run_selected_plan();self.assertEqual(run.call_count,2)
                self.assertEqual(confirm.call_count,2)
            w.plan_search.clear()
            w.plan_filter_effect.setCurrentText('Local advisor')
            self.assertEqual(w.plan_kind.count(),len(search(effect='Local advisor')))
            w.plan_filter_effect.setCurrentIndex(0)
            w.plan_search.setText('/joint-save')
            self.assertEqual(w.plan_args.text(),'keep draft arguments')
            w.plan_filter_effect.setCurrentText('Local advisor')
            self.assertEqual(w.plan_kind.count(),0)
            self.assertEqual(w.plan_args.text(),'')
            w.plan_filter_effect.setCurrentIndex(0)
            self.assertEqual(w.plan_args.text(),'keep draft arguments')
            w.plan_search.setText('/operation-review')
            self.assertEqual(w.plan_kind.count(),1)
            with patch('sc_copilot.desktop.QInputDialog.getMultiLineText',return_value=('{"crew":{},"expedition":{}}',True)),patch.object(w,'run_command') as run:
                w.edit_planner_scenario();run.assert_not_called()
            self.assertEqual(w.plan_args.text(),'{"crew":{},"expedition":{}}')
            with patch('sc_copilot.desktop.QInputDialog.getMultiLineText',return_value=('invalid',True)),patch('sc_copilot.desktop.QMessageBox.warning') as warning:
                w.edit_planner_scenario();warning.assert_called_once()
            self.assertEqual(w.plan_args.text(),'{"crew":{},"expedition":{}}')
            w.plan_search.setText('/joint-save')
            self.assertEqual(w.plan_args.text(),'keep draft arguments')
            w.plan_search.setText('/operation-review')
            self.assertEqual(w.plan_args.text(),'{"crew":{},"expedition":{}}')
            w.clear_plan_drafts_button.click()
            self.assertEqual(w.plan_drafts,{})
            self.assertEqual(w.plan_args.text(),'')
            w.plan_search.setText('/joint-save');self.assertEqual(w.plan_args.text(),'')
            w.plan_search.clear();self.assertEqual(w.plan_kind.count(),len(ENTRIES))
            w.plan_category.setCurrentText('Navigation & fuel');self.assertEqual(w.plan_kind.count(),len(search(category='Navigation & fuel')))
            w.plan_category.setCurrentIndex(0);self.assertEqual(w.plan_kind.count(),len(ENTRIES))
            self.assertIn("Loadout comparisons",[w.dashboard_kind.itemText(i) for i in range(w.dashboard_kind.count())])
            self.assertIn("Custom configurations",[w.dashboard_kind.itemText(i) for i in range(w.dashboard_kind.count())])
            from sc_copilot.desktop_tools import dashboard
            import json
            for section in ('Crew readiness','Crew objectives'):
                w.dashboard_kind.setCurrentText(section)
                self.assertEqual(w.dashboard_kind.currentText(),section)
                headers,rows=dashboard(w.kb,section)
                w.render_dashboard(json.dumps([headers,rows]),section)
                self.assertEqual(w.dashboard_table.columnCount(),len(headers))
                self.assertEqual(w.dashboard_table.rowCount(),len(rows))
            w.dashboard_kind.setCurrentText('Missions')
            fixture=json.dumps([['ID','Mission','Faction','State','Reward','Minutes'],
                                [[1,'Cargo run','Example','planned',100,5],[2,'Repair ship','Example','active',200,10]]])
            generation=w.dashboard_generation
            w.render_dashboard(fixture,'Missions',generation)
            self.assertEqual(w.dashboard_count.text(),'2 of 2 loaded rows shown')
            w.dashboard_table.selectRow(0)
            w.dashboard_search.setText('REPAIR active')
            self.assertTrue(w.dashboard_table.isRowHidden(0))
            self.assertFalse(w.dashboard_table.isRowHidden(1))
            self.assertEqual(w.dashboard_count.text(),'1 of 2 loaded rows shown')
            self.assertFalse(w.dashboard_table.selectedIndexes())
            with patch('sc_copilot.desktop.QInputDialog.getItem') as dialog:
                w.change_dashboard_mission();dialog.assert_not_called()
            w.dashboard_table.selectRow(1)
            with patch('sc_copilot.desktop.QInputDialog.getItem',return_value=('completed',True)),patch.object(w,'run_job') as job:
                w.change_dashboard_mission();job.assert_called_once()
            w.dashboard_search.setText('no matches')
            self.assertEqual(w.dashboard_count.text(),'0 of 2 loaded rows shown')
            w.dashboard_search.clear()
            self.assertEqual(w.dashboard_count.text(),'2 of 2 loaded rows shown')
            w.dashboard_kind.setCurrentText('Crew objectives')
            w.dashboard_kind.setCurrentText('Missions')
            w.render_dashboard(fixture,'Missions',generation)
            self.assertEqual(w.dashboard_table.rowCount(),0)

            self.assertFalse(w.neural_enabled.isChecked())
            self.assertEqual(w.plan_args.text(),'')
            self.assertEqual([w.tabs.tabText(i) for i in range(w.tabs.count())],['Command deck','Operations','Settings','Diagnostics','Knowledge','Loadout','Outfit','3D view','Planner','Dashboards','Voice Training','Performance'])
            from sc_copilot.configuration_qt import ConfigurationEditor
            ed=ConfigurationEditor(w.kb,w);ed.port.setText('root');ed.add(False);ed.port.setText('child');ed.add(True)
            self.assertEqual(ed.manifest()[0]['children'][0]['port'],'child');ed.remove();self.assertEqual(ed.manifest()[0]['children'],[]);ed.close()
            import json
            snapshot=Path(d)/'picker.json';snapshot.write_text(json.dumps({'ships':[{'name':'Picker','version':'v','ports':[{'name':'shield','type':'Shield','editable':True,'sizes':{'min':1,'max':1},'compatible_types':[{'type':'Shield'}],'port_tags':[],'equipped_item_uuid':'A'}]}], 'items_Shield':[{'name':'A','uuid':'A','type':'Shield','version':'v','size':1,'required_tags':[]}]}))
            w.kb.ingest(snapshot);ed=ConfigurationEditor(w.kb,w);ed.ship.setText('Picker')
            with patch('sc_copilot.configuration_qt.QInputDialog.getItem',side_effect=[('shield',True),('Shield',True),('A — uuid:A (stock)',True)]):ed.pick(False)
            self.assertEqual(ed.manifest(),[]);self.assertEqual(ed.item.text(),'uuid:A');ed.add(False);ed.check();self.assertIn('1 explicitly checked',ed.result.toPlainText());ed.close()
            from PySide6.QtCore import QEventLoop,QTimer
            import threading
            started=threading.Event(); release=threading.Event(); results=[]
            def work():
                started.set();release.wait(2);return 'done'
            self.assertTrue(w.run_job(work,results.append));self.assertTrue(started.wait(1))
            w.question.setText('keep this question');w.ask();self.assertEqual(w.queued_question,'keep this question');self.assertEqual(w.question.text(),'')
            w.queued_question=None;w.question.setText('keep this question')   # queued sending is covered in its own test
            self.assertFalse(w.run_job(lambda:'unexpected'))
            w.clear();self.assertIn('Finish active operations',w.voice_status.text())
            w.run_command('/help');self.assertEqual(w.question.text(),'keep this question')
            self.assertFalse(hasattr(w,'peer_workers'))
            release.set();loop=QEventLoop();poll=QTimer();poll.setInterval(10)
            poll.timeout.connect(lambda:loop.quit() if w.worker is None else None);poll.start();QTimer.singleShot(3000,loop.quit);loop.exec();poll.stop()
            self.assertIsNone(w.worker);self.assertEqual(results,['done'])
            w.close(); app.processEvents()

    def test_setup_local_ai_flow(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication,QMessageBox
        from sc_copilot import desktop,ai_setup
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d, patch.object(desktop,'DATA',Path(d)):
            w=desktop.Window()
            sync=lambda op,cb=None:(cb or w.output.appendPlainText)(op()) or True
            self.assertTrue(w.dedicated_gpu.isChecked())   # on by default (owner request 2026-12-20)
            from sc_copilot.settings import load
            self.assertTrue(load(Path(d)/'desktop-settings.json')['ai_gpu_default_applied'])
            w.dedicated_gpu.setChecked(False)
            seen=[]
            def fake_check(model,dedicated=False):seen.append(dedicated);return ready
            missing=ai_setup.Check('qwen2.5:3b',running=True,steps=[(True,'Ollama is running.'),(False,'Download the model')])
            ready=ai_setup.Check('qwen2.5:3b',running=True,model_installed=True,steps=[(True,'qwen2.5:3b is installed.')])
            no=QMessageBox.StandardButton.No
            with patch.object(w,'run_job',side_effect=sync),patch('sc_copilot.desktop.QMessageBox.question',return_value=no) as ask:
                with patch('sc_copilot.ai_setup.check',side_effect=fake_check):
                    w.setup_local_ai(quiet=True);self.assertNotIn('Local AI setup',w.output.toPlainText())
                    w.dedicated_gpu.setChecked(True);w.setup_local_ai(quiet=True);self.assertEqual(seen,[False,True])
                with patch('sc_copilot.ai_setup.check',return_value=missing):
                    w.setup_local_ai(quiet=True);self.assertIn('Set up local AI walks you through',w.output.toPlainText())
                    with patch('sc_copilot.ai_setup.pull') as pull:
                        w.offer_model_download('qwen2.5:3b');pull.assert_not_called()
                    self.assertIn('No download started',w.output.toPlainText())
                with patch('sc_copilot.ai_setup.test_reply') as reply:
                    w.offer_test_reply('qwen2.5:3b');reply.assert_not_called()
                self.assertEqual(ask.call_count,2)
            w.close();app.processEvents()

    def test_auto_whisper_selects_or_downloads_base_en(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop,whisper_setup
        from sc_copilot.settings import load
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d, patch.object(desktop,'DATA',Path(d)):
            w=desktop.Window()
            w.whisper_auto.setChecked(False);self.assertFalse(w.auto_whisper());w.whisper_auto.setChecked(True)
            done=Path(d)/'downloaded';calls=[]
            def fake_run(data,name,report=None,cancel=None):
                calls.append((name,cancel is not None));report('Downloading Whisper base.en: 25 MB');return 'WHISPER_OK '+str(done)
            with patch.object(whisper_setup,'run',fake_run):
                self.assertTrue(w.auto_whisper());self.assertFalse(w.auto_whisper())   # one download at a time
                self.assertTrue(w.whisper_worker.wait(5000))
                for _ in range(20):app.processEvents()
            self.assertEqual(calls,[('base.en',True)]);self.assertIsNone(w.whisper_worker)
            self.assertEqual(w.whisper_path.text(),str(done));self.assertEqual(load(w.settings_path)['whisper_path'],str(done))
            self.assertFalse(w.auto_whisper())   # a folder is set now
            # Already downloaded: selected straight away, nothing fetched.
            w.whisper_path.setText('');root=Path(d)/'whisper'/'base.en';root.mkdir(parents=True)
            for n in ('model.bin','config.json','tokenizer.json'):(root/n).write_bytes(b'x')
            with patch.object(whisper_setup,'run',side_effect=AssertionError('no download')):self.assertTrue(w.auto_whisper())
            self.assertEqual(w.whisper_path.text(),str(root))
            w.auto_whisper_done('Whisper download failed: HTTP 404. Nothing was changed.')
            self.assertIn('Download Whisper model',w.output.toPlainText())
            w.close()

    def test_copilot_mode_and_voice_shortcuts(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication,QMessageBox
        from sc_copilot import desktop
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d, patch.object(desktop,'DATA',Path(d)):
            w=desktop.Window()
            # Voice on by default: co-pilot mode starts without its confirmation dialog, and the setting can opt out.
            self.assertTrue(w.speak_replies.isChecked() and w.copilot_on_launch.isChecked())
            with patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.No) as asked:
                self.assertTrue(w.start_copilot_on_launch())
            asked.assert_not_called();self.assertTrue(w.tray_wake.isChecked() and w.followup_voice.isChecked() and w.speak_alerts.isChecked())
            self.assertTrue(w.copilot_button.isChecked());self.assertIn('started automatically',w.output.toPlainText())
            self.assertFalse(w.start_copilot_on_launch())
            w.copilot_button.setChecked(False);w.copilot_on_launch.setChecked(False);self.assertFalse(w.start_copilot_on_launch())
            # Without telemetry, status questions say so; shortcuts still work.
            self.assertIn('no live telemetry',w.copilot_route('how is my fuel')[1])
            self.assertEqual(w.copilot_route('tell me a rumor about Aberdeen'),('ask','/rumor aberdeen'))
            self.assertIn('debrief',w.copilot_route('session recap')[1].lower())
            self.assertEqual(w.copilot_route('session recap','voice'),('reply','No session, combat or travel to report yet.'))
            self.assertIn('No session in progress',w.copilot_route('/session')[1])
            w.live_state.update({'actor_uec_balance':1000},100.0);w.live_state.update({'actor_uec_balance':1500},101.0)
            self.assertIn('Earned 500 aUEC',w.copilot_route('session recap')[1])
            self.assertTrue(w.copilot_route('session recap','voice')[1].startswith('Session recap. You played 0 minutes, earned 500'))
            reply=w.copilot_route('/session-end','voice')[1]
            self.assertTrue(reply.startswith('Session recap.'));self.assertTrue((Path(d)/'session_log.json').exists())
            self.assertIn('1 saved sessions',w.copilot_route('/session-log')[1])
            self.assertIsNone(w.copilot_route('what ship should I buy'))
            # Trade route helper: answered locally from saved prices; without telemetry it asks for the place.
            self.assertIn('do not know where you are',w.copilot_route('best run from here with 96 SCU','voice')[1])
            self.assertIn('no saved commodity prices',w.copilot_route('best trade route from Area18 with 96 SCU')[1])
            self.assertEqual(w.situation_args(),{'situation':'','heads_up':()})
            before=[b.isChecked() for b in (w.speak_replies,w.speak_alerts,w.tray_wake,w.followup_voice)]
            with patch('sc_copilot.desktop.QMessageBox.question',return_value=QMessageBox.StandardButton.No):
                w.copilot_button.setChecked(True)
            self.assertFalse(w.copilot_button.isChecked());self.assertIsNone(w.copilot_saved)
            with patch('sc_copilot.desktop.QMessageBox.question',return_value=QMessageBox.StandardButton.Yes):
                w.copilot_button.setChecked(True)
            self.assertTrue(all(b.isChecked() for b in (w.speak_replies,w.speak_alerts,w.tray_wake,w.followup_voice)))
            self.assertTrue(w.copilot_timer.isActive());self.assertIn('Co-pilot mode on',w.output.toPlainText())
            w.copilot_button.setChecked(False)
            self.assertEqual([b.isChecked() for b in (w.speak_replies,w.speak_alerts,w.tray_wake,w.followup_voice)],before)
            self.assertFalse(w.copilot_timer.isActive())
            w.close();app.processEvents()

    def test_question_during_long_job_is_queued_visibly_then_sent(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from unittest.mock import MagicMock
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d, patch.object(desktop,'DATA',Path(d)):
            w=desktop.Window()
            w.worker=MagicMock();w.job_label='Knowledge acquisition'
            w.question.setText('what is a Gladius');w.ask()
            text=w.output.toPlainText()
            self.assertIn('You: what is a Gladius',text);self.assertIn('Waiting: Knowledge acquisition is still running',text)
            self.assertEqual(w.question.text(),'');self.assertEqual(w.queued_question,'what is a Gladius')
            w.question.setText('second');w.ask();self.assertIn('earlier queued question was replaced',w.output.toPlainText())
            with patch.object(w,'ask') as asked:
                w.enable();app.processEvents()
                asked.assert_called_once();self.assertEqual(w.question.text(),'second')
            self.assertIsNone(w.queued_question);self.assertIsNone(w.job_label)
            # New text typed meanwhile wins over the queued one.
            w.question.clear();w.worker=MagicMock();w.question.setText('queued');w.ask();w.question.setText('typed later')
            with patch.object(w,'ask') as asked:
                w.enable();app.processEvents();asked.assert_not_called()
            self.assertIn('Queued question not sent',w.output.toPlainText())
            w.close();app.processEvents()

    def test_voice_review_cancelled_during_dialog(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d, patch.object(desktop,'DATA',Path(d)):
            w=desktop.Window();w.show()
            w.question.setText('keep draft')
            token=w.transcript_gate.generation
            def cancel(*args):
                w.disarm_conversation()
                return 'stale transcript',True
            with patch('sc_copilot.desktop.QInputDialog.getMultiLineText',side_effect=cancel):
                self.assertFalse(w.review_voice_text('original',token=token))
            self.assertEqual(w.question.text(),'keep draft')
            w.close();app.processEvents()

    def test_voice_rule_approval_cancelled_during_dialog(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication,QMessageBox
        from sc_copilot import desktop
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d, patch.object(desktop,'DATA',Path(d)):
            w=desktop.Window();w.show()
            def cancel(*args):
                w.disarm_conversation()
                return QMessageBox.StandardButton.Yes
            with patch('sc_copilot.desktop.QMessageBox.question',side_effect=cancel):
                w.approve_voice_rule('Gladys','Gladius')
            self.assertEqual(w.voice_rules,[])
            w.close();app.processEvents()

    def test_voice_capture_blocked_when_prior_audio_not_stopped(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d, patch.object(desktop,'DATA',Path(d)):
            w=desktop.Window();w.show();w.whisper_path.setText('local model')
            with patch.object(w,'stop_wake',return_value=False),patch.object(w.recorder,'start') as start:
                w.begin_recording();start.assert_not_called()
            with patch.object(w,'stop_speech',return_value=False),patch.object(w.recorder,'start') as start:
                w.begin_recording();start.assert_not_called()
                w.start_noise_calibration();start.assert_not_called()
            self.assertIsNone(w.recorder.stream)
            w.close();app.processEvents()

    def test_shutdown_drains_workers_without_restarting_operations(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        import threading,time
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d, patch.object(desktop,'DATA',Path(d)):
            w=desktop.Window();w.show()
            entered=threading.Event();release=threading.Event();results=[]
            def work():
                entered.set()
                release.wait(5)
                return 'completed'
            try:
                self.assertTrue(w.run_job(work,results.append))
                self.assertTrue(entered.wait(1))
                w.resource_timer.start()
                w.reminder_timer.start()
                self.assertFalse(w.close())
                self.assertTrue(w.closing)
                self.assertFalse(w.resource_timer.isActive())
                self.assertFalse(w.reminder_timer.isActive())
                self.assertFalse(w.run_job(lambda:'unexpected'))
                self.assertFalse(w.idle_for_maintenance())
                with patch.object(w.recorder,'start') as start:
                    w.begin_recording();start.assert_not_called()
                w.sample_resources();w.check_local_reminders()
                self.assertIsNone(w.resource_worker)
                self.assertIsNone(w.reminder_worker)
            finally:
                release.set()
                deadline=time.monotonic()+5
                while (w.worker is not None or w.isVisible()) and time.monotonic()<deadline:
                    app.processEvents()
                    time.sleep(.01)
            self.assertIsNone(w.worker)
            self.assertFalse(w.isVisible())
            self.assertFalse(w.shutdown_timer.isActive())
            self.assertEqual(results,[])

    def test_worker_releases_operation_reference(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot.desktop import Worker
        app=QApplication.instance() or QApplication([])
        for operation in (lambda:'done',lambda:1/0):
            worker=Worker(operation)
            worker.start()
            self.assertTrue(worker.wait(2000))
            self.assertIsNone(worker.operation)
            worker.deleteLater()
        app.processEvents()

    def test_bounded_display_retains_recent_output(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot.desktop import BoundedOutput
        from sc_copilot.resource_limits import MAX_DISPLAY_CHARS,MAX_DISPLAY_BLOCKS
        app=QApplication.instance() or QApplication([])
        view=BoundedOutput()
        for i in range(10):view.appendPlainText(str(i)+'x'*65000)
        self.assertLessEqual(view.document().characterCount()-1,MAX_DISPLAY_CHARS)
        self.assertTrue(view.toPlainText().endswith('x'*100))
        self.assertFalse(view.toPlainText().startswith('0'))
        view.setPlainText('x'*100000)
        self.assertIn('Display truncated',view.toPlainText())
        view.clear()
        view.appendPlainText('line\n'*(MAX_DISPLAY_BLOCKS+100)+'latest')
        self.assertLessEqual(view.document().blockCount(),MAX_DISPLAY_BLOCKS)
        self.assertTrue(view.toPlainText().endswith('latest'))
        view.close()
        app.processEvents()


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'Qt not installed')
class KnowledgeAcquisitionDisplayTests(unittest.TestCase):
    def test_acquisition_shows_start_live_progress_and_final_report(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication,QMessageBox
        from sc_copilot import desktop
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d, patch.object(desktop,'DATA',Path(d)):
            w=desktop.Window()
            try:
                def acquire(kb,progress=None,cancel=None):
                    progress('[1/2] ships: fixture ok (total 50% complete)')
                    self.assertIsNotNone(cancel)
                    return 'Completed 2/2 targets'
                with patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.Yes), \
                     patch('sc_copilot.bootstrap_knowledge.acquire',side_effect=acquire):
                    self.assertTrue(w.bootstrap_knowledge())
                    self.assertIn('Knowledge acquisition started',w.diagnostics.toPlainText())
                    # Own worker: run_job's shared worker (and the buttons it disables) stays free.
                    self.assertIsNone(w.worker)
                    self.assertIsNotNone(w.knowledge_worker)
                    w.knowledge_worker.wait(5000)
                    for _ in range(20):app.processEvents()
                text=w.diagnostics.toPlainText()
                self.assertIn('finished',text)
                self.assertIn('Completed 2/2 targets',text)
                self.assertIsNone(w.knowledge_worker)
                busy=desktop.Worker(lambda:None)
                w.knowledge_worker=busy
                with patch.object(QMessageBox,'question',side_effect=AssertionError('no prompt while busy')):
                    self.assertFalse(w.bootstrap_knowledge())
                self.assertIn('still running',w.diagnostics.toPlainText())
                w.knowledge_worker=None
            finally:
                w.close()
