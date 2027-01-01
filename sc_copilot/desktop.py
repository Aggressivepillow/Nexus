import functools
import sys
import time
from contextlib import contextmanager
import threading
import sqlite3
from collections import deque
from PySide6.QtCore import QEvent,QRect,QObject, QThread, Signal, Slot, QTimer, QProcess, Qt, QSettings, QUrl
from PySide6.QtGui import QShortcut, QKeySequence, QTextCursor, QDesktopServices
from PySide6.QtWidgets import (QApplication,QWidget,QVBoxLayout,QHBoxLayout,QBoxLayout,QGridLayout,QPlainTextEdit,QLineEdit,QPushButton,QLabel,QFileDialog,QInputDialog,QTabWidget,QComboBox,QSpinBox,QFormLayout,QSystemTrayIcon,QMenu,QMessageBox,QScrollArea,QTableWidget,QTableWidgetItem,QHeaderView,QSplitter,QSizePolicy,QProgressBar,QGroupBox)
from . import eastern
from .wheel_guard import PageComboBox, PageIntegerSpinBox, ClickTabWidget
from .core import DATA, Knowledge, Ollama, answer, NoRedirect
from .intelligence import preferences, clear_preferences, PERSONAS, ai_own_gpu
from .awareness import LogMonitor, discover_logs, NoticeGate, process_status
from .neural import model_for_persona
from .early_transcript import EarlyTranscript, certain
from .voice_endpoint import FRAME, RATE
from .voice import Recorder, Transcriber, devices, speech_command, speech_request, MAX_SECONDS, wake_command, wake_request
from .settings import load, save, update, problem
from .hotkey import GlobalKey,STOP_ID
from .delta import manifest, apply_delta
from .advanced import journal_event
from .release import VERSION, diagnostic_report, import_verified_snapshot
from . import icons_rc   # noqa: F401  registers the pictures the stylesheet uses
from . import app_icon
import json
import importlib.util
import urllib.request

from .chat_qt import BoundedOutput,ChatLog
from .settings_qt import Fold,QuietLabel,Slider,Switch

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
        # Measured from the words: heightForWidth never goes below an earlier, taller minimum, which left gaps after widening.
        words=self.fontMetrics().boundingRect(QRect(0,0,width,100000),int(Qt.TextFlag.TextWordWrap),self.text()).height()
        height=words+10
        if self.minimumHeight()!=height:self.setMinimumHeight(height)
    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.fit_height()
    def changeEvent(self,event):
        super().changeEvent(event)
        self.fit_height()

class SpareRoom(QWidget):
    """Space under the glance tiles. It never makes the window bigger: what is inside shows only when it fits."""
    def __init__(self):
        super().__init__();self.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Ignored);QVBoxLayout(self).setContentsMargins(0,0,0,0)
    def fit(self):
        item=self.layout().itemAt(0)
        if item:item.widget().setVisible(self.height()>=item.widget().minimumSizeHint().height())
    def resizeEvent(self,event):super().resizeEvent(event);self.fit()

class Worker(QThread):
    done = Signal(str)
    progress = Signal(str)
    def __init__(self, operation, reports_progress=False):
        super().__init__()
        self.operation = operation
        self.reports_progress = reports_progress
    def run(self):
        try: result=str(self.operation(self.progress.emit) if self.reports_progress else self.operation())
        except Exception as exc: result=f'Operation failed: {type(exc).__name__}'
        finally: self.operation=None
        self.done.emit(result)

class SpeechFeed(QObject):
    """Carries streamed reply text from the answer thread to the Qt thread (queued signal)."""
    text = Signal(str,int)

class Watcher(QThread):
    def __init__(self,*args,**kwargs):
        raise PermissionError('Live game log monitoring is not authorized in this build.')

def listening_paused(method):
    """Run a voice dialog with co-pilot listening paused (Window.hold_listening)."""
    @functools.wraps(method)
    def run(self):   # no extra arguments, so a button's clicked(bool) is not passed on
        with self.hold_listening():return method(self)
    return run


class Window(QWidget):
    def __init__(self):
        super().__init__()
        from .wheel_guard import FormWheelGuard
        self.wheel_guard=FormWheelGuard(self)
        self.closing=False;self.unexpected={}
        self.shutdown_timer=QTimer(self);self.shutdown_timer.setSingleShot(True);self.shutdown_timer.timeout.connect(self.close)
        self.foreground_callback=None
        self.setWindowTitle('Nexus | '+VERSION+' preview')
        QApplication.setWindowIcon(app_icon.icon())   # every window and dialog, the taskbar and the tray
        self.resize(980,720)
        self.kb = Knowledge(DATA/'knowledge.sqlite')
        self.watcher = None
        self.global_voice=GlobalKey();self.global_stop=GlobalKey(STOP_ID,'');self.talk_source=None   # talk_source: what started the recording that is running, 'key' or 'button'
        self.wake_deadline=0
        self.conversation_deadline=0; self.wake_capture=False; self.pending_voice=None
        self.open_capture=False; self.open_heard=False   # always-listening co-pilot capture (open_mic.py)
        from .voice_review import TranscriptGate
        self.transcript_gate=TranscriptGate();self.transcription_generation=None
        self.dialogue_queue=[]; self.dialogue_deadline=0
        self.context = ''
        self.log_observation=None
        from .state_transitions import Tracker
        from collections import deque
        self.transition_tracker=Tracker();self.transition_history=deque(maxlen=100)
        self.transition_timer=QTimer(self);self.transition_timer.setInterval(1000);self.transition_timer.timeout.connect(self.track_game_transitions)
        from .live_telemetry import LiveState
        from .bug_report import Recorder as BugRecorder
        self.bug_recorder=BugRecorder()   # last ~2 min of sanitized telemetry for Report bug; session memory only
        from .session_log import Tracker as SessionTracker
        self.session_tracker=SessionTracker()   # aUEC, contracts and time played per game session; shared across reconnects
        from .black_box import BlackBox
        self.black_box=BlackBox()   # recent damage, in memory only; shared across reconnects
        self.live_state=LiveState(recorder=self.bug_recorder,session=self.session_tracker,black_box=self.black_box);self.live_worker=None;self.live_stop=None
        # Official CIG telemetry: passphrase in memory only, never saved or logged.
        from .game_actions import Gate,load_bindings
        self.telemetry_passphrase=None;self.action_gate=Gate();self.action_catalog=();self.action_worker=None;self.actions_auto_tried=False
        from .session_memory import SessionMemory
        from .understand import Talk
        self.heard_question=None   # a sentence heard in the room that the model took for a question (work_out_voice)
        self.before_typed=True;self.talk=Talk()   # the last question, for "and what about the Taurus?" (understand.py)
        self.session_memory=SessionMemory();self.clarify_words=None;self.sound_names=None;self.voice_lines_state=None   # conversation layer: session only, in memory
        from .long_memory import LongMemory
        self.session_memory.lasting=LongMemory(DATA/'memory.json')   # what the player wants kept between sessions; private mode keeps none (see below)
        from .money_log import Keeper
        self.money=self.session_memory.money=Keeper(DATA/'money_log.json',kb=self.kb)   # wallet changes and what the player says about them; fed by reactions_qt
        self.self_test_worker=None;self.whisper_worker=None;self.whisper_cancel=None;self.knowledge_worker=None;self.knowledge_cancel=None
        from .countermeasure_keys import Controls,initialize_new_profile
        initialize_new_profile(DATA)
        self.counter_keys=Controls(DATA)
        self.action_bindings=load_bindings()
        self.live_timer=QTimer(self);self.live_timer.setInterval(1000);self.live_timer.timeout.connect(self.refresh_live_status)
        from .terrain_watch import TerrainWatch
        from .combat_watch import Speaker
        self.terrain_watch=TerrainWatch();self.combat_speaker=Speaker()
        self.advice=deque(maxlen=4)      # what the Command deck just warned or advised, so the AI knows it too (with_advice)
        from .combat_coach import Coach
        self.coach=Coach()
        self.terrain_timer=QTimer(self);self.terrain_timer.setInterval(250);self.terrain_timer.timeout.connect(self.terrain_tick);self.terrain_timer.timeout.connect(self.scene_tick)
        self.worker = None;self.job_label=None;self.queued_question=None
        from .resource_monitor import SessionMonitor
        self.resource_monitor=SessionMonitor();self.resource_worker=None;self.resource_epoch=0
        from .inference_metrics import InferenceSession
        self.inference_session=InferenceSession()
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
        self.window_settings=QSettings(str(DATA/'window.ini'),QSettings.Format.IniFormat)   # placement + glance view only
        self.settings_path = DATA/'desktop-settings.json'
        self.sync_settings_path=DATA/'sync-presets.json'
        self.first_start=not self.settings_path.exists()
        settings = load(self.settings_path)
        self.settings_problem=problem(self.settings_path)   # shown once the window is up (show_settings_problem)
        if not settings['ai_gpu_default_applied'] and not self.settings_problem:
            # "AI runs on its own GPU" became the default (2026-12-20): reset an old saved 'off' once, then never again.
            try:
                from .intelligence import apply_own_gpu_default
                apply_own_gpu_default(self.kb);settings['ai_gpu_default_applied']=True;update(self.settings_path,ai_gpu_default_applied=True)
            except (OSError,ValueError,sqlite3.Error):pass
        self.recorder = Recorder(); self.transcriber = Transcriber(); self.early=EarlyTranscript(); self.voice_worker = None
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
        from .sound_recovery_qt import SoundRecovery
        self.sound=SoundRecovery(self)   # brings a lost microphone or speaker back
        # Kokoro natural voice (kokoro_qt), hands-free end-of-speech polling and per-exchange timings.
        self.model_warmer=None;self.kokoro=None;self.kokoro_key=None;self.voice_trace=None;self.voice_cancel=None
        # Hears "stop talking" while Nexus speaks (stop_talking.py). Runs only during speech.
        from .stop_talking import Listener
        self.stop_listener=Listener(Recorder(),self.transcribe_stop);self.stop_name='';self.speech_serial=0;self.spoken_text='';self.light_line=None   # light_line: the joke or small talk just answered, said in a lighter tone
        self.stop_timer=QTimer(self);self.stop_timer.setInterval(100);self.stop_timer.timeout.connect(self.stop_tick)
        self.stream_token=0;self.stream_sentences=None;self.stream_speaking=False;self.stream_filler=False;self.stream_who=None;self.live_token=-1  # live (typed draft) tokens are negative, speech tokens are not
        self.speech_feed=SpeechFeed(self);self.speech_feed.text.connect(self.stream_text)
        self.said=None;self.held=None      # what an answer being spoken is, and one a warning cut off (interrupted.py)
        self.held_timer=QTimer(self);self.held_timer.setInterval(200);self.held_timer.timeout.connect(self.resume_answer)
        self.endpoint_timer=QTimer(self);self.endpoint_timer.setInterval(30);self.endpoint_timer.timeout.connect(self.check_endpoint)
        self.wake=QProcess(self); self.wake.started.connect(self.send_wake); self.wake.finished.connect(self.wake_finished); self.wake.errorOccurred.connect(self.wake_error); self.wake_payload=b''; self.wake_armed=False
        self.timer = QTimer(self); self.timer.setSingleShot(True); self.timer.timeout.connect(self.finish_recording)
        self.hold_timer=QTimer(self); self.hold_timer.setInterval(40); self.hold_timer.timeout.connect(self.check_global_hold)
        self.theme,self.look=settings['theme'],settings['look'];self.load_colours();self.setStyleSheet(self.base_style)
        QApplication.styleHints().colorSchemeChanged.connect(self.windows_look_changed)
        frame=QHBoxLayout(self);frame.setContentsMargins(0,0,0,0);frame.setSpacing(0);layout=QVBoxLayout();frame.addLayout(layout,1)   # the menu goes in front once the pages exist
        layout.setContentsMargins(14,10,14,8);layout.setSpacing(8);self.main_layout=layout
        # The living mark, the name and what Nexus is doing: on top of the menu, and beside the buttons in glance view.
        from .core_mark_qt import CoreMark
        self.brand_box=QWidget();self.brand_row=QBoxLayout(QBoxLayout.Direction.TopToBottom,self.brand_box);self.brand_row.setContentsMargins(0,0,0,0);self.brand_row.setSpacing(3)
        brand=QLabel('NEXUS');brand.setObjectName('brand');brand.setStyleSheet('font-size: 17px; letter-spacing: 3px;')
        self.mark_words=QLabel('Ready');self.mark_words.setObjectName('quiet');self.mark_words.setStyleSheet('font-size: 13px;');self.core_mark=CoreMark(self.mark_state,self.mark_words.setText)
        for part in (self.core_mark,brand,self.mark_words):self.brand_row.addWidget(part,0,Qt.AlignmentFlag.AlignCenter)
        self.status=QLabel(self.context);self.status.setWordWrap(True);self.status.setObjectName('quiet');self.status.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter)
        # Shown only while Ollama is off (ollama_watch.py).
        self.ollama_banner=QWidget();ollama_row=QHBoxLayout(self.ollama_banner);ollama_row.setContentsMargins(0,0,0,0)
        self.ollama_note=QLabel('');self.ollama_note.setWordWrap(True);self.ollama_note.setTextFormat(Qt.TextFormat.PlainText);self.ollama_note.setObjectName('notice');ollama_row.addWidget(self.ollama_note,1)
        self.ollama_start=QPushButton('Start Ollama');self.ollama_start.clicked.connect(lambda:self.start_ollama());ollama_row.addWidget(self.ollama_start)
        self.ollama_banner.setVisible(False);layout.addWidget(self.ollama_banner)
        from .self_update_qt import Updater
        self.updater=Updater(self,DATA,self.release_settings);layout.addWidget(self.updater.banner)
        self.ollama_watch=None;self.ollama_unsaid=False;self.ollama_timer=QTimer(self);self.ollama_timer.setInterval(2000);self.ollama_timer.timeout.connect(self.ollama_tick)
        # Second-monitor glance strip: alert banner plus fixed large tiles (glance.py / glance_qt.py).
        from .glance_qt import GlanceStrip
        from .settings_qt import card_page
        self.glance=GlanceStrip();layout.addWidget(self.glance)
        self.live_deck_status=self.glance.headline
        # The window's own buttons: a row of their own, or the end of the banner line on a wide screen (arrange).
        self.controls=QWidget();glance_row=QHBoxLayout(self.controls);glance_row.setContentsMargins(0,0,0,0);layout.addWidget(self.controls);self.glance_row=glance_row
        self.glance_view_button=QPushButton('Glance view (Ctrl+G)');self.glance_view_button.setCheckable(True)
        self.glance_view_button.setToolTip('Hide the tabs and enlarge the readout for an upper monitor. Ctrl+G toggles it.')
        self.glance_view_button.toggled.connect(self.set_glance_view);glance_row.addWidget(self.glance_view_button)
        # P13: glance tiles grow with the window width; Smaller/Larger (Ctrl+- / Ctrl+=) step the size, saved in window.ini.
        self.glance_smaller=QPushButton('A−');self.glance_smaller.setToolTip('Smaller glance tiles (Ctrl+-)');self.glance_smaller.clicked.connect(lambda:self.step_glance_size(-1))
        self.glance_larger=QPushButton('A+');self.glance_larger.setToolTip('Larger glance tiles (Ctrl+=)');self.glance_larger.clicked.connect(lambda:self.step_glance_size(1))
        for b in (self.glance_smaller,self.glance_larger):b.setVisible(False);glance_row.addWidget(b)
        self.copilot_button=QPushButton('Co-pilot mode');self.copilot_button.setCheckable(True)
        self.copilot_button.setToolTip('Hands-free: always listening (or wake word), spoken replies and spoken alerts together. Game actions you ask for run at once; self-destruct, eject and jettison always need "confirm action".')
        self.copilot_button.toggled.connect(self.set_copilot_mode);glance_row.addWidget(self.copilot_button);glance_row.addStretch(1)
        from .side_text_qt import SideText
        self.side_text=SideText(self,glance_row)
        self.build_display_controls(glance_row)
        self.open_floor=None;self.voice_note=('',0.0);self.not_listening='';self.copilot_saved=None;self.listening_hold=0;self.copilot_timer=QTimer(self);self.copilot_timer.setInterval(30000);self.copilot_timer.timeout.connect(self.copilot_tick)
        # Owner request 2026-12-20: the live displays are built into the Command deck; Ctrl+L or "Pop out" opens them
        # in their own window. Play-test and Report bug moved to the Diagnostics tab (Ctrl+Shift+B still works).
        self.live_displays_shortcut=QShortcut(QKeySequence('Ctrl+L'),self);self.live_displays_shortcut.activated.connect(self.open_live_displays)
        self.hud_shortcut=QShortcut(QKeySequence('Ctrl+H'),self);self.hud_shortcut.activated.connect(self.open_hud)
        self.report_bug_shortcut=QShortcut(QKeySequence('Ctrl+Shift+B'),self);self.report_bug_shortcut.activated.connect(lambda:self.open_bug_report())
        self.glance_shortcut=QShortcut(QKeySequence('Ctrl+G'),self);self.glance_shortcut.activated.connect(self.glance_view_button.toggle)
        self.glance_larger_shortcut=QShortcut(QKeySequence('Ctrl+='),self);self.glance_larger_shortcut.activated.connect(lambda:self.step_glance_size(1))
        self.glance_smaller_shortcut=QShortcut(QKeySequence('Ctrl+-'),self);self.glance_smaller_shortcut.activated.connect(lambda:self.step_glance_size(-1))
        tabs=ClickTabWidget();tabs.setObjectName('mainTabs');layout.addWidget(tabs,1)
        self.glance_spacer=SpareRoom();self.glance_spacer.hide();layout.addWidget(self.glance_spacer,1)   # holds the live display in glance view
        deck=QSplitter(Qt.Orientation.Vertical);deck.setChildrenCollapsible(False);deck.setHandleWidth(11);tabs.addTab(deck,'Command deck');self.deck_splitter=deck
        from .live_displays_qt import embedded_panel
        self.live_panel=embedded_panel(self);deck.addWidget(self.live_panel)
        self.live_displays_button=self.live_panel.pop_out_button
        chat=QWidget();chat.setMinimumHeight(130);deck.addWidget(chat);cl=QVBoxLayout(chat);cl.setContentsMargins(0,0,0,0)
        deck.setStretchFactor(0,3);deck.setStretchFactor(1,2);deck.setSizes([480,320])
        from .portraits import Portraits
        self.portraits=Portraits(DATA)
        self.output=ChatLog(); self.output.setReadOnly(True); cl.addWidget(self.output)
        self.question = QLineEdit(); self.question.setMaxLength(33000); self.question.setPlaceholderText('Ask about Star Citizen…')
        self.generation_progress=QuietLabel();cl.addWidget(self.generation_progress)
        row=QHBoxLayout(); cl.addLayout(row); row.addWidget(self.question,1); self.buttons=[]
        def button(parent,name,fn,busy=True):
            b=QPushButton(name); b.clicked.connect(self.side_text.expect); b.clicked.connect(fn); parent.addWidget(b)
            if busy: self.buttons.append(b)
            return b
        button(row,'Ask',self.ask).setProperty('primary',True)
        self.generation_cancel=None
        self.cancel_generation_button=button(row,'Cancel answer',self.cancel_generation,False)
        self.cancel_generation_button.setEnabled(False)
        self.generation_timer=QTimer(self);self.generation_timer.setInterval(250)
        self.generation_timer.timeout.connect(self.refresh_generation_progress)
        button(row,'Stop speech',self.stop_speech,False)
        from .music_qt import Music
        self.music=Music(self)
        from .desktop_apps_qt import Apps
        self.apps=Apps(self)
        from .verse_tools_qt import Verse
        self.verse=Verse(self,DATA)
        from .handy_qt import Handy
        self.handy=Handy(self,DATA)
        from .web_ask_qt import WebAsk
        self.web=WebAsk(self)
        # Always-on wake (owner request 2026-12-20): manual Arm / Hold to talk / Disarm removed.
        # Co-pilot mode starts continuous wake listening.
        self.conversation_timer=QTimer(self); self.conversation_timer.setInterval(1000); self.conversation_timer.timeout.connect(self.conversation_tick)
        self.dialogue_timer=QTimer(self); self.dialogue_timer.setInterval(200); self.dialogue_timer.timeout.connect(self.dialogue_tick)
        self.voice_status=QLabel('Microphone off.'); self.voice_status.setWordWrap(True);self.voice_status.setObjectName('quiet');footer=QHBoxLayout();layout.addLayout(footer);footer.addWidget(self.voice_status,3);footer.addWidget(self.status,2)
        self.shortcut=QShortcut(QKeySequence('Ctrl+Return'),self); self.shortcut.activated.connect(self.toggle_recording)
        self.question.returnPressed.connect(self.side_text.expect);self.question.returnPressed.connect(self.ask)
        from .sections_qt import Operations,heading
        self.operations=Operations()
        tabs.addTab(self.operations,'Operations')
        ol=self.operations
        ol.section('Ship controls, inventory and profile')
        achievement_button = QPushButton('Achievements and sounds')
        ol.addWidget(achievement_button)
        from .location_inventory_qt import open_inventory
        button(ol,'Inventory by location',lambda:open_inventory(self))
        button(ol,'Ship controls cheat sheet',self.open_keybind_sheet,False).setToolTip('Your own keybinds on one page, for a second monitor.')
        button(ol,'Flight sticks',self.open_sticks,False).setToolTip('See which stick is left and right, and fix a js1/js2 swap.')
        button(ol,'Back up game settings',lambda:self.show_reply(self.verse.back_up()),False).setToolTip('Copies your game controls, settings and saved characters.')
        button(ol,'Restore game settings…',self.verse.open_restore,False)
        # Owner request 2026-12-21: say when the sticks look swapped. Local file stat only, every 30 s; nothing sent to the game.
        self.sticks_seen=None;self.sticks_timer=QTimer(self);self.sticks_timer.setInterval(30000);self.sticks_timer.timeout.connect(self.sticks_tick)
        for label,fn in [('Show hangar',lambda:self.run_command('/hangar')),('Show inventory',lambda:self.run_command('/inventory')),('Show profile',lambda:self.run_command('/profile'))]: button(ol,label,fn)
        button(ol.more(),'How Nexus works with the game',self.integration_policy)
        button(ol.more(),'Import a knowledge file',self.import_kb)
        button(ol.more(),'Clear memory',self.clear)
        ol.section('Notifications and reminders')
        self.alerts=Switch('Display new disconnect/build notifications'); self.alerts.setChecked(settings['alerts']); self.alerts.setChecked(False);self.alerts.setEnabled(False);ol.addWidget(self.alerts)
        self.local_reminders=Switch('Local manual-record reminders (session only)'); ol.addWidget(self.local_reminders)
        self.reminder_timer=QTimer(self); self.reminder_timer.setInterval(60000); self.reminder_timer.timeout.connect(self.check_local_reminders)
        self.reminder_worker=None; self.reminder_seen=set(); self.reminder_session=0
        from .notice_policy import NoticeSpeechGate
        self.notice_speech_gate=NoticeSpeechGate()
        from .anticipation import Anticipator
        from .reputation import Reputation
        self.reputation=Reputation(DATA/'reputation.json')   # player-stated ranks; private mode keeps none (see below)
        self.anticipator=Anticipator(settings['proactive_level'],muted=settings['proactive_muted'],reputation=self.reputation)
        self.local_reminders.toggled.connect(self.toggle_local_reminders)
        # Player-requested timed reminders ("remind me in 20 minutes to check my refinery"): text + speech only, never game input.
        from .timed_reminders import shared as shared_reminders
        self.speak_timed_reminders=Switch('Speak voice reminders when due');self.speak_timed_reminders.setChecked(True);ol.addWidget(self.speak_timed_reminders)
        button(ol,'Show reminders',lambda:self.show_reply(self.timed_reminder_command('/reminders')))
        self.timed_reminders=shared_reminders(DATA/'reminders.json',default=True);self.timed_reminder_speech=[]
        self.timed_reminder_timer=QTimer(self);self.timed_reminder_timer.setInterval(1000);self.timed_reminder_timer.timeout.connect(self.check_timed_reminders);self.timed_reminder_timer.start()
        from .manual_awareness import ManualAwareness,load_limits
        from .hud_history import HudHistory, show_history
        self.ship_status=None
        from .mission_lifecycle import MissionLedger
        self.mission_ledger=MissionLedger(DATA/'mission-history.sqlite3')
        self.session_history=HudHistory()
        self.hud_history=self.session_history
        ol.section('HUD and screenshots')
        button(ol,'Open the HUD (Ctrl+H)',self.open_hud,False).setToolTip('On foot, flight and map screens with a missile warning, in their own window.')
        button(ol,'Open the live displays (Ctrl+L)',self.open_live_displays,False).setToolTip('In their own window, for a second monitor.')
        self.ship_button=button(ol.more(),'Choose the HUD ship',self.choose_history_ship,False)
        button(ol,'Ship callsigns',self.edit_ship_callsigns,False)
        self.manual_awareness=ManualAwareness(load_limits(
            QSettings(str(DATA/'ship-status.ini'),QSettings.Format.IniFormat)))
        ol.addWidget(QLabel('Operating mode (this session)'))
        self.operating_mode=PageComboBox()
        self.operating_mode.addItems(['Standalone','Assisted','Connected — unavailable'])
        self.operating_mode.model().item(2).setEnabled(False)
        ol.addWidget(self.operating_mode)
        self.mode_note=QLabel()
        self.mode_note.setWordWrap(True)
        ol.addWidget(self.mode_note)
        self.review_image_button=button(ol,'Read a HUD screenshot',self.review_hud_image,False)
        self.screenshot_watch=None
        self.reviewing_image=False
        self.background_review=None
        self.screenshot_timer=QTimer(self)
        self.screenshot_timer.setInterval(1000)
        self.screenshot_timer.timeout.connect(self.check_screenshots)
        self.watch_button=button(ol,'Watch screenshot folder…',self.toggle_screenshot_watch,False)
        self.watch_note=QLabel()
        self.watch_note.setTextFormat(Qt.TextFormat.PlainText)
        self.watch_note.setWordWrap(True)
        ol.addWidget(self.watch_note)
        self.operating_mode.currentIndexChanged.connect(self.update_operating_mode)
        self.update_operating_mode()
        button(ol.more(),'Type in HUD readings',self.enter_manual_reading)
        button(ol.more(),'Show typed-in readings',self.review_manual_readings)
        button(ol,'Ship status',self.open_ship_status,False)
        button(ol,'Screenshot history and trends',lambda:show_history(self,self.hud_history),False)
        ol.section('Trading and hauling')
        button(ol,'Add hauling contract from screenshot…',self.scan_contract,False)
        button(ol,'Send a price to UEX…',self.report_price,False)
        button(ol.more(),'Clear HUD readings and history',self.clear_manual_readings)
        self.manual_alerts=Switch('Announce condition and fuel warnings (session only)')
        self.manual_alerts.setToolTip('Three falling reports over at least 10 seconds can warn of a shield or hull threshold crossing within a minute. Keep gaps within 30 seconds.\n'
                                      'Fuel estimates use at least three reports over one minute with two drops. A warning appears when the trend projects your fuel limit within five minutes. Set limits in Ship status. Verify in game.')
        ol.addWidget(self.manual_alerts)
        ol.section('Session journal and replays')
        self.journal_enabled=Switch('Record new recognized game events in local journal (session only)'); self.journal_enabled.setChecked(False);self.journal_enabled.setEnabled(False);ol.addWidget(self.journal_enabled)
        button(ol,'Show the journal',lambda:self.run_command('/journal'))
        self.legacy_overlay_opacity=settings['overlay_opacity']  # preserve old setting without creating a window
        button(ol,'Import my hangar…',self.import_hangar_file).setToolTip('A HangarXPLOR or JSON export.')
        button(ol.more(),'Save the journal to a file',self.export_session_file)
        button(ol.more(),'Replay an old game log',self.replay_log)
        button(ol.more(),'Replay saved readings (JSON)',self.replay_observations)
        ol.section('Ship and crew assessments')
        button(ol,'Everything Nexus sees now',self.review_game_state)
        button(ol,"Check my ship's condition",self.review_ship_condition)
        button(ol,'Check engineering',self.review_engineering_observations)
        button(ol.more(),'Check doors and access',self.review_vehicle_access)
        button(ol.more(),'Check my equipment',self.review_equipment_observations)
        button(ol,'Check my health and surroundings',self.review_actor_observations)
        button(ol,'Advice for what I am doing',self.review_activity_advice)
        button(ol,'What should I do next?',self.review_decision_support)
        self.transition_enabled=Switch('Track observation transitions (session only, in memory)');self.transition_enabled.setChecked(False);self.transition_enabled.setEnabled(False);ol.addWidget(self.transition_enabled)
        self.transition_enabled.toggled.connect(self.toggle_transitions)
        button(ol.more(),'Recent changes in the readings',self.review_transitions)
        button(ol.more(),'Inspect a telemetry descriptor file',self.inspect_live_schema)
        ol.section('Flight warnings')
        from .flight_watch_qt import show_watch
        button(ol,'Flight warnings and incident review',lambda:show_watch(self),False)
        ol.section('Game telemetry')
        ol.addWidget(WrappedNote("Official game telemetry (CIG SDK 5.0.4 API, this computer only). In Star Citizen set Game Telemetry to Yes, keep Local Services Access on Local Only, and copy the Game Telemetry Passphrase. Choose alerts below before connecting. Read-only; the SC Telemetry Deck bridge remains under Flight warnings. Kill tracking is a separate opt-in under Achievements and sounds."))
        self.telemetry_setup=Switch('Set up telemetry in Star Citizen for me (changes the game\'s user.cfg; asks first)')
        self.telemetry_setup.setChecked(self.telemetry_is_set_up());self.telemetry_setup.toggled.connect(self.configure_game_telemetry);ol.addWidget(self.telemetry_setup)
        button(ol,'Connect game telemetry',self.start_live_telemetry,False).setToolTip("Uses CIG's official telemetry on this computer.")
        button(ol,'Stop game telemetry',self.stop_live_telemetry,False)
        button(ol.more(),'Forget the saved passphrase',self.forget_telemetry_passphrase,False)
        self.telemetry_launch=Switch('Connect game telemetry when Nexus opens (uses the stored passphrase; waits for the game)')
        self.telemetry_launch.setChecked(settings['telemetry_on_launch']);self.telemetry_launch.toggled.connect(self.configure_telemetry_launch);ol.addWidget(self.telemetry_launch)
        ol.section('Alerts and recording')
        self.live_record=Switch('Record recognized telemetry locally for this session (up to 10,000 retained observations)');self.live_record.setChecked(False);ol.addWidget(self.live_record)
        self.condition_alerts=Switch('Experimental shield/hull change alerts and assessments (session only)');self.condition_alerts.setChecked(False);ol.addWidget(self.condition_alerts)
        self.fuel_alerts=Switch('Experimental low-fuel alerts (session only)');self.fuel_alerts.setChecked(False);ol.addWidget(self.fuel_alerts)
        self.engineering_alerts=Switch('Experimental engineering warning alerts (session only)');self.engineering_alerts.setChecked(False);ol.addWidget(self.engineering_alerts)
        self.survival_alerts=Switch('Experimental atmosphere warning alerts (session only)');self.survival_alerts.setChecked(False);ol.addWidget(self.survival_alerts)
        self.combat_alerts=Switch('Combat watch: spoken missile, shield, hull and cooling callouts, power advice, after-action');self.combat_alerts.setChecked(settings['combat_callouts']);self.combat_alerts.toggled.connect(self.set_combat_callouts);ol.addWidget(self.combat_alerts)
        self.combat_coach=Switch('Combat coach: short spoken dogfighting tips for new pilots, during and after a fight');self.combat_coach.setChecked(settings['combat_coach']);self.combat_coach.toggled.connect(self.set_combat_coach);ol.addWidget(self.combat_coach)
        self.travel_alerts=Switch('Travel watch: quantum fuel per jump and range, armistice and CrimeStat changes, your threat reports on arrival (session only)');self.travel_alerts.setChecked(False);ol.addWidget(self.travel_alerts)
        ol.section('Seat and gameplay events')
        self.gameplay_events=Switch('Track seat and gameplay events for this session');self.gameplay_events.setChecked(False);ol.addWidget(self.gameplay_events)
        self.seat_events=QLabel('Press the button below to turn tracking on before you leave your seat.')
        self.seat_events.setWordWrap(True)
        self.seat_events.setTextFormat(Qt.TextFormat.PlainText)
        ol.addWidget(self.seat_events)
        self.recent_seats=[]
        button(ol,'Show seat and gameplay events',self.review_gameplay_events)
        button(ol.more(),'Clear gameplay events',self.clear_gameplay_events)
        ol.section('Combat, travel and session reviews')
        button(ol,'Review my last fight',self.review_combat_watch)
        button(ol,'Where am I, and what is next?',self.review_situation).setToolTip('Location, quantum travel and contract.')
        button(ol,'Quantum fuel and range',self.review_travel)
        button(ol.more(),'Lessons from this session',self.review_session_lessons)
        button(ol.more(),'Show recorded telemetry',self.review_live_history)
        button(ol.more(),'Clear recorded telemetry',self.clear_live_history)
        ol.section('Live telemetry details')
        self.live_status=QLabel('Experimental telemetry disabled.');self.live_status.setWordWrap(True);ol.addWidget(self.live_status)
        ol.section('Game actions')
        ol.addWidget(WrappedNote('Game actions (optional): also set Game Telemetry Actions to Yes in the game. Nexus sends one action per request (self-destruct, eject, emergency exit and jettison always ask you to confirm), and never on its own.'))
        button(ol,'List the allowed game actions',self.list_game_actions,False)
        button(ol,'Give an action a voice phrase',self.bind_game_action,False)
        button(ol,'Countermeasure keys',lambda:self.counter_keys.configure(self,DATA),False)
        button(ol,'Confirm the waiting action',self.confirm_game_action,False)
        button(ol,'Cancel the waiting action',self.cancel_game_action,False)
        ol.section('Briefings and demos')
        button(ol.more(),'Demo with made-up data',lambda:self.run_command('/demo'))
        button(ol,'Daily briefing',lambda:self.run_command('/daily-briefing'))
        ol.finish()
        settings_tab=QWidget();tabs.addTab(settings_tab,'Settings');settings_layout=QVBoxLayout(settings_tab)
        settings_layout.setContentsMargins(0,0,0,0);settings_layout.setSpacing(0)
        from .settings_qt import SettingsPages
        self.settings_sections=SettingsPages();settings_layout.addWidget(self.settings_sections,1)
        character_form,crew_form,voice_form,listening_form,devices_form,game_form,alerts_form,memory_form,ai_form,hardware_form,display_form,commands_form,advanced_form,updates_form=(
            self.settings_sections.addPage(title,summary) for title,summary in (
                ('Character','Who Nexus is, and how much Nexus says.'),
                ('Crew','The people who fly with you: their names, voices, jobs and stories.'),
                ('Voice','How Nexus sounds.'),
                ('Listening','When Nexus listens to you, and how well it hears you.'),
                ('Audio devices','Which microphone and speaker Nexus uses.'),
                ('Star Citizen','Where the game is, what Nexus reads from it, and the names you use there.'),
                ('Alerts','What Nexus says on its own, and what it may do in the game when you ask.'),
                ('Memory','What Nexus keeps between sessions. All of it stays on this PC.'),
                ('Local AI','The language model that writes answers on this PC, and ChatGPT if you want it.'),
                ('Hardware','Which graphics card, memory and processor the AI may use.'),
                ('Display','Colours, text size, motion and what the screen may show.'),
                ('Commands','Phrases of your own, and a list of keys for practice.'),
                ('Advanced','Piper voices, search and resource protection. Most people can leave these alone.'),
                ('Updates','Your version of Nexus, getting a newer one, and what changed.')))
        from .everyday_qt import Everyday
        from .reactions_qt import ReactionFeed
        self.mic=PageComboBox();self.mic.addItem('System default',None);self.audio_output=PageComboBox();self.audio_output.addItem('System default',None)
        self.everyday=Everyday(self,settings,DATA);self.everyday.devices(devices_form,heading)
        self.everyday.game(game_form,heading);game_form.addRow(heading('What happens in the game'))
        self.reactions=ReactionFeed(self,game_form,DATA,settings)   # started by the launcher, after the window is up
        self.everyday.names(game_form,heading)
        form=ai_form
        form.addRow(heading('Model setup'))
        self.model=QLineEdit(settings['model']);self.model.setMaxLength(128);form.addRow('Ollama model',self.model)
        setup_ai=QPushButton('Set up local AI');setup_ai.clicked.connect(lambda:self.setup_local_ai());form.addRow(setup_ai);self.buttons.append(setup_ai)
        form.addRow(WrappedNote('Checks Ollama and the model above, offers to download the model through Ollama, then sends one short test message. Asks before each step.'))
        self.installed_model=PageComboBox();self.installed_model.addItem('Refresh installed models first',None)
        self.installed_model.setEnabled(False);self.installed_model.activated.connect(self.select_installed_model)
        self.model.textChanged.connect(self.sync_installed_model_selection)
        form.addRow('Installed local models',self.installed_model)
        refresh_models=QPushButton('Refresh installed models');refresh_models.clicked.connect(self.refresh_installed_models)
        form.addRow(refresh_models);self.buttons.append(refresh_models)
        self.installed_model_status=WrappedNote('Refresh reads local Ollama inventory only. Select a model or enter its exact name manually. Managed policy may choose a different model.')
        form.addRow(self.installed_model_status)
        review_models=QPushButton('Review installed model fit');review_models.clicked.connect(self.review_model_fit)
        form.addRow(review_models);self.buttons.append(review_models)
        form.addRow(WrappedNote('Estimate memory and compare gameplay/desktop recommendations against your draft hardware settings. Read-only; no model is loaded.'))
        model_help=QPushButton('Copy model setup command'); model_help.clicked.connect(lambda:self.copy_model_setup()); form.addRow(model_help)
        form=listening_form
        form.addRow(heading('Speech recognition'))
        self.whisper_path=QLineEdit(settings['whisper_path']); form.addRow('Local Whisper folder',self.whisper_path)
        pick=QPushButton('Browse model folder'); pick.clicked.connect(self.select_model); form.addRow(pick)
        fetch_whisper=QPushButton('Download Whisper model (internet)');fetch_whisper.clicked.connect(self.download_whisper);form.addRow(fetch_whisper);self.buttons.append(fetch_whisper)
        form.addRow(WrappedNote('Downloads an English faster-whisper model from Hugging Face (Systran) into the Nexus data folder and selects it. Runs on the CPU, so it uses no GPU memory.'))
        self.whisper_auto=Switch('Download base.en automatically when Nexus opens and no Whisper folder is set (internet)');self.whisper_auto.setChecked(settings['whisper_auto_download']);form.addRow(self.whisper_auto)
        form.addRow(heading('Microphone and listening'))
        from .open_mic import MODES as LISTEN_MODES,mode as listen_mode
        self.listen_mode=PageComboBox()
        for value,label in LISTEN_MODES.items():self.listen_mode.addItem(label,value)
        self.listen_mode.setCurrentIndex(max(0,self.listen_mode.findData(listen_mode(settings['listen_mode']))))
        self.listen_mode.setToolTip('Co-pilot mode: "Always listening" acts on commands and questions without a wake word; other talk is ignored.')
        self.voice_stop=Switch('Stop Nexus by voice: say "stop talking" while it speaks (always listening only; a headset works best)');self.voice_stop.setChecked(settings['voice_stop']);form.addRow('',self.voice_stop)
        self.voice_stop.toggled.connect(lambda on:self.remember_choice('voice_stop',on))
        self.listen_mode.currentIndexChanged.connect(lambda _:self.stop_wake() if self.wake_listening_only() else None)
        form.addRow('Co-pilot listening',self.listen_mode)
        self.wake_phrase=QLineEdit(settings['wake_phrase']); form.addRow('Wake phrase (when wake phrase first)',self.wake_phrase)
        self.endpoint_ms=PageIntegerSpinBox();self.endpoint_ms.setRange(0,2000);self.endpoint_ms.setSingleStep(100);self.endpoint_ms.setValue(settings['endpoint_ms'])
        self.endpoint_ms.setSuffix(' ms');self.endpoint_ms.setSpecialValueText('Off (always 8 s)');form.addRow('Stop listening after a pause of',self.endpoint_ms)
        self.everyday.listening(form)
        form.addRow(heading('Talk and stop keys'))
        from .keys_qt import KeyField
        form.addRow(WrappedNote('These work while you fly. Windows gives the key you pick to Nexus alone, so choose one Star Citizen does not use.'))
        self.hotkey_enabled=Switch('Use the talk key');self.hotkey_enabled.toggled.connect(self.set_global_hotkey);form.addRow(self.hotkey_enabled)
        self.talk_key=KeyField(settings['talk_key']);self.talk_key.picked.connect(self.change_talk_key);form.addRow('Talk key',self.talk_key)
        from .buttons_qt import ButtonInput,ButtonRow
        self.stick_buttons=ButtonInput(self);self.stick_buttons.moved.connect(self.button_moved);self.talk_button=ButtonRow(self.stick_buttons,'talk',settings['talk_button'])   # read from start_keys on
        self.talk_button.saved.connect(lambda text:self.remember_choice('talk_button',text));form.addRow('Talk button (stick, throttle or mouse)',self.talk_button)
        self.global_hold=Switch('Hold it while you talk (off: press to start, press again to stop)');self.global_hold.setChecked(settings['talk_hold']);self.global_hold.toggled.connect(lambda on:self.remember_choice('talk_hold',on));form.addRow(self.global_hold)
        self.stop_key=KeyField(settings['stop_key'],empty=True);self.stop_key.picked.connect(self.change_stop_key);form.addRow('Key that stops Nexus talking',self.stop_key)
        self.silence_button=ButtonRow(self.stick_buttons,'silence',settings['silence_button']);self.silence_button.saved.connect(lambda text:self.remember_choice('silence_button',text));form.addRow('Button that stops Nexus talking',self.silence_button)
        form.addRow(WrappedNote('Star Citizen also gets every press of a stick or mouse button, so pick buttons that do nothing in the game. Nexus only reads the two you pick.'))
        self.talk_wanted=settings['talk_key_on'];self.global_voice.combo=settings['talk_key'];self.global_stop.combo=settings['stop_key']   # registered by start_keys, once the window is up
        form.addRow(heading('Background listening'))
        self.tray_voice=Switch('Answer talk-key questions while you play, without a review first (session only)');form.addRow(self.tray_voice)
        self.tray_voice.toggled.connect(self.configure_tray_voice)
        self.tray_wake=Switch('Allow wake-word conversation in tray (session only)');form.addRow(self.tray_wake)
        self.tray_wake.toggled.connect(self.configure_tray_wake)
        self.followup_voice=Switch('Listen for one follow-up after a spoken answer (session only)');form.addRow(self.followup_voice)
        self.followup_voice.toggled.connect(self.configure_followup_voice)
        self.followup_pending=False;self.followup_expires=0;self.followup_generation=0;self.followup_playback=None;self.followup_question=None;self.followup_capture_question=None
        self.background_capture=False;self.background_pending=None;self.background_wake_deadline=0;self.background_origin=None
        self.voice_command_keys={}
        from .game_input_policy import GROUPS
        from .own_phrases_qt import OwnPhrases
        self.phrases=OwnPhrases(self,commands_form,DATA)
        for group,phrases in GROUPS.items():
            commands_form.addRow(heading(group))
            for phrase in phrases:
                field=QLineEdit(settings['voice_command_keys'].get(phrase,''));field.setMaxLength(40);field.setPlaceholderText('e.g. SHIFT+N (preview only)');self.voice_command_keys[phrase]=field;commands_form.addRow(phrase,field)
        commands_form.addRow(heading('Practice'))
        commands_form.addRow(WrappedNote('No game input backend is installed. Configure your own keybinds and use Save settings to retain them. One key or modifier chord only, no sequences.'))
        self.command_practice=QLineEdit();self.command_practice.setMaxLength(200);self.command_practice.setPlaceholderText('Type an exact command phrase')
        commands_form.addRow('Recognition practice',self.command_practice)
        practice_button=QPushButton('Preview command');practice_button.clicked.connect(self.practice_voice_command);commands_form.addRow(practice_button)
        self.command_practice_result=WrappedNote('Preview only; no input is sent.');commands_form.addRow(self.command_practice_result)
        form=voice_form
        form.addRow(heading('Voice and volume'))
        self.voice=QLineEdit(settings['voice']); self.voice.setPlaceholderText('Blank = Windows default'); form.addRow('Installed Windows voice',self.voice)
        form=advanced_form
        form.addRow(heading('Piper setup'))
        self.neural_enabled=Switch('Enable trusted local Piper executable (session only)'); form.addRow(self.neural_enabled)
        self.neural_enabled.toggled.connect(lambda _:self.stop_speech())
        self.piper_executable=QLineEdit(settings['piper_executable']); self.piper_executable.setReadOnly(True); form.addRow('Piper executable',self.piper_executable)
        piper_pick=QPushButton('Choose trusted piper.exe'); piper_pick.clicked.connect(self.select_piper); form.addRow(piper_pick)
        self.piper_model=QLineEdit(settings['piper_model']); form.addRow('Default neural .onnx voice',self.piper_model)
        form=advanced_form
        form.addRow(heading('Piper voices'))
        self.piper_personas={}
        for name in PERSONAS:
            field=QLineEdit(settings['piper_'+name]); field.setPlaceholderText('Optional local .onnx path'); self.piper_personas[name]=field; form.addRow(name.title()+' neural voice',field)
        form=voice_form
        self.rate=Slider(-10,10,settings['rate'],words={0:'Normal'}); form.addRow('Speech speed',self.rate)
        self.volume=Slider(0,100,settings['volume'],'%',words={0:'Silent'}); form.addRow('Volume',self.volume)
        from .kokoro_voice import VOICES as KOKORO_VOICES
        form.addRow(heading('Kokoro and radio effects'))
        self.kokoro_enabled=Switch('Natural voice: Kokoro (runs on this PC, recommended)');self.kokoro_enabled.setChecked(settings['kokoro_enabled']);form.addRow(self.kokoro_enabled)
        self.kokoro_enabled.toggled.connect(lambda _:self.stop_speech())
        self.kokoro_voice=PageComboBox()
        for key,label in KOKORO_VOICES.items():self.kokoro_voice.addItem(label,key)
        self.kokoro_voice.setCurrentIndex(max(0,self.kokoro_voice.findData(settings['kokoro_voice'])));form.addRow('Kokoro voice',self.kokoro_voice)
        self.kokoro_voice.currentIndexChanged.connect(lambda _:self.stop_speech())
        from .voice_fx import EFFECTS
        self.comms_effect=PageComboBox()
        for key,label in EFFECTS.items():self.comms_effect.addItem(label,key)
        self.comms_effect.setCurrentIndex(max(0,self.comms_effect.findData(settings['comms_effect'])));form.addRow('Comms effect (Kokoro voice)',self.comms_effect)
        self.comms_effect.currentIndexChanged.connect(lambda _:self.stop_speech())
        from .voice_mood import EXPRESSION
        self.voice_expression=PageComboBox()
        for key,(label,_) in EXPRESSION.items():self.voice_expression.addItem(label,key)
        self.voice_expression.setCurrentIndex(max(0,self.voice_expression.findData(settings['voice_expression'])));form.addRow('Emotion (Kokoro voice)',self.voice_expression)
        self.voice_expression.currentIndexChanged.connect(lambda _:self.stop_speech())
        self.voice_clips=Switch('Acted voice for warnings (recorded; Nexus and your own voices)');self.voice_clips.setChecked(settings['voice_clips']);form.addRow(self.voice_clips)
        self.voice_clips.toggled.connect(lambda _:self.stop_speech())
        kokoro_warn=QPushButton('Test an urgent warning');kokoro_warn.clicked.connect(lambda:self.speak('Hull 6 percent. Get out of there.',mood='urgent'));form.addRow(kokoro_warn)
        from .kokoro_setup import SIZE_MB as KOKORO_MB
        kokoro_get=QPushButton(f'Download Kokoro voice (internet, about {KOKORO_MB} MB)');kokoro_get.clicked.connect(self.download_kokoro);form.addRow(kokoro_get);self.buttons.append(kokoro_get)
        kokoro_try=QPushButton('Test Kokoro voice');kokoro_try.clicked.connect(lambda:self.speak('Nexus online. Quantum drive is spooled and the route is plotted.'));form.addRow(kokoro_try)
        form.addRow(WrappedNote('Kokoro speaks each sentence as soon as the AI writes it. Without its files Nexus uses Piper (if enabled) or the Windows voice.'))
        from . import own_voice_qt
        own_voice_qt.build(self,form,settings['own_voice'],settings['own_voice_warnings'])
        from . import voice_cloud_qt
        voice_cloud_qt.build(self,form,settings)
        form=alerts_form
        form.addRow(heading('Replies and alerts'))
        self.speak_replies=Switch('Speak AI/advisor replies'); self.speak_replies.setChecked(settings['speak_replies']); form.addRow(self.speak_replies)
        self.speak_alerts=Switch('Speak advisory alerts (30s cooldown)'); self.speak_alerts.setChecked(settings['speak_alerts']); form.addRow(self.speak_alerts)
        self.everyday.answers(form)
        self.proactive_level=PageComboBox()
        for label,value in (('Off','off'),('Quiet: arrival and safety only','quiet'),('Normal','normal'),('Chatty: adds departure checks','chatty')):self.proactive_level.addItem(label,value)
        self.proactive_level.setCurrentIndex(max(0,self.proactive_level.findData(settings['proactive_level'])))
        self.proactive_level.setToolTip('Short spoken heads-ups from live telemetry before things happen (arrival, contract steps, refuel). Advice only: nothing is sent to the game.')
        self.proactive_level.currentIndexChanged.connect(self.set_proactive_level);form.addRow('Proactive co-pilot tips',self.proactive_level)
        self.action_confirm=PageComboBox()
        for label,value in (('Run at once; ask first for eject, jettison and self-destruct','risky'),
                            ('Always ask "confirm action" first','all'),('Never ask, except eject, jettison and self-destruct','never')):
            self.action_confirm.addItem(label,value)
        self.action_confirm.setCurrentIndex(max(0,self.action_confirm.findData(settings['action_confirm'])))
        form.addRow(heading('Actions and startup'))
        form.addRow('Game actions from voice or chat',self.action_confirm)
        self.run_ai_picks=Switch('Run the ship action the AI picks without asking (eject, jettison, self-destruct and weapon fire still ask)')
        self.run_ai_picks.setChecked(settings['run_ai_picks']);form.addRow(self.run_ai_picks)
        self.copilot_on_launch=Switch('Start co-pilot mode when Nexus opens (listens for voice commands)');self.copilot_on_launch.setChecked(settings['copilot_on_launch']);form.addRow(self.copilot_on_launch)
        self.tray_alerts=Switch('Allow spoken local reminders in tray (session only)');form.addRow(self.tray_alerts)
        form=voice_form
        form.addRow(heading('Voice tests'))
        diagnostic=QPushButton('Check voice configuration (no recording or playback)');diagnostic.clicked.connect(self.check_voice_configuration);form.addRow(diagnostic);self.buttons.append(diagnostic)
        test=QPushButton('Test voice'); test.clicked.connect(self.personality_sample); form.addRow(test)
        pilot_sample=QPushButton('Crew demo — pilot (balanced voice)'); pilot_sample.clicked.connect(lambda:self.speak('Pilot: Confirm ready for departure.',persona='balanced')); form.addRow(pilot_sample)
        gunner_sample=QPushButton('Crew demo — gunner (military voice)'); gunner_sample.clicked.connect(lambda:self.speak('Gunner: Station check complete in this demo.',persona='military')); form.addRow(gunner_sample)
        dialogue=QPushButton('Play sequential pilot / gunner demo'); dialogue.clicked.connect(self.start_dialogue); form.addRow(dialogue)
        crew_brief=QPushButton('Speak recorded crew readiness briefing'); crew_brief.clicked.connect(self.start_crew_briefing); form.addRow(crew_brief)
        form=character_form
        form.addRow(heading('Personality and pilot profile'))
        profile=preferences(self.kb)
        from .personality_packs import PACKS,chosen
        from .own_character import load as load_character
        self.character=load_character(self.kb);self.pack=PageComboBox()
        for key,pack in PACKS.items():self.pack.addItem(f'{pack.title}: {pack.summary}',key)
        self.pack.addItem(self.own_pack_label(),'own')
        self.pack.addItem('Custom (choose personality, voice and effect yourself)','custom')
        self.pack.setCurrentIndex(max(0,self.pack.findData(chosen(profile))));form.addRow('Personality pack',self.pack)
        self.pack.activated.connect(lambda _:self.apply_pack())
        pack_try=QPushButton('Hear this pack');pack_try.clicked.connect(self.pack_sample);form.addRow(pack_try)
        self.write_character=QPushButton('Write your own character');self.write_character.clicked.connect(self.edit_character);form.addRow(self.write_character)
        self.persona=PageComboBox(); self.persona.addItems(list(PERSONAS)); self.persona.setCurrentText(profile.get('persona','balanced')); form.addRow('Personality',self.persona)
        self.callsign=QLineEdit(profile.get('callsign',''));self.callsign.setMaxLength(24);self.callsign.setPlaceholderText('Optional, for example Vega');form.addRow('Your callsign (Nexus uses it now and then)',self.callsign)
        self.home_location=QLineEdit(profile.get('home',''));self.home_location.setMaxLength(48);self.home_location.setPlaceholderText('Optional, for example Area18 or say "my home is Area18"');form.addRow('Home location',self.home_location)
        self.banter=PageComboBox()
        for label,value in (('Off: no jokes unless you ask','off'),('Sometimes (default)','some'),('Lots: jokes and teasing','lots')):self.banter.addItem(label,value)
        self.banter.setCurrentIndex(max(0,self.banter.findData(profile.get('banter','some'))));form.addRow('Banter and jokes',self.banter)
        from .controller_qt import Controller
        self.crew=Controller(self,PageComboBox(),settings);self.output.face=self.crew.face
        from .crew_editor_qt import CrewEditor
        self.crew_editor=CrewEditor(self,crew_form)
        form.addRow(heading('Reply length'))
        self.verbosity_fields={}
        for key,title in [('verbosity','Written AI verbosity'),('speech_verbosity','Spoken reply verbosity')]:
            field=PageComboBox();field.addItems(['low','medium','high']);field.setCurrentText(profile.get(key,'medium'))
            self.verbosity_fields[key]=field;form.addRow(title,field)
        self.verbosity_note=WrappedNote('Written verbosity guides conversational AI within its performance budget.\nSpoken replies: Low 400, Medium 1200, High 2000 characters. Full reports stay in text. Alerts are unchanged.');form.addRow(self.verbosity_note)
        from .chatter_qt import ChatterFeed
        self.chatter=ChatterFeed(self,character_form,settings)   # started by the launcher, like the reactions
        form=memory_form
        form.addRow(heading('Advisors and memory'))
        self.understand=Switch('Understand new wordings: the AI picks which Nexus lookup answers you');self.understand.setChecked(settings['understand']);self.understand.toggled.connect(lambda on:self.remember_choice('understand',on));form.addRow(self.understand)
        self.model_tools=Switch('Allow up to 3 read-only advisors'); self.model_tools.setChecked(profile.get('tools')=='on'); form.addRow(self.model_tools)
        self.older_memory=Switch('Retrieve relevant older local conversations'); self.older_memory.setChecked(profile.get('memory')=='on'); form.addRow(self.older_memory)
        form=memory_form
        form.addRow(heading('Privacy'))
        self.private_conversation=Switch('Private mode (no history or retrieval)');self.private_conversation.setChecked(profile.get('private')=='on');form.addRow(self.private_conversation)
        self.memory_button=QPushButton('What Nexus remembers');self.memory_button.setToolTip('See, change or delete what Nexus keeps between sessions. It stays on this PC.');self.memory_button.clicked.connect(self.show_memory);form.addRow(self.memory_button)
        self.money_button=QPushButton('Money log');self.money_button.setToolTip('Every wallet change Nexus saw, and the trades and rewards you told it about. It stays on this PC.');self.money_button.clicked.connect(self.show_money);form.addRow(self.money_button)
        form=advanced_form
        form.addRow(heading('Search and resource protection'))
        self.advanced_preferences={}
        for key,caption in [('semantic','Local semantic reranking (Balanced/Quality)'),('vector','Persistent vector search (Quality)'),('adaptive','Adaptive RAM and CPU protection'),('gpu_guard','Sample NVIDIA GPU pressure (adaptive)')]:
            field=Switch(caption);field.setChecked(profile.get(key)=='on');form.addRow(field);self.advanced_preferences[key]=field
        form=ai_form
        form.addRow(heading('Performance'))
        self.performance=PageComboBox(); self.performance.addItems(['light','balanced','quality','deep','offline']); self.performance.setCurrentText(profile.get('performance','light')); form.addRow('Performance ceiling / manual mode',self.performance)
        self.everyday.model(form)
        form=ai_form
        form.addRow(heading('Generation limits'))
        from .inference_settings import OPTIONS,values
        saved_inference=values(profile);self.inference_fields={}
        for key,label in [('context_cap','Context ceiling (tokens)'),('generation_cap','Reply token ceiling')]:
            field=PageComboBox()
            for number in OPTIONS[key]:
                field.addItem('Profile default' if number==0 else str(number),number)
            field.setCurrentIndex(field.findData(saved_inference[key]));form.addRow(label,field);self.inference_fields[key]=field
        self.temperature=PageIntegerSpinBox();self.temperature.setRange(0,100);self.temperature.setSuffix('%')
        self.temperature.setValue(saved_inference['temperature_percent']);form.addRow('Temperature (variation)',self.temperature)
        self.inference_budget=WrappedNote('');form.addRow(self.inference_budget)
        for field in self.inference_fields.values():field.currentIndexChanged.connect(self.update_inference_budget)
        self.temperature.valueChanged.connect(self.update_inference_budget)
        self.performance.currentTextChanged.connect(self.update_inference_budget)
        self.update_inference_budget()
        form.addRow(Fold('Where do these limits apply?','Save applies to conversation and voice questions. Lower ceilings may omit evidence; diagnostics and structured drafts use their standard test/task budgets. Managed and adaptive policies can reduce these limits further.'))
        from .chatgpt_qt import PlanControls
        self.chatgpt=PlanControls(self,ai_form,DATA);cl.addWidget(self.chatgpt.line)
        form=hardware_form
        form.addRow(heading('Workload and memory'))
        from .model_policy import DEFAULTS as policy_defaults
        self.workload=PageComboBox();self.workload.addItems(['manual','gameplay','desktop']);self.workload.setCurrentText(profile.get('workload','manual'));form.addRow('Model selection policy',self.workload)
        self.dedicated_gpu=Switch('AI runs on its own GPU (not the one the game uses)');self.dedicated_gpu.setChecked(ai_own_gpu(profile));form.addRow(self.dedicated_gpu)
        form.addRow(Fold('What does its own GPU change?','Keeps the model loaded between questions and for as long as Star Citizen runs, and RAM/CPU protection no longer downgrades it while you play. Pin Ollama to that GPU first (see Set up local AI). Choose the light/balanced/quality profile under Local AI > Performance ceiling / manual mode.'))
        self.resource_fields={}
        for key,caption,lo,hi in [('ram_reserve','Reserve available RAM (GiB)',2,128),('vram_total','Selected GPU nominal VRAM (GiB)',1,128),('vram_reserve','Reserve GPU memory (GiB)',0,96),('cpu_threads','Managed inference CPU threads',1,32),('gpu_layers','GPU layers (-1 automatic, 0 CPU only)',-1,128)]:
            field=PageIntegerSpinBox();field.setRange(lo,hi);field.setValue(int(profile.get(key,policy_defaults[key])));form.addRow(caption,field);self.resource_fields[key]=field
        form.addRow(Fold('Is Nexus slow only while you play?','Windows Game Mode gives the game most of the processor and graphics card. If answers or speech only drag while Star Citizen runs, '
                         'try turning it off in Windows Settings > Gaming > Game Mode, and turn it back on if the game runs worse.'))
        form=hardware_form
        form.addRow(heading('Knowledge in memory'))
        from .ready_records_qt import MemoryKeeper
        self.memory_keeper=MemoryKeeper(self,form,settings)   # started by the launcher, like the reactions
        form.addRow(Fold('What does this change?','Answers from my records come sooner, because I unpack the records once and not again for every question. It takes about 450 MB of memory while Nexus is open. I also ask Windows not to move me out of memory when a game wants more, and let go when less than 2 GB is free. '
                         'The copy on your disk stays the real one, so nothing is lost if Nexus or the PC stops, and updates during play are used straight away.'))
        form.addRow(heading('GPU selection'))
        self.gpu_adapter=QLineEdit(profile.get('gpu_adapter',''));self.gpu_adapter.setMaxLength(64);form.addRow('WDDM adapter LUID (recheck after reboot)',self.gpu_adapter)
        self.hybrid=Switch('Allow CPU/hybrid in desktop mode');self.hybrid.setChecked(profile.get('hybrid')=='on');form.addRow(self.hybrid)
        self.gpu_bound=Switch('Ollama adapter independently verified');self.gpu_bound.setChecked(profile.get('gpu_bound')=='on');self.gpu_bound.setToolTip('Confirm only after independently verifying server-side Ollama device selection.');form.addRow(self.gpu_bound)
        self.gpu_adapter.textChanged.connect(lambda _:self.gpu_bound.setChecked(False))
        self.hardware_sample=None;self.hardware_sample_time=''
        self.gpu_picker=PageComboBox();self.gpu_picker.addItem('Refresh GPU inventory first',None)
        self.gpu_picker.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.gpu_picker.setMinimumContentsLength(16);self.gpu_picker.setEnabled(False)
        self.gpu_picker.activated.connect(self.select_gpu_adapter)
        form.addRow('Detected AI adapter',self.gpu_picker)
        refresh_gpu=QPushButton('Refresh hardware readings');refresh_gpu.clicked.connect(self.refresh_hardware)
        form.addRow(refresh_gpu);self.buttons.append(refresh_gpu)
        form.addRow(Fold('What does picking an adapter do?','Selection fills the intended adapter LUID and detected capacity for a new adapter. It does not change Ollama device affinity or the existing memory reserve. Reconfirm actual server placement after a restart or adapter change.'))
        copy_gpu=QPushButton('Copy reviewed Vulkan setup instructions');copy_gpu.clicked.connect(self.copy_vulkan_guidance)
        form.addRow(copy_gpu)
        probe_gpu=QPushButton('Probe selected model allocation (outside gameplay)');probe_gpu.clicked.connect(lambda:self.probe_gpu_allocation(from_settings=True))
        form.addRow(probe_gpu);self.buttons.append(probe_gpu)
        form.addRow(heading('Resource monitor'))
        self.hardware_monitor=Switch('Monitor resources every 30 seconds (session only)')
        form.addRow(self.hardware_monitor)
        self.hardware_monitor_status=WrappedNote('Resource monitor disabled.');form.addRow(self.hardware_monitor_status)
        self.hardware_sample_note=WrappedNote('No resource sample yet. Refresh hardware readings.');form.addRow(self.hardware_sample_note)
        self.hardware_system_note=WrappedNote('System CPU: unknown | Available RAM: unknown');form.addRow(self.hardware_system_note)
        self.gpu_cards=QWidget();self.gpu_cards.setObjectName('cardButtons');self.gpu_cards_layout=QVBoxLayout(self.gpu_cards);self.gpu_cards_layout.setContentsMargins(0,0,0,0)
        form.addRow(self.gpu_cards)
        form=hardware_form
        self.hardware_budget_note=WrappedNote('');form.addRow(self.hardware_budget_note)
        self.gpu_adapter.textChanged.connect(self.sync_gpu_picker)
        self.gpu_bound.toggled.connect(self.update_hardware_view)
        self.workload.currentTextChanged.connect(self.update_hardware_view)
        self.performance.currentTextChanged.connect(self.update_hardware_view)
        self.hybrid.toggled.connect(self.update_hardware_view)
        for field in self.resource_fields.values():field.valueChanged.connect(self.update_hardware_view)
        self.update_hardware_view()
        form=display_form
        form.addRow(heading('Colours'))
        from .theme import LOOKS,THEMES
        self.look_box=PageComboBox();self.theme_box=PageComboBox()
        for box,names,key in ((self.look_box,LOOKS,'look'),(self.theme_box,{k:v[0] for k,v in THEMES.items()},'theme')):
            for value,title in names.items():box.addItem(title,value)
            box.setCurrentIndex(max(0,box.findData(settings[key])));box.currentIndexChanged.connect(lambda _,box=box,key=key:(self.change_colours(self.theme_box.currentData(),self.look_box.currentData()),self.remember_choice(key,box.currentData())))
        form.addRow('Look',self.look_box);form.addRow('Colour theme',self.theme_box)
        form.addRow(WrappedNote('The change shows at once. Warnings keep their colours, and the live displays stay dark like a cockpit screen.'))
        form.addRow(heading('Display and text size'))
        form.addRow(WrappedNote('Standalone companion: nothing is put inside the game and no inputs are injected. The only window over it is the death screen (Settings > Voice).'))
        self.ui_font_size=PageIntegerSpinBox();self.ui_font_size.setRange(13,22);self.ui_font_size.setValue(settings['ui_font_size']);form.addRow('Interface text size (px)',self.ui_font_size)
        self.ui_font_size.valueChanged.connect(self.apply_ui_font)
        form.addRow('Motion',self.motion_box);form.addRow(WrappedNote('Motion applies at once. Reduced stops fades and moving effects; try it if your frame rate drops.'))
        self.everyday.display(form,heading)
        self.updater.rows(updates_form,heading);self.everyday.updates(updates_form,heading)
        self.apply_ui_font(self.ui_font_size.value())
        form=voice_form
        settings_note=WrappedNote('Windows speech uses the default device; optional neural speech supports selected output. Ctrl+Enter toggles recording within this app.');form.addRow(settings_note)
        settings_footer=QHBoxLayout();settings_footer.setContentsMargins(14,9,4,2);settings_layout.addLayout(settings_footer)
        self.settings_status=footer_note=QLabel('Save applies all sections.');footer_note.setWordWrap(True);settings_footer.addWidget(footer_note,1)
        self.save_settings_button=QPushButton('Save settings');self.save_settings_button.setProperty('primary',True);self.save_settings_button.clicked.connect(self.save_settings);settings_footer.addWidget(self.save_settings_button)
        from .event_sounds_qt import EventSounds
        self.event_sounds=EventSounds(self,voice_form,DATA,settings)
        diagnostics_page=QWidget();tabs.addTab(diagnostics_page,'Diagnostics');self.diagnostics_page=diagnostics_page
        diagnostics_layout=QVBoxLayout(diagnostics_page)
        self.diagnostics_splitter=QSplitter(Qt.Orientation.Vertical);self.diagnostics_splitter.setChildrenCollapsible(False);self.diagnostics_splitter.setHandleWidth(10)
        # Owner request 2026-12-20: a total % complete while knowledge downloads or is checked.
        self.knowledge_progress=QProgressBar();self.knowledge_progress.setRange(0,100);self.knowledge_progress.setTextVisible(True)
        self.knowledge_progress.setAccessibleName('Knowledge download progress');self.knowledge_progress.hide()
        diagnostics_layout.addWidget(self.diagnostics_splitter,1)
        # One results log for Diagnostics and Knowledge: it moves to whichever of the two tabs you open.
        self.diagnostics_log=QWidget();log_layout=QVBoxLayout(self.diagnostics_log);log_layout.setContentsMargins(0,0,0,0)
        log_layout.addWidget(self.knowledge_progress)
        self.diagnostics=BoundedOutput();self.diagnostics.setReadOnly(True);self.diagnostics.setPlaceholderText('Results show up here.');self.diagnostics.setMinimumHeight(300);log_layout.addWidget(self.diagnostics,1)
        if self.everyday.hide.isChecked():self.everyday.cover(True)
        self.diagnostics_splitter.addWidget(self.diagnostics_log)
        diag=QWidget();self.diagnostics_actions=QScrollArea();self.diagnostics_actions.setWidgetResizable(True);self.diagnostics_actions.setWidget(diag)
        self.diagnostics_actions.setMinimumHeight(90);self.diagnostics_splitter.addWidget(self.diagnostics_actions);dl=card_page(diag)
        self.diagnostics_splitter.setStretchFactor(0,3);self.diagnostics_splitter.setStretchFactor(1,2)
        self.diagnostics_splitter.setSizes([420,240])
        self.knowledge_dashboard=None
        dl.addWidget(heading('Testing and reports'))
        self.self_test_button=button(dl,'Run self-test',self.run_self_test,False)
        self.self_test_button.setToolTip('Ollama and GPU, a real chat answer, knowledge database, speech, telemetry and actions. Pass or fail with timings. Works while other jobs run.')
        self.answer_check_button=button(dl,'Check answers',self.run_answer_check,False)
        self.answer_check_button.setToolTip('Asks Nexus about 40 common questions and grades the replies: right records, right answer, no invented ships. Press again to stop. Your chat history is not touched.')
        self.voice_check_button=button(dl,'Long voice check (about 5 hours, by itself)',self.run_voice_check,False)
        self.voice_check_button.setToolTip('A few hundred questions and commands, read by the Windows voice without sound and heard by Whisper, to find what Nexus mishears or does not take. No game action is sent. Press again to stop.')
        self.playtest_button=button(dl,'Play-test checklist (in game)',self.open_playtest)
        button(dl,'Voice timings (where the delay is, last 20 voice answers)',self.show_voice_timings,False)
        from .perf_record_qt import Recorder as PerfRecorder
        self.performance_record=PerfRecorder(self,DATA,on=settings['performance_record']);dl.addWidget(self.performance_record.switch)
        self.report_bug_button=button(dl,'Report bug (Ctrl+Shift+B)',lambda:self.open_bug_report(),False)
        self.report_bug_button.setToolTip('Save a scrubbed report with recent telemetry and diagnostics. The passphrase is never included.')
        dl.addWidget(heading('Game files and updates'))
        from .starstrings_qt import Controls as StarStringsControls
        self.starstrings=StarStringsControls(self,dl,button)
        from . import patch_day_qt
        button(dl,'Patch-day helper (after a game update)',lambda:patch_day_qt.open_helper(self))
        patch_day_qt.schedule_notice(self)
        # Owner request 2026-12-20: knowledge downloads, sync and updates get their own tab (index 4, after Diagnostics,
        # so the fixed tab indices used elsewhere still hold). Results show in the shared log above the buttons.
        self.knowledge_page=QWidget();tabs.addTab(self.knowledge_page,'Knowledge');knowledge_layout=QVBoxLayout(self.knowledge_page)
        self.knowledge_splitter=QSplitter(Qt.Orientation.Vertical);self.knowledge_splitter.setChildrenCollapsible(False);self.knowledge_splitter.setHandleWidth(10)
        knowledge_layout.addWidget(self.knowledge_splitter,1)
        kn=QWidget();self.knowledge_actions=QScrollArea();self.knowledge_actions.setWidgetResizable(True);self.knowledge_actions.setWidget(kn)
        self.knowledge_actions.setMinimumHeight(330);self.knowledge_splitter.addWidget(self.knowledge_actions);kl=card_page(kn)
        self.knowledge_splitter.setStretchFactor(0,3);self.knowledge_splitter.setStretchFactor(1,2)
        tabs.currentChanged.connect(self.place_diagnostics_log)
        kl.addWidget(heading('Your knowledge'))
        self.knowledge_tracker=QProgressBar();self.knowledge_tracker.setRange(0,100);self.knowledge_tracker.setFormat('%p% downloaded');kl.addWidget(self.knowledge_tracker)
        self.knowledge_tracker_note=QLabel();self.knowledge_tracker_note.setWordWrap(True);self.knowledge_tracker_note.setTextFormat(Qt.TextFormat.PlainText);kl.addWidget(self.knowledge_tracker_note)
        button(kl,'Update all knowledge (internet)',self.read_game_stats).setToolTip('The Wiki, your own game files and StarStrings.')
        tabs.currentChanged.connect(self.show_knowledge_tracker)
        kl.addWidget(heading('Downloads and sync'))
        button(kl,'Knowledge dashboard',self.open_knowledge_dashboard)
        button(dl,'Guided setup / readiness checklist',self.show_setup)
        button(kl,'Download or refresh the Wiki records (internet)',self.bootstrap_knowledge)
        # Owner request 2026-12-20: download the knowledge base if missing and refresh it at launch (knowledge_autoupdate).
        self.knowledge_launch=Switch('Download the knowledge base if missing and update it when Nexus opens (internet: Star Citizen Wiki)')
        self.knowledge_launch.setChecked(self.knowledge_sync_settings.value('launch_update','yes')=='yes')
        self.knowledge_launch.toggled.connect(self.configure_knowledge_launch);kl.addWidget(self.knowledge_launch)
        self.knowledge_background=Switch('Keep knowledge up to date in the background while Nexus is open (internet: public Wiki and UEX)')
        self.knowledge_background.clicked.connect(lambda on:self.enable_knowledge_sync() if on else self.disable_knowledge_sync());kl.addWidget(self.knowledge_background)
        button(kl,'What is saved, and what is next',self.knowledge_sync_status)
        button(kl,'Saved patch notes',self.patch_note_status)
        dl.addWidget(heading('Health and releases'))
        button(dl,'Refresh diagnostics',self.check_health)
        button(dl,'Export privacy-minimal diagnostics',self.export_diagnostics)
        button(dl,'Open official release page',self.open_release_page)
        kl.addWidget(heading('Snapshots and category updates'))
        button(kl.more(),'Preview a knowledge file (no changes)',self.preview_snapshot)
        button(kl.more(),'Replace knowledge from a file (backs up first)',self.verified_import)
        button(kl.more(),'Replace knowledge from a web address (internet)',self.download_knowledge)
        dl.addWidget(heading('Local AI and timing'))
        button(dl,'Check selected local model',self.check_model)
        self.inference_tracking=Switch('Track final AI request timings (session only, no prompt or reply text)')
        self.inference_tracking.setEnabled(not self.private_conversation.isChecked())
        self.inference_tracking.toggled.connect(self.inference_session.configure)
        self.inference_tracking.setChecked(settings['inference_timings'] and not self.private_conversation.isChecked())
        self.inference_tracking.clicked.connect(lambda on: self.remember_choice('inference_timings',on))   # clicks only: private mode's own off is not a choice
        self.private_conversation.toggled.connect(self.update_inference_privacy);self.private_conversation.toggled.connect(self.chatgpt.private_changed)
        self.private_conversation.toggled.connect(lambda enabled: self.session_memory.forget() if enabled else None)
        self.reputation.private=self.session_memory.lasting.private=self.money.log.private=self.private_conversation.isChecked()
        self.private_conversation.toggled.connect(lambda enabled: setattr(self.money.log,'private',bool(enabled)))
        self.private_conversation.toggled.connect(lambda enabled: self.talk.forget() if enabled else None)
        self.private_conversation.toggled.connect(lambda enabled: setattr(self.session_memory.lasting,'private',bool(enabled)))
        self.private_conversation.toggled.connect(lambda enabled: setattr(self.reputation,'private',bool(enabled)))
        self.private_conversation.toggled.connect(lambda enabled: self.mission_ledger.privacy_on() if enabled else None)
        from .achievements_qt import Awards
        self.awards = Awards(self, DATA/'achievements.sqlite3', achievement_button)
        dl.addWidget(self.inference_tracking)
        button(dl,'Show session AI latency summary',self.show_inference_timings)
        button(dl,'Clear session AI timings',self.clear_inference_timings,False)
        button(kl.more(),'Save category checksums',self.export_manifest)
        button(kl.more(),'Preview an update file (no changes)',self.preview_delta)
        button(kl.more(),'Apply an update file',self.verified_delta)
        button(kl.more(),'Apply an update file when idle',self.queue_delta)
        button(kl.more(),'Cancel the waiting update file',self.cancel_delta)
        button(kl.more(),'Undo the last update file',self.rollback_knowledge)
        button(kl,'Update history',lambda:self.run_command('/update-history'))
        kl.addWidget(heading('Indexes and Wiki data'))
        button(kl.more(),'Save a goods or lore index (internet)',self.export_metadata_index)
        button(kl.more(),'Add the built-in creature and NPC names',self.install_lifeform_starter)
        button(kl.more(),'Save creature and NPC lists to a file (internet)',self.export_lifeform_index)
        button(kl.more(),'Which Wiki details are saved',self.provider_detail_coverage)
        button(kl.more(),'Save chosen Wiki details to a file (internet)',self.export_provider_details)
        button(kl.more(),'Save the next missing details to a file (internet)',lambda:self.export_provider_details(next_batch=True))
        button(kl,'Test the Wiki and UEX connection (internet)',self.probe_providers)
        self.patch_schedule=Switch('Check provider patch periodically while app is open (session only)'); kl.addWidget(self.patch_schedule)
        self.patch_interval=PageIntegerSpinBox(); self.patch_interval.setRange(1,168); self.patch_interval.setValue(24); self.patch_interval.setSuffix(' hours'); kl.addWidget(self.patch_interval)
        self.patch_timer=QTimer(self); self.patch_timer.setInterval(60000); self.patch_timer.timeout.connect(self.scheduled_patch_check); self.next_patch_check=0.0
        self.patch_schedule.toggled.connect(self.toggle_patch_schedule)
        button(kl.more(),'Save a Wiki category update to a file (internet)',self.export_wiki_update)
        kl.addWidget(heading('Scheduled updates'))
        button(kl.more(),'Schedule one Wiki download (internet)',self.schedule_acquisition)
        button(kl.more(),'Repeat a Wiki download (internet)',lambda:self.schedule_acquisition(recurring=True))
        button(kl.more(),'Repeat and add new patch records (internet)',lambda:self.schedule_acquisition(recurring=True,automatic_apply=True))
        button(kl.more(),'Cancel the Wiki schedule',self.cancel_acquisition)
        button(kl.more(),'Repeat a UEX price update (internet)',self.schedule_market)
        button(kl.more(),'Repeat UEX updates for all goods (internet)',lambda:self.schedule_market(catalog=True))
        button(kl.more(),'Cancel the UEX schedule',self.cancel_market)
        kl.addWidget(heading('Market alerts and sync presets'))
        button(kl,'Turn on trade alerts',self.configure_trade_alerts)
        button(kl,'Turn off trade alerts',self.stop_trade_alerts,False)
        button(kl,'Turn on price alerts',self.configure_price_alerts)
        button(kl,'Turn off price alerts',self.stop_price_alerts,False)
        button(kl.more(),'Save my schedules',self.save_sync_presets)
        button(kl.more(),'Resume my saved schedules',self.resume_sync_presets)
        button(kl.more(),'Forget my saved schedules',self.forget_sync_presets)
        kl.addWidget(heading('Patch and data quality'))
        button(kl,"Check the Wiki's game version (internet)",self.discover_patch)
        button(kl.more(),'Test one Wiki category (internet)',self.check_wiki_provider)
        button(kl,'Load ship and part stats from a file',self.load_stats_file)
        button(kl.more(),'Compare a records file with mine',self.propose_local_source)
        button(kl.more(),'Compare a lore file with mine',self.propose_local_archive)
        button(kl,'Check the quality of my records',self.audit_knowledge)
        button(kl.more(),'What is missing for one patch',self.show_knowledge_gaps)
        button(kl.more(),'Save missing patch records to a file (internet)',self.export_patch_reconciliation)
        button(kl.more(),'Save a duplicate clean-up to a file',self.export_reconciliation)
        planner=QWidget(); planner_scroll=QScrollArea();planner_scroll.setWidgetResizable(True);planner_scroll.setWidget(planner);tabs.addTab(planner_scroll,'Planner');pl=card_page(planner)
        self.plan_kind=PageComboBox()
        from .planner_catalog import ENTRIES, CATEGORIES, EFFECTS, search as search_planner
        self.plan_examples=[(e.title,e.verb,e.example) for e in ENTRIES]
        pl.addRow(heading('Find a planner command'))
        self.plan_search=QLineEdit(); self.plan_search.setPlaceholderText('Search operations, e.g. shield, mission, /joint'); self.plan_search.setMaxLength(100); pl.addRow('Search',self.plan_search)
        self.plan_category=PageComboBox(); self.plan_category.addItem('All categories',''); self.plan_category.addItems(CATEGORIES); pl.addRow('Category',self.plan_category)
        self.plan_filter_effect=PageComboBox(); self.plan_filter_effect.addItem('All operation types',''); self.plan_filter_effect.addItems(EFFECTS); pl.addRow('Filter operation type',self.plan_filter_effect)
        self.plan_count=QLabel();pl.addRow('Matches',self.plan_count)
        pl.addRow('Advisor',self.plan_kind)
        pl.addRow(heading('Command details'))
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
        planner_actions=pl
        guided_button=QPushButton('Create simple expedition with guided fields');guided_button.clicked.connect(self.guided_expedition);planner_actions.addWidget(guided_button);self.buttons.append(guided_button)
        multi_button=QPushButton('Open multi-leg expedition editor');multi_button.clicked.connect(self.edit_expedition_graph);planner_actions.addWidget(multi_button);self.buttons.append(multi_button)
        draft_button=QPushButton('Draft expedition from description (local AI)');draft_button.clicked.connect(self.draft_expedition);planner_actions.addWidget(draft_button);self.buttons.append(draft_button)
        crew_button=QPushButton('Open crew skills and role editor');crew_button.clicked.connect(self.edit_crew_graph);planner_actions.addWidget(crew_button);self.buttons.append(crew_button)
        form_button=QPushButton('Open graphical planner form');form_button.clicked.connect(self.edit_native_planner_form);planner_actions.addWidget(form_button);self.buttons.append(form_button)
        scenario_button=QPushButton('Edit structured scenario / example');scenario_button.clicked.connect(self.edit_planner_scenario);planner_actions.addWidget(scenario_button);self.buttons.append(scenario_button)
        plan_button=QPushButton('Run planner command'); plan_button.clicked.connect(self.run_selected_plan); planner_actions.addWidget(plan_button); self.buttons.append(plan_button)
        editor_button=QPushButton('Open graphical loadout editor'); editor_button.clicked.connect(self.open_loadout_editor); planner_actions.addWidget(editor_button); self.buttons.append(editor_button)
        recursive_button=QPushButton('Open recursive equipment editor'); recursive_button.clicked.connect(self.open_recursive_editor); planner_actions.addWidget(recursive_button); self.buttons.append(recursive_button)
        dash=QWidget();dash_scroll=QScrollArea();dash_scroll.setWidgetResizable(True);dash_scroll.setWidget(dash);tabs.addTab(dash_scroll,'Dashboards');d=card_page(dash)
        d.addWidget(heading('Ship and mission dashboards'))
        button(d,'Ship status',self.open_ship_status,False)
        self.dashboard_kind=PageComboBox(); self.dashboard_kind.addItems(['Missions','Engineering','Pledges','Fleet','Knowledge','Loadout comparisons','Custom configurations','Crew readiness','Crew objectives','Knowledge freshness','Market freshness']); d.addWidget(self.dashboard_kind)
        self.dashboard_table=QTableWidget(0,0); self.dashboard_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers); self.dashboard_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive); d.addWidget(self.dashboard_table)
        self.dashboard_search=QLineEdit();self.dashboard_search.setMaxLength(100);self.dashboard_search.setPlaceholderText('Search loaded dashboard rows');d.addWidget(self.dashboard_search)
        self.dashboard_count=QLabel('No rows loaded');d.addWidget(self.dashboard_count)
        self.dashboard_generation=0
        self.dashboard_search.textChanged.connect(self.filter_dashboard)
        self.dashboard_status=QLabel('Local records only. Refresh after changes; use Planner for other record edits.');self.dashboard_status.setWordWrap(True);d.addWidget(self.dashboard_status)
        self.dashboard_kind.currentTextChanged.connect(self.clear_dashboard)
        self.dashboard_table.setMinimumHeight(240)
        button(d,'Refresh',self.refresh_dashboard).setToolTip('Loads the chosen dashboard again.')
        button(d,'Add a mission',self.add_dashboard_mission)
        button(d,'Compare what my activities earn',self.compare_activity_earnings)
        button(d,'Command board',self.show_operation_board)
        button(d,'Preflight check',lambda:self.run_command('/operation-preflight'))
        button(d,'Expedition progress',self.show_saved_expedition)
        button(d,'Change the mission state',self.change_dashboard_mission)
        d.addWidget(heading('Backups and recovery'))
        button(d,'Back up my data',self.backup_database).setToolTip('A full copy of the local database.')
        button(d,'Save my settings to a file',self.backup_portable_settings)
        button(d.more(),'Recover settings to a new file',self.recover_portable_settings)
        button(d,'Restore my data from a backup',self.restore_database)
        button(d,'Check a backup',self.inspect_backup)
        button(d.more(),'Save a checked recovery copy',self.export_recovery_copy)
        self.integrity_schedule=Switch('Check database integrity every 30 minutes when idle (session only)');d.addWidget(self.integrity_schedule)
        self.integrity_timer=QTimer(self);self.integrity_timer.setInterval(60000);self.integrity_timer.timeout.connect(self.scheduled_integrity_check);self.next_integrity_check=0.0
        self.integrity_schedule.toggled.connect(self.toggle_integrity_schedule)
        d.addWidget(heading('Crew and resources'))
        button(d,'Crew briefing',lambda:self.run_command('/crew-operation-briefing'))
        button(d,'What Nexus is using now',self.show_performance)
        self.resource_monitor_enabled=Switch('Monitor gameplay resources every 30 seconds (session only)');d.addWidget(self.resource_monitor_enabled)
        self.resource_monitor_enabled.toggled.connect(self.toggle_resource_monitor)
        self.hardware_monitor.toggled.connect(self.resource_monitor_enabled.setChecked)
        self.resource_monitor_enabled.toggled.connect(self.hardware_monitor.setChecked)
        self.resource_status=QLabel('Resource monitor disabled.');self.resource_status.setWordWrap(True);d.addWidget(self.resource_status)
        button(d,'Resource use this session',self.show_resource_summary)
        d.addWidget(heading('GPU and model management'))
        button(d,'Is the AI model on the graphics card?',self.show_model_residency)
        button(d.more(),'Test which graphics card the model uses',self.probe_gpu_allocation)
        button(d,'List my graphics cards',self.show_wddm)
        button(d.more(),'Set up a graphics card for the AI',self.prepare_gpu_settings)
        button(d.more(),'Copy the Vulkan setup steps',self.copy_vulkan_guidance)
        button(d.more(),'Load the model for one minute',lambda:self.model_lifecycle(True))
        button(d.more(),'Unload the model',lambda:self.model_lifecycle(False))
        d.addWidget(heading('Benchmarks and indexes'))
        button(d.more(),'Compare the speed of my models',self.compare_local_models)
        button(d.more(),'Test the AI answers',self.evaluate_local_model)
        button(d.more(),'Longer AI test',self.run_diagnostic_session)
        button(d.more(),'Test finding and answering',self.evaluate_retrieval_pipeline)
        button(d.more(),'Test the search speed',self.benchmark_retrieval)
        button(d.more(),'Database stress test',self.benchmark_synthetic)
        button(d.more(),'Long search stress test',self.benchmark_soak)
        button(d.more(),'Meaning search: status',self.show_vector_status)
        button(d.more(),'Meaning search: build the next 120',self.build_vectors)
        button(d.more(),'Meaning search: clear',self.clear_vectors)
        from .voice_training import PHRASES
        training=QWidget(); training_scroll=QScrollArea();training_scroll.setWidgetResizable(True);training_scroll.setWidget(training);tabs.addTab(training_scroll,'Voice Training'); tl=card_page(training)
        tl.addWidget(heading('Vocabulary'))
        training_help=QLabel('Local voice practice. Select your microphone and complete local Whisper model in Settings. Compare results in quiet conditions and with normal game audio. Training recordings are never submitted as questions.');training_help.setWordWrap(True);tl.addWidget(training_help)
        self.training_phrase=PageComboBox();self.training_phrase.addItems(PHRASES);tl.addWidget(self.training_phrase)
        self.voice_hints=Switch('Use reviewed game vocabulary hints this session (online hearing sends these before typed review)');tl.addWidget(self.voice_hints)
        button(tl,'Add vocabulary from local knowledge',self.add_voice_vocabulary)
        button(tl,'Clear selected vocabulary',self.clear_voice_vocabulary)
        self.vocabulary_status=QLabel('Optional built-in game terms; no additional selected terms.');self.vocabulary_status.setWordWrap(True);tl.addWidget(self.vocabulary_status)
        self.voice_corrections=Switch('Suggest reviewed text corrections (never auto-submit)');tl.addWidget(self.voice_corrections)
        tl.addWidget(heading('Corrections and profiles'))
        button(tl,'Add transcription correction',self.add_voice_correction)
        button(tl,'Review / remove correction',self.remove_voice_correction)
        self.voice_learning=Switch('Offer learning from manually edited voice transcripts (never auto-submit)');tl.addWidget(self.voice_learning)
        button(tl,'Review latest training correction candidate',self.review_training_candidate)
        self.voice_profile_status=QLabel('Unsaved session profile. No correction rules.');self.voice_profile_status.setWordWrap(True);tl.addWidget(self.voice_profile_status)
        button(tl,'Save voice profile',self.save_voice_profile)
        button(tl,'Load voice profile',self.load_voice_profile)
        button(tl,'Delete voice profile',self.delete_voice_profile)
        tl.addWidget(heading('Microphone and wake phrase'))
        button(tl,'Measure ambient noise (5 seconds)',self.start_noise_calibration)
        button(tl,'Clear ambient baseline',self.clear_noise_calibration)
        self.noise_status=QLabel('No ambient baseline. Remain silent during calibration.');self.noise_status.setWordWrap(True);tl.addWidget(self.noise_status)
        self.voice_adaptive=Switch('Optional digital microphone gain (matching ambient baseline required; review voice questions)');tl.addWidget(self.voice_adaptive)
        self.wake_environment=PageComboBox();self.wake_environment.addItems(['quiet','gameplay']);tl.addWidget(self.wake_environment)
        button(tl,'Test wake phrase (say it once, up to 60s)',lambda:self.start_wake_trial(True))
        button(tl,'Test false activation (do not say phrase, 60s)',lambda:self.start_wake_trial(False))
        button(tl,'Cancel wake test',self.cancel_wake_trial,False)
        button(tl,'Reset wake test statistics',self.reset_wake_trials)
        self.wake_training_status=QLabel('No completed wake trials. Uses Windows default microphone and current wake phrase.');self.wake_training_status.setWordWrap(True);tl.addWidget(self.wake_training_status)
        tl.addWidget(heading('Recording practice'))
        button(tl,'Start training recording',self.start_voice_training)
        button(tl,'Stop and score recording',self.finish_voice_training,False)
        button(tl,'Cancel training recording',self.cancel_voice_training,False)
        self.training_result=BoundedOutput();self.training_result.setReadOnly(True);tl.addWidget(self.training_result)
        from .hangar_qt import Hangar
        self.hangar=Hangar(self);self.loadout_page=self.hangar.fit
        tabs.insertTab(5,self.hangar,'Loadout')
        from .outfit_qt import OutfitPage
        self.outfit_page=OutfitPage(self);tabs.insertTab(6,self.outfit_page,'Outfit')
        from .model_view_qt import ModelPage
        self.model_page=ModelPage(self);tabs.insertTab(7,self.model_page,'3D view')
        from .fps_tuner_qt import PerformancePage
        self.performance_page=PerformancePage(self,DATA,heading);performance_scroll=QScrollArea();performance_scroll.setWidgetResizable(True);performance_scroll.setWidget(self.performance_page);tabs.addTab(performance_scroll,'Performance')
        self.tabs=tabs;self.wide=None   # None until everything that arrange() moves is there
        tabs.currentChanged.connect(lambda _:self.fold_glance());self.settings_tab=settings_tab
        from .settings_qt import Rail
        self.rail=Rail(tabs,self.brand_box);frame.insertWidget(0,self.rail)
        self.tray=None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray=QSystemTrayIcon(app_icon.icon(),self);self.tray.setToolTip('Nexus')
            menu=QMenu(self); self.tray_menu=menu; show=menu.addAction('Show co-pilot'); show.triggered.connect(self.showNormal)
            hide=menu.addAction('Hide to tray'); hide.triggered.connect(self.hide_to_tray)
            wake_voice=menu.addAction('Arm background wake conversation (10 min)');wake_voice.triggered.connect(self.start_background_conversation)
            copilot=menu.addAction('Co-pilot mode');self.copilot_tray_action=copilot;copilot.setCheckable(True);copilot.toggled.connect(self.copilot_button.setChecked);self.copilot_button.toggled.connect(copilot.setChecked)
            stop_voice=menu.addAction('Disarm microphone');stop_voice.triggered.connect(self.disarm_conversation)
            stop_audio=menu.addAction('Interrupt AI speech');stop_audio.triggered.connect(self.interrupt_voice_reply)
            quit_action=menu.addAction('Exit'); quit_action.triggered.connect(self.close)
            self.tray.setContextMenu(menu); self.tray.activated.connect(lambda reason:self.showNormal() if reason==QSystemTrayIcon.ActivationReason.Trigger else None); self.tray.show()
        self.apply_sync_default();self.show_sync_choice()
        if self.sync_enabled():self.knowledge_sync_timer.start()
        self.side_text.watch()
        self.wide=False;self.restore_window_placement();self.arrange()
        self.output.appendPlainText('Type a question below, or use your voice. /help lists commands. Knowledge updates when Nexus opens (switch in the Knowledge tab).')

    def load_colours(self):
        from . import theme
        from .settings_qt import style as settings_style
        light=self.look=='light' or self.look=='windows' and QApplication.styleHints().colorScheme()==Qt.ColorScheme.Light
        theme.apply(self.theme,light);self.base_style=theme.stylesheet(13)+settings_style()
    def windows_look_changed(self,_):
        if self.look=='windows' and not self.closing:self.change_colours(self.theme,self.look)
    def change_colours(self,theme,look):
        """A new theme or look, at once: the stylesheet, and everything that draws itself."""
        self.theme,self.look=theme,look;self.load_colours();self.apply_ui_font(self.ui_font_size.value());self.glance.recolour();self.core_mark.recolour();self.chatgpt.show()
        for widget in self.findChildren(QWidget):
            if hasattr(widget,'backdrop'):widget.backdrop=None      # a live display keeps its background as a picture
            widget.update()
    def apply_ui_font(self,size):
        self.setStyleSheet(self.base_style.replace('font-size: 13px;',f'font-size: {size}px;'))

    def patch_note_status(self):
        from .patch_notes import report
        self.run_job(lambda:report(self.kb),self.diagnostics.setPlainText)
    def open_release_page(self):
        from .release import RELEASE_PAGE
        QDesktopServices.openUrl(QUrl(RELEASE_PAGE))

    def open_knowledge_dashboard(self):
        from .knowledge_dashboard import Dashboard
        if self.knowledge_dashboard is None:
            self.knowledge_dashboard=Dashboard(self)
        panel=self.knowledge_dashboard
        panel.show()
        panel.raise_()
        panel.refresh()

    def knowledge_sync_status(self):
        from .knowledge_sync import status,TARGETS,next_target,cadence,freshness_label
        enabled=self.sync_enabled()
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
            history.append(f'{target}: {state}'+(f' at {eastern.stamp(stamp)} ET' if 0<stamp<=now else '')+f'; interval {cadence(target)//60} min; '+('due' if due<=now else f'next attempt in {(due-now+59)//60} min')+f'; {evidence}; last successful scope: {scope or "not recorded"}'+(f' ({(now-success)//60} min ago)' if 0<success<=now else ''))
        self.run_job(lambda:f'Automatic sync: {"enabled" if enabled else "disabled"}; next eligible target: {next_label}.\nLast observed Wiki default: {provider_version or "unknown"}'+(f' ({(now-provider_stamp)//60} min ago)' if 0<provider_stamp<=now else '')+'; not verified player build.\n'+status(self.kb)+'\n\nRecent target outcomes:\n'+'\n'.join(history),self.diagnostics.setPlainText)
    def sync_number(self,key):
        try:return max(0,int(self.knowledge_sync_settings.value(key,0)))
        except (TypeError,ValueError):return 0
    def enable_knowledge_sync(self):
        if QMessageBox.question(self,'Enable persistent synchronization?',
                'While Nexus is open and not answering a question, periodically contact public Wiki and UEX sources. Import validated records, lore detail batches and market reports. Consent persists across app restarts until disabled. No game or audio access. Continue?',
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:self.show_sync_choice();return
        self.knowledge_sync_settings.setValue('enabled','yes')
        self.knowledge_sync_settings.setValue('due',0)
        self.knowledge_sync_settings.sync()
        self.knowledge_sync_timer.start();self.show_sync_choice()
        self.diagnostics.setPlainText('Automatic knowledge sync enabled; first target starts when idle.')
    def disable_knowledge_sync(self):
        self.knowledge_sync_settings.setValue('enabled','no')
        self.knowledge_sync_settings.sync()
        self.knowledge_sync_timer.stop();self.show_sync_choice()
        self.diagnostics.setPlainText('Automatic sync disabled. A running target will finish safely.')
    def show_sync_choice(self):
        self.knowledge_background.setChecked(self.sync_enabled())
    def sync_enabled(self):
        return self.knowledge_sync_settings.value('enabled','yes')=='yes'
    def apply_sync_default(self):
        """Owner request 2026-12-20: persistent automatic knowledge sync is on by default. Applied once, so an earlier
        "no" (the old default) turns on, while turning it off afterwards with the switch is kept."""
        if self.knowledge_sync_settings.value('sync_default_applied','no')=='yes':return
        self.knowledge_sync_settings.setValue('enabled','yes');self.knowledge_sync_settings.setValue('sync_default_applied','yes')
        self.knowledge_sync_settings.sync()
    def knowledge_sync_ready(self):
        """A sync target runs on its own worker (like the launch update), so co-pilot listening, telemetry and
        hiding to the tray do not hold it back; it waits only for a question, a recording or another knowledge job."""
        return not (self.closing or self.worker is not None or self.knowledge_worker is not None or self.pending_delta is not None
                    or self.capturing() or self.voice_worker is not None)
    def knowledge_sync_tick(self):
        if not self.knowledge_sync_ready():return False
        if not self.sync_enabled() or time.time()<self.sync_number('due'):return False
        from .knowledge_sync import TARGETS,step,DETAILS,detail_recovery,next_target,outcome_delay,outcome_kind,versioned_targets
        from .refresh_coordination import coordinated
        cursor=self.sync_number('cursor')%len(TARGETS)
        market_cursor=self.sync_number('market_cursor')
        selected=next_target({t:self.sync_number('due/'+t) for t in TARGETS},int(time.time()),cursor)
        if selected is None:return False
        cursor,target=selected
        result_cursor=[market_cursor]
        observed=['']
        detail_offset=self.sync_number('detail_offset/'+target)
        detail_probe=self.knowledge_sync_settings.value('detail_probe/'+target,'no')=='yes'
        saved_for=str(self.knowledge_sync_settings.value('success_scope/'+target,'') or '')[:80]
        self.diagnostics.appendPlainText(f'Automatic knowledge sync: checking {target}. Each source has its own schedule.')
        self.knowledge_progress.setRange(0,0)
        self.knowledge_progress.setFormat(f'Checking {target}')
        self.knowledge_progress.show()
        def work():
            def perform():
                report,result_cursor[0]=step(self.kb,target,market_cursor,detail_offset=detail_offset,detail_probe=detail_probe,version_observed=lambda version:observed.__setitem__(0,version),saved_for=saved_for)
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
                if target=='comm_links_details' and kind=='completed batch' and 'More indexed details pending.' in report:
                    # Keep passing a rejected ID until the remaining list wraps around to it.
                    self.knowledge_sync_settings.setValue('detail_offset/'+target,detail_offset)
                if kind=='failed':
                    self.diagnostics.appendPlainText('The batch was not confirmed. The next attempt checks one article at a time.')
            delay=outcome_delay(target,report)
            self.knowledge_sync_settings.setValue('due/'+target,now+delay)
            self.knowledge_sync_settings.setValue('due',int(time.time())+60)
            self.knowledge_sync_settings.sync()
            self.diagnostics.appendPlainText(f'Automatic sync target {target}:\n'+report[:4000])
            if kind in ('failed','deferred','no index','partial batch') or 'More indexed details pending.' in report:
                self.diagnostics.appendPlainText(f'{target}: next attempt in {(delay+59)//60} minutes when idle.')
            self.hide_knowledge_progress()
            self.show_knowledge_tracker()
        worker=Worker(work)
        worker.done.connect(lambda text:None if self.closing else finished(text))
        def ended():
            self.knowledge_worker=None;worker.deleteLater()
        worker.finished.connect(ended);self.knowledge_worker=worker
        worker.start();return True
    def place_diagnostics_log(self,index=None):
        """Move the shared results log (progress bar + output) into the Diagnostics or Knowledge tab, whichever is open."""
        page=self.tabs.widget(self.tabs.currentIndex() if index is None else index) if hasattr(self,'tabs') else None
        target=self.knowledge_splitter if page is self.knowledge_page else self.diagnostics_splitter if page is self.diagnostics_page else None
        if target is None or target.indexOf(self.diagnostics_log)==0:return
        target.insertWidget(0,self.diagnostics_log);self.size_split(target)
        self.diagnostics_log.setVisible(self.side_text.shown)   # moving it between tabs would show it again

    def show_knowledge_progress(self,value,caption='Knowledge download and check'):
        """Diagnostics bar: caption plus total % complete; value None leaves the bar unchanged."""
        if value is None or self.closing:return
        self.knowledge_progress.setValue(max(0,min(100,int(value))))
        self.knowledge_progress.setFormat(caption.replace('%','%%')+': total %p% complete');self.knowledge_progress.show()
    def hide_knowledge_progress(self):
        self.knowledge_progress.hide()
        self.knowledge_progress.setRange(0,100)
    def show_knowledge_tracker(self,*_):
        """The percent downloaded at the top of the Knowledge tab; counted only while that tab is open."""
        if self.closing or self.tabs.currentWidget() is not self.knowledge_page:return
        from .bootstrap_knowledge import TARGETS
        from .knowledge_progress import measure,describe
        value=lambda key:str(self.knowledge_sync_settings.value(key,'') or '')[:2000]
        succeeded={t for t in TARGETS if self.sync_number('success/'+t)}
        if value('launch_version'):   # an earlier full download, from before each set was noted
            succeeded|=set(TARGETS)-set(value('launch_failed').split(','))
        try:state=measure(self.kb,succeeded)
        except (OSError,sqlite3.Error):
            self.knowledge_tracker_note.setText('The knowledge database could not be read just now.');return
        self.knowledge_tracker.setValue(state['percent'])
        self.knowledge_tracker_note.setText(describe(state,self.sync_number('knowledge_checked'),automatic=self.knowledge_launch.isChecked()))
    def configure_knowledge_launch(self,enabled):
        self.knowledge_sync_settings.setValue('launch_update','yes' if enabled else 'no');self.knowledge_sync_settings.sync()
        self.show_knowledge_tracker()
    def auto_knowledge(self):
        """Launch: download the knowledge base if empty, else only the parts that can have changed (knowledge_autoupdate.plan).
        Own worker (like auto_whisper), so buttons and wake listening stay usable; closing stops it between categories."""
        if self.closing or not self.knowledge_launch.isChecked() or self.knowledge_worker is not None:return False
        import threading
        from . import knowledge_autoupdate
        from .refresh_coordination import coordinated
        seen=self.knowledge_seen();checked=self.sync_number('knowledge_checked')
        self.knowledge_cancel=cancel=threading.Event();result={}
        def work(report):
            def perform():
                result.update(knowledge_autoupdate.run(self.kb,cancel=cancel,progress=report,checked=checked,**seen))
                return result['report']
            return coordinated(self.kb,perform)
        worker=Worker(work,reports_progress=True)
        worker.progress.connect(self.auto_knowledge_progress)
        worker.done.connect(lambda text:self.auto_knowledge_done(dict(result) if result else dict(state='failed' if text.startswith('Operation failed') else 'deferred',version='',report=text)))
        def finished():
            self.knowledge_worker=None;self.knowledge_cancel=None;worker.deleteLater()
        worker.finished.connect(finished);self.knowledge_worker=worker
        worker.start();return True
    def knowledge_seen(self):
        """What earlier checks saved, so knowledge_autoupdate.run fetches only what is new."""
        from .knowledge_autoupdate import GAME
        value=lambda key,limit:str(self.knowledge_sync_settings.value(key,'') or '')[:limit]
        return dict(failed=tuple(value('launch_failed',2000).split(',')),archive_last=self.sync_number('launch_archive_last'),
                    last_version=value('launch_version',80),have={t:value('success_scope/'+t,80) for t in GAME})
    def remember_knowledge(self,result):
        from .knowledge_autoupdate import records
        saved=records(result,time.time()) if result else {}
        for key,value in saved.items():self.knowledge_sync_settings.setValue(key,value)
        if saved:self.knowledge_sync_settings.sync()
        self.show_knowledge_tracker()
    def auto_knowledge_progress(self,line):
        if self.closing:return
        line=str(line)[:300]
        if line.startswith('Updating knowledge base'):self.output.appendPlainText(line+' This runs in the background; Nexus stays usable.')
        from .knowledge_autoupdate import total_percent
        self.show_knowledge_progress(total_percent(line))
        self.diagnostics.appendPlainText(line)
    def auto_knowledge_done(self,result):
        if self.closing:return
        self.hide_knowledge_progress()
        from . import knowledge_autoupdate
        self.remember_knowledge(result)
        if result['state'] not in ('current','recent'):self.diagnostics.setPlainText(str(result['report'])[:20000])
        self.output.appendPlainText(knowledge_autoupdate.summary(result))
    def bootstrap_knowledge(self):
        """Manual Wiki acquisition on its own worker (owner request 2026-12-20), like auto_knowledge: other buttons stay
        usable, up to 3 categories download at once (bootstrap_knowledge.acquire) and closing stops it between categories."""
        import threading
        from .bootstrap_knowledge import acquire
        from .refresh_coordination import coordinated
        if self.knowledge_worker is not None:
            self.diagnostics.setPlainText('A knowledge update (at launch, automatic sync or a manual refresh) is still running; its progress is listed here. Try again when it finishes.');return False
        if QMessageBox.question(self,'Acquire knowledge?',
                'Contact the public Star Citizen Wiki to collect ships, locations, missions, every item category, creature/NPC indexes and the full Galactapedia lore. Validated categories are applied individually with rollback history. Existing records are retained. No model or game access. This can take time; run again to retry failed categories.',
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return False
        if self.closing or self.knowledge_worker is not None:return False
        started=eastern.clock(time.time())
        self.knowledge_cancel=cancel=threading.Event()
        def progress(line):
            if self.closing:return
            from .knowledge_autoupdate import total_percent
            self.show_knowledge_progress(total_percent(line))
            self.diagnostics.appendPlainText(str(line)[:300])
        def finished(report):
            if self.closing:return
            self.hide_knowledge_progress()
            if report.startswith('Operation failed:'):
                report+=('\nNo knowledge was changed. Check that this PC can open https://api.star-citizen.wiki in a browser '
                         '(firewall, VPN or antivirus HTTPS filtering can block it), then try again.')
            from .bootstrap_knowledge import TARGETS
            from .knowledge_autoupdate import succeeded
            for target in succeeded(report,TARGETS):self.knowledge_sync_settings.setValue('success/'+target,int(time.time()))
            self.knowledge_sync_settings.sync();self.show_knowledge_tracker()
            self.diagnostics.setPlainText(f'Knowledge acquisition (started {started}) finished.\n'+report)
        worker=Worker(lambda report:coordinated(self.kb,lambda:acquire(self.kb,progress=report,cancel=cancel)),reports_progress=True)
        worker.progress.connect(progress);worker.done.connect(finished)
        def ended():
            self.knowledge_worker=None;self.knowledge_cancel=None;worker.deleteLater()
        worker.finished.connect(ended);self.knowledge_worker=worker
        # Worker signals are queued to this thread, so the header below always precedes progress lines.
        self.show_knowledge_progress(0)
        self.diagnostics.setPlainText(f'Knowledge acquisition started at {started}. Up to 3 categories download at once; '
                                      'each is listed below as it finishes. This runs in the background, so the other buttons stay usable.')
        worker.start();return True
    def show_setup(self):
        from .setup import setup_steps
        from .release import VERSION
        model=self.model.text().strip(); performance=self.performance.currentText(); whisper=self.whisper_path.text().strip(); active=self.watcher is not None
        self.tabs.setCurrentIndex(3)
        def work():
            rows=setup_steps(self.kb,model,performance,whisper,active)
            return 'Nexus '+VERSION+' — setup checklist\n\n'+'\n\n'.join(name+': '+state for name,state in rows)+'\n\nNext: Knowledge → Import verified knowledge update; Settings → choose Offline or copy model setup command; Diagnostics → Check selected local model; Operations → optional game monitoring. Save settings after changes.'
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
            val,ok=QInputDialog.getText(self,'Add a mission',prompt)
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
        path,_=QFileDialog.getOpenFileName(self,'Trusted Nexus backup','','SQLite (*.sqlite)')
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

    def hardware_profile(self):
        # UI draft only. Inference reads saved database preferences independently.
        return {**{key:str(field.value()) for key,field in self.resource_fields.items()},
                'gpu_adapter':self.gpu_adapter.text().strip(),'gpu_bound':'on' if self.gpu_bound.isChecked() else 'off',
                'workload':self.workload.currentText(),'performance':self.performance.currentText(),
                'hybrid':'on' if self.hybrid.isChecked() else 'off'}

    def refresh_hardware(self):
        from .resource_monitor import collect
        if self.resource_worker is not None:
            self.hardware_sample_note.setText('Resource sample already in progress.');self.hardware_sample_note.fit_height();return
        if self.run_job(lambda:json.dumps(collect()),self.render_hardware_sample):
            self.hardware_sample_note.setText('Reading Windows hardware counters…');self.hardware_sample_note.fit_height()

    def render_hardware_sample(self,raw):
        from .resource_view import snapshot
        try:
            parsed=snapshot(json.loads(raw))
        except (ValueError,TypeError,KeyError,RecursionError):
            self.hardware_sample=None;self.hardware_sample_time=''
            self.hardware_sample_note.setText('Hardware readings unavailable. Refresh to try again; draft adapter unchanged.')
        else:
            self.hardware_sample=parsed;self.hardware_sample_time=eastern.clock(time.time(),True)
            self.hardware_sample_note.setText('Last observed at '+self.hardware_sample_time+' (Eastern time). Snapshot, not continuous GPU telemetry.')
        self.hardware_sample_note.fit_height()
        self.gpu_picker.clear();self.gpu_picker.addItem('Choose intended AI adapter',None)
        for row in (self.hardware_sample or {}).get('adapters',[]):
            if row['selectable']:
                self.gpu_picker.addItem(f"{row['name']} | {row['capacity_bytes']/1024**3:.2f} GiB | {row['adapter']}",row['adapter'])
        self.gpu_picker.setEnabled(self.gpu_picker.count()>1)
        self.sync_gpu_picker(self.gpu_adapter.text())

    def sync_gpu_picker(self,text):
        self.gpu_picker.setCurrentIndex(max(0,self.gpu_picker.findData(text.strip().lower())))
        self.update_hardware_view()

    def select_gpu_adapter(self,index):
        identity=self.gpu_picker.itemData(index)
        if not identity or self.hardware_sample is None:return
        rows=[r for r in self.hardware_sample['adapters'] if r['adapter']==identity and r['selectable']]
        if len(rows)!=1:return
        if self.gpu_adapter.text().strip().lower()!=identity:
            self.gpu_adapter.setText(identity)
            self.gpu_bound.setChecked(False)
            self.resource_fields['vram_total'].setValue(rows[0]['configured_gib'])
        self.update_hardware_view()

    def update_hardware_view(self,*_):
        from .resource_view import policy_view,gib,percentage
        sample=self.hardware_sample or {'adapters':[],'cpu_percent':None,'ram_bytes':None,'app_rss_bytes':None}
        view=policy_view(self.hardware_profile(),sample)
        self.hardware_system_note.setText(f"System CPU: {percentage(sample['cpu_percent'])} | Available RAM: {gib(sample['ram_bytes'])} | App memory: {gib(sample['app_rss_bytes'])}")
        self.hardware_system_note.fit_height()
        budget=(f"Draft profile ceiling: {view['mode'].title()} | Managed thread cap: {view['threads']} | GPU layers: {view['layers']}\n"
                f"Estimated RAM after reserve: {gib(view['ram_headroom'])}\n"
                f"Estimated selected GPU VRAM after reserve: {gib(view['gpu_headroom'])}")
        if view['warnings']:budget+='\n'+'\n'.join(view['warnings'])
        budget+='\nSave to apply draft settings. Actual model admission can be lower; no memory is reserved by the app.'
        self.hardware_budget_note.setText(budget);self.hardware_budget_note.fit_height()
        layout=self.gpu_cards_layout
        while layout.count():
            item=layout.takeAt(0)
            widget=item.widget()
            if widget:widget.hide();widget.setParent(None);widget.deleteLater()
        if not sample['adapters']:
            label=WrappedNote('No dedicated-memory GPU readings available.');label.setObjectName('cardNote');layout.addWidget(label);return
        for row in sample['adapters']:
            card=QGroupBox(row['name'].replace('&','&&'));card.setToolTip(row['adapter'])
            group=QVBoxLayout(card)
            role=view['role'] if row['adapter']==view['selected'] else 'Other detected adapter'
            if not row['selectable']:role+=' — below managed GPU selection minimum'
            group.addWidget(WrappedNote(role))
            used=row['dedicated_used_bytes'];total=row['capacity_bytes']
            if used is None:
                group.addWidget(WrappedNote(f"Dedicated VRAM: {gib(total)} total; usage unknown"))
            else:
                group.addWidget(WrappedNote(f"Dedicated VRAM: {gib(used)} used / {gib(total)} total; {gib(row['free_bytes'])} estimated free"))
                bar=QProgressBar();bar.setRange(0,100);bar.setValue(round(100*used/total))
                bar.setToolTip('Reported dedicated memory usage; not app-specific.');group.addWidget(bar)
            group.addWidget(WrappedNote('Busiest GPU engine: '+percentage(row['busiest_engine_percent'])))
            layout.addWidget(card)

    def set_resource_monitor_status(self,text):
        self.resource_status.setText(text)
        self.hardware_monitor_status.setText(text);self.hardware_monitor_status.fit_height()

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
        self.voice_status.setText('Vulkan setup instructions copied. No server settings changed.')

    def model_lifecycle(self,load):
        from .model_diagnostics import lifecycle
        model=self.model.text().strip()
        if QMessageBox.question(self,'Confirm model operation?',('Load may consume significant RAM/VRAM. ' if load else 'Unloading may interrupt another Ollama client. ')+'Use only your intended local model; verify cloud disabled. Continue?')!=QMessageBox.StandardButton.Yes:return
        profile=preferences(self.kb)
        try:ctx=Ollama(model,profile.get('performance','light')).configured(profile).performance[0] or None
        except (KeyError,ValueError):ctx=None
        self.memory_keeper.unloaded='' if load else model      # unloaded by hand: it stays away until it is used again
        self.run_job(lambda:json.dumps(lifecycle(model,load,num_ctx=ctx),indent=2),self.dashboard_status.setText)

    def update_inference_privacy(self,private):
        if private:
            self.inference_tracking.setChecked(False)
            self.inference_session.configure(False)
        self.inference_tracking.setEnabled(not private)
        if not private:self.inference_tracking.setChecked(load(self.settings_path)['inference_timings'])

    def show_inference_timings(self):
        self.tabs.setCurrentIndex(3)
        self.diagnostics.setPlainText(json.dumps(self.inference_session.report(),indent=2))

    def clear_inference_timings(self):
        self.inference_session.clear()
        self.show_inference_timings()

    def compare_local_models(self):
        from .model_diagnostics import benchmark_models
        if QMessageBox.question(self,'Benchmark local models?','Run only outside gameplay with Ollama cloud disabled and no other inference clients. Uses draft desktop admission limits and context caps; up to 16 synthetic requests, with release requested after each. No downloads. Continue?')!=QMessageBox.StandardButton.Yes:return
        draft={**self.hardware_profile(),**self.inference_preferences()}
        if self.run_job(lambda:json.dumps(benchmark_models(draft),indent=2),self.diagnostics.setPlainText):
            self.tabs.setCurrentIndex(3)
            self.diagnostics.setPlainText('Benchmarking admitted local models; large models may take time.')

    def probe_gpu_allocation(self,*,from_settings=False):
        from .model_diagnostics import probe_allocation
        model=self.model.text().strip()
        if QMessageBox.question(self,'Probe GPU allocation?','Run outside gameplay with an idle Ollama server, no other inference clients and cloud disabled. Loads one installed model (at most 8 GiB model file), measures adapter memory changes, then requests unload. Continue?')!=QMessageBox.StandardButton.Yes:return
        selected=self.gpu_adapter.text().strip()
        if not selected:
            self.dashboard_status.setText('Set up a graphics card for the AI first, then probe the selected adapter.')
            self.voice_status.setText('Select the intended AI adapter before probing.');return
        target=self.diagnostics.setPlainText if from_settings else self.dashboard_status.setText
        if self.run_job(lambda:json.dumps(probe_allocation(model,selected=selected),indent=2),target) and from_settings:
            self.tabs.setCurrentIndex(3);self.diagnostics.setPlainText('GPU allocation test running; the probe will request model release.')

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
        if QMessageBox.question(self,'Longer AI test?','Close the game and stop other Ollama clients. Verify cloud is disabled. Tests one installed model (maximum 8 GiB file) in Light or Balanced mode, measures local allocation, and requests unload. No player data. Continue?')!=QMessageBox.StandardButton.Yes:return
        self.run_job(lambda:json.dumps(run(model,mode),indent=2),self.dashboard_status.setText)

    def evaluate_local_model(self):
        from .model_diagnostics import run_local
        model=self.model.text().strip();mode=self.performance.currentText()
        if QMessageBox.question(self,'Run local AI diagnostic?','Four synthetic inference prompts may use significant CPU/GPU resources. Run outside gameplay. Verify Ollama cloud is disabled first. No player records used. Continue?')!=QMessageBox.StandardButton.Yes:return
        self.run_job(lambda:json.dumps(run_local(model,mode),indent=2),self.dashboard_status.setText)

    def toggle_resource_monitor(self,enabled):
        if self.closing:return
        self.resource_epoch+=1;self.resource_monitor.clear()
        if enabled:
            self.set_resource_monitor_status('Resource monitor enabled; waiting for an idle sample.')
            self.resource_timer.start();self.sample_resources()
        else:
            self.resource_timer.stop();self.set_resource_monitor_status('Resource monitor disabled. Last displayed snapshot is not live.')

    def sample_resources(self):
        if self.closing:return
        if not self.resource_monitor_enabled.isChecked() or self.resource_worker is not None or self.reminder_worker is not None or self.worker is not None or self.voice_in_use():return
        from .resource_monitor import collect
        worker=Worker(lambda:json.dumps(collect()))
        worker.resource_profile=preferences(self.kb);worker.resource_epoch=self.resource_epoch
        self.resource_worker=worker
        worker.done.connect(self.deliver_resource_sample,Qt.ConnectionType.QueuedConnection)
        worker.finished.connect(self.finish_resource_sample,Qt.ConnectionType.QueuedConnection)
        worker.start()

    @Slot(str)
    def deliver_resource_sample(self,text):
        worker=self.sender()
        if self.closing or worker is None or worker is not self.resource_worker or not self.resource_monitor_enabled.isChecked() or worker.resource_epoch!=self.resource_epoch:return
        profile=worker.resource_profile
        try:
            from .resource_view import snapshot
            from .resource_monitor import policy_key
            if policy_key(preferences(self.kb))!=policy_key(profile):
                self.resource_monitor.clear();self.set_resource_monitor_status('Saved policy changed; waiting for a fresh sample.');return
            raw=json.loads(text);sample=snapshot(raw)
            summary=self.resource_monitor.add(raw,profile)
            selected=profile.get('gpu_adapter','').lower()
            selected_gpu=next((g for g in sample['adapters'] if g['adapter']==selected),None)
            gpu_needed=profile.get('workload')=='gameplay' or (profile.get('workload')=='desktop'
                and not (profile.get('hybrid')=='on' and profile.get('gpu_layers')=='0'))
            incomplete=sample['cpu_percent'] is None or sample['ram_bytes'] is None or ((gpu_needed or profile.get('gpu_bound')=='on') and
                (profile.get('gpu_bound')!='on' or selected_gpu is None or selected_gpu['dedicated_used_bytes'] is None or selected_gpu['busiest_engine_percent'] is None))
            state=('normal','elevated','critical')[summary['level']]
            if incomplete and state=='normal':state='unknown (incomplete readings)'
            elif incomplete:state+=' (incomplete readings)'
            self.set_resource_monitor_status('Saved-policy pressure: '+state+'; '+(', '.join(summary['reasons']) or 'no observed threshold exceeded')+'; '+str(summary['samples'])+' retained samples.')
            self.render_hardware_sample(text)
        except (ValueError,TypeError,KeyError,RecursionError):
            self.set_resource_monitor_status('Resource sample unavailable.')
            self.render_hardware_sample('')

    @Slot()
    def finish_resource_sample(self):
        worker=self.sender()
        if worker is self.resource_worker:self.resource_worker=None
        if worker is not None:worker.deleteLater()

    def show_resource_summary(self):
        self.dashboard_status.setText(json.dumps(self.resource_monitor.summary(),indent=2))

    def show_performance(self):
        from .desktop_tools import performance_report
        self.run_job(performance_report,self.dashboard_status.setText)

    def apply_pack(self):
        """Fill Personality and Kokoro voice from the chosen pack, and its comms style unless Comms effect is off; each can still be changed afterwards."""
        from .personality_packs import get
        if self.pack.currentData()=='own':
            if self.character is None:self.edit_character()
            else:self.settings_message(f"{self.character['name']} selected. Use Hear this pack, then Save settings.")
            return
        pack=get(self.pack.currentData())
        if pack is None:return
        self.persona.setCurrentText(pack.persona)
        self.kokoro_voice.setCurrentIndex(max(0,self.kokoro_voice.findData(pack.voice)))
        if self.comms_effect.currentData()!='off':self.comms_effect.setCurrentIndex(max(0,self.comms_effect.findData(pack.effect)))   # off stays off
        self.settings_message(f'{pack.title} pack selected. Use Hear this pack, then Save settings.')

    def show_memory(self):
        from .long_memory_qt import MemoryDialog
        MemoryDialog(self.session_memory.lasting,self).exec()

    def show_money(self):
        from .money_log_qt import MoneyDialog
        MoneyDialog(self.money,self).exec()

    def own_pack_label(self):
        return f"{self.character['name']}: your own character" if self.character else 'Your own character (write a name, backstory and attitude)'

    def show_character(self,character):
        """Use a character that was just saved, or None after it was deleted. The voice stays as it is."""
        from .personality_packs import DEFAULT_PACK
        self.character=character;self.voice_lines_state=None
        row=self.pack.findData('own');self.pack.setItemText(row,self.own_pack_label())
        self.pack.setCurrentIndex(row if character else max(0,self.pack.findData(DEFAULT_PACK)))
        if character:self.settings_message(f"{character['name']} is your co-pilot now. The voice is unchanged; pick another in Settings > Voice.")

    def edit_character(self):
        from .own_character_qt import CharacterEditor
        editor=CharacterEditor(self.kb,self.character,self.speak,self);editor.saved.connect(self.show_character);editor.exec()
        if self.character is None and self.pack.currentData()=='own':   # closed without writing one
            from .personality_packs import chosen,DEFAULT_PACK
            key=chosen(preferences(self.kb));self.pack.setCurrentIndex(max(0,self.pack.findData(DEFAULT_PACK if key=='own' else key)))

    def active_pack(self):
        """The chosen pack for persona_lines.Voice: a key, or the player's own character as a Pack."""
        key=self.pack.currentData() or ''
        if key!='own':return key
        from .own_character import pack
        return pack(self.character) if self.character else ''

    def called(self,text,to='Nexus, '):
        """The player's own character also answers to its name."""
        if self.character is None or self.pack.currentData()!='own':return text
        from .own_character import called
        return called(text,self.character['name'],to)

    def edit_pronunciations(self):
        from .pronunciations_qt import PronunciationEditor
        PronunciationEditor(DATA,self.speak,self).exec()

    def pack_sample(self):
        """Speak the pack's greetings in turn, so each press of Hear this pack plays a different line."""
        from .personality_packs import get,all_greetings,Pack
        pack=self.active_pack();lines=all_greetings(pack if isinstance(pack,Pack) else get(pack))
        if not lines:self.speak('Nexus online. Quantum drive is spooled and the route is plotted.');return
        self.pack_samples=getattr(self,'pack_samples',0)+1
        self.speak(lines[(self.pack_samples-1)%len(lines)])

    def personality_sample(self):
        from .training import LINES
        self.speak(LINES[self.persona.currentText()])
    def replay_log(self):
        from .replay import replay_file
        path,_=QFileDialog.getOpenFileName(self,'Select historical log excerpt (no live alerts)','','Logs (*.log *.txt)')
        if path:
            self.tabs.setCurrentIndex(0); self.run_job(lambda:replay_file(path))
    def set_live_options(self,editable):
        # Alert choices configure the session's trackers, so they are fixed while connected.
        for box in (self.live_record,self.condition_alerts,self.fuel_alerts,self.engineering_alerts,self.survival_alerts,self.travel_alerts,self.gameplay_events):box.setEnabled(editable)

    def ask_telemetry_passphrase(self,reason=''):
        from .official_telemetry import valid_passphrase
        from . import passphrase_store
        if self.telemetry_passphrase:return self.telemetry_passphrase
        # Owner decision 2026-12-20: remembered across sessions, encrypted with Windows DPAPI for this user only.
        try:stored=passphrase_store.load(DATA)
        except (OSError,ValueError):stored=None
        if stored and valid_passphrase(stored):
            self.telemetry_passphrase=stored;return stored
        text,ok=QInputDialog.getText(self,'Game Telemetry Passphrase',reason+'Paste the Game Telemetry Passphrase from Star Citizen (Options > Game Telemetry Passphrase copies it). '
                                     'Saved encrypted for your Windows account; Operations > Forget the saved passphrase removes it:',QLineEdit.EchoMode.Password)
        text=text.strip() if ok else ''
        if not valid_passphrase(text):
            if ok:self.live_status.setText('That is not a valid passphrase (1 to 128 printable characters).')
            return None
        try:passphrase_store.save(DATA,text)
        except (OSError,ValueError):pass   # not Windows or DPAPI refused: kept in memory for this session only
        self.telemetry_passphrase=text;return text
    def drop_rejected_passphrase(self):
        """The game rejected the passphrase: never retry it, in memory or on disk."""
        from . import passphrase_store
        self.telemetry_passphrase=None
        try:passphrase_store.forget(DATA)
        except OSError:pass

    def forget_telemetry_passphrase(self):
        from . import passphrase_store
        from .core import DATA
        passphrase_store.forget(DATA)
        self.telemetry_passphrase=None
        self.live_status.setText('Stored telemetry passphrase forgotten. You will be asked next time.')

    def game_folder(self):
        from .starstrings import load_state,resolve_game_dir
        try:return resolve_game_dir(load_state(DATA))[0]
        except (OSError,ValueError):return None

    def telemetry_is_set_up(self):
        from . import telemetry_setup
        folder=self.game_folder()
        return bool(folder) and telemetry_setup.is_on(folder)

    def configure_game_telemetry(self,on):
        """The one switch (owner request 2026-12-26). Writes the game's user.cfg only after a yes."""
        from . import passphrase_store,telemetry_setup
        folder=self.game_folder()
        def back(text):
            self.telemetry_setup.blockSignals(True);self.telemetry_setup.setChecked(not on);self.telemetry_setup.blockSignals(False);self.live_status.setText(text)
        if not folder:return back('I did not find your Star Citizen folder. Choose it under Diagnostics > StarStrings, then try again.')
        question=('Turn on Game Telemetry and Game Telemetry Actions in Star Citizen?\n\nNexus changes user.cfg in '+str(folder)+' and keeps a copy first. '
                  'The telemetry passphrase is written there as plain text, because that is where the game reads it. With actions on, any program on this PC '
                  'that has the passphrase can send ship actions.') if on else 'Turn Game Telemetry and Game Telemetry Actions off in user.cfg?'
        if QMessageBox.question(self,'Game telemetry',question)!=QMessageBox.StandardButton.Yes:return back('Nothing was changed.')
        try:stored=self.telemetry_passphrase or passphrase_store.load(DATA)
        except (OSError,ValueError):stored=None
        try:phrase=telemetry_setup.apply(folder,DATA,on,stored)
        except (OSError,ValueError) as exc:return back('user.cfg was not changed ('+type(exc).__name__+').')
        if phrase:
            self.telemetry_passphrase=phrase
            try:passphrase_store.save(DATA,phrase)
            except (OSError,ValueError):pass      # not Windows or DPAPI refused: kept for this session only
        self.live_status.setText(('Game telemetry is set up.' if on else 'Game telemetry is switched off.')+' Restart Star Citizen for it to take effect.')
        if on and self.live_worker is None:self.start_live_telemetry()

    def configure_telemetry_launch(self,enabled):
        try:update(self.settings_path,telemetry_on_launch=bool(enabled))
        except OSError as exc:self.live_status.setText('That choice was not saved ('+type(exc).__name__+'), so it lasts until Nexus closes.')
    def start_telemetry_on_launch(self):
        """Owner requests 2026-12-20: connect at launch with the stored (DPAPI) passphrase; when none is stored, ask for it
        once (then it is saved). Read-only telemetry; official_telemetry.monitor waits and retries until the game is running."""
        if self.closing or not self.telemetry_launch.isChecked() or self.live_worker is not None:return False
        from . import passphrase_store
        from .official_telemetry import valid_passphrase
        saved=bool(self.telemetry_passphrase)
        if not saved:
            try:stored=passphrase_store.load(DATA)
            except (OSError,ValueError):stored=None
            saved=bool(stored and valid_passphrase(stored))
        self.start_live_telemetry()
        if self.live_worker is None:
            if not saved:self.output.appendPlainText('Game telemetry not connected: no passphrase given. Use Operations > Connect game telemetry when ready.')
            return False
        self.output.appendPlainText(('Game telemetry connecting with your saved passphrase' if saved else 'Game telemetry connecting; passphrase saved for next time')
                                    +' (it waits for Star Citizen). Turn this off under Operations.')
        return True

    def start_live_telemetry(self,reason=''):
        if self.closing or self.live_worker is not None:return
        passphrase=self.ask_telemetry_passphrase(reason)
        if not passphrase:return
        from .live_telemetry import LiveState
        from .official_telemetry import monitor
        from .telemetry_history import History
        self.recent_seats.clear()
        self.seat_events.setText('Waiting for seat events.' if self.gameplay_events.isChecked() else 'Press the button below to turn tracking on before you leave your seat.')
        self.live_state=LiveState(condition_alerts=self.condition_alerts.isChecked(),fuel_alerts=self.fuel_alerts.isChecked(),
                                  engineering_alerts=self.engineering_alerts.isChecked(),survival_alerts=self.survival_alerts.isChecked(),
                                  gameplay_events=self.gameplay_events.isChecked(),combat_alerts=self.combat_alerts.isChecked(),travel_alerts=self.travel_alerts.isChecked(),
                                  recorder=self.bug_recorder,session=self.session_tracker,black_box=self.black_box)
        history=History(self.kb) if self.live_record.isChecked() and not self.private_conversation.isChecked() else None
        stop=threading.Event();state=self.live_state;self.telemetry_failure=None;self.actions_auto_tried=False
        def work():
            result=monitor(passphrase,stop,state,history=history)      # until Nexus closes: it waits for the game again after a restart
            if 'rejected the passphrase' in result:self.telemetry_failure=result
            return result
        self.live_stop=stop;self.live_worker=Worker(work);self.set_live_options(False)
        self.live_worker.done.connect(self.telemetry_finished)
        self.anticipator.reset();self.terrain_watch.reset()
        self.live_worker.start();self.live_timer.start();self.terrain_timer.start()
        self.live_status.setText('Connecting to game telemetry on this computer…');self.live_deck_status.setText(self.live_status.text())

    def telemetry_finished(self,text):
        # A rejected passphrase must be pasted again; a stale one is never retried.
        if 'rejected the passphrase' in text:self.drop_rejected_passphrase()
        elif text!='Telemetry stopped.' and not self.closing:
            # It ended without the player stopping it: say so, or the displays and callouts just go quiet.
            self.telemetry_failure='Game telemetry stopped by itself: '+text+' Press Operations > Connect game telemetry to start it again.'

    def timed_reminder_command(self,text):
        """Typed or spoken reminder requests (set, list, cancel, clear). Returns a reply, or None if not about reminders."""
        from .timed_reminders import handle
        return handle(self.timed_reminders,text)

    def check_timed_reminders(self):
        """1-second tick: show due reminders at once, then speak them when voice is idle (kept up to 2 minutes)."""
        if self.closing:return
        from .timed_reminders import announcement
        late=self.timed_reminders.missed;self.timed_reminders.missed=[]
        due=[(r,True) for r in late]+[(r,False) for r in self.timed_reminders.due()]
        now=time.monotonic()
        for reminder,was_late in due:
            text=announcement(reminder,was_late)
            self.output.appendPlainText('\n'+text)
            if self.tray is not None and self.tray_alerts.isChecked():self.tray.showMessage('Nexus reminder',text)
            if self.speak_timed_reminders.isChecked():self.timed_reminder_speech.append((text,now+120))
        self.timed_reminder_speech=[item for item in self.timed_reminder_speech if item[1]>now]
        if not self.timed_reminder_speech or not self.speak_timed_reminders.isChecked():return
        # The player asked for these, so the 30 s notice cooldown and a draft in the box don't block them,
        # but they never talk over a recording, a transcription, a live conversation or other speech.
        from .notice_policy import may_speak
        listening_only=self.wake_listening_only()
        if not may_speak(enabled=True,visible=True,busy=False,recording=self.capturing(),
                         transcribing=self.voice_worker is not None,wake=self.wake_armed and not listening_only,
                         conversation=self.followup_pending or self.background_capture,
                         speech=self.held is not None or self.speech.state()!=QProcess.ProcessState.NotRunning or bool(self.neural and self.neural.active or self.kokoro is not None and self.kokoro.active),
                         dialogue=bool(self.dialogue_queue)):return
        # Pause a wake listener that is only waiting for the phrase; co-pilot mode re-arms it after speech ends.
        if listening_only and not self.stop_wake():return
        texts=[t for t,_ in self.timed_reminder_speech];self.timed_reminder_speech=[]
        self.speak(' '.join(texts[:3])+(f' {len(texts)-3} more reminders are in the text output.' if len(texts)>3 else ''))

    def game_action_command(self,text,origin):
        """Typed or spoken action requests only. Returns a reply, or None if the text is not an action request."""
        from .game_actions import parse
        result=parse(text,self.action_catalog,self.action_bindings)
        if result is None:return None
        kind,detail=result
        if kind=='confirm':return self.send_pending_action() or 'Confirmed. Sending it now.'
        if kind=='cancel':return 'Pending game action cancelled. Nothing sent.' if self.action_gate.cancel() else 'No pending game action.'
        if kind=='list':self.list_game_actions();return 'Asking the game which actions it allows…'
        if kind=='refuse':return detail
        denied=self.crew.denied('actions')
        if denied:return denied
        action,hold=detail
        try:proposal=self.action_gate.propose(action,hold_ms=hold,origin=origin)
        except (PermissionError,ValueError) as exc:return str(exc)
        return self.send_or_ask(proposal)

    def ship_question(self,text,origin='typed'):
        """Reply to a question about the ship right now ("is my landing gear up?"), or None. Reads the live state only, needs
        no model, and runs before every command and action matcher, so a question never sets anything off. A short phrase that
        could be either ("gear up", or "gear up?" as heard) gets the state and an offer; only a "yes" makes it a command."""
        from .ship_state import answer as state_answer,short_reply
        status,values,fresh=self.live_state.snapshot()
        connected=self.live_worker is not None and self.live_stop is not None and not self.live_stop.is_set()
        live=(values if connected else {},fresh and connected,status if connected else 'telemetry not connected')
        from .black_box import asked
        if asked(text):
            feed=self.reactions
            return self.crew.denied('ship') or self.black_box.report(time.monotonic(),live[0] if live[1] else {},feed.ship,log=feed.reading())
        from .rock_break import parse as rock_words,reply as break_reply
        if rock_words(text) is not None:   # the live seat names the mining ship
            from .intelligence import preferences
            return self.crew.denied('trade') or break_reply(self.kb,text,preferences(self.kb),live[0].get('ship_class') if live[1] else None)
        from .body_ask import parse as about_body,reply as body_reply
        if (topic:=about_body(text)) is not None:
            feed=self.reactions
            return self.crew.denied('ship') or body_reply(topic,live[0],live[1],feed.hurts,time.monotonic(),log=feed.reading(),status=live[2])
        marked=text.strip().endswith('?');short=short_reply(text,*live) if origin=='voice' or not marked else None
        if short is not None:
            from .game_actions import parse
            reply,command=short
            # The player's own saved phrase still acts at once, unless it is heard as a question or things are already that way.
            if not marked and (command or not live[1]) and parse(text,self.action_catalog,self.action_bindings) is not None:return None
        else:reply,command=state_answer(text,*live),None
        if reply is None:return None
        denied=self.crew.denied('ship')
        if denied:return denied
        self.anticipator.activity(time.monotonic());self.session_memory.take()   # an older open question lapses
        if command:self.session_memory.ask('clarify',(command,None,text.strip()[:200]))
        return reply

    def chat_action(self,text,origin):
        """Plain-language action request ("turn on the lights") matched against the game's list. Proposal only."""
        if not self.action_catalog:
            from .ship_commands import parse as ship_command
            if ship_command(text) in ('flight ready','close exterior','lamp on','lamp off','lights on','lights off') and self.telemetry_passphrase and not self.action_worker:
                # Retry a failed catalog read on an explicit request. Never replay the command.
                self.actions_auto_tried=False
                self.auto_list_actions()
                if self.action_worker:return 'Refreshing the game action list. Nothing sent. Please repeat the command when ready.'
            return None
        from .action_intent import match,choose_reply
        result=match(text,self.action_catalog)
        if result is None or result[0]=='none':return None
        denied=self.crew.denied('actions')
        if denied:return denied
        kind,detail=result
        if kind=='say':
            from .ship_commands import parse as ship_command
            if (command:=ship_command(text)) in ('decoy','noise','either') and detail.startswith('The game does not expose'):
                from .keybinds import launch_hint
                return detail+' '+launch_hint(DATA,command)
            return detail
        if kind=='choose':return choose_reply(detail)
        from .ship_commands import HOLD_MS,maxed
        if not (system:=maxed(text)):return self.propose_chat_action(detail,origin)
        # Only the power step is ever held for "max"; a game without that step gets nothing, not the switch-on action.
        if not detail.name.endswith('_increase'):return f'The game isn\'t offering me a power step for {system} right now, so nothing was sent.'
        if detail.holdable:return self.propose_chat_action(detail,origin,hold_ms=HOLD_MS)
        reply=self.propose_chat_action(detail,origin)
        return reply+' The game doesn\'t let me hold that button, so that was one step.'

    def situation_args(self):
        """What the AI knows without being told: live telemetry, saved hangar and urgent heads-ups (glance limits)."""
        from .situation_brief import brief,heads_up
        status,values,fresh=self.live_state.snapshot()
        if not (self.live_worker is not None and self.live_stop is not None and not self.live_stop.is_set()):values,fresh={},False
        light=preferences(self.kb).get('performance','light') in ('light','offline')
        limits=self.manual_awareness.limits
        from .situation_brief import with_advice
        text=with_advice(brief(values,fresh,self.kb,light=light,limits=limits),self.advice,time.monotonic(),light=light)
        return {'situation':text,'heads_up':tuple(heads_up(values,fresh,limits,kb=self.kb))}

    def copilot_route(self,text,origin='typed'):
        """Live status answers, recap and voice shortcuts. ('reply', text) | ('ask', slash command) | None."""
        from .copilot_voice import status_answer,route
        from .session_log import command as session_command
        denied=self.crew.denied('memory') if text.strip().lower().startswith('/session') else None
        if denied:return 'reply',denied
        handled=session_command(text,self.session_tracker,private=self.private_conversation.isChecked(),path=DATA/'session_log.json')
        if handled is not None:return 'reply',(handled[1] or handled[0]) if origin=='voice' else handled[0]
        from .hauling import parse as haul_words,reply as haul_reply,path as haul_path
        if (haul:=haul_words(text)) is not None:
            if haul=='clear' and (self.private_conversation.isChecked() or preferences(self.kb).get('private')=='on'):return 'reply',"Private mode is on, so I'm leaving your hauling list alone."
            return 'reply',self.crew.denied('trade') or haul_reply(text,self.kb,haul_path(DATA),reading=self.reactions.reading())
        from .blueprints_owned import parse as blueprint_words,reply as blueprint_reply
        if (noted:=blueprint_words(text)) is not None and noted[0] in ('add','drop'):
            if self.private_conversation.isChecked() or preferences(self.kb).get('private')=='on':return 'reply',"Private mode is on, so I'm leaving your blueprint list alone."
            return 'reply',self.crew.denied('gear') or blueprint_reply(text)
        status,values,fresh=self.live_state.snapshot()
        connected=self.live_worker is not None and self.live_stop is not None and not self.live_stop.is_set()
        if not connected:fresh,values=False,{}
        routed=route(text,values if fresh else None)
        if routed is not None:
            from .crew_skills import ROUTES
            denied=None if routed[0]=='fight' else self.crew.denied_command(routed[1]) if routed[0]=='ask' and routed[1].startswith('/') else self.crew.denied({**ROUTES,'ask':'trade','reply':'lore'}.get(routed[0]))
            if denied:return 'reply',denied
        if routed is not None and routed[0]=='night':
            from .session_log import answer as night_answer,night_report
            key,found=self.tonight_sessions()
            return 'reply',night_answer(routed[1],found) if origin=='voice' else night_report(found,key,True)
        if routed is not None and routed[0]=='recap':
            # Spoken: the one-sentence combat/travel debrief; typed: the full report with combat and travel lines.
            from .session_log import report,spoken
            current=self.session_tracker.current()
            if origin=='voice':
                parts=[spoken(current) if current is not None else '',self.live_state.spoken_debrief()]
                return 'reply',' '.join(p for p in parts if p) or 'No session, combat or travel to report yet.'
            return 'reply',(report(current,True)+'\n' if current is not None else '')+self.live_state.session_debrief()
        if routed is not None and routed[0]=='crime':
            import sqlite3
            from .crime_ask import reply as crime_reply
            try:return 'reply',crime_reply(self.kb,values if fresh else {},spoken=origin=='voice')
            except (sqlite3.Error,OSError,ValueError,TypeError) as exc:return 'reply',f'I could not read the saved records ({type(exc).__name__}).'
        if routed is not None and routed[0]=='trade':
            import sqlite3
            from .trade_ask import reply as trade_reply
            try:return 'reply',trade_reply(self.kb,routed[1],values if fresh else {},spoken=origin=='voice')
            except (sqlite3.Error,OSError,ValueError,TypeError) as exc:return 'reply',f'I could not read the saved prices ({type(exc).__name__}).'
        if routed is not None and routed[0]=='trade_more':
            import sqlite3
            from .trade_more import reply as more_reply
            try:return 'reply',more_reply(self.kb,routed[1],values if fresh else {},spoken=origin=='voice',private=self.private_conversation.isChecked())
            except (sqlite3.Error,OSError,ValueError,TypeError) as exc:return 'reply',f'I could not work that trade question out ({type(exc).__name__}).'
        if routed is not None and routed[0]=='work':
            import sqlite3
            from .session_log import load
            from .work_ask import reply as work_reply
            current=self.session_tracker.current()
            sessions=load(DATA/'session_log.json')+([current] if current is not None else [])
            try:return 'reply',work_reply(self.kb,routed[1],values if fresh else {},sessions,trips=self.learned_trips(),limits=self.manual_awareness.limits,spoken=origin=='voice')
            except (sqlite3.Error,OSError,ValueError,TypeError) as exc:return 'reply',f'I could not compare missions and trade ({type(exc).__name__}).'
        if routed is not None and routed[0]=='fight':
            import sqlite3
            from .fight_ask import reply as fight_reply
            try:fought=fight_reply(self.kb,routed[1],values if fresh else {},spoken=origin=='voice')
            except (sqlite3.Error,OSError,ValueError,TypeError) as exc:return 'reply',f'I could not read the saved ship records ({type(exc).__name__}).'
            if fought is not None:return 'reply',self.crew.denied('combat') or fought
            routed=None   # no ship in it ("how do I beat the heat"): an ordinary question
        if routed is not None and routed[0] in ('service','claim','contracts','gun','signature'):
            import sqlite3
            from . import service_ask,claim_ask,contract_ask,gun_ask,signature_ask
            module={'service':service_ask,'claim':claim_ask,'contracts':contract_ask,'gun':gun_ask,'signature':signature_ask}[routed[0]]
            try:return 'reply',module.reply(self.kb,routed[1],values if fresh else {},spoken=origin=='voice')
            except (sqlite3.Error,OSError,ValueError,TypeError) as exc:return 'reply',f'I could not read the saved records ({type(exc).__name__}).'
        if routed is not None and routed[0] in ('sun','sighting'):
            from .local_time import reply as sun_reply
            if routed[0]=='sighting' and self.private_conversation.isChecked():return 'reply','Private mode is on, so I did not save when you saw the sun.'
            try:return 'reply',sun_reply(self.kb,routed[1],values if fresh else {},spoken=origin=='voice',path=DATA/'sun_sightings.json')
            except (OSError,ValueError,TypeError) as exc:return 'reply',f'I could not read or save your sunrise and sunset sightings ({type(exc).__name__}).'
        if routed is not None and routed[0] in ('market','deal','events','org','base'):
            import sqlite3
            from . import base_plan,event_calendar,org_play,player_market
            if routed[0]=='deal' and self.private_conversation.isChecked():return 'reply','Private mode is on, so I did not save that deal.'
            module={'events':event_calendar,'org':org_play,'base':base_plan}.get(routed[0],player_market)
            try:
                told=module.reply(self.kb,routed[1],values if fresh else {},spoken=origin=='voice')
                if routed[0]=='deal':
                    deal=routed[1][1];self.money.state(deal['side'],(f"{deal['quantity']} " if deal['quantity']>1 else '')+deal['item'],deal['total'])
                return 'reply',told
            except (sqlite3.Error,OSError,ValueError,TypeError) as exc:return 'reply',f'I could not read or save your records ({type(exc).__name__}).'
        if routed is not None and routed[0]=='refuel':
            import sqlite3
            from .refuel_ask import reply as refuel_reply
            try:return 'reply',refuel_reply(self.kb,routed[1],values if fresh else {},spoken=origin=='voice')
            except (sqlite3.Error,OSError,ValueError,TypeError) as exc:return 'reply',f'I could not read the saved locations ({type(exc).__name__}).'
        if routed is not None:return routed
        answer_text=status_answer(text,values,fresh,status if connected else 'telemetry not connected')
        return ('reply',self.crew.denied('ship') or answer_text) if answer_text is not None else None

    def set_copilot_mode(self,on):
        """One switch for hands-free play. Session only; restores the previous voice settings when turned off."""
        boxes=(self.speak_replies,self.speak_alerts,self.tray_wake,self.followup_voice)
        if on:
            if self.copilot_saved is None and not getattr(self,'copilot_auto',False) and QMessageBox.question(self,'Turn on co-pilot mode?',
                'Co-pilot mode listens for commands (always, or after your wake phrase: Settings > Listening), speaks replies and alerts, and keeps listening '
                'until you turn it off. Game actions you ask for run at once; self-destruct, eject and jettison always need "confirm action". Continue?')!=QMessageBox.StandardButton.Yes:
                self.copilot_button.blockSignals(True);self.copilot_button.setChecked(False);self.copilot_button.blockSignals(False)
                if getattr(self,'copilot_tray_action',None) is not None:self.copilot_tray_action.setChecked(False)
                return
            self.copilot_saved=[b.isChecked() for b in boxes]
            self.copilot_enabling=True   # the co-pilot confirmation (or the launch setting) covers the per-box listening prompts
            try:
                for b in boxes:b.setChecked(True)
            finally:self.copilot_enabling=False
            self.copilot_timer.start();self.copilot_tick()
            self.warm_voice();self.warm_listening();self.warm_model()
            missing=[] if self.whisper_path.text().strip() else ['select a Whisper model folder in Settings > Listening for voice commands']
            if self.tray is None:missing.append('the system tray is unavailable, so only typed questions work')
            self.output.appendPlainText('Co-pilot mode on. Try: "status report", "how is my fuel", "where am I", "turn on the lights", '
                                        '"what should I do next", "tell me a rumor", "session recap".'+(' To finish setup: '+'; '.join(missing)+'.' if missing else ''))
        else:
            self.copilot_timer.stop()
            if self.copilot_saved is not None:
                for b,value in zip(boxes,self.copilot_saved):b.setChecked(value)
            self.copilot_saved=None;self.disarm_conversation()
            self.output.appendPlainText('Co-pilot mode off. Voice settings restored.')

    def start_copilot_on_launch(self):
        """Saved opt-out setting (on by default): turn co-pilot mode on at start-up without the confirmation dialog."""
        if self.closing or not self.copilot_on_launch.isChecked() or self.copilot_button.isChecked():return False
        self.copilot_auto=True
        try:self.copilot_button.setChecked(True)
        finally:self.copilot_auto=False
        self.output.appendPlainText('Co-pilot mode started automatically. Turn this off in Settings > Alerts.')
        return True

    def copilot_tick(self):
        if self.copilot_saved is None or self.closing or self.background_wake_active() or self.listening_hold or self.wake_trial is not None:return
        self.start_background_conversation()

    def voice_lines(self):
        """Personality phrasing for deterministic replies, following the Personality and callsign settings."""
        from .persona_lines import Voice
        style=self.persona.currentText();callsign=self.callsign.text().strip();pack=self.active_pack() if self.crew.speaking is None else self.crew.speaking_pack()
        banter=self.banter.currentData() or 'some';home=self.home_location.text().strip()
        member=self.crew.speaking;state=self.voice_lines_state if member is None else self.crew.phrasing.get(member.id)
        if state is None or (state.style,state.callsign,state.source,state.banter,state.home)!=(style,callsign,pack,banter,home):
            state=Voice(style,callsign,pack,banter,home)
            if member is None:self.voice_lines_state=state
            else:self.crew.phrasing[member.id]=state
        return state

    def conversation_words(self):
        """Known names for "did you mean" suggestions: ships, places and the game's action list. Built once a session."""
        if self.clarify_words is None:
            from .clarify import vocabulary
            names=[]
            try:
                with self.kb.connect() as db:
                    names=[n for n, in db.execute("SELECT DISTINCT name FROM records WHERE category IN ('ships','vehicles','locations','shops','commodities') LIMIT 6000")]
            except sqlite3.Error:names=[]
            words=vocabulary(names+[a.name.replace('_',' ') for a in self.action_catalog])
            if not names:return words   # retry after knowledge is loaded
            self.clarify_words=words
        return self.clarify_words

    def session_notes(self,question=''):
        """The player's own words for the model: what fits this question from earlier sessions, this session, and ranks."""
        if self.private_conversation.isChecked():return ''
        lasting=self.session_memory.lasting
        return ' '.join(p for p in (lasting.prompt(question) if lasting is not None and question else '',self.session_memory.summary(),self.reputation.summary()) if p)

    def mfd_command(self,text):
        """MFD requests and saved per-ship MFD layouts (mfd_layouts). The game offers no MFD actions, so nothing is sent."""
        from . import mfd_layouts
        if mfd_layouts.kind(text) is None:return None
        _,values,fresh=self.live_state.snapshot()
        ship=values.get('ship_class') if fresh and isinstance(values.get('ship_class'),str) else ''
        groups=None
        if mfd_layouts.kind(text)=='change':
            from .keybinds import build
            try:groups=build(DATA,ship).groups
            except (OSError,ValueError) as exc:self.output.appendPlainText('Keybind lookup failed ('+type(exc).__name__+').')
        result=mfd_layouts.request(text,ship=ship,catalog=self.action_catalog,groups=groups)
        if result is None:return None
        reply,changed=result
        if changed is not None:
            try:mfd_layouts.save(changed)
            except OSError as exc:return 'Could not save the MFD layout ('+type(exc).__name__+').'
        return reply

    def mfd_boarding(self,values):
        """Show (and speak, when the notice gate allows) the saved MFD layout once each time the player boards a ship."""
        from . import mfd_layouts
        ship=values.get('ship_class') if isinstance(values.get('ship_class'),str) else ''
        previous,self.mfd_ship=getattr(self,'mfd_ship',''),ship
        if not ship:return
        reminder=mfd_layouts.boarding(previous,ship,mfd_layouts.load())
        if not reminder:return
        self.output.appendPlainText('MFD reminder: '+reminder)
        if self.action_gate.pending is None and self.can_speak_notice():self.speak(reminder)

    def tip_command(self,text):
        """"stop suggesting that", "resume tips" and "forget my reputation". Reply text, or None for other text."""
        from .conversation import tip_request
        from .combat_coach import switch
        coach=switch(text)
        if coach is not None:
            self.combat_coach.setChecked(coach)
            return "Combat coach is on. I'll give you a short tip now and then in a fight." if coach else 'Combat coach is off.'+(' You still get the danger callouts.' if self.combat_alerts.isChecked() else '')
        from .reactions import switch as reactions_switch
        reacting=reactions_switch(text)
        if reacting is not None:
            self.reactions.enabled.setChecked(reacting)
            return "I'll comment on what happens." if reacting else "I'll keep my comments to myself."+(' You still get the danger callouts.' if self.combat_alerts.isChecked() else '')
        chatter=self.chatter.command(text)
        if chatter is not None:return chatter
        request=tip_request(text)
        if request=='stop':
            kind,reply=self.anticipator.mute_last(time.monotonic())
            if kind is not None:self.save_muted_tips()
            return reply
        if request=='resume':
            reply=self.anticipator.resume();self.save_muted_tips();return reply
        if request=='forget':
            return 'Done. I\'ve forgotten the ranks you told me.' if self.reputation.forget() else 'I couldn\'t delete the saved ranks file.'
        return None

    def banter_command(self,text):
        """Jokes on request, home location ("my home is Area18", "where is home") and easter eggs. Reply or None."""
        from .banter import JOKE,phrase,home_request,valid_home
        lines=self.voice_lines()
        if JOKE.fullmatch(phrase(text)):return lines.joke()
        request=home_request(text)
        if request is not None:
            kind,place=request;home=self.home_location.text().strip()
            if kind=='set':
                if not place or not valid_home(place):return 'I couldn\'t use that as a home location. Try a place name, for example: my home is Area18.'
                if self.private_conversation.isChecked():return 'Private mode is on, so I won\'t save your home location.'
                try:preferences(self.kb,'home',place)
                except (ValueError,sqlite3.Error) as exc:return 'I couldn\'t save that ('+type(exc).__name__+').'
                self.home_location.setText(place);return lines.wrap(f'Home is {place}. I\'ll remember that.','note')
            if kind=='forget':
                try:preferences(self.kb,'home','')
                except (ValueError,sqlite3.Error) as exc:return 'I couldn\'t change that ('+type(exc).__name__+').'
                self.home_location.clear();return 'Done. I\'ve forgotten your home location.'
            if not home:return 'You haven\'t told me where home is yet. Say, for example: my home is Area18.'
            if kind=='ask':return f'Home is {home}.'
            return f'Home is {home}. Pick it in your starmap and I\'ll keep you company on the way.'
        if lines.banter!='off':return lines.egg(text)
        return None

    def keep_owned(self,ship):
        """A ship the player said yes to, but that has no record to save in the hangar: kept between sessions instead."""
        try:return self.session_memory.lasting.add('owned',ship) in ('added','updated')
        except OSError:return False

    def save_muted_tips(self):
        try:
            update(self.settings_path,proactive_muted=sorted(self.anticipator.muted))
        except OSError as exc:self.output.appendPlainText('Could not save muted tips ('+type(exc).__name__+').')

    def remember_ranks(self,before):
        """Keep ranks the player just stated with an organisation (reputation.py); not in private mode."""
        if self.private_conversation.isChecked():return
        for org,rank in self.session_memory.ranks.items():
            if org and before.get(org)!=rank:self.reputation.state(org,rank)

    def denied_talk(self,text,origin):
        """The refusal when the member who was called may not do what this phrase asks of the conversation layer, else None. Changes nothing."""
        if self.crew.asked is None or not self.crew.asked.off:return None
        from .conversation import kind
        from .crew_skills import TALK
        from .money_log import asked,said
        from .player_market import parse as market
        told=said(text)      # the money log is the player's history; a deal with another player is trade (copilot_route)
        deal=(market(text) or ('',))[0]=='deal'
        if not deal and (self.money.hears(text) is not None if origin=='voice' else asked(text) is not None or told is not None and told['kind']!='bought'):
            if denied:=self.crew.denied('memory'):return denied
        found=kind(self.session_memory,text,self.action_catalog);pending=self.session_memory.pending[0] if found=='reply' else ''
        skill={'remember':'memory','forget_all':'memory','fleet':'gear','power':'actions','money':'memory'}.get(pending) if pending else TALK.get(found)
        return self.crew.denied(skill) if skill else None
    def conversation_command(self,text,origin):
        """Conversation layer (conversation.handle). Returns (reply or None, text to run again or None)."""
        from .conversation import handle
        self.anticipator.activity(time.monotonic())
        explained=self.coach.explain(text,time.monotonic())   # "what does that mean?" right after a tip
        if explained is not None:return self.crew.denied('combat') or explained,None
        reply=self.view_command(text)
        if reply is None:reply=self.tip_command(text)
        if reply is None:reply=self.mfd_command(text)
        if reply is not None:return self.voice_lines().wrap(reply,'note'),None
        reply=self.banter_command(text)
        if reply is not None:self.light_line=reply;return reply,None
        denied=self.denied_talk(text,origin)
        if denied:return denied,None
        reply=self.money.command(text,spoken=origin=='voice',ask=self.session_memory.ask)
        if reply is not None:return self.voice_lines().wrap(reply,'note'),None
        before=dict(self.session_memory.ranks)
        result=handle(self.session_memory,text,kb=self.kb,catalog=self.action_catalog,words=self.conversation_words(),
                      voice=self.voice_lines(),private=self.private_conversation.isChecked(),profile_ship=preferences(self.kb).get('ship') or None,spoken=origin=='voice')
        self.remember_ranks(before)
        if result is None:return None,None
        pending=self.session_memory.pending
        if pending and pending[0]=='slot' and (denied:=self.crew.denied('trade')):self.session_memory.take();return denied,None   # no "what ship?" for a plan they won't make
        kind,value=result
        if kind=='reply':return value+self.money.bought(text,spoken=origin=='voice'),None
        if kind=='money':return self.voice_lines().wrap(self.money.reply(*value),'note'),None
        if kind=='redo':return None,value
        if kind=='actions':return self.send_chain(value,origin),None
        if kind=='power':return self.run_power_plan(value,origin),None
        if kind=='undo':
            reply=self.propose_chat_action(value,origin)
            return self.voice_lines().wrap(reply,'undo'),None
        if kind=='fleet':
            from .gameplay import hangar
            try:hangar(self.kb,'add',[value,'Location not given'])
            except (ValueError,sqlite3.Error) as exc:
                self.session_memory.add_fleet(value);kept=self.keep_owned(value)
                return (f'I don\'t have exactly one ship called {value} in my records, so I didn\'t save it to your hangar. '
                        +('I\'ll remember that you own it.' if kept else 'I\'ll remember it for this session.') if isinstance(exc,ValueError) else 'Could not save to the hangar ('+type(exc).__name__+').'),None
            self.session_memory.add_fleet(value)
            return f'Added the {value} to your saved hangar. Set its location with /hangar when you know it.',None
        if kind=='finished':
            title,payout=value
            if payout:self.money.state('contract',title,payout)
            if not self.session_tracker.report(title,payout):return self.voice_lines().wrap('That\'s a lot of contracts for one session; I can\'t log more.','note'),None
            return self.voice_lines().wrap(f'Logged the {title} as finished'+(f' for {payout:,} aUEC' if payout else '')
                                           +'. That\'s your word; I only see the contract you track.','note'),None
        if kind=='recap':
            # Good night: what the player said and did, then the whole night's log (every session tonight), shown typed too.
            from .session_log import night_spoken,night_report,mark_shown
            key,found=self.tonight_sessions()
            if found:
                self.output.appendPlainText(night_report(found,key,True))
                mark_shown(key,private=self.private_conversation.isChecked(),path=DATA/'session_log.json')
            parts=[value,night_spoken(found),self.live_state.spoken_debrief()]
            return self.voice_lines().goodnight(' '.join(p for p in parts if p)),None
        return None,None

    def send_chain(self,actions,origin):
        """Up to three actions from one sentence (owner decision 2026-12-20). All or nothing: a destructive action, a model pick
        or the 'always confirm' setting stops the chain before anything is sent; each send still passes the rate limits."""
        from .game_actions import needs_confirmation
        denied=self.crew.denied('actions')
        if denied:return denied
        if not actions:return 'Nothing to send.'
        if len(actions)==1:return self.propose_chat_action(actions[0],origin)
        mode=self.action_confirm.currentData()
        if any(needs_confirmation(a.name,mode,origin) for a in actions):
            return ('An action that can\'t be undone can\'t be part of a multi-part command. Nothing sent; say it on its own.'
                    if mode!='all' else 'Game actions are set to ask first, so I can only take them one at a time. Nothing sent.')
        if self.action_worker is not None:return 'A game action request is still in progress. Nothing new sent.'
        passphrase=self.telemetry_passphrase
        if not passphrase:return 'Connect game telemetry first. Nothing sent.'
        try:proposals=self.action_gate.reserve_chain(actions,origin)
        except (LookupError,TimeoutError,PermissionError,ValueError) as exc:
            self.action_gate.cancel()
            return str(exc)
        from .official_telemetry import trigger
        completed=[]
        def work():
            lines=[]
            for index,proposal in enumerate(proposals):
                try:status,message=trigger(passphrase,proposal.action,proposal.hold_ms)
                except Exception:
                    status,message='ERROR','No confirmation from the game. Check the result before trying again.'
                if status!='OK':
                    lines.append(f'ERROR: Game action {proposal.action}: {message}')
                    remaining=[p.action for p in proposals[index+1:]]
                    if remaining:lines.append('Not sent: '+', '.join(remaining)+'.')
                    return 'ERROR\n'+'\n'.join(lines)
                completed.append(proposal)
                lines.append(f'Game action {proposal.action}: {message}')
            return '\n'.join(lines)
        self.start_action_worker(work,switch=False,completed=completed)
        return self.voice_lines().chain_sent([p.action for p in proposals])

    def run_power_plan(self,plan,origin):
        """A power plan the player named or said yes to (power_plans.py): only the steps not already in place, from the
        game's own action list, through send_chain (rate limits, all or nothing). Started by the player's words only."""
        from .power_plans import resolve,summary,LABELS
        denied=self.crew.denied('actions')
        if denied:return denied
        _,values,fresh=self.live_state.snapshot()
        if not self.action_catalog:return 'Nexus has no game action list yet. Connect telemetry with Game Telemetry Actions on. Nothing sent.'
        actions,done,missing=resolve(plan,values if fresh else {},self.action_catalog)
        if not actions or missing:return summary(plan,[],done,missing)
        reply=self.send_chain(actions,origin)
        return f'{LABELS[plan].capitalize()} power: '+reply+summary(plan,actions,done,missing)

    def propose_chat_action(self,action,origin,*,unsure=False,hold_ms=0):
        denied=self.crew.denied('actions')
        if denied:return denied
        try:proposal=self.action_gate.propose(action,origin=origin,hold_ms=hold_ms)
        except (PermissionError,ValueError) as exc:return str(exc)
        return self.send_or_ask(proposal,unsure=unsure)
    def send_or_ask(self,proposal,*,unsure=False):
        """Actions go straight to the game (owner decision 2026-12-20); destructive ones wait for "confirm action", and so does a
        model pick when the player turned that off or the speech was uncertain. One request sends at most one action."""
        from .game_actions import needs_confirmation
        picks=self.run_ai_picks.isChecked() and not unsure
        if needs_confirmation(proposal.action,self.action_confirm.currentData(),proposal.origin,picks):
            self.side_text.open();return proposal.describe()   # what waits for a yes is shown, not only said
        return self.send_pending_action(switch=False) or self.voice_lines().action_sent(proposal.action)

    def described_request(self,heard,who):
        """What followed "Nexus" when the AI may pick an action for it (switch on, action list loaded), else None."""
        from .action_intent import described
        if not self.run_ai_picks.isChecked() or not self.action_catalog or who is not None or self.crew.denied('actions'):return None
        return described(heard)

    def think_aloud(self):
        """The soft sound that says an answer is being worked out (on by default with spoken replies)."""
        if self.thinking_sound.isChecked() and self.speak_replies.isChecked():
            from .thinking_sound import play
            play(self.audio_output.currentText() if self.audio_output.currentData() else None,self.volume.value())

    def model_action(self,text,provider,profile,*,free=False):
        """Worker thread: let the local model pick one listed action for an instruction the matcher missed."""
        catalog=self.action_catalog
        if not catalog or profile.get('performance')=='offline':return None
        from . import learned
        from .action_intent import allowed_actions,model_pick
        known=learned.recall(DATA,text)
        if known:
            for action in allowed_actions(catalog):
                if action.name==known:return action      # still the model's pick: the same rules about asking apply
        action=model_pick(provider,text,catalog,free=free,keep=ai_own_gpu(profile))
        if action is not None and preferences(self.kb).get('private')!='on':learned.note(DATA,text,action.name)
        return action

    def heard_right(self,text):
        """Misheard ship, place and trade good names put right ("near crew sader" is Crusader), shown when it changed something (misheard.py)."""
        import sqlite3
        from .misheard import names,repaired
        if not self.sound_names or not self.sound_names['ship']:      # built once a session, and again after knowledge is loaded
            try:self.sound_names=names(self.kb)
            except (sqlite3.Error,OSError,ValueError):return text
        right=repaired(text,self.sound_names)
        if right!=text:self.output.appendPlainText(f'Took "{text}" as: {right}')
        return right

    def continued(self,text):
        """The full question behind "and what about the Taurus?", or the text itself (understand.follow_up; no model)."""
        import sqlite3
        from .understand import follow_up
        text=self.heard_right(text)
        if self.session_memory.expects():return text
        try:full=follow_up(self.kb,text,*self.talk.last())
        except (sqlite3.Error,OSError,ValueError):return text
        if full is None:return text
        self.output.appendPlainText(f'Follow-up understood as: {full}');return full

    def note_question(self,text,spoken=False):
        """Keep a question for the next follow-up. Returns the one before it with the start of its answer."""
        from .voice_request import wanted
        before=self.talk.last();self.before_typed=not self.talk.spoken
        if not self.private_conversation.isChecked() and wanted(text):self.talk.asked(text,spoken=spoken)
        return before

    def remember_meaning(self,question):
        if not self.private_conversation.isChecked():self.talk.asked(question)   # a follow-up fits the full question better than the player's own wording

    def understood(self,text,provider,profile,before,only=None,cloud=None):
        """Worker thread: (question, helper) for words no fixed wording takes, or None (understand.resolve). only: what the member asked may look up (Crew.uses).

        cloud: ChatGPT's Reader for a question put to Nexus. Talk that was only overheard (work_out_voice) never gets one."""
        import sqlite3
        from .core import available_memory_bytes
        from .understand import resolve
        started=time.monotonic();trace=self.voice_trace
        try:return resolve(provider,self.kb,text,profile,*before,available=available_memory_bytes(),only=only,cloud=cloud)
        except (sqlite3.Error,OSError,ValueError):return None
        finally:
            if trace is not None and time.monotonic()-started>=0.3:trace.mark('understood')   # the model was asked what the words mean

    def for_somebody_else(self,text,warnings,overheard):
        """Talk in the room that would pass as a question ("what do you want for dinner"). Commands, notes and replies to Nexus are not touched (room_talk.py)."""
        if not overheard or self.session_memory.expects() or self.crew.address(text)[1] is not None or self.crew.wants(text,warnings):return False
        from .conversation import kind
        from .copilot_voice import wake_command
        from .room_talk import aimed_elsewhere
        return aimed_elsewhere(text) and kind(self.session_memory,text,self.action_catalog) is None and wake_command(text,warnings,catalog=self.action_catalog,bindings=self.action_bindings,memory=self.session_memory) in (None,'status','shortcut')

    def could_be_question(self,text):
        import sqlite3
        from .understand import maybe
        try:return maybe(self.kb,text)
        except (sqlite3.Error,OSError,ValueError):return False

    def work_out_voice(self,text):
        """A sentence the listening filters dropped: the model may take it for one of Nexus's fixed questions, else nothing is said.

        Only the question goes on (never the sentence itself), through the same filters as any spoken question."""
        if self.worker is not None or self.question.text().strip():return
        from .understand import fixed
        model=self.model.text().strip();profile=preferences(self.kb);before=self.talk.last();found=[]
        def work():found.append(self.understood(text,Ollama(model,profile.get('performance','light')),profile,before));return ''
        def judged(_):
            meant=found[0] if found else None
            if meant is None or not (meant[1] or fixed(meant[0])):
                self.voice_status.setText('Voice not sent: it did not sound like a question for Nexus.')
                self.voice_note=(f'Last heard "{text[:80]}": not sent, it did not sound like a question for Nexus.',time.monotonic());return
            self.output.appendPlainText(f'Heard: {text}\nUnderstood as: {meant[0]}');self.heard_question=meant[0]   # enable() asks it once this job has ended
        self.run_job(work,judged)

    def helper_reply(self,question,origin):
        """The co-pilot helper's answer to a wording understand.py chose. Read-only: a deal or a command never comes from there."""
        routed=self.copilot_route(question,origin)
        return routed[1] if routed is not None and routed[0]=='reply' else "I couldn't find an answer to that. Try asking it another way."

    def list_game_actions(self):
        if self.action_worker is not None:return
        passphrase=self.ask_telemetry_passphrase()
        if not passphrase:return
        from .official_telemetry import list_actions
        from .game_actions import catalog_report
        def work():
            try:catalog=list_actions(passphrase)
            except ConnectionError as exc:return 'ERROR\n'+str(exc)
            self.action_catalog=catalog
            return catalog_report(catalog)
        self.start_action_worker(work)

    def auto_list_actions(self):
        """Read-only and once per connection: fetch the game's action list when frames first arrive, so spoken and typed
        actions work without a manual /actions. Lists only; every action is still proposed and confirmed one at a time."""
        if self.closing or self.action_catalog or self.action_worker is not None or self.actions_auto_tried or not self.telemetry_passphrase:return
        if self.live_state.snapshot()[0]!='Receiving frames':return
        self.actions_auto_tried=True;passphrase=self.telemetry_passphrase
        from .official_telemetry import list_actions
        from .game_actions import allowed_actions
        def work():
            try:catalog=list_actions(passphrase)
            except ConnectionError as exc:return 'ERROR\nCould not load the game action list: '+str(exc)+' Say "list game actions" or type /actions to retry.'
            self.action_catalog=catalog
            if not catalog:return 'The game listed no actions. Set Game Telemetry Actions to Yes in the game options, then type /actions.'
            return f'Game actions ready: {len(allowed_actions(catalog))} listed by the game. Say one, for example "landing gear down".'
        self.start_action_worker(work,switch=False)
    def start_action_worker(self,work,switch=True,completed=None):
        self.action_worker=Worker(work)
        def finished(text):
            for step in completed or ():
                self.session_memory.record_action(step.action,step.origin)
            if switch:self.tabs.setCurrentIndex(0)
            if text.startswith('ERROR\n'):
                text=text[6:]
                if 'rejected the passphrase' in text:self.drop_rejected_passphrase()
            self.output.appendPlainText(text);self.crew.result(text)
            for action,label in (('v_flightready','Flight ready'),('v_close_all_doors','Close all doors'),
                                 ('v_lock_all_doors','Lock doors'),('v_unlock_all_doors','Unlock doors'),
                                 ('v_lights_on','Lights on'),('v_lights_off','Lights off'),
                                 ('v_light_amplification_on','Night vision on'),('v_light_amplification_off','Night vision off')):
                head=f'Game action {action}: '
                if text.startswith(head) and not self.closing:
                    reason=text[len(head):]
                    if reason!='Sent to the game.':self.action_notice(f'{label} failed. {reason}')
                    else:
                        state=self.live_state
                        ship=state.snapshot()[1].get('ship_class')
                        QTimer.singleShot(5000,self,lambda a=action:self.check_action_state(a,state,ship))
        self.action_worker.done.connect(finished)
        self.action_worker.finished.connect(self.action_worker_done)
        self.action_worker.start()

    def action_notice(self,line):
        self.output.appendPlainText(line)
        self.voice_note=(line,time.monotonic())
        self.voice_status.setText(line)
        if self.can_speak_notice():self.speak(line)

    def check_action_state(self,action,state,ship):
        from .ship_commands import unconfirmed
        if self.closing or state is not self.live_state or not ship or self.live_stop is None or self.live_stop.is_set():return
        _,values,fresh=state.snapshot()
        if fresh and values.get('ship_class')==ship and (line:=unconfirmed(action,values)):self.action_notice(line)

    def action_worker_done(self):
        worker,self.action_worker=self.action_worker,None
        if worker is not None:worker.deleteLater()

    def confirm_game_action(self):
        message=self.send_pending_action()
        if message:self.output.appendPlainText(message)
    def send_pending_action(self,switch=True):
        """Send the pending proposal once. Returns why nothing was sent, or None when the send started."""
        if self.action_worker is not None:
            self.action_gate.cancel();return 'A game action request is still in progress. Nothing new sent.'
        passphrase=self.telemetry_passphrase
        if not passphrase:   # checked first so an unsent action does not count against the rate limit
            self.action_gate.cancel();return 'Connect game telemetry first. Nothing sent.'
        try:proposal=self.action_gate.confirm()
        except (LookupError,TimeoutError,PermissionError) as exc:return str(exc)
        self.session_memory.record_action(proposal.action,proposal.origin)
        from .official_telemetry import trigger
        def work():
            status,message=trigger(passphrase,proposal.action,proposal.hold_ms)
            return ('ERROR\n' if status=='ERROR' else '')+f'Game action {proposal.action}: {message}'
        self.start_action_worker(work,switch=switch)
        return None

    def cancel_game_action(self):
        self.output.appendPlainText('Pending game action cancelled. Nothing sent.' if self.action_gate.cancel() else 'No pending game action.')

    def bind_game_action(self):
        from .game_actions import allowed_actions,clean_bindings,save_bindings,normalized,needs_confirmation,destructive
        choices=sorted(a.name for a in allowed_actions(self.action_catalog))
        if not choices:
            self.output.appendPlainText('List game actions first, with telemetry and Game Telemetry Actions enabled.');return
        action,ok=QInputDialog.getItem(self,'Bind game action','Action the game allows:',choices,0,False)
        if not ok or action not in choices:return
        phrase,ok=QInputDialog.getText(self,'Voice phrase','Phrase to say or type (for example “deploy gear”):')
        phrase=normalized(phrase) if ok else ''
        cleaned=clean_bindings({**self.action_bindings,phrase:action})
        if phrase not in cleaned:
            self.output.appendPlainText('That phrase cannot be used.');return
        try:save_bindings(cleaned)
        except OSError as exc:
            self.output.appendPlainText('Could not save bindings ('+type(exc).__name__+').');return
        self.action_bindings=cleaned
        self.output.appendPlainText(f'Bound “{phrase}” to {action}. '+('It can\'t be undone, so Nexus always asks for "confirm action" first.' if needs_confirmation(action,self.action_confirm.currentData()) and destructive(action) else 'Nexus asks for "confirm action" each time.' if needs_confirmation(action,self.action_confirm.currentData()) else 'Saying it sends the action at once, with no second question.'))

    def refresh_live_status(self):
        if self.live_worker is None:return
        if not self.live_worker.isRunning():
            self.live_status.setText(self.live_state.describe());self.live_deck_status.setText(self.live_status.text())
            self.output.appendPlainText(self.live_state.session_debrief())
            self.finish_game_session(self.session_tracker.end())
            self.live_timer.stop();self.terrain_timer.stop();self.live_worker.deleteLater();self.live_worker=None;self.live_stop=None
            self.set_live_options(True)
            if self.telemetry_failure:self.output.appendPlainText(self.telemetry_failure)
            self.refresh_observation_overlay()
            # Owner request 2026-12-20: the game rejected the passphrase (it changed or was regenerated); the stored one is
            # already forgotten, so ask for the current one now. Cancel stops; a wrong paste is rejected and asked again.
            if self.telemetry_failure and 'rejected the passphrase' in self.telemetry_failure and not self.closing:
                QTimer.singleShot(0,lambda:self.start_live_telemetry('The game rejected the saved passphrase (it may have changed). '))
            return
        self.refresh_observation_overlay()
        if not self.live_stop.is_set():
            self.auto_list_actions()
            self.finish_game_session(self.session_tracker.check())   # Log-off: the game stopped sending frames.
            from .activity_advisor import event_advice
            receipts=self.live_state.drain_gameplay_events()
            for receipt in receipts:
                self.output.appendPlainText('Gameplay receipt: '+receipt.describe())
                if receipt.kind in ('GAME_EVENT_TYPE_ACTOR_ENTER_SEAT','GAME_EVENT_TYPE_ACTOR_LEAVE_SEAT'):
                    from .gameplay_events import LABELS
                    self.recent_seats=(self.recent_seats+[LABELS[receipt.kind]])[-2:]
                    self.seat_events.setText('Recent seat events in order    ' + '  \u2192  '.join(self.recent_seats))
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
            combat=self.combat_tick()
            travel_notices=self.travel_notices()
            from .notice_priority import rank_voice,URGENT
            ranked=rank_voice(travel=travel_notices,survival=survival_notices,engineering=engineering_notices,
                              fuel=fuel_notices,assessment=assessment,events=events)
            if combat:ranked=None   # a combat callout just started; other notices stay on screen
            if ranked and self.can_speak_notice(urgent=ranked[0]<=URGENT):self.speak(ranked[1],**({'mood':'alert'} if ranked[0]<=URGENT else {}))
            self.proactive_tick(speak=not ranked and not combat)
        self.live_status.setText('Stopping experimental telemetry…' if self.live_stop.is_set() else self.live_state.describe());self.update_glance()

    def set_combat_callouts(self,on):
        """Remember the choice right away and apply it to the running telemetry session."""
        self.live_state.set_combat(on);self.remember_choice('combat_callouts',on)

    def set_combat_coach(self,on):
        from .combat_coach import Coach
        self.coach=Coach();self.remember_choice('combat_coach',on)

    def remember_choice(self,key,on):
        try:update(self.settings_path,**{key:on})
        except OSError as exc:self.output.appendPlainText('Could not save that choice ('+type(exc).__name__+').')

    def coach_tick(self):
        """A dogfighting tip when nobody is talking and no combat callout was just given. Safety callouts always go first."""
        if self.closing or not self.combat_coach.isChecked():return
        now=time.monotonic();_,values,fresh=self.live_state.snapshot()
        spoken=self.speak_alerts.isChecked()
        busy=(self.capturing() or self.voice_worker is not None or self.action_gate.pending is not None or bool(self.combat_speaker.waiting)
              or self.combat_speaker.last is not None and now-self.combat_speaker.last<self.combat_speaker.GAP or self.talking() or self.held is not None)
        tip=self.coach.update(values if fresh else {},now,quiet=not (spoken and busy),dead=self.live_state.life=='dead',watched=self.combat_alerts.isChecked())
        if tip is None:return
        self.output.appendPlainText('Combat coach: '+tip);self.advice.append((now,tip))
        if spoken:self.speak(tip)

    def mark_state(self):
        """What the header mark shows; keys of core_mark_qt.STATES. Read a few times a second, so it only looks at flags."""
        if self.closing:return 'rest'
        if self.talking():return 'speaking'
        if self.capturing() or self.open_listening_only() and self.open_heard:return 'hearing'
        if self.generation_timer.isActive():return 'thinking'
        return 'listening' if self.recorder.stream is not None or self.wake_armed else 'rest'

    def talking(self):
        return self.speech.state()!=QProcess.ProcessState.NotRunning or bool(self.neural and self.neural.active or self.kokoro is not None and self.kokoro.active)

    def combat_tick(self):
        """Show new combat notices and say the most serious fresh one. True when one was spoken."""
        from .combat_watch import CRITICAL,Life
        now=time.monotonic();notices=self.live_state.drain_combat_notices()
        for _,message in notices:self.output.appendPlainText('Combat watch: '+message);self.advice.append((time.monotonic(),message))
        self.combat_speaker.add(notices,now)
        if self.combat_speaker.waiting:self.chatter.cut()   # made-up talk never holds up a callout
        if self.closing or not self.speak_alerts.isChecked() or self.capturing() or self.voice_worker is not None or self.action_gate.pending is not None:return False
        message=self.combat_speaker.next(now,talking=self.talking())
        if message is None:return False
        mood='calm' if message in Life.DEAD+Life.BACK else 'urgent' if self.combat_speaker.level>=CRITICAL else 'alert'   # nothing to shout about once it is over
        self.speak(message,mood=mood,**({'interject':True} if mood=='calm' else {}));return True      # a calm callout interrupts like the rest

    def terrain_tick(self):
        """Pull-up and collision callouts, four times a second. They cut into Nexus's own speech and skip the notice cooldown,
        because three seconds later they are useless; they never cut into the player's own words."""
        _,values,fresh=self.live_state.snapshot()
        message=self.terrain_watch.update(values if fresh else {},time.monotonic())
        if message is None and not self.closing and not self.combat_tick():self.coach_tick()
        if message is None or self.closing:return
        self.output.appendPlainText('Flight warning: '+message);self.advice.append((time.monotonic(),message))
        window=getattr(self,'flight_watch',None)
        if window is not None and window.official and window.voice.isChecked():return   # that window speaks its own
        if self.speak_alerts.isChecked() and not self.capturing() and self.voice_worker is None:
            from .voice_mood import mood_for_warning
            self.speak(message,mood=mood_for_warning(message))

    def set_proactive_level(self,*_):
        level=self.proactive_level.currentData()
        self.anticipator.level=level if isinstance(level,str) else 'normal'

    def proactive_tick(self,speak=True):
        """Show new proactive tips and speak at most one when the notice gate and the tip budget allow. Advice only."""
        now=time.monotonic()
        _,values,fresh=self.live_state.snapshot()
        values=values if fresh else {}
        if fresh:self.mfd_boarding(values)
        goal=None if self.private_conversation.isChecked() else self.session_memory.goal
        for tip in self.anticipator.update(values,now,rate=self.live_state.quantum_rate(values.get('ship_class')),goal=goal):
            self.output.appendPlainText('Co-pilot tip: '+tip.message);self.anticipator.shown(tip,now);self.advice.append((now,tip.message))
            if tip.plan and not self.session_memory.expects():self.session_memory.ask('power',tip.plan)   # "yes" runs it.
        tip=self.anticipator.ready(now) if speak else None
        # Never talk over a game action that is waiting for the player's confirmation.
        if tip is not None and self.action_gate.pending is None and self.can_speak_notice(urgent=tip.safety):
            from .voice_clips import altitude
            self.anticipator.spoken(tip,now);self.speak(altitude(tip.message),**({'mood':'alert'} if tip.safety else {}))
            if tip.plan and (not self.session_memory.expects() or self.session_memory.pending[0]=='power'):self.session_memory.ask('power',tip.plan)

    def stop_live_telemetry(self):
        if self.live_stop is not None:self.live_stop.set()
        self.live_state.clear('Monitoring stopped')
        self.live_status.setText('Experimental telemetry disabled.');self.update_glance()
        if self.live_worker is not None:
            if not self.live_worker.wait(6000):
                self.live_status.setText('Telemetry still stopping; try again.');self.live_deck_status.setText(self.live_status.text());return False
            self.output.appendPlainText(self.live_state.session_debrief())
            recap=self.finish_game_session(self.session_tracker.end(),speak=False)
            spoken=' '.join(p for p in (recap,self.live_state.spoken_debrief()) if p)
            if spoken and self.can_speak_notice():self.speak(spoken)
            self.live_worker.deleteLater();self.live_worker=None;self.live_stop=None
        self.live_timer.stop();self.terrain_timer.stop();self.set_live_options(True)
        self.refresh_observation_overlay()
        return True

    def learned_trips(self):
        """Timed direct trips for the selected ship (trip_learning), or {} in private mode or when unreadable."""
        from .mission_lifecycle import ledger_for,private_mode
        from .trip_learning import samples
        ship=getattr(getattr(self,'hud_history',None),'ship','')
        if private_mode(self) or not ship:return {}
        try:return samples(ledger_for(self).records(ship),ship)
        except OSError:return {}

    def tonight_sessions(self):
        """(night key, tonight's saved sessions plus the one in progress)."""
        from .session_log import load,of_night,night_of
        key=night_of(time.time())
        return key,of_night(load(DATA/'session_log.json'),key,self.session_tracker.current())

    def show_last_night(self):
        """At launch: the typed summary of the most recent finished night, once."""
        from .session_log import load,last_night,shown,mark_shown
        path=DATA/'session_log.json'
        found=last_night(load(path),shown=shown(path))
        if found is None:return False
        self.output.appendPlainText('Last night\'s summary\n'+found[1])
        mark_shown(found[0],private=self.private_conversation.isChecked(),path=path)
        return True

    def show_calendar(self):
        """At launch: events that are on or a week away, the next org operation, and its spoken reminder."""
        import sqlite3
        from . import event_calendar,org_play
        try:
            lines=[l for l in (event_calendar.notice(self.kb,mark=not self.private_conversation.isChecked()),org_play.notice(self.kb)) if l]
            org_play.remind(self.kb,self.timed_reminders)
        except (sqlite3.Error,OSError,ValueError):return False   # damaged records must not stop the launch
        for line in lines:self.output.appendPlainText(line)
        return bool(lines)

    def finish_game_session(self,ended,speak=True):
        """Show, save and (optionally) speak the recap of game sessions that just ended. Returns the spoken recap or ''."""
        if not ended:return ''
        from .session_log import record,report,spoken
        for session in ended:self.output.appendPlainText(report(session))
        note=record(ended,private=self.private_conversation.isChecked(),path=DATA/'session_log.json')
        if note:self.output.appendPlainText(note)
        recap=spoken(ended[-1])
        if speak and self.can_speak_notice():self.speak(recap)
        return recap

    def travel_notices(self):
        """Show travel notices; an arrival becomes a notice only when you saved a threat report for that place."""
        from .travel_watch import PLACE,threats_here
        result=[]
        for notice in self.live_state.drain_travel_notices():
            if notice.level==PLACE:
                import sqlite3
                try:reports=threats_here(self.kb,notice.place)
                except (sqlite3.Error,OSError) as exc:reports=[];self.output.appendPlainText('Threat report lookup failed ('+type(exc).__name__+').')
                for message in reports:self.output.appendPlainText('Travel watch: '+message);result.append((2,message))
                continue
            self.output.appendPlainText('Travel watch: '+notice.message);result.append((notice.level,notice.message))
        return tuple(result)

    def review_travel(self):
        self.tabs.setCurrentIndex(0);self.output.appendPlainText(self.live_state.travel_report())

    def review_situation(self):
        import sqlite3
        from .contract_intel import report
        text=self.live_ship_line()+self.live_state.situation()
        try:extra=report(self.kb,self.live_state.snapshot()[1])
        except (sqlite3.Error,OSError):extra=[]
        self.tabs.setCurrentIndex(0);self.output.appendPlainText(text+('\n'+'\n'.join(extra) if extra else ''))

    def live_trade_command(self,text):
        """Fill /trade-here and /trade-loop from fresh telemetry: location, a 'balance' budget and, for loops, 'live'
        quantum fuel and 'ship' cargo from ship knowledge. Other text is returned unchanged."""
        import sqlite3
        from .trade_here import fill
        from .trade_loop import fill as loop_fill
        if not text.startswith(('/trade-here','/trade-loop')):return text
        values=self.live_state.snapshot()[1] if self.live_worker is not None else {}
        if not text.startswith('/trade-loop'):return fill(text,values)
        cargo=None
        if values.get('ship_class'):
            from .ship_catalog import by_class
            try:row=by_class(self.kb,values.get('ship_class'))
            except (sqlite3.Error,OSError):row=None
            cargo=row.get('cargo_capacity') if row else None
        return loop_fill(text,values,cargo)

    def live_ship_line(self):
        """Knowledge-base ship name and estimated shield/hull HP for the ship telemetry reports, or ''."""
        import sqlite3
        from .ship_catalog import live_line
        values=self.live_state.snapshot()[1]
        if not values:return ''
        try:line=live_line(self.kb,values)
        except (sqlite3.Error,OSError):line=None
        return (line+'\n') if line else ''

    def review_combat_watch(self):
        self.tabs.setCurrentIndex(0);self.output.appendPlainText(self.live_ship_line()+self.live_state.combat_report())

    def review_gameplay_events(self):
        # P11: when tracking was not ticked, say so here on Operations and turn it on instead of jumping to the deck.
        if not self.live_state.gameplay_events_enabled():
            self.gameplay_events.setChecked(True)
            self.seat_events.setText('Leave the seat and sit down again.' if self.live_worker is not None else 'Connect game telemetry first, then leave the seat and sit down again.')
            if self.live_worker is not None:
                self.live_state.enable_gameplay_events()
                self.live_status.setText('Gameplay event tracking was off for this connection. It is on now: leave and re-enter your seat, then press Show seat and gameplay events again.')
            else:self.live_status.setText('Gameplay event tracking was off. It is ticked now: connect official game telemetry, leave and re-enter your seat, then press Show seat and gameplay events again.')
            return
        if not self.recent_seats:self.seat_events.setText('Tracking enabled. No seat changes recorded yet.')
        self.tabs.setCurrentIndex(0);self.output.appendPlainText(self.live_state.review_gameplay_events())

    def clear_gameplay_events(self):
        self.recent_seats.clear();self.seat_events.setText('No recent seat events.')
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

    def update_operating_mode(self,*_):
        if self.operating_mode.currentIndex() not in (0,1):
            self.operating_mode.setCurrentIndex(0)
            return
        assisted=self.operating_mode.currentIndex()==1
        self.review_image_button.setVisible(assisted)
        self.watch_button.setVisible(assisted)
        if not assisted:self.stop_screenshot_watch()
        self.mode_note.setText(('Review a PNG or JPEG and confirm HUD readings locally. ' if assisted else
                                'Local knowledge and manual HUD readings. ') +
                               'Try “list saved ships”, “select ship Zeus One”, “report shields 40 percent”, “use combat warning preset” or “report ship status”. What you report here is kept apart from live telemetry.')

    def open_ship_status(self):
        from .ship_status import ShipStatus
        if self.ship_status is None:self.ship_status=ShipStatus(self, DATA/'ship-status.ini')
        self.ship_status.showNormal()
        self.ship_status.raise_()
        self.ship_status.activateWindow()

    def edit_ship_callsigns(self):
        from .ship_voice import ship_names
        from . import ship_callsigns
        ship=self.hud_history.ship
        if not ship:
            QMessageBox.information(self,'Ship callsigns','Select a named HUD ship first.')
            return
        settings=QSettings(str(DATA/'ship-status.ini'),QSettings.Format.IniFormat)
        try:
            saved=ship_callsigns.read(DATA)
            draft='\n'.join(label for label,target in saved.values() if target.casefold()==ship.casefold())
            while True:
                draft,ok=QInputDialog.getMultiLineText(self,'Ship callsigns — '+ship,
                    'One callsign per line. Remove a line to delete it. Leave blank to clear this ship.\n'
                    'Try “select ship Raven”, “report ship status for Raven” or “list callsigns”.',draft)
                if not ok:return
                try:
                    ship_callsigns.replace(DATA,ship,draft,ship_names(DATA,settings,ship))
                    return
                except ValueError as exc:
                    QMessageBox.warning(self,'Check callsigns',str(exc))
        except OSError:
            QMessageBox.warning(self,'Ship callsigns','Cannot access local ship profiles. Changes were not saved.')

    def choose_history_ship(self):
        from .ship_voice import ship_names,switch_ship
        settings=QSettings(str(DATA/'ship-status.ini'),QSettings.Format.IniFormat)
        try:
            choices=['']+ship_names(DATA,settings,self.hud_history.ship)
            name,ok=QInputDialog.getItem(self,'HUD ship and history',
                'Select or type a ship nickname to load its HUD profiles and save its last 100 reviews locally.\n'
                'Leave blank for shared profiles and session-only history. Switching clears current HUD readings and stops folder monitoring.',
                choices,choices.index(self.hud_history.ship),True)
            if not ok:return
            name=' '.join(name.split())
            switch_ship(self,DATA,settings,name)
        except (ValueError,OSError) as exc:
            QMessageBox.warning(self,'Ship history',str(exc))

    def discard_background_review(self):
        if self.background_review is not None:
            self.background_review.discard()
            self.background_review=None

    def stop_screenshot_watch(self):
        self.discard_background_review()
        self.screenshot_timer.stop()
        if self.screenshot_watch is not None:
            self.screenshot_watch.stop.set()
            self.screenshot_watch=None
        self.watch_button.setText('Watch screenshot folder…')
        self.watch_note.clear()
        self.watch_note.hide()

    def toggle_screenshot_watch(self):
        if self.screenshot_watch is not None:
            self.stop_screenshot_watch()
            return
        if self.closing or self.operating_mode.currentIndex()!=1:return
        from .screenshot_watch import ScreenshotWatch
        folder=QFileDialog.getExistingDirectory(self,'Choose a dedicated local HUD screenshot folder')
        if not folder or self.closing or self.operating_mode.currentIndex()!=1:return
        self.screenshot_watch=ScreenshotWatch(folder)
        self.watch_button.setText('Stop watching screenshots')
        self.watch_note.setText('Checking existing files…')
        self.watch_note.show()
        self.screenshot_watch.start()
        self.screenshot_timer.start()

    def check_screenshots(self):
        watch=self.screenshot_watch
        if watch is None or self.closing or self.operating_mode.currentIndex()!=1:return
        if watch.error:
            self.stop_screenshot_watch()
            self.watch_note.setText('Monitoring stopped. Folder unavailable.')
            self.watch_note.show()
            return
        if not watch.ready:return
        if self.reviewing_image:return
        path=watch.take()
        if path is not None:
            from .assisted_review import prepare_review
            self.discard_background_review()
            try:
                self.background_review=prepare_review(self,path)
            except (ValueError,OSError,MemoryError):
                self.watch_note.setText('Skipped unreadable screenshot. Still watching for new images.')
                return
        pending=self.background_review
        if pending is None:
            note='New screenshots are scanned locally. Return here to review.'
        elif pending.busy():
            note='Scanning the newest screenshot locally…'
        else:
            note='Screenshot ready for review.'
        self.watch_note.setText(f'Watching {watch.folder} this session. {note}')
        focused=self.isActiveWindow() or (self.ship_status is not None and self.ship_status.isActiveWindow())
        if (pending is None or pending.busy() or not focused or self.isMinimized()
                or QApplication.activeModalWidget() is not None or QApplication.activePopupWidget() is not None):return
        self.background_review=None
        self.open_hud_review(prepared=pending)

    def scan_contract(self):
        if self.closing:return
        from .contract_scan_qt import scan
        scan(self,DATA)

    def report_price(self):
        if self.closing:return
        import sqlite3
        from .price_report_qt import open_report
        try:open_report(self,self.kb,DATA,private=self.private_conversation.isChecked())
        except (sqlite3.Error,OSError,ValueError) as exc:QMessageBox.warning(self,'Price report',f'I could not read the saved prices ({type(exc).__name__}).')

    def review_hud_image(self):
        if self.operating_mode.currentIndex()!=1 or self.closing:return
        path,_=QFileDialog.getOpenFileName(self,'Choose a HUD screenshot','','Screenshots (*.png *.jpg *.jpeg)')
        if path:self.open_hud_review(path)

    def open_hud_review(self,path=None,*,prepared=None):
        from .assisted_review import review
        self.reviewing_image=True
        try:values=prepared.present() if prepared is not None else review(self,path)
        except (ValueError,OSError) as exc:
            QMessageBox.warning(self,'Screenshot unavailable',str(exc) if isinstance(exc,ValueError) else 'Unable to read this file.')
            return
        finally:self.reviewing_image=False
        if not values or self.closing or self.operating_mode.currentIndex()!=1:return
        now=time.monotonic()
        for field,value in values.items():self.manual_awareness.update(field,value,now)
        try:self.hud_history.record(values)
        except OSError:
            QMessageBox.warning(self,'History unavailable','Current readings updated. This review could not be saved to disk.')
        self.review_manual_readings()
        self.announce_manual_warning()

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
        self.announce_manual_warning()

    def announce_manual_warning(self):
        if self.manual_alerts.isChecked():
            messages=self.manual_awareness.new_warnings(time.monotonic())
            if messages and self.can_speak_notice():self.speak(messages[0])

    def review_manual_readings(self):
        self.tabs.setCurrentIndex(0);self.output.appendPlainText(self.manual_awareness.report(time.monotonic()))
    def clear_manual_readings(self):
        if self.hud_history.ship and QMessageBox.question(self,'Clear ship history?',
                'Delete all saved reviews for the selected ship and clear current HUD readings?',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        try:self.hud_history.clear()
        except OSError as exc:
            QMessageBox.warning(self,'History unavailable',str(exc))
            return
        self.manual_awareness.clear()
        self.output.appendPlainText('Manual HUD observations and screenshot history cleared.')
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
        if not self.patch_schedule.isChecked() or time.monotonic()<self.next_patch_check or not self.idle_for_checks():return
        if self.worker is not None:return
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

    def load_stats_file(self):
        from .stats_file import load
        path,_=QFileDialog.getOpenFileName(self,'Choose the stats file','','Stats file (*.json)')
        if path:self.knowledge_job(lambda:load(self.kb,path),self.diagnostics.setPlainText,'Loading the stats file. You can keep talking to Nexus.')
    def read_game_stats(self):
        from .game_reader import refresh,remember,saved,wiki
        program=saved(DATA)
        if not program:
            program,_=QFileDialog.getOpenFileName(self,'Where is Nexus-RDR.exe?','','Game file reader (Nexus-RDR*.exe)')
            try:
                if program:remember(DATA,program)
            except (OSError,ValueError) as exc:self.diagnostics.setPlainText(str(exc) if isinstance(exc,ValueError) else f'Not saved ({type(exc).__name__}).');return
        seen,result=self.knowledge_seen(),{}
        def work(report):
            return refresh(self.kb,DATA,program,lambda kb,progress:wiki(kb,progress,seen,result),extras=self.starstrings.extras,progress=report)
        def done(text):
            self.remember_knowledge(result);self.diagnostics.setPlainText(text)
        self.knowledge_job(work,done,'Updating all knowledge. This can take several minutes; you can keep talking to Nexus.',progress=True)
    def knowledge_job(self,work,done,message,progress=False):
        """A long knowledge job on the knowledge worker, not run_job, which closes the open microphone until the job ends."""
        if self.closing:return False
        if self.knowledge_worker is not None:
            self.diagnostics.setPlainText('A knowledge update is still running. Try again when it finishes.');return False
        worker=Worker(work,reports_progress=progress)
        if progress:worker.progress.connect(lambda line:None if self.closing else self.diagnostics.appendPlainText(str(line)[:300]))
        worker.done.connect(lambda text:None if self.closing else done(text))
        def ended():
            self.knowledge_worker=None;worker.deleteLater()
        worker.finished.connect(ended);self.knowledge_worker=worker
        self.diagnostics.setPlainText(message);worker.start();return True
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
        path,_=QFileDialog.getOpenFileName(self,'Select a HangarXPLOR shiplist or normalized hangar export','','Hangar exports (*.json *.csv)')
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
        if self.worker is not None or self.voice_in_use():return
        from .editor_qt import LoadoutEditor
        LoadoutEditor(self.kb,self).exec()
    def open_recursive_editor(self):
        if self.worker is not None or self.voice_in_use():return
        from .configuration_qt import ConfigurationEditor
        ConfigurationEditor(self.kb,self).exec()
    def full_import_blocked(self):
        if self.pending_delta is not None or self.pending_acquisition is not None:
            self.diagnostics.setPlainText('Cancel queued knowledge updates before full replacement.');return True
        return False

    def knowledge_replaced(self,report):
        """A whole other knowledge base was loaded: what was noted as saved no longer describes it."""
        self.diagnostics.setPlainText(report)
        if str(report).startswith(('Operation failed:','Snapshot import failed')):return
        for key in self.knowledge_sync_settings.allKeys():
            if key=='launch_version' or key.startswith('success_scope/'):self.knowledge_sync_settings.remove(key)
        self.knowledge_sync_settings.sync()

    def download_knowledge(self):
        from .acquisition import download_snapshot
        url,ok=QInputDialog.getText(self,'Snapshot source','Trusted HTTPS .zip or .json URL (no credentials):')
        if not ok:return
        digest,ok=QInputDialog.getText(self,'Verify source','Independently trusted SHA-256:')
        if not ok:return
        if QMessageBox.question(self,'Download and replace knowledge?','This makes an internet request, verifies the snapshot and creates a complete private recovery backup before replacing knowledge and rollback history. Continue?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        if self.full_import_blocked():return
        self.run_job(lambda:download_snapshot(self.kb,url.strip(),digest.strip(),recoverable=True),self.knowledge_replaced)
    def inference_preferences(self):
        return {**{key:str(field.currentData()) for key,field in self.inference_fields.items()},
                'temperature_percent':str(self.temperature.value())}

    def update_inference_budget(self,*_):
        from .inference_settings import effective
        from .intelligence import PROFILES
        (ctx,predict,_),temperature=effective(PROFILES[self.performance.currentText()],self.inference_preferences())
        self.inference_budget.setText('Knowledge-only mode: no inference.' if not ctx else
            f'Manual ceiling: {ctx:,} context tokens / {predict:,} generated tokens / temperature {temperature:.2f}.')
        self.inference_budget.fit_height()

    def refresh_installed_models(self):
        from .model_policy import selectable_models
        if self.run_job(lambda:json.dumps(selectable_models()),self.render_installed_models):
            self.installed_model_status.setText('Reading local model inventory…');self.installed_model_status.fit_height()

    def render_installed_models(self,raw):
        from .model_policy import selectable_models
        self.installed_model.clear()
        self.installed_model.addItem('Select an installed model',None)
        try:
            models=json.loads(raw)
            if not isinstance(models,list) or len(models)>512:raise ValueError('Invalid inventory')
            models=selectable_models(inventory=models)
        except (ValueError,TypeError,RecursionError):
            self.installed_model.setEnabled(False)
            self.installed_model_status.setText('Ollama inventory unavailable. Start the local server and refresh; manual model name is unchanged.')
            self.installed_model_status.fit_height();return
        for name in models:self.installed_model.addItem(name,name)
        self.installed_model.setEnabled(bool(models));self.sync_installed_model_selection(self.model.text())
        self.installed_model_status.setText(
            f'{len(models)} selectable model(s). Save settings to retain your choice. No models downloaded.' if models else
            'No selectable local model names reported. Manual model name unchanged.')
        self.installed_model_status.fit_height()

    def sync_installed_model_selection(self,text):
        self.installed_model.setCurrentIndex(max(0,self.installed_model.findData(text.strip())))

    def select_installed_model(self,index):
        name=self.installed_model.itemData(index)
        if name:self.model.setText(name)

    def review_model_fit(self):
        from .model_estimates import review
        draft={**self.hardware_profile(),**self.inference_preferences(),
               'verbosity':self.verbosity_fields['verbosity'].currentText()}
        model=self.model.text().strip()
        if self.run_job(lambda:review(draft,model),self.diagnostics.setPlainText):
            self.tabs.setCurrentIndex(3)
            self.diagnostics.setPlainText('Reading installed model sizes and current hardware headroom…')

    def check_model(self):
        from .acquisition import model_readiness
        model=self.model.text().strip()
        self.run_job(lambda:model_readiness(model),self.diagnostics.setPlainText)
    def setup_local_ai(self,*,quiet=False):
        """Guided check. quiet=True (startup) prints only when something still needs doing."""
        from .ai_setup import check
        model=self.model.text().strip()
        result=[]
        dedicated=self.dedicated_gpu.isChecked()
        def work():
            result.append(check(model,dedicated=dedicated));return result[0].report()
        def finished(text):
            state=result[0] if result else None
            if state is None:self.output.appendPlainText(text);return
            if quiet and state.ready:return
            self.tabs.setCurrentIndex(0)
            self.output.appendPlainText('\n'+text+('\nSettings > Local AI > Set up local AI walks you through it.' if quiet else ''))
            if quiet:return
            if state.running and not state.model_installed and not state.error:QTimer.singleShot(0,lambda:self.offer_model_download(model))
            elif state.ready:QTimer.singleShot(0,lambda:self.offer_test_reply(model))
        self.run_job(work,finished)

    def offer_model_download(self,model):
        size=' (about 2 GB)' if model=='qwen2.5:3b' else ''
        if QMessageBox.question(self,'Download model?',f'Ask Ollama to download {model}{size} now? Ollama fetches it from its model library. You can stop the download with Cancel generation.')!=QMessageBox.StandardButton.Yes:
            self.output.appendPlainText('No download started. You can also run: ollama pull '+model);return
        from .ai_setup import pull
        from threading import Event
        cancel=Event();status=['Starting download…']
        def progress(text):status[0]=text
        def work():
            try:return pull(model,cancel,progress)
            except (OSError,ValueError) as exc:return f'Download failed ({type(exc).__name__}). Check Ollama, or run: ollama pull {model}'
        timer=QTimer(self);timer.setInterval(500);timer.timeout.connect(lambda:self.generation_progress.setText('Model download: '+status[0]))
        def finished(text):
            timer.stop();timer.deleteLater();self.generation_cancel=None;self.cancel_generation_button.setEnabled(False);self.generation_progress.clear()
            self.output.appendPlainText(text)
            if text.endswith('downloaded.'):QTimer.singleShot(0,lambda:self.offer_test_reply(model))
        if self.run_job(work,finished):
            self.generation_cancel=cancel;self.cancel_generation_button.setEnabled(True);timer.start()

    def offer_test_reply(self,model):
        if QMessageBox.question(self,'Test the local AI?',f'Send one short test message to {model}? It loads the model into memory for a few seconds. Best done outside gameplay.')!=QMessageBox.StandardButton.Yes:return
        from .ai_setup import test_reply
        self.run_job(lambda:test_reply(model)[1],self.output.appendPlainText)

    def copy_model_setup(self):
        from .core import validate_local_model
        model=self.model.text().strip()
        try:validate_local_model(model)
        except ValueError as exc:self.voice_status.setText(str(exc));return
        QApplication.clipboard().setText('ollama pull '+model)
        self.voice_status.setText('Command copied. Install Ollama from its official site first; review and run in your terminal. No download started.')
    def save_settings(self):
        if self.worker is not None:
            self.settings_message('Finish the active operation before saving settings.');return
        if self.settings_problem=='locked':
            self.settings_message('Not saved: these are default settings, because your saved ones could not be read when Nexus opened. Close and reopen Nexus first.');return
        try:
            from .core import validate_local_model
            validate_local_model(self.model.text().strip())
            from .model_policy import validate_configuration
            validate_configuration(self.gpu_adapter.text().strip(),self.gpu_bound.isChecked(),self.resource_fields['vram_total'].value(),self.resource_fields['vram_reserve'].value())
            from .game_input_policy import validate_mappings
            command_keys=validate_mappings({phrase:field.text() for phrase,field in self.voice_command_keys.items()},strict=True)
            update(self.settings_path,**dict(own_voice=self.own_voice.currentData() or '',own_voice_warnings=self.own_voice_warnings.isChecked(),thinking_sound=self.thinking_sound.isChecked(),ai_gpu_default_applied=True,voice_command_keys=command_keys,model=self.model.text().strip(),whisper_path=self.whisper_path.text().strip(),voice=self.voice.text().strip(),wake_phrase=self.wake_phrase.text().strip(),wake_copilot_applied=True,listen_mode=self.listen_mode.currentData() or 'always',telemetry_on_launch=self.telemetry_launch.isChecked(),rate=self.rate.value(),volume=self.volume.value(),speak_replies=self.speak_replies.isChecked(),speak_alerts=self.speak_alerts.isChecked(),combat_callouts=self.combat_alerts.isChecked(),combat_coach=self.combat_coach.isChecked(),understand=self.understand.isChecked(),reactions=self.reactions.enabled.isChecked(),ship_remarks=self.reactions.ships.isChecked(),game_log=self.reactions.log.isChecked(),voice_stop=self.voice_stop.isChecked(),controller=self.crew.enabled.isChecked(),controller_voice=self.crew.voices.currentData(),chatter=self.chatter.enabled.isChecked(),chatter_often=self.chatter.often.currentData(),chatter_volume=self.chatter.level.value(),event_sounds=self.event_sounds.enabled.isChecked(),event_sounds_volume=self.event_sounds.level.value(),proactive_level=self.proactive_level.currentData(),proactive_muted=sorted(self.anticipator.muted),copilot_on_launch=self.copilot_on_launch.isChecked(),action_confirm=self.action_confirm.currentData(),run_ai_picks=self.run_ai_picks.isChecked(),whisper_auto_download=self.whisper_auto.isChecked(),alerts=self.alerts.isChecked(),overlay_opacity=self.legacy_overlay_opacity,ui_font_size=self.ui_font_size.value(),piper_executable=self.piper_executable.text(),piper_model=self.piper_model.text(),kokoro_enabled=self.kokoro_enabled.isChecked(),kokoro_voice=self.kokoro_voice.currentData() or 'nexus_signature',kokoro_emma_applied=True,kokoro_signature_applied=True,voice_expression=self.voice_expression.currentData(),voice_clips=self.voice_clips.isChecked(),comms_effect=self.comms_effect.currentData() or 'off',comms_off_applied=True,endpoint_ms=self.endpoint_value(),talk_key=self.global_voice.combo,talk_key_on=self.talk_wanted,talk_hold=self.global_hold.isChecked(),stop_key=self.global_stop.combo,talk_button=self.stick_buttons.saved('talk'),silence_button=self.stick_buttons.saved('silence'),**{'piper_'+name:field.text() for name,field in self.piper_personas.items()}))
            preferences(self.kb,'callsign',self.callsign.text().strip());preferences(self.kb,'pack',self.pack.currentData() or 'custom')
            preferences(self.kb,'home',self.home_location.text().strip());preferences(self.kb,'banter',self.banter.currentData() or 'some')
            preferences(self.kb,'persona',self.persona.currentText()); preferences(self.kb,'performance',self.performance.currentText()); preferences(self.kb,'tools','on' if self.model_tools.isChecked() else 'off'); preferences(self.kb,'memory','on' if self.older_memory.isChecked() else 'off')
            for key,field in self.verbosity_fields.items():preferences(self.kb,key,field.currentText())
            for key,value in self.inference_preferences().items():preferences(self.kb,key,value)
            preferences(self.kb,'private','on' if self.private_conversation.isChecked() else 'off')
            previous_hardware=preferences(self.kb)
            preferences(self.kb,'workload',self.workload.currentText());preferences(self.kb,'gpu_adapter',self.gpu_adapter.text().strip());preferences(self.kb,'hybrid','on' if self.hybrid.isChecked() else 'off');preferences(self.kb,'gpu_bound','on' if self.gpu_bound.isChecked() else 'off')
            preferences(self.kb,'ai_gpu','dedicated' if self.dedicated_gpu.isChecked() else 'shared')
            for key,field in self.resource_fields.items():preferences(self.kb,key,str(field.value()))
            for key,field in self.advanced_preferences.items():preferences(self.kb,key,'on' if field.isChecked() else 'off')
            from .model_policy import DEFAULTS as policy_defaults
            draft=self.hardware_profile()
            if any(previous_hardware.get(k,policy_defaults[k])!=draft[k] for k in policy_defaults):
                self.resource_epoch+=1;self.resource_monitor.clear()
                if self.resource_monitor_enabled.isChecked():
                    self.set_resource_monitor_status('Saved policy changed; waiting for a fresh sample.')
                    self.sample_resources()
            self.settings_message('Settings saved locally at '+eastern.clock(time.time(),True)+'.')
            self.crew_editor.save_with_settings()
        except ValueError as exc:self.settings_message('Settings not saved: '+str(exc)[:240])
        except Exception as exc: self.settings_message('Settings not saved: '+type(exc).__name__)
    def settings_message(self,text):
        """Show save/download results on the Settings page itself (voice_status lives on the Command deck)."""
        self.voice_status.setText(text)
        if hasattr(self,'settings_status'):self.settings_status.setText(text)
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
        model=self.model.text().strip(); context=self.current_context();aware=self.situation_args()
        monitor=self.resource_monitor if self.resource_monitor_enabled.isChecked() else None
        timings=None if self.private_conversation.isChecked() else self.inference_session
        def work():
            profile=preferences(self.kb)
            return answer(command,self.kb,Ollama(model,profile.get('performance','light')),context,**aware,resource_monitor=monitor,inference_session=timings)
        if self.run_job(work,lambda text:self.show_command_reply(command,text)):self.output.appendPlainText('\nYou: '+command)
    def select_model(self):
        path=QFileDialog.getExistingDirectory(self,'Local faster-whisper model folder')
        if path:self.whisper_path.setText(path)
    def download_whisper(self):
        from . import whisper_setup
        names=list(whisper_setup.MODELS);labels=[whisper_setup.describe(n) for n in names]
        choice,ok=QInputDialog.getItem(self,'Download Whisper model','Model (English only):',labels,names.index(whisper_setup.DEFAULT),False)
        if not ok:return
        name=names[labels.index(choice)];spec=whisper_setup.MODELS[name]
        if QMessageBox.question(self,'Download Whisper model',f"Download {name} (about {spec['size_mb']} MB) from huggingface.co ({spec['repo']}) into the Nexus data folder? The model file is checked against a pinned SHA-256 before it is used.")!=QMessageBox.StandardButton.Yes:return
        def finished(text):
            if text.startswith('WHISPER_OK '):
                self.whisper_path.setText(text[len('WHISPER_OK '):])
                self.settings_message(f'Whisper {name} downloaded and selected. Click Save settings to keep it.')
            else:self.settings_message(text[:300])
        self.settings_message(f'Downloading Whisper {name}…')
        if not self.run_job(lambda report:whisper_setup.run(DATA,name,report=report),finished,progress=self.settings_message,label='Whisper download'):
            self.settings_message('Another operation is running. Try the Whisper download again when it finishes.')
    def auto_whisper(self):
        """Launch: select an already-downloaded base.en, or fetch it on its own worker (buttons stay usable)."""
        if self.closing or self.whisper_path.text().strip() or not self.whisper_auto.isChecked() or self.whisper_worker is not None:return False
        from . import whisper_setup
        name=whisper_setup.DEFAULT
        if name in whisper_setup.installed(DATA):
            self.use_downloaded_whisper(str(whisper_setup.target(DATA,name)));return True
        import threading
        self.whisper_cancel=cancel=threading.Event()
        worker=Worker(lambda report:whisper_setup.run(DATA,name,report=report,cancel=cancel),reports_progress=True)
        worker.progress.connect(self.settings_message);worker.done.connect(self.auto_whisper_done)
        def finished():
            self.whisper_worker=None;self.whisper_cancel=None;worker.deleteLater()
        worker.finished.connect(finished);self.whisper_worker=worker
        self.settings_message(f'Downloading Whisper {name} (about {whisper_setup.MODELS[name]["size_mb"]} MB) for voice commands…')
        worker.start();return True
    def auto_whisper_done(self,text):
        if self.closing:return
        if text.startswith('WHISPER_OK '):self.use_downloaded_whisper(text[len('WHISPER_OK '):])
        else:
            self.settings_message(text[:300]);self.output.appendPlainText(text[:300]+' Try Settings > Listening > Download Whisper model.')
    def use_downloaded_whisper(self,path):
        """Select the model and save only whisper_path, so other unsaved edits in Settings stay drafts."""
        if self.whisper_path.text().strip():return
        self.whisper_path.setText(path)
        try:
            update(self.settings_path,whisper_path=path)
            self.settings_message('Whisper base.en is ready and selected for voice commands.')
        except OSError as exc:self.settings_message(f'Whisper selected but not saved ({type(exc).__name__}). Click Save settings.')
        self.output.appendPlainText('Whisper voice model ready. Say your wake phrase to talk to Nexus.')
    def select_piper(self):
        path,_=QFileDialog.getOpenFileName(self,'Select a trusted standalone Piper executable','','piper.exe (piper.exe)')
        if path:
            self.neural_enabled.setChecked(False); self.piper_executable.setText(path)
    def rescan_sound(self):
        """Look for sound devices that were plugged in after Nexus started. False while something is recording or playing."""
        from .voice import rescan
        with self.hold_listening():
            if self.capturing() or self.talking():return False
            self.stop_listener.close();return rescan()
    def refresh_outputs(self,again=False):
        """again: the player asked, so newly plugged in devices are looked for too."""
        try:
            if again and not self.rescan_sound():self.voice_status.setText('Nexus is still using the sound. Try again in a moment to find devices you just plugged in.')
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
        if self.wake_listening_only():self.stop_wake()   # co-pilot mode opens it again afterwards
        if not self.voice_profile_idle() or self.wake_armed or self.wake.state()!=QProcess.ProcessState.NotRunning or self.speech.state()!=QProcess.ProcessState.NotRunning or (self.neural and self.neural.active or self.kokoro is not None and self.kokoro.active):
            self.voice_status.setText('Stop voice capture, wake, playback and active operations before checking configuration.');return
        args=dict(device=self.mic.currentData(),whisper=self.whisper_path.text().strip(),phrase=self.wake_phrase.text(),neural=self.neural_enabled.isChecked(),executable=self.piper_executable.text().strip(),voices={'piper_model':self.piper_model.text(),**{'piper_'+name:field.text() for name,field in self.piper_personas.items()}},persona=self.persona.currentText(),volume=self.volume.value())
        if self.run_job(lambda:report(**args),self.diagnostics.setPlainText):self.tabs.setCurrentIndex(3)

    def refresh_mics(self,again=False):
        try:
            previous=self.mic.currentData();old_label=self.mic.currentText();busy=again and not self.rescan_sound()
            values=devices(); self.mic.clear(); self.mic.addItem('System default',None)
            for idx,name in values:self.mic.addItem(f'{idx}: {name}',idx)
            match=self.mic.findData(previous)
            if again and previous is not None and (match<0 or self.mic.itemText(match)!=old_label):
                # A new device moves the numbers of the others: the same name is the same microphone.
                self.noise_reference=None;self.noise_device=None
                name=self.everyday.name(old_label);match=next((i for i in range(1,self.mic.count()) if self.everyday.name(self.mic.itemText(i))==name),-1)
                old_label=self.mic.itemText(match)
            if previous is not None and match>=0 and self.mic.itemText(match)==old_label:self.mic.setCurrentIndex(match)
            elif previous is not None:
                self.voice_status.setText('Previous input is no longer an exact match. System default selected; review before recording.');return
            self.voice_status.setText(f'{len(values)} microphone inputs found.'+(' Nexus is still using the sound: try again in a moment to find one you just plugged in.' if busy else ''))
        except Exception as exc: self.voice_status.setText('Audio unavailable: '+type(exc).__name__)
    def set_global_hotkey(self, enabled):
        try:
            if enabled: self.global_voice.enable(int(self.winId()))
            else:
                if self.talk_source=='key':self.finish_recording()
                self.global_voice.disable()
            self.talk_wanted=enabled;self.remember_choice('talk_key_on',enabled)
            self.voice_status.setText(f'Talk key on: {self.global_voice.combo}.' if enabled else 'Talk key off.')
        except (OSError,ValueError) as exc:
            self.hotkey_enabled.blockSignals(True); self.hotkey_enabled.setChecked(self.global_voice.hwnd is not None); self.hotkey_enabled.blockSignals(False); self.voice_status.setText(str(exc))
    def change_talk_key(self,combo):
        """A new talk key. When Windows refuses it, the old one stays."""
        old=self.global_voice.combo
        if combo==self.global_stop.combo:self.talk_key.show_key(old);self.voice_status.setText(f'{combo} already stops Nexus talking. Pick another key.');return
        if self.swap_key(self.global_voice,combo,self.hotkey_enabled.isChecked()):self.remember_choice('talk_key',combo)
        else:self.talk_key.show_key(old)
    def change_stop_key(self,combo):
        old=self.global_stop.combo
        if combo and combo==self.global_voice.combo:self.stop_key.show_key(old);self.voice_status.setText(f'{combo} is your talk key. Pick another key.');return
        if self.swap_key(self.global_stop,combo,bool(combo)):self.remember_choice('stop_key',combo)
        else:self.stop_key.show_key(old)
    def swap_key(self,key,combo,on):
        old,was=key.combo,key.hwnd is not None
        try:
            key.disable();key.combo=combo
            if on:key.enable(int(self.winId()))
        except (OSError,ValueError) as exc:
            key.combo=old
            if was:
                try:key.enable(int(self.winId()))
                except (OSError,ValueError):pass
            self.voice_status.setText(str(exc));return False
        self.voice_status.setText(f'{combo} is set.' if combo else 'No key set.');return True
    def start_keys(self):
        """Register the saved keys, once the window is up."""
        if self.closing:return
        self.stick_buttons.start()
        if self.talk_wanted:self.hotkey_enabled.setChecked(True)
        if self.global_stop.combo:
            try:self.global_stop.enable(int(self.winId()))
            except (OSError,ValueError) as exc:self.voice_status.setText(str(exc))
    def nativeEvent(self, eventType, message):
        if sys.platform=="win32" and getattr(self,"global_stop",None) and (self.global_voice.hwnd is not None or self.global_stop.hwnd is not None):
            import ctypes
            from ctypes.wintypes import MSG
            msg=MSG.from_address(int(message))
            if self.global_voice.matches(msg.message,msg.wParam):
                QTimer.singleShot(0,lambda:self.talk_pressed('key')); return True,0
            if self.global_stop.matches(msg.message,msg.wParam):
                QTimer.singleShot(0,self.silence_pressed); return True,0
        return super().nativeEvent(eventType,message)
    def configure_tray_voice(self,enabled):
        if enabled and QMessageBox.question(self,'Background voice questions?',
                'While another window is in front, what you say with your talk key is answered at once instead of waiting in the question box. Only clear speech counts; uncertain speech is discarded. Game actions keep their usual rules.',
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:
            self.tray_voice.blockSignals(True);self.tray_voice.setChecked(False);self.tray_voice.blockSignals(False)
        elif not enabled:
            self.background_capture=False;self.background_pending=None;self.transcript_gate.cancel()
    def configure_tray_wake(self,enabled):
        if enabled and not getattr(self,'copilot_enabling',False) and QMessageBox.question(self,'Allow background wake listener?',
                'An explicitly armed session listens locally for your wake phrase for up to ten minutes, even while hidden. Only recognized, unassisted questions and exact preview commands are submitted. Disarm from the tray at any time. No game inputs are sent.',
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:
            self.tray_wake.blockSignals(True);self.tray_wake.setChecked(False);self.tray_wake.blockSignals(False)
        elif not enabled:self.disarm_conversation()
    def configure_followup_voice(self,enabled):
        if enabled and not getattr(self,'copilot_enabling',False) and QMessageBox.question(self,'Allow bounded follow-up listening?',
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
        # Always-on while co-pilot mode is active (owner request 2026-12-20). 10-min window re-armed by copilot_tick.
        self.background_wake_deadline=time.monotonic()+600
        self.conversation_deadline=self.background_wake_deadline;self.conversation_timer.start();self.conversation_tick()
    def button_moved(self,name,down):
        if name=='talk':self.talk_pressed('button') if down else self.talk_released('button')
        elif down:self.silence_pressed()
    def talk_pressed(self,source):
        """The talk key or button went down (source: 'key' or 'button'). Every rule about it is here; whoever reads the key only reports it."""
        if self.closing:return
        hold=self.global_hold.isChecked();playing=not (self.isVisible() and self.isActiveWindow())
        # Co-pilot mode was already allowed to act on speech without a review, so a press then needs no second permission.
        copilot=self.copilot_saved is not None and self.background_wake_active()
        if self.open_capture:self.cancel_open_listen()   # always listening had begun to hear the same words
        if self.capturing():
            if not hold:self.finish_recording()
            return
        if not self.isVisible() and not (copilot or self.tray_voice.isChecked()):return
        if hold and source=='key' and not self.global_voice.held():return   # let go before Nexus got here
        self.begin_recording()
        if not self.capturing():return
        self.talk_source=source
        if playing and (copilot or self.tray_voice.isChecked()):self.background_capture=True;self.background_origin='wake' if copilot else 'hotkey'
        if hold and source=='key':self.hold_timer.start()      # Windows reports only the press of a registered key
    def talk_released(self,source):
        """Ends a held recording, if this is what started it."""
        if self.global_hold.isChecked() and self.talk_source==source:self.finish_recording()
    def silence_pressed(self):
        """The stop key or button: what is being said or written stops. Later warnings still speak."""
        if not self.closing:self.stop_talking()
    def check_global_hold(self):
        if not self.global_voice.held():self.talk_released('key')
    def start_conversation(self):
        if self.closing:return
        if self.recorder.stream is not None or self.voice_worker is not None:return
        if QMessageBox.question(self,'Hands-free conversation?','For up to 10 minutes while visible, Windows listens for your wake phrase; a short local Whisper recording may be submitted as a question only when recognition diagnostics pass; uncertain or assisted speech requires review. Speech and microphone never overlap. Say no private information. Disarm to stop.')!=QMessageBox.StandardButton.Yes:return
        if not self.whisper_path.text().strip():self.voice_status.setText('Select a local Whisper model first.');return
        if self.closing:return
        self.conversation_deadline=time.monotonic()+600;self.conversation_timer.start();self.conversation_tick()
    def disarm_conversation(self):
        self.followup_pending=False;self.followup_expires=0;self.followup_generation+=1;self.followup_playback=None;self.followup_question=None;self.followup_capture_question=None
        self.transcript_gate.cancel();self.hold_timer.stop();self.talk_source=None;self.background_capture=False;self.background_pending=None;self.background_origin=None;self.background_wake_deadline=0
        if self.noise_capture:
            self.noise_capture=False;self.noise_status.setText('Ambient recording discarded; previous baseline unchanged.')
        if self.training_reference is not None:
            self.training_reference=None
            self.training_result.setPlainText('Training recording discarded.')
        self.conversation_deadline=0;self.conversation_timer.stop();self.wake_capture=False;self.pending_voice=None;self.stop_wake();self.open_heard=False
        if self.recorder.stream is not None:
            self.timer.stop()
            try:self.recorder.stop()
            except Exception:pass
    def conversation_tick(self):
        # Always-on co-pilot: refresh the deadline so listening continues while the mode is on.
        if self.copilot_saved is not None and not self.closing:
            self.background_wake_deadline=time.monotonic()+600
            self.conversation_deadline=self.background_wake_deadline
        if (not self.isVisible() and not self.background_wake_active()) or time.monotonic()+60>self.conversation_deadline:
            self.disarm_conversation();return
        if self.listening_hold:return   # a voice training or vocabulary dialog is open
        if self.wake_armed or self.recorder.stream is not None or self.voice_worker is not None or self.worker is not None or self.question.text().strip() or self.speech.state()!=QProcess.ProcessState.NotRunning or (self.neural and self.neural.active or self.kokoro is not None and self.kokoro.active) or self.dialogue_queue or self.event_sounds.active:
            self.show_not_listening();return
        self.not_listening=''
        if self.followup_pending:
            self.followup_pending=False
            if self.followup_voice.isChecked() and self.background_wake_active() and time.monotonic()<self.followup_expires:
                previous=self.followup_question
                self.begin_recording()
                if self.recorder.stream is not None:
                    self.followup_capture_question=(previous,time.monotonic()) if previous else None
                    self.background_capture=True;self.background_origin='followup';self.timer.start(8000)
                    from .voice_latency import Trace
                    self.voice_trace=Trace('follow-up');self.start_endpoint()
                    self.voice_status.setText('Follow-up microphone open; it closes when you pause (eight seconds at most).');return
        if self.copilot_saved is not None and self.listen_mode.currentData()=='always':self.arm_open_listen()
        else:self.arm_wake()
    def show_not_listening(self):
        """Say once why co-pilot mode is not listening right now, for causes the player can't see from the voice status."""
        why=''
        if self.copilot_saved is not None and self.recorder.stream is None and not self.wake_armed and self.voice_worker is None:
            if self.worker is not None:why='Not listening while Nexus works on an answer or another job.'
            elif self.question.text().strip():why='Not listening: there is a draft in the question box. Send it or clear it.'
        if why and why!=self.not_listening:self.voice_status.setText(why)
        self.not_listening=why
    def start_dialogue(self):
        if self.wake_armed or self.recorder.stream is not None or self.voice_worker is not None:return
        self.stop_speech();self.dialogue_queue=[('balanced','Pilot: Confirm ready for departure.'),('military','Gunner: Station check complete in this demonstration.'),('balanced','Pilot: Acknowledged. Verify actual crew readiness in game.')];self.dialogue_deadline=time.monotonic()+180;self.dialogue_timer.start();self.dialogue_tick()
    def start_crew_briefing(self):
        if self.wake_listening_only():self.stop_wake()
        if not self.isVisible() or self.worker is not None or self.wake_armed or self.recorder.stream is not None or self.voice_worker is not None or self.question.text().strip() or self.conversation_busy() or self.speech.state()!=QProcess.ProcessState.NotRunning or (self.neural and self.neural.active or self.kokoro is not None and self.kokoro.active) or self.dialogue_queue:
            self.voice_status.setText('Finish active conversation, draft or audio before starting a crew briefing.');return
        from .fleet_tools import crew_briefing
        try:lines=crew_briefing(self.kb)
        except Exception as exc:self.voice_status.setText('Crew briefing unavailable: '+type(exc).__name__);return
        self.output.appendPlainText('\n'.join(text for _,text in lines))
        self.stop_speech();self.dialogue_queue=lines;self.dialogue_deadline=time.monotonic()+180;self.dialogue_timer.start();self.dialogue_tick()
    def dialogue_tick(self):
        if time.monotonic()>self.dialogue_deadline or not self.isVisible() or self.worker is not None or self.question.text().strip() or self.wake_armed or self.recorder.stream is not None or self.voice_worker is not None:
            self.stop_speech();return
        if self.speech.state()!=QProcess.ProcessState.NotRunning or (self.neural and self.neural.active or self.kokoro is not None and self.kokoro.active):return
        if not self.dialogue_queue:self.dialogue_timer.stop();return
        persona,text=self.dialogue_queue.pop(0);self.speak(text,persona,sequence=True)

    def arm_extended_wake(self):
        if self.wake_armed:return
        self.wake_deadline=time.monotonic()+600; self.arm_wake()
    def arm_open_listen(self):
        """Co-pilot "always listening" (owner request 2026-12-20): open the microphone without a wake word. The
        end-of-speech detector finds each phrase; it is filtered exactly like words said after the wake phrase."""
        if self.closing or self.wake_trial is not None or self.wake.state()!=QProcess.ProcessState.NotRunning:return
        if self.wake_armed or self.recorder.stream is not None or self.worker is not None or self.voice_worker is not None or self.sound.mic.waiting:return
        if not self.whisper_path.text().strip():self.voice_status.setText('Select a local Whisper model first.');return
        self.begin_recording()
        if self.recorder.stream is None:return
        from .open_mic import silence_ms,waiting_ms
        from .voice_endpoint import Endpointer
        self.open_capture=True;self.recorder.endpointer=Endpointer(silence_ms=silence_ms(self.endpoint_value()),no_speech_ms=waiting_ms(self.everyday.longest.value()*1000),floor=self.open_floor,sensitivity=self.everyday.sensitivity.value());self.endpoint_timer.start()
        note,at=self.voice_note
        self.voice_status.setText('Listening. '+(note if note and time.monotonic()-at<60 else ''))
    def open_listening_only(self):
        """Always-listening capture that has not heard anyone speak yet, so it may be paused for speech or another job."""
        endpointer=self.recorder.endpointer
        return self.open_capture and self.recorder.stream is not None and not (endpointer is not None and endpointer.started) and self.voice_worker is None
    def capturing(self):
        """The microphone is recording something the player said (an always-listening wait does not count)."""
        return self.recorder.stream is not None and not self.open_listening_only()
    def cancel_open_listen(self):
        self.open_capture=False;self.open_heard=False;self.endpoint_timer.stop();self.early.cancel()
        if self.recorder.stream is not None:
            self.timer.stop()
            try:self.recorder.stop()
            except Exception:pass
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
        if self.open_capture:self.cancel_open_listen()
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
            self.begin_recording(); self.wake_capture=self.recorder.stream is not None and time.monotonic()<self.conversation_deadline; self.voice_status.setText('Wake phrase detected. Speak now; Nexus stops listening when you pause (8 seconds at most).') if self.recorder.stream is not None else None
            if self.recorder.stream is not None:
                if self.background_wake_active():self.background_capture=True;self.background_origin='wake'
                from .voice_latency import Trace
                self.voice_trace=Trace('wake');self.timer.start(8000);self.start_endpoint()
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
    @listening_paused
    def add_voice_vocabulary(self):
        if not self.voice_profile_idle():self.vocabulary_status.setText('Another operation is active; try again when it finishes.');return
        query,ok=QInputDialog.getText(self,'Local vocabulary','Search a ship, location or equipment name:')
        if not ok:return
        from .voice_vocabulary import candidates
        def choose(result):
            with self.hold_listening():review(result)
        def review(result):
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

    @contextmanager
    def hold_listening(self):
        """Co-pilot listening pauses while a voice dialog is open, so it can't act on what is said meanwhile or cancel the review;
        the next conversation tick resumes it."""
        self.listening_hold+=1
        try:
            if self.wake_listening_only():self.stop_wake()
            yield
        finally:self.listening_hold-=1

    def voice_profile_idle(self):
        return not self.closing and self.worker is None and self.voice_worker is None and not self.capturing()

    @listening_paused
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

    @listening_paused
    def review_training_candidate(self):
        if not self.voice_profile_idle():return
        if not self.training_candidates:
            self.voice_profile_status.setText('No eligible correction candidate from the latest training trial.');return
        source,replacement=self.training_candidates[0]
        self.approve_voice_rule(source,replacement)
        self.training_candidates=()

    @listening_paused
    def remove_voice_correction(self):
        if not self.voice_profile_idle() or not self.voice_rules:return
        choices=[f'{a} → {b}' for a,b in self.voice_rules]
        choice,ok=QInputDialog.getItem(self,'Remove correction','Choose a correction to remove from the session:',choices,0,False)
        if ok and choice in choices:
            self.voice_rules.pop(choices.index(choice))
            self.voice_profile_status.setText(f'Unsaved session profile: {len(self.voice_rules)} correction rules.')

    @listening_paused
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

    @listening_paused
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

    @listening_paused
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
        if not self.voice_profile_idle():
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
        self.stop_listener.close()
        if self.capturing() or self.worker is not None or self.voice_worker is not None:return
        if not self.whisper_path.text().strip():
            self.voice_status.setText('Select a local Whisper model folder in Settings first.'); return
        self.wake_capture=False;self.background_capture=False;self.background_origin=None;self.followup_capture_question=None;self.voice_trace=None
        if not self.stop_wake() or not self.stop_speech():
            self.voice_status.setText('Previous audio process still stopping; recording not started.');return
        self.transcript_gate.cancel()
        try:
            device=self.mic.currentData();self.recorder.start(device);self.recording_device=device;self.timer.start(MAX_SECONDS*1000)
            self.voice_status.setText('RECORDING — release button or Ctrl+Enter to stop (30s maximum).')
        except Exception as exc:self.voice_status.setText('Microphone unavailable: '+type(exc).__name__+'. Trying again in a moment.');self.sound.mic_failed()
    def listening_settings(self):
        """((Whisper folder, threads, words to expect), True when the session's word list asks for a review)."""
        from .voice_vocabulary import BASE
        terms=((self.character['name'],) if self.character and self.pack.currentData()=='own' else ())+tuple(self.voice_terms)+BASE if self.voice_hints.isChecked() else ()
        threads=2 if preferences(self.kb).get('workload')=='gameplay' else 4
        return (self.whisper_path.text().strip(),threads,(*self.everyday.words,*terms)),bool(terms)      # the player's own words help every time; only the session list asks for a review
    def start_early(self,endpointer):
        """The player may be done: recognize what was said so far while the pause runs on (early_transcript)."""
        if not self.early.due(endpointer) or self.voice_adaptive.isChecked():return      # mic gain is worked out from the whole recording
        key,_=self.listening_settings();start=endpointer.speech_start_frame if self.open_capture else None
        def snapshot():
            from .open_mic import trimmed
            return trimmed(bytes(self.recorder.audio),start)
        self.early.start(endpointer,snapshot,lambda pcm:self.transcriber.transcribe_review(pcm,key[0],cpu_threads=key[1],vocabulary=key[2]),key)
    def finish_recording(self):
        self.hold_timer.stop();self.talk_source=None
        if self.recorder.stream is None:return
        self.timer.stop();self.endpoint_timer.stop()
        open_mic=self.open_capture;self.open_capture=False;open_endpointer=self.recorder.endpointer
        if self.voice_trace is not None:
            endpointer=self.recorder.endpointer
            self.voice_trace.mark('speech_end',endpointer.quiet_run*FRAME/RATE if endpointer is not None and endpointer.done else 0);self.voice_trace.mark('listened')
            if endpointer is not None and endpointer.reason=='no speech':self.voice_trace.note('No speech heard after the wake word.')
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
        if open_mic:
            # Always listening: nobody spoke in this cycle, so nothing is transcribed; co-pilot mode opens the next one.
            # The learned background carries over and the next cycle opens at once: words said on the boundary used to be
            # lost in the one-second gap or learned as background noise.
            if open_endpointer is None or not open_endpointer.started:
                self.voice_trace=None;self.open_floor=getattr(open_endpointer,'floor',None)
                if self.conversation_timer.isActive():QTimer.singleShot(0,self.conversation_tick)
                return
            self.open_floor=None
            from .open_mic import trimmed
            pcm=trimmed(pcm,open_endpointer.speech_start_frame)
            self.background_capture=True;self.background_origin='wake';self.open_heard=True
        self.voice_status.setText('Transcribing locally…');self.transcription_generation=self.transcript_gate.generation
        key,self.transcription_hints=self.listening_settings();path,threads,terms=key
        self.transcription_rules=tuple(self.voice_rules) if self.voice_corrections.isChecked() else ()
        self.transcription_learning=self.voice_learning.isChecked() and not self.private_conversation.isChecked() and preferences(self.kb).get('private')!='on'
        baseline=self.noise_reference if self.recording_device==self.noise_device else None
        self.transcription_adaptive=self.voice_adaptive.isChecked()
        adaptive=self.transcription_adaptive
        early=self.early.take(open_endpointer,key) if reference is None and not adaptive else None
        if reference is not None:
            from .voice_training import evaluate_trial
            self.training_result.setPlainText('Scoring locally…')
            self.voice_worker=Worker(lambda:json.dumps(evaluate_trial(self.transcriber,pcm,path,reference,cpu_threads=threads,vocabulary=terms,baseline=baseline,adaptive=adaptive),ensure_ascii=False))
            self.voice_worker.done.connect(self.show_training_result)
        else:
            held=not (self.background_capture or self.wake_capture)      # the player's own talk button
            names=('nexus',*(m.name for m in self.crew.crew()));online=not self.private_conversation.isChecked() and preferences(self.kb).get('private')!='on'
            def better(value,audio):
                return heard_better(DATA,value,audio,held=held,names=names,hints=terms) if online else value
            def work():
                done=certain(early.result()) if early is not None else None      # mostly finished during the pause
                if done is not None:return better(done,pcm)
                if adaptive and pcm:
                    from .voice_sensitivity import prepare
                    adjusted,_,_=prepare(pcm,baseline)
                else:adjusted=pcm
                return better(self.transcriber.transcribe_review(adjusted,path,cpu_threads=threads,vocabulary=terms),pcm)
            from .voice_cloud import heard_better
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
                if origin=='unsure':self.work_out_voice(text)
                else:self.submit_background_voice(text,origin=origin)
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
        if self.voice_trace is not None:self.voice_trace.mark('transcribed')
        auto=self.wake_capture and self.conversation_deadline>time.monotonic() and not self.transcription_hints and not self.transcription_rules and not self.transcription_learning and not self.transcription_adaptive;self.wake_capture=False
        open_heard=self.open_heard;self.open_heard=False
        if text.startswith('Operation failed:'):self.disarm_conversation();self.voice_status.setText(text); return
        from .voice_review import auto_allowed,decode_review
        try:text,warnings=decode_review(text)
        except (ValueError,TypeError):
            self.disarm_conversation();self.voice_status.setText('Invalid recognition result; please retry.');return
        if text and open_heard and self.chatter.heard(text):text=''      # the last words of the radio chatter, not the player
        if not text:
            if self.background_capture and self.background_origin=='wake' and not open_heard:self.output.appendPlainText('Nexus was listening, but no question followed.')
            self.background_capture=False;self.background_origin=None;self.followup_capture_question=None
            if open_heard:self.voice_note=('Heard a sound but no words.',time.monotonic())
            self.voice_status.setText('No speech detected.'); return
        text=self.called(text)
        auto=auto and not warnings;self.heard_unsure=bool(warnings)
        background=self.background_capture;origin=self.background_origin;self.background_capture=False;self.background_origin=None
        if background:
            from .game_input_policy import background_allowed
            assisted=self.transcription_hints or self.transcription_rules or self.transcription_learning or self.transcription_adaptive
            # Direct transcript only. No typed request, model pick, custom expansion or replay can press a key.
            if self.counter_keys.keys:
                reply=self.counter_keys.handle(self,text,origin,bool(warnings or assisted))
                if reply is not None:
                    self.followup_capture_question=None;self.background_pending=None
                    self.voice_note=(reply,time.monotonic());self.voice_status.setText(reply);self.output.appendPlainText(reply)
                    return
            text=self.phrases.expand(text)
            from .voice_followup import question_allowed
            if origin=='followup' and self.copilot_saved is not None and self.listen_mode.currentData()=='always':
                # Always listening: words after an answer are treated like any others, so a command isn't refused for not being a follow-up question.
                from .conversation import kind as reply_kind
                from .copilot_voice import wake_command as command_kind
                asked=self.crew.address(text)[0]
                if self.crew.wants(text,warnings) or reply_kind(self.session_memory,asked,self.action_catalog)!='reply' and command_kind(asked,warnings,catalog=self.action_catalog,bindings=self.action_bindings,memory=self.session_memory) is not None:
                    origin='wake';open_heard=True
            if not warnings and origin in ('wake','followup') and self.background_authorized(origin):   # before the filters, which would call "and near Crusader?" room talk
                asked,who=self.crew.address(text)
                if who is None or not who.control:
                    full=self.continued(asked)
                    if full!=asked:text=self.crew.named(who,full)
            if self.for_somebody_else(text,warnings,open_heard or origin=='followup' and self.listen_mode.currentData()=='always'):
                self.followup_capture_question=None;self.voice_status.setText('Voice not sent: it sounded meant for somebody else.')
                self.voice_note=(f'Last heard "{text.strip()[:80]}": not sent, it sounded meant for somebody else. Say "Nexus" first if it was for her.',time.monotonic());return
            said=self.crew.address(text)[0];judged=self.crew.for_filter(text)   # the filters judge the words, not the name in front of them
            allowed=question_allowed(judged,warnings,assisted=assisted) if origin=='followup' else background_allowed(judged,warnings,assisted=assisted)
            if origin=='wake' and not warnings and not assisted and self.described_request(*self.crew.address(text)) is not None:allowed=True
            # Co-pilot phrases ("tell me a rumor", "landing gear down", "status report") are not questions, so the strict
            # filter above drops them. They go to the deterministic local handlers instead; actions stay proposals.
            if origin in ('wake','followup') and self.background_authorized(origin):
                from .copilot_voice import wake_command
                from .conversation import kind as conversation_kind
                from .ship_state import asks
                expected=asks(said) or self.crew.wants(text,warnings,origin) or origin=='followup' and not warnings and conversation_kind(self.session_memory,said,self.action_catalog)=='reply'
                if expected or (origin=='wake' and wake_command(said,warnings,catalog=self.action_catalog,bindings=self.action_bindings,memory=self.session_memory) is not None):
                    self.background_pending=(text.strip(),origin);self.voice_status.setText('Command recognized; answering.');return
            if self.background_authorized(origin) and allowed:
                self.background_pending=(text.strip(),origin);self.voice_status.setText('Background voice recognized; submitting after transcription.')
            elif not warnings and not assisted and origin in ('wake','followup') and self.background_authorized('unsure') and self.could_be_question(said):
                self.followup_capture_question=None;self.background_pending=(said.strip(),'unsure');self.voice_status.setText('Working out whether that was a question for Nexus.')
            else:
                self.followup_capture_question=None
                reason=('recognition was uncertain ('+', '.join(warnings)+')' if warnings else
                        'voice hints, corrections or mic gain are on, which need a typed review' if assisted else
                        'it is not a question or a co-pilot command' if self.background_authorized(origin) else 'hands-free listening had ended')
                self.voice_status.setText('Voice not sent: '+reason+'.')
                # Always listening hears all talk in the room; only commands and questions get an answer. The rest gets no reply,
                # but the listening line keeps showing what was heard and why nothing happened.
                if open_heard:
                    self.voice_note=(f'Last heard "{text.strip()[:80]}": not sent, {reason}.',time.monotonic())
                    from .copilot_voice import wake_command as command_kind
                    if warnings and not assisted and self.background_authorized(origin) and (background_allowed(judged,(),assisted=False) or self.crew.wants(text) or command_kind(said,(),catalog=self.action_catalog,bindings=self.action_bindings) is not None):
                        self.ask_to_clarify(text,uncertain=True)   # it sounded like a request: ask instead of going quiet
                    return
                # The status line is overwritten when the listener re-arms, so the reason also goes to the output.
                self.output.appendPlainText(f'Heard "{text.strip()[:120]}" but did not send it: {reason}. '
                                            'Ask a question ("how is my fuel?") or a co-pilot phrase ("status report", "tell me a rumor about Lorville").')
                # Say so out loud instead of going quiet: suggest a close name or ask for NATO spelling.
                if origin=='wake' and self.background_authorized(origin) and not assisted:self.ask_to_clarify(text,uncertain=bool(warnings))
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

    def hud_command(self,text):
        from .manual_awareness import voice_reading,voice_response
        from .ship_voice import parse,respond,selection_response
        command=parse(text)
        denied=self.crew.denied('ship')
        if command is None:
            if denied and voice_reading(text) is not None:return denied      # nothing is noted down
            reported=voice_response(self.manual_awareness,text,time.monotonic());return denied if denied and reported is not None else reported
        denied=self.crew.denied('travel') if command[0].startswith('mission-') else denied
        if denied:return denied
        from .mission_lifecycle import active_kind, command_response as mission_response
        dashboard=getattr(self,'ship_status',None)
        default_mission=active_kind(self,dashboard.preflight_mission() if dashboard else '')
        if command[0].startswith('mission-'):
            if command[0] not in ('mission-status','mission-history','mission-analytics','mission-finances','mission-ship-profitability','mission-profession-profitability','mission-selected-profitability','mission-recommendation') and QApplication.activeModalWidget() is not None:
                return 'Close the open dialog before changing the mission record.'
            return mission_response(self,command,time.monotonic(),default_mission)
        if command[0]=='preflight':
            from .ship_preflight import review, selected_mission, checklists_for
            mission=selected_mission(self.manual_awareness,command[1] or default_mission)
            return (self.hud_history.ship or 'Current session')+'. '+review(self.manual_awareness,time.monotonic(),mission)+' '+checklists_for(self).summary(mission)
        if command[0].startswith('postflight-'):
            from .ship_postflight import command_response
            if command[0]!='postflight-report' and QApplication.activeModalWidget() is not None:
                return 'Close the open dialog before changing postflight confirmations.'
            mission=default_mission
            return (self.hud_history.ship or 'Current session')+'. '+command_response(self,command,time.monotonic(),mission)
        if command[0].startswith('checklist-'):
            from .ship_preflight import checklist_command
            if command[0]!='checklist-report' and QApplication.activeModalWidget() is not None:
                return 'Close the open dialog before changing checklist confirmations.'
            mission=default_mission
            return (self.hud_history.ship or 'Current session')+'. '+checklist_command(self,command,mission)
        if command[0]=='advice':
            from .flight_advice import recommend
            return (self.hud_history.ship or 'Current session')+'. '+recommend(
                self.manual_awareness,self.hud_history,time.monotonic())
        if command[0] in ('set','select') and QApplication.activeModalWidget() is not None:
            return 'Close the open dialog before changing ships or warning presets.'
        settings=QSettings(str(DATA/'ship-status.ini'),QSettings.Format.IniFormat)
        if command[0] in ('current','list','select','callsigns','performance'):
            return selection_response(self,DATA,settings,command)
        return respond(command,self.manual_awareness,self.hud_history.ship,settings,
                       DATA/'hud-history.sqlite3',time.monotonic())

    def practice_voice_command(self):
        from .ship_voice import parse
        if parse(self.command_practice.text()):
            self.command_practice_result.setText('HUD command recognized. Practice only. Settings unchanged.')
            self.command_practice_result.fit_height()
            return
        from .game_input_policy import preview
        keys={phrase:field.text() for phrase,field in self.voice_command_keys.items()}
        self.command_practice_result.setText(preview(self.command_practice.text(),keys) or 'No exact command matched. No input sent.')
        self.command_practice_result.fit_height()
    def background_authorized(self,origin):
        if origin=='hotkey':return self.tray_voice.isChecked()
        if origin=='wake':return self.background_wake_active()
        if origin=='followup':return self.followup_voice.isChecked() and self.background_wake_active()
        return origin=='unsure' and self.understand.isChecked() and self.background_wake_active()
    def submit_background_voice(self,text,*,origin=None):
        heard=text;judged=self.crew.for_filter(text);text,who=self.crew.address(text)
        with self.crew.floor(who):return self.answer_voice(text,heard,judged,who,origin)
    def answer_voice(self,text,heard,judged,who,origin):
        """who: the crew member who was called (None: the ship computer). It decides whose voice answers, never what is allowed."""
        from .game_input_policy import preview, background_allowed
        from .immersion import in_universe
        from .voice_followup import question_allowed,reference
        previous=self.followup_capture_question;self.followup_capture_question=None
        from .stop_talking import asked as stop_asked
        control=who is not None and who.control;say=lambda value,**kw:self.crew.say(self.crew.facts(who),value,**kw);label=self.crew.label(self.crew.facts(who))
        if stop_asked(text,self.everyday.phrases):self.stop_talking();return
        if not self.closing and self.background_authorized(origin) and (self.performance_page.take(text,origin,who,heard) or self.handy.take(text,origin,who,heard) or self.music.take(text,origin,who,heard) or self.apps.take(text,origin,who,heard) or self.verse.take(text,origin,who,heard) or self.web.take(text,origin,who,heard)):return
        before=('','') if control else self.note_question(text,spoken=True);knows=self.understand.isChecked() and not control
        if not self.closing and self.background_authorized(origin):
            handled=self.crew.handle(text,'voice',who)
            if handled is not None:
                reply,theirs=handled
                self.output.appendPlainText('Voice command: '+text+'\n'+self.crew.label(theirs)+in_universe(reply))
                self.crew.say(theirs,reply);return
            state_reply=self.ship_question(text,'voice')
            if state_reply is not None:
                self.output.appendPlainText('Voice command: '+text+'\n'+label+in_universe(state_reply))
                say(state_reply,followup=self.session_memory.expects() and self.followup_voice.isChecked() and self.background_wake_active());return
            # Replies to Nexus's own questions ("yes", NATO spelling, the ship it asked for) also arrive as follow-ups.
            reply,redo=self.conversation_command(text,'voice')
            if redo is not None and redo!=text:
                self.output.appendPlainText('Voice command: '+text+' -> '+redo)
                return self.submit_background_voice(self.crew.named(who,redo),origin='wake' if self.background_authorized('wake') else origin)
            if reply is not None:
                self.output.appendPlainText('Voice command: '+text+'\n'+label+in_universe(reply))
                say(reply,followup=self.session_memory.expects() and self.followup_voice.isChecked() and self.background_wake_active());return
        if origin=='followup' and not question_allowed(judged):
            self.output.appendPlainText(f'Heard "{text.strip()[:120]}" but did not send it: it is not a follow-up question.');return
        if origin!='followup' and not self.closing and self.background_authorized(origin):
            action_reply=self.timed_reminder_command(text)
            if action_reply is None:action_reply=self.game_action_command(text,'voice')
            if action_reply is None:action_reply=self.chat_action(text,'voice')
            if action_reply is None:
                routed=self.copilot_route(text,'voice')
                # Voice shortcuts map only to deterministic local commands (briefing, rumor, explore mode); no model call.
                # A price question that matches no saved item ("where can I buy armor") is an ordinary question for the model below.
                if routed is not None and routed[0]=='ask' and not routed[1].startswith('/'):
                    from .item_value import reply as value_reply
                    action_reply=value_reply(self.kb,routed[1])
                elif routed is not None:action_reply=answer(routed[1],self.kb,None,self.current_context()) if routed[0]=='ask' else self.voice_lines().wrap(routed[1],'status')
            if action_reply is None and not self.action_catalog:
                from .action_intent import instruction
                if instruction(text) is not None:
                    action_reply=('I do not have the game action list yet. Connect game telemetry with Game Telemetry Actions on, '
                                  'or say "list game actions", then ask again. Nothing was sent.')
            if action_reply is not None:
                self.talk.answered(action_reply)
                self.output.appendPlainText('Voice command: '+text+'\n'+label+in_universe(action_reply));say(action_reply);return
        if self.closing or not self.background_authorized(origin):return
        unsure=getattr(self,'heard_unsure',False)
        free=self.described_request(heard,who) if origin!='followup' and not control and not unsure else None
        if self.worker is not None or self.question.text().strip() or free is None and not background_allowed(judged,(),assisted=False):
            why=('another answer is still running' if self.worker is not None else 'there is a draft in the question box' if self.question.text().strip()
                 else 'it is not a question or a co-pilot command')
            self.output.appendPlainText(f'Heard "{text.strip()[:120]}" but did not send it: {why}.')
            if why.startswith('it is not'):self.ask_to_clarify(text)
            return
        keys={phrase:field.text() for phrase,field in self.voice_command_keys.items()}
        result=self.hud_command(text) if origin!='followup' else None
        if result is None and origin!='followup':result=preview(text,keys)
        if result is not None:
            self.output.appendPlainText('Voice command: '+text+'\n'+label+in_universe(result))
            say(result);return
        # No slash command or game control adapter is exposed to this path.
        model=self.model.text().strip();context=self.current_context();aware=self.situation_args()
        monitor=self.resource_monitor if self.resource_monitor_enabled.isChecked() else None
        private=self.private_conversation.isChecked()
        timings=None if private else self.inference_session
        notes=self.session_notes(text);crew_args=self.crew.args(who);act=not control and self.crew.denied('actions') is None;only=self.crew.uses();cloud=self.chatgpt.plan.for_question(private=private,spoken=True,control=control)
        picked=[];metrics=[];meant=[]
        import threading
        cancel=threading.Event();self.voice_cancel=cancel;reader=self.chatgpt.plan.reader(private=private,spoken=True,control=control,cancel=cancel,unspoken=self.before_typed)
        # Stream the reply: Kokoro starts on the first finished sentence while the model keeps writing.
        self.stop_speech();self.stream_token+=1;token=self.stream_token;feed=self.speech_feed
        verbosity=self.verbosity_fields['speech_verbosity'].currentText()
        if not control and self.kokoro_enabled.isChecked() and self.kokoro_playback() is not None:   # the controller's answer is checked first (controller.checked)
            from .speech_stream import SentenceStream
            self.stream_sentences=SentenceStream(verbosity,model=True);self.stream_who=who
        def work():
            profile=preferences(self.kb)
            provider=Ollama(model,profile.get('performance','light'))
            action=self.model_action(free or text,provider,profile,free=free is not None) if origin!='followup' and act else None
            if action is not None:picked.append(action);return ''
            found=self.understood(text,provider,profile,before,only,reader) if knows else None
            if found is not None:
                meant.append(found)
                if found[1]:return ''
            anchor=reference(self.kb,previous[0],text) if origin=='followup' and previous and 0<=time.monotonic()-previous[1]<=60 and not private and profile.get('private')!='on' else None
            return answer(found[0] if found is not None else text,self.kb,provider,context,**aware,resource_monitor=monitor,voice_followup=origin=='followup',voice_reference=anchor,inference_session=timings,
                          cancel=cancel,spoken=True,on_text=lambda delta:feed.text.emit(delta,token),on_metrics=metrics.append,session_notes=notes,cloud=cloud,**crew_args)
        generation=self.followup_generation
        self.think_aloud()
        def reply(value):
            from .voice_review import reply_for_speech
            if self.voice_cancel is cancel:self.voice_cancel=None
            self.chatgpt.show()
            if reader is not None and reader.note:self.output.appendPlainText(reader.note)
            if picked and cancel.is_set():value='Stopped. Nothing sent.'
            elif picked:
                with self.crew.floor(who):value=self.propose_chat_action(picked[0],'model',unsure=unsure)
            elif meant and meant[0][1]:
                with self.crew.floor(who):value=self.helper_reply(meant[0][0],'voice')
            elif who is not None:value=self.crew.finish(who,value)
            if meant:self.output.appendPlainText('Understood as: '+meant[0][0]);self.remember_meaning(meant[0][0])
            if not picked and not control:self.talk.answered(value)
            value=in_universe(value);self.output.appendPlainText(self.crew.label(who)+value);self.everyday.size(metrics)
            if self.voice_trace is not None and metrics:
                from .voice_latency import model_note
                note=model_note(metrics[0])
                if note:self.voice_trace.note(note)
            if generation!=self.followup_generation or not self.background_authorized(origin):
                if self.stream_speaking:self.stop_speech()
                self.stream_sentences=None;self.stream_token+=1;return
            if self.stream_token!=token:return  # Stopped or superseded while writing.
            # Only successful wake-origin playback earns one follow-up.
            followup=origin=='wake' and self.followup_voice.isChecked() and self.background_wake_active()
            if not picked and not (meant and meant[0][1]) and self.end_stream_speech(value,followup):
                self.followup_question=text if followup and not self.private_conversation.isChecked() else None
                if self.held is not None:self.held.question=self.followup_question
                return
            self.crew.say(who,reply_for_speech(value,verbosity),followup=followup,followup_question=text if not self.private_conversation.isChecked() else None)
        if self.run_job(work,reply):self.output.appendPlainText('Background question: '+heard);self.everyday.waiting(cancel)
        else:
            self.stream_sentences=None;self.stream_token+=1
            self.output.appendPlainText(f'Heard "{text.strip()[:120]}" but could not answer: another operation is running. Ask again in a moment.')
    def ask_to_clarify(self,text,uncertain=False):
        """Spoken "did you mean" or NATO prompt for wake speech Nexus did not act on; the answer comes as a follow-up."""
        from .conversation import clarify_question
        question=self.voice_lines().wrap(clarify_question(self.session_memory,text,self.conversation_words(),uncertain),'clarify')
        self.output.appendPlainText(question)
        self.speak(question,followup=self.followup_voice.isChecked() and self.background_wake_active())
    def review_voice_text(self,text,*,token=None):
        token=self.transcript_gate.generation if token is None else token
        if not self.transcript_gate.current(token) or not self.isVisible():return False
        if self.question.text().strip():
            text,ok=QInputDialog.getMultiLineText(self,'Review transcription','An existing question is preserved unless you explicitly replace it. Cancel to keep the original.',text)
            if not ok:self.voice_status.setText('Original question retained.');return False
        if not self.transcript_gate.current(token) or not self.isVisible() or not isinstance(text,str) or len(text)>4000:return False
        self.question.setText(text); self.tabs.setCurrentIndex(0); self.question.setFocus(); self.voice_status.setText('Review transcription and press Ask to send.')
        return True
    def speak(self,text,persona=None,sequence=False,followup=False,followup_question=None,mood=None,voice=None,who='Traffic control',radio=None,interject=None):
        """mood (voice_mood.MOODS): how serious the line is, set by the caller. Left out, it is calm, or light for a joke just made.
        voice: a crew member's Kokoro voice, who: what to call them where there is only one voice; None is the ship computer.
        radio: (comms effect, percent of the volume) for made-up chatter (chatter_qt.py), so it always sounds like a radio and never as loud.
        interject: a warning or callout. An answer it cuts off goes on afterwards (resume_answer). Left out, the mood decides."""
        if interject is None:interject=mood in ('alert','urgent')
        if not voice:self.crew.last=None   # the ship computer has the word: "thanks" is no longer for someone else
        if mood is None:mood='light' if text and text==self.light_line else 'calm'
        if self.closing:return
        # Speech and microphone never overlap: pause a listener that is only waiting for the phrase.
        if self.wake_listening_only() and not self.stop_wake():return
        if self.wake_armed or self.wake.state()!=QProcess.ProcessState.NotRunning or self.recorder.stream is not None or (self.voice_worker and self.voice_worker.isRunning()):return
        if interject:self.hold_answer()
        if not self.stop_speech(preserve_queue=sequence,keep_held=interject):return
        from .immersion import in_universe
        text=in_universe(text)
        self.said=None if interject or radio else dict(text=text,voice=voice,who=who,mood=mood)
        self.watch_for_stop(text,sequence,aside=bool(radio))
        self.followup_question=followup_question if followup else None
        try:
            if self.kokoro_enabled.isChecked() and self.kokoro_playback(*((radio,) if radio else ())) is not None:
                from .speech_stream import SentenceStream
                splitter=SentenceStream('high');sentences=splitter.feed(text)+splitter.finish()
                if followup and sentences and self.volume.value()>0:self.followup_playback=('kokoro',self.followup_generation)
                self.kokoro.speak(sentences,mood,**({'voice':voice} if voice else {}));return
            if voice:text=who+': '+text      # Piper and Windows have one voice, so say who it is
            from .pronunciations import load as load_pronunciations,respell
            text=respell(text,load_pronunciations(DATA))      # the player's "sounds like" names for Piper and Windows voices
            if self.neural_enabled.isChecked():
                from .neural_qt import NeuralPlayback
                if self.neural is None:
                    self.neural=NeuralPlayback(self); self.neural.status.connect(self.voice_status.setText);self.neural.completed.connect(self.neural_speech_finished)
                voices={'piper_model':self.piper_model.text(),**{'piper_'+name:field.text() for name,field in self.piper_personas.items()}}
                if followup and text.strip() and self.volume.value()>0:self.followup_playback=('neural',self.followup_generation)
                self.neural.start(self.piper_executable.text(),model_for_persona(voices,persona or self.persona.currentText()),text,self.volume.value(),self.rate.value(),self.audio_output.currentData()); return
            program,args=speech_command(); self.speech_payload=speech_request(text,self.voice.text(),self.rate.value(),self.volume.value())
            if followup and text.strip() and self.volume.value()>0:self.followup_playback=('system',self.followup_generation)
            self.speech_cancelled=False;self.speech.start(program,args)
        except Exception as exc:
            self.followup_playback=None;self.followup_question=None;self.voice_status.setText(str(exc))
    def send_speech(self):
        self.speech.write(self.speech_payload); self.speech.closeWriteChannel(); self.speech_payload=b''
        if self.voice_trace is not None:self.voice_trace.mark('first_audio')   # Windows voice: process started (approximate)
    def complete_followup_playback(self,engine,success):
        pending=self.followup_playback
        if pending is None or pending[0]!=engine:return
        self.followup_playback=None
        if success and pending[1]==self.followup_generation and not self.closing and self.background_authorized('followup'):
            self.followup_pending=True;self.followup_expires=time.monotonic()+15
        else:self.followup_question=None
    def speech_error(self,*_):
        self.complete_followup_playback('system',False)
        if not getattr(self,'speech_cancelled',False):self.voice_status.setText('Speech engine failed.')
    def speech_finished(self,code,status):
        success=code==0 and status==QProcess.ExitStatus.NormalExit
        self.complete_followup_playback('system',success)
        if success:self.finish_voice_trace()
        cancelled=getattr(self,'speech_cancelled',False);self.speech_cancelled=False
        # Nexus stopping its own speech (a newer reply, the microphone) is not a device failure.
        if not success and not cancelled:self.voice_status.setText('Speech failed; verify installed voice and audio device.')
    def neural_speech_finished(self,success):
        self.complete_followup_playback('neural',success)
        if success:self.finish_voice_trace()
    def watch_for_stop(self,text,sequence=False,aside=False):
        """Nexus starts to speak: from now on the player can say "stop talking"."""
        self.handy.speaking(aside)
        if not sequence:self.speech_serial+=1;self.spoken_text=''   # lines of one crew dialogue belong together
        self.spoken_text+=' '+text;self.stop_timer.start()
    def transcribe_stop(self,pcm):
        from .own_character import called
        return called(self.transcriber.transcribe(pcm,self.stop_model[0],cpu_threads=self.stop_model[1]),self.stop_name)   # worker thread: no widgets here
    def stop_tick(self):
        path=self.whisper_path.text().strip()
        self.stop_name=self.character['name'] if self.character and self.pack.currentData()=='own' else ''
        talking=not self.closing and (self.talking() or bool(self.dialogue_queue))
        wanted=(talking and bool(path) and self.voice_stop.isChecked() and self.copilot_saved is not None and self.listen_mode.currentData()=='always'
                and not self.listening_hold and self.recorder.stream is None and self.voice_worker is None)
        if not wanted:
            self.stop_listener.close()
            if not talking:self.stop_timer.stop()
            return
        self.stop_model=(path,2 if preferences(self.kb).get('workload')=='gameplay' else 4)
        if self.stop_listener.tick(self.speech_serial,self.mic.currentData(),self.spoken_text):self.stop_talking()
    def stop_talking(self):
        """The player asked for silence: drop what is being said or written. Later warnings still speak, and a pending action is untouched."""
        self.stop_listener.close();self.interrupt_voice_reply();self.voice_status.setText('Stopped talking.')
    def interrupt_voice_reply(self):
        self.followup_pending=False;self.followup_expires=0;self.followup_generation+=1
        if self.voice_cancel is not None:self.voice_cancel.set()
        self.stop_speech()
    def hold_answer(self):
        """A warning is about to speak: keep what is left of an answer being said or written."""
        if self.held is not None:return      # a second warning: the answer is already kept
        from .interrupted import Held
        kokoro=self.kokoro if self.kokoro is not None and self.kokoro.active else None
        held=None
        if self.stream_sentences is not None:      # still being written
            left=kokoro.speaker.unsaid() if kokoro and self.stream_speaking and not self.stream_filler else []
            voice=self.crew.voice_for(self.stream_who) if self.stream_who is not None else None
            held=Held(time.monotonic(),left,voice,self.stream_who,open=True,token=self.stream_token)
        elif self.said is not None and self.talking():
            said=self.said;followup=self.followup_playback is not None
            if kokoro:
                left=kokoro.speaker.unsaid()
                if left:held=Held(time.monotonic(),left,kokoro.speaker_voice,said['who'],mood=kokoro.mood,followup=followup,question=self.followup_question)
            elif said['text']:
                held=Held(time.monotonic(),[said['text']],said['voice'],said['who'],mood=said['mood'],followup=followup,question=self.followup_question,kokoro=False)
        if held is not None:self.held=held;self.held_timer.start()
    def resume_answer(self):
        """Go on with a held answer once no warning is speaking or waiting."""
        held=self.held
        if held is None or self.closing:self.held=None;self.held_timer.stop();return
        # The stream was given up, or the job ended without finishing it: nothing more is coming.
        if held.open and (held.token!=self.stream_token or self.worker is None):held.open=False
        now=time.monotonic()
        due=held.due(now,bool(self.talking() or self.capturing() or self.voice_worker is not None or self.combat_speaker.waiting or self.terrain_watch.pulling(now)))
        if due=='wait':return
        if due=='drop' or not (held.sentences or held.open):self.held=None;return
        if not held.kokoro:
            self.held=None
            self.speak(held.sentences[0],followup=held.followup,followup_question=held.question,mood=held.mood,voice=held.voice,who=held.who,interject=False);return
        if self.wake_listening_only() and not self.stop_wake():return
        try:kokoro=self.kokoro_playback()
        except Exception as exc:self.held=None;self.voice_status.setText(str(exc));return
        if kokoro is None:self.held=None;return
        if self.wake_armed or self.recorder.stream is not None:return
        self.held=None
        self.watch_for_stop(' '.join(held.sentences))
        kokoro.begin(held.mood,voice=held.voice)
        for sentence in held.sentences:kokoro.add(sentence)
        self.said=dict(text='',voice=held.voice,who=held.who,mood=held.mood)
        if held.open:self.stream_speaking=True;self.stream_filler=False;return
        self.followup_question=held.question
        if held.followup and self.volume.value()>0:self.followup_playback=('kokoro',self.followup_generation)
        kokoro.end()
    def stop_speech(self,preserve_queue=False,keep_held=False):
        self.followup_playback=None;self.followup_pending=False;self.followup_expires=0;self.followup_question=None
        if not preserve_queue:self.dialogue_queue.clear();self.dialogue_timer.stop();self.chatter.forget()
        if self.neural: self.neural.stop()
        if self.kokoro is not None:self.kokoro.stop()
        if not keep_held:self.held=None
        if self.held is not None and self.held.open:self.stream_speaking=False      # the answer goes on being written, into held
        else:self.stream_token+=1;self.stream_sentences=None;self.stream_speaking=False
        if self.speech.state()!=QProcess.ProcessState.NotRunning:
            self.speech_cancelled=True;self.speech.kill(); self.speech.waitForFinished(1500)
        return self.speech.state()==QProcess.ProcessState.NotRunning and (self.neural is None or self.neural.process.state()==QProcess.ProcessState.NotRunning)
    def kokoro_playback(self,radio=None):
        """The Kokoro player for the current voice choice, or None (with a status note) when its files are missing."""
        from .kokoro_setup import installed,target
        folder=target(DATA)
        if not installed(folder):
            if not getattr(self,'kokoro_missing_noted',False):
                self.kokoro_missing_noted=True;self.voice_status.setText('Kokoro voice files not downloaded; using the fallback voice. Settings > Voice > Download Kokoro voice.')
            return None
        from .kokoro_setup import has_fallback
        if not has_fallback(folder) and not getattr(self,'kokoro_fallback_noted',False):
            self.kokoro_fallback_noted=True;self.voice_status.setText('Kokoro guesses unusual words until its small pronunciation file is added: Settings > Voice > Download Kokoro voice.')
        if getattr(self,'kokoro_broken',False):return None
        voice=self.kokoro_voice.currentData() or 'nexus_signature'
        threads=2 if preferences(self.kb).get('workload')=='gameplay' else 4
        key=(str(folder),threads,has_fallback(folder))
        if self.kokoro is None or self.kokoro_key!=key:
            if self.kokoro is not None:self.kokoro.stop(emit=False);self.kokoro.speaker.close();self.kokoro.deleteLater()
            from .kokoro_qt import KokoroPlayback
            from .pocket_voice import OwnVoices
            from .voice_cloud import Voices
            self.kokoro=KokoroPlayback(folder,voice,threads,self,own_factory=lambda:Voices(DATA,lambda:OwnVoices(DATA)));self.kokoro_key=key
            self.kokoro.status.connect(self.voice_status.setText);self.kokoro.completed.connect(self.kokoro_finished);self.kokoro.started.connect(self.kokoro_started)
            self.kokoro.failed.connect(self.kokoro_failed)
        effect,loud=self.comms_effect.currentData() or 'off',self.volume.value()
        if radio:effect,loud=radio[0],round(loud*radio[1]/100)
        own=self.own_voice.currentData()
        if own and own.startswith('eleven:') and self.private_conversation.isChecked():own=''      # nothing goes online in private mode
        self.kokoro.configure(self.rate.value(),loud,self.audio_output.currentText() if self.audio_output.currentData() else None,voice,effect,self.voice_expression.currentData() or 'full',self.voice_clips.isChecked(),**({'own':own,'own_warnings':self.own_voice_warnings.isChecked()} if own else {}))
        return self.kokoro
    def kokoro_failed(self):
        """Kokoro could not load or play: use Piper or the Windows voice, for the rest of the session or until a lost sound device is back."""
        self.kokoro_broken=True;self.stream_speaking=False;self.stream_sentences=None
        if self.kokoro is not None and self.kokoro.speaker.device_lost:self.sound.voice_failed()
    def kokoro_started(self):
        if self.voice_trace is not None:self.voice_trace.mark('first_audio')
    def kokoro_finished(self,success):
        self.stream_speaking=False
        self.complete_followup_playback('kokoro',success)
        if success:self.sound.voice.works();self.finish_voice_trace()
    def warm_voice(self):
        """Co-pilot start: load Kokoro in the background so the first reply does not wait for it."""
        try:
            if self.kokoro_enabled.isChecked() and self.kokoro_playback() is not None:self.kokoro.warm()
        except Exception as exc:self.voice_status.setText('Kokoro voice unavailable: '+type(exc).__name__)
    def warm_listening(self):
        """Co-pilot start: load Whisper in the background so the first command does not wait for it."""
        path,threads,_=self.listening_settings()[0]
        if not path:return
        def load():
            try:self.transcriber.warm(path,cpu_threads=threads)
            except Exception:pass   # a missing or broken model folder: the first command reports it
        import threading
        threading.Thread(target=load,daemon=True,name='whisper-warm').start()
    def watch_ollama(self):
        """Launch: check now and then whether the local AI answers, and say so when it does not."""
        from .ollama_watch import Watch
        if not self.closing:self.ollama_watch=Watch(time.monotonic());self.ollama_timer.start()
    def ollama_tick(self):
        if self.closing or self.ollama_watch is None:return
        from .ollama_watch import app_path,MESSAGE,MISSING,SPOKEN
        wanted=bool(self.model.text().strip()) and self.performance.currentText()!='offline'
        change=self.ollama_watch.tick(time.monotonic(),wanted)
        if change=='off':
            found=app_path() is not None
            self.ollama_note.setText((MESSAGE if not self.chatgpt.plan.ready else MESSAGE.replace('but open questions do not','and ChatGPT answers open questions'+('' if self.chatgpt.plan.choices['understand'] else ', but Nexus understands fewer wordings')))+('' if found else MISSING));self.ollama_start.setText('Start Ollama');self.ollama_start.setEnabled(True)
            self.ollama_start.setVisible(found);self.ollama_banner.setVisible(True);self.output.appendPlainText(self.ollama_note.text());self.ollama_unsaid=not self.chatgpt.plan.ready
        elif change=='on':
            self.ollama_banner.setVisible(False);self.ollama_unsaid=False
            if wanted:self.output.appendPlainText('The local AI is answering again.');self.warm_model()
        if self.ollama_unsaid and self.can_speak_notice():
            self.ollama_unsaid=False;self.speak(SPOKEN if app_path() is not None else SPOKEN.split(' Press ')[0])
    def start_ollama(self):
        """The player pressed Start Ollama."""
        from .ollama_watch import start,MISSING
        try:start()
        except OSError as exc:self.ollama_note.setText('Ollama could not be started ('+type(exc).__name__+').'+MISSING);return
        self.ollama_note.setText('Starting Ollama. This message goes away when it answers.');self.ollama_start.setEnabled(False);self.ollama_unsaid=False
        QTimer.singleShot(30000,self.ollama_start_again)
    def ollama_start_again(self):
        if self.closing or not self.ollama_watch.off or self.ollama_start.isEnabled():return
        from .ollama_watch import MISSING
        self.ollama_note.setText('Ollama still does not answer.'+MISSING);self.ollama_start.setEnabled(True)
    def warm_model(self):
        """Co-pilot start with the AI on its own GPU: load the model now and keep it loaded, so the first answer skips the load."""
        profile=preferences(self.kb);model=self.model.text().strip()
        if not ai_own_gpu(profile) or profile.get('performance')=='offline' or not model:return
        if self.model_warmer is not None and self.model_warmer.is_alive():return      # already on its way
        import threading
        from .core import DEDICATED_KEEP_ALIVE
        words=self.understand.isChecked();kb=self.kb
        def load():
            try:
                from .model_diagnostics import lifecycle
                asker=Ollama(model,profile.get('performance','light')).configured(profile);ctx=asker.performance[0]
                lifecycle(model,True,keep_alive=DEDICATED_KEEP_ALIVE,num_ctx=ctx or None);asker._loaded(ctx,DEDICATED_KEEP_ALIVE)
                if words:
                    from .understand import warm
                    warm(Ollama(model,profile.get('performance','light')),profile)
                from .core import warm_instructions
                warm_instructions(Ollama(model,profile.get('performance','light')),profile,kb)
            except Exception:pass   # Ollama not running or model missing: the first answer reports it
        self.model_warmer=threading.Thread(target=load,daemon=True,name='model-warm');self.model_warmer.start()
    def download_kokoro(self):
        from . import kokoro_setup
        if QMessageBox.question(self,'Download Kokoro voice',f'Download the Kokoro-82M voice (about {kokoro_setup.SIZE_MB} MB) from GitHub (the Kokoro model and voices from the kokoro-onnx release files, plus the small g2p_en pronunciation model for unusual words) into the Nexus data folder? Every file is checked against a pinned SHA-256 value before use. It then runs on this PC with no internet. If Kokoro is already installed, only missing files are fetched.')!=QMessageBox.StandardButton.Yes:return
        def finished(text):
            if text.startswith('KOKORO_OK '):
                self.kokoro_missing_noted=False;self.kokoro_fallback_noted=False;self.kokoro_broken=False;self.kokoro_key=None;self.kokoro_enabled.setChecked(True)
                self.settings_message('Kokoro voice downloaded. Use Test Kokoro voice to hear it, then Save settings.')
            else:self.settings_message(text[:300])
        self.settings_message('Downloading Kokoro voice…')
        if not self.run_job(lambda report:kokoro_setup.run(DATA,report=report),finished,progress=self.settings_message,label='Kokoro download'):
            self.settings_message('Another operation is running. Try the Kokoro download again when it finishes.')
    def endpoint_value(self):
        value=self.endpoint_ms.value()
        return 0 if value==0 else max(300,value)
    def start_endpoint(self):
        """Hands-free capture: stop soon after the player stops talking (the 8 s timer stays as the ceiling)."""
        value=self.endpoint_value()
        if value and self.recorder.stream is not None:
            from .voice_endpoint import Endpointer
            self.recorder.endpointer=Endpointer(silence_ms=value,sensitivity=self.everyday.sensitivity.value());self.endpoint_timer.start()
    def check_endpoint(self):
        endpointer=self.recorder.endpointer
        if self.recorder.stream is None or endpointer is None:self.endpoint_timer.stop();return
        if self.sound.silent(endpointer):      # unplugged: keep what was said, then look for the microphone again
            self.sound.mic_failed();self.finish_recording();self.voice_status.setText('The microphone stopped sending sound. Trying again in a moment.');return
        if self.open_capture and endpointer.started and self.voice_trace is None:
            from .voice_latency import Trace
            self.voice_trace=Trace('open mic');self.voice_status.setText('Hearing you…')
        self.start_early(endpointer)
        from .open_mic import speech_too_long
        if endpointer.done or (self.open_capture and speech_too_long(endpointer,self.everyday.longest.value()*1000)):self.endpoint_timer.stop();self.finish_recording()
    def finish_voice_trace(self):
        trace,self.voice_trace=self.voice_trace,None
        if trace is None or 'transcribed' not in trace.marks:return
        summary=trace.finish()
        if not self.closing:self.voice_status.setText(summary[:300])
    def show_voice_timings(self):
        from .voice_latency import report
        self.diagnostics.setPlainText(report());self.tabs.setCurrentIndex(3)
    def stream_text(self,delta,token):
        """Qt thread: streamed reply text. A typed answer's draft is shown live; whole sentences are spoken as they complete."""
        if self.closing:return
        if token==self.live_token:
            self.output.appendLive(delta);token=self.stream_token if self.stream_sentences is not None else -1
        if token!=self.stream_token:return
        if self.voice_trace is not None:self.voice_trace.mark('first_text')
        if self.stream_sentences is None:return
        sentences=self.stream_sentences.feed(delta)
        if not sentences:return
        if not self.stream_speaking and not self.begin_stream():return
        self.stream_filler=False;self.add_stream_speech(sentences)
    def begin_stream(self):
        """Open the voice for a streamed answer. False when the microphone is in use: the answer then stays in text."""
        if self.held is not None and self.held.open:return True      # kept until the warning is over
        if not self.stream_speaking:
            # Speech and microphone never overlap: pause a listener that is only waiting for the phrase (as speak() does).
            if self.wake_listening_only():self.stop_wake()
            if self.kokoro is None or self.wake_armed or self.recorder.stream is not None:self.stream_sentences=None;return False
            self.chatter.forget();who=self.stream_who
            if who is None:self.crew.last=None;self.kokoro.begin()
            else:self.crew.took(who,'');self.kokoro.begin(voice=self.crew.voice_for(who))
            self.stream_speaking=True;self.stream_filler=False;self.watch_for_stop('')
            self.said=dict(text='',voice=None,who=who,mood='calm')
        return True
    def add_stream_speech(self,sentences):
        from .controller import claims
        for sentence in sentences:
            if self.stream_who is not None:
                if claims(sentence):continue      # a clearance the model made up (controller.checked does the same for the screen)
                self.crew.took(self.stream_who,(self.crew.lines.get(self.stream_who.id,'')+' '+sentence).strip())
            if self.held is not None and self.held.open:self.held.sentences.append(sentence);continue
            self.kokoro.add(sentence);self.spoken_text+=' '+sentence
    def end_stream_speech(self,value,followup):
        """Reply complete: say what is left of the streamed text plus any heads-up line; True if streaming spoke."""
        stream,self.stream_sentences=self.stream_sentences,None;self.stream_token+=1
        if self.held is not None and self.held.open:return self.end_held_speech(stream,value,followup)
        if stream is None or not self.stream_speaking or self.kokoro is None or not self.kokoro.active:return False
        rest=stream.finish()
        if self.stream_filler and not rest:self.kokoro.end();return False      # only "one moment" was said: the caller says the answer itself
        self.add_stream_speech(rest)
        import re
        heads=re.search(r'^Heads-up: (.{1,300})$',value,re.M)
        if heads:self.kokoro.add('Heads-up: '+heads[1])
        if followup and self.volume.value()>0:self.followup_playback=('kokoro',self.followup_generation)
        self.kokoro.end();return True
    def end_held_speech(self,stream,value,followup):
        """The answer was finished while a warning had the voice: keep the rest of it for afterwards."""
        held=self.held;held.open=False;held.followup=followup
        if stream is not None:
            self.add_stream_speech_held(stream.finish())
            if not stream.sent:      # not streamed at all (answered without the model)
                from .speech_stream import SentenceStream
                from .voice_review import reply_for_speech
                whole=SentenceStream('high')
                self.add_stream_speech_held(whole.feed(reply_for_speech(value,self.verbosity_fields['speech_verbosity'].currentText()))+whole.finish())
            else:
                import re
                heads=re.search(r'^Heads-up: (.{1,300})$',value,re.M)
                if heads:held.sentences.append('Heads-up: '+heads[1])
        if not held.sentences:self.held=None;return False
        return True
    def add_stream_speech_held(self,sentences):
        self.held.open=True;self.add_stream_speech(sentences);self.held.open=False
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
    def run_answer_check(self):
        from .answer_check_qt import start
        start(self)

    def run_voice_check(self):
        from .answer_check_qt import start
        start(self,long=True)

    def run_self_test(self):
        from .self_test_qt import start
        return start(self)
    def open_keybind_sheet(self):
        from .keybinds_qt import open_sheet
        return open_sheet(self)
    def open_sticks(self):
        from .sticks_qt import open_sticks
        return open_sticks(self)
    def sticks_tick(self):
        """Re-check stick order when the game's actionmaps.xml changes (first call: at launch). Says it once per change."""
        if self.closing:return None
        from . import sticks
        try:
            if sticks.load_state(DATA).get('notify') is False:return None
            from .keybinds import game_dir
            path=sticks.active_file(game_dir(DATA));stamp=(str(path),path.stat().st_mtime_ns) if path else None
        except (OSError,ValueError):return None
        if stamp==self.sticks_seen:return None
        self.sticks_seen=stamp
        report=sticks.build(DATA)
        if not report.check.swapped:return report
        self.output.appendPlainText('Notice: your flight sticks look swapped. '+report.check.reason+' Fix: in the game console (~) type '
                                    +sticks.console_fix(report.check.swap)+', or see Operations > Flight sticks.')
        if self.can_speak_notice():self.speak('Heads up: your flight sticks look swapped. Check Operations, Flight sticks.')
        return report
    def open_live_displays(self):
        from .live_displays_qt import open_live_displays
        return open_live_displays(self)
    def open_hud(self):
        from .hud_qt import open_hud
        return open_hud(self)
    def open_playtest(self):
        from .playtest_qt import open_playtest
        self.playtest_dialog=open_playtest(self);return self.playtest_dialog
    def open_bug_report(self,step=None):
        from .bug_report_qt import open_report
        self.bug_dialog=open_report(self,step);return self.bug_dialog
    def export_diagnostics(self):
        path,_=QFileDialog.getSaveFileName(self,'Save diagnostic report','Nexus-diagnostics.json','JSON (*.json)')
        if not path:return
        from .release import export_diagnostics
        self.run_job(lambda:export_diagnostics(self.kb,path),self.diagnostics.setPlainText)
    def export_manifest(self):
        path,_=QFileDialog.getSaveFileName(self,"Save category checksums","SC-category-fingerprints.json","JSON (*.json)")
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
        return not (self.closing or not self.isVisible() or self.worker is not None or self.resource_worker is not None or self.watcher or self.live_worker is not None or self.reminder_worker is not None or self.wake_armed or self.conversation_deadline>time.monotonic() or self.recorder.stream is not None or self.voice_worker is not None or self.knowledge_worker is not None or self.question.text().strip() or self.speech.state()!=QProcess.ProcessState.NotRunning or (self.neural and self.neural.active or self.kokoro is not None and self.kokoro.active) or self.dialogue_queue)
    def idle_for_checks(self):
        """Short scheduled price, trade, patch and app-update checks. Co-pilot mode merely waiting for speech, telemetry and the log
        monitor do not hold them back; someone talking, a pending action, another job or a fight does."""
        fighting=self.coach.tracker.current is not None or self.live_state.combat_tracker is not None and self.live_state.combat_tracker.current is not None
        return not (self.closing or not self.isVisible() or fighting or self.worker is not None or self.voice_in_use() or self.conversation_busy() or self.listening_hold
                    or self.resource_worker is not None or self.reminder_worker is not None or self.knowledge_worker is not None or self.action_gate.pending is not None
                    or self.question.text().strip() or self.talking() or self.dialogue_queue)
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
        if time.monotonic()<due or not self.idle_for_checks() or self.pending_delta is not None:return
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
        if self.trade_alert_config is None or time.monotonic()<self.trade_alert_due or not self.idle_for_checks() or self.pending_delta is not None:return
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
        if self.price_alert_config is None or time.monotonic()<self.price_alert_due or not self.idle_for_checks() or self.pending_delta is not None:return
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
        self.run_job(work,self.knowledge_replaced)

    def check_health(self):
        def work():
            with self.kb.connect() as db: count=db.execute('SELECT count(*) FROM records').fetchone()[0]
            try:
                opener=urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
                with opener.open('http://127.0.0.1:11434/api/tags',timeout=3) as r: ollama=f'HTTP {r.status}'
            except OSError:ollama='Unavailable'
            return f'Knowledge records: {count}\nOllama: {ollama}\nAudio capture dependency: {bool(importlib.util.find_spec("sounddevice"))}\nWhisper dependency: {bool(importlib.util.find_spec("faster_whisper"))}\nPlatform: {sys.platform}\nData: {DATA}\nGame monitor: {self.current_context()}'
        self.run_job(work,self.diagnostics.setPlainText)
    def run_job(self, operation, callback=None, progress=None, label=None):
        """Start one background job. With progress, operation receives a thread-safe report function."""
        if self.closing:return False
        if self.worker is not None or self.capturing() or self.voice_worker is not None:
            self.voice_status.setText('Another operation is active; try again when it finishes.')
            if progress is not None:progress('Another operation is still running (a question, voice capture or automatic sync target). Try again when it finishes.')
            return False
        self.stop_wake() if self.wake_armed or self.open_capture else None
        for b in self.buttons: b.setEnabled(False)
        self.job_label=label
        self.worker=Worker(operation,reports_progress=progress is not None)
        self.foreground_callback=callback or self.output.appendPlainText
        if progress is not None:self.worker.progress.connect(progress)
        self.worker.done.connect(self.deliver_job)
        self.worker.finished.connect(self.enable)
        self.worker.start()
        return True
    def deliver_job(self,text):
        if not self.closing and self.sender() is self.worker and self.foreground_callback is not None:
            self.foreground_callback(text)
    def enable(self):
        worker=self.worker; self.worker=None;self.foreground_callback=None;self.job_label=None
        if worker is not None: worker.deleteLater()
        if not self.closing:
            for b in self.buttons: b.setEnabled(True)
            queued,self.queued_question=self.queued_question,None
            if queued:QTimer.singleShot(0,lambda:self.send_queued_question(queued))
            heard,self.heard_question=self.heard_question,None
            if heard and not queued and self.background_authorized('wake'):self.submit_background_voice(heard,origin='wake')
    def send_queued_question(self,text):
        """Send a question typed while a long job ran, unless the player has started typing something else."""
        if self.closing or self.question.text().strip():
            if not self.closing:self.output.appendPlainText('Queued question not sent because the box has new text: '+text[:200])
            return
        self.output.appendPlainText('Sending your queued question now.')
        self.question.setText(text);self.ask()
    def cancel_generation(self):
        if self.generation_cancel is not None:
            self.generation_cancel.set()
            self.cancel_generation_button.setEnabled(False)
            self.generation_progress.setText('Cancellation requested; waiting for local response.')

    def refresh_generation_progress(self):
        if self.generation_cancel is not None and not self.generation_cancel.is_set():
            self.generation_progress.setText(f'Generating answer — {self.generation_chars:,} characters received; checking final response.')

    def ask(self):
        typed=self.question.text();plain=self.phrases.expand(self.called(typed,''))
        if plain!=typed:self.question.setText(plain)
        with self.crew.floor(self.crew.address(plain.strip())[1]):self.ask_now()
    def ask_now(self):
        if not self.capturing() and self.voice_worker is None:
            # Answered at once, also while a long answer or download is still running.
            asked=self.question.text().strip();said,who=self.crew.address(asked);handled=self.crew.handle(said,'typed',who)
            if handled is not None:
                self.question.clear();self.output.appendPlainText('\nYou: '+asked);self.show_reply(*handled);return
            reply=self.ship_question(said)
            if reply is not None:
                self.question.clear();self.output.appendPlainText('\nYou: '+asked);self.show_reply(reply,self.crew.facts(who));return
        if self.worker is not None and not self.capturing() and self.voice_worker is None and self.question.text().strip():
            # Long jobs (knowledge acquisition can take minutes) used to swallow the question with only a small status note.
            label=self.job_label or 'Another task'
            replaced=bool(self.queued_question)
            self.queued_question=self.question.text().strip()[:33000];self.question.clear()
            self.output.appendPlainText(f'\nYou: {self.queued_question}\nWaiting: {label} is still running. '
                                        +('Your earlier queued question was replaced. ' if replaced else '')
                                        +'This question will be sent automatically when it finishes.')
            self.voice_status.setText(label+' is running; your question is queued.');return
        if self.worker is not None or self.capturing() or self.voice_worker is not None:
            message='Voice capture or a voice reply is active; stop it first. Your question is still in the box.'
            self.voice_status.setText(message);self.output.appendPlainText(message);return
        typed=self.question.text().strip();q,who=self.crew.address(typed);control=who is not None and who.control;named=q!=typed
        free=self.described_request(typed,who)
        from .stop_talking import asked as stop_asked
        if stop_asked(q,self.everyday.phrases):self.question.clear();self.stop_talking();return
        if self.performance_page.take(q,'typed',who,typed) or self.handy.take(q,'typed',who,typed) or self.music.take(q,'typed',who,typed) or self.apps.take(q,'typed',who,typed) or self.verse.take(q,'typed',who,typed) or self.web.take(q,'typed',who,typed):return
        q=self.live_trade_command(q)
        if not q: return
        if not control:q=self.continued(q)
        before=('','') if control else self.note_question(q);knows=self.understand.isChecked() and not control
        from .game_input_policy import preview
        command_preview=self.timed_reminder_command(q)
        if command_preview is None:
            command_preview,redo=self.conversation_command(q,'typed')
            if redo is not None and redo!=q:
                self.output.appendPlainText('\nYou: '+q);self.question.setText(self.crew.named(who,redo));return self.ask()
        if command_preview is None:command_preview=self.game_action_command(q,'typed')
        if command_preview is None:command_preview=self.chat_action(q,'typed')
        if command_preview is None:
            routed=self.copilot_route(q)
            if routed is not None and routed[0]=='ask':q=routed[1]
            elif routed is not None:command_preview=routed[1]
        if command_preview is None:command_preview=self.hud_command(q)
        if command_preview is None:command_preview=preview(q,{phrase:field.text() for phrase,field in self.voice_command_keys.items()})
        if command_preview is not None:
            self.talk.answered(command_preview)
            self.question.clear();self.output.appendPlainText('\nYou: '+(typed if named else q));self.show_reply(command_preview,self.crew.facts(who));return
        model=self.model.text().strip(); context=self.current_context();aware=self.situation_args()
        monitor=self.resource_monitor if self.resource_monitor_enabled.isChecked() else None
        timings=None if self.private_conversation.isChecked() else self.inference_session
        notes=self.session_notes(q);crew_args=self.crew.args(who);act=not control and self.crew.denied('actions') is None;only=self.crew.uses();cloud=self.chatgpt.plan.for_question(private=self.private_conversation.isChecked(),control=control)
        from threading import Event
        cancel=Event();reader=self.chatgpt.plan.reader(private=self.private_conversation.isChecked(),control=control,cancel=cancel,unspoken=self.before_typed)
        self.generation_chars=0
        def progress(size):self.generation_chars=size
        picked=[];metrics=[];meant=[]
        # Stream the reply: words appear as the model writes them, and with "Speak replies" on, Kokoro starts on the
        # first sentence. The checked reply (citations, sources, warnings) replaces the draft when it is complete.
        self.live_token-=1;live=self.live_token;feed=self.speech_feed
        speak_stream=not control and self.typed_speech_stream(who)   # the controller's answer is checked before it is shown or said
        speech=self.stream_token
        self.think_aloud()
        def work():
            profile=preferences(self.kb)
            provider=Ollama(model,profile.get('performance','light'))
            action=self.model_action(free or q,provider,profile,free=free is not None) if act else None
            if action is not None:picked.append(action);return ''
            found=self.understood(q,provider,profile,before,only,reader) if knows else None
            if found is not None:
                meant.append(found)
                if found[1]:return ''
            return answer(found[0] if found is not None else q,self.kb,provider,context,**aware,resource_monitor=monitor,inference_session=timings,cancel=cancel,progress=progress,session_notes=notes,cloud=cloud,**crew_args,
                          on_text=None if control else lambda delta:feed.text.emit(delta,live),on_metrics=metrics.append)
        def finished(text):
            self.generation_timer.stop()
            self.generation_cancel=None
            self.cancel_generation_button.setEnabled(False)
            self.generation_progress.clear();self.chatgpt.show()
            if self.live_token==live:self.live_token-=1;self.output.endLive()
            # Finishing the stream also advances the token, so check first.
            stopped=self.stream_token!=speech
            if reader is not None and reader.note:self.output.appendPlainText(reader.note)
            if meant and not cancel.is_set():
                self.output.appendPlainText('Understood as: '+meant[0][0]);self.remember_meaning(meant[0][0])
                if meant[0][1]:
                    with self.crew.floor(who):text=self.helper_reply(meant[0][0],'typed')
            if not cancel.is_set() and not picked and not control:self.talk.answered(text)
            spoke=speak_stream and not cancel.is_set() and not picked and not (meant and meant[0][1]) and not stopped and self.end_stream_speech(text,False)
            if speak_stream and not spoke and self.stream_token==speech:
                if self.stream_speaking and self.kokoro is not None:self.kokoro.end()
                self.stream_sentences=None;self.stream_token+=1
            if cancel.is_set():self.output.appendPlainText('Generation cancelled.')
            elif picked:
                with self.crew.floor(who):self.show_reply(self.propose_chat_action(picked[0],'model'),who)
            elif meant and meant[0][1]:self.show_reply(text,self.crew.facts(who))
            elif who is not None and (control or not (stopped or spoke)):self.show_reply(self.crew.finish(who,text),who)
            elif stopped or spoke:
                from .immersion import in_universe
                self.output.appendReply(self.crew.label(who)+in_universe(text if who is None else self.crew.finish(who,text)))
            else:self.show_command_reply(q,text)
            self.everyday.size(metrics)
        if self.run_job(work,finished):
            self.generation_cancel=cancel
            self.cancel_generation_button.setEnabled(True)
            self.generation_timer.start()
            self.question.clear(); self.output.appendPlainText('\nYou: '+(typed if named else q));self.output.beginLive();self.everyday.waiting(cancel)
        else:
            self.live_token-=1
            if speak_stream:self.stream_sentences=None;self.stream_token+=1
    def typed_speech_stream(self,who=None):
        """Typed question with "Speak replies" on: get Kokoro ready to speak sentences as they stream. False otherwise."""
        if not self.speak_replies.isChecked() or not self.kokoro_enabled.isChecked() or self.voice_worker is not None:return False
        if self.capturing() or self.kokoro_playback() is None:return False
        from .speech_stream import SentenceStream
        self.stop_speech();self.stream_token+=1
        self.stream_sentences=SentenceStream(self.verbosity_fields['speech_verbosity'].currentText(),model=True);self.stream_who=who
        return True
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
            from .inference_settings import values
            saved=values(p)
            for pref,field in self.inference_fields.items():
                if cleared or key==pref:field.setCurrentIndex(field.findData(saved[pref]))
            if cleared or key=='temperature_percent':self.temperature.setValue(saved['temperature_percent'])
            if cleared or key=='workload':self.workload.setCurrentText(p.get('workload','manual'))
            if cleared or key=='ai_gpu':self.dedicated_gpu.setChecked(ai_own_gpu(p))
            for pref,field in [('tools',self.model_tools),('memory',self.older_memory),('hybrid',self.hybrid),*self.advanced_preferences.items()]:
                if cleared or key==pref:field.setChecked(p.get(pref)=='on')
            from .model_policy import DEFAULTS
            for pref,field in self.resource_fields.items():
                if cleared or key==pref:field.setValue(int(p.get(pref,DEFAULTS[pref])))
        self.show_reply(text)

    def show_reply(self,text,who=None):
        """who: the crew member who says it, in their own voice. None is the ship computer."""
        from .immersion import in_universe
        text=in_universe(text);self.output.appendReply(self.crew.label(who)+text)
        if self.speak_replies.isChecked():
            from .voice_review import reply_for_speech
            self.crew.say(who,reply_for_speech(text,self.verbosity_fields['speech_verbosity'].currentText()))
    def import_kb(self):
        # Retire the legacy unverified desktop replacement route; preserve one reviewed path.
        self.tabs.setCurrentIndex(3)
        self.verified_import()

    def integration_policy(self):
        from .game_input_policy import policy
        from .telemetry_provider import capability_report
        self.output.appendPlainText(policy()+'\n'+capability_report())
        self.voice_status.setText('Direct connections disabled. Optional local bridge under Operations.')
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
        if not self.local_reminders.isChecked() or self.resource_worker is not None or self.worker is not None or self.reminder_worker is not None or self.voice_in_use():return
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
    def wake_listening_only(self):
        """The wake listener is only waiting for the phrase (or an always-listening capture for speech): nothing is being recorded, transcribed or tested."""
        if self.open_listening_only():return True
        return self.wake_armed and self.recorder.stream is None and not self.wake_capture and self.wake_trial is None and self.voice_worker is None
    def voice_in_use(self):
        """Someone is speaking, being transcribed or being asked for the wake phrase. Co-pilot mode waiting for speech does not count, or it would block these jobs all the time."""
        return self.voice_worker is not None or self.capturing() or self.wake_armed and not self.wake_listening_only()
    def conversation_busy(self):
        """A spoken exchange is in progress. In co-pilot mode the listening window is always open, so only an actual
        capture or a pending follow-up counts; otherwise the whole hands-free window does (unchanged)."""
        if self.copilot_saved is not None:return bool(self.followup_pending or self.background_capture or self.wake_capture)
        return self.conversation_deadline>time.monotonic()
    def can_speak_notice(self,urgent=False):
        return self.notice_speech_gate.admit(time.monotonic(),urgent=urgent,enabled=self.speak_alerts.isChecked(),visible=self.isVisible() or (self.tray is not None and self.tray_alerts.isChecked()),
                         busy=self.worker is not None,recording=self.capturing(),
                         transcribing=self.voice_worker is not None,wake=self.wake_armed and not self.wake_listening_only(),
                         conversation=self.conversation_busy(),
                         speech=self.held is not None or self.speech.state()!=QProcess.ProcessState.NotRunning or bool(self.neural and self.neural.active or self.kokoro is not None and self.kokoro.active),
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
        self.log_observation=None;self.context=''; self.status.setText(self.context); self.refresh_observation_overlay()
        return True
    def clear(self):
        if self.live_worker is not None:
            self.voice_status.setText('Stop telemetry monitoring before clearing memory.');return
        if self.worker is not None or self.voice_worker is not None or self.capturing() or self.reminder_worker is not None:
            self.voice_status.setText('Finish active operations before clearing memory.');return
        if QMessageBox.question(self,"Clear memory?","Delete local conversations, player preferences, everything Nexus remembers between sessions, saved gameplay context presets, operational lessons, in-memory monitoring debrief and voice training results, wake test statistics, ambient baseline, selected vocabulary and saved voice profiles? Hangar, inventory, the money log (Settings > Memory > Money log deletes it), saved ship HUD history and separately recorded telemetry history are retained. Existing backups are unaffected.") != QMessageBox.StandardButton.Yes:return
        if self.live_worker is not None or self.worker is not None or self.voice_worker is not None or self.capturing() or self.reminder_worker is not None:
            self.voice_status.setText('Operation started during confirmation; memory unchanged.');return
        from .memory_state import clear_personal
        try:self.session_memory.lasting.clear()
        except OSError as exc:
            self.voice_status.setText('Memory clear stopped: the file with what Nexus remembers is in use ('+type(exc).__name__+'). Nothing else was deleted.');return
        self.session_memory.forget();self.talk.forget();self.chatgpt.plan.forget()
        try:clear_personal(self.kb)
        except Exception as exc:
            self.voice_status.setText('What Nexus remembers was deleted, but clearing the rest failed; database changes rolled back: '+type(exc).__name__);return
        try:self.portraits.clear()
        except OSError as exc:self.voice_status.setText('Some crew pictures are in use and were not deleted ('+type(exc).__name__+').')
        self.output.clear();self.show_character(None);self.crew.reload();self.crew_editor.reload(); self.persona.setCurrentText("balanced"); self.performance.setCurrentText("light"); self.model_tools.setChecked(False); self.older_memory.setChecked(False)
        for field in self.verbosity_fields.values():field.setCurrentText('medium')
        from .inference_settings import DEFAULTS as inference_defaults
        for key,field in self.inference_fields.items():field.setCurrentIndex(field.findData(inference_defaults[key]))
        self.temperature.setValue(inference_defaults['temperature_percent'])
        for field in self.advanced_preferences.values():field.setChecked(False)
        self.private_conversation.setChecked(preferences(self.kb).get('private')=='on')
        from .model_policy import DEFAULTS as policy_defaults
        self.workload.setCurrentText('manual');self.gpu_adapter.clear();self.hybrid.setChecked(False);self.gpu_bound.setChecked(False);self.dedicated_gpu.setChecked(False)
        for key,field in self.resource_fields.items():field.setValue(int(policy_defaults[key]))
        self.reminder_session+=1;self.reminder_seen.clear()
        self.transition_tracker.reset();self.transition_history.clear();self.live_state.clear_gameplay_events();self.live_state.clear_debrief()
        self.clear_voice_vocabulary();self.training_result.clear();self.voice_rules.clear();self.transcription_rules=()
        self.voice_corrections.setChecked(False);self.voice_learning.setChecked(False);self.transcription_learning=False;self.training_candidates=()
        self.voice_profile_status.setText('Voice profiles and session rules cleared.')
        self.clear_noise_calibration();self.reset_wake_trials()
        self.disarm_conversation();self.stop_speech()
    def show_settings_problem(self):
        """At launch: say when saved settings could not be used, instead of quietly running on defaults."""
        if not self.settings_problem:return False
        self.output.appendPlainText('Your settings file is damaged, so Nexus is using default settings. The next save keeps the damaged file in the data folder as desktop-settings.json.damaged-<time>. Check Settings, then save.'
                                    if self.settings_problem=='damaged' else
                                    'Another program is holding your settings file, so Nexus is using default settings for now. Your saved settings are unchanged: close Nexus and open it again before you save settings.')
        return True

    def report_unexpected(self,kind):
        """An error no handler caught. Type only: messages and traces can include personal paths or data."""
        now=time.monotonic();last=self.unexpected.get(kind)
        self.unexpected[kind]=now
        if self.closing or last is not None and now-last<60:return   # a timer can raise the same error many times a second
        self.output.appendPlainText(f'Something went wrong inside Nexus ({kind}). The last thing you asked for may not have happened. If it keeps happening, use Diagnostics > Report bug.')

    def update_glance(self,now=None):
        from .glance import readout
        from .situations import shown
        self.glance_scene=shown(self.display_mode,self.live_state.scene())
        self.glance.show_readout(readout(*self.live_state.snapshot(now),self.manual_awareness.limits,self.glance_scene))

    def scene_tick(self):
        """Change the glance tiles as soon as the situation does, instead of at the next one-second refresh."""
        from .situations import shown
        if shown(self.display_mode,self.live_state.scene())!=self.glance_scene:self.update_glance()

    def resizeEvent(self,event):
        super().resizeEvent(event);self.arrange()

    def showEvent(self,event):
        super().showEvent(event);self.keep_title_reachable()

    def changeEvent(self,event):
        super().changeEvent(event)
        # Windows moves the window after it reports the change, so look once that is done.
        if event.type()==QEvent.Type.WindowStateChange:QTimer.singleShot(0,self,self.keep_title_reachable)

    def keep_title_reachable(self):
        """The saved place is that of the inside of the window. Only once Windows has made the window is the height of its
        title bar known, so a window that fills the screen is moved down here to keep its buttons on it."""
        from .window_placement import with_title
        if not self.isVisible() or self.windowState()&(Qt.WindowState.WindowMinimized|Qt.WindowState.WindowMaximized|Qt.WindowState.WindowFullScreen):return
        g=self.geometry();target=with_title((g.x(),g.y(),g.width(),g.height()),g.y()-self.frameGeometry().y(),self.window_screens()[0])
        if target:self.setGeometry(*target)

    def arrange(self):
        """Lay the window out for its shape. On a wide screen the chat stands beside the live displays, the Diagnostics
        and Knowledge buttons beside their results, and the buttons share the banner line, so nothing is squashed."""
        from .window_placement import is_wide
        if getattr(self,'wide',None) is None:return
        wide=is_wide(self.width(),self.height())
        if wide!=self.wide:
            self.wide=wide;layout=self.main_layout
            # Side by side needs more width than one below the other; without its own minimum the window could not be made narrow again.
            # It is let go only once the new layout has worked out its sizes, or the old, wider figure would stretch the window again.
            if wide:self.setMinimumSize(640,480)
            else:QTimer.singleShot(0,self,self.release_minimum)
            layout.setContentsMargins(*((22,14,22,12) if wide else (14,10,14,8)));layout.setSpacing(12 if wide else 8)
            self.glance.grid.setSpacing(14 if wide else 8)
            for split in (self.deck_splitter,self.diagnostics_splitter,self.knowledge_splitter):
                split.setOrientation(Qt.Orientation.Horizontal if wide else Qt.Orientation.Vertical);split.setHandleWidth(18 if wide else 10)
                self.size_split(split)
            self.side_text.apply()   # hidden, the question box stays below the displays on any shape
        self.place_controls()

    def release_minimum(self):
        if not self.wide:self.setMinimumSize(0,0)

    def size_split(self,split):
        """The starting share of each side. You can still drag the line between them."""
        if split is self.deck_splitter:
            if split.count()<2:return   # glance view has the live display
            if self.wide:side=min(1100,round(self.width()*0.36));split.setSizes([self.width()-side,side])
            else:split.setSizes([480,320])
        elif self.wide:split.setSizes([max(600,self.width()-1150),1150])   # the cards are 1080 wide at most
        else:split.setSizes([300,360])   # results above, a few rows of buttons in reach below

    def place_controls(self):
        """The buttons go at the end of the banner line on a wide screen; in glance view they keep their own row."""
        layout=self.main_layout;banner=self.wide and not self.glance_view_button.isChecked()
        if banner==(self.controls.parentWidget() is self.glance):return
        if banner:self.glance.banner.addWidget(self.controls)
        else:layout.insertWidget(layout.indexOf(self.glance)+1,self.controls)
        self.controls.show()   # Qt hides a widget that changes parent.

    def build_display_controls(self,row):
        """Follow, fix or pin the displays, and how much they move. Saved in window.ini."""
        from .situations import AUTO,MODES,mode_title
        from .motion_qt import MOTIONS
        from .wheel_guard import PageComboBox
        self.display_mode=AUTO;self.still=False;self.glance_scene='flight'
        self.display_box=PageComboBox();self.motion_box=PageComboBox()
        for mode in MODES:self.display_box.addItem(mode_title(mode),mode)
        for key,title in MOTIONS:self.motion_box.addItem(title,key)
        self.display_box.setAccessibleName('Displays');self.motion_box.setAccessibleName('Motion')
        self.display_box.setToolTip('Which tiles and live display to show. Say "combat view" to pin one, "automatic view" to follow you again.')
        self.motion_box.setToolTip('Reduced stops fades and moving effects. Match Windows follows Animation effects in Windows accessibility settings.')
        for name,box in (('display_mode',self.display_box),('motion',self.motion_box)):
            index=box.findData(self.window_settings.value(name));box.setCurrentIndex(max(0,index))
            box.currentIndexChanged.connect(self.apply_display_controls);box.currentIndexChanged.connect(lambda _:self.update_glance());row.addWidget(box)
        self.apply_display_controls()

    def apply_display_controls(self,*_):
        from .motion_qt import reduced,set_still
        self.display_mode=self.display_box.currentData();self.still=self.glance.still=reduced(self.motion_box.currentData())
        set_still(self.still)
        self.window_settings.setValue('display_mode',self.display_mode);self.window_settings.setValue('motion',self.motion_box.currentData())

    def set_glance_view(self,on):
        """Glance view hides the tabs and enlarges the readout; replies and the question box stay reachable."""
        on=bool(on);self.tabs.setVisible(not on);self.rail.setVisible(not on);self.glance_spacer.setVisible(on);self.glance.set_large(on)
        self.glance_smaller.setVisible(on);self.glance_larger.setVisible(on)
        self.side_text.button.setVisible(not on);self.move_live_panel(on);self.fold_glance();self.move_brand(on)
        if self.glance_view_button.isChecked()!=on:self.glance_view_button.setChecked(on)
        if getattr(self,'wide',None) is not None:self.place_controls()
        self.window_settings.setValue('glance_view','1' if on else '0')

    def move_brand(self,glance):
        """The living mark shows whether Nexus hears you, so it stays in view when the menu is hidden."""
        self.brand_row.setDirection(QBoxLayout.Direction.LeftToRight if glance else QBoxLayout.Direction.TopToBottom)
        if glance:self.glance_row.insertWidget(0,self.brand_box)
        else:self.rail.column.insertWidget(0,self.brand_box,0,Qt.AlignmentFlag.AlignHCenter)
        self.brand_box.show()   # Qt hides a widget that changes parent.

    def fold_glance(self):
        """The tiles stay with the Command deck and glance view. Other tabs keep the banner (it names any warning) and get their room."""
        self.glance.fold(self.tabs.currentIndex()!=0 and not self.glance_view_button.isChecked())

    def move_live_panel(self,glance):
        """The one live display panel fills the space under the glance tiles, and goes back above the chat afterwards."""
        home=self.live_panel.parentWidget() is self.deck_splitter
        if glance and home:self.deck_sizes=self.deck_splitter.sizes();self.deck_wide=getattr(self,'wide',False);self.glance_spacer.layout().addWidget(self.live_panel)
        elif not glance and not home:
            self.deck_splitter.insertWidget(0,self.live_panel);self.deck_splitter.setStretchFactor(0,3)
            if self.deck_wide==getattr(self,'wide',False):self.deck_splitter.setSizes(self.deck_sizes)
            else:self.size_split(self.deck_splitter)   # the shape changed meanwhile
            self.live_panel.show()
        self.glance_spacer.fit()

    def view_command(self,text):
        """"glance view", "normal view", "make the tiles bigger": Nexus's own window only. Reply text, or None for other text."""
        from .glance import view_request
        from .situations import AUTO,FIXED,mode_name,mode_request
        mode=mode_request(text)
        if mode is not None:
            self.display_box.setCurrentIndex(self.display_box.findData(mode))
            if mode==AUTO:return 'The displays follow what you are doing.'
            if mode==FIXED:return 'The displays stay as they are. Say "automatic view" to have them follow you.'
            return mode_name(mode)+' view pinned. Say "automatic view" to have it follow you again.'
        kind=view_request(text)
        if kind is None:return None
        shown=self.glance_view_button.isChecked()
        if kind in ('on','off'):
            on=kind=='on'
            if shown==on:return 'Glance view is already '+kind+'.'
            self.glance_view_button.setChecked(on)
            return 'Glance view on. Say "normal view" to go back.' if on else 'Back to the normal view.'
        before=self.glance.scale;self.step_glance_size(1 if kind=='bigger' else -1)
        if self.glance.scale==before:return 'The glance tiles are already at their '+('largest' if kind=='bigger' else 'smallest')+' size.'
        return f'Glance tiles at {self.glance.scale:.0%}.'+('' if shown else ' Say "glance view" to see them.')

    def step_glance_size(self,direction):
        """One size step for the glance-view tiles (applies in glance view); remembered in window.ini."""
        from .glance import step_scale
        scale=step_scale(self.glance.scale,direction);self.glance.set_scale(scale)
        self.window_settings.setValue('glance_scale',str(scale))

    def window_screens(self):
        from PySide6.QtGui import QGuiApplication
        rect=lambda r:(r.x(),r.y(),r.width(),r.height())
        primary=QGuiApplication.primaryScreen()
        return [rect(s.availableGeometry()) for s in QGuiApplication.screens()],rect(primary.availableGeometry()) if primary else None

    def restore_window_placement(self):
        """Reopen where Nexus was last closed; first run prefers a monitor above the game screen. Never off-screen."""
        from .window_placement import parse,restore,first_run
        screens,primary=self.window_screens()
        saved=restore(parse(self.window_settings.value('geometry')),screens)
        target=saved or first_run(screens,primary)
        if target:self.setGeometry(*target)
        if self.window_settings.value('maximized')=='1' and saved:self.setWindowState(self.windowState()|Qt.WindowState.WindowMaximized)
        from .glance import SCALES
        try:scale=float(self.window_settings.value('glance_scale') or 1.0)
        except (TypeError,ValueError):scale=1.0
        if scale in SCALES:self.glance.set_scale(scale)
        if self.window_settings.value('glance_view')=='1':self.glance_view_button.setChecked(True)

    def save_window_placement(self):
        from .window_placement import serialize,valid_rect
        maximized=self.isMaximized();g=self.normalGeometry() if maximized or self.isFullScreen() else self.geometry()
        rect=(g.x(),g.y(),g.width(),g.height())
        if valid_rect(rect):self.window_settings.setValue('geometry',serialize(rect))
        self.window_settings.setValue('maximized','1' if maximized else '0');self.window_settings.sync()

    def closeEvent(self,event):
        if not self.closing:
            self.closing=True
            self.hangar.live.stop()
            self.crew_editor.leave()
            self.save_window_placement()
            self.finish_game_session(self.session_tracker.end(),speak=False)   # Save the session in progress on exit.
            self.money.close()
            self.stop_timer.stop();self.stop_listener.close();self.everyday.close();self.music.close();self.apps.close();self.verse.close()
            self.performance_record.stop(wait=1.0)   # a record still running is kept
            self.awards.stop();self.event_sounds.stop();self.event_sounds.screen.stop()
            if getattr(self,'flight_watch',None) is not None:self.flight_watch.close()
            if self.ship_status is not None:self.ship_status.close()
            self.stop_screenshot_watch()
            self.cancel_generation()
            self.generation_timer.stop()
            self.inference_session.configure(False)
            self.setEnabled(False)
            for timer in (self.transition_timer,self.resource_timer,self.integrity_timer,self.delta_timer,
                          self.acquisition_timer,self.knowledge_sync_timer,self.updater.timer,self.market_timer,self.trade_alert_timer,self.price_alert_timer,
                          self.reminder_timer,self.patch_timer,self.live_timer,self.ollama_timer,self.terrain_timer,self.timed_reminder_timer,self.held_timer,self.reactions.timer,self.chatter.timer):
                timer.stop()
            self.pending_delta=None;self.pending_acquisition=None;self.acquisition_repeat=0
            self.market_schedule=None;self.market_cursor=0
            self.trade_alert_session+=1;self.trade_alert_config=None;self.trade_alert_seen={}
            self.price_alert_session+=1;self.price_alert_config=None;self.price_alert_seen=set()
            self.resource_epoch+=1;self.reminder_session+=1
            if self.live_stop is not None:self.live_stop.set()
            if getattr(self,'self_test_cancel',None) is not None:self.self_test_cancel.set()
            if self.whisper_cancel is not None:self.whisper_cancel.set()
            self.chatgpt.cancel_sign_in()
            if self.knowledge_cancel is not None:self.knowledge_cancel.set()
            self.updater.stop()
            self.telemetry_passphrase=None;self.action_gate.cancel()
            if self.watcher is not None:self.watcher.requestInterruption()
            self.stick_buttons.close();self.sound.close();self.memory_keeper.close()
            for key in (self.global_voice,self.global_stop):
                try:key.disable()
                except OSError:pass
            self.disarm_conversation();self.stop_speech()
            self.output.appendPlainText('Closing: no new operations admitted. Waiting for active workers to finish safely.')
        if self.live_worker is not None and not self.live_worker.isRunning():self.stop_live_telemetry()
        if self.watcher is not None and not self.watcher.isRunning():self.stop_watch()
        busy=any(w is not None for w in (self.worker,self.voice_worker,self.reminder_worker,
                                         self.resource_worker,self.live_worker,self.watcher,self.action_worker,self.self_test_worker,self.whisper_worker,self.knowledge_worker,self.reactions.worker,self.chatgpt.job,self.updater.worker))
        audio_busy=self.wake.state()!=QProcess.ProcessState.NotRunning or self.speech.state()!=QProcess.ProcessState.NotRunning or (self.neural is not None and self.neural.process.state()!=QProcess.ProcessState.NotRunning)
        if busy or audio_busy:
            self.voice_status.setText('Closing safely; waiting for active operations.')
            self.shutdown_timer.start(250);event.ignore();return
        self.shutdown_timer.stop()
        if self.tray:self.tray.hide()
        event.accept()
        if self.updater.chosen is not None:QTimer.singleShot(0,QApplication.quit)   # an open side window must not hold up the update

class ErrorRelay(QObject):
    """Carries the type name of an uncaught error from any thread to the window."""
    caught=Signal(str)

def show_uncaught_errors(window):
    """Errors in button and timer handlers used to vanish in the installed app, which has no console."""
    relay=ErrorRelay(window);relay.caught.connect(window.report_unexpected)
    def hook(kind,value,trace):
        try:relay.caught.emit(kind.__name__)
        except RuntimeError:pass   # the window is already gone
        if sys.stderr is not None:sys.__excepthook__(kind,value,trace)   # run from source: keep the trace in the console
    sys.excepthook=hook
    threading.excepthook=lambda args:hook(args.exc_type,args.exc_value,args.exc_traceback)
    return relay

def only_instance():
    """A lock held while Nexus runs, or None when another Nexus already uses this data folder. Two at once would both hear
    a spoken command and send it twice, and overwrite each other's saved files. A lock left by a crash is taken over."""
    from PySide6.QtCore import QLockFile
    DATA.mkdir(parents=True,exist_ok=True)
    lock=QLockFile(str(DATA/'nexus.lock'));lock.setStaleLockTime(0)
    if lock.tryLock(500):return lock
    return None if lock.error()==QLockFile.LockError.LockFailedError else lock   # a lock that can't be created must not stop Nexus

def main():
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app=QApplication(sys.argv);lock=only_instance()
    if lock is None:
        QMessageBox.information(None,'Nexus is already running','Nexus is already open. Look for its window or its icon in the system tray by the clock.');return 0
    window=Window(); window.show();show_uncaught_errors(window);window.show_settings_problem()
    marker=DATA/'setup-seen'
    if not marker.exists():
        QMessageBox.information(window,'Welcome — first-run checklist',
            '1. The knowledge base downloads from the Star Citizen Wiki in the background (about 5–10 minutes) and updates when Nexus opens; turn that off in the Knowledge tab.\n2. Install Ollama from ollama.com, then use Settings > Local AI > Set up local AI (or select Offline in Settings).\n3. Optional voice: select a complete local Whisper model folder.\n4. Optional background voice: review Settings > Listening. Live game integrations are blocked.\nCo-pilot mode (wake phrase listening, spoken replies and alerts) starts when Nexus opens; turn it off in Settings > Alerts. If no Whisper folder is set, the base.en voice model (145 MB) downloads from Hugging Face; turn that off in Settings > Listening. No audio is saved and no cloud AI is used unless you sign in to ChatGPT in Settings > Local AI.')
        window.show_setup()
        try:marker.write_text(VERSION,encoding='utf-8')
        except OSError:pass
    # Loopback-only check of Ollama and the selected model; prints guidance only if something is missing.
    QTimer.singleShot(1500,lambda:window.setup_local_ai(quiet=True))
    QTimer.singleShot(4000,window.start_copilot_on_launch);window.watch_ollama()
    QTimer.singleShot(2500,window.auto_whisper)
    QTimer.singleShot(3000,window.auto_knowledge)
    QTimer.singleShot(5000,window.start_telemetry_on_launch);QTimer.singleShot(5500,window.reactions.start);QTimer.singleShot(5500,window.chatter.start);QTimer.singleShot(7000,window.memory_keeper.start);QTimer.singleShot(6000,window.performance_record.start_saved);QTimer.singleShot(500,window.start_keys);QTimer.singleShot(1000,window.everyday.start);QTimer.singleShot(1500,window.sound.start);QTimer.singleShot(1200,window.updater.start)
    QTimer.singleShot(2000,window.show_last_night);QTimer.singleShot(2500,window.show_calendar)
    QTimer.singleShot(6000,window.sticks_tick);window.sticks_timer.start()
    code=app.exec();lock.unlock();window.updater.install();return code
