import sys
import time
import threading
from PySide6.QtCore import QThread, Signal, QTimer, QProcess, Qt, QSettings, QUrl
from PySide6.QtGui import QShortcut, QKeySequence, QTextCursor, QDesktopServices
from PySide6.QtWidgets import (QApplication,QWidget,QVBoxLayout,QHBoxLayout,QBoxLayout,QGridLayout,QPlainTextEdit,QLineEdit,QPushButton,QLabel,QFileDialog,QInputDialog,QCheckBox,QTabWidget,QComboBox,QSpinBox,QFormLayout,QSystemTrayIcon,QMenu,QStyle,QMessageBox,QScrollArea,QTableWidget,QTableWidgetItem,QHeaderView,QSplitter,QSizePolicy)
from .wheel_guard import PageComboBox, PageIntegerSpinBox, ClickTabWidget
from .core import DATA, Knowledge, Ollama, answer, NoRedirect
from .intelligence import preferences, clear_preferences, PERSONAS
from .awareness import LogMonitor, discover_logs, NoticeGate, process_status
from .neural import model_for_persona
from .voice import Recorder, Transcriber, devices, speech_command, speech_request, MAX_SECONDS, wake_command, wake_request
from .settings import load, save
from .hotkey import GlobalVoiceHotkey, hold_key_down
from .delta import manifest, apply_delta
from .advanced import journal_event
from .release import VERSION, check_release, diagnostic_report, import_verified_snapshot
import json
import importlib.util
import urllib.request

class BoundedOutput(QPlainTextEdit):
    def __init__(self):
        super().__init__()
        from .resource_limits import MAX_DISPLAY_BLOCKS
        self.setMaximumBlockCount(MAX_DISPLAY_BLOCKS)
    def appendPlainText(self,text):
        from .resource_limits import display_excerpt,MAX_DISPLAY_CHARS
        super().appendPlainText(display_excerpt(text))
        excess=self.document().characterCount()-1-MAX_DISPLAY_CHARS
        if excess>0:
            cursor=QTextCursor(self.document())
            cursor.setPosition(0)
            cursor.setPosition(excess,QTextCursor.MoveMode.KeepAnchor)
            cursor.removeSelectedText()
    def appendReply(self,text):
        # Render a deliberately small Markdown subset as formatted plain text.
        # No HTML, remote resources, or clickable model-generated links.
        import re
        from .resource_limits import display_excerpt,MAX_DISPLAY_CHARS
        from PySide6.QtGui import QTextCharFormat,QFont
        cursor=QTextCursor(self.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        for line in display_excerpt(text).split('\n'):
            cursor.insertBlock()
            heading=re.match(r'^#{1,6}\s+(.+)
        from .resource_limits import display_excerpt
        super().setPlainText(display_excerpt(text))

class WrappedNote(QLabel):
    """Keep all wrapped lines visible even in a height-constrained form."""
    def __init__(self,text,parent=None):
        super().__init__(text,parent)
        self.setWordWrap(True)
        self.setAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignTop)
        self.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Minimum)
        self.setContentsMargins(0,4,0,4)
        self.fit_height()
    def fit_height(self):
        width=max(1,self.width())
        height=max(self.fontMetrics().lineSpacing()*2+8,self.heightForWidth(width))
        if self.minimumHeight()!=height:self.setMinimumHeight(height)
    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.fit_height()
    def changeEvent(self,event):
        super().changeEvent(event)
        self.fit_height()

class SettingsColumns(QScrollArea):
    """Two logical stacks on wide screens, one vertical stack on narrow screens."""
    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        page=QWidget();outer=QVBoxLayout(page)
        panel=QWidget();panel.setMaximumWidth(1600)
        self.columns=QBoxLayout(QBoxLayout.Direction.LeftToRight,panel)
        self.forms=[]
        for _ in range(2):
            stack=QWidget();form=QFormLayout(stack)
            form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
            form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
            self.columns.addWidget(stack,1,Qt.AlignmentFlag.AlignTop)
            self.forms.append(form)
        outer.addWidget(panel,0,Qt.AlignmentFlag.AlignHCenter);outer.addStretch()
        self.setWidget(page)
    def update_columns(self,width):
        # Use logical pixels and current font size rather than physical monitor resolution.
        threshold=max(950, self.fontMetrics().averageCharWidth()*145)
        direction=QBoxLayout.Direction.LeftToRight if width>=threshold else QBoxLayout.Direction.TopToBottom
        if self.columns.direction()!=direction:self.columns.setDirection(direction)
    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.update_columns(self.viewport().width())

class ResponsiveActions(QWidget):
    """Pair adjacent action buttons on wide pages; keep other controls full width."""
    def __init__(self):
        super().__init__()
        self.grid=QGridLayout(self)
        self.grid.setContentsMargins(0,0,0,0)
        self.widgets=[]
        self.wide=False
        self.grid.setColumnStretch(0,1)
        self.grid.setColumnStretch(1,1)
        self.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Preferred)
    def addWidget(self,widget):
        self.widgets.append(widget)
        self.reflow()
    def addStretch(self):
        pass
    def reflow(self):
        while self.grid.count(): self.grid.takeAt(0)
        row=col=0
        for widget in self.widgets:
            if self.wide and isinstance(widget,QPushButton):
                self.grid.addWidget(widget,row,col)
                col+=1
                if col==2: row+=1;col=0
            else:
                if col:row+=1;col=0
                self.grid.addWidget(widget,row,0,1,2)
                row+=1
        self.grid.invalidate()
    def resizeEvent(self,event):
        super().resizeEvent(event)
        longest=max((w.minimumSizeHint().width() for w in self.widgets
                     if isinstance(w,QPushButton)),default=0)
        wide=self.width()>=max(860,2*longest+self.grid.spacing()+12)
        if wide!=self.wide:
            self.wide=wide
            self.reflow()

def action_panel(page):
    outer=QVBoxLayout(page)
    actions=ResponsiveActions()
    outer.addWidget(actions)
    outer.addStretch()
    return actions

class Worker(QThread):
    done = Signal(str)
    def __init__(self, operation):
        super().__init__()
        self.operation = operation
    def run(self):
        try: result=str(self.operation())
        except Exception as exc: result=f'Operation failed: {type(exc).__name__}'
        finally: self.operation=None
        self.done.emit(result)

class Watcher(QThread):
    def __init__(self,*args,**kwargs):
        raise PermissionError('Live game log monitoring is not authorized in this build.')

class Window(QWidget):
    def __init__(self):
        super().__init__()
        from .wheel_guard import FormWheelGuard
        self.wheel_guard=FormWheelGuard(self)
        self.closing=False
        self.shutdown_timer=QTimer(self);self.shutdown_timer.setSingleShot(True);self.shutdown_timer.timeout.connect(self.close)
        self.foreground_callback=None
        self.setWindowTitle('Krypt_Stalker | '+VERSION+' preview')
        self.resize(980,720)
        self.kb = Knowledge(DATA/'knowledge.sqlite')
        self.watcher = None
        self.global_voice=GlobalVoiceHotkey()
        self.wake_deadline=0
        self.conversation_deadline=0; self.wake_capture=False; self.pending_voice=None
        from .voice_review import TranscriptGate
        self.transcript_gate=TranscriptGate();self.transcription_generation=None
        self.dialogue_queue=[]; self.dialogue_deadline=0
        self.context = 'Monitoring disabled.'
        self.log_observation=None
        from .state_transitions import Tracker
        from collections import deque
        self.transition_tracker=Tracker();self.transition_history=deque(maxlen=100)
        self.transition_timer=QTimer(self);self.transition_timer.setInterval(1000);self.transition_timer.timeout.connect(self.track_game_transitions)
        from .live_telemetry import LiveState
        self.live_state=LiveState();self.live_worker=None;self.live_stop=None
        self.live_timer=QTimer(self);self.live_timer.setInterval(1000);self.live_timer.timeout.connect(self.refresh_live_status)
        self.worker = None
        from .resource_monitor import SessionMonitor
        self.resource_monitor=SessionMonitor();self.resource_worker=None;self.resource_epoch=0
        self.resource_timer=QTimer(self);self.resource_timer.setInterval(30000);self.resource_timer.timeout.connect(self.sample_resources)
        self.pending_delta=None
        self.pending_acquisition=None;self.acquisition_repeat=0
        self.market_schedule=None;self.market_cursor=0
        self.trade_alert_config=None;self.trade_alert_seen={};self.trade_alert_session=0;self.trade_alert_due=0
        self.price_alert_config=None;self.price_alert_seen=set();self.price_alert_session=0;self.price_alert_due=0
        self.price_alert_timer=QTimer(self);self.price_alert_timer.setInterval(60000);self.price_alert_timer.timeout.connect(self.scan_price_alerts)
        self.trade_alert_timer=QTimer(self);self.trade_alert_timer.setInterval(60000);self.trade_alert_timer.timeout.connect(self.scan_trade_alerts)
        self.market_timer=QTimer(self);self.market_timer.setInterval(60000);self.market_timer.timeout.connect(self.refresh_market_when_idle)
        self.acquisition_timer=QTimer(self);self.acquisition_timer.setInterval(60000);self.acquisition_timer.timeout.connect(self.acquire_when_idle)
        self.delta_timer=QTimer(self);self.delta_timer.setInterval(2000);self.delta_timer.timeout.connect(self.apply_queued_delta)
        self.knowledge_sync_settings=QSettings(str(DATA/'knowledge-sync.ini'),QSettings.Format.IniFormat)
        self.knowledge_sync_timer=QTimer(self);self.knowledge_sync_timer.setInterval(60000);self.knowledge_sync_timer.timeout.connect(self.knowledge_sync_tick)
        self.release_settings=QSettings(str(DATA/'release-check.ini'),QSettings.Format.IniFormat)
        self.release_timer=QTimer(self);self.release_timer.setInterval(60000);self.release_timer.timeout.connect(self.release_tick)
        self.settings_path = DATA/'desktop-settings.json'
        self.sync_settings_path=DATA/'sync-presets.json'
        settings = load(self.settings_path)
        self.recorder = Recorder(); self.transcriber = Transcriber(); self.voice_worker = None
        self.training_reference=None
        from .wake_training import Trials
        self.wake_trials=Trials();self.wake_trial=None
        self.noise_capture=False;self.noise_reference=None;self.noise_device=None;self.recording_device=None
        self.voice_terms=[];self.transcription_hints=False
        self.voice_rules=[];self.transcription_rules=()
        self.training_candidates=();self.transcription_learning=False;self.transcription_adaptive=False
        self.speech = QProcess(self); self.speech.started.connect(self.send_speech)
        self.speech.errorOccurred.connect(self.speech_error)
        self.speech.finished.connect(self.speech_finished)
        self.speech_payload = b''
        self.neural = None
        self.wake=QProcess(self); self.wake.started.connect(self.send_wake); self.wake.finished.connect(self.wake_finished); self.wake.errorOccurred.connect(self.wake_error); self.wake_payload=b''; self.wake_armed=False
        self.timer = QTimer(self); self.timer.setSingleShot(True); self.timer.timeout.connect(self.finish_recording)
        self.hold_timer=QTimer(self); self.hold_timer.setInterval(40); self.hold_timer.timeout.connect(self.check_global_hold)
        from .theme import stylesheet
        self.base_style=stylesheet(13)
        self.setStyleSheet(self.base_style)
        layout = QVBoxLayout(self)
        header=QLabel('KRYPT_STALKER     ·     LOCAL OPERATIONS'); header.setStyleSheet('font-size:22px; font-weight:bold; color:#c6b1e4;'); layout.addWidget(header)
        layout.addWidget(QLabel('Unofficial fan project • Read-only game integration • Local AI'))
        self.status = QLabel(self.context); self.status.setWordWrap(True); layout.addWidget(self.status)
        self.live_deck_status=QLabel('Experimental telemetry disabled.');self.live_deck_status.setWordWrap(True);layout.addWidget(self.live_deck_status)
        tabs=ClickTabWidget(); layout.addWidget(tabs)
        chat=QWidget(); tabs.addTab(chat,'Command deck'); cl=QVBoxLayout(chat)
        self.output = BoundedOutput(); self.output.setReadOnly(True); cl.addWidget(self.output)
        self.question = QLineEdit(); self.question.setMaxLength(33000); self.question.setPlaceholderText('Ask about Star Citizen…'); cl.addWidget(self.question)
        row=QHBoxLayout(); cl.addLayout(row); self.buttons=[]
        def button(parent,name,fn,busy=True):
            b=QPushButton(name); b.clicked.connect(fn); parent.addWidget(b)
            if busy: self.buttons.append(b)
            return b
        button(row,'Ask',self.ask)
        self.ptt=QPushButton('Hold to talk'); row.addWidget(self.ptt)
        self.ptt.pressed.connect(self.begin_recording); self.ptt.released.connect(self.finish_recording)
        self.buttons.append(self.ptt)
        button(row,'Stop speech',self.stop_speech,False)
        wake_row=QHBoxLayout();cl.addLayout(wake_row)
        button(wake_row,'Arm wake phrase (60s)',self.arm_wake,False); button(wake_row,'Arm wake (10 min)',self.arm_extended_wake,False); button(wake_row,'Disarm',self.disarm_conversation,False)
        button(cl,'Hands-free conversation (10 min, opt-in)',self.start_conversation,False)
        self.conversation_timer=QTimer(self); self.conversation_timer.setInterval(1000); self.conversation_timer.timeout.connect(self.conversation_tick)
        self.dialogue_timer=QTimer(self); self.dialogue_timer.setInterval(200); self.dialogue_timer.timeout.connect(self.dialogue_tick)
        self.voice_status=QLabel('Microphone off. Voice transcription is reviewed before sending.'); self.voice_status.setWordWrap(True); layout.addWidget(self.voice_status)
        self.shortcut=QShortcut(QKeySequence('Ctrl+Return'),self); self.shortcut.activated.connect(self.toggle_recording)
        self.question.returnPressed.connect(self.ask)
        ops=QWidget(); ops_scroll=QScrollArea();ops_scroll.setWidgetResizable(True);ops_scroll.setWidget(ops);tabs.addTab(ops_scroll,'Operations'); ol=action_panel(ops)
        for label,fn in [('Game integration policy',self.integration_policy),('Import knowledge',self.import_kb),('Show hangar',lambda:self.run_command('/hangar')),('Show inventory',lambda:self.run_command('/inventory')),('Show profile',lambda:self.run_command('/profile')),('Clear memory',self.clear)]: button(ol,label,fn)
        self.alerts=QCheckBox('Display new disconnect/build notifications'); self.alerts.setChecked(settings['alerts']); self.alerts.setChecked(False);self.alerts.setEnabled(False);ol.addWidget(self.alerts)
        self.local_reminders=QCheckBox('Local manual-record reminders (session only)'); ol.addWidget(self.local_reminders)
        self.reminder_timer=QTimer(self); self.reminder_timer.setInterval(60000); self.reminder_timer.timeout.connect(self.check_local_reminders)
        self.reminder_worker=None; self.reminder_seen=set(); self.reminder_session=0
        from .notice_policy import NoticeSpeechGate
        self.notice_speech_gate=NoticeSpeechGate()
        self.local_reminders.toggled.connect(self.toggle_local_reminders)
        from .manual_awareness import ManualAwareness
        self.manual_awareness=ManualAwareness()
        button(ol,'Enter current HUD reading manually',self.enter_manual_reading)
        button(ol,'Review manual observations and priorities',self.review_manual_readings)
        button(ol,'Clear manual readings',self.clear_manual_readings)
        self.manual_alerts=QCheckBox('Announce newly entered condition warnings (session only)');ol.addWidget(self.manual_alerts)
        self.journal_enabled=QCheckBox('Record new recognized game events in local journal (session only)'); self.journal_enabled.setChecked(False);self.journal_enabled.setEnabled(False);ol.addWidget(self.journal_enabled)
        button(ol,'Show session journal',lambda:self.run_command('/journal'))
        self.legacy_overlay_opacity=settings['overlay_opacity']  # preserve old setting without creating a window
        button(ol,'Import normalized hangar JSON',self.import_hangar_file)
        button(ol,'Export session journal (JSON)',self.export_session_file)
        button(ol,'Replay historical log',self.replay_log)
        button(ol,'Review structured observation replay (JSON)',self.replay_observations)
        button(ol,'Review unified game observations',self.review_game_state)
        button(ol,'Assess current ship condition',self.review_ship_condition)
        button(ol,'Review current engineering observations',self.review_engineering_observations)
        button(ol,'Review vehicle access indicators',self.review_vehicle_access)
        button(ol,'Review current equipment observations',self.review_equipment_observations)
        button(ol,'Review current character vitals and environment',self.review_actor_observations)
        button(ol,'Review activity-specific recommendations',self.review_activity_advice)
        button(ol,'Review unified decision support',self.review_decision_support)
        self.transition_enabled=QCheckBox('Track observation transitions (session only, in memory)');self.transition_enabled.setChecked(False);self.transition_enabled.setEnabled(False);ol.addWidget(self.transition_enabled)
        self.transition_enabled.toggled.connect(self.toggle_transitions)
        button(ol,'Review recent observation transitions',self.review_transitions)
        button(ol,'Inspect trusted telemetry descriptor (offline)',self.inspect_live_schema)
        ol.addWidget(WrappedNote('Live game telemetry and automatic Game.log collection are held pending authorization. Manual context, historical replay and offline advice remain available.'))
        self.live_record=QCheckBox('Record recognized telemetry locally for this session (up to 10,000 retained observations)');self.live_record.setChecked(False);self.live_record.setEnabled(False);ol.addWidget(self.live_record)
        self.condition_alerts=QCheckBox('Experimental shield/hull change alerts and assessments (session only)');self.condition_alerts.setChecked(False);self.condition_alerts.setEnabled(False);ol.addWidget(self.condition_alerts)
        self.fuel_alerts=QCheckBox('Experimental low-fuel alerts (session only)');self.fuel_alerts.setChecked(False);self.fuel_alerts.setEnabled(False);ol.addWidget(self.fuel_alerts)
        self.engineering_alerts=QCheckBox('Experimental engineering warning alerts (session only)');self.engineering_alerts.setChecked(False);self.engineering_alerts.setEnabled(False);ol.addWidget(self.engineering_alerts)
        self.survival_alerts=QCheckBox('Experimental atmosphere warning alerts (session only)');self.survival_alerts.setChecked(False);self.survival_alerts.setEnabled(False);ol.addWidget(self.survival_alerts)
        self.gameplay_events=QCheckBox('Track experimental gameplay event receipts (session only)');self.gameplay_events.setChecked(False);self.gameplay_events.setEnabled(False);ol.addWidget(self.gameplay_events)
        button(ol,'Review gameplay event receipts',self.review_gameplay_events)
        button(ol,'Clear gameplay event receipts',self.clear_gameplay_events)
        button(ol,'Review proposed session lessons',self.review_session_lessons)
        button(ol,'Review experimental observation history',self.review_live_history)
        button(ol,'Clear experimental observation history',self.clear_live_history)
        self.live_status=QLabel('Experimental telemetry disabled.');self.live_status.setWordWrap(True);ol.addWidget(self.live_status)
        button(ol,'Synthetic replay demo',lambda:self.run_command('/demo'))
        button(ol,'Daily briefing',lambda:self.run_command('/daily-briefing'))
        ol.addStretch()
        settings_tab=QWidget();tabs.addTab(settings_tab,'Settings');settings_layout=QVBoxLayout(settings_tab)
        self.settings_sections=ClickTabWidget();settings_layout.addWidget(self.settings_sections,1)
        def section(title):
            area=SettingsColumns();self.settings_sections.addTab(area,title)
            return area.forms
        general_form,general_right=section('General');ai_form,ai_right=section('Local AI');hardware_form,hardware_right=section('Hardware');voice_form,voice_right=section('Voice');advanced_form,advanced_right=section('Advanced')
        form=ai_form
        self.model=QLineEdit(settings['model']); form.addRow('Ollama model',self.model)
        model_help=QPushButton('Copy model setup command'); model_help.clicked.connect(lambda:self.copy_model_setup()); form.addRow(model_help)
        form=voice_form
        self.whisper_path=QLineEdit(settings['whisper_path']); form.addRow('Local Whisper folder',self.whisper_path)
        pick=QPushButton('Browse model folder'); pick.clicked.connect(self.select_model); form.addRow(pick)
        self.mic=PageComboBox(); self.mic.addItem('System default',None); form.addRow('Microphone',self.mic)
        refresh=QPushButton('Refresh microphones'); refresh.clicked.connect(self.refresh_mics); form.addRow(refresh)
        self.wake_phrase=QLineEdit(settings['wake_phrase']); form.addRow('Wake phrase',self.wake_phrase)
        self.hotkey_enabled=QCheckBox('Global recording hotkey (session only)'); self.hotkey_enabled.toggled.connect(self.set_global_hotkey); form.addRow(self.hotkey_enabled)
        self.global_hold=QCheckBox('Hold F9 instead of toggling'); form.addRow(self.global_hold)
        self.tray_voice=QCheckBox('Allow background voice questions using global hotkey (session only)');form.addRow(self.tray_voice)
        self.tray_voice.toggled.connect(self.configure_tray_voice)
        self.tray_wake=QCheckBox('Allow wake-word conversation in tray (session only)');form.addRow(self.tray_wake)
        self.tray_wake.toggled.connect(self.configure_tray_wake)
        self.followup_voice=QCheckBox('Listen for one follow-up after a spoken answer (session only)');form.addRow(self.followup_voice)
        self.followup_voice.toggled.connect(self.configure_followup_voice)
        self.followup_pending=False;self.followup_expires=0;self.followup_generation=0;self.followup_playback=None;self.followup_question=None;self.followup_capture_question=None
        self.background_capture=False;self.background_pending=None;self.background_wake_deadline=0;self.background_origin=None
        command_left,command_right=section('Commands')
        self.voice_command_keys={}
        from .game_input_policy import GROUPS
        for index,(group,phrases) in enumerate(GROUPS.items()):
            target=command_left if index==0 else command_right
            target.addRow(WrappedNote(group))
            for phrase in phrases:
                field=QLineEdit(settings['voice_command_keys'].get(phrase,''));field.setMaxLength(40);field.setPlaceholderText('e.g. SHIFT+N (preview only)');self.voice_command_keys[phrase]=field;target.addRow(phrase,field)
        command_left.addRow(WrappedNote('No game input backend is installed. Configure your own keybinds and use Save settings to retain them. One key or modifier chord only, no sequences.'))
        self.command_practice=QLineEdit();self.command_practice.setMaxLength(200);self.command_practice.setPlaceholderText('Type an exact command phrase')
        command_left.addRow('Recognition practice',self.command_practice)
        practice_button=QPushButton('Preview command');practice_button.clicked.connect(self.practice_voice_command);command_left.addRow(practice_button)
        self.command_practice_result=WrappedNote('Preview only; no input is sent.');command_left.addRow(self.command_practice_result)
        form=voice_right
        self.voice=QLineEdit(settings['voice']); self.voice.setPlaceholderText('Blank = Windows default'); form.addRow('Installed Windows voice',self.voice)
        form=advanced_form
        self.neural_enabled=QCheckBox('Enable trusted local Piper executable (session only)'); form.addRow(self.neural_enabled)
        self.neural_enabled.toggled.connect(lambda _:self.stop_speech())
        self.piper_executable=QLineEdit(settings['piper_executable']); self.piper_executable.setReadOnly(True); form.addRow('Piper executable',self.piper_executable)
        piper_pick=QPushButton('Choose trusted piper.exe'); piper_pick.clicked.connect(self.select_piper); form.addRow(piper_pick)
        self.piper_model=QLineEdit(settings['piper_model']); form.addRow('Default neural .onnx voice',self.piper_model)
        form=advanced_right
        self.piper_personas={}
        for name in PERSONAS:
            field=QLineEdit(settings['piper_'+name]); field.setPlaceholderText('Optional local .onnx path'); self.piper_personas[name]=field; form.addRow(name.title()+' neural voice',field)
        self.audio_output=PageComboBox(); self.audio_output.addItem('System default',None); form.addRow('Neural audio output',self.audio_output)
        refresh_audio=QPushButton('Refresh output devices'); refresh_audio.clicked.connect(self.refresh_outputs); form.addRow(refresh_audio)
        form=voice_right
        self.rate=PageIntegerSpinBox(); self.rate.setRange(-10,10); self.rate.setValue(settings['rate']); form.addRow('Speech speed',self.rate)
        self.volume=PageIntegerSpinBox(); self.volume.setRange(0,100); self.volume.setValue(settings['volume']); form.addRow('Volume',self.volume)
        self.speak_replies=QCheckBox('Speak AI/advisor replies'); self.speak_replies.setChecked(settings['speak_replies']); form.addRow(self.speak_replies)
        self.speak_alerts=QCheckBox('Speak advisory alerts (30s cooldown)'); self.speak_alerts.setChecked(settings['speak_alerts']); form.addRow(self.speak_alerts)
        self.tray_alerts=QCheckBox('Allow spoken local reminders in tray (session only)');form.addRow(self.tray_alerts)
        diagnostic=QPushButton('Check voice configuration (no recording or playback)');diagnostic.clicked.connect(self.check_voice_configuration);form.addRow(diagnostic);self.buttons.append(diagnostic)
        test=QPushButton('Test voice'); test.clicked.connect(self.personality_sample); form.addRow(test)
        pilot_sample=QPushButton('Crew demo — pilot (balanced voice)'); pilot_sample.clicked.connect(lambda:self.speak('Pilot: Confirm ready for departure.',persona='balanced')); form.addRow(pilot_sample)
        gunner_sample=QPushButton('Crew demo — gunner (military voice)'); gunner_sample.clicked.connect(lambda:self.speak('Gunner: Station check complete in this demo.',persona='military')); form.addRow(gunner_sample)
        dialogue=QPushButton('Play sequential pilot / gunner demo'); dialogue.clicked.connect(self.start_dialogue); form.addRow(dialogue)
        crew_brief=QPushButton('Speak recorded crew readiness briefing'); crew_brief.clicked.connect(self.start_crew_briefing); form.addRow(crew_brief)
        form=general_form
        profile=preferences(self.kb)
        self.persona=PageComboBox(); self.persona.addItems(list(PERSONAS)); self.persona.setCurrentText(profile.get('persona','balanced')); form.addRow('Personality',self.persona)
        self.verbosity_fields={}
        for key,title in [('verbosity','Written AI verbosity'),('speech_verbosity','Spoken reply verbosity')]:
            field=PageComboBox();field.addItems(['low','medium','high']);field.setCurrentText(profile.get(key,'medium'))
            self.verbosity_fields[key]=field;form.addRow(title,field)
        self.verbosity_note=WrappedNote('Written verbosity guides conversational AI within its performance budget.\nSpoken replies: Low 400, Medium 1200, High 2000 characters. Full reports stay in text. Alerts are unchanged.');form.addRow(self.verbosity_note)
        form=ai_right
        self.model_tools=QCheckBox('Allow up to 3 read-only advisors'); self.model_tools.setChecked(profile.get('tools')=='on'); form.addRow(self.model_tools)
        self.older_memory=QCheckBox('Retrieve relevant older local conversations'); self.older_memory.setChecked(profile.get('memory')=='on'); form.addRow(self.older_memory)
        form=general_right
        self.private_conversation=QCheckBox('Private mode (no history or retrieval)');self.private_conversation.setChecked(profile.get('private')=='on');form.addRow(self.private_conversation)
        form=advanced_form
        self.advanced_preferences={}
        for key,caption in [('semantic','Local semantic reranking (Balanced/Quality)'),('vector','Persistent vector search (Quality)'),('adaptive','Adaptive RAM and CPU protection'),('gpu_guard','Sample NVIDIA GPU pressure (adaptive)')]:
            field=QCheckBox(caption);field.setChecked(profile.get(key)=='on');form.addRow(field);self.advanced_preferences[key]=field
        form=ai_form
        self.performance=PageComboBox(); self.performance.addItems(['light','balanced','quality','deep','offline']); self.performance.setCurrentText(profile.get('performance','light')); form.addRow('Performance ceiling / manual mode',self.performance)
        form=hardware_form
        from .model_policy import DEFAULTS as policy_defaults
        self.workload=PageComboBox();self.workload.addItems(['manual','gameplay','desktop']);self.workload.setCurrentText(profile.get('workload','manual'));form.addRow('Model selection policy',self.workload)
        self.resource_fields={}
        for key,caption,lo,hi in [('ram_reserve','Reserve available RAM (GiB)',2,128),('vram_total','Selected GPU nominal VRAM (GiB)',1,128),('vram_reserve','Reserve GPU memory (GiB)',0,96),('cpu_threads','Managed inference CPU threads',1,32),('gpu_layers','GPU layers (-1 automatic, 0 CPU only)',-1,128)]:
            field=PageIntegerSpinBox();field.setRange(lo,hi);field.setValue(int(profile.get(key,policy_defaults[key])));form.addRow(caption,field);self.resource_fields[key]=field
        form=hardware_right
        self.gpu_adapter=QLineEdit(profile.get('gpu_adapter',''));self.gpu_adapter.setMaxLength(64);form.addRow('WDDM adapter LUID (recheck after reboot)',self.gpu_adapter)
        self.hybrid=QCheckBox('Allow CPU/hybrid in desktop mode');self.hybrid.setChecked(profile.get('hybrid')=='on');form.addRow(self.hybrid)
        self.gpu_bound=QCheckBox('Ollama adapter independently verified');self.gpu_bound.setChecked(profile.get('gpu_bound')=='on');self.gpu_bound.setToolTip('Confirm only after independently verifying server-side Ollama device selection.');form.addRow(self.gpu_bound)
        self.gpu_adapter.textChanged.connect(lambda _:self.gpu_bound.setChecked(False))
        form=general_right
        form.addRow(WrappedNote('Standalone companion: no in-game overlay or injected game inputs.'))
        self.ui_font_size=PageIntegerSpinBox();self.ui_font_size.setRange(13,22);self.ui_font_size.setValue(settings.get('ui_font_size',15));form.addRow('Interface text size (px)',self.ui_font_size)
        self.ui_font_size.valueChanged.connect(self.apply_ui_font)
        self.apply_ui_font(self.ui_font_size.value())
        form=voice_right
        settings_note=WrappedNote('Windows speech uses the default device; optional neural speech supports selected output. Ctrl+Enter toggles recording within this app.');form.addRow(settings_note)
        settings_footer=QHBoxLayout();settings_layout.addLayout(settings_footer)
        footer_note=QLabel('Save applies all sections.');footer_note.setWordWrap(True);settings_footer.addWidget(footer_note,1)
        self.save_settings_button=QPushButton('Save settings');self.save_settings_button.clicked.connect(self.save_settings);settings_footer.addWidget(self.save_settings_button)
        diagnostics_page=QWidget();tabs.addTab(diagnostics_page,'Diagnostics')
        diagnostics_layout=QVBoxLayout(diagnostics_page)
        self.diagnostics_splitter=QSplitter(Qt.Orientation.Vertical);self.diagnostics_splitter.setChildrenCollapsible(False);self.diagnostics_splitter.setHandleWidth(10)
        diagnostics_layout.addWidget(self.diagnostics_splitter,1)
        self.diagnostics=BoundedOutput();self.diagnostics.setReadOnly(True);self.diagnostics.setMinimumHeight(300)
        self.diagnostics_splitter.addWidget(self.diagnostics)
        diag=QWidget();self.diagnostics_actions=QScrollArea();self.diagnostics_actions.setWidgetResizable(True);self.diagnostics_actions.setWidget(diag)
        self.diagnostics_actions.setMinimumHeight(90);self.diagnostics_splitter.addWidget(self.diagnostics_actions);dl=action_panel(diag)
        self.diagnostics_splitter.setStretchFactor(0,3);self.diagnostics_splitter.setStretchFactor(1,2)
        self.diagnostics_splitter.setSizes([420,240])
        button(dl,'Guided setup / readiness checklist',self.show_setup)
        button(dl,'Acquire initial knowledge / refresh (internet)',self.bootstrap_knowledge)
        button(dl,'Enable persistent automatic knowledge sync',self.enable_knowledge_sync)
        button(dl,'Disable automatic knowledge sync',self.disable_knowledge_sync,False)
        button(dl,'Show comprehensive local knowledge coverage',self.knowledge_sync_status)
        button(dl,'Review acquired patch-note references',self.patch_note_status)
        button(dl,'Refresh diagnostics',self.check_health)
        button(dl,'Export privacy-minimal diagnostics',self.export_diagnostics)
        button(dl,'Check for stable app release (internet)',lambda:self.run_job(check_release,self.release_result))
        self.release_optin=QCheckBox('Check for stable app releases daily while idle (internet)')
        self.release_optin.setChecked(self.release_settings.value('enabled','no')=='yes')
        self.release_optin.toggled.connect(self.configure_release_checks);dl.addWidget(self.release_optin)
        self.release_notice=QLabel('Stable release status: not checked this session.');self.release_notice.setWordWrap(True);dl.addWidget(self.release_notice)
        button(dl,'Open official release page',self.open_release_page)
        button(dl,'Preview verified snapshot (no changes)',self.preview_snapshot)
        button(dl,'Import verified knowledge update (creates recovery copy)',self.verified_import)
        button(dl,'Download verified HTTPS snapshot',self.download_knowledge)
        button(dl,'Check selected local model',self.check_model)
        button(dl,'Export category fingerprints',self.export_manifest)
        button(dl,'Preview verified category delta (no changes)',self.preview_delta)
        button(dl,'Apply verified category delta',self.verified_delta)
        button(dl,'Queue one approved delta for idle application',self.queue_delta)
        button(dl,'Cancel queued delta',self.cancel_delta)
        button(dl,'Roll back latest category update',self.rollback_knowledge)
        button(dl,'Show knowledge update history',lambda:self.run_command('/update-history'))
        button(dl,'Export commodity / lore metadata index (internet)',self.export_metadata_index)
        button(dl,'Install offline creature and NPC starter index',self.install_lifeform_starter)
        button(dl,'Fetch creature and NPC indexes for review (internet)',self.export_lifeform_index)
        button(dl,'Wiki detail coverage (offline)',self.provider_detail_coverage)
        button(dl,'Export selected Wiki details (internet)',self.export_provider_details)
        button(dl,'Export next missing detail batch (internet)',lambda:self.export_provider_details(next_batch=True))
        button(dl,'Probe Wiki and UEX connectivity (internet)',self.probe_providers)
        self.patch_schedule=QCheckBox('Check provider patch periodically while app is open (session only)'); dl.addWidget(self.patch_schedule)
        self.patch_interval=PageIntegerSpinBox(); self.patch_interval.setRange(1,168); self.patch_interval.setValue(24); self.patch_interval.setSuffix(' hours'); dl.addWidget(self.patch_interval)
        self.patch_timer=QTimer(self); self.patch_timer.setInterval(60000); self.patch_timer.timeout.connect(self.scheduled_patch_check); self.next_patch_check=0.0
        self.patch_schedule.toggled.connect(self.toggle_patch_schedule)
        button(dl,'Export Wiki category patch update (internet)',self.export_wiki_update)
        button(dl,'Schedule one reviewed Wiki acquisition (internet)',self.schedule_acquisition)
        button(dl,'Schedule recurring reviewed Wiki acquisition (internet)',lambda:self.schedule_acquisition(recurring=True))
        button(dl,'Schedule automatic additive patch updates (internet)',lambda:self.schedule_acquisition(recurring=True,automatic_apply=True))
        button(dl,'Cancel scheduled acquisition',self.cancel_acquisition)
        button(dl,'Schedule recurring UEX cache refresh (internet)',self.schedule_market)
        button(dl,'Schedule catalog-wide rotating UEX refresh (internet)',lambda:self.schedule_market(catalog=True))
        button(dl,'Cancel scheduled UEX refresh',self.cancel_market)
        button(dl,'Enable local trade opportunity alerts',self.configure_trade_alerts)
        button(dl,'Disable trade opportunity alerts',self.stop_trade_alerts,False)
        button(dl,'Enable local price change alerts',self.configure_price_alerts)
        button(dl,'Disable price change alerts',self.stop_price_alerts,False)
        button(dl,'Save recurring synchronization presets',self.save_sync_presets)
        button(dl,'Resume saved synchronization presets',self.resume_sync_presets)
        button(dl,'Forget saved synchronization presets',self.forget_sync_presets)
        button(dl,'Discover Wiki default patch (internet)',self.discover_patch)
        button(dl,'Check Wiki category compatibility (internet)',self.check_wiki_provider)
        button(dl,'Review verified local source reconciliation',self.propose_local_source)
        button(dl,'Review verified local lore archive',self.propose_local_archive)
        button(dl,'Audit knowledge quality',self.audit_knowledge)
        button(dl,'Show exact-patch knowledge gaps',self.show_knowledge_gaps)
        button(dl,'Export additive patch reconciliation (internet)',self.export_patch_reconciliation)
        button(dl,'Export identical duplicate reconciliation delta',self.export_reconciliation)
        planner=QWidget(); planner_scroll=QScrollArea();planner_scroll.setWidgetResizable(True);planner_scroll.setWidget(planner);tabs.addTab(planner_scroll,'Planner');pl=QFormLayout(planner);pl.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.plan_kind=PageComboBox()
        from .planner_catalog import ENTRIES, CATEGORIES, EFFECTS, search as search_planner
        self.plan_examples=[(e.title,e.verb,e.example) for e in ENTRIES]
        self.plan_search=QLineEdit(); self.plan_search.setPlaceholderText('Search operations, e.g. shield, mission, /joint'); self.plan_search.setMaxLength(100); pl.addRow('Search',self.plan_search)
        self.plan_category=PageComboBox(); self.plan_category.addItem('All categories',''); self.plan_category.addItems(CATEGORIES); pl.addRow('Category',self.plan_category)
        self.plan_filter_effect=PageComboBox(); self.plan_filter_effect.addItem('All operation types',''); self.plan_filter_effect.addItems(EFFECTS); pl.addRow('Filter operation type',self.plan_filter_effect)
        self.plan_count=QLabel();pl.addRow('Matches',self.plan_count)
        pl.addRow('Advisor',self.plan_kind)
        self.plan_args=QLineEdit(); self.plan_args.setMaxLength(33000); pl.addRow('Arguments',self.plan_args)
        self.plan_effect=QLabel(); self.plan_effect.setWordWrap(True); pl.addRow('Operation type',self.plan_effect)
        self.plan_drafts={}
        def remember_draft(value):
            entry=self.plan_kind.currentData()
            if entry is not None and entry.example:
                if value:self.plan_drafts[entry.verb]=value
                else:self.plan_drafts.pop(entry.verb,None)
        def set_example(index):
            entry=self.plan_kind.itemData(index) if index>=0 else None
            # Restore only the exact command's session draft, never another advisor's inputs.
            blocked=self.plan_args.blockSignals(True)
            try:
                self.plan_args.setText(self.plan_drafts.get(entry.verb,'') if entry and entry.example else '')
            finally:self.plan_args.blockSignals(blocked)
            self.plan_args.setPlaceholderText(entry.example if entry else 'No matching advisor'); self.plan_args.setEnabled(bool(entry and entry.example))
            self.plan_effect.setText(entry.effect if entry else 'No matching advisor')
        def clear_drafts():
            self.plan_drafts.clear()
            self.plan_args.clear()
        def filter_planner():
            old=self.plan_kind.currentData()
            category='' if self.plan_category.currentIndex()==0 else self.plan_category.currentText()
            effect='' if self.plan_filter_effect.currentIndex()==0 else self.plan_filter_effect.currentText()
            entries=search_planner(self.plan_search.text(),category,effect)
            self.plan_count.setText(f'{len(entries)} of {len(ENTRIES)} operations')
            self.plan_kind.blockSignals(True); self.plan_kind.clear()
            for entry in entries:self.plan_kind.addItem(entry.title+' — '+entry.verb,entry)
            exact=self.plan_search.text().strip().casefold()
            direct=next((e for e in entries if e.verb.casefold()==exact),None)
            if direct is not None:self.plan_kind.setCurrentIndex(entries.index(direct))
            elif old in entries:self.plan_kind.setCurrentIndex(entries.index(old))
            self.plan_kind.blockSignals(False); set_example(self.plan_kind.currentIndex())
        self.plan_args.textChanged.connect(remember_draft)
        self.plan_kind.currentIndexChanged.connect(set_example)
        self.plan_search.textChanged.connect(filter_planner); self.plan_category.currentIndexChanged.connect(filter_planner); self.plan_filter_effect.currentIndexChanged.connect(filter_planner); filter_planner()
        clear_draft_button=QPushButton('Clear all session planner drafts');clear_draft_button.clicked.connect(clear_drafts);pl.addRow(clear_draft_button);self.clear_plan_drafts_button=clear_draft_button
        planner_note=QLabel('Drafts remain in memory until cleared or the application closes. Use exact snapshot names. Enter your own measured travel times, task estimates and crew assignments; examples are format hints only. No live navigation or game actions.'); planner_note.setWordWrap(True); pl.addRow(planner_note)
        planner_actions=ResponsiveActions();pl.addRow(planner_actions)
        guided_button=QPushButton('Create simple expedition with guided fields');guided_button.clicked.connect(self.guided_expedition);planner_actions.addWidget(guided_button);self.buttons.append(guided_button)
        multi_button=QPushButton('Open multi-leg expedition editor');multi_button.clicked.connect(self.edit_expedition_graph);planner_actions.addWidget(multi_button);self.buttons.append(multi_button)
        draft_button=QPushButton('Draft expedition from description (local AI)');draft_button.clicked.connect(self.draft_expedition);planner_actions.addWidget(draft_button);self.buttons.append(draft_button)
        crew_button=QPushButton('Open crew skills and role editor');crew_button.clicked.connect(self.edit_crew_graph);planner_actions.addWidget(crew_button);self.buttons.append(crew_button)
        form_button=QPushButton('Open graphical planner form');form_button.clicked.connect(self.edit_native_planner_form);planner_actions.addWidget(form_button);self.buttons.append(form_button)
        scenario_button=QPushButton('Edit structured scenario / example');scenario_button.clicked.connect(self.edit_planner_scenario);planner_actions.addWidget(scenario_button);self.buttons.append(scenario_button)
        plan_button=QPushButton('Run planner command'); plan_button.clicked.connect(self.run_selected_plan); planner_actions.addWidget(plan_button); self.buttons.append(plan_button)
        editor_button=QPushButton('Open graphical loadout editor'); editor_button.clicked.connect(self.open_loadout_editor); planner_actions.addWidget(editor_button); self.buttons.append(editor_button)
        recursive_button=QPushButton('Open recursive equipment editor'); recursive_button.clicked.connect(self.open_recursive_editor); planner_actions.addWidget(recursive_button); self.buttons.append(recursive_button)
        dash=QWidget();dash_scroll=QScrollArea();dash_scroll.setWidgetResizable(True);dash_scroll.setWidget(dash);tabs.addTab(dash_scroll,'Dashboards');d=QVBoxLayout(dash)
        self.dashboard_kind=PageComboBox(); self.dashboard_kind.addItems(['Missions','Engineering','Pledges','Fleet','Knowledge','Loadout comparisons','Custom configurations','Crew readiness','Crew objectives','Knowledge freshness','Market freshness']); d.addWidget(self.dashboard_kind)
        self.dashboard_table=QTableWidget(0,0); self.dashboard_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers); self.dashboard_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive); d.addWidget(self.dashboard_table)
        self.dashboard_search=QLineEdit();self.dashboard_search.setMaxLength(100);self.dashboard_search.setPlaceholderText('Search loaded dashboard rows');d.addWidget(self.dashboard_search)
        self.dashboard_count=QLabel('No rows loaded');d.addWidget(self.dashboard_count)
        self.dashboard_generation=0
        self.dashboard_search.textChanged.connect(self.filter_dashboard)
        self.dashboard_status=QLabel('Local records only. Refresh after changes; use Planner for other record edits.');self.dashboard_status.setWordWrap(True);d.addWidget(self.dashboard_status)
        self.dashboard_kind.currentTextChanged.connect(self.clear_dashboard)
        self.dashboard_table.setMinimumHeight(240)
        dash_actions=ResponsiveActions();d.addWidget(dash_actions);d=dash_actions
        button(d,'Refresh selected dashboard',self.refresh_dashboard)
        button(d,'Add manual mission',self.add_dashboard_mission)
        button(d,'Compare recorded activity earnings',self.compare_activity_earnings)
        button(d,'Review operational command board',self.show_operation_board)
        button(d,'Run operational preflight',lambda:self.run_command('/operation-preflight'))
        button(d,'Review saved expedition progress',self.show_saved_expedition)
        button(d,'Change selected mission state',self.change_dashboard_mission)
        button(d,'Back up complete local database',self.backup_database)
        button(d,'Export portable desktop settings',self.backup_portable_settings)
        button(d,'Recover portable settings to separate file',self.recover_portable_settings)
        button(d,'Restore trusted local database backup',self.restore_database)
        button(d,'Verify backup without restoring',self.inspect_backup)
        button(d,'Export verified separate recovery copy',self.export_recovery_copy)
        self.integrity_schedule=QCheckBox('Check database integrity every 30 minutes when idle (session only)');d.addWidget(self.integrity_schedule)
        self.integrity_timer=QTimer(self);self.integrity_timer.setInterval(60000);self.integrity_timer.timeout.connect(self.scheduled_integrity_check);self.next_integrity_check=0.0
        self.integrity_schedule.toggled.connect(self.toggle_integrity_schedule)
        button(d,'Review integrated crew operational briefing',lambda:self.run_command('/crew-operation-briefing'))
        button(d,'Show application resource usage',self.show_performance)
        self.resource_monitor_enabled=QCheckBox('Monitor gameplay resources every 30 seconds (session only)');d.addWidget(self.resource_monitor_enabled)
        self.resource_monitor_enabled.toggled.connect(self.toggle_resource_monitor)
        self.resource_status=QLabel('Resource monitor disabled.');self.resource_status.setWordWrap(True);d.addWidget(self.resource_status)
        button(d,'Show session resource history summary',self.show_resource_summary)
        button(d,'Check local model GPU residency',self.show_model_residency)
        button(d,'Probe selected model GPU allocation',self.probe_gpu_allocation)
        button(d,'Identify and sample Windows GPU adapters',self.show_wddm)
        button(d,'Prepare dedicated AI GPU settings',self.prepare_gpu_settings)
        button(d,'Copy reviewed Vulkan configuration guidance',self.copy_vulkan_guidance)
        button(d,'Load selected installed model for one minute',lambda:self.model_lifecycle(True))
        button(d,'Unload selected installed model',lambda:self.model_lifecycle(False))
        button(d,'Compare installed 3B / 7B / 14B / 32B models',self.compare_local_models)
        button(d,'Run local AI quality diagnostic',self.evaluate_local_model)
        button(d,'Run bounded AI diagnostic session',self.run_diagnostic_session)
        button(d,'Run isolated retrieval and answer diagnostic',self.evaluate_retrieval_pipeline)
        button(d,'Benchmark local knowledge retrieval',self.benchmark_retrieval)
        button(d,'Run synthetic database stress test',self.benchmark_synthetic)
        button(d,'Run extended synthetic retrieval soak',self.benchmark_soak)
        button(d,'Show local vector index status',self.show_vector_status)
        button(d,'Build or refresh next 120 vectors',self.build_vectors)
        button(d,'Clear derived vector index',self.clear_vectors)
        from .voice_training import PHRASES
        training=QWidget(); training_scroll=QScrollArea();training_scroll.setWidgetResizable(True);training_scroll.setWidget(training);tabs.addTab(training_scroll,'Voice Training'); tl=QVBoxLayout(training)
        training_help=QLabel('Local voice practice. Select your microphone and complete local Whisper model in Settings. Compare results in quiet conditions and with normal game audio. Training recordings are never submitted as questions or saved.');training_help.setWordWrap(True);tl.addWidget(training_help)
        self.training_phrase=PageComboBox();self.training_phrase.addItems(PHRASES);tl.addWidget(self.training_phrase)
        self.voice_hints=QCheckBox('Use reviewed game vocabulary hints (session only; review voice questions before sending)');tl.addWidget(self.voice_hints)
        button(tl,'Add vocabulary from local knowledge',self.add_voice_vocabulary)
        button(tl,'Clear selected vocabulary',self.clear_voice_vocabulary)
        self.vocabulary_status=QLabel('Optional built-in game terms; no additional selected terms.');self.vocabulary_status.setWordWrap(True);tl.addWidget(self.vocabulary_status)
        self.voice_corrections=QCheckBox('Suggest reviewed text corrections (never auto-submit)');tl.addWidget(self.voice_corrections)
        button(tl,'Add transcription correction',self.add_voice_correction)
        button(tl,'Review / remove correction',self.remove_voice_correction)
        self.voice_learning=QCheckBox('Offer learning from manually edited voice transcripts (never auto-submit)');tl.addWidget(self.voice_learning)
        button(tl,'Review latest training correction candidate',self.review_training_candidate)
        self.voice_profile_status=QLabel('Unsaved session profile. No correction rules.');self.voice_profile_status.setWordWrap(True);tl.addWidget(self.voice_profile_status)
        profile_row=QHBoxLayout();tl.addLayout(profile_row)
        button(profile_row,'Save voice profile',self.save_voice_profile)
        button(profile_row,'Load voice profile',self.load_voice_profile)
        button(profile_row,'Delete voice profile',self.delete_voice_profile)
        button(tl,'Measure ambient noise (5 seconds)',self.start_noise_calibration)
        button(tl,'Clear ambient baseline',self.clear_noise_calibration)
        self.noise_status=QLabel('No ambient baseline. Remain silent during calibration.');self.noise_status.setWordWrap(True);tl.addWidget(self.noise_status)
        self.voice_adaptive=QCheckBox('Optional digital microphone gain (matching ambient baseline required; review voice questions)');tl.addWidget(self.voice_adaptive)
        self.wake_environment=PageComboBox();self.wake_environment.addItems(['quiet','gameplay']);tl.addWidget(self.wake_environment)
        button(tl,'Test wake phrase (say it once, up to 60s)',lambda:self.start_wake_trial(True))
        button(tl,'Test false activation (do not say phrase, 60s)',lambda:self.start_wake_trial(False))
        button(tl,'Cancel wake test',self.cancel_wake_trial,False)
        button(tl,'Reset wake test statistics',self.reset_wake_trials)
        self.wake_training_status=QLabel('No completed wake trials. Uses Windows default microphone and current wake phrase.');self.wake_training_status.setWordWrap(True);tl.addWidget(self.wake_training_status)
        button(tl,'Start training recording',self.start_voice_training)
        button(tl,'Stop and score recording',self.finish_voice_training,False)
        button(tl,'Cancel training recording',self.cancel_voice_training,False)
        self.training_result=BoundedOutput();self.training_result.setReadOnly(True);tl.addWidget(self.training_result)
        self.tabs=tabs
        self.tray=None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray=QSystemTrayIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon),self)
            menu=QMenu(self); self.tray_menu=menu; show=menu.addAction('Show co-pilot'); show.triggered.connect(self.showNormal)
            hide=menu.addAction('Hide to tray'); hide.triggered.connect(self.hide_to_tray)
            wake_voice=menu.addAction('Arm background wake conversation (10 min)');wake_voice.triggered.connect(self.start_background_conversation)
            stop_voice=menu.addAction('Disarm microphone');stop_voice.triggered.connect(self.disarm_conversation)
            stop_audio=menu.addAction('Interrupt AI speech');stop_audio.triggered.connect(self.interrupt_voice_reply)
            quit_action=menu.addAction('Exit'); quit_action.triggered.connect(self.close)
            self.tray.setContextMenu(menu); self.tray.activated.connect(lambda reason:self.showNormal() if reason==QSystemTrayIcon.ActivationReason.Trigger else None); self.tray.show()
        if self.knowledge_sync_settings.value('enabled','no')=='yes':self.knowledge_sync_timer.start()
        if self.release_optin.isChecked():self.release_timer.start()
        self.output.appendPlainText('Acquire initial knowledge in Diagnostics or import a trusted snapshot. Use Ollama or offline advisors. Voice is opt-in; select a local Whisper model folder under Settings. No audio is saved. /help lists commands.')

    def apply_ui_font(self,size):
        self.setStyleSheet(self.base_style.replace('font-size: 13px;',f'font-size: {size}px;'))

    def patch_note_status(self):
        from .patch_notes import report
        self.run_job(lambda:report(self.kb),self.diagnostics.setPlainText)
    def configure_release_checks(self,enabled):
        self.release_settings.setValue('enabled','yes' if enabled else 'no')
        self.release_settings.sync()
        if enabled:self.release_timer.start()
        else:self.release_timer.stop()

    def open_release_page(self):
        from .release import RELEASE_PAGE
        QDesktopServices.openUrl(QUrl(RELEASE_PAGE))

    def release_tick(self):
        if not self.release_optin.isChecked() or not self.idle_for_maintenance():return
        try:due=int(self.release_settings.value('due',0))
        except (TypeError,ValueError):due=0
        now=int(time.time())
        # Clamp an implausible future timestamp after a system clock change.
        if now<due<=now+86400:return
        self.run_job(check_release,lambda report:self.release_result(report,automatic=True))

    def release_result(self,report,automatic=False):
        from .release import newer_release_tag,release_check_delay
        tag=newer_release_tag(report)
        self.release_settings.setValue('due',int(time.time())+release_check_delay(report))
        self.release_notice.setText(report)
        if not automatic:self.diagnostics.setPlainText(report)
        if tag and tag!=self.release_settings.value('notified_tag','') and (not automatic or self.release_optin.isChecked()):
            self.output.appendPlainText('Application update available: '+tag+'. Review the official release page in Diagnostics; no installer downloaded.')
            self.release_settings.setValue('notified_tag',tag)
        self.release_settings.sync()

    def knowledge_sync_status(self):
        from .knowledge_sync import status,TARGETS,next_target,cadence,freshness_label
        enabled=self.knowledge_sync_settings.value('enabled','no')=='yes'
        cursor=self.sync_number('cursor')%len(TARGETS)
        now=int(time.time());deadlines={target:self.sync_number('due/'+target) for target in TARGETS}
        selected=next_target(deadlines,now,cursor)
        next_label=selected[1] if selected else 'no target due'
        provider_version=self.knowledge_sync_settings.value('provider_version','')
        provider_stamp=self.sync_number('provider_version_at')
        history=[]
        for target in TARGETS:
            stamp=self.sync_number('last/'+target)
            state=self.knowledge_sync_settings.value('result/'+target,'Not attempted')
            due=deadlines[target]
            success=self.sync_number('success/'+target)
            scope=self.knowledge_sync_settings.value('success_scope/'+target,'')
            evidence=freshness_label(target,now,success,scope,provider_version)
            history.append(f'{target}: {state}'+(f' at {time.strftime("%Y-%m-%d %H:%M UTC",time.gmtime(stamp))}' if 0<stamp<=now else '')+f'; interval {cadence(target)//60} min; '+('due' if due<=now else f'next attempt in {(due-now+59)//60} min')+f'; {evidence}; last successful scope: {scope or "not recorded"}'+(f' ({(now-success)//60} min ago)' if 0<success<=now else ''))
        self.run_job(lambda:f'Automatic sync: {"enabled" if enabled else "disabled"}; next eligible target: {next_label}.\nLast observed Wiki default: {provider_version or "unknown"}'+(f' ({(now-provider_stamp)//60} min ago)' if 0<provider_stamp<=now else '')+'; not verified player build.\n'+status(self.kb)+'\n\nRecent target outcomes:\n'+'\n'.join(history),self.diagnostics.setPlainText)
    def sync_number(self,key):
        try:return max(0,int(self.knowledge_sync_settings.value(key,0)))
        except (TypeError,ValueError):return 0
    def enable_knowledge_sync(self):
        if QMessageBox.question(self,'Enable persistent synchronization?',
                'While this app is visible and idle, periodically contact public Wiki and UEX sources. Import validated records, lore detail batches and market reports. Consent persists across app restarts until disabled. No game or audio access. Continue?',
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        self.knowledge_sync_settings.setValue('enabled','yes')
        self.knowledge_sync_settings.setValue('due',0)
        self.knowledge_sync_settings.sync()
        self.knowledge_sync_timer.start()
        self.diagnostics.setPlainText('Automatic knowledge sync enabled; first target starts when idle.')
    def disable_knowledge_sync(self):
        self.knowledge_sync_settings.setValue('enabled','no')
        self.knowledge_sync_settings.sync()
        self.knowledge_sync_timer.stop()
        self.diagnostics.setPlainText('Automatic sync disabled. A running target will finish safely.')
    def knowledge_sync_tick(self):
        if not self.idle_for_maintenance() or self.pending_delta is not None:return
        if self.knowledge_sync_settings.value('enabled','no')!='yes' or time.time()<self.sync_number('due'):return
        from .knowledge_sync import TARGETS,step,DETAILS,detail_recovery,next_target,outcome_delay,outcome_kind,versioned_targets
        from .refresh_coordination import coordinated
        cursor=self.sync_number('cursor')%len(TARGETS)
        market_cursor=self.sync_number('market_cursor')
        selected=next_target({t:self.sync_number('due/'+t) for t in TARGETS},int(time.time()),cursor)
        if selected is None:return
        cursor,target=selected
        result_cursor=[market_cursor]
        observed=['']
        detail_offset=self.sync_number('detail_offset/'+target)
        detail_probe=self.knowledge_sync_settings.value('detail_probe/'+target,'no')=='yes'
        self.diagnostics.setPlainText(f'Automatic knowledge sync: acquiring {target} ({cursor+1}/{len(TARGETS)}). Existing data remains available after validation.');
        def work():
            def perform():
                report,result_cursor[0]=step(self.kb,target,market_cursor,detail_offset=detail_offset,detail_probe=detail_probe,version_observed=lambda version:observed.__setitem__(0,version))
                return report
            return coordinated(self.kb,perform)
        def finished(report):
            deferred=report.startswith('Scheduled refresh deferred')
            next_cursor=(cursor+1)%len(TARGETS)
            now=int(time.time())
            if observed[0]:
                previous=self.knowledge_sync_settings.value('provider_version','')
                if previous and previous!=observed[0]:
                    for t in versioned_targets():
                        if t!=target:self.knowledge_sync_settings.setValue('due/'+t,0)
                self.knowledge_sync_settings.setValue('provider_version',observed[0])
                self.knowledge_sync_settings.setValue('provider_version_at',now)
            kind=outcome_kind(target,report)
            if kind in ('completed batch','completed acquisition'):
                self.knowledge_sync_settings.setValue('success/'+target,now)
                self.knowledge_sync_settings.setValue('success_scope/'+target,observed[0] or ('market batch' if target=='market' else 'archive'))
            self.knowledge_sync_settings.setValue('last/'+target,now)
            self.knowledge_sync_settings.setValue('result/'+target,report[:600])
            self.knowledge_sync_settings.setValue('cursor',next_cursor)
            self.knowledge_sync_settings.setValue('market_cursor',result_cursor[0])
            if target in DETAILS and not deferred:
                offset,probe=detail_recovery(detail_offset,detail_probe,report.startswith('Operation failed:'))
                self.knowledge_sync_settings.setValue('detail_offset/'+target,offset)
                self.knowledge_sync_settings.setValue('detail_probe/'+target,'yes' if probe else 'no')
            self.knowledge_sync_settings.setValue('due/'+target,int(time.time())+outcome_delay(target,report))
            self.knowledge_sync_settings.setValue('due',int(time.time())+60)
            self.knowledge_sync_settings.sync()
            self.diagnostics.setPlainText(f'Automatic sync target {target}:\n'+report)
        self.run_job(work,finished)
    def bootstrap_knowledge(self):
        from .bootstrap_knowledge import acquire
        from .refresh_coordination import coordinated
        if QMessageBox.question(self,'Acquire knowledge?',
                'Contact the public Star Citizen Wiki to collect ships, locations, missions, six equipment categories and creature/NPC indexes. Validated categories are applied individually with rollback history. Existing records are retained. No model or game access. This can take time; run again to retry failed categories.',
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        self.run_job(lambda:coordinated(self.kb,lambda:acquire(self.kb)),self.diagnostics.setPlainText)
    def show_setup(self):
        from .setup import setup_steps
        from .release import VERSION
        model=self.model.text().strip(); performance=self.performance.currentText(); whisper=self.whisper_path.text().strip(); active=self.watcher is not None
        self.tabs.setCurrentIndex(3)
        def work():
            rows=setup_steps(self.kb,model,performance,whisper,active)
            return 'Co-Pilot '+VERSION+' — setup checklist\n\n'+'\n\n'.join(name+': '+state for name,state in rows)+'\n\nNext: Diagnostics → Import verified knowledge update; Settings → choose Offline or copy model setup command; Diagnostics → Check selected local model; Operations → optional game monitoring. Save settings after changes.'
        self.run_job(work,self.diagnostics.setPlainText)
    def clear_dashboard(self):
        self.dashboard_generation+=1
        self.dashboard_table.clear(); self.dashboard_table.setRowCount(0); self.dashboard_table.setColumnCount(0)
        self.dashboard_search.clear();self.dashboard_count.setText('No rows loaded')
        self.dashboard_status.setText('Refresh to load selected local records.')
    def refresh_dashboard(self):
        from .desktop_tools import dashboard
        section=self.dashboard_kind.currentText();generation=self.dashboard_generation
        self.run_job(lambda:json.dumps(dashboard(self.kb,section),ensure_ascii=False),lambda text:self.render_dashboard(text,section,generation))
    def render_dashboard(self,text,section,generation=None):
        if section!=self.dashboard_kind.currentText() or (generation is not None and generation!=self.dashboard_generation):return
        try: headers,rows=json.loads(text)
        except (ValueError,TypeError):self.clear_dashboard();self.dashboard_status.setText(text);return
        table=self.dashboard_table;table.clear();table.setColumnCount(len(headers));table.setHorizontalHeaderLabels(headers);table.setRowCount(len(rows))
        for i,row in enumerate(rows):
            for j,value in enumerate(row):table.setItem(i,j,QTableWidgetItem(str(value)))
        table.resizeColumnsToContents();self.filter_dashboard()
        self.dashboard_status.setText('Loaded local records (maximum 1000); refresh after changes. Not live game state.')
    def filter_dashboard(self):
        from .desktop_tools import dashboard_matches
        table=self.dashboard_table;query=self.dashboard_search.text()
        table.clearSelection();table.setCurrentCell(-1,-1)
        visible=0
        for i in range(table.rowCount()):
            cells=[table.item(i,j) for j in range(table.columnCount())]
            match=dashboard_matches([cell.text() if cell is not None else '' for cell in cells],query)
            table.setRowHidden(i,not match);visible+=int(match)
        self.dashboard_count.setText(f'{visible} of {table.rowCount()} loaded rows shown')
    def compare_activity_earnings(self):
        from .activity_history import report
        version,ok=QInputDialog.getText(self,'Historical activity comparison','Exact recorded game patch:')
        if ok and version.strip():self.run_job(lambda:report(self.kb,version.strip()),self.dashboard_status.setText)

    def add_dashboard_mission(self):
        from .completion import mission_board
        args=[]
        for prompt in ('Mission name','Estimated reward (aUEC)','Estimated duration (minutes)','Faction / employer'):
            val,ok=QInputDialog.getText(self,'Add manual mission',prompt)
            if not ok:return
            args.append(val.strip())
        self.dashboard_kind.setCurrentText('Missions')
        self.run_job(lambda:mission_board(self.kb,'/mission-add',args),self.dashboard_status.setText)
    def change_dashboard_mission(self):
        from .completion import mission_board, mission_transitions
        if self.dashboard_kind.currentText()!='Missions' or self.dashboard_table.horizontalHeaderItem(0) is None or self.dashboard_table.horizontalHeaderItem(0).text()!='ID':
            self.dashboard_status.setText('Refresh the Missions dashboard and select a mission row first.');return
        row=self.dashboard_table.currentRow()
        if row<0 or self.dashboard_table.isRowHidden(row) or not any(i.row()==row for i in self.dashboard_table.selectedIndexes()):
            self.dashboard_status.setText('Select a visible mission row.');return
        ident=self.dashboard_table.item(row,0) if row>=0 else None
        state=self.dashboard_table.item(row,3) if row>=0 else None
        if ident is None or state is None:
            self.dashboard_status.setText('Select a mission row.');return
        options=mission_transitions(state.text())
        if not options:self.dashboard_status.setText('This mission is already closed.');return
        selected,ok=QInputDialog.getItem(self,'Mission state','Player-declared next state',list(options),0,False)
        mission_id=ident.text()
        if ok:self.run_job(lambda:mission_board(self.kb,'/mission-state',[mission_id,selected]),self.dashboard_status.setText)
    def backup_portable_settings(self):
        from .settings_recovery import export
        path,_=QFileDialog.getSaveFileName(self,'Export saved portable settings','portable-settings.json','JSON (*.json)')
        if path:self.run_job(lambda:export(self.settings_path,path),self.dashboard_status.setText)

    def recover_portable_settings(self):
        from .settings_recovery import recover
        source,_=QFileDialog.getOpenFileName(self,'Choose trusted portable settings backup','','JSON (*.json)')
        if not source:return
        digest,ok=QInputDialog.getText(self,'Verify backup','Expected SHA-256 from trusted backup record')
        if not ok:return
        destination,_=QFileDialog.getSaveFileName(self,'Create separate recovered settings file','recovered-settings.json','JSON (*.json)')
        if destination:self.run_job(lambda:recover(source,digest.strip(),destination,protected=self.settings_path),self.dashboard_status.setText)

    def backup_database(self):
        from .desktop_tools import backup
        path,_=QFileDialog.getSaveFileName(self,'Choose new private backup file','','SQLite (*.sqlite)')
        if path:self.run_job(lambda:backup(self.kb,path),self.dashboard_status.setText)
    def inspect_backup(self):
        from .desktop_tools import inspect_backup
        path,_=QFileDialog.getOpenFileName(self,'Verify trusted backup without restoring','','SQLite (*.sqlite)')
        if not path:return
        digest,ok=QInputDialog.getText(self,'Verify backup','Expected SHA-256 from trusted backup record')
        if ok:self.run_job(lambda:inspect_backup(self.kb,path,digest.strip()),self.dashboard_status.setText)

    def export_recovery_copy(self):
        from .desktop_tools import recovery_copy
        path,_=QFileDialog.getOpenFileName(self,'Select trusted backup','','SQLite (*.sqlite)')
        if not path:return
        digest,ok=QInputDialog.getText(self,'Verify backup','Expected SHA-256 from trusted backup record')
        if not ok:return
        destination,_=QFileDialog.getSaveFileName(self,'New separate recovery file','recovered.sqlite','SQLite (*.sqlite)')
        if destination:self.run_job(lambda:recovery_copy(self.kb,path,digest.strip(),destination),self.dashboard_status.setText)

    def toggle_integrity_schedule(self,enabled):
        if self.closing:return
        if enabled:
            self.next_integrity_check=time.monotonic()+1800
            self.integrity_timer.start()
        else:self.integrity_timer.stop()

    def scheduled_integrity_check(self):
        if not self.integrity_schedule.isChecked() or time.monotonic()<self.next_integrity_check or not self.idle_for_maintenance():return
        from .integrity import check
        if self.run_job(lambda:check(self.kb),self.dashboard_status.setText):
            self.next_integrity_check=time.monotonic()+1800

    def restore_database(self):
        if self.live_worker is not None:
            self.dashboard_status.setText('Stop telemetry before restoring a database.');return
        from .desktop_tools import restore
        path,_=QFileDialog.getOpenFileName(self,'Trusted Co-Pilot backup','','SQLite (*.sqlite)')
        if not path:return
        digest,ok=QInputDialog.getText(self,'Verify trusted backup','Expected SHA-256 from trusted backup record')
        if not ok:return
        if QMessageBox.question(self,'Restore database?','Replaces knowledge, player data and conversation history. A pre-restore backup is created. Continue?')!=QMessageBox.StandardButton.Yes:return
        if self.watcher or self.local_reminders.isChecked() or self.patch_schedule.isChecked() or self.integrity_schedule.isChecked() or self.resource_monitor_enabled.isChecked() or self.resource_worker is not None or self.reminder_worker is not None or self.pending_delta is not None or self.pending_acquisition is not None or self.market_schedule is not None or self.trade_alert_config is not None or self.price_alert_config is not None:
            self.dashboard_status.setText('Stop game/resource monitoring, reminders and scheduled patch checks before restore.');return
        self.disarm_conversation();self.run_job(lambda:restore(self.kb,path,digest.strip()),self.dashboard_status.setText)
    def show_vector_status(self):
        from .vector_index import status
        self.run_job(lambda:status(self.kb),self.dashboard_status.setText)

    def build_vectors(self):
        from .vector_index import build
        if QMessageBox.question(self,'Build local vector index?','Runs up to 120 record embeddings through the installed local model. This may consume significant CPU, RAM or GPU time. Run outside gameplay. Continue?')!=QMessageBox.StandardButton.Yes:return
        self.run_job(lambda:build(self.kb),self.dashboard_status.setText)

    def clear_vectors(self):
        from .vector_index import clear
        if QMessageBox.question(self,'Clear derived index?','Only the derived local vector index is removed. Continue?')!=QMessageBox.StandardButton.Yes:return
        self.run_job(lambda:clear(self.kb),self.dashboard_status.setText)

    def benchmark_retrieval(self):
        from .benchmarks import retrieval
        self.run_job(lambda:json.dumps(retrieval(self.kb),indent=2),self.dashboard_status.setText)

    def benchmark_soak(self):
        from .benchmarks import synthetic
        cycles,ok=QInputDialog.getInt(self,'Synthetic stability workload','Repeated four-query cycles:',100,1,1000,10)
        if not ok:return
        if QMessageBox.question(self,'Run extended workload?','Uses a temporary 20,000-row database and repeated searches. Run outside gameplay. No live knowledge changes or model inference. Continue?')!=QMessageBox.StandardButton.Yes:return
        self.run_job(lambda:json.dumps(synthetic(20000,20,soak_cycles=cycles),indent=2),self.dashboard_status.setText)

    def benchmark_synthetic(self):
        from .benchmarks import synthetic
        rows,ok=QInputDialog.getInt(self,'Synthetic database benchmark','Temporary synthetic records (no live data modified):',20000,100,50000,100)
        if not ok:return
        if QMessageBox.question(self,'Run benchmark?','Uses temporary disk space and CPU. Run outside active gameplay. No network or live knowledge changes.')!=QMessageBox.StandardButton.Yes:return
        self.run_job(lambda:json.dumps(synthetic(rows),indent=2),self.dashboard_status.setText)

    def show_wddm(self):
        from .gpu_identity import report
        self.run_job(lambda:json.dumps(report(),indent=2),self.dashboard_status.setText)

    def prepare_gpu_settings(self):
        from .gpu_identity import report
        def select(text):
            try:rows=[r for r in json.loads(text)['adapters'] if not r['software'] and r['capacity_bytes']>=4*1024**3]
            except (ValueError,TypeError,KeyError):self.dashboard_status.setText('No verified adapter inventory.');return
            if not rows:self.dashboard_status.setText('No suitable dedicated-memory adapter reported.');return
            labels=[f"{r['name']} | {r['capacity_bytes']/1024**3:.2f} GiB | {r['adapter']}" for r in rows]
            preferred=next((i for i,r in enumerate(rows) if '6700 XT' in r['name'].upper()),0)
            label,ok=QInputDialog.getItem(self,'Choose intended AI adapter','Confirm the adapter used by the Ollama server separately:',labels,preferred,False)
            if not ok:return
            row=rows[labels.index(label)]
            self.gpu_adapter.setText(row['adapter']);self.gpu_bound.setChecked(False)
            self.resource_fields['vram_total'].setValue(max(1,round(row['capacity_bytes']/1024**3)))
            self.resource_fields['vram_reserve'].setValue(2);self.resource_fields['ram_reserve'].setValue(16)
            self.resource_fields['cpu_threads'].setValue(4);self.resource_fields['gpu_layers'].setValue(-1)
            self.workload.setCurrentText('gameplay');self.performance.setCurrentText('balanced');self.hybrid.setChecked(False)
            self.dashboard_status.setText('Draft settings prepared. Verify Ollama adapter and cloud configuration, confirm GPU binding in Settings, then save. No server changes applied.')
        self.run_job(lambda:json.dumps(report()),select)

    def copy_vulkan_guidance(self):
        index,ok=QInputDialog.getInt(self,'Verified Vulkan device index','Enter the actual Vulkan index of the intended AI GPU from Ollama logs (not DXGI or Task Manager numbering):',0,0,63)
        if not ok:return
        text=('Quit Ollama from the Windows taskbar. Open Edit environment variables for your account. '
              'Set these USER environment variables:\nOLLAMA_VULKAN=1\nGGML_VK_VISIBLE_DEVICES='+str(index)+
              '\nOLLAMA_NO_CLOUD=1\nOLLAMA_HOST=127.0.0.1:11434\nRestart Ollama from Start. Verify logs show local-only operation and the intended GPU. '
              'Use ollama ps and adapter memory observations to check actual inference allocation. '
              'These are instructions only; no environment settings have been changed.')
        QApplication.clipboard().setText(text)
        self.dashboard_status.setText(text)

    def model_lifecycle(self,load):
        from .model_diagnostics import lifecycle
        model=self.model.text().strip()
        if QMessageBox.question(self,'Confirm model operation?',('Load may consume significant RAM/VRAM. ' if load else 'Unloading may interrupt another Ollama client. ')+'Use only your intended local model; verify cloud disabled. Continue?')!=QMessageBox.StandardButton.Yes:return
        self.run_job(lambda:json.dumps(lifecycle(model,load),indent=2),self.dashboard_status.setText)

    def compare_local_models(self):
        from .model_diagnostics import compare_models
        if QMessageBox.question(self,'Compare local models?','Run only outside gameplay with Ollama cloud disabled and no other inference clients. Up to 16 synthetic requests; large models may be slow and consume substantial memory. No downloads. Continue?')!=QMessageBox.StandardButton.Yes:return
        self.run_job(lambda:json.dumps(compare_models(),indent=2),self.dashboard_status.setText)

    def probe_gpu_allocation(self):
        from .model_diagnostics import probe_allocation
        model=self.model.text().strip()
        if QMessageBox.question(self,'Probe GPU allocation?','Run outside gameplay with an idle Ollama server, no other inference clients and cloud disabled. Loads one installed model (at most 8 GiB model file), measures adapter memory changes, then requests unload. Continue?')!=QMessageBox.StandardButton.Yes:return
        selected=self.gpu_adapter.text().strip()
        if not selected:
            self.dashboard_status.setText('Prepare dedicated AI GPU settings first, then probe the selected adapter.');return
        self.run_job(lambda:json.dumps(probe_allocation(model,selected=selected),indent=2),self.dashboard_status.setText)

    def show_model_residency(self):
        from .model_diagnostics import residency
        self.run_job(lambda:json.dumps(residency(),indent=2),self.dashboard_status.setText)

    def evaluate_retrieval_pipeline(self):
        from .model_diagnostics import evaluate_pipeline
        from .core import validate_local_model
        model=self.model.text().strip();mode=self.performance.currentText()
        try:validate_local_model(model)
        except ValueError as exc:self.dashboard_status.setText(str(exc));return
        if mode=='offline':self.dashboard_status.setText('Choose a local inference mode first.');return
        if QMessageBox.question(self,'Run synthetic retrieval diagnostic?','Run outside gameplay with Ollama cloud disabled. Uses three synthetic questions and a temporary database; no player records. Continue?')!=QMessageBox.StandardButton.Yes:return
        self.run_job(lambda:json.dumps(evaluate_pipeline(Ollama(model,mode)),indent=2),self.dashboard_status.setText)

    def run_diagnostic_session(self):
        from .diagnostic_session import run
        model=self.model.text().strip();mode=self.performance.currentText()
        if QMessageBox.question(self,'Run bounded AI diagnostic session?','Close the game and stop other Ollama clients. Verify cloud is disabled. Tests one installed model (maximum 8 GiB file) in Light or Balanced mode, measures local allocation, and requests unload. No player data. Continue?')!=QMessageBox.StandardButton.Yes:return
        self.run_job(lambda:json.dumps(run(model,mode),indent=2),self.dashboard_status.setText)

    def evaluate_local_model(self):
        from .model_diagnostics import run_local
        model=self.model.text().strip();mode=self.performance.currentText()
        if QMessageBox.question(self,'Run local AI diagnostic?','Four synthetic inference prompts may use significant CPU/GPU resources. Run outside gameplay. Verify Ollama cloud is disabled first. No player records used. Continue?')!=QMessageBox.StandardButton.Yes:return
        self.run_job(lambda:json.dumps(run_local(model,mode),indent=2),self.dashboard_status.setText)

    def toggle_resource_monitor(self,enabled):
        if self.closing:return
        self.resource_epoch+=1;self.resource_monitor.clear()
        if enabled:self.resource_timer.start();self.sample_resources()
        else:self.resource_timer.stop();self.resource_status.setText('Resource monitor disabled.')

    def sample_resources(self):
        if self.closing:return
        if not self.resource_monitor_enabled.isChecked() or self.resource_worker is not None or self.reminder_worker is not None or self.worker is not None or self.voice_worker is not None or self.recorder.stream is not None or self.wake_armed:return
        from .resource_monitor import collect
        profile=preferences(self.kb);epoch=self.resource_epoch
        def operation():return json.dumps(collect())
        worker=Worker(operation);self.resource_worker=worker
        def done(text):
            if self.closing or not self.resource_monitor_enabled.isChecked() or epoch!=self.resource_epoch:return
            try:
                summary=self.resource_monitor.add(json.loads(text),profile)
                self.resource_status.setText('Resource pressure: '+('normal','elevated','critical')[summary['level']]+'; '+(', '.join(summary['reasons']) or 'no current threshold exceeded')+'; '+str(summary['samples'])+' retained samples.')
            except (ValueError,TypeError,KeyError):self.resource_status.setText('Resource sample unavailable.')
        def finished():
            self.resource_worker=None;worker.deleteLater()
        worker.done.connect(done);worker.finished.connect(finished);worker.start()

    def show_resource_summary(self):
        self.dashboard_status.setText(json.dumps(self.resource_monitor.summary(),indent=2))

    def show_performance(self):
        from .desktop_tools import performance_report
        self.run_job(performance_report,self.dashboard_status.setText)

    def personality_sample(self):
        from .training import LINES
        self.speak(LINES[self.persona.currentText()])
    def replay_log(self):
        from .replay import replay_file
        path,_=QFileDialog.getOpenFileName(self,'Select historical log excerpt (no live alerts)','','Logs (*.log *.txt)')
        if path:
            self.tabs.setCurrentIndex(0); self.run_job(lambda:replay_file(path))
    def start_live_telemetry(self):
        self.integration_policy()

    def refresh_live_status(self):
        if self.live_worker is None:return
        if not self.live_worker.isRunning():
            self.live_status.setText(self.live_state.describe());self.live_deck_status.setText(self.live_status.text())
            self.output.appendPlainText(self.live_state.session_debrief())
            self.live_timer.stop();self.live_worker.deleteLater();self.live_worker=None;self.live_stop=None
            self.live_record.setChecked(False);self.live_record.setEnabled(False)
            self.condition_alerts.setChecked(False);self.condition_alerts.setEnabled(False);self.fuel_alerts.setChecked(False);self.fuel_alerts.setEnabled(False);self.engineering_alerts.setChecked(False);self.engineering_alerts.setEnabled(False);self.survival_alerts.setChecked(False);self.survival_alerts.setEnabled(False);self.gameplay_events.setChecked(False);self.gameplay_events.setEnabled(False)
            self.refresh_observation_overlay()
            return
        self.refresh_observation_overlay()
        if not self.live_stop.is_set():
            from .activity_advisor import event_advice
            receipts=self.live_state.drain_gameplay_events()
            for receipt in receipts:self.output.appendPlainText('Gameplay receipt: '+receipt.describe())
            for message in event_advice(receipts,time.monotonic()):self.output.appendPlainText('Contextual suggestion: '+message)
            from .condition_advisor import event_report
            events,telemetry,now=self.live_state.condition_batch()
            for event in events:self.output.appendPlainText('Condition notice: '+event.describe())
            assessment=event_report(events,telemetry,now)
            if assessment:self.output.appendPlainText(assessment)
            fuel_notices=self.live_state.drain_fuel_notices()
            for message in fuel_notices:self.output.appendPlainText('Fuel notice: '+message)
            engineering_notices=self.live_state.drain_engineering_notices()
            for _,message in engineering_notices:self.output.appendPlainText('Engineering notice: '+message)
            survival_notices=self.live_state.drain_survival_notices()
            for message in survival_notices:self.output.appendPlainText('Survival notice: '+message)
            from .notice_priority import select_voice
            spoken=select_voice(survival=survival_notices,engineering=engineering_notices,
                                fuel=fuel_notices,assessment=assessment,events=events)
            if spoken and self.can_speak_notice():self.speak(spoken)
        self.live_status.setText('Stopping experimental telemetry…' if self.live_stop.is_set() else self.live_state.describe());self.live_deck_status.setText(self.live_status.text())

    def stop_live_telemetry(self):
        if self.live_stop is not None:self.live_stop.set()
        self.live_state.clear('Monitoring stopped')
        self.live_status.setText('Experimental telemetry disabled.');self.live_deck_status.setText(self.live_status.text())
        if self.live_worker is not None:
            if not self.live_worker.wait(6000):
                self.live_status.setText('Telemetry still stopping; try again.');self.live_deck_status.setText(self.live_status.text());return False
            self.output.appendPlainText(self.live_state.session_debrief())
            self.live_worker.deleteLater();self.live_worker=None;self.live_stop=None
        self.live_timer.stop();self.live_record.setChecked(False);self.live_record.setEnabled(False)
        self.condition_alerts.setChecked(False);self.condition_alerts.setEnabled(False);self.fuel_alerts.setChecked(False);self.fuel_alerts.setEnabled(False);self.engineering_alerts.setChecked(False);self.engineering_alerts.setEnabled(False);self.survival_alerts.setChecked(False);self.survival_alerts.setEnabled(False);self.gameplay_events.setChecked(False);self.gameplay_events.setEnabled(False)
        self.refresh_observation_overlay()
        return True

    def review_gameplay_events(self):
        self.tabs.setCurrentIndex(0);self.output.appendPlainText(self.live_state.review_gameplay_events())

    def clear_gameplay_events(self):
        self.live_state.clear_gameplay_events();self.output.appendPlainText('Cleared retained gameplay event receipts; prior displayed messages are unchanged.')

    def review_session_lessons(self):
        if self.live_worker is not None:
            self.live_status.setText('Stop monitoring before reviewing proposed lessons.');return
        if self.worker is not None:
            self.live_status.setText('Finish the active operation before reviewing lessons.');return
        candidates=self.live_state.lesson_candidates()
        if not candidates:
            self.output.appendPlainText('No session lesson candidates meet the observation minimums.');return
        choices=[f'{i+1}. {topic}: {note}' for i,(topic,note) in enumerate(candidates)]
        choice,ok=QInputDialog.getItem(self,'Review session lesson','Choose a proposed historical lesson to review:',choices,0,False)
        if not ok or choice not in choices:return
        topic,note=candidates[choices.index(choice)]
        edited,ok=QInputDialog.getMultiLineText(self,'Edit proposed lesson','Review or edit the note (one line, maximum 500 characters):',note)
        if not ok:return
        from .operational_lessons import clean,command
        try:edited=clean(edited,500)
        except ValueError as exc:
            self.output.appendPlainText(str(exc));return
        if QMessageBox.question(self,'Save operational lesson?',f'Topic: {topic}\n\n{edited}\n\nSave this historical note locally for future opt-in retrieval?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        self.tabs.setCurrentIndex(0)
        self.run_job(lambda:command(self.kb,'/lesson-add',[topic,edited]))

    def review_live_history(self):
        from .telemetry_history import History
        history=History(self.kb)
        self.tabs.setCurrentIndex(0);self.run_job(lambda: history.recent_assessment()+'\n\n'+history.review())

    def clear_live_history(self):
        from .telemetry_history import History
        if self.live_worker is not None:
            self.live_status.setText('Stop telemetry before clearing its history.');return
        if QMessageBox.question(self,'Clear recorded telemetry?','Delete all local experimental observations? Existing backups are unaffected.',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        self.tabs.setCurrentIndex(0);self.run_job(History(self.kb).clear)

    def game_observations(self,declared=None):
        from .game_state import compose
        telemetry=self.live_state.observation() if self.live_worker is not None and self.live_stop is not None and not self.live_stop.is_set() else None
        return compose(self.log_observation if self.watcher is not None else None,telemetry,declared)

    def current_context(self):
        from .condition_advisor import report
        from .game_state import compose
        telemetry,trends,stamp=None,(),time.monotonic()
        if self.live_worker is not None and self.live_stop is not None and not self.live_stop.is_set():
            telemetry,trends,stamp=self.live_state.context_snapshot()
        state=compose(self.log_observation if self.watcher is not None else None,telemetry,now=stamp)
        from .fuel_advisor import report as fuel_report
        from .engineering_observations import report as engineering_report
        from .survival_advisor import report as survival_report
        from .activity_advisor import compact_context
        if state.telemetry_received is None:trends=()
        leading=compact_context(state)
        from .decision_support import report as decision_report
        priority=decision_report(state,compact=True)
        if priority:
            header,sep,rest=leading.partition('\n')
            leading=header+'\n'+priority+sep+rest
        if trends:leading+='\n'+'\n'.join(trends)
        from .crew_objectives import context_summary
        crew=context_summary(self.kb)
        if crew:leading+='\n'+crew
        return leading+'\n'+self.manual_awareness.report(stamp)+'\n'+state.describe()+'\n'+report(state,compact=True)+'\n'+fuel_report(state)+'\n'+engineering_report(state,compact=True)+'\n'+survival_report(state)

    def enter_manual_reading(self):
        from .manual_awareness import LABELS
        label,ok=QInputDialog.getItem(self,'Manual HUD reading','Select a reading you can currently see in game:',list(LABELS.values()),0,False)
        if not ok:return
        field=next(k for k,v in LABELS.items() if v==label)
        if field=='environment_breathable':
            value,ok=QInputDialog.getItem(self,'Manual atmosphere flag','Displayed in-game atmosphere indicator:', ['Breathable','Non-breathable','Unknown'],0,False)
            if not ok:return
            value={'Breathable':True,'Non-breathable':False,'Unknown':None}[value]
        else:
            value,ok=QInputDialog.getInt(self,'Manual HUD percentage',label+' (percent; -1 clears the reading):',-1,-1,100)
            if not ok:return
            if value==-1:value=None
        now=time.monotonic()
        self.manual_awareness.update(field,value,now)
        self.output.appendPlainText(self.manual_awareness.report(now))
        if self.manual_alerts.isChecked():
            messages=self.manual_awareness.new_warnings(now)
            if messages and self.can_speak_notice():self.speak(messages[0])
    def review_manual_readings(self):
        self.tabs.setCurrentIndex(0);self.output.appendPlainText(self.manual_awareness.report(time.monotonic()))
    def clear_manual_readings(self):
        self.manual_awareness.clear();self.output.appendPlainText('Manual HUD observations cleared.')
    def review_decision_support(self):
        from .decision_support import report
        self.tabs.setCurrentIndex(0)
        self.output.appendPlainText(report(self.game_observations())+'\n'+self.manual_awareness.report(time.monotonic()))

    def review_activity_advice(self):
        from .activity_advisor import activity
        self.tabs.setCurrentIndex(0)
        self.output.appendPlainText(activity(self.game_observations()))

    def review_actor_observations(self):
        from .actor_fields import report
        from .survival_advisor import report as survival_report
        self.tabs.setCurrentIndex(0)
        state=self.game_observations()
        self.output.appendPlainText(report(state)+'\n'+survival_report(state))

    def review_equipment_observations(self):
        from .equipment_fields import report
        self.tabs.setCurrentIndex(0)
        self.output.appendPlainText(report(self.game_observations()))

    def review_vehicle_access(self):
        from .access_observations import report
        self.tabs.setCurrentIndex(0)
        self.output.appendPlainText(report(self.game_observations()))

    def review_engineering_observations(self):
        from .engineering_observations import report
        self.tabs.setCurrentIndex(0)
        self.output.appendPlainText(report(self.game_observations()))

    def review_ship_condition(self):
        from .condition_advisor import report
        self.tabs.setCurrentIndex(0)
        from .fuel_advisor import report as fuel_report
        state=self.game_observations()
        self.output.appendPlainText(report(state)+'\n'+fuel_report(state))

    def review_game_state(self):
        from .game_state import compose
        log=self.log_observation if self.watcher is not None else None
        telemetry=self.live_state.observation() if self.live_worker is not None and self.live_stop is not None and not self.live_stop.is_set() else None
        self.tabs.setCurrentIndex(0)
        self.run_job(lambda:compose(log,telemetry,preferences(self.kb)).describe())

    def toggle_transitions(self,enabled):
        if self.closing:return
        self.transition_tracker.reset();self.transition_history.clear()
        if enabled:self.transition_timer.start()
        else:self.transition_timer.stop()
    def track_game_transitions(self):
        if not self.transition_enabled.isChecked():return
        state=self.game_observations()
        self.transition_history.extend(self.transition_tracker.update(state,time.monotonic()))
        self.refresh_observation_overlay()
    def review_transitions(self):
        self.tabs.setCurrentIndex(0)
        self.output.appendPlainText('Recent observation transitions (session only; not confirmed gameplay events):\n'+('\n'.join(e.describe() for e in self.transition_history) or 'No transitions recorded.'))
    def refresh_observation_overlay(self):
        # Retain awareness update call sites; never create an external window.
        pass

    def inspect_live_schema(self):
        from .live_telemetry import inspect_schema
        path,_=QFileDialog.getOpenFileName(self,'Select trusted descriptor for offline inspection','','Descriptor sets (*.desc *.protoset *.pb)')
        if path:
            self.tabs.setCurrentIndex(0);self.run_job(lambda:inspect_schema(path))

    def sample_live_telemetry(self):
        self.integration_policy()

    def replay_observations(self):
        from .telemetry_provider import replay_json
        path,_=QFileDialog.getOpenFileName(self,'Select historical observation file (no live alerts)','','JSON (*.json)')
        if path:
            self.tabs.setCurrentIndex(0); self.run_job(lambda:replay_json(path))
    def export_wiki_update(self):
        from .wiki_refresh import export_categories_delta
        version,ok=QInputDialog.getText(self,'Wiki category update','Exact Wiki game-version code:')
        if not ok:return
        categories,ok=QInputDialog.getText(self,'Categories','Comma-separated: ships, missions, locations, items_Shield (up to 10):')
        if not ok:return
        selected=[x.strip() for x in categories.split(',') if x.strip()]
        path,_=QFileDialog.getSaveFileName(self,'Export category update for review','wiki-delta.json','JSON (*.json)')
        if not path:return
        if QMessageBox.question(self,'Request community data?','This fetches the selected community data categories. No existing database changes; other categories may remain older. Continue?' )!=QMessageBox.StandardButton.Yes:return
        self.run_job(lambda:export_categories_delta(self.kb,selected,version.strip(),path),self.diagnostics.setPlainText)
    def export_reconciliation(self):
        from .completion import export_exact_duplicates
        category,ok=QInputDialog.getText(self,'Reconciliation','Exact category (e.g. ships):')
        if not ok:return
        path,_=QFileDialog.getSaveFileName(self,'Export proposed reconciliation','deduplicate-delta.json','JSON (*.json)')
        if path:self.run_job(lambda:export_exact_duplicates(self.kb,category,path),self.diagnostics.setPlainText)
    def show_knowledge_gaps(self):
        from .reconciliation import gaps
        version,ok=QInputDialog.getText(self,'Knowledge gaps','Exact recorded snapshot version:')
        if ok:self.run_job(lambda:gaps(self.kb,version.strip()),self.diagnostics.setPlainText)

    def export_patch_reconciliation(self):
        from .reconciliation import export
        version,ok=QInputDialog.getText(self,'Patch reconciliation','Exact Wiki game-version code:')
        if not ok:return
        categories,ok=QInputDialog.getText(self,'Patch reconciliation','Comma-separated categories (up to 10):')
        if not ok:return
        path,_=QFileDialog.getSaveFileName(self,'Export additive patch proposal','patch-reconcile.json','JSON (*.json)')
        if not path:return
        if QMessageBox.question(self,'Fetch reconciliation data?','Contact Wiki and export a reviewed proposal retaining historical versions and absent provider entities? No changes applied.')!=QMessageBox.StandardButton.Yes:return
        selected=[x.strip() for x in categories.split(',') if x.strip()]
        self.run_job(lambda:export(self.kb,selected,version.strip(),path),self.diagnostics.setPlainText)

    def audit_knowledge(self):
        from .completion import audit_text
        self.run_job(lambda:audit_text(self.kb),self.diagnostics.setPlainText)
    def toggle_patch_schedule(self,enabled):
        if self.closing:return
        if enabled:
            self.next_patch_check=0.0; self.patch_timer.start()
        else:self.patch_timer.stop()
    def scheduled_patch_check(self):
        if self.closing:return
        if not self.patch_schedule.isChecked() or time.monotonic()<self.next_patch_check or not self.idle_for_maintenance():return
        if self.worker is not None:return
        if self.wake_armed or self.recorder.stream is not None or (self.voice_worker and self.voice_worker.isRunning()):return
        self.next_patch_check=time.monotonic()+self.patch_interval.value()*3600
        self.discover_patch()
    def rollback_knowledge(self):
        from .knowledge_history import rollback_latest
        if QMessageBox.question(self,'Roll back knowledge?','Restore only the previous category records. Player records are retained. Continue?')==QMessageBox.StandardButton.Yes:
            self.run_job(lambda:rollback_latest(self.kb),self.diagnostics.setPlainText)
    def install_lifeform_starter(self):
        from .lifeform_index import export
        import tempfile
        import hashlib
        from pathlib import Path
        if QMessageBox.question(self,'Install starter index?','Add documented creature and mission-giver names locally without replacing existing entries. No internet request. Continue?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        def work():
            with tempfile.TemporaryDirectory() as folder:
                path=Path(folder)/'lifeforms.json'
                report=export(self.kb,path,offline=True)
                count=apply_delta(self.kb,path,hashlib.sha256(path.read_bytes()).hexdigest())
                return report+'\\nApplied: '+str(count)+' total replacement-category rows.'
        self.run_job(work,self.diagnostics.setPlainText)

    def export_lifeform_index(self):
        from .lifeform_index import export
        path,_=QFileDialog.getSaveFileName(self,'Export creature and NPC archive update','lifeforms-delta.json','JSON (*.json)')
        if path and QMessageBox.question(self,'Fetch public Wiki index?','Retrieve public fauna and character metadata. These are archive records, not live spawn data. Review before applying.',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)==QMessageBox.StandardButton.Yes:
            self.run_job(lambda:export(self.kb,path),self.diagnostics.setPlainText)

    def export_metadata_index(self):
        from .index_refresh import INDEXES,export_index
        category,ok=QInputDialog.getItem(self,'Provider metadata index','Index:',list(INDEXES),0,False)
        if not ok:return
        version=''
        if INDEXES[category][1]:
            version,ok=QInputDialog.getText(self,'Requested version','Exact Wiki game-version code:')
            if not ok:return
        path,_=QFileDialog.getSaveFileName(self,'Export metadata for review','metadata-delta.json','JSON (*.json)')
        if path and QMessageBox.question(self,'Download metadata?','Fetch provider metadata only; original records are retained. Continue?')==QMessageBox.StandardButton.Yes:
            self.run_job(lambda:export_index(self.kb,category,version.strip(),path),self.diagnostics.setPlainText)
    def provider_detail_coverage(self):
        from .provider_details import DETAILS,coverage_text
        category,ok=QInputDialog.getItem(self,'Local detail coverage','Detail collection:',list(DETAILS),0,False)
        if not ok:return
        version=''
        if DETAILS[category][3]:
            version,ok=QInputDialog.getText(self,'Requested version','Exact Wiki game-version code:')
            if not ok:return
        self.run_job(lambda:coverage_text(self.kb,category,version.strip()),self.diagnostics.setPlainText)
    def export_provider_details(self,next_batch=False):
        from .provider_details import DETAILS,export_details,export_next_details
        category,ok=QInputDialog.getItem(self,'Selected Wiki details','Detail collection:',list(DETAILS),0,False)
        if not ok:return
        ids=''
        if not next_batch:
            ids,ok=QInputDialog.getText(self,'Provider IDs','Exact IDs from the provider index, comma-separated (1–20):')
            if not ok:return
        version=''
        if DETAILS[category][3]:
            version,ok=QInputDialog.getText(self,'Requested version','Exact Wiki game-version code:')
            if not ok:return
        path,_=QFileDialog.getSaveFileName(self,'Export reviewed details','detail-delta.json','JSON (*.json)')
        if path and QMessageBox.question(self,'Fetch selected details?','Fetch selected public records for personal use. Credit Star Citizen Wiki API; original archives remain unchanged. Review before applying. Continue?')==QMessageBox.StandardButton.Yes:
            operation=(lambda:export_next_details(self.kb,category,version.strip(),path)) if next_batch else (lambda:export_details(self.kb,category,[x.strip() for x in ids.split(',') if x.strip()],version.strip(),path))
            self.run_job(operation,self.diagnostics.setPlainText)
    def probe_providers(self):
        from .provider_details import probe_providers
        commodity,ok=QInputDialog.getText(self,'Public API check','Commodity to request from UEX (no player records sent):',text='Gold')
        if ok and commodity.strip() and QMessageBox.question(self,'Contact public providers?','Check Wiki default version and request UEX prices for this commodity? No local records will be changed.')==QMessageBox.StandardButton.Yes:
            self.run_job(lambda:probe_providers(commodity.strip()),self.diagnostics.setPlainText)
    def check_wiki_provider(self):
        from .provider_probe import probe
        version,ok=QInputDialog.getText(self,'Wiki provider check','Exact provider game-version code:')
        if not ok:return
        category,ok=QInputDialog.getText(self,'Wiki provider check','Category: ships, locations, missions or items_TYPE')
        if not ok:return
        if QMessageBox.question(self,'Contact Wiki?','Send only the chosen category and patch to the public provider for a one-record compatibility check? No records imported.')!=QMessageBox.StandardButton.Yes:return
        self.run_job(lambda:json.dumps(probe(category.strip(),version.strip()),indent=2),self.diagnostics.setPlainText)

    def propose_local_archive(self):
        from .archive_acquisition import propose
        source,_=QFileDialog.getOpenFileName(self,'Select authorized local lore archive','','JSON (*.json)')
        if not source:return
        digest,ok=QInputDialog.getText(self,'Verify local archive','Independently trusted SHA-256:')
        if not ok:return
        if QMessageBox.question(self,'Review archive rights','Confirm you have permission to use these records. A checksum does not establish rights or authenticity. Export an additive proposal only?')!=QMessageBox.StandardButton.Yes:return
        destination,_=QFileDialog.getSaveFileName(self,'Export archive review proposal','local-lore-delta.json','JSON (*.json)')
        if destination:self.run_job(lambda:propose(self.kb,source,digest.strip(),destination),self.diagnostics.setPlainText)

    def propose_local_source(self):
        from .local_acquisition import propose
        source,_=QFileDialog.getOpenFileName(self,'Trusted category records source','','JSON (*.json)')
        if not source:return
        digest,ok=QInputDialog.getText(self,'Verify local source','Independently trusted SHA-256:')
        if not ok:return
        version,ok=QInputDialog.getText(self,'Local reconciliation','Exact source patch:')
        if not ok:return
        destination,_=QFileDialog.getSaveFileName(self,'Export review proposal','local-reconcile.json','JSON (*.json)')
        if not destination:return
        self.run_job(lambda:propose(self.kb,source,digest.strip(),version.strip(),destination),self.diagnostics.setPlainText)

    def discover_patch(self):
        from .wiki_refresh import discover_default_version
        from .completion import refresh_plan
        self.run_job(lambda:refresh_plan(self.kb,discover_default_version()),self.diagnostics.setPlainText)
    def import_hangar_file(self):
        from .player_tools import import_hangar
        path,_=QFileDialog.getOpenFileName(self,'Select normalized hangar export','','JSON (*.json)')
        if path:
            try: self.output.appendPlainText(import_hangar(self.kb,path))
            except (OSError,ValueError) as exc: QMessageBox.warning(self,'Import failed',str(exc))
    def export_session_file(self):
        from .player_tools import export_session
        path,_=QFileDialog.getSaveFileName(self,'Export private session journal','session-journal.json','JSON (*.json)')
        if path:
            try: self.output.appendPlainText(f'Exported {export_session(self.kb,path)} journal entries.')
            except (OSError,ValueError) as exc: QMessageBox.warning(self,'Export failed',str(exc))
    def open_loadout_editor(self):
        if self.worker is not None or self.recorder.stream is not None or (self.voice_worker and self.voice_worker.isRunning()) or self.wake_armed:return
        from .editor_qt import LoadoutEditor
        LoadoutEditor(self.kb,self).exec()
    def open_recursive_editor(self):
        if self.worker is not None or self.recorder.stream is not None or (self.voice_worker and self.voice_worker.isRunning()) or self.wake_armed:return
        from .configuration_qt import ConfigurationEditor
        ConfigurationEditor(self.kb,self).exec()
    def full_import_blocked(self):
        if self.pending_delta is not None or self.pending_acquisition is not None:
            self.diagnostics.setPlainText('Cancel queued knowledge updates before full replacement.');return True
        return False

    def download_knowledge(self):
        from .acquisition import download_snapshot
        url,ok=QInputDialog.getText(self,'Snapshot source','Trusted HTTPS .zip or .json URL (no credentials):')
        if not ok:return
        digest,ok=QInputDialog.getText(self,'Verify source','Independently trusted SHA-256:')
        if not ok:return
        if QMessageBox.question(self,'Download and replace knowledge?','This makes an internet request, verifies the snapshot and creates a complete private recovery backup before replacing knowledge and rollback history. Continue?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        if self.full_import_blocked():return
        self.run_job(lambda:download_snapshot(self.kb,url.strip(),digest.strip(),recoverable=True),self.diagnostics.setPlainText)
    def check_model(self):
        from .acquisition import model_readiness
        model=self.model.text().strip()
        self.run_job(lambda:model_readiness(model),self.diagnostics.setPlainText)
    def copy_model_setup(self):
        from .core import validate_local_model
        model=self.model.text().strip()
        try:validate_local_model(model)
        except ValueError as exc:self.voice_status.setText(str(exc));return
        QApplication.clipboard().setText('ollama pull '+model)
        self.voice_status.setText('Command copied. Install Ollama from its official site first; review and run in your terminal. No download started.')
    def save_settings(self):
        if self.worker is not None:
            self.voice_status.setText('Finish the active operation before saving settings.');return
        try:
            from .core import validate_local_model
            validate_local_model(self.model.text().strip())
            from .model_policy import validate_configuration
            validate_configuration(self.gpu_adapter.text().strip(),self.gpu_bound.isChecked(),self.resource_fields['vram_total'].value(),self.resource_fields['vram_reserve'].value())
            from .game_input_policy import validate_mappings
            command_keys=validate_mappings({phrase:field.text() for phrase,field in self.voice_command_keys.items()},strict=True)
            save(self.settings_path,dict(voice_command_keys=command_keys,model=self.model.text().strip(),whisper_path=self.whisper_path.text().strip(),voice=self.voice.text().strip(),wake_phrase=self.wake_phrase.text().strip(),rate=self.rate.value(),volume=self.volume.value(),speak_replies=self.speak_replies.isChecked(),speak_alerts=self.speak_alerts.isChecked(),alerts=self.alerts.isChecked(),overlay_opacity=self.legacy_overlay_opacity,ui_font_size=self.ui_font_size.value(),piper_executable=self.piper_executable.text(),piper_model=self.piper_model.text(),**{'piper_'+name:field.text() for name,field in self.piper_personas.items()}))
            preferences(self.kb,'persona',self.persona.currentText()); preferences(self.kb,'performance',self.performance.currentText()); preferences(self.kb,'tools','on' if self.model_tools.isChecked() else 'off'); preferences(self.kb,'memory','on' if self.older_memory.isChecked() else 'off')
            for key,field in self.verbosity_fields.items():preferences(self.kb,key,field.currentText())
            preferences(self.kb,'private','on' if self.private_conversation.isChecked() else 'off')
            preferences(self.kb,'workload',self.workload.currentText());preferences(self.kb,'gpu_adapter',self.gpu_adapter.text().strip());preferences(self.kb,'hybrid','on' if self.hybrid.isChecked() else 'off');preferences(self.kb,'gpu_bound','on' if self.gpu_bound.isChecked() else 'off')
            for key,field in self.resource_fields.items():preferences(self.kb,key,str(field.value()))
            for key,field in self.advanced_preferences.items():preferences(self.kb,key,'on' if field.isChecked() else 'off')
            self.voice_status.setText('Settings saved locally.')
        except ValueError as exc:self.voice_status.setText('Settings not saved: '+str(exc)[:240])
        except Exception as exc: self.voice_status.setText('Settings not saved: '+type(exc).__name__)
    def show_operation_board(self):
        from .expedition_register import board
        from .completion import recommend
        self.run_job(lambda:board(self.kb)+'\n\n'+recommend(self.kb,include_registers=False),self.dashboard_status.setText)

    def show_saved_expedition(self):
        from .expedition_register import show
        title,ok=QInputDialog.getText(self,'Saved expedition','Exact saved expedition name:')
        if ok and title.strip():self.run_job(lambda:show(self.kb,title.strip()),self.dashboard_status.setText)

    def guided_expedition(self):
        from PySide6.QtWidgets import QDialog,QDialogButtonBox
        from .expedition import plan
        dialog=QDialog(self);dialog.setWindowTitle('Simple one-leg expedition');form=QFormLayout(dialog)
        origin=QLineEdit();destination=QLineEdit();origin.setMaxLength(100);destination.setMaxLength(100)
        form.addRow('Departure',origin);form.addRow('Destination',destination)
        fields={}
        for key,label,lo,hi,default in [('minutes','Total time budget (min)',1,10080,30),('travel','Travel time (min)',1,10080,5),('capacity','Fuel capacity (ticks)',1,1000,10),('fuel','Starting fuel (ticks)',0,1000,8),('reserve','Minimum reserve (ticks)',0,999,2),('cost','Travel fuel (ticks)',0,1000,4)]:
            field=PageIntegerSpinBox();field.setRange(lo,hi);field.setValue(default);fields[key]=field;form.addRow(label,field)
        note=QLabel('Manual estimates, one directed leg only. Advanced tasks, alternate destinations and refueling can be added in the structured editor.');note.setWordWrap(True);form.addRow(note)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel);buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject);form.addRow(buttons)
        if dialog.exec()!=QDialog.DialogCode.Accepted:return
        v={k:w.value() for k,w in fields.items()};a=origin.text().strip();b=destination.text().strip()
        obj={'start':a,'destinations':[b],'minutes':v['minutes'],'capacity':v['capacity'],'fuel':v['fuel'],'reserve':v['reserve'],'legs':[[a,b,v['travel'],v['cost']]],'refuel':{},'tasks':[]}
        try:plan(obj)
        except ValueError as exc:QMessageBox.warning(self,'Invalid expedition',str(exc));return
        self.plan_category.setCurrentIndex(0);self.plan_filter_effect.setCurrentIndex(0);self.plan_search.setText('/expedition-plan')
        self.plan_args.setText(json.dumps(obj,ensure_ascii=False,separators=(',',':')))

    def edit_crew_graph(self):
        from .crew_qt import CrewEditor
        from .engineering import decode
        from .scenario_templates import example
        entry=self.plan_kind.currentData()
        verb=entry.verb if entry is not None and entry.verb in ('/crew-assignment','/crew-contingencies','/crew-pair-contingencies') else '/crew-assignment'
        try:
            raw=self.plan_args.text() if entry is not None and entry.verb==verb and self.plan_args.text().strip() else example(verb)
            dialog=CrewEditor(self,decode(raw))
        except (ValueError,TypeError,KeyError) as exc:QMessageBox.warning(self,'Cannot open crew draft',str(exc)[:300]);return
        if dialog.exec()!=dialog.DialogCode.Accepted:return
        self.plan_category.setCurrentIndex(0);self.plan_filter_effect.setCurrentIndex(0);self.plan_search.setText(verb)
        for i in range(self.plan_kind.count()):
            if self.plan_kind.itemData(i).verb==verb:self.plan_kind.setCurrentIndex(i);break
        self.plan_args.setText(dialog.result_draft)

    def edit_expedition_graph(self):
        from .expedition_qt import ExpeditionEditor
        from .expedition import validate
        from .engineering import decode
        entry=self.plan_kind.currentData();obj=None
        if entry is not None and entry.verb=='/expedition-plan' and self.plan_args.text().strip():
            try:obj=decode(self.plan_args.text());validate(obj)
            except (ValueError,TypeError,KeyError) as exc:QMessageBox.warning(self,'Invalid current draft',str(exc)[:300]);return
        try:dialog=ExpeditionEditor(self,obj)
        except ValueError as exc:QMessageBox.warning(self,'Cannot open graphical draft',str(exc));return
        if dialog.exec()!=dialog.DialogCode.Accepted:return
        self.plan_category.setCurrentIndex(0);self.plan_filter_effect.setCurrentIndex(0);self.plan_search.setText('/expedition-plan');self.plan_args.setText(dialog.result_draft)

    def draft_expedition(self):
        from .scenario_draft import draft
        from .core import validate_local_model
        from .model_policy import installed
        profile=preferences(self.kb)
        if profile.get('workload','manual')!='manual' or profile.get('performance','light') not in ('balanced','quality','deep'):
            QMessageBox.information(self,'Drafting unavailable','Use saved Manual workload with Balanced, Quality or Deep local inference outside gameplay. Managed gameplay settings are not bypassed.');return
        model=self.model.text().strip()
        try:validate_local_model(model)
        except ValueError as exc:QMessageBox.warning(self,'Invalid model',str(exc));return
        description,ok=QInputDialog.getMultiLineText(self,'Draft expedition locally','Enter all known starting fuel, reserve, capacity, time budget, endpoints, travel legs and task estimates. Explicitly state if no refueling or tasks. Missing or incorrect model values require review. No game actions.','')
        if not ok:return
        if QMessageBox.question(self,'Use local model?','Run outside gameplay, with Ollama cloud disabled and the intended GPU configured. Only this description is sent to the local server. The draft will not run or save automatically. Continue?')!=QMessageBox.StandardButton.Yes:return
        def work():
            if model not in installed():raise ValueError('Choose an installed local model; no download.')
            return json.dumps(draft(Ollama(model,profile['performance']),description),ensure_ascii=False)
        def done(raw):
            try:r=json.loads(raw)
            except (ValueError,TypeError):QMessageBox.warning(self,'Draft failed',str(raw)[:300]);return
            if r['missing']:
                QMessageBox.information(self,'More details required','\n'.join(r['missing']));return
            from .expedition_qt import ExpeditionEditor
            try:dialog=ExpeditionEditor(self,r['scenario'])
            except ValueError as exc:QMessageBox.warning(self,'Cannot open graphical draft',str(exc));return
            if dialog.exec()==dialog.DialogCode.Accepted:
                self.plan_category.setCurrentIndex(0);self.plan_filter_effect.setCurrentIndex(0);self.plan_search.setText('/expedition-plan');self.plan_args.setText(dialog.result_draft)
        self.run_job(work,done)

    def edit_native_planner_form(self):
        from .planner_forms import PlannerForm,SUPPORTED
        from .engineering import decode
        from .scenario_templates import example
        supported=SUPPORTED
        entry=self.plan_kind.currentData()
        if entry is not None and entry.verb in supported:verb=entry.verb
        else:
            verb,ok=QInputDialog.getItem(self,'Native planner form','Choose operation:',list(supported),0,False)
            if not ok:return
        try:
            raw=self.plan_args.text() if entry is not None and entry.verb==verb and self.plan_args.text().strip() else example(verb)
            dialog=PlannerForm(self,verb=verb,scenario=decode(raw))
        except (ValueError,TypeError,KeyError,ArithmeticError) as exc:
            QMessageBox.warning(self,'Cannot open planner draft',str(exc)[:300]);return
        if dialog.exec()!=dialog.DialogCode.Accepted:return
        self.plan_category.setCurrentIndex(0);self.plan_filter_effect.setCurrentIndex(0);self.plan_search.setText(verb)
        for i in range(self.plan_kind.count()):
            if self.plan_kind.itemData(i).verb==verb:self.plan_kind.setCurrentIndex(i);break
        self.plan_args.setText(dialog.result_draft)

    def edit_planner_scenario(self):
        from .scenario_templates import example
        from .gameplay import JSON_TAILS
        from .engineering import decode
        entry=self.plan_kind.currentData()
        if entry is None or JSON_TAILS.get(entry.verb)!=0:
            QMessageBox.information(self,'Scenario editor','Select a JSON-only planner operation. Mixed arguments remain in the main field.');return
        draft=self.plan_args.text() or example(entry.verb) or '{}'
        raw,ok=QInputDialog.getMultiLineText(self,'Edit local scenario','Illustrative values only; replace them with your actual declared inputs. Accepting edits does not run the planner.',draft)
        if not ok:return
        try:
            obj=decode(raw)
            if not isinstance(obj,(dict,list)):raise ValueError('Scenario must be a JSON object or array.')
            compact=json.dumps(obj,ensure_ascii=False,allow_nan=False,separators=(',',':'))
            if len(compact)+len(entry.verb)+1>33000:raise ValueError('Scenario exceeds planner input limit.')
        except (ValueError,TypeError,RecursionError) as exc:
            QMessageBox.warning(self,'Invalid scenario',str(exc)[:300]);return
        self.plan_args.setText(compact)

    def run_selected_plan(self):
        from .planner_catalog import confirmation_required
        entry=self.plan_kind.currentData()
        if entry is None:return
        from .planner_input import prepare
        try:
            command=prepare(entry,self.plan_args.text())
        except (ValueError,TypeError,RecursionError) as exc:
            QMessageBox.warning(self,'Review planner input',str(exc)[:500]);return
        if confirmation_required(entry):
            if QMessageBox.question(self,'Review planner operation',f'{entry.title} ({entry.verb})\nOperation type: {entry.effect}.\nRun with the currently entered arguments?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        self.run_command(command)
    def run_command(self,command):
        self.tabs.setCurrentIndex(0)
        model=self.model.text().strip(); context=self.current_context()
        monitor=self.resource_monitor if self.resource_monitor_enabled.isChecked() else None
        def work():
            profile=preferences(self.kb)
            return answer(command,self.kb,Ollama(model,profile.get('performance','light')),context,resource_monitor=monitor)
        if self.run_job(work,lambda text:self.show_command_reply(command,text)):self.output.appendPlainText('\nYou: '+command)
    def select_model(self):
        path=QFileDialog.getExistingDirectory(self,'Local faster-whisper model folder')
        if path:self.whisper_path.setText(path)
    def select_piper(self):
        path,_=QFileDialog.getOpenFileName(self,'Select a trusted standalone Piper executable','','piper.exe (piper.exe)')
        if path:
            self.neural_enabled.setChecked(False); self.piper_executable.setText(path)
    def refresh_outputs(self):
        try:
            from PySide6.QtMultimedia import QMediaDevices
            previous=self.audio_output.currentData()
            values=list(QMediaDevices.audioOutputs())
            self.audio_output.clear(); self.audio_output.addItem('System default',None)
            for device in values:self.audio_output.addItem(device.description(),bytes(device.id()).hex())
            match=self.audio_output.findData(previous)
            if match>=0:self.audio_output.setCurrentIndex(match)
            elif previous is not None:self.voice_status.setText('Previous output unavailable. System default selected; review before playback.')
        except Exception as exc:self.voice_status.setText('Audio output enumeration failed: '+type(exc).__name__)
    def check_voice_configuration(self):
        from .voice_diagnostics import report
        if not self.voice_profile_idle() or self.wake_armed or self.wake.state()!=QProcess.ProcessState.NotRunning or self.speech.state()!=QProcess.ProcessState.NotRunning or (self.neural and self.neural.active):
            self.voice_status.setText('Stop voice capture, wake, playback and active operations before checking configuration.');return
        args=dict(device=self.mic.currentData(),whisper=self.whisper_path.text().strip(),phrase=self.wake_phrase.text(),neural=self.neural_enabled.isChecked(),executable=self.piper_executable.text().strip(),voices={'piper_model':self.piper_model.text(),**{'piper_'+name:field.text() for name,field in self.piper_personas.items()}},persona=self.persona.currentText(),volume=self.volume.value())
        if self.run_job(lambda:report(**args),self.diagnostics.setPlainText):self.tabs.setCurrentIndex(3)

    def refresh_mics(self):
        try:
            previous=self.mic.currentData();old_label=self.mic.currentText()
            values=devices(); self.mic.clear(); self.mic.addItem('System default',None)
            for idx,name in values:self.mic.addItem(f'{idx}: {name}',idx)
            match=self.mic.findData(previous)
            if previous is not None and match>=0 and self.mic.itemText(match)==old_label:self.mic.setCurrentIndex(match)
            elif previous is not None:
                self.voice_status.setText('Previous input is no longer an exact match. System default selected; review before recording.');return
            self.voice_status.setText(f'{len(values)} microphone inputs found.')
        except Exception as exc: self.voice_status.setText('Audio unavailable: '+type(exc).__name__)
    def set_global_hotkey(self, enabled):
        try:
            if enabled: self.global_voice.enable(int(self.winId()))
            else:
                if self.hold_timer.isActive():self.finish_recording()
                self.global_voice.disable()
            self.voice_status.setText("Global recording toggle enabled." if enabled else "Global recording toggle disabled.")
        except OSError as exc:
            self.hotkey_enabled.blockSignals(True); self.hotkey_enabled.setChecked(self.global_voice.hwnd is not None); self.hotkey_enabled.blockSignals(False); self.voice_status.setText(str(exc))
    def nativeEvent(self, eventType, message):
        if sys.platform=="win32" and getattr(self,"global_voice",None) and self.global_voice.hwnd is not None:
            import ctypes
            from ctypes.wintypes import MSG
            msg=MSG.from_address(int(message))
            if self.global_voice.matches(msg.message,msg.wParam):
                QTimer.singleShot(0,self.global_recording); return True,0
        return super().nativeEvent(eventType,message)
    def configure_tray_voice(self,enabled):
        if enabled and QMessageBox.question(self,'Background voice questions?',
                'With the global hotkey enabled, explicitly recorded questions may be submitted locally without visual review only when recognition diagnostics pass. Uncertain speech is discarded. No game input, wake microphone or overlay is enabled.',
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:
            self.tray_voice.blockSignals(True);self.tray_voice.setChecked(False);self.tray_voice.blockSignals(False)
        elif not enabled:
            self.background_capture=False;self.background_pending=None;self.transcript_gate.cancel()
    def configure_tray_wake(self,enabled):
        if enabled and QMessageBox.question(self,'Allow background wake listener?',
                'An explicitly armed session listens locally for your wake phrase for up to ten minutes, even while hidden. Only recognized, unassisted questions and exact preview commands are submitted. Disarm from the tray at any time. No game inputs are sent.',
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:
            self.tray_wake.blockSignals(True);self.tray_wake.setChecked(False);self.tray_wake.blockSignals(False)
        elif not enabled:self.disarm_conversation()
    def configure_followup_voice(self,enabled):
        if enabled and QMessageBox.question(self,'Allow bounded follow-up listening?',
                'During an explicitly armed background wake session, after a spoken answer the microphone can open once for eight seconds without a new wake phrase. Uncertain speech is discarded. You can disarm from the tray. No game input is sent.',
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:
            self.followup_voice.blockSignals(True);self.followup_voice.setChecked(False);self.followup_voice.blockSignals(False)
        elif not enabled:
            self.followup_pending=False;self.followup_expires=0;self.followup_playback=None;self.followup_question=None;self.followup_capture_question=None
            if self.background_origin=='followup':self.disarm_conversation()
    def background_wake_active(self):
        return self.tray_wake.isChecked() and not self.closing and time.monotonic()<self.background_wake_deadline
    def start_background_conversation(self):
        if self.closing or self.tray is None or not self.tray_wake.isChecked():return
        if self.worker is not None or self.voice_worker is not None or self.recorder.stream is not None or self.question.text().strip():return
        if not self.whisper_path.text().strip():self.voice_status.setText('Select a local Whisper model first.');return
        self.disarm_conversation()
        self.background_wake_deadline=time.monotonic()+600
        self.conversation_deadline=self.background_wake_deadline;self.conversation_timer.start();self.conversation_tick()
    def global_recording(self):
        if self.closing:return
        if not self.hotkey_enabled.isChecked() or self.global_voice.hwnd is None:return
        hidden=not self.isVisible()
        if hidden and not self.tray_voice.isChecked():return
        if self.recorder.stream is not None:
            if not self.global_hold.isChecked():self.finish_recording()
            return
        if self.global_hold.isChecked() and not hold_key_down():return
        self.begin_recording()
        if self.recorder.stream is not None:
            self.background_capture=hidden;self.background_origin='hotkey' if hidden else None
            if self.global_hold.isChecked():self.hold_timer.start()
    def check_global_hold(self):
        if not hold_key_down():self.finish_recording()
    def start_conversation(self):
        if self.closing:return
        if self.recorder.stream is not None or self.voice_worker is not None:return
        if QMessageBox.question(self,'Hands-free conversation?','For up to 10 minutes while visible, Windows listens for your wake phrase; a short local Whisper recording may be submitted as a question only when recognition diagnostics pass; uncertain or assisted speech requires review. Speech and microphone never overlap. Say no private information. Disarm to stop.')!=QMessageBox.StandardButton.Yes:return
        if not self.whisper_path.text().strip():self.voice_status.setText('Select a local Whisper model first.');return
        if self.closing:return
        self.conversation_deadline=time.monotonic()+600;self.conversation_timer.start();self.conversation_tick()
    def disarm_conversation(self):
        self.followup_pending=False;self.followup_expires=0;self.followup_generation+=1;self.followup_playback=None;self.followup_question=None;self.followup_capture_question=None
        self.transcript_gate.cancel();self.hold_timer.stop();self.background_capture=False;self.background_pending=None;self.background_origin=None;self.background_wake_deadline=0
        if self.noise_capture:
            self.noise_capture=False;self.noise_status.setText('Ambient recording discarded; previous baseline unchanged.')
        if self.training_reference is not None:
            self.training_reference=None
            self.training_result.setPlainText('Training recording discarded.')
        self.conversation_deadline=0;self.conversation_timer.stop();self.wake_capture=False;self.pending_voice=None;self.stop_wake()
        if self.recorder.stream is not None:
            self.timer.stop()
            try:self.recorder.stop()
            except Exception:pass
    def conversation_tick(self):
        if (not self.isVisible() and not self.background_wake_active()) or time.monotonic()+60>self.conversation_deadline:
            self.disarm_conversation();return
        if self.wake_armed or self.recorder.stream is not None or self.voice_worker is not None or self.worker is not None or self.question.text().strip() or self.speech.state()!=QProcess.ProcessState.NotRunning or (self.neural and self.neural.active) or self.dialogue_queue:return
        if self.followup_pending:
            self.followup_pending=False
            if self.followup_voice.isChecked() and self.background_wake_active() and time.monotonic()<self.followup_expires:
                previous=self.followup_question
                self.begin_recording()
                if self.recorder.stream is not None:
                    self.followup_capture_question=(previous,time.monotonic()) if previous else None
                    self.background_capture=True;self.background_origin='followup';self.timer.start(8000)
                    self.voice_status.setText('Follow-up microphone open for eight seconds.');return
        self.arm_wake()
    def start_dialogue(self):
        if self.wake_armed or self.recorder.stream is not None or self.voice_worker is not None:return
        self.stop_speech();self.dialogue_queue=[('balanced','Pilot: Confirm ready for departure.'),('military','Gunner: Station check complete in this demonstration.'),('balanced','Pilot: Acknowledged. Verify actual crew readiness in game.')];self.dialogue_deadline=time.monotonic()+180;self.dialogue_timer.start();self.dialogue_tick()
    def start_crew_briefing(self):
        if not self.isVisible() or self.worker is not None or self.wake_armed or self.recorder.stream is not None or self.voice_worker is not None or self.question.text().strip() or self.conversation_deadline>time.monotonic() or self.speech.state()!=QProcess.ProcessState.NotRunning or (self.neural and self.neural.active) or self.dialogue_queue:
            self.voice_status.setText('Finish active conversation, draft or audio before starting a crew briefing.');return
        from .fleet_tools import crew_briefing
        try:lines=crew_briefing(self.kb)
        except Exception as exc:self.voice_status.setText('Crew briefing unavailable: '+type(exc).__name__);return
        self.output.appendPlainText('\n'.join(text for _,text in lines))
        self.stop_speech();self.dialogue_queue=lines;self.dialogue_deadline=time.monotonic()+180;self.dialogue_timer.start();self.dialogue_tick()
    def dialogue_tick(self):
        if time.monotonic()>self.dialogue_deadline or not self.isVisible() or self.worker is not None or self.question.text().strip() or self.wake_armed or self.recorder.stream is not None or self.voice_worker is not None:
            self.stop_speech();return
        if self.speech.state()!=QProcess.ProcessState.NotRunning or (self.neural and self.neural.active):return
        if not self.dialogue_queue:self.dialogue_timer.stop();return
        persona,text=self.dialogue_queue.pop(0);self.speak(text,persona,sequence=True)

    def arm_extended_wake(self):
        if self.wake_armed:return
        self.wake_deadline=time.monotonic()+600; self.arm_wake()
    def arm_wake(self):
        if self.closing:return
        if self.wake_trial is not None or self.wake.state()!=QProcess.ProcessState.NotRunning:return
        if self.wake_armed or self.recorder.stream is not None or self.worker is not None or self.voice_worker is not None:return
        if not self.whisper_path.text().strip():self.voice_status.setText('Select a local Whisper model first.'); return
        if not self.stop_speech():
            self.voice_status.setText('Previous audio process still stopping; wake not armed.');return
        try:
            exe,args=wake_command(); self.wake_payload=wake_request(self.wake_phrase.text()); self.wake_armed=True
            self.wake.start(exe,args); self.voice_status.setText('Wake listener ARMED for up to 60s (Windows default microphone).')
        except Exception as exc:
            self.conversation_deadline=0;self.conversation_timer.stop();self.wake_armed=False;self.voice_status.setText(str(exc))
    def wake_error(self,error):
        if self.wake_trial is not None:
            self.wake_trial=None;self.wake_training_status.setText('Wake test unavailable; trial excluded. '+self.wake_trials.report())
        self.wake_armed=False; self.conversation_deadline=0; self.conversation_timer.stop(); self.voice_status.setText("Wake listener unavailable; microphone off.")
    def send_wake(self):
        self.wake.write(self.wake_payload); self.wake.closeWriteChannel(); self.wake_payload=b''
    def stop_wake(self):
        if self.wake_trial is not None:
            self.wake_trial=None;self.wake_training_status.setText('Wake test cancelled; trial excluded. '+self.wake_trials.report())
        self.wake_deadline=0
        self.wake_armed=False
        if self.wake.state()!=QProcess.ProcessState.NotRunning:
            self.wake.kill(); self.wake.waitForFinished(1500)
        stopped=self.wake.state()==QProcess.ProcessState.NotRunning
        self.voice_status.setText('Wake listener disarmed.' if stopped else 'Wake process still stopping; microphone availability unconfirmed.')
        return stopped
    def wake_finished(self,code,status):
        armed=self.wake_armed; self.wake_armed=False
        raw=bytes(self.wake.readAllStandardOutput()).strip();hit=raw==b'WAKE'
        if self.wake_trial is not None:
            phrase,environment,expected=self.wake_trial;self.wake_trial=None
            if armed and code==0 and status==QProcess.ExitStatus.NormalExit and raw in (b'',b'WAKE'):
                self.wake_trials.record(phrase,environment,expected,hit)
                self.wake_training_status.setText(('Detected. ' if hit else 'No detection. ')+self.wake_trials.report())
            else:self.wake_training_status.setText('Wake test failed; trial excluded. '+self.wake_trials.report())
            self.voice_status.setText('Wake test ended; microphone off. No question submitted.');return
        if armed and code==0 and status==QProcess.ExitStatus.NormalExit and hit and (self.isVisible() or self.background_wake_active()):
            self.begin_recording(); self.wake_capture=self.recorder.stream is not None and time.monotonic()<self.conversation_deadline; self.voice_status.setText('Wake phrase detected. Speak now; recording ends in 8 seconds.') if self.recorder.stream is not None else None
            if self.recorder.stream is not None:
                if self.background_wake_active():self.background_capture=True;self.background_origin='wake'
                self.timer.start(8000)
        elif armed and code==0 and status==QProcess.ExitStatus.NormalExit and time.monotonic()+60<=self.wake_deadline and (self.isVisible() or self.background_wake_active()):
            self.arm_wake()
        elif armed:
            if code or status!=QProcess.ExitStatus.NormalExit:self.conversation_deadline=0;self.conversation_timer.stop()
            self.wake_deadline=0; self.voice_status.setText('Wake listener expired or unavailable; microphone off.')
    def start_wake_trial(self,expected):
        if not self.voice_profile_idle() or self.wake_trial is not None:return
        self.disarm_conversation()
        if not self.stop_speech() or self.wake.state()!=QProcess.ProcessState.NotRunning:
            self.wake_training_status.setText('Previous wake process still stopping.');return
        try:
            phrase=self.wake_phrase.text().strip()
            exe,args=wake_command();self.wake_payload=wake_request(phrase)
            self.wake_trial=(phrase,self.wake_environment.currentText(),expected)
            self.wake_armed=True;self.wake.start(exe,args)
            self.wake_training_status.setText(('Say the configured phrase once after the listener starts.' if expected else 'Do not say the configured phrase; leave typical background audio running.')+' Trial ends on detection or after up to 60 seconds. No conversation starts.')
            self.voice_status.setText('Wake test listener active on Windows default microphone.')
        except Exception as exc:
            self.wake_trial=None;self.wake_armed=False
            self.wake_training_status.setText('Wake trial unavailable: '+type(exc).__name__)

    def cancel_wake_trial(self):
        if self.wake_trial is not None:self.stop_wake()

    def reset_wake_trials(self):
        self.cancel_wake_trial();self.wake_trials.reset()
        self.wake_training_status.setText(self.wake_trials.report())

    def toggle_recording(self):
        if self.recorder.stream is not None:self.finish_recording()
        else:self.begin_recording()
    def add_voice_vocabulary(self):
        if self.worker is not None or self.voice_worker is not None or self.recorder.stream is not None:return
        query,ok=QInputDialog.getText(self,'Local vocabulary','Search a ship, location or equipment name:')
        if not ok:return
        from .voice_vocabulary import candidates
        def choose(result):
            try:names=json.loads(result)
            except ValueError:self.vocabulary_status.setText(result);return
            if not names:self.vocabulary_status.setText('No matching supported names in local knowledge.');return
            name,ok=QInputDialog.getItem(self,'Review vocabulary candidate','Choose a name to include as a recognition hint:',names,0,False)
            if ok and name in names and name.casefold() not in {term.casefold() for term in self.voice_terms}:
                from .voice_vocabulary import hint_text,MAX_TERMS,BASE
                if len(self.voice_terms)>=MAX_TERMS or name not in hint_text([*self.voice_terms,name,*BASE]).split(', '):
                    self.vocabulary_status.setText('Vocabulary limit reached. Clear selected terms to change the set.');return
                self.voice_terms.append(name)
                self.vocabulary_status.setText('Selected terms: '+', '.join(self.voice_terms))
        self.run_job(lambda:json.dumps(candidates(self.kb,query)),choose)

    def clear_voice_vocabulary(self):
        self.voice_terms.clear();self.voice_hints.setChecked(False)
        self.vocabulary_status.setText('Additional terms cleared; hints disabled.')

    def voice_profile_idle(self):
        return not self.closing and self.worker is None and self.voice_worker is None and self.recorder.stream is None

    def add_voice_correction(self):
        if not self.voice_profile_idle():return
        source,ok=QInputDialog.getText(self,'Recognized phrase','Enter the incorrectly recognized phrase:')
        if not ok:return
        replacement,ok=QInputDialog.getText(self,'Replacement phrase','Enter the intended Star Citizen phrase:')
        if not ok:return
        self.approve_voice_rule(source.strip(),replacement.strip())

    def approve_voice_rule(self,source,replacement,token=None):
        token=self.transcript_gate.generation if token is None else token
        if not self.transcript_gate.current(token):return
        from .voice_profiles import validate
        try:_,rules=validate(self.voice_terms,[*self.voice_rules,(source.strip(),replacement.strip())])
        except ValueError as exc:self.voice_profile_status.setText(str(exc));return
        if QMessageBox.question(self,'Approve correction?',source.strip()+' → '+replacement.strip()+'\\nApply only as a reviewable suggestion?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        if not self.transcript_gate.current(token):return
        self.voice_rules=list(rules)
        self.voice_profile_status.setText(f'Unsaved session profile: {len(self.voice_rules)} correction rules.')

    def review_training_candidate(self):
        if not self.voice_profile_idle():return
        if not self.training_candidates:
            self.voice_profile_status.setText('No eligible correction candidate from the latest training trial.');return
        source,replacement=self.training_candidates[0]
        self.approve_voice_rule(source,replacement)
        self.training_candidates=()

    def remove_voice_correction(self):
        if not self.voice_profile_idle() or not self.voice_rules:return
        choices=[f'{a} → {b}' for a,b in self.voice_rules]
        choice,ok=QInputDialog.getItem(self,'Remove correction','Choose a correction to remove from the session:',choices,0,False)
        if ok and choice in choices:
            self.voice_rules.pop(choices.index(choice))
            self.voice_profile_status.setText(f'Unsaved session profile: {len(self.voice_rules)} correction rules.')

    def save_voice_profile(self):
        if not self.voice_profile_idle():return
        from .voice_profiles import names,name_key,save
        name,ok=QInputDialog.getText(self,'Save local voice profile','Profile name (vocabulary and correction text only):')
        if not ok:return
        name=name.strip()
        try:
            key=name_key(name)
            existing=any(name_key(n)==key for n in names(self.kb))
            if existing and QMessageBox.question(self,'Replace profile?','Replace this saved voice profile?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
            save(self.kb,name,self.voice_terms,self.voice_rules)
            self.voice_profile_status.setText('Saved local voice profile: '+name)
        except (ValueError,OSError) as exc:self.voice_profile_status.setText(str(exc))
        except Exception as exc:self.voice_profile_status.setText('Profile save failed: '+type(exc).__name__)

    def load_voice_profile(self):
        if not self.voice_profile_idle():return
        from .voice_profiles import names,load
        try:
            choices=names(self.kb)
            if not choices:self.voice_profile_status.setText('No saved voice profiles.');return
            name,ok=QInputDialog.getItem(self,'Load voice profile','Replace current session vocabulary and corrections:',list(choices),0,False)
            if not ok or name not in choices:return
            terms,rules=load(self.kb,name)
            self.voice_terms=list(terms);self.voice_rules=list(rules)
            self.voice_hints.setChecked(False);self.voice_corrections.setChecked(False)
            self.vocabulary_status.setText('Selected terms: '+(', '.join(terms) or 'none'))
            self.voice_profile_status.setText(f'Loaded {name}: {len(rules)} correction rules. Assistance remains off until enabled.')
        except Exception as exc:self.voice_profile_status.setText('Profile load failed: '+type(exc).__name__)

    def delete_voice_profile(self):
        if not self.voice_profile_idle():return
        from .voice_profiles import names,delete
        try:
            choices=names(self.kb)
            if not choices:self.voice_profile_status.setText('No saved voice profiles.');return
            name,ok=QInputDialog.getItem(self,'Delete saved voice profile','Choose profile to delete:',list(choices),0,False)
            if not ok or name not in choices:return
            if QMessageBox.question(self,'Delete profile?','Delete this stored profile? Existing backups are unaffected.',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
            delete(self.kb,name)
            self.clear_voice_vocabulary();self.voice_rules.clear();self.voice_corrections.setChecked(False)
            self.voice_profile_status.setText('Profile deleted; session assistance cleared.')
        except Exception as exc:self.voice_profile_status.setText('Profile deletion failed: '+type(exc).__name__)

    def clear_noise_calibration(self):
        if self.noise_capture:
            self.disarm_conversation()
        self.noise_reference=None;self.noise_device=None
        self.voice_adaptive.setChecked(False)
        self.noise_status.setText('Ambient baseline cleared.')

    def start_noise_calibration(self):
        if not self.voice_profile_idle():return
        self.disarm_conversation()
        if not self.stop_speech() or self.wake.state()!=QProcess.ProcessState.NotRunning:
            self.noise_status.setText('Previous audio process still stopping; calibration not started.');return
        try:
            device=self.mic.currentData()
            self.recorder.start(device)
            self.recording_device=device;self.noise_capture=True
            self.timer.start(5000)
            self.noise_status.setText('Measuring ambient input for 5 seconds. Remain silent.')
            self.voice_status.setText('RECORDING ambient calibration — microphone active.')
        except Exception as exc:self.noise_status.setText('Calibration unavailable: '+type(exc).__name__)

    def start_voice_training(self):
        if self.recorder.stream is not None or self.worker is not None or self.voice_worker is not None:
            self.training_result.setPlainText('Finish the active operation first.');return
        if not self.whisper_path.text().strip():
            self.training_result.setPlainText('Select a complete local Whisper model in Settings first.');return
        self.disarm_conversation()
        self.begin_recording()
        if self.recorder.stream is not None:
            self.training_candidates=()
            self.training_reference=self.training_phrase.currentText()
            self.training_result.setPlainText('Recording training phrase; stop to score (30 seconds maximum).')
        else:self.training_result.setPlainText(self.voice_status.text())

    def finish_voice_training(self):
        if self.training_reference is not None:self.finish_recording()

    def cancel_voice_training(self):
        if self.training_reference is not None or self.noise_capture:
            self.disarm_conversation()
            self.training_result.setPlainText('Training recording discarded.')

    def begin_recording(self):
        if self.closing:return
        if self.recorder.stream is not None or self.worker is not None or self.voice_worker is not None:return
        if not self.whisper_path.text().strip():
            self.voice_status.setText('Select a local Whisper model folder in Settings first.'); return
        self.wake_capture=False;self.background_capture=False;self.background_origin=None;self.followup_capture_question=None
        if not self.stop_wake() or not self.stop_speech():
            self.voice_status.setText('Previous audio process still stopping; recording not started.');return
        self.transcript_gate.cancel()
        try:
            device=self.mic.currentData();self.recorder.start(device);self.recording_device=device;self.timer.start(MAX_SECONDS*1000)
            self.voice_status.setText('RECORDING — release button or Ctrl+Enter to stop (30s maximum).')
        except Exception as exc:self.voice_status.setText('Microphone unavailable: '+type(exc).__name__)
    def finish_recording(self):
        self.hold_timer.stop()
        if self.recorder.stream is None:return
        self.timer.stop()
        reference=self.training_reference;self.training_reference=None
        noise=self.noise_capture;self.noise_capture=False
        try: pcm=self.recorder.stop()
        except Exception as exc:
            self.voice_status.setText('Recording failed: '+type(exc).__name__)
            if reference is not None:self.training_result.setPlainText(self.voice_status.text())
            if noise:self.noise_status.setText(self.voice_status.text())
            return
        if noise:
            from .voice_training import noise_baseline,calibration_report
            try:
                self.noise_reference=noise_baseline(pcm);self.noise_device=self.recording_device
                self.noise_status.setText(calibration_report(self.noise_reference))
            except ValueError as exc:self.noise_status.setText(str(exc))
            self.voice_status.setText('Ambient calibration ended. Microphone off.');return
        self.voice_status.setText('Transcribing locally…'); path=self.whisper_path.text().strip()
        threads=1 if preferences(self.kb).get('workload')=='gameplay' else 2
        self.transcription_generation=self.transcript_gate.generation
        from .voice_vocabulary import BASE
        terms=tuple(self.voice_terms)+BASE if self.voice_hints.isChecked() else ()
        self.transcription_hints=bool(terms)
        self.transcription_rules=tuple(self.voice_rules) if self.voice_corrections.isChecked() else ()
        self.transcription_learning=self.voice_learning.isChecked() and not self.private_conversation.isChecked() and preferences(self.kb).get('private')!='on'
        baseline=self.noise_reference if self.recording_device==self.noise_device else None
        self.transcription_adaptive=self.voice_adaptive.isChecked()
        adaptive=self.transcription_adaptive
        if reference is not None:
            from .voice_training import evaluate_trial
            self.training_result.setPlainText('Scoring locally…')
            self.voice_worker=Worker(lambda:json.dumps(evaluate_trial(self.transcriber,pcm,path,reference,cpu_threads=threads,vocabulary=terms,baseline=baseline,adaptive=adaptive),ensure_ascii=False))
            self.voice_worker.done.connect(self.show_training_result)
        else:
            def work():
                if adaptive and pcm:
                    from .voice_sensitivity import prepare
                    adjusted,_,_=prepare(pcm,baseline)
                else:adjusted=pcm
                return self.transcriber.transcribe_review(adjusted,path,cpu_threads=threads,vocabulary=terms)
            self.voice_worker=Worker(work)
            self.voice_worker.done.connect(self.transcript)
        self.voice_worker.finished.connect(self.release_voice_worker); self.voice_worker.start()

    def show_training_result(self,text):
        if self.transcript_gate.current(self.transcription_generation) and self.isVisible():
            self.training_candidates=()
            try:
                from .voice_profiles import validate
                trial=json.loads(text)
                if not isinstance(trial,dict) or set(trial)!={'report','candidates'} or not isinstance(trial['report'],str) or len(trial['report'])>10000 or not isinstance(trial['candidates'],list) or len(trial['candidates'])>1:raise ValueError('Invalid training result.')
                _,self.training_candidates=validate((),trial['candidates'])
                report=trial['report']
                if self.training_candidates:report+='\nCorrection candidate available: use Review latest training correction candidate.'
                self.training_result.setPlainText(report)
                self.voice_status.setText('Voice training trial finished. No question submitted.')
            except (ValueError,TypeError):
                self.training_result.setPlainText('Training trial failed or returned an invalid result.')
                self.voice_status.setText('Training trial ended. No question submitted.')
    def release_voice_worker(self):
        worker=self.voice_worker; self.voice_worker=None
        token=self.transcription_generation
        current=self.transcript_gate.current(token);self.transcription_generation=None
        if not current:self.pending_voice=None;self.background_pending=None;self.followup_capture_question=None
        if worker:worker.operation=None; worker.deleteLater()
        if self.background_pending is not None:
            text,origin=self.background_pending;self.background_pending=None
            if current and self.background_authorized(origin) and not self.closing:
                self.submit_background_voice(text,origin=origin)
            return
        if self.pending_voice is not None:
            text=self.pending_voice;self.pending_voice=None
            from .voice_review import auto_allowed
            if auto_allowed(text,self.question.text(),armed=self.conversation_deadline>time.monotonic(),visible=self.isVisible(),busy=self.worker is not None):
                self.question.setText(text);self.ask()
            elif self.isVisible():self.review_voice_text(text,token=token)
    def transcript(self,text):
        token=self.transcription_generation
        if not self.transcript_gate.current(token):return
        auto=self.wake_capture and self.conversation_deadline>time.monotonic() and not self.transcription_hints and not self.transcription_rules and not self.transcription_learning and not self.transcription_adaptive;self.wake_capture=False
        if text.startswith('Operation failed:'):self.disarm_conversation();self.voice_status.setText(text); return
        from .voice_review import auto_allowed,decode_review
        try:text,warnings=decode_review(text)
        except (ValueError,TypeError):
            self.disarm_conversation();self.voice_status.setText('Invalid recognition result; please retry.');return
        if not text:
            self.background_capture=False;self.background_origin=None;self.followup_capture_question=None
            self.voice_status.setText('No speech detected.'); return
        auto=auto and not warnings
        background=self.background_capture;origin=self.background_origin;self.background_capture=False;self.background_origin=None
        if background:
            from .game_input_policy import background_allowed
            assisted=self.transcription_hints or self.transcription_rules or self.transcription_learning or self.transcription_adaptive
            from .voice_followup import question_allowed
            allowed=question_allowed(text,warnings,assisted=assisted) if origin=='followup' else background_allowed(text,warnings,assisted=assisted)
            if self.background_authorized(origin) and allowed:
                self.background_pending=(text.strip(),origin);self.voice_status.setText('Background voice recognized; submitting after transcription.')
            else:
                self.followup_capture_question=None
                self.voice_status.setText('Background voice discarded: uncertain, assisted or unsupported recognition.')
            return
        if not self.isVisible():return
        if auto_allowed(text,self.question.text(),armed=auto,visible=True,busy=self.worker is not None):
            self.pending_voice=text;self.voice_status.setText('Hands-free question recognized; submitting locally.');return
        original=text
        if self.transcription_rules:
            from .voice_profiles import corrected
            suggested=corrected(text,self.transcription_rules)
            if suggested!=text:
                edited,ok=QInputDialog.getMultiLineText(self,'Review correction suggestion','Original: '+text+'\\nReview or edit the suggested transcription. Cancel to discard.',suggested)
                if not ok or not self.transcript_gate.current(token) or not self.isVisible():return
                text=edited
        if self.transcription_learning and self.voice_learning.isChecked() and not self.private_conversation.isChecked() and preferences(self.kb).get('private')!='on':
            edited,ok=QInputDialog.getMultiLineText(self,'Review voice transcript for learning','Correct only recognition errors. Approved suggestions are session-only until you explicitly save a voice profile.',text)
            if not ok or not self.transcript_gate.current(token) or not self.isVisible():return
            if not isinstance(edited,str) or len(edited)>4000:return
            from .voice_learning import propose
            for source,replacement in propose(original,edited):
                self.approve_voice_rule(source,replacement,token=token)
            if not self.transcript_gate.current(token) or not self.isVisible():return
            text=edited
        reviewed=self.review_voice_text(text,token=token)
        if reviewed and warnings:self.voice_status.setText('Recognition uncertain: '+', '.join(warnings)+'. Review before sending.')

    def practice_voice_command(self):
        from .game_input_policy import preview
        keys={phrase:field.text() for phrase,field in self.voice_command_keys.items()}
        self.command_practice_result.setText(preview(self.command_practice.text(),keys) or 'No exact command matched. No input sent.')
        self.command_practice_result.fit_height()
    def background_authorized(self,origin):
        if origin=='hotkey':return self.tray_voice.isChecked() and self.hotkey_enabled.isChecked()
        if origin=='wake':return self.background_wake_active()
        if origin=='followup':return self.followup_voice.isChecked() and self.background_wake_active()
        return False
    def submit_background_voice(self,text,*,origin=None):
        from .game_input_policy import preview, background_allowed
        from .voice_followup import question_allowed,reference
        previous=self.followup_capture_question;self.followup_capture_question=None
        if origin=='followup' and not question_allowed(text):return
        if self.closing or not self.background_authorized(origin) or self.worker is not None or self.question.text().strip() or not background_allowed(text,(),assisted=False):return
        keys={phrase:field.text() for phrase,field in self.voice_command_keys.items()}
        from .manual_awareness import voice_response
        result=voice_response(self.manual_awareness,text,time.monotonic()) if origin!='followup' else None
        if result is None and origin!='followup':result=preview(text,keys)
        if result is not None:
            self.output.appendPlainText('Voice command: '+text+'\n'+result)
            self.speak(result);return
        # No slash command or game control adapter is exposed to this path.
        model=self.model.text().strip();context=self.current_context()
        monitor=self.resource_monitor if self.resource_monitor_enabled.isChecked() else None
        private=self.private_conversation.isChecked()
        def work():
            profile=preferences(self.kb)
            anchor=reference(self.kb,previous[0],text) if origin=='followup' and previous and 0<=time.monotonic()-previous[1]<=60 and not private and profile.get('private')!='on' else None
            return answer(text,self.kb,Ollama(model,profile.get('performance','light')),context,resource_monitor=monitor,voice_followup=origin=='followup',voice_reference=anchor)
        generation=self.followup_generation
        def reply(value):
            from .voice_review import reply_for_speech
            self.output.appendPlainText(value)
            if generation!=self.followup_generation or not self.background_authorized(origin):return
            # Only successful wake-origin playback earns one follow-up.
            self.speak(reply_for_speech(value,self.verbosity_fields['speech_verbosity'].currentText()),followup=(origin=='wake' and self.followup_voice.isChecked() and self.background_wake_active()),followup_question=text if not self.private_conversation.isChecked() else None)
        if self.run_job(work,reply):self.output.appendPlainText('Background question: '+text)
    def review_voice_text(self,text,*,token=None):
        token=self.transcript_gate.generation if token is None else token
        if not self.transcript_gate.current(token) or not self.isVisible():return False
        if self.question.text().strip():
            text,ok=QInputDialog.getMultiLineText(self,'Review transcription','An existing question is preserved unless you explicitly replace it. Cancel to keep the original.',text)
            if not ok:self.voice_status.setText('Original question retained.');return False
        if not self.transcript_gate.current(token) or not self.isVisible() or not isinstance(text,str) or len(text)>4000:return False
        self.question.setText(text); self.tabs.setCurrentIndex(0); self.question.setFocus(); self.voice_status.setText('Review transcription and press Ask to send.')
        return True
    def speak(self,text,persona=None,sequence=False,followup=False,followup_question=None):
        if self.closing:return
        if self.wake_armed or self.wake.state()!=QProcess.ProcessState.NotRunning or self.recorder.stream is not None or (self.voice_worker and self.voice_worker.isRunning()):return
        if not self.stop_speech(preserve_queue=sequence):return
        self.followup_question=followup_question if followup else None
        try:
            if self.neural_enabled.isChecked():
                from .neural_qt import NeuralPlayback
                if self.neural is None:
                    self.neural=NeuralPlayback(self); self.neural.status.connect(self.voice_status.setText);self.neural.completed.connect(self.neural_speech_finished)
                voices={'piper_model':self.piper_model.text(),**{'piper_'+name:field.text() for name,field in self.piper_personas.items()}}
                if followup and text.strip() and self.volume.value()>0:self.followup_playback=('neural',self.followup_generation)
                self.neural.start(self.piper_executable.text(),model_for_persona(voices,persona or self.persona.currentText()),text,self.volume.value(),self.rate.value(),self.audio_output.currentData()); return
            program,args=speech_command(); self.speech_payload=speech_request(text,self.voice.text(),self.rate.value(),self.volume.value())
            if followup and text.strip() and self.volume.value()>0:self.followup_playback=('system',self.followup_generation)
            self.speech.start(program,args)
        except Exception as exc:
            self.followup_playback=None;self.followup_question=None;self.voice_status.setText(str(exc))
    def send_speech(self):
        self.speech.write(self.speech_payload); self.speech.closeWriteChannel(); self.speech_payload=b''
    def complete_followup_playback(self,engine,success):
        pending=self.followup_playback
        if pending is None or pending[0]!=engine:return
        self.followup_playback=None
        if success and pending[1]==self.followup_generation and not self.closing and self.background_authorized('followup'):
            self.followup_pending=True;self.followup_expires=time.monotonic()+15
        else:self.followup_question=None
    def speech_error(self,*_):
        self.complete_followup_playback('system',False)
        self.voice_status.setText('Speech engine failed.')
    def speech_finished(self,code,status):
        success=code==0 and status==QProcess.ExitStatus.NormalExit
        self.complete_followup_playback('system',success)
        if not success:self.voice_status.setText('Speech failed; verify installed voice and audio device.')
    def neural_speech_finished(self,success):
        self.complete_followup_playback('neural',success)
    def interrupt_voice_reply(self):
        self.followup_pending=False;self.followup_expires=0;self.followup_generation+=1
        self.stop_speech()
    def stop_speech(self,preserve_queue=False):
        self.followup_playback=None;self.followup_pending=False;self.followup_expires=0;self.followup_question=None
        if not preserve_queue:self.dialogue_queue.clear();self.dialogue_timer.stop()
        if self.neural: self.neural.stop()
        if self.speech.state()!=QProcess.ProcessState.NotRunning:
            self.speech.kill(); self.speech.waitForFinished(1500)
        return self.speech.state()==QProcess.ProcessState.NotRunning and (self.neural is None or self.neural.process.state()==QProcess.ProcessState.NotRunning)
    def toggle_overlay(self):
        self.voice_status.setText('Overlay removed from standalone companion.')

    def hide_to_tray(self):
        if self.tray is not None and self.background_wake_active():
            self.hide();return
        self.disarm_conversation()
        if self.wake_armed:self.stop_wake()
        if self.recorder.stream is not None:
            self.timer.stop()
            try:self.recorder.stop()
            except Exception:pass
            self.voice_status.setText("Recording discarded; microphone off.")
        if self.tray is not None:self.hide()
    def export_diagnostics(self):
        path,_=QFileDialog.getSaveFileName(self,'Save diagnostic report','SC-CoPilot-diagnostics.json','JSON (*.json)')
        if not path:return
        from .release import export_diagnostics
        self.run_job(lambda:export_diagnostics(self.kb,path),self.diagnostics.setPlainText)
    def export_manifest(self):
        path,_=QFileDialog.getSaveFileName(self,"Export category fingerprints","SC-category-fingerprints.json","JSON (*.json)")
        if path:
            def work():
                from pathlib import Path
                Path(path).write_text(json.dumps(manifest(self.kb),indent=2),encoding="utf-8")
                return "Category fingerprints exported."
            self.run_job(work,self.diagnostics.setPlainText)
    def preview_delta(self):
        from .delta import preview_delta
        path,_=QFileDialog.getOpenFileName(self,"Review trusted category delta","","JSON (*.json)")
        if not path:return
        digest,ok=QInputDialog.getText(self,"Verify delta","SHA-256 from a trusted source:")
        if ok:self.run_job(lambda:preview_delta(self.kb,path,digest.strip()),self.diagnostics.setPlainText)
    def queue_delta(self):
        import re
        if self.pending_delta is not None:
            self.diagnostics.setPlainText('One delta already queued. Cancel it first.');return
        path,_=QFileDialog.getOpenFileName(self,'Select reviewed category delta','','JSON (*.json)')
        if not path:return
        digest,ok=QInputDialog.getText(self,'Trusted checksum','SHA-256 from a trusted source:')
        if not ok:return
        digest=digest.strip()
        if not re.fullmatch(r'[a-fA-F0-9]{64}',digest):self.diagnostics.setPlainText('Trusted SHA-256 required.');return
        if QMessageBox.question(self,'Queue approved update?','Apply this exact reviewed file automatically once the visible application is idle, with no game monitor, voice or crew session active. Checksum and baseline are reverified. Queue is session-only; cancel before application if needed.')!=QMessageBox.StandardButton.Yes:return
        self.pending_delta=(path,digest);self.delta_timer.start();self.diagnostics.setPlainText('One approved delta queued; no changes yet.')
    def cancel_delta(self):
        self.delta_timer.stop();self.pending_delta=None;self.diagnostics.setPlainText('Queued delta cancelled. Already running operations are not interrupted.')
    def idle_for_maintenance(self):
        return not (self.closing or not self.isVisible() or self.worker is not None or self.resource_worker is not None or self.watcher or self.live_worker is not None or self.reminder_worker is not None or self.wake_armed or self.conversation_deadline>time.monotonic() or self.recorder.stream is not None or self.voice_worker is not None or self.question.text().strip() or self.speech.state()!=QProcess.ProcessState.NotRunning or (self.neural and self.neural.active) or self.dialogue_queue)
    def apply_queued_delta(self):
        if self.pending_delta is None or not self.idle_for_maintenance():return
        path,digest=self.pending_delta
        if self.run_job(lambda:f'Queued delta applied: {apply_delta(self.kb,path,digest)} replacement records.',self.diagnostics.setPlainText):
            self.delta_timer.stop();self.pending_delta=None
    def schedule_acquisition(self,*,recurring=False,automatic_apply=False):
        from .scheduled_refresh import validate_batch,ARCHIVES,AUTO
        if self.pending_acquisition is not None:
            self.diagnostics.setPlainText('One acquisition already scheduled. Cancel it first.');return
        category,ok=QInputDialog.getText(self,'Schedule reviewed acquisition','Comma-separated targets (1–8): ships, locations, missions, items_TYPE, commodities_index, lifeforms, galactapedia_index, comm_links_index:',text='ships,locations,missions' if automatic_apply else 'lifeforms')
        if not ok:return
        category=category.strip();version=''
        if not all(name.strip() in ARCHIVES for name in category.split(',')):
            mode,ok=QInputDialog.getItem(self,'Patch selection','Version policy:', ['Automatic Wiki provider default','Fixed exact version'],0,False)
            if not ok:return
            if mode=='Automatic Wiki provider default':version=AUTO
            else:
                version,ok=QInputDialog.getText(self,'Schedule reviewed acquisition','Exact Wiki game-version code:')
                if not ok:return
        try:
            if automatic_apply:
                from .automatic_refresh import scope
                targets=scope(category,version)
            else:targets=validate_batch(category,version)
            category=','.join(name for name,_ in targets);version=version.strip()
        except ValueError as exc:self.diagnostics.setPlainText(str(exc));return
        minutes,ok=QInputDialog.getInt(self,'Schedule reviewed acquisition','Interval (minutes), first acquisition after one interval:' if recurring else 'Delay before idle acquisition (minutes):',1440 if recurring else 60,60 if recurring else 1,10080)
        if not ok:return
        path=None
        if not automatic_apply:
            path,_=QFileDialog.getSaveFileName(self,'New reviewed proposal filename','scheduled-delta.json','JSON (*.json)')
            if not path:return
            from pathlib import Path
            if Path(path).exists():self.diagnostics.setPlainText('Choose a new proposal filename.');return
        cadence=f'Every {minutes} minutes' if recurring else f'Once, after {minutes} minutes'
        scope='automatic provider default; not necessarily your game build' if version==AUTO else version or 'archive'
        action='Apply additive patch and lifeform updates automatically after validation, retaining rollback history. Other archive and commodity index replacements require review.' if automatic_apply else 'Export a proposal without applying it. Move or remove existing proposal files after review to allow the next download.'
        if QMessageBox.question(self,'Authorize scheduled updates?',f'{cadence} and when idle, contact Wiki for {category} [{scope}]. {action} Cancel before start; schedule ends on exit.',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        self.acquisition_repeat=minutes if recurring else 0
        self.pending_acquisition=(category,version,path,time.monotonic()+minutes*60)
        self.acquisition_timer.start();self.diagnostics.setPlainText('Acquisition scheduled for this session; no data downloaded or changed yet.')
    def cancel_acquisition(self):
        self.acquisition_timer.stop();self.pending_acquisition=None;self.acquisition_repeat=0
        self.diagnostics.setPlainText('Scheduled acquisition cancelled. Already running operations are not interrupted.')
    def acquire_when_idle(self):
        if self.pending_acquisition is None:return
        category,version,path,due=self.pending_acquisition
        if time.monotonic()<due or not self.idle_for_maintenance() or self.pending_delta is not None:return
        from pathlib import Path
        if path is not None and self.acquisition_repeat and Path(path).exists():
            self.diagnostics.setPlainText('Recurring acquisition waiting: move or remove the existing proposal after review. No download started.')
            return
        if path is None:
            from .automatic_refresh import run
            operation=lambda:run(self.kb,category,version)
        else:
            from .scheduled_refresh import export_batch
            operation=lambda:export_batch(self.kb,category,version,path)
        from .refresh_coordination import coordinated
        if self.run_job(lambda:coordinated(self.kb,operation),self.diagnostics.setPlainText):
            if self.acquisition_repeat:
                self.pending_acquisition=(category,version,path,time.monotonic()+self.acquisition_repeat*60)
            else:
                self.acquisition_timer.stop();self.pending_acquisition=None
    def schedule_market(self,*,catalog=False):
        from .market_schedule import selection,discover_catalog
        if self.market_schedule is not None:
            self.diagnostics.setPlainText('Cancel existing market schedule before changing it.');return
        try:
            if catalog:names=discover_catalog(self.kb)
            else:
                text,ok=QInputDialog.getText(self,'Schedule UEX refresh','Comma-separated commodity names (1–8):',text='Gold, Agricium, Laranite')
                if not ok:return
                names=selection(text)
        except ValueError as exc:self.diagnostics.setPlainText(str(exc));return
        minutes,ok=QInputDialog.getInt(self,'Schedule UEX refresh','Interval (minutes):',30,15,60)
        if not ok:return
        description=f'{len(names)} locally discovered commodity names, rotating up to 8 per cycle' if catalog else ', '.join(names)
        if QMessageBox.question(self,'Authorize recurring market requests?',f'Request community prices for {description} every {minutes} minutes while idle. Store local reports for offline estimates, not verified live prices. Catalog selection is fixed for this session; some quotes may expire before their next turn. Schedule ends on exit. Continue?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        self.market_cursor=0;self.market_schedule=(names if catalog else ','.join(names),minutes,time.monotonic());self.market_timer.start()
        self.diagnostics.setPlainText('Market refresh scheduled for this session; first request when idle.')
    def cancel_market(self):
        self.market_timer.stop();self.market_schedule=None;self.market_cursor=0
        self.diagnostics.setPlainText('Scheduled market refresh cancelled. Running requests are not interrupted.')
    def refresh_market_when_idle(self):
        if self.market_schedule is None:return
        names,minutes,due=self.market_schedule
        if time.monotonic()<due or not self.idle_for_maintenance() or self.pending_delta is not None:return
        from .market_schedule import refresh,rotate
        batch,next_cursor=rotate(names,self.market_cursor) if isinstance(names,tuple) else (names,0)
        from .refresh_coordination import coordinated
        if self.run_job(lambda:coordinated(self.kb,lambda:refresh(self.kb,batch)),self.diagnostics.setPlainText):
            self.market_cursor=next_cursor;self.market_schedule=(names,minutes,time.monotonic()+minutes*60)
    def configure_trade_alerts(self):
        from .trade_alerts import validate
        from .operations import number
        fields=[]
        for prompt,default in [('Exact game patch',''),('Cargo capacity (SCU)','100'),('Budget (aUEC)','100000'),('Transaction expenses (aUEC)','500'),('Maximum source observation age (minutes)','60'),('Minimum estimated profit (aUEC)','10000')]:
            value,ok=QInputDialog.getText(self,'Local trade opportunity alerts',prompt,text=default)
            if not ok:return
            fields.append(value.strip())
        try:config=validate(fields[0],*[number(v,0,1e12) for v in fields[1:]])
        except ValueError as exc:self.diagnostics.setPlainText(str(exc));return
        if QMessageBox.question(self,'Enable local trade alerts?','Evaluate cached community reports every five minutes while idle. Show at most three new estimates per scan; repeat routes suppressed for 30 minutes. No internet requests, game actions or guaranteed profit. Session only.',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        self.trade_alert_session+=1;self.trade_alert_seen={};self.trade_alert_config=config;self.trade_alert_due=time.monotonic()
        self.trade_alert_timer.start();self.diagnostics.setPlainText('Trade alerts enabled for this session. No network access authorized.')
    def stop_trade_alerts(self):
        self.trade_alert_timer.stop();self.trade_alert_session+=1;self.trade_alert_config=None;self.trade_alert_seen={}
        self.diagnostics.setPlainText('Trade opportunity alerts disabled.')
    def scan_trade_alerts(self):
        if self.trade_alert_config is None or time.monotonic()<self.trade_alert_due or not self.idle_for_maintenance() or self.pending_delta is not None:return
        from .trade_alerts import scan
        config=self.trade_alert_config;session=self.trade_alert_session
        if self.run_job(lambda:json.dumps(scan(self.kb,config),ensure_ascii=False),lambda text:self.deliver_trade_alerts(text,session)):
            self.trade_alert_due=time.monotonic()+300
    def deliver_trade_alerts(self,text,session):
        if session!=self.trade_alert_session or self.trade_alert_config is None:return
        from .trade_alerts import admit
        try:rows=json.loads(text)
        except ValueError:
            self.diagnostics.setPlainText('Local trade alert scan failed; no recommendation issued.');return
        if not isinstance(rows,list):return
        messages,self.trade_alert_seen=admit(rows,self.trade_alert_seen,time.monotonic())
        if messages:self.output.appendPlainText('Cached trade opportunities (verify actual prices and routes):\n'+'\n'.join(messages))
    def configure_price_alerts(self):
        from .price_alerts import validate
        from .operations import number
        values=[]
        for prompt,default in [('Exact game patch',''),('Minimum absolute price change (%)','10'),('Maximum source age for both observations (minutes)','120')]:
            value,ok=QInputDialog.getText(self,'Local price change alerts',prompt,text=default)
            if not ok:return
            values.append(value.strip())
        try:config=validate(values[0],number(values[1],.1,1000),number(values[2],1,1440))
        except ValueError as exc:self.diagnostics.setPlainText(str(exc));return
        if QMessageBox.question(self,'Enable price change alerts?','Compare the two latest recent observations per commodity, terminal and side every five minutes while idle. Exclude conflicts; suppress repeat observations. Local history only, no internet or game actions. Session only.',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        self.price_alert_session+=1;self.price_alert_seen=set();self.price_alert_config=config;self.price_alert_due=time.monotonic()
        self.price_alert_timer.start();self.diagnostics.setPlainText('Local price change alerts enabled for this session.')
    def stop_price_alerts(self):
        self.price_alert_timer.stop();self.price_alert_session+=1;self.price_alert_config=None;self.price_alert_seen=set()
        self.diagnostics.setPlainText('Price change alerts disabled.')
    def scan_price_alerts(self):
        if self.price_alert_config is None or time.monotonic()<self.price_alert_due or not self.idle_for_maintenance() or self.pending_delta is not None:return
        from .price_alerts import scan
        config=self.price_alert_config;session=self.price_alert_session
        if self.run_job(lambda:json.dumps(scan(self.kb,config),ensure_ascii=False),lambda text:self.deliver_price_alerts(text,session)):
            self.price_alert_due=time.monotonic()+300
    def deliver_price_alerts(self,text,session):
        if session!=self.price_alert_session or self.price_alert_config is None:return
        from .price_alerts import admit
        try:rows=json.loads(text)
        except ValueError:
            self.diagnostics.setPlainText('Price alert scan failed; no recommendation issued.');return
        if not isinstance(rows,list):return
        messages,self.price_alert_seen=admit(rows,self.price_alert_seen,time.time(),self.price_alert_config[2])
        if messages:self.output.appendPlainText('Historical price changes (not live quotes):\n'+'\n'.join(messages))
    def save_sync_presets(self):
        from .sync_settings import capture,save
        try:
            preset=capture(self.pending_acquisition,self.acquisition_repeat,self.market_schedule)
            if preset['wiki'] is None and preset['market'] is None:
                self.diagnostics.setPlainText('No active recurring schedules to save. Existing preset unchanged.');return
            if QMessageBox.question(self,'Save synchronization settings?','Replace saved presets with the current recurring schedules? Authorization will not persist across restarts.',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
            save(self.sync_settings_path,preset)
            self.diagnostics.setPlainText('Synchronization presets saved locally. Resume and authorize them in a future session.')
        except (ValueError,OSError) as exc:self.diagnostics.setPlainText('Preset save failed: '+str(exc)[:300])
    def resume_sync_presets(self):
        from .sync_settings import load
        from .market_schedule import discover_catalog
        from pathlib import Path
        if self.pending_acquisition is not None or self.market_schedule is not None:
            self.diagnostics.setPlainText('Cancel active acquisition and market schedules before resuming presets.');return
        try:
            preset=load(self.sync_settings_path)
            wiki,market=preset['wiki'],preset['market']
            if wiki and wiki['path'] is not None:
                target=Path(wiki['path'])
                if target.resolve() in (self.kb.path.resolve(),self.sync_settings_path.resolve(),self.settings_path.resolve()) or not target.parent.is_dir():
                    raise ValueError('Invalid or unavailable proposal destination.')
            names=None
            if market:names=discover_catalog(self.kb) if market['catalog'] else ','.join(market['names'])
            descriptions=[]
            if wiki:descriptions.append(f"Wiki: {wiki['targets']} [{wiki['version'] or 'archive'}] every {wiki['minutes']} min; "+('automatic additive application' if wiki['automatic'] else 'review-only proposal: '+wiki['path']))
            if market:descriptions.append(f"UEX: {len(names)} catalog commodities" if market['catalog'] else 'UEX: '+names)
            if market:descriptions.append(f"UEX interval: {market['minutes']} min")
            if not descriptions:self.diagnostics.setPlainText('No saved schedules.');return
            if QMessageBox.question(self,'Authorize saved schedules?', '\n'.join(descriptions)+'\nRun only while idle, until cancelled or this session ends?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
            now=time.monotonic()
            if wiki:
                self.acquisition_repeat=wiki['minutes']
                self.pending_acquisition=(wiki['targets'],wiki['version'],wiki['path'],now+wiki['minutes']*60)
                self.acquisition_timer.start()
            if market:
                self.market_cursor=0
                self.market_schedule=(names,market['minutes'],now)
                self.market_timer.start()
            self.diagnostics.setPlainText('Saved synchronization schedules authorized for this session.')
        except (ValueError,OSError) as exc:self.diagnostics.setPlainText('Preset resume failed: '+str(exc)[:300])
    def forget_sync_presets(self):
        if QMessageBox.question(self,'Forget saved schedules?','Delete saved synchronization presets? Active session schedules are not changed.',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        try:self.sync_settings_path.unlink(missing_ok=True);self.diagnostics.setPlainText('Saved presets removed. Active schedules unchanged.')
        except OSError as exc:self.diagnostics.setPlainText('Preset removal failed: '+type(exc).__name__)
    def verified_delta(self):
        path,_=QFileDialog.getOpenFileName(self,"Select trusted category delta","","JSON (*.json)")
        if not path:return
        digest,ok=QInputDialog.getText(self,"Verify delta","SHA-256 from a trusted source:")
        if not ok:return
        if QMessageBox.question(self,"Apply delta?","Replace only listed categories after baseline verification?")!=QMessageBox.StandardButton.Yes:return
        def work():
            try:return f"Delta applied: {apply_delta(self.kb,path,digest.strip())} replacement records."
            except ValueError as exc:return str(exc)
        self.run_job(work,self.diagnostics.setPlainText)
    def preview_snapshot(self):
        from .snapshot_review import preview
        path,_=QFileDialog.getOpenFileName(self,'Review trusted knowledge snapshot','','Knowledge (*.zip *.json)')
        if not path:return
        digest,ok=QInputDialog.getText(self,'Verify snapshot','Independently trusted SHA-256:')
        if not ok:return
        def work():
            try:return preview(self.kb,path,digest.strip())
            except (ValueError,OSError) as exc:return 'Snapshot preview failed: '+str(exc)[:500]
        self.run_job(work,self.diagnostics.setPlainText)

    def verified_import(self):
        from .snapshot_review import replace
        path,_=QFileDialog.getOpenFileName(self,'Select the reviewed trusted knowledge snapshot','','Knowledge (*.zip *.json)')
        if not path:return
        digest,ok=QInputDialog.getText(self,'Verify snapshot','Same independently trusted SHA-256 used for preview:')
        if not ok:return
        if QMessageBox.question(self,'Replace knowledge?','Replace all current knowledge and category rollback history? A complete private database recovery copy will be created first. Import retains player records; full recovery restores them to backup time. Preview the snapshot first if not already reviewed.',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        if self.full_import_blocked():return
        def work():
            try:return replace(self.kb,path,digest.strip())
            except (ValueError,OSError) as exc:return 'Snapshot import failed: '+str(exc)[:500]
        self.run_job(work,self.diagnostics.setPlainText)

    def check_health(self):
        def work():
            with self.kb.connect() as db: count=db.execute('SELECT count(*) FROM records').fetchone()[0]
            try:
                opener=urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
                with opener.open('http://127.0.0.1:11434/api/tags',timeout=3) as r: ollama=f'HTTP {r.status}'
            except OSError:ollama='Unavailable'
            return f'Knowledge records: {count}\nOllama: {ollama}\nAudio capture dependency: {bool(importlib.util.find_spec("sounddevice"))}\nWhisper dependency: {bool(importlib.util.find_spec("faster_whisper"))}\nPlatform: {sys.platform}\nData: {DATA}\nGame monitor: {self.current_context()}'
        self.run_job(work,self.diagnostics.setPlainText)
    def run_job(self, operation, callback=None):
        if self.closing:return False
        if self.worker is not None or self.recorder.stream is not None or self.voice_worker is not None:
            self.voice_status.setText('Another operation is active; try again when it finishes.'); return False
        self.stop_wake() if self.wake_armed else None
        for b in self.buttons: b.setEnabled(False)
        self.worker=Worker(operation)
        self.foreground_callback=callback or self.output.appendPlainText
        self.worker.done.connect(self.deliver_job)
        self.worker.finished.connect(self.enable)
        self.worker.start()
        return True
    def deliver_job(self,text):
        if not self.closing and self.sender() is self.worker and self.foreground_callback is not None:
            self.foreground_callback(text)
    def enable(self):
        worker=self.worker; self.worker=None;self.foreground_callback=None
        if worker is not None: worker.deleteLater()
        if not self.closing:
            for b in self.buttons: b.setEnabled(True)
    def ask(self):
        if self.worker is not None or self.recorder.stream is not None or self.voice_worker is not None:
            self.voice_status.setText('Another operation is active; your question is retained.');return
        q=self.question.text().strip()
        if not q: return
        from .game_input_policy import preview
        from .manual_awareness import voice_response
        command_preview=voice_response(self.manual_awareness,q,time.monotonic())
        if command_preview is None:command_preview=preview(q,{phrase:field.text() for phrase,field in self.voice_command_keys.items()})
        if command_preview is not None:
            self.question.clear();self.output.appendPlainText('\nYou: '+q);self.show_reply(command_preview);return
        model=self.model.text().strip(); context=self.current_context()
        monitor=self.resource_monitor if self.resource_monitor_enabled.isChecked() else None
        def work():
            profile=preferences(self.kb)
            return answer(q,self.kb,Ollama(model,profile.get('performance','light')),context,resource_monitor=monitor)
        if self.run_job(work,lambda text:self.show_command_reply(q,text)):
            self.question.clear(); self.output.appendPlainText('\nYou: '+q)
    def show_command_reply(self,question,text):
        if question=='/profile-clear' or question.startswith('/profile-set '):
            p=preferences(self.kb)
            key=question[len('/profile-set '):].partition('|')[0].strip()
            cleared=question=='/profile-clear'
            if cleared or key=='private':self.private_conversation.setChecked(p.get('private')=='on')
            if cleared or key in ('gpu_adapter','gpu_bound'):
                self.gpu_adapter.setText(p.get('gpu_adapter',''))
                self.gpu_bound.setChecked(p.get('gpu_bound')=='on')
            for pref,field in self.verbosity_fields.items():
                if cleared or key==pref:field.setCurrentText(p.get(pref,'medium'))
            if cleared or key=='persona':self.persona.setCurrentText(p.get('persona','balanced'))
            if cleared or key=='performance':self.performance.setCurrentText(p.get('performance','light'))
            if cleared or key=='workload':self.workload.setCurrentText(p.get('workload','manual'))
            for pref,field in [('tools',self.model_tools),('memory',self.older_memory),('hybrid',self.hybrid),*self.advanced_preferences.items()]:
                if cleared or key==pref:field.setChecked(p.get(pref)=='on')
            from .model_policy import DEFAULTS
            for pref,field in self.resource_fields.items():
                if cleared or key==pref:field.setValue(int(p.get(pref,DEFAULTS[pref])))
        self.show_reply(text)

    def show_reply(self,text):
        self.output.appendReply(text)
        if self.speak_replies.isChecked():
            from .voice_review import reply_for_speech
            self.speak(reply_for_speech(text,self.verbosity_fields['speech_verbosity'].currentText()))
    def import_kb(self):
        # Retire the legacy unverified desktop replacement route; preserve one reviewed path.
        self.tabs.setCurrentIndex(3)
        self.verified_import()

    def integration_policy(self):
        from .game_input_policy import policy
        from .telemetry_provider import capability_report
        self.output.appendPlainText(policy()+'\n'+capability_report())
        self.voice_status.setText('Unapproved game integrations are blocked.')
    def find_log(self):
        self.integration_policy()

    def select_log(self):
        self.integration_policy()

    def start_watch(self,path):
        self.integration_policy()

    def update_log_observation(self,state):
        if not self.closing and self.sender() is self.watcher:
            self.log_observation=state;self.refresh_observation_overlay()
    def update_context(self,state):
        if not self.closing and self.sender() is self.watcher:
            self.context=state; self.status.setText(state[:500])
    def record_event(self,kind,value):
        if not self.closing and self.sender() is self.watcher and self.journal_enabled.isChecked():
            try:journal_event(self.kb,kind,value)
            except Exception as exc:self.output.appendPlainText("Journal write failed: "+type(exc).__name__)
    def toggle_local_reminders(self,enabled):
        if self.closing:return
        self.reminder_session+=1;self.reminder_seen.clear()
        if enabled:self.reminder_timer.start();self.check_local_reminders()
        else:self.reminder_timer.stop()
    def check_local_reminders(self):
        if self.closing:return
        if not self.local_reminders.isChecked() or self.resource_worker is not None or self.worker is not None or self.reminder_worker is not None or self.recorder.stream is not None or self.wake_armed or self.voice_worker is not None:return
        from .completion import local_notices
        session=self.reminder_session
        self.reminder_worker=Worker(lambda:json.dumps(local_notices(self.kb),ensure_ascii=False))
        self.reminder_worker.done.connect(lambda text:self.deliver_local_reminders(text,session))
        self.reminder_worker.finished.connect(self.release_reminder_worker)
        self.reminder_worker.start()
    def release_reminder_worker(self):
        worker=self.reminder_worker;self.reminder_worker=None
        if worker is not None:worker.deleteLater()
    def deliver_local_reminders(self,text,session):
        if self.closing or not self.local_reminders.isChecked() or session!=self.reminder_session:return
        try: notices=json.loads(text)
        except ValueError:return
        if not isinstance(notices,dict):return
        from .notice_policy import fresh_notices,spoken_summary
        fresh,self.reminder_seen,omitted=fresh_notices(notices,self.reminder_seen)
        if fresh:
            self.output.appendPlainText('Local reminders (manual records):\n'+'\n'.join(fresh))
            if omitted:self.output.appendPlainText(f'{omitted} additional reminders omitted; review your records.')
            if self.can_speak_notice():self.speak(spoken_summary(fresh,omitted))
    def can_speak_notice(self):
        return self.notice_speech_gate.admit(time.monotonic(),enabled=self.speak_alerts.isChecked(),visible=self.isVisible() or (self.tray is not None and self.tray_alerts.isChecked()),
                         busy=self.worker is not None,recording=self.recorder.stream is not None,
                         transcribing=self.voice_worker is not None,wake=self.wake_armed,
                         conversation=self.conversation_deadline>time.monotonic(),
                         speech=self.speech.state()!=QProcess.ProcessState.NotRunning or bool(self.neural and self.neural.active),
                         dialogue=bool(self.dialogue_queue),draft=bool(self.question.text().strip()))
    def show_alert(self,message):
        if not self.closing and self.sender() is self.watcher and self.alerts.isChecked():
            self.output.appendPlainText('Notice: '+message)
            if self.can_speak_notice():
                from .fleet_tools import callout
                kind='disconnect' if message.startswith('Log reports disconnect') else 'build' if message.startswith('Observed game build') else None
                self.speak((callout(kind,self.persona.currentText())+' ' if kind else '')+message)
    def stop_watch(self):
        if self.watcher:
            self.watcher.requestInterruption()
            if not self.watcher.wait(6500):
                self.output.appendPlainText('Monitor is still stopping; try again.'); return False
            self.watcher.deleteLater();self.watcher=None
        self.log_observation=None;self.context='Monitoring disabled.'; self.status.setText(self.context); self.refresh_observation_overlay()
        return True
    def clear(self):
        if self.live_worker is not None:
            self.voice_status.setText('Stop telemetry monitoring before clearing memory.');return
        if self.worker is not None or self.voice_worker is not None or self.recorder.stream is not None or self.reminder_worker is not None:
            self.voice_status.setText('Finish active operations before clearing memory.');return
        if QMessageBox.question(self,"Clear memory?","Delete local conversations, player preferences, saved gameplay context presets, operational lessons, in-memory monitoring debrief and voice training results, wake test statistics, ambient baseline, selected vocabulary and saved voice profiles? Hangar, inventory and separately recorded telemetry history are retained. Existing backups are unaffected.") != QMessageBox.StandardButton.Yes:return
        if self.live_worker is not None or self.worker is not None or self.voice_worker is not None or self.recorder.stream is not None or self.reminder_worker is not None:
            self.voice_status.setText('Operation started during confirmation; memory unchanged.');return
        from .memory_state import clear_personal
        try:clear_personal(self.kb)
        except Exception as exc:
            self.voice_status.setText('Memory clear failed; database changes rolled back: '+type(exc).__name__);return
        self.output.clear(); self.persona.setCurrentText("balanced"); self.performance.setCurrentText("light"); self.model_tools.setChecked(False); self.older_memory.setChecked(False)
        for field in self.verbosity_fields.values():field.setCurrentText('medium')
        for field in self.advanced_preferences.values():field.setChecked(False)
        self.private_conversation.setChecked(preferences(self.kb).get('private')=='on')
        from .model_policy import DEFAULTS as policy_defaults
        self.workload.setCurrentText('manual');self.gpu_adapter.clear();self.hybrid.setChecked(False);self.gpu_bound.setChecked(False)
        for key,field in self.resource_fields.items():field.setValue(int(policy_defaults[key]))
        self.reminder_session+=1;self.reminder_seen.clear()
        self.transition_tracker.reset();self.transition_history.clear();self.live_state.clear_gameplay_events();self.live_state.clear_debrief()
        self.clear_voice_vocabulary();self.training_result.clear();self.voice_rules.clear();self.transcription_rules=()
        self.voice_corrections.setChecked(False);self.voice_learning.setChecked(False);self.transcription_learning=False;self.training_candidates=()
        self.voice_profile_status.setText('Voice profiles and session rules cleared.')
        self.clear_noise_calibration();self.reset_wake_trials()
        self.disarm_conversation();self.stop_speech()
    def closeEvent(self,event):
        if not self.closing:
            self.closing=True
            self.setEnabled(False)
            for timer in (self.transition_timer,self.resource_timer,self.integrity_timer,self.delta_timer,
                          self.acquisition_timer,self.knowledge_sync_timer,self.release_timer,self.market_timer,self.trade_alert_timer,self.price_alert_timer,
                          self.reminder_timer,self.patch_timer,self.live_timer):
                timer.stop()
            self.pending_delta=None;self.pending_acquisition=None;self.acquisition_repeat=0
            self.market_schedule=None;self.market_cursor=0
            self.trade_alert_session+=1;self.trade_alert_config=None;self.trade_alert_seen={}
            self.price_alert_session+=1;self.price_alert_config=None;self.price_alert_seen=set()
            self.resource_epoch+=1;self.reminder_session+=1
            if self.live_stop is not None:self.live_stop.set()
            if self.watcher is not None:self.watcher.requestInterruption()
            try:self.global_voice.disable()
            except OSError:pass
            self.disarm_conversation();self.stop_speech()
            self.output.appendPlainText('Closing: no new operations admitted. Waiting for active workers to finish safely.')
        if self.live_worker is not None and not self.live_worker.isRunning():self.stop_live_telemetry()
        if self.watcher is not None and not self.watcher.isRunning():self.stop_watch()
        busy=any(w is not None for w in (self.worker,self.voice_worker,self.reminder_worker,
                                         self.resource_worker,self.live_worker,self.watcher))
        audio_busy=self.wake.state()!=QProcess.ProcessState.NotRunning or self.speech.state()!=QProcess.ProcessState.NotRunning or (self.neural is not None and self.neural.process.state()!=QProcess.ProcessState.NotRunning)
        if busy or audio_busy:
            self.voice_status.setText('Closing safely; waiting for active operations.')
            self.shutdown_timer.start(250);event.ignore();return
        self.shutdown_timer.stop()
        if self.tray:self.tray.hide()
        event.accept()

def main():
    app=QApplication(sys.argv); window=Window(); window.show()
    marker=DATA/'setup-seen'
    if not marker.exists():
        QMessageBox.information(window,'Welcome — first-run checklist',
            '1. Diagnostics: Acquire initial knowledge / refresh, or import a trusted snapshot.\n2. Install Ollama separately and pull qwen2.5:3b, or select Offline in Settings.\n3. Optional voice: select a complete local Whisper model folder.\n4. Optional background voice: review Settings > Voice. Live game integrations are blocked.\nNo microphone, monitoring, downloads or cloud AI start automatically.')
        window.show_setup()
        try:marker.write_text(VERSION,encoding='utf-8')
        except OSError:pass
    return app.exec()
,line)
            if heading:line=heading[1]
            line=re.sub(r'^\s*[-*]\s+', '• ',line)
            for i,part in enumerate(re.split(r'\*\*([^*\n]+)\*\*',line)):
                fmt=QTextCharFormat()
                if heading or i%2:fmt.setFontWeight(QFont.Weight.Bold.value)
                cursor.insertText(part,fmt)
        excess=self.document().characterCount()-1-MAX_DISPLAY_CHARS
        if excess>0:
            trim=QTextCursor(self.document())
            trim.setPosition(0)
            trim.setPosition(excess,QTextCursor.MoveMode.KeepAnchor)
            trim.removeSelectedText()
        self.setTextCursor(cursor)
        self.ensureCursorVisible()
    def setPlainText(self,text):
        from .resource_limits import display_excerpt
        super().setPlainText(display_excerpt(text))

class WrappedNote(QLabel):
    """Keep all wrapped lines visible even in a height-constrained form."""
    def __init__(self,text,parent=None):
        super().__init__(text,parent)
        self.setWordWrap(True)
        self.setAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignTop)
        self.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Minimum)
        self.setContentsMargins(0,4,0,4)
        self.fit_height()
    def fit_height(self):
        width=max(1,self.width())
        height=max(self.fontMetrics().lineSpacing()*2+8,self.heightForWidth(width))
        if self.minimumHeight()!=height:self.setMinimumHeight(height)
    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.fit_height()
    def changeEvent(self,event):
        super().changeEvent(event)
        self.fit_height()

class SettingsColumns(QScrollArea):
    """Two logical stacks on wide screens, one vertical stack on narrow screens."""
    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        page=QWidget();outer=QVBoxLayout(page)
        panel=QWidget();panel.setMaximumWidth(1600)
        self.columns=QBoxLayout(QBoxLayout.Direction.LeftToRight,panel)
        self.forms=[]
        for _ in range(2):
            stack=QWidget();form=QFormLayout(stack)
            form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
            form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
            self.columns.addWidget(stack,1,Qt.AlignmentFlag.AlignTop)
            self.forms.append(form)
        outer.addWidget(panel,0,Qt.AlignmentFlag.AlignHCenter);outer.addStretch()
        self.setWidget(page)
    def update_columns(self,width):
        # Use logical pixels and current font size rather than physical monitor resolution.
        threshold=max(950, self.fontMetrics().averageCharWidth()*145)
        direction=QBoxLayout.Direction.LeftToRight if width>=threshold else QBoxLayout.Direction.TopToBottom
        if self.columns.direction()!=direction:self.columns.setDirection(direction)
    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.update_columns(self.viewport().width())

class ResponsiveActions(QWidget):
    """Pair adjacent action buttons on wide pages; keep other controls full width."""
    def __init__(self):
        super().__init__()
        self.grid=QGridLayout(self)
        self.grid.setContentsMargins(0,0,0,0)
        self.widgets=[]
        self.wide=False
        self.grid.setColumnStretch(0,1)
        self.grid.setColumnStretch(1,1)
        self.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Preferred)
    def addWidget(self,widget):
        self.widgets.append(widget)
        self.reflow()
    def addStretch(self):
        pass
    def reflow(self):
        while self.grid.count(): self.grid.takeAt(0)
        row=col=0
        for widget in self.widgets:
            if self.wide and isinstance(widget,QPushButton):
                self.grid.addWidget(widget,row,col)
                col+=1
                if col==2: row+=1;col=0
            else:
                if col:row+=1;col=0
                self.grid.addWidget(widget,row,0,1,2)
                row+=1
        self.grid.invalidate()
    def resizeEvent(self,event):
        super().resizeEvent(event)
        longest=max((w.minimumSizeHint().width() for w in self.widgets
                     if isinstance(w,QPushButton)),default=0)
        wide=self.width()>=max(860,2*longest+self.grid.spacing()+12)
        if wide!=self.wide:
            self.wide=wide
            self.reflow()

def action_panel(page):
    outer=QVBoxLayout(page)
    actions=ResponsiveActions()
    outer.addWidget(actions)
    outer.addStretch()
    return actions

class Worker(QThread):
    done = Signal(str)
    def __init__(self, operation):
        super().__init__()
        self.operation = operation
    def run(self):
        try: result=str(self.operation())
        except Exception as exc: result=f'Operation failed: {type(exc).__name__}'
        finally: self.operation=None
        self.done.emit(result)

class Watcher(QThread):
    def __init__(self,*args,**kwargs):
        raise PermissionError('Live game log monitoring is not authorized in this build.')

class Window(QWidget):
    def __init__(self):
        super().__init__()
        from .wheel_guard import FormWheelGuard
        self.wheel_guard=FormWheelGuard(self)
        self.closing=False
        self.shutdown_timer=QTimer(self);self.shutdown_timer.setSingleShot(True);self.shutdown_timer.timeout.connect(self.close)
        self.foreground_callback=None
        self.setWindowTitle('Krypt_Stalker | '+VERSION+' preview')
        self.resize(980,720)
        self.kb = Knowledge(DATA/'knowledge.sqlite')
        self.watcher = None
        self.global_voice=GlobalVoiceHotkey()
        self.wake_deadline=0
        self.conversation_deadline=0; self.wake_capture=False; self.pending_voice=None
        from .voice_review import TranscriptGate
        self.transcript_gate=TranscriptGate();self.transcription_generation=None
        self.dialogue_queue=[]; self.dialogue_deadline=0
        self.context = 'Monitoring disabled.'
        self.log_observation=None
        from .state_transitions import Tracker
        from collections import deque
        self.transition_tracker=Tracker();self.transition_history=deque(maxlen=100)
        self.transition_timer=QTimer(self);self.transition_timer.setInterval(1000);self.transition_timer.timeout.connect(self.track_game_transitions)
        from .live_telemetry import LiveState
        self.live_state=LiveState();self.live_worker=None;self.live_stop=None
        self.live_timer=QTimer(self);self.live_timer.setInterval(1000);self.live_timer.timeout.connect(self.refresh_live_status)
        self.worker = None
        from .resource_monitor import SessionMonitor
        self.resource_monitor=SessionMonitor();self.resource_worker=None;self.resource_epoch=0
        self.resource_timer=QTimer(self);self.resource_timer.setInterval(30000);self.resource_timer.timeout.connect(self.sample_resources)
        self.pending_delta=None
        self.pending_acquisition=None;self.acquisition_repeat=0
        self.market_schedule=None;self.market_cursor=0
        self.trade_alert_config=None;self.trade_alert_seen={};self.trade_alert_session=0;self.trade_alert_due=0
        self.price_alert_config=None;self.price_alert_seen=set();self.price_alert_session=0;self.price_alert_due=0
        self.price_alert_timer=QTimer(self);self.price_alert_timer.setInterval(60000);self.price_alert_timer.timeout.connect(self.scan_price_alerts)
        self.trade_alert_timer=QTimer(self);self.trade_alert_timer.setInterval(60000);self.trade_alert_timer.timeout.connect(self.scan_trade_alerts)
        self.market_timer=QTimer(self);self.market_timer.setInterval(60000);self.market_timer.timeout.connect(self.refresh_market_when_idle)
        self.acquisition_timer=QTimer(self);self.acquisition_timer.setInterval(60000);self.acquisition_timer.timeout.connect(self.acquire_when_idle)
        self.delta_timer=QTimer(self);self.delta_timer.setInterval(2000);self.delta_timer.timeout.connect(self.apply_queued_delta)
        self.knowledge_sync_settings=QSettings(str(DATA/'knowledge-sync.ini'),QSettings.Format.IniFormat)
        self.knowledge_sync_timer=QTimer(self);self.knowledge_sync_timer.setInterval(60000);self.knowledge_sync_timer.timeout.connect(self.knowledge_sync_tick)
        self.release_settings=QSettings(str(DATA/'release-check.ini'),QSettings.Format.IniFormat)
        self.release_timer=QTimer(self);self.release_timer.setInterval(60000);self.release_timer.timeout.connect(self.release_tick)
        self.settings_path = DATA/'desktop-settings.json'
        self.sync_settings_path=DATA/'sync-presets.json'
        settings = load(self.settings_path)
        self.recorder = Recorder(); self.transcriber = Transcriber(); self.voice_worker = None
        self.training_reference=None
        from .wake_training import Trials
        self.wake_trials=Trials();self.wake_trial=None
        self.noise_capture=False;self.noise_reference=None;self.noise_device=None;self.recording_device=None
        self.voice_terms=[];self.transcription_hints=False
        self.voice_rules=[];self.transcription_rules=()
        self.training_candidates=();self.transcription_learning=False;self.transcription_adaptive=False
        self.speech = QProcess(self); self.speech.started.connect(self.send_speech)
        self.speech.errorOccurred.connect(self.speech_error)
        self.speech.finished.connect(self.speech_finished)
        self.speech_payload = b''
        self.neural = None
        self.wake=QProcess(self); self.wake.started.connect(self.send_wake); self.wake.finished.connect(self.wake_finished); self.wake.errorOccurred.connect(self.wake_error); self.wake_payload=b''; self.wake_armed=False
        self.timer = QTimer(self); self.timer.setSingleShot(True); self.timer.timeout.connect(self.finish_recording)
        self.hold_timer=QTimer(self); self.hold_timer.setInterval(40); self.hold_timer.timeout.connect(self.check_global_hold)
        from .theme import stylesheet
        self.base_style=stylesheet(13)
        self.setStyleSheet(self.base_style)
        layout = QVBoxLayout(self)
        header=QLabel('KRYPT_STALKER     ·     LOCAL OPERATIONS'); header.setStyleSheet('font-size:22px; font-weight:bold; color:#c6b1e4;'); layout.addWidget(header)
        layout.addWidget(QLabel('Unofficial fan project • Read-only game integration • Local AI'))
        self.status = QLabel(self.context); self.status.setWordWrap(True); layout.addWidget(self.status)
        self.live_deck_status=QLabel('Experimental telemetry disabled.');self.live_deck_status.setWordWrap(True);layout.addWidget(self.live_deck_status)
        tabs=ClickTabWidget(); layout.addWidget(tabs)
        chat=QWidget(); tabs.addTab(chat,'Command deck'); cl=QVBoxLayout(chat)
        self.output = BoundedOutput(); self.output.setReadOnly(True); cl.addWidget(self.output)
        self.question = QLineEdit(); self.question.setMaxLength(33000); self.question.setPlaceholderText('Ask about Star Citizen…'); cl.addWidget(self.question)
        row=QHBoxLayout(); cl.addLayout(row); self.buttons=[]
        def button(parent,name,fn,busy=True):
            b=QPushButton(name); b.clicked.connect(fn); parent.addWidget(b)
            if busy: self.buttons.append(b)
            return b
        button(row,'Ask',self.ask)
        self.ptt=QPushButton('Hold to talk'); row.addWidget(self.ptt)
        self.ptt.pressed.connect(self.begin_recording); self.ptt.released.connect(self.finish_recording)
        self.buttons.append(self.ptt)
        button(row,'Stop speech',self.stop_speech,False)
        wake_row=QHBoxLayout();cl.addLayout(wake_row)
        button(wake_row,'Arm wake phrase (60s)',self.arm_wake,False); button(wake_row,'Arm wake (10 min)',self.arm_extended_wake,False); button(wake_row,'Disarm',self.disarm_conversation,False)
        button(cl,'Hands-free conversation (10 min, opt-in)',self.start_conversation,False)
        self.conversation_timer=QTimer(self); self.conversation_timer.setInterval(1000); self.conversation_timer.timeout.connect(self.conversation_tick)
        self.dialogue_timer=QTimer(self); self.dialogue_timer.setInterval(200); self.dialogue_timer.timeout.connect(self.dialogue_tick)
        self.voice_status=QLabel('Microphone off. Voice transcription is reviewed before sending.'); self.voice_status.setWordWrap(True); layout.addWidget(self.voice_status)
        self.shortcut=QShortcut(QKeySequence('Ctrl+Return'),self); self.shortcut.activated.connect(self.toggle_recording)
        self.question.returnPressed.connect(self.ask)
        ops=QWidget(); ops_scroll=QScrollArea();ops_scroll.setWidgetResizable(True);ops_scroll.setWidget(ops);tabs.addTab(ops_scroll,'Operations'); ol=action_panel(ops)
        for label,fn in [('Game integration policy',self.integration_policy),('Import knowledge',self.import_kb),('Show hangar',lambda:self.run_command('/hangar')),('Show inventory',lambda:self.run_command('/inventory')),('Show profile',lambda:self.run_command('/profile')),('Clear memory',self.clear)]: button(ol,label,fn)
        self.alerts=QCheckBox('Display new disconnect/build notifications'); self.alerts.setChecked(settings['alerts']); self.alerts.setChecked(False);self.alerts.setEnabled(False);ol.addWidget(self.alerts)
        self.local_reminders=QCheckBox('Local manual-record reminders (session only)'); ol.addWidget(self.local_reminders)
        self.reminder_timer=QTimer(self); self.reminder_timer.setInterval(60000); self.reminder_timer.timeout.connect(self.check_local_reminders)
        self.reminder_worker=None; self.reminder_seen=set(); self.reminder_session=0
        from .notice_policy import NoticeSpeechGate
        self.notice_speech_gate=NoticeSpeechGate()
        self.local_reminders.toggled.connect(self.toggle_local_reminders)
        from .manual_awareness import ManualAwareness
        self.manual_awareness=ManualAwareness()
        button(ol,'Enter current HUD reading manually',self.enter_manual_reading)
        button(ol,'Review manual observations and priorities',self.review_manual_readings)
        button(ol,'Clear manual readings',self.clear_manual_readings)
        self.manual_alerts=QCheckBox('Announce newly entered condition warnings (session only)');ol.addWidget(self.manual_alerts)
        self.journal_enabled=QCheckBox('Record new recognized game events in local journal (session only)'); self.journal_enabled.setChecked(False);self.journal_enabled.setEnabled(False);ol.addWidget(self.journal_enabled)
        button(ol,'Show session journal',lambda:self.run_command('/journal'))
        self.legacy_overlay_opacity=settings['overlay_opacity']  # preserve old setting without creating a window
        button(ol,'Import normalized hangar JSON',self.import_hangar_file)
        button(ol,'Export session journal (JSON)',self.export_session_file)
        button(ol,'Replay historical log',self.replay_log)
        button(ol,'Review structured observation replay (JSON)',self.replay_observations)
        button(ol,'Review unified game observations',self.review_game_state)
        button(ol,'Assess current ship condition',self.review_ship_condition)
        button(ol,'Review current engineering observations',self.review_engineering_observations)
        button(ol,'Review vehicle access indicators',self.review_vehicle_access)
        button(ol,'Review current equipment observations',self.review_equipment_observations)
        button(ol,'Review current character vitals and environment',self.review_actor_observations)
        button(ol,'Review activity-specific recommendations',self.review_activity_advice)
        button(ol,'Review unified decision support',self.review_decision_support)
        self.transition_enabled=QCheckBox('Track observation transitions (session only, in memory)');self.transition_enabled.setChecked(False);self.transition_enabled.setEnabled(False);ol.addWidget(self.transition_enabled)
        self.transition_enabled.toggled.connect(self.toggle_transitions)
        button(ol,'Review recent observation transitions',self.review_transitions)
        button(ol,'Inspect trusted telemetry descriptor (offline)',self.inspect_live_schema)
        ol.addWidget(WrappedNote('Live game telemetry and automatic Game.log collection are held pending authorization. Manual context, historical replay and offline advice remain available.'))
        self.live_record=QCheckBox('Record recognized telemetry locally for this session (up to 10,000 retained observations)');self.live_record.setChecked(False);self.live_record.setEnabled(False);ol.addWidget(self.live_record)
        self.condition_alerts=QCheckBox('Experimental shield/hull change alerts and assessments (session only)');self.condition_alerts.setChecked(False);self.condition_alerts.setEnabled(False);ol.addWidget(self.condition_alerts)
        self.fuel_alerts=QCheckBox('Experimental low-fuel alerts (session only)');self.fuel_alerts.setChecked(False);self.fuel_alerts.setEnabled(False);ol.addWidget(self.fuel_alerts)
        self.engineering_alerts=QCheckBox('Experimental engineering warning alerts (session only)');self.engineering_alerts.setChecked(False);self.engineering_alerts.setEnabled(False);ol.addWidget(self.engineering_alerts)
        self.survival_alerts=QCheckBox('Experimental atmosphere warning alerts (session only)');self.survival_alerts.setChecked(False);self.survival_alerts.setEnabled(False);ol.addWidget(self.survival_alerts)
        self.gameplay_events=QCheckBox('Track experimental gameplay event receipts (session only)');self.gameplay_events.setChecked(False);self.gameplay_events.setEnabled(False);ol.addWidget(self.gameplay_events)
        button(ol,'Review gameplay event receipts',self.review_gameplay_events)
        button(ol,'Clear gameplay event receipts',self.clear_gameplay_events)
        button(ol,'Review proposed session lessons',self.review_session_lessons)
        button(ol,'Review experimental observation history',self.review_live_history)
        button(ol,'Clear experimental observation history',self.clear_live_history)
        self.live_status=QLabel('Experimental telemetry disabled.');self.live_status.setWordWrap(True);ol.addWidget(self.live_status)
        button(ol,'Synthetic replay demo',lambda:self.run_command('/demo'))
        button(ol,'Daily briefing',lambda:self.run_command('/daily-briefing'))
        ol.addStretch()
        settings_tab=QWidget();tabs.addTab(settings_tab,'Settings');settings_layout=QVBoxLayout(settings_tab)
        self.settings_sections=ClickTabWidget();settings_layout.addWidget(self.settings_sections,1)
        def section(title):
            area=SettingsColumns();self.settings_sections.addTab(area,title)
            return area.forms
        general_form,general_right=section('General');ai_form,ai_right=section('Local AI');hardware_form,hardware_right=section('Hardware');voice_form,voice_right=section('Voice');advanced_form,advanced_right=section('Advanced')
        form=ai_form
        self.model=QLineEdit(settings['model']); form.addRow('Ollama model',self.model)
        model_help=QPushButton('Copy model setup command'); model_help.clicked.connect(lambda:self.copy_model_setup()); form.addRow(model_help)
        form=voice_form
        self.whisper_path=QLineEdit(settings['whisper_path']); form.addRow('Local Whisper folder',self.whisper_path)
        pick=QPushButton('Browse model folder'); pick.clicked.connect(self.select_model); form.addRow(pick)
        self.mic=PageComboBox(); self.mic.addItem('System default',None); form.addRow('Microphone',self.mic)
        refresh=QPushButton('Refresh microphones'); refresh.clicked.connect(self.refresh_mics); form.addRow(refresh)
        self.wake_phrase=QLineEdit(settings['wake_phrase']); form.addRow('Wake phrase',self.wake_phrase)
        self.hotkey_enabled=QCheckBox('Global recording hotkey (session only)'); self.hotkey_enabled.toggled.connect(self.set_global_hotkey); form.addRow(self.hotkey_enabled)
        self.global_hold=QCheckBox('Hold F9 instead of toggling'); form.addRow(self.global_hold)
        self.tray_voice=QCheckBox('Allow background voice questions using global hotkey (session only)');form.addRow(self.tray_voice)
        self.tray_voice.toggled.connect(self.configure_tray_voice)
        self.tray_wake=QCheckBox('Allow wake-word conversation in tray (session only)');form.addRow(self.tray_wake)
        self.tray_wake.toggled.connect(self.configure_tray_wake)
        self.followup_voice=QCheckBox('Listen for one follow-up after a spoken answer (session only)');form.addRow(self.followup_voice)
        self.followup_voice.toggled.connect(self.configure_followup_voice)
        self.followup_pending=False;self.followup_expires=0;self.followup_generation=0;self.followup_playback=None;self.followup_question=None;self.followup_capture_question=None
        self.background_capture=False;self.background_pending=None;self.background_wake_deadline=0;self.background_origin=None
        command_left,command_right=section('Commands')
        self.voice_command_keys={}
        from .game_input_policy import GROUPS
        for index,(group,phrases) in enumerate(GROUPS.items()):
            target=command_left if index==0 else command_right
            target.addRow(WrappedNote(group))
            for phrase in phrases:
                field=QLineEdit(settings['voice_command_keys'].get(phrase,''));field.setMaxLength(40);field.setPlaceholderText('e.g. SHIFT+N (preview only)');self.voice_command_keys[phrase]=field;target.addRow(phrase,field)
        command_left.addRow(WrappedNote('No game input backend is installed. Configure your own keybinds and use Save settings to retain them. One key or modifier chord only, no sequences.'))
        self.command_practice=QLineEdit();self.command_practice.setMaxLength(200);self.command_practice.setPlaceholderText('Type an exact command phrase')
        command_left.addRow('Recognition practice',self.command_practice)
        practice_button=QPushButton('Preview command');practice_button.clicked.connect(self.practice_voice_command);command_left.addRow(practice_button)
        self.command_practice_result=WrappedNote('Preview only; no input is sent.');command_left.addRow(self.command_practice_result)
        form=voice_right
        self.voice=QLineEdit(settings['voice']); self.voice.setPlaceholderText('Blank = Windows default'); form.addRow('Installed Windows voice',self.voice)
        form=advanced_form
        self.neural_enabled=QCheckBox('Enable trusted local Piper executable (session only)'); form.addRow(self.neural_enabled)
        self.neural_enabled.toggled.connect(lambda _:self.stop_speech())
        self.piper_executable=QLineEdit(settings['piper_executable']); self.piper_executable.setReadOnly(True); form.addRow('Piper executable',self.piper_executable)
        piper_pick=QPushButton('Choose trusted piper.exe'); piper_pick.clicked.connect(self.select_piper); form.addRow(piper_pick)
        self.piper_model=QLineEdit(settings['piper_model']); form.addRow('Default neural .onnx voice',self.piper_model)
        form=advanced_right
        self.piper_personas={}
        for name in PERSONAS:
            field=QLineEdit(settings['piper_'+name]); field.setPlaceholderText('Optional local .onnx path'); self.piper_personas[name]=field; form.addRow(name.title()+' neural voice',field)
        self.audio_output=PageComboBox(); self.audio_output.addItem('System default',None); form.addRow('Neural audio output',self.audio_output)
        refresh_audio=QPushButton('Refresh output devices'); refresh_audio.clicked.connect(self.refresh_outputs); form.addRow(refresh_audio)
        form=voice_right
        self.rate=PageIntegerSpinBox(); self.rate.setRange(-10,10); self.rate.setValue(settings['rate']); form.addRow('Speech speed',self.rate)
        self.volume=PageIntegerSpinBox(); self.volume.setRange(0,100); self.volume.setValue(settings['volume']); form.addRow('Volume',self.volume)
        self.speak_replies=QCheckBox('Speak AI/advisor replies'); self.speak_replies.setChecked(settings['speak_replies']); form.addRow(self.speak_replies)
        self.speak_alerts=QCheckBox('Speak advisory alerts (30s cooldown)'); self.speak_alerts.setChecked(settings['speak_alerts']); form.addRow(self.speak_alerts)
        self.tray_alerts=QCheckBox('Allow spoken local reminders in tray (session only)');form.addRow(self.tray_alerts)
        diagnostic=QPushButton('Check voice configuration (no recording or playback)');diagnostic.clicked.connect(self.check_voice_configuration);form.addRow(diagnostic);self.buttons.append(diagnostic)
        test=QPushButton('Test voice'); test.clicked.connect(self.personality_sample); form.addRow(test)
        pilot_sample=QPushButton('Crew demo — pilot (balanced voice)'); pilot_sample.clicked.connect(lambda:self.speak('Pilot: Confirm ready for departure.',persona='balanced')); form.addRow(pilot_sample)
        gunner_sample=QPushButton('Crew demo — gunner (military voice)'); gunner_sample.clicked.connect(lambda:self.speak('Gunner: Station check complete in this demo.',persona='military')); form.addRow(gunner_sample)
        dialogue=QPushButton('Play sequential pilot / gunner demo'); dialogue.clicked.connect(self.start_dialogue); form.addRow(dialogue)
        crew_brief=QPushButton('Speak recorded crew readiness briefing'); crew_brief.clicked.connect(self.start_crew_briefing); form.addRow(crew_brief)
        form=general_form
        profile=preferences(self.kb)
        self.persona=PageComboBox(); self.persona.addItems(list(PERSONAS)); self.persona.setCurrentText(profile.get('persona','balanced')); form.addRow('Personality',self.persona)
        self.verbosity_fields={}
        for key,title in [('verbosity','Written AI verbosity'),('speech_verbosity','Spoken reply verbosity')]:
            field=PageComboBox();field.addItems(['low','medium','high']);field.setCurrentText(profile.get(key,'medium'))
            self.verbosity_fields[key]=field;form.addRow(title,field)
        self.verbosity_note=WrappedNote('Written verbosity guides conversational AI within its performance budget.\nSpoken replies: Low 400, Medium 1200, High 2000 characters. Full reports stay in text. Alerts are unchanged.');form.addRow(self.verbosity_note)
        form=ai_right
        self.model_tools=QCheckBox('Allow up to 3 read-only advisors'); self.model_tools.setChecked(profile.get('tools')=='on'); form.addRow(self.model_tools)
        self.older_memory=QCheckBox('Retrieve relevant older local conversations'); self.older_memory.setChecked(profile.get('memory')=='on'); form.addRow(self.older_memory)
        form=general_right
        self.private_conversation=QCheckBox('Private mode (no history or retrieval)');self.private_conversation.setChecked(profile.get('private')=='on');form.addRow(self.private_conversation)
        form=advanced_form
        self.advanced_preferences={}
        for key,caption in [('semantic','Local semantic reranking (Balanced/Quality)'),('vector','Persistent vector search (Quality)'),('adaptive','Adaptive RAM and CPU protection'),('gpu_guard','Sample NVIDIA GPU pressure (adaptive)')]:
            field=QCheckBox(caption);field.setChecked(profile.get(key)=='on');form.addRow(field);self.advanced_preferences[key]=field
        form=ai_form
        self.performance=PageComboBox(); self.performance.addItems(['light','balanced','quality','deep','offline']); self.performance.setCurrentText(profile.get('performance','light')); form.addRow('Performance ceiling / manual mode',self.performance)
        form=hardware_form
        from .model_policy import DEFAULTS as policy_defaults
        self.workload=PageComboBox();self.workload.addItems(['manual','gameplay','desktop']);self.workload.setCurrentText(profile.get('workload','manual'));form.addRow('Model selection policy',self.workload)
        self.resource_fields={}
        for key,caption,lo,hi in [('ram_reserve','Reserve available RAM (GiB)',2,128),('vram_total','Selected GPU nominal VRAM (GiB)',1,128),('vram_reserve','Reserve GPU memory (GiB)',0,96),('cpu_threads','Managed inference CPU threads',1,32),('gpu_layers','GPU layers (-1 automatic, 0 CPU only)',-1,128)]:
            field=PageIntegerSpinBox();field.setRange(lo,hi);field.setValue(int(profile.get(key,policy_defaults[key])));form.addRow(caption,field);self.resource_fields[key]=field
        form=hardware_right
        self.gpu_adapter=QLineEdit(profile.get('gpu_adapter',''));self.gpu_adapter.setMaxLength(64);form.addRow('WDDM adapter LUID (recheck after reboot)',self.gpu_adapter)
        self.hybrid=QCheckBox('Allow CPU/hybrid in desktop mode');self.hybrid.setChecked(profile.get('hybrid')=='on');form.addRow(self.hybrid)
        self.gpu_bound=QCheckBox('Ollama adapter independently verified');self.gpu_bound.setChecked(profile.get('gpu_bound')=='on');self.gpu_bound.setToolTip('Confirm only after independently verifying server-side Ollama device selection.');form.addRow(self.gpu_bound)
        self.gpu_adapter.textChanged.connect(lambda _:self.gpu_bound.setChecked(False))
        form=general_right
        form.addRow(WrappedNote('Standalone companion: no in-game overlay or injected game inputs.'))
        self.ui_font_size=PageIntegerSpinBox();self.ui_font_size.setRange(13,22);self.ui_font_size.setValue(settings.get('ui_font_size',15));form.addRow('Interface text size (px)',self.ui_font_size)
        self.ui_font_size.valueChanged.connect(self.apply_ui_font)
        self.apply_ui_font(self.ui_font_size.value())
        form=voice_right
        settings_note=WrappedNote('Windows speech uses the default device; optional neural speech supports selected output. Ctrl+Enter toggles recording within this app.');form.addRow(settings_note)
        settings_footer=QHBoxLayout();settings_layout.addLayout(settings_footer)
        footer_note=QLabel('Save applies all sections.');footer_note.setWordWrap(True);settings_footer.addWidget(footer_note,1)
        self.save_settings_button=QPushButton('Save settings');self.save_settings_button.clicked.connect(self.save_settings);settings_footer.addWidget(self.save_settings_button)
        diagnostics_page=QWidget();tabs.addTab(diagnostics_page,'Diagnostics')
        diagnostics_layout=QVBoxLayout(diagnostics_page)
        self.diagnostics_splitter=QSplitter(Qt.Orientation.Vertical);self.diagnostics_splitter.setChildrenCollapsible(False);self.diagnostics_splitter.setHandleWidth(10)
        diagnostics_layout.addWidget(self.diagnostics_splitter,1)
        self.diagnostics=BoundedOutput();self.diagnostics.setReadOnly(True);self.diagnostics.setMinimumHeight(300)
        self.diagnostics_splitter.addWidget(self.diagnostics)
        diag=QWidget();self.diagnostics_actions=QScrollArea();self.diagnostics_actions.setWidgetResizable(True);self.diagnostics_actions.setWidget(diag)
        self.diagnostics_actions.setMinimumHeight(90);self.diagnostics_splitter.addWidget(self.diagnostics_actions);dl=action_panel(diag)
        self.diagnostics_splitter.setStretchFactor(0,3);self.diagnostics_splitter.setStretchFactor(1,2)
        self.diagnostics_splitter.setSizes([420,240])
        button(dl,'Guided setup / readiness checklist',self.show_setup)
        button(dl,'Acquire initial knowledge / refresh (internet)',self.bootstrap_knowledge)
        button(dl,'Enable persistent automatic knowledge sync',self.enable_knowledge_sync)
        button(dl,'Disable automatic knowledge sync',self.disable_knowledge_sync,False)
        button(dl,'Show comprehensive local knowledge coverage',self.knowledge_sync_status)
        button(dl,'Review acquired patch-note references',self.patch_note_status)
        button(dl,'Refresh diagnostics',self.check_health)
        button(dl,'Export privacy-minimal diagnostics',self.export_diagnostics)
        button(dl,'Check for stable app release (internet)',lambda:self.run_job(check_release,self.release_result))
        self.release_optin=QCheckBox('Check for stable app releases daily while idle (internet)')
        self.release_optin.setChecked(self.release_settings.value('enabled','no')=='yes')
        self.release_optin.toggled.connect(self.configure_release_checks);dl.addWidget(self.release_optin)
        self.release_notice=QLabel('Stable release status: not checked this session.');self.release_notice.setWordWrap(True);dl.addWidget(self.release_notice)
        button(dl,'Open official release page',self.open_release_page)
        button(dl,'Preview verified snapshot (no changes)',self.preview_snapshot)
        button(dl,'Import verified knowledge update (creates recovery copy)',self.verified_import)
        button(dl,'Download verified HTTPS snapshot',self.download_knowledge)
        button(dl,'Check selected local model',self.check_model)
        button(dl,'Export category fingerprints',self.export_manifest)
        button(dl,'Preview verified category delta (no changes)',self.preview_delta)
        button(dl,'Apply verified category delta',self.verified_delta)
        button(dl,'Queue one approved delta for idle application',self.queue_delta)
        button(dl,'Cancel queued delta',self.cancel_delta)
        button(dl,'Roll back latest category update',self.rollback_knowledge)
        button(dl,'Show knowledge update history',lambda:self.run_command('/update-history'))
        button(dl,'Export commodity / lore metadata index (internet)',self.export_metadata_index)
        button(dl,'Install offline creature and NPC starter index',self.install_lifeform_starter)
        button(dl,'Fetch creature and NPC indexes for review (internet)',self.export_lifeform_index)
        button(dl,'Wiki detail coverage (offline)',self.provider_detail_coverage)
        button(dl,'Export selected Wiki details (internet)',self.export_provider_details)
        button(dl,'Export next missing detail batch (internet)',lambda:self.export_provider_details(next_batch=True))
        button(dl,'Probe Wiki and UEX connectivity (internet)',self.probe_providers)
        self.patch_schedule=QCheckBox('Check provider patch periodically while app is open (session only)'); dl.addWidget(self.patch_schedule)
        self.patch_interval=PageIntegerSpinBox(); self.patch_interval.setRange(1,168); self.patch_interval.setValue(24); self.patch_interval.setSuffix(' hours'); dl.addWidget(self.patch_interval)
        self.patch_timer=QTimer(self); self.patch_timer.setInterval(60000); self.patch_timer.timeout.connect(self.scheduled_patch_check); self.next_patch_check=0.0
        self.patch_schedule.toggled.connect(self.toggle_patch_schedule)
        button(dl,'Export Wiki category patch update (internet)',self.export_wiki_update)
        button(dl,'Schedule one reviewed Wiki acquisition (internet)',self.schedule_acquisition)
        button(dl,'Schedule recurring reviewed Wiki acquisition (internet)',lambda:self.schedule_acquisition(recurring=True))
        button(dl,'Schedule automatic additive patch updates (internet)',lambda:self.schedule_acquisition(recurring=True,automatic_apply=True))
        button(dl,'Cancel scheduled acquisition',self.cancel_acquisition)
        button(dl,'Schedule recurring UEX cache refresh (internet)',self.schedule_market)
        button(dl,'Schedule catalog-wide rotating UEX refresh (internet)',lambda:self.schedule_market(catalog=True))
        button(dl,'Cancel scheduled UEX refresh',self.cancel_market)
        button(dl,'Enable local trade opportunity alerts',self.configure_trade_alerts)
        button(dl,'Disable trade opportunity alerts',self.stop_trade_alerts,False)
        button(dl,'Enable local price change alerts',self.configure_price_alerts)
        button(dl,'Disable price change alerts',self.stop_price_alerts,False)
        button(dl,'Save recurring synchronization presets',self.save_sync_presets)
        button(dl,'Resume saved synchronization presets',self.resume_sync_presets)
        button(dl,'Forget saved synchronization presets',self.forget_sync_presets)
        button(dl,'Discover Wiki default patch (internet)',self.discover_patch)
        button(dl,'Check Wiki category compatibility (internet)',self.check_wiki_provider)
        button(dl,'Review verified local source reconciliation',self.propose_local_source)
        button(dl,'Review verified local lore archive',self.propose_local_archive)
        button(dl,'Audit knowledge quality',self.audit_knowledge)
        button(dl,'Show exact-patch knowledge gaps',self.show_knowledge_gaps)
        button(dl,'Export additive patch reconciliation (internet)',self.export_patch_reconciliation)
        button(dl,'Export identical duplicate reconciliation delta',self.export_reconciliation)
        planner=QWidget(); planner_scroll=QScrollArea();planner_scroll.setWidgetResizable(True);planner_scroll.setWidget(planner);tabs.addTab(planner_scroll,'Planner');pl=QFormLayout(planner);pl.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.plan_kind=PageComboBox()
        from .planner_catalog import ENTRIES, CATEGORIES, EFFECTS, search as search_planner
        self.plan_examples=[(e.title,e.verb,e.example) for e in ENTRIES]
        self.plan_search=QLineEdit(); self.plan_search.setPlaceholderText('Search operations, e.g. shield, mission, /joint'); self.plan_search.setMaxLength(100); pl.addRow('Search',self.plan_search)
        self.plan_category=PageComboBox(); self.plan_category.addItem('All categories',''); self.plan_category.addItems(CATEGORIES); pl.addRow('Category',self.plan_category)
        self.plan_filter_effect=PageComboBox(); self.plan_filter_effect.addItem('All operation types',''); self.plan_filter_effect.addItems(EFFECTS); pl.addRow('Filter operation type',self.plan_filter_effect)
        self.plan_count=QLabel();pl.addRow('Matches',self.plan_count)
        pl.addRow('Advisor',self.plan_kind)
        self.plan_args=QLineEdit(); self.plan_args.setMaxLength(33000); pl.addRow('Arguments',self.plan_args)
        self.plan_effect=QLabel(); self.plan_effect.setWordWrap(True); pl.addRow('Operation type',self.plan_effect)
        self.plan_drafts={}
        def remember_draft(value):
            entry=self.plan_kind.currentData()
            if entry is not None and entry.example:
                if value:self.plan_drafts[entry.verb]=value
                else:self.plan_drafts.pop(entry.verb,None)
        def set_example(index):
            entry=self.plan_kind.itemData(index) if index>=0 else None
            # Restore only the exact command's session draft, never another advisor's inputs.
            blocked=self.plan_args.blockSignals(True)
            try:
                self.plan_args.setText(self.plan_drafts.get(entry.verb,'') if entry and entry.example else '')
            finally:self.plan_args.blockSignals(blocked)
            self.plan_args.setPlaceholderText(entry.example if entry else 'No matching advisor'); self.plan_args.setEnabled(bool(entry and entry.example))
            self.plan_effect.setText(entry.effect if entry else 'No matching advisor')
        def clear_drafts():
            self.plan_drafts.clear()
            self.plan_args.clear()
        def filter_planner():
            old=self.plan_kind.currentData()
            category='' if self.plan_category.currentIndex()==0 else self.plan_category.currentText()
            effect='' if self.plan_filter_effect.currentIndex()==0 else self.plan_filter_effect.currentText()
            entries=search_planner(self.plan_search.text(),category,effect)
            self.plan_count.setText(f'{len(entries)} of {len(ENTRIES)} operations')
            self.plan_kind.blockSignals(True); self.plan_kind.clear()
            for entry in entries:self.plan_kind.addItem(entry.title+' — '+entry.verb,entry)
            exact=self.plan_search.text().strip().casefold()
            direct=next((e for e in entries if e.verb.casefold()==exact),None)
            if direct is not None:self.plan_kind.setCurrentIndex(entries.index(direct))
            elif old in entries:self.plan_kind.setCurrentIndex(entries.index(old))
            self.plan_kind.blockSignals(False); set_example(self.plan_kind.currentIndex())
        self.plan_args.textChanged.connect(remember_draft)
        self.plan_kind.currentIndexChanged.connect(set_example)
        self.plan_search.textChanged.connect(filter_planner); self.plan_category.currentIndexChanged.connect(filter_planner); self.plan_filter_effect.currentIndexChanged.connect(filter_planner); filter_planner()
        clear_draft_button=QPushButton('Clear all session planner drafts');clear_draft_button.clicked.connect(clear_drafts);pl.addRow(clear_draft_button);self.clear_plan_drafts_button=clear_draft_button
        planner_note=QLabel('Drafts remain in memory until cleared or the application closes. Use exact snapshot names. Enter your own measured travel times, task estimates and crew assignments; examples are format hints only. No live navigation or game actions.'); planner_note.setWordWrap(True); pl.addRow(planner_note)
        planner_actions=ResponsiveActions();pl.addRow(planner_actions)
        guided_button=QPushButton('Create simple expedition with guided fields');guided_button.clicked.connect(self.guided_expedition);planner_actions.addWidget(guided_button);self.buttons.append(guided_button)
        multi_button=QPushButton('Open multi-leg expedition editor');multi_button.clicked.connect(self.edit_expedition_graph);planner_actions.addWidget(multi_button);self.buttons.append(multi_button)
        draft_button=QPushButton('Draft expedition from description (local AI)');draft_button.clicked.connect(self.draft_expedition);planner_actions.addWidget(draft_button);self.buttons.append(draft_button)
        crew_button=QPushButton('Open crew skills and role editor');crew_button.clicked.connect(self.edit_crew_graph);planner_actions.addWidget(crew_button);self.buttons.append(crew_button)
        form_button=QPushButton('Open graphical planner form');form_button.clicked.connect(self.edit_native_planner_form);planner_actions.addWidget(form_button);self.buttons.append(form_button)
        scenario_button=QPushButton('Edit structured scenario / example');scenario_button.clicked.connect(self.edit_planner_scenario);planner_actions.addWidget(scenario_button);self.buttons.append(scenario_button)
        plan_button=QPushButton('Run planner command'); plan_button.clicked.connect(self.run_selected_plan); planner_actions.addWidget(plan_button); self.buttons.append(plan_button)
        editor_button=QPushButton('Open graphical loadout editor'); editor_button.clicked.connect(self.open_loadout_editor); planner_actions.addWidget(editor_button); self.buttons.append(editor_button)
        recursive_button=QPushButton('Open recursive equipment editor'); recursive_button.clicked.connect(self.open_recursive_editor); planner_actions.addWidget(recursive_button); self.buttons.append(recursive_button)
        dash=QWidget();dash_scroll=QScrollArea();dash_scroll.setWidgetResizable(True);dash_scroll.setWidget(dash);tabs.addTab(dash_scroll,'Dashboards');d=QVBoxLayout(dash)
        self.dashboard_kind=PageComboBox(); self.dashboard_kind.addItems(['Missions','Engineering','Pledges','Fleet','Knowledge','Loadout comparisons','Custom configurations','Crew readiness','Crew objectives','Knowledge freshness','Market freshness']); d.addWidget(self.dashboard_kind)
        self.dashboard_table=QTableWidget(0,0); self.dashboard_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers); self.dashboard_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive); d.addWidget(self.dashboard_table)
        self.dashboard_search=QLineEdit();self.dashboard_search.setMaxLength(100);self.dashboard_search.setPlaceholderText('Search loaded dashboard rows');d.addWidget(self.dashboard_search)
        self.dashboard_count=QLabel('No rows loaded');d.addWidget(self.dashboard_count)
        self.dashboard_generation=0
        self.dashboard_search.textChanged.connect(self.filter_dashboard)
        self.dashboard_status=QLabel('Local records only. Refresh after changes; use Planner for other record edits.');self.dashboard_status.setWordWrap(True);d.addWidget(self.dashboard_status)
        self.dashboard_kind.currentTextChanged.connect(self.clear_dashboard)
        self.dashboard_table.setMinimumHeight(240)
        dash_actions=ResponsiveActions();d.addWidget(dash_actions);d=dash_actions
        button(d,'Refresh selected dashboard',self.refresh_dashboard)
        button(d,'Add manual mission',self.add_dashboard_mission)
        button(d,'Compare recorded activity earnings',self.compare_activity_earnings)
        button(d,'Review operational command board',self.show_operation_board)
        button(d,'Run operational preflight',lambda:self.run_command('/operation-preflight'))
        button(d,'Review saved expedition progress',self.show_saved_expedition)
        button(d,'Change selected mission state',self.change_dashboard_mission)
        button(d,'Back up complete local database',self.backup_database)
        button(d,'Export portable desktop settings',self.backup_portable_settings)
        button(d,'Recover portable settings to separate file',self.recover_portable_settings)
        button(d,'Restore trusted local database backup',self.restore_database)
        button(d,'Verify backup without restoring',self.inspect_backup)
        button(d,'Export verified separate recovery copy',self.export_recovery_copy)
        self.integrity_schedule=QCheckBox('Check database integrity every 30 minutes when idle (session only)');d.addWidget(self.integrity_schedule)
        self.integrity_timer=QTimer(self);self.integrity_timer.setInterval(60000);self.integrity_timer.timeout.connect(self.scheduled_integrity_check);self.next_integrity_check=0.0
        self.integrity_schedule.toggled.connect(self.toggle_integrity_schedule)
        button(d,'Review integrated crew operational briefing',lambda:self.run_command('/crew-operation-briefing'))
        button(d,'Show application resource usage',self.show_performance)
        self.resource_monitor_enabled=QCheckBox('Monitor gameplay resources every 30 seconds (session only)');d.addWidget(self.resource_monitor_enabled)
        self.resource_monitor_enabled.toggled.connect(self.toggle_resource_monitor)
        self.resource_status=QLabel('Resource monitor disabled.');self.resource_status.setWordWrap(True);d.addWidget(self.resource_status)
        button(d,'Show session resource history summary',self.show_resource_summary)
        button(d,'Check local model GPU residency',self.show_model_residency)
        button(d,'Probe selected model GPU allocation',self.probe_gpu_allocation)
        button(d,'Identify and sample Windows GPU adapters',self.show_wddm)
        button(d,'Prepare dedicated AI GPU settings',self.prepare_gpu_settings)
        button(d,'Copy reviewed Vulkan configuration guidance',self.copy_vulkan_guidance)
        button(d,'Load selected installed model for one minute',lambda:self.model_lifecycle(True))
        button(d,'Unload selected installed model',lambda:self.model_lifecycle(False))
        button(d,'Compare installed 3B / 7B / 14B / 32B models',self.compare_local_models)
        button(d,'Run local AI quality diagnostic',self.evaluate_local_model)
        button(d,'Run bounded AI diagnostic session',self.run_diagnostic_session)
        button(d,'Run isolated retrieval and answer diagnostic',self.evaluate_retrieval_pipeline)
        button(d,'Benchmark local knowledge retrieval',self.benchmark_retrieval)
        button(d,'Run synthetic database stress test',self.benchmark_synthetic)
        button(d,'Run extended synthetic retrieval soak',self.benchmark_soak)
        button(d,'Show local vector index status',self.show_vector_status)
        button(d,'Build or refresh next 120 vectors',self.build_vectors)
        button(d,'Clear derived vector index',self.clear_vectors)
        from .voice_training import PHRASES
        training=QWidget(); training_scroll=QScrollArea();training_scroll.setWidgetResizable(True);training_scroll.setWidget(training);tabs.addTab(training_scroll,'Voice Training'); tl=QVBoxLayout(training)
        training_help=QLabel('Local voice practice. Select your microphone and complete local Whisper model in Settings. Compare results in quiet conditions and with normal game audio. Training recordings are never submitted as questions or saved.');training_help.setWordWrap(True);tl.addWidget(training_help)
        self.training_phrase=PageComboBox();self.training_phrase.addItems(PHRASES);tl.addWidget(self.training_phrase)
        self.voice_hints=QCheckBox('Use reviewed game vocabulary hints (session only; review voice questions before sending)');tl.addWidget(self.voice_hints)
        button(tl,'Add vocabulary from local knowledge',self.add_voice_vocabulary)
        button(tl,'Clear selected vocabulary',self.clear_voice_vocabulary)
        self.vocabulary_status=QLabel('Optional built-in game terms; no additional selected terms.');self.vocabulary_status.setWordWrap(True);tl.addWidget(self.vocabulary_status)
        self.voice_corrections=QCheckBox('Suggest reviewed text corrections (never auto-submit)');tl.addWidget(self.voice_corrections)
        button(tl,'Add transcription correction',self.add_voice_correction)
        button(tl,'Review / remove correction',self.remove_voice_correction)
        self.voice_learning=QCheckBox('Offer learning from manually edited voice transcripts (never auto-submit)');tl.addWidget(self.voice_learning)
        button(tl,'Review latest training correction candidate',self.review_training_candidate)
        self.voice_profile_status=QLabel('Unsaved session profile. No correction rules.');self.voice_profile_status.setWordWrap(True);tl.addWidget(self.voice_profile_status)
        profile_row=QHBoxLayout();tl.addLayout(profile_row)
        button(profile_row,'Save voice profile',self.save_voice_profile)
        button(profile_row,'Load voice profile',self.load_voice_profile)
        button(profile_row,'Delete voice profile',self.delete_voice_profile)
        button(tl,'Measure ambient noise (5 seconds)',self.start_noise_calibration)
        button(tl,'Clear ambient baseline',self.clear_noise_calibration)
        self.noise_status=QLabel('No ambient baseline. Remain silent during calibration.');self.noise_status.setWordWrap(True);tl.addWidget(self.noise_status)
        self.voice_adaptive=QCheckBox('Optional digital microphone gain (matching ambient baseline required; review voice questions)');tl.addWidget(self.voice_adaptive)
        self.wake_environment=PageComboBox();self.wake_environment.addItems(['quiet','gameplay']);tl.addWidget(self.wake_environment)
        button(tl,'Test wake phrase (say it once, up to 60s)',lambda:self.start_wake_trial(True))
        button(tl,'Test false activation (do not say phrase, 60s)',lambda:self.start_wake_trial(False))
        button(tl,'Cancel wake test',self.cancel_wake_trial,False)
        button(tl,'Reset wake test statistics',self.reset_wake_trials)
        self.wake_training_status=QLabel('No completed wake trials. Uses Windows default microphone and current wake phrase.');self.wake_training_status.setWordWrap(True);tl.addWidget(self.wake_training_status)
        button(tl,'Start training recording',self.start_voice_training)
        button(tl,'Stop and score recording',self.finish_voice_training,False)
        button(tl,'Cancel training recording',self.cancel_voice_training,False)
        self.training_result=BoundedOutput();self.training_result.setReadOnly(True);tl.addWidget(self.training_result)
        self.tabs=tabs
        self.tray=None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray=QSystemTrayIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon),self)
            menu=QMenu(self); self.tray_menu=menu; show=menu.addAction('Show co-pilot'); show.triggered.connect(self.showNormal)
            hide=menu.addAction('Hide to tray'); hide.triggered.connect(self.hide_to_tray)
            wake_voice=menu.addAction('Arm background wake conversation (10 min)');wake_voice.triggered.connect(self.start_background_conversation)
            stop_voice=menu.addAction('Disarm microphone');stop_voice.triggered.connect(self.disarm_conversation)
            stop_audio=menu.addAction('Interrupt AI speech');stop_audio.triggered.connect(self.interrupt_voice_reply)
            quit_action=menu.addAction('Exit'); quit_action.triggered.connect(self.close)
            self.tray.setContextMenu(menu); self.tray.activated.connect(lambda reason:self.showNormal() if reason==QSystemTrayIcon.ActivationReason.Trigger else None); self.tray.show()
        if self.knowledge_sync_settings.value('enabled','no')=='yes':self.knowledge_sync_timer.start()
        if self.release_optin.isChecked():self.release_timer.start()
        self.output.appendPlainText('Acquire initial knowledge in Diagnostics or import a trusted snapshot. Use Ollama or offline advisors. Voice is opt-in; select a local Whisper model folder under Settings. No audio is saved. /help lists commands.')

    def apply_ui_font(self,size):
        self.setStyleSheet(self.base_style.replace('font-size: 13px;',f'font-size: {size}px;'))

    def patch_note_status(self):
        from .patch_notes import report
        self.run_job(lambda:report(self.kb),self.diagnostics.setPlainText)
    def configure_release_checks(self,enabled):
        self.release_settings.setValue('enabled','yes' if enabled else 'no')
        self.release_settings.sync()
        if enabled:self.release_timer.start()
        else:self.release_timer.stop()

    def open_release_page(self):
        from .release import RELEASE_PAGE
        QDesktopServices.openUrl(QUrl(RELEASE_PAGE))

    def release_tick(self):
        if not self.release_optin.isChecked() or not self.idle_for_maintenance():return
        try:due=int(self.release_settings.value('due',0))
        except (TypeError,ValueError):due=0
        now=int(time.time())
        # Clamp an implausible future timestamp after a system clock change.
        if now<due<=now+86400:return
        self.run_job(check_release,lambda report:self.release_result(report,automatic=True))

    def release_result(self,report,automatic=False):
        from .release import newer_release_tag,release_check_delay
        tag=newer_release_tag(report)
        self.release_settings.setValue('due',int(time.time())+release_check_delay(report))
        self.release_notice.setText(report)
        if not automatic:self.diagnostics.setPlainText(report)
        if tag and tag!=self.release_settings.value('notified_tag','') and (not automatic or self.release_optin.isChecked()):
            self.output.appendPlainText('Application update available: '+tag+'. Review the official release page in Diagnostics; no installer downloaded.')
            self.release_settings.setValue('notified_tag',tag)
        self.release_settings.sync()

    def knowledge_sync_status(self):
        from .knowledge_sync import status,TARGETS,next_target,cadence,freshness_label
        enabled=self.knowledge_sync_settings.value('enabled','no')=='yes'
        cursor=self.sync_number('cursor')%len(TARGETS)
        now=int(time.time());deadlines={target:self.sync_number('due/'+target) for target in TARGETS}
        selected=next_target(deadlines,now,cursor)
        next_label=selected[1] if selected else 'no target due'
        provider_version=self.knowledge_sync_settings.value('provider_version','')
        provider_stamp=self.sync_number('provider_version_at')
        history=[]
        for target in TARGETS:
            stamp=self.sync_number('last/'+target)
            state=self.knowledge_sync_settings.value('result/'+target,'Not attempted')
            due=deadlines[target]
            success=self.sync_number('success/'+target)
            scope=self.knowledge_sync_settings.value('success_scope/'+target,'')
            evidence=freshness_label(target,now,success,scope,provider_version)
            history.append(f'{target}: {state}'+(f' at {time.strftime("%Y-%m-%d %H:%M UTC",time.gmtime(stamp))}' if 0<stamp<=now else '')+f'; interval {cadence(target)//60} min; '+('due' if due<=now else f'next attempt in {(due-now+59)//60} min')+f'; {evidence}; last successful scope: {scope or "not recorded"}'+(f' ({(now-success)//60} min ago)' if 0<success<=now else ''))
        self.run_job(lambda:f'Automatic sync: {"enabled" if enabled else "disabled"}; next eligible target: {next_label}.\nLast observed Wiki default: {provider_version or "unknown"}'+(f' ({(now-provider_stamp)//60} min ago)' if 0<provider_stamp<=now else '')+'; not verified player build.\n'+status(self.kb)+'\n\nRecent target outcomes:\n'+'\n'.join(history),self.diagnostics.setPlainText)
    def sync_number(self,key):
        try:return max(0,int(self.knowledge_sync_settings.value(key,0)))
        except (TypeError,ValueError):return 0
    def enable_knowledge_sync(self):
        if QMessageBox.question(self,'Enable persistent synchronization?',
                'While this app is visible and idle, periodically contact public Wiki and UEX sources. Import validated records, lore detail batches and market reports. Consent persists across app restarts until disabled. No game or audio access. Continue?',
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        self.knowledge_sync_settings.setValue('enabled','yes')
        self.knowledge_sync_settings.setValue('due',0)
        self.knowledge_sync_settings.sync()
        self.knowledge_sync_timer.start()
        self.diagnostics.setPlainText('Automatic knowledge sync enabled; first target starts when idle.')
    def disable_knowledge_sync(self):
        self.knowledge_sync_settings.setValue('enabled','no')
        self.knowledge_sync_settings.sync()
        self.knowledge_sync_timer.stop()
        self.diagnostics.setPlainText('Automatic sync disabled. A running target will finish safely.')
    def knowledge_sync_tick(self):
        if not self.idle_for_maintenance() or self.pending_delta is not None:return
        if self.knowledge_sync_settings.value('enabled','no')!='yes' or time.time()<self.sync_number('due'):return
        from .knowledge_sync import TARGETS,step,DETAILS,detail_recovery,next_target,outcome_delay,outcome_kind,versioned_targets
        from .refresh_coordination import coordinated
        cursor=self.sync_number('cursor')%len(TARGETS)
        market_cursor=self.sync_number('market_cursor')
        selected=next_target({t:self.sync_number('due/'+t) for t in TARGETS},int(time.time()),cursor)
        if selected is None:return
        cursor,target=selected
        result_cursor=[market_cursor]
        observed=['']
        detail_offset=self.sync_number('detail_offset/'+target)
        detail_probe=self.knowledge_sync_settings.value('detail_probe/'+target,'no')=='yes'
        self.diagnostics.setPlainText(f'Automatic knowledge sync: acquiring {target} ({cursor+1}/{len(TARGETS)}). Existing data remains available after validation.');
        def work():
            def perform():
                report,result_cursor[0]=step(self.kb,target,market_cursor,detail_offset=detail_offset,detail_probe=detail_probe,version_observed=lambda version:observed.__setitem__(0,version))
                return report
            return coordinated(self.kb,perform)
        def finished(report):
            deferred=report.startswith('Scheduled refresh deferred')
            next_cursor=(cursor+1)%len(TARGETS)
            now=int(time.time())
            if observed[0]:
                previous=self.knowledge_sync_settings.value('provider_version','')
                if previous and previous!=observed[0]:
                    for t in versioned_targets():
                        if t!=target:self.knowledge_sync_settings.setValue('due/'+t,0)
                self.knowledge_sync_settings.setValue('provider_version',observed[0])
                self.knowledge_sync_settings.setValue('provider_version_at',now)
            kind=outcome_kind(target,report)
            if kind in ('completed batch','completed acquisition'):
                self.knowledge_sync_settings.setValue('success/'+target,now)
                self.knowledge_sync_settings.setValue('success_scope/'+target,observed[0] or ('market batch' if target=='market' else 'archive'))
            self.knowledge_sync_settings.setValue('last/'+target,now)
            self.knowledge_sync_settings.setValue('result/'+target,report[:600])
            self.knowledge_sync_settings.setValue('cursor',next_cursor)
            self.knowledge_sync_settings.setValue('market_cursor',result_cursor[0])
            if target in DETAILS and not deferred:
                offset,probe=detail_recovery(detail_offset,detail_probe,report.startswith('Operation failed:'))
                self.knowledge_sync_settings.setValue('detail_offset/'+target,offset)
                self.knowledge_sync_settings.setValue('detail_probe/'+target,'yes' if probe else 'no')
            self.knowledge_sync_settings.setValue('due/'+target,int(time.time())+outcome_delay(target,report))
            self.knowledge_sync_settings.setValue('due',int(time.time())+60)
            self.knowledge_sync_settings.sync()
            self.diagnostics.setPlainText(f'Automatic sync target {target}:\n'+report)
        self.run_job(work,finished)
    def bootstrap_knowledge(self):
        from .bootstrap_knowledge import acquire
        from .refresh_coordination import coordinated
        if QMessageBox.question(self,'Acquire knowledge?',
                'Contact the public Star Citizen Wiki to collect ships, locations, missions, six equipment categories and creature/NPC indexes. Validated categories are applied individually with rollback history. Existing records are retained. No model or game access. This can take time; run again to retry failed categories.',
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        self.run_job(lambda:coordinated(self.kb,lambda:acquire(self.kb)),self.diagnostics.setPlainText)
    def show_setup(self):
        from .setup import setup_steps
        from .release import VERSION
        model=self.model.text().strip(); performance=self.performance.currentText(); whisper=self.whisper_path.text().strip(); active=self.watcher is not None
        self.tabs.setCurrentIndex(3)
        def work():
            rows=setup_steps(self.kb,model,performance,whisper,active)
            return 'Co-Pilot '+VERSION+' — setup checklist\n\n'+'\n\n'.join(name+': '+state for name,state in rows)+'\n\nNext: Diagnostics → Import verified knowledge update; Settings → choose Offline or copy model setup command; Diagnostics → Check selected local model; Operations → optional game monitoring. Save settings after changes.'
        self.run_job(work,self.diagnostics.setPlainText)
    def clear_dashboard(self):
        self.dashboard_generation+=1
        self.dashboard_table.clear(); self.dashboard_table.setRowCount(0); self.dashboard_table.setColumnCount(0)
        self.dashboard_search.clear();self.dashboard_count.setText('No rows loaded')
        self.dashboard_status.setText('Refresh to load selected local records.')
    def refresh_dashboard(self):
        from .desktop_tools import dashboard
        section=self.dashboard_kind.currentText();generation=self.dashboard_generation
        self.run_job(lambda:json.dumps(dashboard(self.kb,section),ensure_ascii=False),lambda text:self.render_dashboard(text,section,generation))
    def render_dashboard(self,text,section,generation=None):
        if section!=self.dashboard_kind.currentText() or (generation is not None and generation!=self.dashboard_generation):return
        try: headers,rows=json.loads(text)
        except (ValueError,TypeError):self.clear_dashboard();self.dashboard_status.setText(text);return
        table=self.dashboard_table;table.clear();table.setColumnCount(len(headers));table.setHorizontalHeaderLabels(headers);table.setRowCount(len(rows))
        for i,row in enumerate(rows):
            for j,value in enumerate(row):table.setItem(i,j,QTableWidgetItem(str(value)))
        table.resizeColumnsToContents();self.filter_dashboard()
        self.dashboard_status.setText('Loaded local records (maximum 1000); refresh after changes. Not live game state.')
    def filter_dashboard(self):
        from .desktop_tools import dashboard_matches
        table=self.dashboard_table;query=self.dashboard_search.text()
        table.clearSelection();table.setCurrentCell(-1,-1)
        visible=0
        for i in range(table.rowCount()):
            cells=[table.item(i,j) for j in range(table.columnCount())]
            match=dashboard_matches([cell.text() if cell is not None else '' for cell in cells],query)
            table.setRowHidden(i,not match);visible+=int(match)
        self.dashboard_count.setText(f'{visible} of {table.rowCount()} loaded rows shown')
    def compare_activity_earnings(self):
        from .activity_history import report
        version,ok=QInputDialog.getText(self,'Historical activity comparison','Exact recorded game patch:')
        if ok and version.strip():self.run_job(lambda:report(self.kb,version.strip()),self.dashboard_status.setText)

    def add_dashboard_mission(self):
        from .completion import mission_board
        args=[]
        for prompt in ('Mission name','Estimated reward (aUEC)','Estimated duration (minutes)','Faction / employer'):
            val,ok=QInputDialog.getText(self,'Add manual mission',prompt)
            if not ok:return
            args.append(val.strip())
        self.dashboard_kind.setCurrentText('Missions')
        self.run_job(lambda:mission_board(self.kb,'/mission-add',args),self.dashboard_status.setText)
    def change_dashboard_mission(self):
        from .completion import mission_board, mission_transitions
        if self.dashboard_kind.currentText()!='Missions' or self.dashboard_table.horizontalHeaderItem(0) is None or self.dashboard_table.horizontalHeaderItem(0).text()!='ID':
            self.dashboard_status.setText('Refresh the Missions dashboard and select a mission row first.');return
        row=self.dashboard_table.currentRow()
        if row<0 or self.dashboard_table.isRowHidden(row) or not any(i.row()==row for i in self.dashboard_table.selectedIndexes()):
            self.dashboard_status.setText('Select a visible mission row.');return
        ident=self.dashboard_table.item(row,0) if row>=0 else None
        state=self.dashboard_table.item(row,3) if row>=0 else None
        if ident is None or state is None:
            self.dashboard_status.setText('Select a mission row.');return
        options=mission_transitions(state.text())
        if not options:self.dashboard_status.setText('This mission is already closed.');return
        selected,ok=QInputDialog.getItem(self,'Mission state','Player-declared next state',list(options),0,False)
        mission_id=ident.text()
        if ok:self.run_job(lambda:mission_board(self.kb,'/mission-state',[mission_id,selected]),self.dashboard_status.setText)
    def backup_portable_settings(self):
        from .settings_recovery import export
        path,_=QFileDialog.getSaveFileName(self,'Export saved portable settings','portable-settings.json','JSON (*.json)')
        if path:self.run_job(lambda:export(self.settings_path,path),self.dashboard_status.setText)

    def recover_portable_settings(self):
        from .settings_recovery import recover
        source,_=QFileDialog.getOpenFileName(self,'Choose trusted portable settings backup','','JSON (*.json)')
        if not source:return
        digest,ok=QInputDialog.getText(self,'Verify backup','Expected SHA-256 from trusted backup record')
        if not ok:return
        destination,_=QFileDialog.getSaveFileName(self,'Create separate recovered settings file','recovered-settings.json','JSON (*.json)')
        if destination:self.run_job(lambda:recover(source,digest.strip(),destination,protected=self.settings_path),self.dashboard_status.setText)

    def backup_database(self):
        from .desktop_tools import backup
        path,_=QFileDialog.getSaveFileName(self,'Choose new private backup file','','SQLite (*.sqlite)')
        if path:self.run_job(lambda:backup(self.kb,path),self.dashboard_status.setText)
    def inspect_backup(self):
        from .desktop_tools import inspect_backup
        path,_=QFileDialog.getOpenFileName(self,'Verify trusted backup without restoring','','SQLite (*.sqlite)')
        if not path:return
        digest,ok=QInputDialog.getText(self,'Verify backup','Expected SHA-256 from trusted backup record')
        if ok:self.run_job(lambda:inspect_backup(self.kb,path,digest.strip()),self.dashboard_status.setText)

    def export_recovery_copy(self):
        from .desktop_tools import recovery_copy
        path,_=QFileDialog.getOpenFileName(self,'Select trusted backup','','SQLite (*.sqlite)')
        if not path:return
        digest,ok=QInputDialog.getText(self,'Verify backup','Expected SHA-256 from trusted backup record')
        if not ok:return
        destination,_=QFileDialog.getSaveFileName(self,'New separate recovery file','recovered.sqlite','SQLite (*.sqlite)')
        if destination:self.run_job(lambda:recovery_copy(self.kb,path,digest.strip(),destination),self.dashboard_status.setText)

    def toggle_integrity_schedule(self,enabled):
        if self.closing:return
        if enabled:
            self.next_integrity_check=time.monotonic()+1800
            self.integrity_timer.start()
        else:self.integrity_timer.stop()

    def scheduled_integrity_check(self):
        if not self.integrity_schedule.isChecked() or time.monotonic()<self.next_integrity_check or not self.idle_for_maintenance():return
        from .integrity import check
        if self.run_job(lambda:check(self.kb),self.dashboard_status.setText):
            self.next_integrity_check=time.monotonic()+1800

    def restore_database(self):
        if self.live_worker is not None:
            self.dashboard_status.setText('Stop telemetry before restoring a database.');return
        from .desktop_tools import restore
        path,_=QFileDialog.getOpenFileName(self,'Trusted Co-Pilot backup','','SQLite (*.sqlite)')
        if not path:return
        digest,ok=QInputDialog.getText(self,'Verify trusted backup','Expected SHA-256 from trusted backup record')
        if not ok:return
        if QMessageBox.question(self,'Restore database?','Replaces knowledge, player data and conversation history. A pre-restore backup is created. Continue?')!=QMessageBox.StandardButton.Yes:return
        if self.watcher or self.local_reminders.isChecked() or self.patch_schedule.isChecked() or self.integrity_schedule.isChecked() or self.resource_monitor_enabled.isChecked() or self.resource_worker is not None or self.reminder_worker is not None or self.pending_delta is not None or self.pending_acquisition is not None or self.market_schedule is not None or self.trade_alert_config is not None or self.price_alert_config is not None:
            self.dashboard_status.setText('Stop game/resource monitoring, reminders and scheduled patch checks before restore.');return
        self.disarm_conversation();self.run_job(lambda:restore(self.kb,path,digest.strip()),self.dashboard_status.setText)
    def show_vector_status(self):
        from .vector_index import status
        self.run_job(lambda:status(self.kb),self.dashboard_status.setText)

    def build_vectors(self):
        from .vector_index import build
        if QMessageBox.question(self,'Build local vector index?','Runs up to 120 record embeddings through the installed local model. This may consume significant CPU, RAM or GPU time. Run outside gameplay. Continue?')!=QMessageBox.StandardButton.Yes:return
        self.run_job(lambda:build(self.kb),self.dashboard_status.setText)

    def clear_vectors(self):
        from .vector_index import clear
        if QMessageBox.question(self,'Clear derived index?','Only the derived local vector index is removed. Continue?')!=QMessageBox.StandardButton.Yes:return
        self.run_job(lambda:clear(self.kb),self.dashboard_status.setText)

    def benchmark_retrieval(self):
        from .benchmarks import retrieval
        self.run_job(lambda:json.dumps(retrieval(self.kb),indent=2),self.dashboard_status.setText)

    def benchmark_soak(self):
        from .benchmarks import synthetic
        cycles,ok=QInputDialog.getInt(self,'Synthetic stability workload','Repeated four-query cycles:',100,1,1000,10)
        if not ok:return
        if QMessageBox.question(self,'Run extended workload?','Uses a temporary 20,000-row database and repeated searches. Run outside gameplay. No live knowledge changes or model inference. Continue?')!=QMessageBox.StandardButton.Yes:return
        self.run_job(lambda:json.dumps(synthetic(20000,20,soak_cycles=cycles),indent=2),self.dashboard_status.setText)

    def benchmark_synthetic(self):
        from .benchmarks import synthetic
        rows,ok=QInputDialog.getInt(self,'Synthetic database benchmark','Temporary synthetic records (no live data modified):',20000,100,50000,100)
        if not ok:return
        if QMessageBox.question(self,'Run benchmark?','Uses temporary disk space and CPU. Run outside active gameplay. No network or live knowledge changes.')!=QMessageBox.StandardButton.Yes:return
        self.run_job(lambda:json.dumps(synthetic(rows),indent=2),self.dashboard_status.setText)

    def show_wddm(self):
        from .gpu_identity import report
        self.run_job(lambda:json.dumps(report(),indent=2),self.dashboard_status.setText)

    def prepare_gpu_settings(self):
        from .gpu_identity import report
        def select(text):
            try:rows=[r for r in json.loads(text)['adapters'] if not r['software'] and r['capacity_bytes']>=4*1024**3]
            except (ValueError,TypeError,KeyError):self.dashboard_status.setText('No verified adapter inventory.');return
            if not rows:self.dashboard_status.setText('No suitable dedicated-memory adapter reported.');return
            labels=[f"{r['name']} | {r['capacity_bytes']/1024**3:.2f} GiB | {r['adapter']}" for r in rows]
            preferred=next((i for i,r in enumerate(rows) if '6700 XT' in r['name'].upper()),0)
            label,ok=QInputDialog.getItem(self,'Choose intended AI adapter','Confirm the adapter used by the Ollama server separately:',labels,preferred,False)
            if not ok:return
            row=rows[labels.index(label)]
            self.gpu_adapter.setText(row['adapter']);self.gpu_bound.setChecked(False)
            self.resource_fields['vram_total'].setValue(max(1,round(row['capacity_bytes']/1024**3)))
            self.resource_fields['vram_reserve'].setValue(2);self.resource_fields['ram_reserve'].setValue(16)
            self.resource_fields['cpu_threads'].setValue(4);self.resource_fields['gpu_layers'].setValue(-1)
            self.workload.setCurrentText('gameplay');self.performance.setCurrentText('balanced');self.hybrid.setChecked(False)
            self.dashboard_status.setText('Draft settings prepared. Verify Ollama adapter and cloud configuration, confirm GPU binding in Settings, then save. No server changes applied.')
        self.run_job(lambda:json.dumps(report()),select)

    def copy_vulkan_guidance(self):
        index,ok=QInputDialog.getInt(self,'Verified Vulkan device index','Enter the actual Vulkan index of the intended AI GPU from Ollama logs (not DXGI or Task Manager numbering):',0,0,63)
        if not ok:return
        text=('Quit Ollama from the Windows taskbar. Open Edit environment variables for your account. '
              'Set these USER environment variables:\nOLLAMA_VULKAN=1\nGGML_VK_VISIBLE_DEVICES='+str(index)+
              '\nOLLAMA_NO_CLOUD=1\nOLLAMA_HOST=127.0.0.1:11434\nRestart Ollama from Start. Verify logs show local-only operation and the intended GPU. '
              'Use ollama ps and adapter memory observations to check actual inference allocation. '
              'These are instructions only; no environment settings have been changed.')
        QApplication.clipboard().setText(text)
        self.dashboard_status.setText(text)

    def model_lifecycle(self,load):
        from .model_diagnostics import lifecycle
        model=self.model.text().strip()
        if QMessageBox.question(self,'Confirm model operation?',('Load may consume significant RAM/VRAM. ' if load else 'Unloading may interrupt another Ollama client. ')+'Use only your intended local model; verify cloud disabled. Continue?')!=QMessageBox.StandardButton.Yes:return
        self.run_job(lambda:json.dumps(lifecycle(model,load),indent=2),self.dashboard_status.setText)

    def compare_local_models(self):
        from .model_diagnostics import compare_models
        if QMessageBox.question(self,'Compare local models?','Run only outside gameplay with Ollama cloud disabled and no other inference clients. Up to 16 synthetic requests; large models may be slow and consume substantial memory. No downloads. Continue?')!=QMessageBox.StandardButton.Yes:return
        self.run_job(lambda:json.dumps(compare_models(),indent=2),self.dashboard_status.setText)

    def probe_gpu_allocation(self):
        from .model_diagnostics import probe_allocation
        model=self.model.text().strip()
        if QMessageBox.question(self,'Probe GPU allocation?','Run outside gameplay with an idle Ollama server, no other inference clients and cloud disabled. Loads one installed model (at most 8 GiB model file), measures adapter memory changes, then requests unload. Continue?')!=QMessageBox.StandardButton.Yes:return
        selected=self.gpu_adapter.text().strip()
        if not selected:
            self.dashboard_status.setText('Prepare dedicated AI GPU settings first, then probe the selected adapter.');return
        self.run_job(lambda:json.dumps(probe_allocation(model,selected=selected),indent=2),self.dashboard_status.setText)

    def show_model_residency(self):
        from .model_diagnostics import residency
        self.run_job(lambda:json.dumps(residency(),indent=2),self.dashboard_status.setText)

    def evaluate_retrieval_pipeline(self):
        from .model_diagnostics import evaluate_pipeline
        from .core import validate_local_model
        model=self.model.text().strip();mode=self.performance.currentText()
        try:validate_local_model(model)
        except ValueError as exc:self.dashboard_status.setText(str(exc));return
        if mode=='offline':self.dashboard_status.setText('Choose a local inference mode first.');return
        if QMessageBox.question(self,'Run synthetic retrieval diagnostic?','Run outside gameplay with Ollama cloud disabled. Uses three synthetic questions and a temporary database; no player records. Continue?')!=QMessageBox.StandardButton.Yes:return
        self.run_job(lambda:json.dumps(evaluate_pipeline(Ollama(model,mode)),indent=2),self.dashboard_status.setText)

    def run_diagnostic_session(self):
        from .diagnostic_session import run
        model=self.model.text().strip();mode=self.performance.currentText()
        if QMessageBox.question(self,'Run bounded AI diagnostic session?','Close the game and stop other Ollama clients. Verify cloud is disabled. Tests one installed model (maximum 8 GiB file) in Light or Balanced mode, measures local allocation, and requests unload. No player data. Continue?')!=QMessageBox.StandardButton.Yes:return
        self.run_job(lambda:json.dumps(run(model,mode),indent=2),self.dashboard_status.setText)

    def evaluate_local_model(self):
        from .model_diagnostics import run_local
        model=self.model.text().strip();mode=self.performance.currentText()
        if QMessageBox.question(self,'Run local AI diagnostic?','Four synthetic inference prompts may use significant CPU/GPU resources. Run outside gameplay. Verify Ollama cloud is disabled first. No player records used. Continue?')!=QMessageBox.StandardButton.Yes:return
        self.run_job(lambda:json.dumps(run_local(model,mode),indent=2),self.dashboard_status.setText)

    def toggle_resource_monitor(self,enabled):
        if self.closing:return
        self.resource_epoch+=1;self.resource_monitor.clear()
        if enabled:self.resource_timer.start();self.sample_resources()
        else:self.resource_timer.stop();self.resource_status.setText('Resource monitor disabled.')

    def sample_resources(self):
        if self.closing:return
        if not self.resource_monitor_enabled.isChecked() or self.resource_worker is not None or self.reminder_worker is not None or self.worker is not None or self.voice_worker is not None or self.recorder.stream is not None or self.wake_armed:return
        from .resource_monitor import collect
        profile=preferences(self.kb);epoch=self.resource_epoch
        def operation():return json.dumps(collect())
        worker=Worker(operation);self.resource_worker=worker
        def done(text):
            if self.closing or not self.resource_monitor_enabled.isChecked() or epoch!=self.resource_epoch:return
            try:
                summary=self.resource_monitor.add(json.loads(text),profile)
                self.resource_status.setText('Resource pressure: '+('normal','elevated','critical')[summary['level']]+'; '+(', '.join(summary['reasons']) or 'no current threshold exceeded')+'; '+str(summary['samples'])+' retained samples.')
            except (ValueError,TypeError,KeyError):self.resource_status.setText('Resource sample unavailable.')
        def finished():
            self.resource_worker=None;worker.deleteLater()
        worker.done.connect(done);worker.finished.connect(finished);worker.start()

    def show_resource_summary(self):
        self.dashboard_status.setText(json.dumps(self.resource_monitor.summary(),indent=2))

    def show_performance(self):
        from .desktop_tools import performance_report
        self.run_job(performance_report,self.dashboard_status.setText)

    def personality_sample(self):
        from .training import LINES
        self.speak(LINES[self.persona.currentText()])
    def replay_log(self):
        from .replay import replay_file
        path,_=QFileDialog.getOpenFileName(self,'Select historical log excerpt (no live alerts)','','Logs (*.log *.txt)')
        if path:
            self.tabs.setCurrentIndex(0); self.run_job(lambda:replay_file(path))
    def start_live_telemetry(self):
        self.integration_policy()

    def refresh_live_status(self):
        if self.live_worker is None:return
        if not self.live_worker.isRunning():
            self.live_status.setText(self.live_state.describe());self.live_deck_status.setText(self.live_status.text())
            self.output.appendPlainText(self.live_state.session_debrief())
            self.live_timer.stop();self.live_worker.deleteLater();self.live_worker=None;self.live_stop=None
            self.live_record.setChecked(False);self.live_record.setEnabled(False)
            self.condition_alerts.setChecked(False);self.condition_alerts.setEnabled(False);self.fuel_alerts.setChecked(False);self.fuel_alerts.setEnabled(False);self.engineering_alerts.setChecked(False);self.engineering_alerts.setEnabled(False);self.survival_alerts.setChecked(False);self.survival_alerts.setEnabled(False);self.gameplay_events.setChecked(False);self.gameplay_events.setEnabled(False)
            self.refresh_observation_overlay()
            return
        self.refresh_observation_overlay()
        if not self.live_stop.is_set():
            from .activity_advisor import event_advice
            receipts=self.live_state.drain_gameplay_events()
            for receipt in receipts:self.output.appendPlainText('Gameplay receipt: '+receipt.describe())
            for message in event_advice(receipts,time.monotonic()):self.output.appendPlainText('Contextual suggestion: '+message)
            from .condition_advisor import event_report
            events,telemetry,now=self.live_state.condition_batch()
            for event in events:self.output.appendPlainText('Condition notice: '+event.describe())
            assessment=event_report(events,telemetry,now)
            if assessment:self.output.appendPlainText(assessment)
            fuel_notices=self.live_state.drain_fuel_notices()
            for message in fuel_notices:self.output.appendPlainText('Fuel notice: '+message)
            engineering_notices=self.live_state.drain_engineering_notices()
            for _,message in engineering_notices:self.output.appendPlainText('Engineering notice: '+message)
            survival_notices=self.live_state.drain_survival_notices()
            for message in survival_notices:self.output.appendPlainText('Survival notice: '+message)
            from .notice_priority import select_voice
            spoken=select_voice(survival=survival_notices,engineering=engineering_notices,
                                fuel=fuel_notices,assessment=assessment,events=events)
            if spoken and self.can_speak_notice():self.speak(spoken)
        self.live_status.setText('Stopping experimental telemetry…' if self.live_stop.is_set() else self.live_state.describe());self.live_deck_status.setText(self.live_status.text())

    def stop_live_telemetry(self):
        if self.live_stop is not None:self.live_stop.set()
        self.live_state.clear('Monitoring stopped')
        self.live_status.setText('Experimental telemetry disabled.');self.live_deck_status.setText(self.live_status.text())
        if self.live_worker is not None:
            if not self.live_worker.wait(6000):
                self.live_status.setText('Telemetry still stopping; try again.');self.live_deck_status.setText(self.live_status.text());return False
            self.output.appendPlainText(self.live_state.session_debrief())
            self.live_worker.deleteLater();self.live_worker=None;self.live_stop=None
        self.live_timer.stop();self.live_record.setChecked(False);self.live_record.setEnabled(False)
        self.condition_alerts.setChecked(False);self.condition_alerts.setEnabled(False);self.fuel_alerts.setChecked(False);self.fuel_alerts.setEnabled(False);self.engineering_alerts.setChecked(False);self.engineering_alerts.setEnabled(False);self.survival_alerts.setChecked(False);self.survival_alerts.setEnabled(False);self.gameplay_events.setChecked(False);self.gameplay_events.setEnabled(False)
        self.refresh_observation_overlay()
        return True

    def review_gameplay_events(self):
        self.tabs.setCurrentIndex(0);self.output.appendPlainText(self.live_state.review_gameplay_events())

    def clear_gameplay_events(self):
        self.live_state.clear_gameplay_events();self.output.appendPlainText('Cleared retained gameplay event receipts; prior displayed messages are unchanged.')

    def review_session_lessons(self):
        if self.live_worker is not None:
            self.live_status.setText('Stop monitoring before reviewing proposed lessons.');return
        if self.worker is not None:
            self.live_status.setText('Finish the active operation before reviewing lessons.');return
        candidates=self.live_state.lesson_candidates()
        if not candidates:
            self.output.appendPlainText('No session lesson candidates meet the observation minimums.');return
        choices=[f'{i+1}. {topic}: {note}' for i,(topic,note) in enumerate(candidates)]
        choice,ok=QInputDialog.getItem(self,'Review session lesson','Choose a proposed historical lesson to review:',choices,0,False)
        if not ok or choice not in choices:return
        topic,note=candidates[choices.index(choice)]
        edited,ok=QInputDialog.getMultiLineText(self,'Edit proposed lesson','Review or edit the note (one line, maximum 500 characters):',note)
        if not ok:return
        from .operational_lessons import clean,command
        try:edited=clean(edited,500)
        except ValueError as exc:
            self.output.appendPlainText(str(exc));return
        if QMessageBox.question(self,'Save operational lesson?',f'Topic: {topic}\n\n{edited}\n\nSave this historical note locally for future opt-in retrieval?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        self.tabs.setCurrentIndex(0)
        self.run_job(lambda:command(self.kb,'/lesson-add',[topic,edited]))

    def review_live_history(self):
        from .telemetry_history import History
        history=History(self.kb)
        self.tabs.setCurrentIndex(0);self.run_job(lambda: history.recent_assessment()+'\n\n'+history.review())

    def clear_live_history(self):
        from .telemetry_history import History
        if self.live_worker is not None:
            self.live_status.setText('Stop telemetry before clearing its history.');return
        if QMessageBox.question(self,'Clear recorded telemetry?','Delete all local experimental observations? Existing backups are unaffected.',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        self.tabs.setCurrentIndex(0);self.run_job(History(self.kb).clear)

    def game_observations(self,declared=None):
        from .game_state import compose
        telemetry=self.live_state.observation() if self.live_worker is not None and self.live_stop is not None and not self.live_stop.is_set() else None
        return compose(self.log_observation if self.watcher is not None else None,telemetry,declared)

    def current_context(self):
        from .condition_advisor import report
        from .game_state import compose
        telemetry,trends,stamp=None,(),time.monotonic()
        if self.live_worker is not None and self.live_stop is not None and not self.live_stop.is_set():
            telemetry,trends,stamp=self.live_state.context_snapshot()
        state=compose(self.log_observation if self.watcher is not None else None,telemetry,now=stamp)
        from .fuel_advisor import report as fuel_report
        from .engineering_observations import report as engineering_report
        from .survival_advisor import report as survival_report
        from .activity_advisor import compact_context
        if state.telemetry_received is None:trends=()
        leading=compact_context(state)
        from .decision_support import report as decision_report
        priority=decision_report(state,compact=True)
        if priority:
            header,sep,rest=leading.partition('\n')
            leading=header+'\n'+priority+sep+rest
        if trends:leading+='\n'+'\n'.join(trends)
        from .crew_objectives import context_summary
        crew=context_summary(self.kb)
        if crew:leading+='\n'+crew
        return leading+'\n'+self.manual_awareness.report(stamp)+'\n'+state.describe()+'\n'+report(state,compact=True)+'\n'+fuel_report(state)+'\n'+engineering_report(state,compact=True)+'\n'+survival_report(state)

    def enter_manual_reading(self):
        from .manual_awareness import LABELS
        label,ok=QInputDialog.getItem(self,'Manual HUD reading','Select a reading you can currently see in game:',list(LABELS.values()),0,False)
        if not ok:return
        field=next(k for k,v in LABELS.items() if v==label)
        if field=='environment_breathable':
            value,ok=QInputDialog.getItem(self,'Manual atmosphere flag','Displayed in-game atmosphere indicator:', ['Breathable','Non-breathable','Unknown'],0,False)
            if not ok:return
            value={'Breathable':True,'Non-breathable':False,'Unknown':None}[value]
        else:
            value,ok=QInputDialog.getInt(self,'Manual HUD percentage',label+' (percent; -1 clears the reading):',-1,-1,100)
            if not ok:return
            if value==-1:value=None
        now=time.monotonic()
        self.manual_awareness.update(field,value,now)
        self.output.appendPlainText(self.manual_awareness.report(now))
        if self.manual_alerts.isChecked():
            messages=self.manual_awareness.new_warnings(now)
            if messages and self.can_speak_notice():self.speak(messages[0])
    def review_manual_readings(self):
        self.tabs.setCurrentIndex(0);self.output.appendPlainText(self.manual_awareness.report(time.monotonic()))
    def clear_manual_readings(self):
        self.manual_awareness.clear();self.output.appendPlainText('Manual HUD observations cleared.')
    def review_decision_support(self):
        from .decision_support import report
        self.tabs.setCurrentIndex(0)
        self.output.appendPlainText(report(self.game_observations())+'\n'+self.manual_awareness.report(time.monotonic()))

    def review_activity_advice(self):
        from .activity_advisor import activity
        self.tabs.setCurrentIndex(0)
        self.output.appendPlainText(activity(self.game_observations()))

    def review_actor_observations(self):
        from .actor_fields import report
        from .survival_advisor import report as survival_report
        self.tabs.setCurrentIndex(0)
        state=self.game_observations()
        self.output.appendPlainText(report(state)+'\n'+survival_report(state))

    def review_equipment_observations(self):
        from .equipment_fields import report
        self.tabs.setCurrentIndex(0)
        self.output.appendPlainText(report(self.game_observations()))

    def review_vehicle_access(self):
        from .access_observations import report
        self.tabs.setCurrentIndex(0)
        self.output.appendPlainText(report(self.game_observations()))

    def review_engineering_observations(self):
        from .engineering_observations import report
        self.tabs.setCurrentIndex(0)
        self.output.appendPlainText(report(self.game_observations()))

    def review_ship_condition(self):
        from .condition_advisor import report
        self.tabs.setCurrentIndex(0)
        from .fuel_advisor import report as fuel_report
        state=self.game_observations()
        self.output.appendPlainText(report(state)+'\n'+fuel_report(state))

    def review_game_state(self):
        from .game_state import compose
        log=self.log_observation if self.watcher is not None else None
        telemetry=self.live_state.observation() if self.live_worker is not None and self.live_stop is not None and not self.live_stop.is_set() else None
        self.tabs.setCurrentIndex(0)
        self.run_job(lambda:compose(log,telemetry,preferences(self.kb)).describe())

    def toggle_transitions(self,enabled):
        if self.closing:return
        self.transition_tracker.reset();self.transition_history.clear()
        if enabled:self.transition_timer.start()
        else:self.transition_timer.stop()
    def track_game_transitions(self):
        if not self.transition_enabled.isChecked():return
        state=self.game_observations()
        self.transition_history.extend(self.transition_tracker.update(state,time.monotonic()))
        self.refresh_observation_overlay()
    def review_transitions(self):
        self.tabs.setCurrentIndex(0)
        self.output.appendPlainText('Recent observation transitions (session only; not confirmed gameplay events):\n'+('\n'.join(e.describe() for e in self.transition_history) or 'No transitions recorded.'))
    def refresh_observation_overlay(self):
        # Retain awareness update call sites; never create an external window.
        pass

    def inspect_live_schema(self):
        from .live_telemetry import inspect_schema
        path,_=QFileDialog.getOpenFileName(self,'Select trusted descriptor for offline inspection','','Descriptor sets (*.desc *.protoset *.pb)')
        if path:
            self.tabs.setCurrentIndex(0);self.run_job(lambda:inspect_schema(path))

    def sample_live_telemetry(self):
        self.integration_policy()

    def replay_observations(self):
        from .telemetry_provider import replay_json
        path,_=QFileDialog.getOpenFileName(self,'Select historical observation file (no live alerts)','','JSON (*.json)')
        if path:
            self.tabs.setCurrentIndex(0); self.run_job(lambda:replay_json(path))
    def export_wiki_update(self):
        from .wiki_refresh import export_categories_delta
        version,ok=QInputDialog.getText(self,'Wiki category update','Exact Wiki game-version code:')
        if not ok:return
        categories,ok=QInputDialog.getText(self,'Categories','Comma-separated: ships, missions, locations, items_Shield (up to 10):')
        if not ok:return
        selected=[x.strip() for x in categories.split(',') if x.strip()]
        path,_=QFileDialog.getSaveFileName(self,'Export category update for review','wiki-delta.json','JSON (*.json)')
        if not path:return
        if QMessageBox.question(self,'Request community data?','This fetches the selected community data categories. No existing database changes; other categories may remain older. Continue?' )!=QMessageBox.StandardButton.Yes:return
        self.run_job(lambda:export_categories_delta(self.kb,selected,version.strip(),path),self.diagnostics.setPlainText)
    def export_reconciliation(self):
        from .completion import export_exact_duplicates
        category,ok=QInputDialog.getText(self,'Reconciliation','Exact category (e.g. ships):')
        if not ok:return
        path,_=QFileDialog.getSaveFileName(self,'Export proposed reconciliation','deduplicate-delta.json','JSON (*.json)')
        if path:self.run_job(lambda:export_exact_duplicates(self.kb,category,path),self.diagnostics.setPlainText)
    def show_knowledge_gaps(self):
        from .reconciliation import gaps
        version,ok=QInputDialog.getText(self,'Knowledge gaps','Exact recorded snapshot version:')
        if ok:self.run_job(lambda:gaps(self.kb,version.strip()),self.diagnostics.setPlainText)

    def export_patch_reconciliation(self):
        from .reconciliation import export
        version,ok=QInputDialog.getText(self,'Patch reconciliation','Exact Wiki game-version code:')
        if not ok:return
        categories,ok=QInputDialog.getText(self,'Patch reconciliation','Comma-separated categories (up to 10):')
        if not ok:return
        path,_=QFileDialog.getSaveFileName(self,'Export additive patch proposal','patch-reconcile.json','JSON (*.json)')
        if not path:return
        if QMessageBox.question(self,'Fetch reconciliation data?','Contact Wiki and export a reviewed proposal retaining historical versions and absent provider entities? No changes applied.')!=QMessageBox.StandardButton.Yes:return
        selected=[x.strip() for x in categories.split(',') if x.strip()]
        self.run_job(lambda:export(self.kb,selected,version.strip(),path),self.diagnostics.setPlainText)

    def audit_knowledge(self):
        from .completion import audit_text
        self.run_job(lambda:audit_text(self.kb),self.diagnostics.setPlainText)
    def toggle_patch_schedule(self,enabled):
        if self.closing:return
        if enabled:
            self.next_patch_check=0.0; self.patch_timer.start()
        else:self.patch_timer.stop()
    def scheduled_patch_check(self):
        if self.closing:return
        if not self.patch_schedule.isChecked() or time.monotonic()<self.next_patch_check or not self.idle_for_maintenance():return
        if self.worker is not None:return
        if self.wake_armed or self.recorder.stream is not None or (self.voice_worker and self.voice_worker.isRunning()):return
        self.next_patch_check=time.monotonic()+self.patch_interval.value()*3600
        self.discover_patch()
    def rollback_knowledge(self):
        from .knowledge_history import rollback_latest
        if QMessageBox.question(self,'Roll back knowledge?','Restore only the previous category records. Player records are retained. Continue?')==QMessageBox.StandardButton.Yes:
            self.run_job(lambda:rollback_latest(self.kb),self.diagnostics.setPlainText)
    def install_lifeform_starter(self):
        from .lifeform_index import export
        import tempfile
        import hashlib
        from pathlib import Path
        if QMessageBox.question(self,'Install starter index?','Add documented creature and mission-giver names locally without replacing existing entries. No internet request. Continue?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        def work():
            with tempfile.TemporaryDirectory() as folder:
                path=Path(folder)/'lifeforms.json'
                report=export(self.kb,path,offline=True)
                count=apply_delta(self.kb,path,hashlib.sha256(path.read_bytes()).hexdigest())
                return report+'\\nApplied: '+str(count)+' total replacement-category rows.'
        self.run_job(work,self.diagnostics.setPlainText)

    def export_lifeform_index(self):
        from .lifeform_index import export
        path,_=QFileDialog.getSaveFileName(self,'Export creature and NPC archive update','lifeforms-delta.json','JSON (*.json)')
        if path and QMessageBox.question(self,'Fetch public Wiki index?','Retrieve public fauna and character metadata. These are archive records, not live spawn data. Review before applying.',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)==QMessageBox.StandardButton.Yes:
            self.run_job(lambda:export(self.kb,path),self.diagnostics.setPlainText)

    def export_metadata_index(self):
        from .index_refresh import INDEXES,export_index
        category,ok=QInputDialog.getItem(self,'Provider metadata index','Index:',list(INDEXES),0,False)
        if not ok:return
        version=''
        if INDEXES[category][1]:
            version,ok=QInputDialog.getText(self,'Requested version','Exact Wiki game-version code:')
            if not ok:return
        path,_=QFileDialog.getSaveFileName(self,'Export metadata for review','metadata-delta.json','JSON (*.json)')
        if path and QMessageBox.question(self,'Download metadata?','Fetch provider metadata only; original records are retained. Continue?')==QMessageBox.StandardButton.Yes:
            self.run_job(lambda:export_index(self.kb,category,version.strip(),path),self.diagnostics.setPlainText)
    def provider_detail_coverage(self):
        from .provider_details import DETAILS,coverage_text
        category,ok=QInputDialog.getItem(self,'Local detail coverage','Detail collection:',list(DETAILS),0,False)
        if not ok:return
        version=''
        if DETAILS[category][3]:
            version,ok=QInputDialog.getText(self,'Requested version','Exact Wiki game-version code:')
            if not ok:return
        self.run_job(lambda:coverage_text(self.kb,category,version.strip()),self.diagnostics.setPlainText)
    def export_provider_details(self,next_batch=False):
        from .provider_details import DETAILS,export_details,export_next_details
        category,ok=QInputDialog.getItem(self,'Selected Wiki details','Detail collection:',list(DETAILS),0,False)
        if not ok:return
        ids=''
        if not next_batch:
            ids,ok=QInputDialog.getText(self,'Provider IDs','Exact IDs from the provider index, comma-separated (1–20):')
            if not ok:return
        version=''
        if DETAILS[category][3]:
            version,ok=QInputDialog.getText(self,'Requested version','Exact Wiki game-version code:')
            if not ok:return
        path,_=QFileDialog.getSaveFileName(self,'Export reviewed details','detail-delta.json','JSON (*.json)')
        if path and QMessageBox.question(self,'Fetch selected details?','Fetch selected public records for personal use. Credit Star Citizen Wiki API; original archives remain unchanged. Review before applying. Continue?')==QMessageBox.StandardButton.Yes:
            operation=(lambda:export_next_details(self.kb,category,version.strip(),path)) if next_batch else (lambda:export_details(self.kb,category,[x.strip() for x in ids.split(',') if x.strip()],version.strip(),path))
            self.run_job(operation,self.diagnostics.setPlainText)
    def probe_providers(self):
        from .provider_details import probe_providers
        commodity,ok=QInputDialog.getText(self,'Public API check','Commodity to request from UEX (no player records sent):',text='Gold')
        if ok and commodity.strip() and QMessageBox.question(self,'Contact public providers?','Check Wiki default version and request UEX prices for this commodity? No local records will be changed.')==QMessageBox.StandardButton.Yes:
            self.run_job(lambda:probe_providers(commodity.strip()),self.diagnostics.setPlainText)
    def check_wiki_provider(self):
        from .provider_probe import probe
        version,ok=QInputDialog.getText(self,'Wiki provider check','Exact provider game-version code:')
        if not ok:return
        category,ok=QInputDialog.getText(self,'Wiki provider check','Category: ships, locations, missions or items_TYPE')
        if not ok:return
        if QMessageBox.question(self,'Contact Wiki?','Send only the chosen category and patch to the public provider for a one-record compatibility check? No records imported.')!=QMessageBox.StandardButton.Yes:return
        self.run_job(lambda:json.dumps(probe(category.strip(),version.strip()),indent=2),self.diagnostics.setPlainText)

    def propose_local_archive(self):
        from .archive_acquisition import propose
        source,_=QFileDialog.getOpenFileName(self,'Select authorized local lore archive','','JSON (*.json)')
        if not source:return
        digest,ok=QInputDialog.getText(self,'Verify local archive','Independently trusted SHA-256:')
        if not ok:return
        if QMessageBox.question(self,'Review archive rights','Confirm you have permission to use these records. A checksum does not establish rights or authenticity. Export an additive proposal only?')!=QMessageBox.StandardButton.Yes:return
        destination,_=QFileDialog.getSaveFileName(self,'Export archive review proposal','local-lore-delta.json','JSON (*.json)')
        if destination:self.run_job(lambda:propose(self.kb,source,digest.strip(),destination),self.diagnostics.setPlainText)

    def propose_local_source(self):
        from .local_acquisition import propose
        source,_=QFileDialog.getOpenFileName(self,'Trusted category records source','','JSON (*.json)')
        if not source:return
        digest,ok=QInputDialog.getText(self,'Verify local source','Independently trusted SHA-256:')
        if not ok:return
        version,ok=QInputDialog.getText(self,'Local reconciliation','Exact source patch:')
        if not ok:return
        destination,_=QFileDialog.getSaveFileName(self,'Export review proposal','local-reconcile.json','JSON (*.json)')
        if not destination:return
        self.run_job(lambda:propose(self.kb,source,digest.strip(),version.strip(),destination),self.diagnostics.setPlainText)

    def discover_patch(self):
        from .wiki_refresh import discover_default_version
        from .completion import refresh_plan
        self.run_job(lambda:refresh_plan(self.kb,discover_default_version()),self.diagnostics.setPlainText)
    def import_hangar_file(self):
        from .player_tools import import_hangar
        path,_=QFileDialog.getOpenFileName(self,'Select normalized hangar export','','JSON (*.json)')
        if path:
            try: self.output.appendPlainText(import_hangar(self.kb,path))
            except (OSError,ValueError) as exc: QMessageBox.warning(self,'Import failed',str(exc))
    def export_session_file(self):
        from .player_tools import export_session
        path,_=QFileDialog.getSaveFileName(self,'Export private session journal','session-journal.json','JSON (*.json)')
        if path:
            try: self.output.appendPlainText(f'Exported {export_session(self.kb,path)} journal entries.')
            except (OSError,ValueError) as exc: QMessageBox.warning(self,'Export failed',str(exc))
    def open_loadout_editor(self):
        if self.worker is not None or self.recorder.stream is not None or (self.voice_worker and self.voice_worker.isRunning()) or self.wake_armed:return
        from .editor_qt import LoadoutEditor
        LoadoutEditor(self.kb,self).exec()
    def open_recursive_editor(self):
        if self.worker is not None or self.recorder.stream is not None or (self.voice_worker and self.voice_worker.isRunning()) or self.wake_armed:return
        from .configuration_qt import ConfigurationEditor
        ConfigurationEditor(self.kb,self).exec()
    def full_import_blocked(self):
        if self.pending_delta is not None or self.pending_acquisition is not None:
            self.diagnostics.setPlainText('Cancel queued knowledge updates before full replacement.');return True
        return False

    def download_knowledge(self):
        from .acquisition import download_snapshot
        url,ok=QInputDialog.getText(self,'Snapshot source','Trusted HTTPS .zip or .json URL (no credentials):')
        if not ok:return
        digest,ok=QInputDialog.getText(self,'Verify source','Independently trusted SHA-256:')
        if not ok:return
        if QMessageBox.question(self,'Download and replace knowledge?','This makes an internet request, verifies the snapshot and creates a complete private recovery backup before replacing knowledge and rollback history. Continue?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        if self.full_import_blocked():return
        self.run_job(lambda:download_snapshot(self.kb,url.strip(),digest.strip(),recoverable=True),self.diagnostics.setPlainText)
    def check_model(self):
        from .acquisition import model_readiness
        model=self.model.text().strip()
        self.run_job(lambda:model_readiness(model),self.diagnostics.setPlainText)
    def copy_model_setup(self):
        from .core import validate_local_model
        model=self.model.text().strip()
        try:validate_local_model(model)
        except ValueError as exc:self.voice_status.setText(str(exc));return
        QApplication.clipboard().setText('ollama pull '+model)
        self.voice_status.setText('Command copied. Install Ollama from its official site first; review and run in your terminal. No download started.')
    def save_settings(self):
        if self.worker is not None:
            self.voice_status.setText('Finish the active operation before saving settings.');return
        try:
            from .core import validate_local_model
            validate_local_model(self.model.text().strip())
            from .model_policy import validate_configuration
            validate_configuration(self.gpu_adapter.text().strip(),self.gpu_bound.isChecked(),self.resource_fields['vram_total'].value(),self.resource_fields['vram_reserve'].value())
            from .game_input_policy import validate_mappings
            command_keys=validate_mappings({phrase:field.text() for phrase,field in self.voice_command_keys.items()},strict=True)
            save(self.settings_path,dict(voice_command_keys=command_keys,model=self.model.text().strip(),whisper_path=self.whisper_path.text().strip(),voice=self.voice.text().strip(),wake_phrase=self.wake_phrase.text().strip(),rate=self.rate.value(),volume=self.volume.value(),speak_replies=self.speak_replies.isChecked(),speak_alerts=self.speak_alerts.isChecked(),alerts=self.alerts.isChecked(),overlay_opacity=self.legacy_overlay_opacity,ui_font_size=self.ui_font_size.value(),piper_executable=self.piper_executable.text(),piper_model=self.piper_model.text(),**{'piper_'+name:field.text() for name,field in self.piper_personas.items()}))
            preferences(self.kb,'persona',self.persona.currentText()); preferences(self.kb,'performance',self.performance.currentText()); preferences(self.kb,'tools','on' if self.model_tools.isChecked() else 'off'); preferences(self.kb,'memory','on' if self.older_memory.isChecked() else 'off')
            for key,field in self.verbosity_fields.items():preferences(self.kb,key,field.currentText())
            preferences(self.kb,'private','on' if self.private_conversation.isChecked() else 'off')
            preferences(self.kb,'workload',self.workload.currentText());preferences(self.kb,'gpu_adapter',self.gpu_adapter.text().strip());preferences(self.kb,'hybrid','on' if self.hybrid.isChecked() else 'off');preferences(self.kb,'gpu_bound','on' if self.gpu_bound.isChecked() else 'off')
            for key,field in self.resource_fields.items():preferences(self.kb,key,str(field.value()))
            for key,field in self.advanced_preferences.items():preferences(self.kb,key,'on' if field.isChecked() else 'off')
            self.voice_status.setText('Settings saved locally.')
        except ValueError as exc:self.voice_status.setText('Settings not saved: '+str(exc)[:240])
        except Exception as exc: self.voice_status.setText('Settings not saved: '+type(exc).__name__)
    def show_operation_board(self):
        from .expedition_register import board
        from .completion import recommend
        self.run_job(lambda:board(self.kb)+'\n\n'+recommend(self.kb,include_registers=False),self.dashboard_status.setText)

    def show_saved_expedition(self):
        from .expedition_register import show
        title,ok=QInputDialog.getText(self,'Saved expedition','Exact saved expedition name:')
        if ok and title.strip():self.run_job(lambda:show(self.kb,title.strip()),self.dashboard_status.setText)

    def guided_expedition(self):
        from PySide6.QtWidgets import QDialog,QDialogButtonBox
        from .expedition import plan
        dialog=QDialog(self);dialog.setWindowTitle('Simple one-leg expedition');form=QFormLayout(dialog)
        origin=QLineEdit();destination=QLineEdit();origin.setMaxLength(100);destination.setMaxLength(100)
        form.addRow('Departure',origin);form.addRow('Destination',destination)
        fields={}
        for key,label,lo,hi,default in [('minutes','Total time budget (min)',1,10080,30),('travel','Travel time (min)',1,10080,5),('capacity','Fuel capacity (ticks)',1,1000,10),('fuel','Starting fuel (ticks)',0,1000,8),('reserve','Minimum reserve (ticks)',0,999,2),('cost','Travel fuel (ticks)',0,1000,4)]:
            field=PageIntegerSpinBox();field.setRange(lo,hi);field.setValue(default);fields[key]=field;form.addRow(label,field)
        note=QLabel('Manual estimates, one directed leg only. Advanced tasks, alternate destinations and refueling can be added in the structured editor.');note.setWordWrap(True);form.addRow(note)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel);buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject);form.addRow(buttons)
        if dialog.exec()!=QDialog.DialogCode.Accepted:return
        v={k:w.value() for k,w in fields.items()};a=origin.text().strip();b=destination.text().strip()
        obj={'start':a,'destinations':[b],'minutes':v['minutes'],'capacity':v['capacity'],'fuel':v['fuel'],'reserve':v['reserve'],'legs':[[a,b,v['travel'],v['cost']]],'refuel':{},'tasks':[]}
        try:plan(obj)
        except ValueError as exc:QMessageBox.warning(self,'Invalid expedition',str(exc));return
        self.plan_category.setCurrentIndex(0);self.plan_filter_effect.setCurrentIndex(0);self.plan_search.setText('/expedition-plan')
        self.plan_args.setText(json.dumps(obj,ensure_ascii=False,separators=(',',':')))

    def edit_crew_graph(self):
        from .crew_qt import CrewEditor
        from .engineering import decode
        from .scenario_templates import example
        entry=self.plan_kind.currentData()
        verb=entry.verb if entry is not None and entry.verb in ('/crew-assignment','/crew-contingencies','/crew-pair-contingencies') else '/crew-assignment'
        try:
            raw=self.plan_args.text() if entry is not None and entry.verb==verb and self.plan_args.text().strip() else example(verb)
            dialog=CrewEditor(self,decode(raw))
        except (ValueError,TypeError,KeyError) as exc:QMessageBox.warning(self,'Cannot open crew draft',str(exc)[:300]);return
        if dialog.exec()!=dialog.DialogCode.Accepted:return
        self.plan_category.setCurrentIndex(0);self.plan_filter_effect.setCurrentIndex(0);self.plan_search.setText(verb)
        for i in range(self.plan_kind.count()):
            if self.plan_kind.itemData(i).verb==verb:self.plan_kind.setCurrentIndex(i);break
        self.plan_args.setText(dialog.result_draft)

    def edit_expedition_graph(self):
        from .expedition_qt import ExpeditionEditor
        from .expedition import validate
        from .engineering import decode
        entry=self.plan_kind.currentData();obj=None
        if entry is not None and entry.verb=='/expedition-plan' and self.plan_args.text().strip():
            try:obj=decode(self.plan_args.text());validate(obj)
            except (ValueError,TypeError,KeyError) as exc:QMessageBox.warning(self,'Invalid current draft',str(exc)[:300]);return
        try:dialog=ExpeditionEditor(self,obj)
        except ValueError as exc:QMessageBox.warning(self,'Cannot open graphical draft',str(exc));return
        if dialog.exec()!=dialog.DialogCode.Accepted:return
        self.plan_category.setCurrentIndex(0);self.plan_filter_effect.setCurrentIndex(0);self.plan_search.setText('/expedition-plan');self.plan_args.setText(dialog.result_draft)

    def draft_expedition(self):
        from .scenario_draft import draft
        from .core import validate_local_model
        from .model_policy import installed
        profile=preferences(self.kb)
        if profile.get('workload','manual')!='manual' or profile.get('performance','light') not in ('balanced','quality','deep'):
            QMessageBox.information(self,'Drafting unavailable','Use saved Manual workload with Balanced, Quality or Deep local inference outside gameplay. Managed gameplay settings are not bypassed.');return
        model=self.model.text().strip()
        try:validate_local_model(model)
        except ValueError as exc:QMessageBox.warning(self,'Invalid model',str(exc));return
        description,ok=QInputDialog.getMultiLineText(self,'Draft expedition locally','Enter all known starting fuel, reserve, capacity, time budget, endpoints, travel legs and task estimates. Explicitly state if no refueling or tasks. Missing or incorrect model values require review. No game actions.','')
        if not ok:return
        if QMessageBox.question(self,'Use local model?','Run outside gameplay, with Ollama cloud disabled and the intended GPU configured. Only this description is sent to the local server. The draft will not run or save automatically. Continue?')!=QMessageBox.StandardButton.Yes:return
        def work():
            if model not in installed():raise ValueError('Choose an installed local model; no download.')
            return json.dumps(draft(Ollama(model,profile['performance']),description),ensure_ascii=False)
        def done(raw):
            try:r=json.loads(raw)
            except (ValueError,TypeError):QMessageBox.warning(self,'Draft failed',str(raw)[:300]);return
            if r['missing']:
                QMessageBox.information(self,'More details required','\n'.join(r['missing']));return
            from .expedition_qt import ExpeditionEditor
            try:dialog=ExpeditionEditor(self,r['scenario'])
            except ValueError as exc:QMessageBox.warning(self,'Cannot open graphical draft',str(exc));return
            if dialog.exec()==dialog.DialogCode.Accepted:
                self.plan_category.setCurrentIndex(0);self.plan_filter_effect.setCurrentIndex(0);self.plan_search.setText('/expedition-plan');self.plan_args.setText(dialog.result_draft)
        self.run_job(work,done)

    def edit_native_planner_form(self):
        from .planner_forms import PlannerForm,SUPPORTED
        from .engineering import decode
        from .scenario_templates import example
        supported=SUPPORTED
        entry=self.plan_kind.currentData()
        if entry is not None and entry.verb in supported:verb=entry.verb
        else:
            verb,ok=QInputDialog.getItem(self,'Native planner form','Choose operation:',list(supported),0,False)
            if not ok:return
        try:
            raw=self.plan_args.text() if entry is not None and entry.verb==verb and self.plan_args.text().strip() else example(verb)
            dialog=PlannerForm(self,verb=verb,scenario=decode(raw))
        except (ValueError,TypeError,KeyError,ArithmeticError) as exc:
            QMessageBox.warning(self,'Cannot open planner draft',str(exc)[:300]);return
        if dialog.exec()!=dialog.DialogCode.Accepted:return
        self.plan_category.setCurrentIndex(0);self.plan_filter_effect.setCurrentIndex(0);self.plan_search.setText(verb)
        for i in range(self.plan_kind.count()):
            if self.plan_kind.itemData(i).verb==verb:self.plan_kind.setCurrentIndex(i);break
        self.plan_args.setText(dialog.result_draft)

    def edit_planner_scenario(self):
        from .scenario_templates import example
        from .gameplay import JSON_TAILS
        from .engineering import decode
        entry=self.plan_kind.currentData()
        if entry is None or JSON_TAILS.get(entry.verb)!=0:
            QMessageBox.information(self,'Scenario editor','Select a JSON-only planner operation. Mixed arguments remain in the main field.');return
        draft=self.plan_args.text() or example(entry.verb) or '{}'
        raw,ok=QInputDialog.getMultiLineText(self,'Edit local scenario','Illustrative values only; replace them with your actual declared inputs. Accepting edits does not run the planner.',draft)
        if not ok:return
        try:
            obj=decode(raw)
            if not isinstance(obj,(dict,list)):raise ValueError('Scenario must be a JSON object or array.')
            compact=json.dumps(obj,ensure_ascii=False,allow_nan=False,separators=(',',':'))
            if len(compact)+len(entry.verb)+1>33000:raise ValueError('Scenario exceeds planner input limit.')
        except (ValueError,TypeError,RecursionError) as exc:
            QMessageBox.warning(self,'Invalid scenario',str(exc)[:300]);return
        self.plan_args.setText(compact)

    def run_selected_plan(self):
        from .planner_catalog import confirmation_required
        entry=self.plan_kind.currentData()
        if entry is None:return
        from .planner_input import prepare
        try:
            command=prepare(entry,self.plan_args.text())
        except (ValueError,TypeError,RecursionError) as exc:
            QMessageBox.warning(self,'Review planner input',str(exc)[:500]);return
        if confirmation_required(entry):
            if QMessageBox.question(self,'Review planner operation',f'{entry.title} ({entry.verb})\nOperation type: {entry.effect}.\nRun with the currently entered arguments?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        self.run_command(command)
    def run_command(self,command):
        self.tabs.setCurrentIndex(0)
        model=self.model.text().strip(); context=self.current_context()
        monitor=self.resource_monitor if self.resource_monitor_enabled.isChecked() else None
        def work():
            profile=preferences(self.kb)
            return answer(command,self.kb,Ollama(model,profile.get('performance','light')),context,resource_monitor=monitor)
        if self.run_job(work,lambda text:self.show_command_reply(command,text)):self.output.appendPlainText('\nYou: '+command)
    def select_model(self):
        path=QFileDialog.getExistingDirectory(self,'Local faster-whisper model folder')
        if path:self.whisper_path.setText(path)
    def select_piper(self):
        path,_=QFileDialog.getOpenFileName(self,'Select a trusted standalone Piper executable','','piper.exe (piper.exe)')
        if path:
            self.neural_enabled.setChecked(False); self.piper_executable.setText(path)
    def refresh_outputs(self):
        try:
            from PySide6.QtMultimedia import QMediaDevices
            previous=self.audio_output.currentData()
            values=list(QMediaDevices.audioOutputs())
            self.audio_output.clear(); self.audio_output.addItem('System default',None)
            for device in values:self.audio_output.addItem(device.description(),bytes(device.id()).hex())
            match=self.audio_output.findData(previous)
            if match>=0:self.audio_output.setCurrentIndex(match)
            elif previous is not None:self.voice_status.setText('Previous output unavailable. System default selected; review before playback.')
        except Exception as exc:self.voice_status.setText('Audio output enumeration failed: '+type(exc).__name__)
    def check_voice_configuration(self):
        from .voice_diagnostics import report
        if not self.voice_profile_idle() or self.wake_armed or self.wake.state()!=QProcess.ProcessState.NotRunning or self.speech.state()!=QProcess.ProcessState.NotRunning or (self.neural and self.neural.active):
            self.voice_status.setText('Stop voice capture, wake, playback and active operations before checking configuration.');return
        args=dict(device=self.mic.currentData(),whisper=self.whisper_path.text().strip(),phrase=self.wake_phrase.text(),neural=self.neural_enabled.isChecked(),executable=self.piper_executable.text().strip(),voices={'piper_model':self.piper_model.text(),**{'piper_'+name:field.text() for name,field in self.piper_personas.items()}},persona=self.persona.currentText(),volume=self.volume.value())
        if self.run_job(lambda:report(**args),self.diagnostics.setPlainText):self.tabs.setCurrentIndex(3)

    def refresh_mics(self):
        try:
            previous=self.mic.currentData();old_label=self.mic.currentText()
            values=devices(); self.mic.clear(); self.mic.addItem('System default',None)
            for idx,name in values:self.mic.addItem(f'{idx}: {name}',idx)
            match=self.mic.findData(previous)
            if previous is not None and match>=0 and self.mic.itemText(match)==old_label:self.mic.setCurrentIndex(match)
            elif previous is not None:
                self.voice_status.setText('Previous input is no longer an exact match. System default selected; review before recording.');return
            self.voice_status.setText(f'{len(values)} microphone inputs found.')
        except Exception as exc: self.voice_status.setText('Audio unavailable: '+type(exc).__name__)
    def set_global_hotkey(self, enabled):
        try:
            if enabled: self.global_voice.enable(int(self.winId()))
            else:
                if self.hold_timer.isActive():self.finish_recording()
                self.global_voice.disable()
            self.voice_status.setText("Global recording toggle enabled." if enabled else "Global recording toggle disabled.")
        except OSError as exc:
            self.hotkey_enabled.blockSignals(True); self.hotkey_enabled.setChecked(self.global_voice.hwnd is not None); self.hotkey_enabled.blockSignals(False); self.voice_status.setText(str(exc))
    def nativeEvent(self, eventType, message):
        if sys.platform=="win32" and getattr(self,"global_voice",None) and self.global_voice.hwnd is not None:
            import ctypes
            from ctypes.wintypes import MSG
            msg=MSG.from_address(int(message))
            if self.global_voice.matches(msg.message,msg.wParam):
                QTimer.singleShot(0,self.global_recording); return True,0
        return super().nativeEvent(eventType,message)
    def configure_tray_voice(self,enabled):
        if enabled and QMessageBox.question(self,'Background voice questions?',
                'With the global hotkey enabled, explicitly recorded questions may be submitted locally without visual review only when recognition diagnostics pass. Uncertain speech is discarded. No game input, wake microphone or overlay is enabled.',
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:
            self.tray_voice.blockSignals(True);self.tray_voice.setChecked(False);self.tray_voice.blockSignals(False)
        elif not enabled:
            self.background_capture=False;self.background_pending=None;self.transcript_gate.cancel()
    def configure_tray_wake(self,enabled):
        if enabled and QMessageBox.question(self,'Allow background wake listener?',
                'An explicitly armed session listens locally for your wake phrase for up to ten minutes, even while hidden. Only recognized, unassisted questions and exact preview commands are submitted. Disarm from the tray at any time. No game inputs are sent.',
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:
            self.tray_wake.blockSignals(True);self.tray_wake.setChecked(False);self.tray_wake.blockSignals(False)
        elif not enabled:self.disarm_conversation()
    def configure_followup_voice(self,enabled):
        if enabled and QMessageBox.question(self,'Allow bounded follow-up listening?',
                'During an explicitly armed background wake session, after a spoken answer the microphone can open once for eight seconds without a new wake phrase. Uncertain speech is discarded. You can disarm from the tray. No game input is sent.',
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:
            self.followup_voice.blockSignals(True);self.followup_voice.setChecked(False);self.followup_voice.blockSignals(False)
        elif not enabled:
            self.followup_pending=False;self.followup_expires=0;self.followup_playback=None;self.followup_question=None;self.followup_capture_question=None
            if self.background_origin=='followup':self.disarm_conversation()
    def background_wake_active(self):
        return self.tray_wake.isChecked() and not self.closing and time.monotonic()<self.background_wake_deadline
    def start_background_conversation(self):
        if self.closing or self.tray is None or not self.tray_wake.isChecked():return
        if self.worker is not None or self.voice_worker is not None or self.recorder.stream is not None or self.question.text().strip():return
        if not self.whisper_path.text().strip():self.voice_status.setText('Select a local Whisper model first.');return
        self.disarm_conversation()
        self.background_wake_deadline=time.monotonic()+600
        self.conversation_deadline=self.background_wake_deadline;self.conversation_timer.start();self.conversation_tick()
    def global_recording(self):
        if self.closing:return
        if not self.hotkey_enabled.isChecked() or self.global_voice.hwnd is None:return
        hidden=not self.isVisible()
        if hidden and not self.tray_voice.isChecked():return
        if self.recorder.stream is not None:
            if not self.global_hold.isChecked():self.finish_recording()
            return
        if self.global_hold.isChecked() and not hold_key_down():return
        self.begin_recording()
        if self.recorder.stream is not None:
            self.background_capture=hidden;self.background_origin='hotkey' if hidden else None
            if self.global_hold.isChecked():self.hold_timer.start()
    def check_global_hold(self):
        if not hold_key_down():self.finish_recording()
    def start_conversation(self):
        if self.closing:return
        if self.recorder.stream is not None or self.voice_worker is not None:return
        if QMessageBox.question(self,'Hands-free conversation?','For up to 10 minutes while visible, Windows listens for your wake phrase; a short local Whisper recording may be submitted as a question only when recognition diagnostics pass; uncertain or assisted speech requires review. Speech and microphone never overlap. Say no private information. Disarm to stop.')!=QMessageBox.StandardButton.Yes:return
        if not self.whisper_path.text().strip():self.voice_status.setText('Select a local Whisper model first.');return
        if self.closing:return
        self.conversation_deadline=time.monotonic()+600;self.conversation_timer.start();self.conversation_tick()
    def disarm_conversation(self):
        self.followup_pending=False;self.followup_expires=0;self.followup_generation+=1;self.followup_playback=None;self.followup_question=None;self.followup_capture_question=None
        self.transcript_gate.cancel();self.hold_timer.stop();self.background_capture=False;self.background_pending=None;self.background_origin=None;self.background_wake_deadline=0
        if self.noise_capture:
            self.noise_capture=False;self.noise_status.setText('Ambient recording discarded; previous baseline unchanged.')
        if self.training_reference is not None:
            self.training_reference=None
            self.training_result.setPlainText('Training recording discarded.')
        self.conversation_deadline=0;self.conversation_timer.stop();self.wake_capture=False;self.pending_voice=None;self.stop_wake()
        if self.recorder.stream is not None:
            self.timer.stop()
            try:self.recorder.stop()
            except Exception:pass
    def conversation_tick(self):
        if (not self.isVisible() and not self.background_wake_active()) or time.monotonic()+60>self.conversation_deadline:
            self.disarm_conversation();return
        if self.wake_armed or self.recorder.stream is not None or self.voice_worker is not None or self.worker is not None or self.question.text().strip() or self.speech.state()!=QProcess.ProcessState.NotRunning or (self.neural and self.neural.active) or self.dialogue_queue:return
        if self.followup_pending:
            self.followup_pending=False
            if self.followup_voice.isChecked() and self.background_wake_active() and time.monotonic()<self.followup_expires:
                previous=self.followup_question
                self.begin_recording()
                if self.recorder.stream is not None:
                    self.followup_capture_question=(previous,time.monotonic()) if previous else None
                    self.background_capture=True;self.background_origin='followup';self.timer.start(8000)
                    self.voice_status.setText('Follow-up microphone open for eight seconds.');return
        self.arm_wake()
    def start_dialogue(self):
        if self.wake_armed or self.recorder.stream is not None or self.voice_worker is not None:return
        self.stop_speech();self.dialogue_queue=[('balanced','Pilot: Confirm ready for departure.'),('military','Gunner: Station check complete in this demonstration.'),('balanced','Pilot: Acknowledged. Verify actual crew readiness in game.')];self.dialogue_deadline=time.monotonic()+180;self.dialogue_timer.start();self.dialogue_tick()
    def start_crew_briefing(self):
        if not self.isVisible() or self.worker is not None or self.wake_armed or self.recorder.stream is not None or self.voice_worker is not None or self.question.text().strip() or self.conversation_deadline>time.monotonic() or self.speech.state()!=QProcess.ProcessState.NotRunning or (self.neural and self.neural.active) or self.dialogue_queue:
            self.voice_status.setText('Finish active conversation, draft or audio before starting a crew briefing.');return
        from .fleet_tools import crew_briefing
        try:lines=crew_briefing(self.kb)
        except Exception as exc:self.voice_status.setText('Crew briefing unavailable: '+type(exc).__name__);return
        self.output.appendPlainText('\n'.join(text for _,text in lines))
        self.stop_speech();self.dialogue_queue=lines;self.dialogue_deadline=time.monotonic()+180;self.dialogue_timer.start();self.dialogue_tick()
    def dialogue_tick(self):
        if time.monotonic()>self.dialogue_deadline or not self.isVisible() or self.worker is not None or self.question.text().strip() or self.wake_armed or self.recorder.stream is not None or self.voice_worker is not None:
            self.stop_speech();return
        if self.speech.state()!=QProcess.ProcessState.NotRunning or (self.neural and self.neural.active):return
        if not self.dialogue_queue:self.dialogue_timer.stop();return
        persona,text=self.dialogue_queue.pop(0);self.speak(text,persona,sequence=True)

    def arm_extended_wake(self):
        if self.wake_armed:return
        self.wake_deadline=time.monotonic()+600; self.arm_wake()
    def arm_wake(self):
        if self.closing:return
        if self.wake_trial is not None or self.wake.state()!=QProcess.ProcessState.NotRunning:return
        if self.wake_armed or self.recorder.stream is not None or self.worker is not None or self.voice_worker is not None:return
        if not self.whisper_path.text().strip():self.voice_status.setText('Select a local Whisper model first.'); return
        if not self.stop_speech():
            self.voice_status.setText('Previous audio process still stopping; wake not armed.');return
        try:
            exe,args=wake_command(); self.wake_payload=wake_request(self.wake_phrase.text()); self.wake_armed=True
            self.wake.start(exe,args); self.voice_status.setText('Wake listener ARMED for up to 60s (Windows default microphone).')
        except Exception as exc:
            self.conversation_deadline=0;self.conversation_timer.stop();self.wake_armed=False;self.voice_status.setText(str(exc))
    def wake_error(self,error):
        if self.wake_trial is not None:
            self.wake_trial=None;self.wake_training_status.setText('Wake test unavailable; trial excluded. '+self.wake_trials.report())
        self.wake_armed=False; self.conversation_deadline=0; self.conversation_timer.stop(); self.voice_status.setText("Wake listener unavailable; microphone off.")
    def send_wake(self):
        self.wake.write(self.wake_payload); self.wake.closeWriteChannel(); self.wake_payload=b''
    def stop_wake(self):
        if self.wake_trial is not None:
            self.wake_trial=None;self.wake_training_status.setText('Wake test cancelled; trial excluded. '+self.wake_trials.report())
        self.wake_deadline=0
        self.wake_armed=False
        if self.wake.state()!=QProcess.ProcessState.NotRunning:
            self.wake.kill(); self.wake.waitForFinished(1500)
        stopped=self.wake.state()==QProcess.ProcessState.NotRunning
        self.voice_status.setText('Wake listener disarmed.' if stopped else 'Wake process still stopping; microphone availability unconfirmed.')
        return stopped
    def wake_finished(self,code,status):
        armed=self.wake_armed; self.wake_armed=False
        raw=bytes(self.wake.readAllStandardOutput()).strip();hit=raw==b'WAKE'
        if self.wake_trial is not None:
            phrase,environment,expected=self.wake_trial;self.wake_trial=None
            if armed and code==0 and status==QProcess.ExitStatus.NormalExit and raw in (b'',b'WAKE'):
                self.wake_trials.record(phrase,environment,expected,hit)
                self.wake_training_status.setText(('Detected. ' if hit else 'No detection. ')+self.wake_trials.report())
            else:self.wake_training_status.setText('Wake test failed; trial excluded. '+self.wake_trials.report())
            self.voice_status.setText('Wake test ended; microphone off. No question submitted.');return
        if armed and code==0 and status==QProcess.ExitStatus.NormalExit and hit and (self.isVisible() or self.background_wake_active()):
            self.begin_recording(); self.wake_capture=self.recorder.stream is not None and time.monotonic()<self.conversation_deadline; self.voice_status.setText('Wake phrase detected. Speak now; recording ends in 8 seconds.') if self.recorder.stream is not None else None
            if self.recorder.stream is not None:
                if self.background_wake_active():self.background_capture=True;self.background_origin='wake'
                self.timer.start(8000)
        elif armed and code==0 and status==QProcess.ExitStatus.NormalExit and time.monotonic()+60<=self.wake_deadline and (self.isVisible() or self.background_wake_active()):
            self.arm_wake()
        elif armed:
            if code or status!=QProcess.ExitStatus.NormalExit:self.conversation_deadline=0;self.conversation_timer.stop()
            self.wake_deadline=0; self.voice_status.setText('Wake listener expired or unavailable; microphone off.')
    def start_wake_trial(self,expected):
        if not self.voice_profile_idle() or self.wake_trial is not None:return
        self.disarm_conversation()
        if not self.stop_speech() or self.wake.state()!=QProcess.ProcessState.NotRunning:
            self.wake_training_status.setText('Previous wake process still stopping.');return
        try:
            phrase=self.wake_phrase.text().strip()
            exe,args=wake_command();self.wake_payload=wake_request(phrase)
            self.wake_trial=(phrase,self.wake_environment.currentText(),expected)
            self.wake_armed=True;self.wake.start(exe,args)
            self.wake_training_status.setText(('Say the configured phrase once after the listener starts.' if expected else 'Do not say the configured phrase; leave typical background audio running.')+' Trial ends on detection or after up to 60 seconds. No conversation starts.')
            self.voice_status.setText('Wake test listener active on Windows default microphone.')
        except Exception as exc:
            self.wake_trial=None;self.wake_armed=False
            self.wake_training_status.setText('Wake trial unavailable: '+type(exc).__name__)

    def cancel_wake_trial(self):
        if self.wake_trial is not None:self.stop_wake()

    def reset_wake_trials(self):
        self.cancel_wake_trial();self.wake_trials.reset()
        self.wake_training_status.setText(self.wake_trials.report())

    def toggle_recording(self):
        if self.recorder.stream is not None:self.finish_recording()
        else:self.begin_recording()
    def add_voice_vocabulary(self):
        if self.worker is not None or self.voice_worker is not None or self.recorder.stream is not None:return
        query,ok=QInputDialog.getText(self,'Local vocabulary','Search a ship, location or equipment name:')
        if not ok:return
        from .voice_vocabulary import candidates
        def choose(result):
            try:names=json.loads(result)
            except ValueError:self.vocabulary_status.setText(result);return
            if not names:self.vocabulary_status.setText('No matching supported names in local knowledge.');return
            name,ok=QInputDialog.getItem(self,'Review vocabulary candidate','Choose a name to include as a recognition hint:',names,0,False)
            if ok and name in names and name.casefold() not in {term.casefold() for term in self.voice_terms}:
                from .voice_vocabulary import hint_text,MAX_TERMS,BASE
                if len(self.voice_terms)>=MAX_TERMS or name not in hint_text([*self.voice_terms,name,*BASE]).split(', '):
                    self.vocabulary_status.setText('Vocabulary limit reached. Clear selected terms to change the set.');return
                self.voice_terms.append(name)
                self.vocabulary_status.setText('Selected terms: '+', '.join(self.voice_terms))
        self.run_job(lambda:json.dumps(candidates(self.kb,query)),choose)

    def clear_voice_vocabulary(self):
        self.voice_terms.clear();self.voice_hints.setChecked(False)
        self.vocabulary_status.setText('Additional terms cleared; hints disabled.')

    def voice_profile_idle(self):
        return not self.closing and self.worker is None and self.voice_worker is None and self.recorder.stream is None

    def add_voice_correction(self):
        if not self.voice_profile_idle():return
        source,ok=QInputDialog.getText(self,'Recognized phrase','Enter the incorrectly recognized phrase:')
        if not ok:return
        replacement,ok=QInputDialog.getText(self,'Replacement phrase','Enter the intended Star Citizen phrase:')
        if not ok:return
        self.approve_voice_rule(source.strip(),replacement.strip())

    def approve_voice_rule(self,source,replacement,token=None):
        token=self.transcript_gate.generation if token is None else token
        if not self.transcript_gate.current(token):return
        from .voice_profiles import validate
        try:_,rules=validate(self.voice_terms,[*self.voice_rules,(source.strip(),replacement.strip())])
        except ValueError as exc:self.voice_profile_status.setText(str(exc));return
        if QMessageBox.question(self,'Approve correction?',source.strip()+' → '+replacement.strip()+'\\nApply only as a reviewable suggestion?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        if not self.transcript_gate.current(token):return
        self.voice_rules=list(rules)
        self.voice_profile_status.setText(f'Unsaved session profile: {len(self.voice_rules)} correction rules.')

    def review_training_candidate(self):
        if not self.voice_profile_idle():return
        if not self.training_candidates:
            self.voice_profile_status.setText('No eligible correction candidate from the latest training trial.');return
        source,replacement=self.training_candidates[0]
        self.approve_voice_rule(source,replacement)
        self.training_candidates=()

    def remove_voice_correction(self):
        if not self.voice_profile_idle() or not self.voice_rules:return
        choices=[f'{a} → {b}' for a,b in self.voice_rules]
        choice,ok=QInputDialog.getItem(self,'Remove correction','Choose a correction to remove from the session:',choices,0,False)
        if ok and choice in choices:
            self.voice_rules.pop(choices.index(choice))
            self.voice_profile_status.setText(f'Unsaved session profile: {len(self.voice_rules)} correction rules.')

    def save_voice_profile(self):
        if not self.voice_profile_idle():return
        from .voice_profiles import names,name_key,save
        name,ok=QInputDialog.getText(self,'Save local voice profile','Profile name (vocabulary and correction text only):')
        if not ok:return
        name=name.strip()
        try:
            key=name_key(name)
            existing=any(name_key(n)==key for n in names(self.kb))
            if existing and QMessageBox.question(self,'Replace profile?','Replace this saved voice profile?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
            save(self.kb,name,self.voice_terms,self.voice_rules)
            self.voice_profile_status.setText('Saved local voice profile: '+name)
        except (ValueError,OSError) as exc:self.voice_profile_status.setText(str(exc))
        except Exception as exc:self.voice_profile_status.setText('Profile save failed: '+type(exc).__name__)

    def load_voice_profile(self):
        if not self.voice_profile_idle():return
        from .voice_profiles import names,load
        try:
            choices=names(self.kb)
            if not choices:self.voice_profile_status.setText('No saved voice profiles.');return
            name,ok=QInputDialog.getItem(self,'Load voice profile','Replace current session vocabulary and corrections:',list(choices),0,False)
            if not ok or name not in choices:return
            terms,rules=load(self.kb,name)
            self.voice_terms=list(terms);self.voice_rules=list(rules)
            self.voice_hints.setChecked(False);self.voice_corrections.setChecked(False)
            self.vocabulary_status.setText('Selected terms: '+(', '.join(terms) or 'none'))
            self.voice_profile_status.setText(f'Loaded {name}: {len(rules)} correction rules. Assistance remains off until enabled.')
        except Exception as exc:self.voice_profile_status.setText('Profile load failed: '+type(exc).__name__)

    def delete_voice_profile(self):
        if not self.voice_profile_idle():return
        from .voice_profiles import names,delete
        try:
            choices=names(self.kb)
            if not choices:self.voice_profile_status.setText('No saved voice profiles.');return
            name,ok=QInputDialog.getItem(self,'Delete saved voice profile','Choose profile to delete:',list(choices),0,False)
            if not ok or name not in choices:return
            if QMessageBox.question(self,'Delete profile?','Delete this stored profile? Existing backups are unaffected.',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
            delete(self.kb,name)
            self.clear_voice_vocabulary();self.voice_rules.clear();self.voice_corrections.setChecked(False)
            self.voice_profile_status.setText('Profile deleted; session assistance cleared.')
        except Exception as exc:self.voice_profile_status.setText('Profile deletion failed: '+type(exc).__name__)

    def clear_noise_calibration(self):
        if self.noise_capture:
            self.disarm_conversation()
        self.noise_reference=None;self.noise_device=None
        self.voice_adaptive.setChecked(False)
        self.noise_status.setText('Ambient baseline cleared.')

    def start_noise_calibration(self):
        if not self.voice_profile_idle():return
        self.disarm_conversation()
        if not self.stop_speech() or self.wake.state()!=QProcess.ProcessState.NotRunning:
            self.noise_status.setText('Previous audio process still stopping; calibration not started.');return
        try:
            device=self.mic.currentData()
            self.recorder.start(device)
            self.recording_device=device;self.noise_capture=True
            self.timer.start(5000)
            self.noise_status.setText('Measuring ambient input for 5 seconds. Remain silent.')
            self.voice_status.setText('RECORDING ambient calibration — microphone active.')
        except Exception as exc:self.noise_status.setText('Calibration unavailable: '+type(exc).__name__)

    def start_voice_training(self):
        if self.recorder.stream is not None or self.worker is not None or self.voice_worker is not None:
            self.training_result.setPlainText('Finish the active operation first.');return
        if not self.whisper_path.text().strip():
            self.training_result.setPlainText('Select a complete local Whisper model in Settings first.');return
        self.disarm_conversation()
        self.begin_recording()
        if self.recorder.stream is not None:
            self.training_candidates=()
            self.training_reference=self.training_phrase.currentText()
            self.training_result.setPlainText('Recording training phrase; stop to score (30 seconds maximum).')
        else:self.training_result.setPlainText(self.voice_status.text())

    def finish_voice_training(self):
        if self.training_reference is not None:self.finish_recording()

    def cancel_voice_training(self):
        if self.training_reference is not None or self.noise_capture:
            self.disarm_conversation()
            self.training_result.setPlainText('Training recording discarded.')

    def begin_recording(self):
        if self.closing:return
        if self.recorder.stream is not None or self.worker is not None or self.voice_worker is not None:return
        if not self.whisper_path.text().strip():
            self.voice_status.setText('Select a local Whisper model folder in Settings first.'); return
        self.wake_capture=False;self.background_capture=False;self.background_origin=None;self.followup_capture_question=None
        if not self.stop_wake() or not self.stop_speech():
            self.voice_status.setText('Previous audio process still stopping; recording not started.');return
        self.transcript_gate.cancel()
        try:
            device=self.mic.currentData();self.recorder.start(device);self.recording_device=device;self.timer.start(MAX_SECONDS*1000)
            self.voice_status.setText('RECORDING — release button or Ctrl+Enter to stop (30s maximum).')
        except Exception as exc:self.voice_status.setText('Microphone unavailable: '+type(exc).__name__)
    def finish_recording(self):
        self.hold_timer.stop()
        if self.recorder.stream is None:return
        self.timer.stop()
        reference=self.training_reference;self.training_reference=None
        noise=self.noise_capture;self.noise_capture=False
        try: pcm=self.recorder.stop()
        except Exception as exc:
            self.voice_status.setText('Recording failed: '+type(exc).__name__)
            if reference is not None:self.training_result.setPlainText(self.voice_status.text())
            if noise:self.noise_status.setText(self.voice_status.text())
            return
        if noise:
            from .voice_training import noise_baseline,calibration_report
            try:
                self.noise_reference=noise_baseline(pcm);self.noise_device=self.recording_device
                self.noise_status.setText(calibration_report(self.noise_reference))
            except ValueError as exc:self.noise_status.setText(str(exc))
            self.voice_status.setText('Ambient calibration ended. Microphone off.');return
        self.voice_status.setText('Transcribing locally…'); path=self.whisper_path.text().strip()
        threads=1 if preferences(self.kb).get('workload')=='gameplay' else 2
        self.transcription_generation=self.transcript_gate.generation
        from .voice_vocabulary import BASE
        terms=tuple(self.voice_terms)+BASE if self.voice_hints.isChecked() else ()
        self.transcription_hints=bool(terms)
        self.transcription_rules=tuple(self.voice_rules) if self.voice_corrections.isChecked() else ()
        self.transcription_learning=self.voice_learning.isChecked() and not self.private_conversation.isChecked() and preferences(self.kb).get('private')!='on'
        baseline=self.noise_reference if self.recording_device==self.noise_device else None
        self.transcription_adaptive=self.voice_adaptive.isChecked()
        adaptive=self.transcription_adaptive
        if reference is not None:
            from .voice_training import evaluate_trial
            self.training_result.setPlainText('Scoring locally…')
            self.voice_worker=Worker(lambda:json.dumps(evaluate_trial(self.transcriber,pcm,path,reference,cpu_threads=threads,vocabulary=terms,baseline=baseline,adaptive=adaptive),ensure_ascii=False))
            self.voice_worker.done.connect(self.show_training_result)
        else:
            def work():
                if adaptive and pcm:
                    from .voice_sensitivity import prepare
                    adjusted,_,_=prepare(pcm,baseline)
                else:adjusted=pcm
                return self.transcriber.transcribe_review(adjusted,path,cpu_threads=threads,vocabulary=terms)
            self.voice_worker=Worker(work)
            self.voice_worker.done.connect(self.transcript)
        self.voice_worker.finished.connect(self.release_voice_worker); self.voice_worker.start()

    def show_training_result(self,text):
        if self.transcript_gate.current(self.transcription_generation) and self.isVisible():
            self.training_candidates=()
            try:
                from .voice_profiles import validate
                trial=json.loads(text)
                if not isinstance(trial,dict) or set(trial)!={'report','candidates'} or not isinstance(trial['report'],str) or len(trial['report'])>10000 or not isinstance(trial['candidates'],list) or len(trial['candidates'])>1:raise ValueError('Invalid training result.')
                _,self.training_candidates=validate((),trial['candidates'])
                report=trial['report']
                if self.training_candidates:report+='\nCorrection candidate available: use Review latest training correction candidate.'
                self.training_result.setPlainText(report)
                self.voice_status.setText('Voice training trial finished. No question submitted.')
            except (ValueError,TypeError):
                self.training_result.setPlainText('Training trial failed or returned an invalid result.')
                self.voice_status.setText('Training trial ended. No question submitted.')
    def release_voice_worker(self):
        worker=self.voice_worker; self.voice_worker=None
        token=self.transcription_generation
        current=self.transcript_gate.current(token);self.transcription_generation=None
        if not current:self.pending_voice=None;self.background_pending=None;self.followup_capture_question=None
        if worker:worker.operation=None; worker.deleteLater()
        if self.background_pending is not None:
            text,origin=self.background_pending;self.background_pending=None
            if current and self.background_authorized(origin) and not self.closing:
                self.submit_background_voice(text,origin=origin)
            return
        if self.pending_voice is not None:
            text=self.pending_voice;self.pending_voice=None
            from .voice_review import auto_allowed
            if auto_allowed(text,self.question.text(),armed=self.conversation_deadline>time.monotonic(),visible=self.isVisible(),busy=self.worker is not None):
                self.question.setText(text);self.ask()
            elif self.isVisible():self.review_voice_text(text,token=token)
    def transcript(self,text):
        token=self.transcription_generation
        if not self.transcript_gate.current(token):return
        auto=self.wake_capture and self.conversation_deadline>time.monotonic() and not self.transcription_hints and not self.transcription_rules and not self.transcription_learning and not self.transcription_adaptive;self.wake_capture=False
        if text.startswith('Operation failed:'):self.disarm_conversation();self.voice_status.setText(text); return
        from .voice_review import auto_allowed,decode_review
        try:text,warnings=decode_review(text)
        except (ValueError,TypeError):
            self.disarm_conversation();self.voice_status.setText('Invalid recognition result; please retry.');return
        if not text:
            self.background_capture=False;self.background_origin=None;self.followup_capture_question=None
            self.voice_status.setText('No speech detected.'); return
        auto=auto and not warnings
        background=self.background_capture;origin=self.background_origin;self.background_capture=False;self.background_origin=None
        if background:
            from .game_input_policy import background_allowed
            assisted=self.transcription_hints or self.transcription_rules or self.transcription_learning or self.transcription_adaptive
            from .voice_followup import question_allowed
            allowed=question_allowed(text,warnings,assisted=assisted) if origin=='followup' else background_allowed(text,warnings,assisted=assisted)
            if self.background_authorized(origin) and allowed:
                self.background_pending=(text.strip(),origin);self.voice_status.setText('Background voice recognized; submitting after transcription.')
            else:
                self.followup_capture_question=None
                self.voice_status.setText('Background voice discarded: uncertain, assisted or unsupported recognition.')
            return
        if not self.isVisible():return
        if auto_allowed(text,self.question.text(),armed=auto,visible=True,busy=self.worker is not None):
            self.pending_voice=text;self.voice_status.setText('Hands-free question recognized; submitting locally.');return
        original=text
        if self.transcription_rules:
            from .voice_profiles import corrected
            suggested=corrected(text,self.transcription_rules)
            if suggested!=text:
                edited,ok=QInputDialog.getMultiLineText(self,'Review correction suggestion','Original: '+text+'\\nReview or edit the suggested transcription. Cancel to discard.',suggested)
                if not ok or not self.transcript_gate.current(token) or not self.isVisible():return
                text=edited
        if self.transcription_learning and self.voice_learning.isChecked() and not self.private_conversation.isChecked() and preferences(self.kb).get('private')!='on':
            edited,ok=QInputDialog.getMultiLineText(self,'Review voice transcript for learning','Correct only recognition errors. Approved suggestions are session-only until you explicitly save a voice profile.',text)
            if not ok or not self.transcript_gate.current(token) or not self.isVisible():return
            if not isinstance(edited,str) or len(edited)>4000:return
            from .voice_learning import propose
            for source,replacement in propose(original,edited):
                self.approve_voice_rule(source,replacement,token=token)
            if not self.transcript_gate.current(token) or not self.isVisible():return
            text=edited
        reviewed=self.review_voice_text(text,token=token)
        if reviewed and warnings:self.voice_status.setText('Recognition uncertain: '+', '.join(warnings)+'. Review before sending.')

    def practice_voice_command(self):
        from .game_input_policy import preview
        keys={phrase:field.text() for phrase,field in self.voice_command_keys.items()}
        self.command_practice_result.setText(preview(self.command_practice.text(),keys) or 'No exact command matched. No input sent.')
        self.command_practice_result.fit_height()
    def background_authorized(self,origin):
        if origin=='hotkey':return self.tray_voice.isChecked() and self.hotkey_enabled.isChecked()
        if origin=='wake':return self.background_wake_active()
        if origin=='followup':return self.followup_voice.isChecked() and self.background_wake_active()
        return False
    def submit_background_voice(self,text,*,origin=None):
        from .game_input_policy import preview, background_allowed
        from .voice_followup import question_allowed,reference
        previous=self.followup_capture_question;self.followup_capture_question=None
        if origin=='followup' and not question_allowed(text):return
        if self.closing or not self.background_authorized(origin) or self.worker is not None or self.question.text().strip() or not background_allowed(text,(),assisted=False):return
        keys={phrase:field.text() for phrase,field in self.voice_command_keys.items()}
        from .manual_awareness import voice_response
        result=voice_response(self.manual_awareness,text,time.monotonic()) if origin!='followup' else None
        if result is None and origin!='followup':result=preview(text,keys)
        if result is not None:
            self.output.appendPlainText('Voice command: '+text+'\n'+result)
            self.speak(result);return
        # No slash command or game control adapter is exposed to this path.
        model=self.model.text().strip();context=self.current_context()
        monitor=self.resource_monitor if self.resource_monitor_enabled.isChecked() else None
        private=self.private_conversation.isChecked()
        def work():
            profile=preferences(self.kb)
            anchor=reference(self.kb,previous[0],text) if origin=='followup' and previous and 0<=time.monotonic()-previous[1]<=60 and not private and profile.get('private')!='on' else None
            return answer(text,self.kb,Ollama(model,profile.get('performance','light')),context,resource_monitor=monitor,voice_followup=origin=='followup',voice_reference=anchor)
        generation=self.followup_generation
        def reply(value):
            from .voice_review import reply_for_speech
            self.output.appendPlainText(value)
            if generation!=self.followup_generation or not self.background_authorized(origin):return
            # Only successful wake-origin playback earns one follow-up.
            self.speak(reply_for_speech(value,self.verbosity_fields['speech_verbosity'].currentText()),followup=(origin=='wake' and self.followup_voice.isChecked() and self.background_wake_active()),followup_question=text if not self.private_conversation.isChecked() else None)
        if self.run_job(work,reply):self.output.appendPlainText('Background question: '+text)
    def review_voice_text(self,text,*,token=None):
        token=self.transcript_gate.generation if token is None else token
        if not self.transcript_gate.current(token) or not self.isVisible():return False
        if self.question.text().strip():
            text,ok=QInputDialog.getMultiLineText(self,'Review transcription','An existing question is preserved unless you explicitly replace it. Cancel to keep the original.',text)
            if not ok:self.voice_status.setText('Original question retained.');return False
        if not self.transcript_gate.current(token) or not self.isVisible() or not isinstance(text,str) or len(text)>4000:return False
        self.question.setText(text); self.tabs.setCurrentIndex(0); self.question.setFocus(); self.voice_status.setText('Review transcription and press Ask to send.')
        return True
    def speak(self,text,persona=None,sequence=False,followup=False,followup_question=None):
        if self.closing:return
        if self.wake_armed or self.wake.state()!=QProcess.ProcessState.NotRunning or self.recorder.stream is not None or (self.voice_worker and self.voice_worker.isRunning()):return
        if not self.stop_speech(preserve_queue=sequence):return
        self.followup_question=followup_question if followup else None
        try:
            if self.neural_enabled.isChecked():
                from .neural_qt import NeuralPlayback
                if self.neural is None:
                    self.neural=NeuralPlayback(self); self.neural.status.connect(self.voice_status.setText);self.neural.completed.connect(self.neural_speech_finished)
                voices={'piper_model':self.piper_model.text(),**{'piper_'+name:field.text() for name,field in self.piper_personas.items()}}
                if followup and text.strip() and self.volume.value()>0:self.followup_playback=('neural',self.followup_generation)
                self.neural.start(self.piper_executable.text(),model_for_persona(voices,persona or self.persona.currentText()),text,self.volume.value(),self.rate.value(),self.audio_output.currentData()); return
            program,args=speech_command(); self.speech_payload=speech_request(text,self.voice.text(),self.rate.value(),self.volume.value())
            if followup and text.strip() and self.volume.value()>0:self.followup_playback=('system',self.followup_generation)
            self.speech.start(program,args)
        except Exception as exc:
            self.followup_playback=None;self.followup_question=None;self.voice_status.setText(str(exc))
    def send_speech(self):
        self.speech.write(self.speech_payload); self.speech.closeWriteChannel(); self.speech_payload=b''
    def complete_followup_playback(self,engine,success):
        pending=self.followup_playback
        if pending is None or pending[0]!=engine:return
        self.followup_playback=None
        if success and pending[1]==self.followup_generation and not self.closing and self.background_authorized('followup'):
            self.followup_pending=True;self.followup_expires=time.monotonic()+15
        else:self.followup_question=None
    def speech_error(self,*_):
        self.complete_followup_playback('system',False)
        self.voice_status.setText('Speech engine failed.')
    def speech_finished(self,code,status):
        success=code==0 and status==QProcess.ExitStatus.NormalExit
        self.complete_followup_playback('system',success)
        if not success:self.voice_status.setText('Speech failed; verify installed voice and audio device.')
    def neural_speech_finished(self,success):
        self.complete_followup_playback('neural',success)
    def interrupt_voice_reply(self):
        self.followup_pending=False;self.followup_expires=0;self.followup_generation+=1
        self.stop_speech()
    def stop_speech(self,preserve_queue=False):
        self.followup_playback=None;self.followup_pending=False;self.followup_expires=0;self.followup_question=None
        if not preserve_queue:self.dialogue_queue.clear();self.dialogue_timer.stop()
        if self.neural: self.neural.stop()
        if self.speech.state()!=QProcess.ProcessState.NotRunning:
            self.speech.kill(); self.speech.waitForFinished(1500)
        return self.speech.state()==QProcess.ProcessState.NotRunning and (self.neural is None or self.neural.process.state()==QProcess.ProcessState.NotRunning)
    def toggle_overlay(self):
        self.voice_status.setText('Overlay removed from standalone companion.')

    def hide_to_tray(self):
        if self.tray is not None and self.background_wake_active():
            self.hide();return
        self.disarm_conversation()
        if self.wake_armed:self.stop_wake()
        if self.recorder.stream is not None:
            self.timer.stop()
            try:self.recorder.stop()
            except Exception:pass
            self.voice_status.setText("Recording discarded; microphone off.")
        if self.tray is not None:self.hide()
    def export_diagnostics(self):
        path,_=QFileDialog.getSaveFileName(self,'Save diagnostic report','SC-CoPilot-diagnostics.json','JSON (*.json)')
        if not path:return
        from .release import export_diagnostics
        self.run_job(lambda:export_diagnostics(self.kb,path),self.diagnostics.setPlainText)
    def export_manifest(self):
        path,_=QFileDialog.getSaveFileName(self,"Export category fingerprints","SC-category-fingerprints.json","JSON (*.json)")
        if path:
            def work():
                from pathlib import Path
                Path(path).write_text(json.dumps(manifest(self.kb),indent=2),encoding="utf-8")
                return "Category fingerprints exported."
            self.run_job(work,self.diagnostics.setPlainText)
    def preview_delta(self):
        from .delta import preview_delta
        path,_=QFileDialog.getOpenFileName(self,"Review trusted category delta","","JSON (*.json)")
        if not path:return
        digest,ok=QInputDialog.getText(self,"Verify delta","SHA-256 from a trusted source:")
        if ok:self.run_job(lambda:preview_delta(self.kb,path,digest.strip()),self.diagnostics.setPlainText)
    def queue_delta(self):
        import re
        if self.pending_delta is not None:
            self.diagnostics.setPlainText('One delta already queued. Cancel it first.');return
        path,_=QFileDialog.getOpenFileName(self,'Select reviewed category delta','','JSON (*.json)')
        if not path:return
        digest,ok=QInputDialog.getText(self,'Trusted checksum','SHA-256 from a trusted source:')
        if not ok:return
        digest=digest.strip()
        if not re.fullmatch(r'[a-fA-F0-9]{64}',digest):self.diagnostics.setPlainText('Trusted SHA-256 required.');return
        if QMessageBox.question(self,'Queue approved update?','Apply this exact reviewed file automatically once the visible application is idle, with no game monitor, voice or crew session active. Checksum and baseline are reverified. Queue is session-only; cancel before application if needed.')!=QMessageBox.StandardButton.Yes:return
        self.pending_delta=(path,digest);self.delta_timer.start();self.diagnostics.setPlainText('One approved delta queued; no changes yet.')
    def cancel_delta(self):
        self.delta_timer.stop();self.pending_delta=None;self.diagnostics.setPlainText('Queued delta cancelled. Already running operations are not interrupted.')
    def idle_for_maintenance(self):
        return not (self.closing or not self.isVisible() or self.worker is not None or self.resource_worker is not None or self.watcher or self.live_worker is not None or self.reminder_worker is not None or self.wake_armed or self.conversation_deadline>time.monotonic() or self.recorder.stream is not None or self.voice_worker is not None or self.question.text().strip() or self.speech.state()!=QProcess.ProcessState.NotRunning or (self.neural and self.neural.active) or self.dialogue_queue)
    def apply_queued_delta(self):
        if self.pending_delta is None or not self.idle_for_maintenance():return
        path,digest=self.pending_delta
        if self.run_job(lambda:f'Queued delta applied: {apply_delta(self.kb,path,digest)} replacement records.',self.diagnostics.setPlainText):
            self.delta_timer.stop();self.pending_delta=None
    def schedule_acquisition(self,*,recurring=False,automatic_apply=False):
        from .scheduled_refresh import validate_batch,ARCHIVES,AUTO
        if self.pending_acquisition is not None:
            self.diagnostics.setPlainText('One acquisition already scheduled. Cancel it first.');return
        category,ok=QInputDialog.getText(self,'Schedule reviewed acquisition','Comma-separated targets (1–8): ships, locations, missions, items_TYPE, commodities_index, lifeforms, galactapedia_index, comm_links_index:',text='ships,locations,missions' if automatic_apply else 'lifeforms')
        if not ok:return
        category=category.strip();version=''
        if not all(name.strip() in ARCHIVES for name in category.split(',')):
            mode,ok=QInputDialog.getItem(self,'Patch selection','Version policy:', ['Automatic Wiki provider default','Fixed exact version'],0,False)
            if not ok:return
            if mode=='Automatic Wiki provider default':version=AUTO
            else:
                version,ok=QInputDialog.getText(self,'Schedule reviewed acquisition','Exact Wiki game-version code:')
                if not ok:return
        try:
            if automatic_apply:
                from .automatic_refresh import scope
                targets=scope(category,version)
            else:targets=validate_batch(category,version)
            category=','.join(name for name,_ in targets);version=version.strip()
        except ValueError as exc:self.diagnostics.setPlainText(str(exc));return
        minutes,ok=QInputDialog.getInt(self,'Schedule reviewed acquisition','Interval (minutes), first acquisition after one interval:' if recurring else 'Delay before idle acquisition (minutes):',1440 if recurring else 60,60 if recurring else 1,10080)
        if not ok:return
        path=None
        if not automatic_apply:
            path,_=QFileDialog.getSaveFileName(self,'New reviewed proposal filename','scheduled-delta.json','JSON (*.json)')
            if not path:return
            from pathlib import Path
            if Path(path).exists():self.diagnostics.setPlainText('Choose a new proposal filename.');return
        cadence=f'Every {minutes} minutes' if recurring else f'Once, after {minutes} minutes'
        scope='automatic provider default; not necessarily your game build' if version==AUTO else version or 'archive'
        action='Apply additive patch and lifeform updates automatically after validation, retaining rollback history. Other archive and commodity index replacements require review.' if automatic_apply else 'Export a proposal without applying it. Move or remove existing proposal files after review to allow the next download.'
        if QMessageBox.question(self,'Authorize scheduled updates?',f'{cadence} and when idle, contact Wiki for {category} [{scope}]. {action} Cancel before start; schedule ends on exit.',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        self.acquisition_repeat=minutes if recurring else 0
        self.pending_acquisition=(category,version,path,time.monotonic()+minutes*60)
        self.acquisition_timer.start();self.diagnostics.setPlainText('Acquisition scheduled for this session; no data downloaded or changed yet.')
    def cancel_acquisition(self):
        self.acquisition_timer.stop();self.pending_acquisition=None;self.acquisition_repeat=0
        self.diagnostics.setPlainText('Scheduled acquisition cancelled. Already running operations are not interrupted.')
    def acquire_when_idle(self):
        if self.pending_acquisition is None:return
        category,version,path,due=self.pending_acquisition
        if time.monotonic()<due or not self.idle_for_maintenance() or self.pending_delta is not None:return
        from pathlib import Path
        if path is not None and self.acquisition_repeat and Path(path).exists():
            self.diagnostics.setPlainText('Recurring acquisition waiting: move or remove the existing proposal after review. No download started.')
            return
        if path is None:
            from .automatic_refresh import run
            operation=lambda:run(self.kb,category,version)
        else:
            from .scheduled_refresh import export_batch
            operation=lambda:export_batch(self.kb,category,version,path)
        from .refresh_coordination import coordinated
        if self.run_job(lambda:coordinated(self.kb,operation),self.diagnostics.setPlainText):
            if self.acquisition_repeat:
                self.pending_acquisition=(category,version,path,time.monotonic()+self.acquisition_repeat*60)
            else:
                self.acquisition_timer.stop();self.pending_acquisition=None
    def schedule_market(self,*,catalog=False):
        from .market_schedule import selection,discover_catalog
        if self.market_schedule is not None:
            self.diagnostics.setPlainText('Cancel existing market schedule before changing it.');return
        try:
            if catalog:names=discover_catalog(self.kb)
            else:
                text,ok=QInputDialog.getText(self,'Schedule UEX refresh','Comma-separated commodity names (1–8):',text='Gold, Agricium, Laranite')
                if not ok:return
                names=selection(text)
        except ValueError as exc:self.diagnostics.setPlainText(str(exc));return
        minutes,ok=QInputDialog.getInt(self,'Schedule UEX refresh','Interval (minutes):',30,15,60)
        if not ok:return
        description=f'{len(names)} locally discovered commodity names, rotating up to 8 per cycle' if catalog else ', '.join(names)
        if QMessageBox.question(self,'Authorize recurring market requests?',f'Request community prices for {description} every {minutes} minutes while idle. Store local reports for offline estimates, not verified live prices. Catalog selection is fixed for this session; some quotes may expire before their next turn. Schedule ends on exit. Continue?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        self.market_cursor=0;self.market_schedule=(names if catalog else ','.join(names),minutes,time.monotonic());self.market_timer.start()
        self.diagnostics.setPlainText('Market refresh scheduled for this session; first request when idle.')
    def cancel_market(self):
        self.market_timer.stop();self.market_schedule=None;self.market_cursor=0
        self.diagnostics.setPlainText('Scheduled market refresh cancelled. Running requests are not interrupted.')
    def refresh_market_when_idle(self):
        if self.market_schedule is None:return
        names,minutes,due=self.market_schedule
        if time.monotonic()<due or not self.idle_for_maintenance() or self.pending_delta is not None:return
        from .market_schedule import refresh,rotate
        batch,next_cursor=rotate(names,self.market_cursor) if isinstance(names,tuple) else (names,0)
        from .refresh_coordination import coordinated
        if self.run_job(lambda:coordinated(self.kb,lambda:refresh(self.kb,batch)),self.diagnostics.setPlainText):
            self.market_cursor=next_cursor;self.market_schedule=(names,minutes,time.monotonic()+minutes*60)
    def configure_trade_alerts(self):
        from .trade_alerts import validate
        from .operations import number
        fields=[]
        for prompt,default in [('Exact game patch',''),('Cargo capacity (SCU)','100'),('Budget (aUEC)','100000'),('Transaction expenses (aUEC)','500'),('Maximum source observation age (minutes)','60'),('Minimum estimated profit (aUEC)','10000')]:
            value,ok=QInputDialog.getText(self,'Local trade opportunity alerts',prompt,text=default)
            if not ok:return
            fields.append(value.strip())
        try:config=validate(fields[0],*[number(v,0,1e12) for v in fields[1:]])
        except ValueError as exc:self.diagnostics.setPlainText(str(exc));return
        if QMessageBox.question(self,'Enable local trade alerts?','Evaluate cached community reports every five minutes while idle. Show at most three new estimates per scan; repeat routes suppressed for 30 minutes. No internet requests, game actions or guaranteed profit. Session only.',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        self.trade_alert_session+=1;self.trade_alert_seen={};self.trade_alert_config=config;self.trade_alert_due=time.monotonic()
        self.trade_alert_timer.start();self.diagnostics.setPlainText('Trade alerts enabled for this session. No network access authorized.')
    def stop_trade_alerts(self):
        self.trade_alert_timer.stop();self.trade_alert_session+=1;self.trade_alert_config=None;self.trade_alert_seen={}
        self.diagnostics.setPlainText('Trade opportunity alerts disabled.')
    def scan_trade_alerts(self):
        if self.trade_alert_config is None or time.monotonic()<self.trade_alert_due or not self.idle_for_maintenance() or self.pending_delta is not None:return
        from .trade_alerts import scan
        config=self.trade_alert_config;session=self.trade_alert_session
        if self.run_job(lambda:json.dumps(scan(self.kb,config),ensure_ascii=False),lambda text:self.deliver_trade_alerts(text,session)):
            self.trade_alert_due=time.monotonic()+300
    def deliver_trade_alerts(self,text,session):
        if session!=self.trade_alert_session or self.trade_alert_config is None:return
        from .trade_alerts import admit
        try:rows=json.loads(text)
        except ValueError:
            self.diagnostics.setPlainText('Local trade alert scan failed; no recommendation issued.');return
        if not isinstance(rows,list):return
        messages,self.trade_alert_seen=admit(rows,self.trade_alert_seen,time.monotonic())
        if messages:self.output.appendPlainText('Cached trade opportunities (verify actual prices and routes):\n'+'\n'.join(messages))
    def configure_price_alerts(self):
        from .price_alerts import validate
        from .operations import number
        values=[]
        for prompt,default in [('Exact game patch',''),('Minimum absolute price change (%)','10'),('Maximum source age for both observations (minutes)','120')]:
            value,ok=QInputDialog.getText(self,'Local price change alerts',prompt,text=default)
            if not ok:return
            values.append(value.strip())
        try:config=validate(values[0],number(values[1],.1,1000),number(values[2],1,1440))
        except ValueError as exc:self.diagnostics.setPlainText(str(exc));return
        if QMessageBox.question(self,'Enable price change alerts?','Compare the two latest recent observations per commodity, terminal and side every five minutes while idle. Exclude conflicts; suppress repeat observations. Local history only, no internet or game actions. Session only.',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        self.price_alert_session+=1;self.price_alert_seen=set();self.price_alert_config=config;self.price_alert_due=time.monotonic()
        self.price_alert_timer.start();self.diagnostics.setPlainText('Local price change alerts enabled for this session.')
    def stop_price_alerts(self):
        self.price_alert_timer.stop();self.price_alert_session+=1;self.price_alert_config=None;self.price_alert_seen=set()
        self.diagnostics.setPlainText('Price change alerts disabled.')
    def scan_price_alerts(self):
        if self.price_alert_config is None or time.monotonic()<self.price_alert_due or not self.idle_for_maintenance() or self.pending_delta is not None:return
        from .price_alerts import scan
        config=self.price_alert_config;session=self.price_alert_session
        if self.run_job(lambda:json.dumps(scan(self.kb,config),ensure_ascii=False),lambda text:self.deliver_price_alerts(text,session)):
            self.price_alert_due=time.monotonic()+300
    def deliver_price_alerts(self,text,session):
        if session!=self.price_alert_session or self.price_alert_config is None:return
        from .price_alerts import admit
        try:rows=json.loads(text)
        except ValueError:
            self.diagnostics.setPlainText('Price alert scan failed; no recommendation issued.');return
        if not isinstance(rows,list):return
        messages,self.price_alert_seen=admit(rows,self.price_alert_seen,time.time(),self.price_alert_config[2])
        if messages:self.output.appendPlainText('Historical price changes (not live quotes):\n'+'\n'.join(messages))
    def save_sync_presets(self):
        from .sync_settings import capture,save
        try:
            preset=capture(self.pending_acquisition,self.acquisition_repeat,self.market_schedule)
            if preset['wiki'] is None and preset['market'] is None:
                self.diagnostics.setPlainText('No active recurring schedules to save. Existing preset unchanged.');return
            if QMessageBox.question(self,'Save synchronization settings?','Replace saved presets with the current recurring schedules? Authorization will not persist across restarts.',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
            save(self.sync_settings_path,preset)
            self.diagnostics.setPlainText('Synchronization presets saved locally. Resume and authorize them in a future session.')
        except (ValueError,OSError) as exc:self.diagnostics.setPlainText('Preset save failed: '+str(exc)[:300])
    def resume_sync_presets(self):
        from .sync_settings import load
        from .market_schedule import discover_catalog
        from pathlib import Path
        if self.pending_acquisition is not None or self.market_schedule is not None:
            self.diagnostics.setPlainText('Cancel active acquisition and market schedules before resuming presets.');return
        try:
            preset=load(self.sync_settings_path)
            wiki,market=preset['wiki'],preset['market']
            if wiki and wiki['path'] is not None:
                target=Path(wiki['path'])
                if target.resolve() in (self.kb.path.resolve(),self.sync_settings_path.resolve(),self.settings_path.resolve()) or not target.parent.is_dir():
                    raise ValueError('Invalid or unavailable proposal destination.')
            names=None
            if market:names=discover_catalog(self.kb) if market['catalog'] else ','.join(market['names'])
            descriptions=[]
            if wiki:descriptions.append(f"Wiki: {wiki['targets']} [{wiki['version'] or 'archive'}] every {wiki['minutes']} min; "+('automatic additive application' if wiki['automatic'] else 'review-only proposal: '+wiki['path']))
            if market:descriptions.append(f"UEX: {len(names)} catalog commodities" if market['catalog'] else 'UEX: '+names)
            if market:descriptions.append(f"UEX interval: {market['minutes']} min")
            if not descriptions:self.diagnostics.setPlainText('No saved schedules.');return
            if QMessageBox.question(self,'Authorize saved schedules?', '\n'.join(descriptions)+'\nRun only while idle, until cancelled or this session ends?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
            now=time.monotonic()
            if wiki:
                self.acquisition_repeat=wiki['minutes']
                self.pending_acquisition=(wiki['targets'],wiki['version'],wiki['path'],now+wiki['minutes']*60)
                self.acquisition_timer.start()
            if market:
                self.market_cursor=0
                self.market_schedule=(names,market['minutes'],now)
                self.market_timer.start()
            self.diagnostics.setPlainText('Saved synchronization schedules authorized for this session.')
        except (ValueError,OSError) as exc:self.diagnostics.setPlainText('Preset resume failed: '+str(exc)[:300])
    def forget_sync_presets(self):
        if QMessageBox.question(self,'Forget saved schedules?','Delete saved synchronization presets? Active session schedules are not changed.',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        try:self.sync_settings_path.unlink(missing_ok=True);self.diagnostics.setPlainText('Saved presets removed. Active schedules unchanged.')
        except OSError as exc:self.diagnostics.setPlainText('Preset removal failed: '+type(exc).__name__)
    def verified_delta(self):
        path,_=QFileDialog.getOpenFileName(self,"Select trusted category delta","","JSON (*.json)")
        if not path:return
        digest,ok=QInputDialog.getText(self,"Verify delta","SHA-256 from a trusted source:")
        if not ok:return
        if QMessageBox.question(self,"Apply delta?","Replace only listed categories after baseline verification?")!=QMessageBox.StandardButton.Yes:return
        def work():
            try:return f"Delta applied: {apply_delta(self.kb,path,digest.strip())} replacement records."
            except ValueError as exc:return str(exc)
        self.run_job(work,self.diagnostics.setPlainText)
    def preview_snapshot(self):
        from .snapshot_review import preview
        path,_=QFileDialog.getOpenFileName(self,'Review trusted knowledge snapshot','','Knowledge (*.zip *.json)')
        if not path:return
        digest,ok=QInputDialog.getText(self,'Verify snapshot','Independently trusted SHA-256:')
        if not ok:return
        def work():
            try:return preview(self.kb,path,digest.strip())
            except (ValueError,OSError) as exc:return 'Snapshot preview failed: '+str(exc)[:500]
        self.run_job(work,self.diagnostics.setPlainText)

    def verified_import(self):
        from .snapshot_review import replace
        path,_=QFileDialog.getOpenFileName(self,'Select the reviewed trusted knowledge snapshot','','Knowledge (*.zip *.json)')
        if not path:return
        digest,ok=QInputDialog.getText(self,'Verify snapshot','Same independently trusted SHA-256 used for preview:')
        if not ok:return
        if QMessageBox.question(self,'Replace knowledge?','Replace all current knowledge and category rollback history? A complete private database recovery copy will be created first. Import retains player records; full recovery restores them to backup time. Preview the snapshot first if not already reviewed.',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        if self.full_import_blocked():return
        def work():
            try:return replace(self.kb,path,digest.strip())
            except (ValueError,OSError) as exc:return 'Snapshot import failed: '+str(exc)[:500]
        self.run_job(work,self.diagnostics.setPlainText)

    def check_health(self):
        def work():
            with self.kb.connect() as db: count=db.execute('SELECT count(*) FROM records').fetchone()[0]
            try:
                opener=urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
                with opener.open('http://127.0.0.1:11434/api/tags',timeout=3) as r: ollama=f'HTTP {r.status}'
            except OSError:ollama='Unavailable'
            return f'Knowledge records: {count}\nOllama: {ollama}\nAudio capture dependency: {bool(importlib.util.find_spec("sounddevice"))}\nWhisper dependency: {bool(importlib.util.find_spec("faster_whisper"))}\nPlatform: {sys.platform}\nData: {DATA}\nGame monitor: {self.current_context()}'
        self.run_job(work,self.diagnostics.setPlainText)
    def run_job(self, operation, callback=None):
        if self.closing:return False
        if self.worker is not None or self.recorder.stream is not None or self.voice_worker is not None:
            self.voice_status.setText('Another operation is active; try again when it finishes.'); return False
        self.stop_wake() if self.wake_armed else None
        for b in self.buttons: b.setEnabled(False)
        self.worker=Worker(operation)
        self.foreground_callback=callback or self.output.appendPlainText
        self.worker.done.connect(self.deliver_job)
        self.worker.finished.connect(self.enable)
        self.worker.start()
        return True
    def deliver_job(self,text):
        if not self.closing and self.sender() is self.worker and self.foreground_callback is not None:
            self.foreground_callback(text)
    def enable(self):
        worker=self.worker; self.worker=None;self.foreground_callback=None
        if worker is not None: worker.deleteLater()
        if not self.closing:
            for b in self.buttons: b.setEnabled(True)
    def ask(self):
        if self.worker is not None or self.recorder.stream is not None or self.voice_worker is not None:
            self.voice_status.setText('Another operation is active; your question is retained.');return
        q=self.question.text().strip()
        if not q: return
        from .game_input_policy import preview
        from .manual_awareness import voice_response
        command_preview=voice_response(self.manual_awareness,q,time.monotonic())
        if command_preview is None:command_preview=preview(q,{phrase:field.text() for phrase,field in self.voice_command_keys.items()})
        if command_preview is not None:
            self.question.clear();self.output.appendPlainText('\nYou: '+q);self.show_reply(command_preview);return
        model=self.model.text().strip(); context=self.current_context()
        monitor=self.resource_monitor if self.resource_monitor_enabled.isChecked() else None
        def work():
            profile=preferences(self.kb)
            return answer(q,self.kb,Ollama(model,profile.get('performance','light')),context,resource_monitor=monitor)
        if self.run_job(work,lambda text:self.show_command_reply(q,text)):
            self.question.clear(); self.output.appendPlainText('\nYou: '+q)
    def show_command_reply(self,question,text):
        if question=='/profile-clear' or question.startswith('/profile-set '):
            p=preferences(self.kb)
            key=question[len('/profile-set '):].partition('|')[0].strip()
            cleared=question=='/profile-clear'
            if cleared or key=='private':self.private_conversation.setChecked(p.get('private')=='on')
            if cleared or key in ('gpu_adapter','gpu_bound'):
                self.gpu_adapter.setText(p.get('gpu_adapter',''))
                self.gpu_bound.setChecked(p.get('gpu_bound')=='on')
            for pref,field in self.verbosity_fields.items():
                if cleared or key==pref:field.setCurrentText(p.get(pref,'medium'))
            if cleared or key=='persona':self.persona.setCurrentText(p.get('persona','balanced'))
            if cleared or key=='performance':self.performance.setCurrentText(p.get('performance','light'))
            if cleared or key=='workload':self.workload.setCurrentText(p.get('workload','manual'))
            for pref,field in [('tools',self.model_tools),('memory',self.older_memory),('hybrid',self.hybrid),*self.advanced_preferences.items()]:
                if cleared or key==pref:field.setChecked(p.get(pref)=='on')
            from .model_policy import DEFAULTS
            for pref,field in self.resource_fields.items():
                if cleared or key==pref:field.setValue(int(p.get(pref,DEFAULTS[pref])))
        self.show_reply(text)

    def show_reply(self,text):
        self.output.appendPlainText(text)
        if self.speak_replies.isChecked():
            from .voice_review import reply_for_speech
            self.speak(reply_for_speech(text,self.verbosity_fields['speech_verbosity'].currentText()))
    def import_kb(self):
        # Retire the legacy unverified desktop replacement route; preserve one reviewed path.
        self.tabs.setCurrentIndex(3)
        self.verified_import()

    def integration_policy(self):
        from .game_input_policy import policy
        from .telemetry_provider import capability_report
        self.output.appendPlainText(policy()+'\n'+capability_report())
        self.voice_status.setText('Unapproved game integrations are blocked.')
    def find_log(self):
        self.integration_policy()

    def select_log(self):
        self.integration_policy()

    def start_watch(self,path):
        self.integration_policy()

    def update_log_observation(self,state):
        if not self.closing and self.sender() is self.watcher:
            self.log_observation=state;self.refresh_observation_overlay()
    def update_context(self,state):
        if not self.closing and self.sender() is self.watcher:
            self.context=state; self.status.setText(state[:500])
    def record_event(self,kind,value):
        if not self.closing and self.sender() is self.watcher and self.journal_enabled.isChecked():
            try:journal_event(self.kb,kind,value)
            except Exception as exc:self.output.appendPlainText("Journal write failed: "+type(exc).__name__)
    def toggle_local_reminders(self,enabled):
        if self.closing:return
        self.reminder_session+=1;self.reminder_seen.clear()
        if enabled:self.reminder_timer.start();self.check_local_reminders()
        else:self.reminder_timer.stop()
    def check_local_reminders(self):
        if self.closing:return
        if not self.local_reminders.isChecked() or self.resource_worker is not None or self.worker is not None or self.reminder_worker is not None or self.recorder.stream is not None or self.wake_armed or self.voice_worker is not None:return
        from .completion import local_notices
        session=self.reminder_session
        self.reminder_worker=Worker(lambda:json.dumps(local_notices(self.kb),ensure_ascii=False))
        self.reminder_worker.done.connect(lambda text:self.deliver_local_reminders(text,session))
        self.reminder_worker.finished.connect(self.release_reminder_worker)
        self.reminder_worker.start()
    def release_reminder_worker(self):
        worker=self.reminder_worker;self.reminder_worker=None
        if worker is not None:worker.deleteLater()
    def deliver_local_reminders(self,text,session):
        if self.closing or not self.local_reminders.isChecked() or session!=self.reminder_session:return
        try: notices=json.loads(text)
        except ValueError:return
        if not isinstance(notices,dict):return
        from .notice_policy import fresh_notices,spoken_summary
        fresh,self.reminder_seen,omitted=fresh_notices(notices,self.reminder_seen)
        if fresh:
            self.output.appendPlainText('Local reminders (manual records):\n'+'\n'.join(fresh))
            if omitted:self.output.appendPlainText(f'{omitted} additional reminders omitted; review your records.')
            if self.can_speak_notice():self.speak(spoken_summary(fresh,omitted))
    def can_speak_notice(self):
        return self.notice_speech_gate.admit(time.monotonic(),enabled=self.speak_alerts.isChecked(),visible=self.isVisible() or (self.tray is not None and self.tray_alerts.isChecked()),
                         busy=self.worker is not None,recording=self.recorder.stream is not None,
                         transcribing=self.voice_worker is not None,wake=self.wake_armed,
                         conversation=self.conversation_deadline>time.monotonic(),
                         speech=self.speech.state()!=QProcess.ProcessState.NotRunning or bool(self.neural and self.neural.active),
                         dialogue=bool(self.dialogue_queue),draft=bool(self.question.text().strip()))
    def show_alert(self,message):
        if not self.closing and self.sender() is self.watcher and self.alerts.isChecked():
            self.output.appendPlainText('Notice: '+message)
            if self.can_speak_notice():
                from .fleet_tools import callout
                kind='disconnect' if message.startswith('Log reports disconnect') else 'build' if message.startswith('Observed game build') else None
                self.speak((callout(kind,self.persona.currentText())+' ' if kind else '')+message)
    def stop_watch(self):
        if self.watcher:
            self.watcher.requestInterruption()
            if not self.watcher.wait(6500):
                self.output.appendPlainText('Monitor is still stopping; try again.'); return False
            self.watcher.deleteLater();self.watcher=None
        self.log_observation=None;self.context='Monitoring disabled.'; self.status.setText(self.context); self.refresh_observation_overlay()
        return True
    def clear(self):
        if self.live_worker is not None:
            self.voice_status.setText('Stop telemetry monitoring before clearing memory.');return
        if self.worker is not None or self.voice_worker is not None or self.recorder.stream is not None or self.reminder_worker is not None:
            self.voice_status.setText('Finish active operations before clearing memory.');return
        if QMessageBox.question(self,"Clear memory?","Delete local conversations, player preferences, saved gameplay context presets, operational lessons, in-memory monitoring debrief and voice training results, wake test statistics, ambient baseline, selected vocabulary and saved voice profiles? Hangar, inventory and separately recorded telemetry history are retained. Existing backups are unaffected.") != QMessageBox.StandardButton.Yes:return
        if self.live_worker is not None or self.worker is not None or self.voice_worker is not None or self.recorder.stream is not None or self.reminder_worker is not None:
            self.voice_status.setText('Operation started during confirmation; memory unchanged.');return
        from .memory_state import clear_personal
        try:clear_personal(self.kb)
        except Exception as exc:
            self.voice_status.setText('Memory clear failed; database changes rolled back: '+type(exc).__name__);return
        self.output.clear(); self.persona.setCurrentText("balanced"); self.performance.setCurrentText("light"); self.model_tools.setChecked(False); self.older_memory.setChecked(False)
        for field in self.verbosity_fields.values():field.setCurrentText('medium')
        for field in self.advanced_preferences.values():field.setChecked(False)
        self.private_conversation.setChecked(preferences(self.kb).get('private')=='on')
        from .model_policy import DEFAULTS as policy_defaults
        self.workload.setCurrentText('manual');self.gpu_adapter.clear();self.hybrid.setChecked(False);self.gpu_bound.setChecked(False)
        for key,field in self.resource_fields.items():field.setValue(int(policy_defaults[key]))
        self.reminder_session+=1;self.reminder_seen.clear()
        self.transition_tracker.reset();self.transition_history.clear();self.live_state.clear_gameplay_events();self.live_state.clear_debrief()
        self.clear_voice_vocabulary();self.training_result.clear();self.voice_rules.clear();self.transcription_rules=()
        self.voice_corrections.setChecked(False);self.voice_learning.setChecked(False);self.transcription_learning=False;self.training_candidates=()
        self.voice_profile_status.setText('Voice profiles and session rules cleared.')
        self.clear_noise_calibration();self.reset_wake_trials()
        self.disarm_conversation();self.stop_speech()
    def closeEvent(self,event):
        if not self.closing:
            self.closing=True
            self.setEnabled(False)
            for timer in (self.transition_timer,self.resource_timer,self.integrity_timer,self.delta_timer,
                          self.acquisition_timer,self.knowledge_sync_timer,self.release_timer,self.market_timer,self.trade_alert_timer,self.price_alert_timer,
                          self.reminder_timer,self.patch_timer,self.live_timer):
                timer.stop()
            self.pending_delta=None;self.pending_acquisition=None;self.acquisition_repeat=0
            self.market_schedule=None;self.market_cursor=0
            self.trade_alert_session+=1;self.trade_alert_config=None;self.trade_alert_seen={}
            self.price_alert_session+=1;self.price_alert_config=None;self.price_alert_seen=set()
            self.resource_epoch+=1;self.reminder_session+=1
            if self.live_stop is not None:self.live_stop.set()
            if self.watcher is not None:self.watcher.requestInterruption()
            try:self.global_voice.disable()
            except OSError:pass
            self.disarm_conversation();self.stop_speech()
            self.output.appendPlainText('Closing: no new operations admitted. Waiting for active workers to finish safely.')
        if self.live_worker is not None and not self.live_worker.isRunning():self.stop_live_telemetry()
        if self.watcher is not None and not self.watcher.isRunning():self.stop_watch()
        busy=any(w is not None for w in (self.worker,self.voice_worker,self.reminder_worker,
                                         self.resource_worker,self.live_worker,self.watcher))
        audio_busy=self.wake.state()!=QProcess.ProcessState.NotRunning or self.speech.state()!=QProcess.ProcessState.NotRunning or (self.neural is not None and self.neural.process.state()!=QProcess.ProcessState.NotRunning)
        if busy or audio_busy:
            self.voice_status.setText('Closing safely; waiting for active operations.')
            self.shutdown_timer.start(250);event.ignore();return
        self.shutdown_timer.stop()
        if self.tray:self.tray.hide()
        event.accept()

def main():
    app=QApplication(sys.argv); window=Window(); window.show()
    marker=DATA/'setup-seen'
    if not marker.exists():
        QMessageBox.information(window,'Welcome — first-run checklist',
            '1. Diagnostics: Acquire initial knowledge / refresh, or import a trusted snapshot.\n2. Install Ollama separately and pull qwen2.5:3b, or select Offline in Settings.\n3. Optional voice: select a complete local Whisper model folder.\n4. Optional background voice: review Settings > Voice. Live game integrations are blocked.\nNo microphone, monitoring, downloads or cloud AI start automatically.')
        window.show_setup()
        try:marker.write_text(VERSION,encoding='utf-8')
        except OSError:pass
    return app.exec()
