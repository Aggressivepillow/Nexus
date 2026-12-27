"""Opt-in per-session SC Telemetry Deck advisories and manual incident review."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import random
import time

from PySide6.QtCore import Qt, QTemporaryDir, QTimer, QUrl, QProcess
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QCheckBox, QLabel, QLineEdit,
                               QPlainTextEdit, QPushButton, QFileDialog)

from . import eastern
from .flight_watch import Watch, click_wav, poll
from .incident_review import read_log


class FlightWatch(QDialog):
    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.setWindowTitle('Flight warnings and incident review')
        layout = QVBoxLayout(self)
        def note(text):
            widget = QLabel(text)
            widget.setWordWrap(True)
            layout.addWidget(widget)
            return widget
        def button(text, callback):
            widget = QPushButton(text)
            widget.setAutoDefault(False)
            widget.clicked.connect(callback)
            layout.addWidget(widget)
            return widget
        note('Source: official game telemetry when it is connected under Operations (no token needed), otherwise the SC Telemetry Deck web app on this PC with a Read external token (ship, character and telemetry access). Closing this window disconnects.')
        self.official = False
        self.official_button = button('Use official game telemetry',self.use_official)
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key.setPlaceholderText('External token · session only')
        layout.addWidget(self.key)
        self.connect_button = button('Connect read-only',self.toggle)
        self.status = note('Disconnected')
        self.geiger = QCheckBox('Geiger ticks for positive ambient radiation')
        self.geiger.setChecked(True)
        self.voice = QCheckBox('Speak landing warnings while voice input is idle')
        layout.addWidget(self.geiger)
        layout.addWidget(self.voice)
        note('Radar height assumed in meters. Sink rate uses terrain closure, including rising ground. Verify in game. Radiation intensity is relative.')
        self.readings = note('No readings')
        self.banner = note('')
        self.banner.setProperty('ink','caution');self.banner.setStyleSheet('font-size: 19px; font-weight: bold')
        self.hide_banner = QTimer(self)
        self.hide_banner.setSingleShot(True)
        self.hide_banner.timeout.connect(self.banner.clear)
        self.sound = None
        self.temp = QTemporaryDir()
        self.test = button('Test Geiger ticks',self.preview)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.step)
        self.ticker = QTimer(self)
        self.ticker.setSingleShot(True)
        self.ticker.timeout.connect(self.tick)
        self.expiry = 0
        self.token = ''
        self.pool = None
        self.pending = None
        self.watch = Watch()
        self.handle = QLineEdit()
        self.handle.setPlaceholderText('Exact player handle for death review')
        layout.addWidget(self.handle)
        button('Review Game.log or crash log · last 8 MiB',self.review)
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.document().setMaximumBlockCount(150)
        layout.addWidget(self.output)
        self.resize(620,660)
        self.finished.connect(self.cleanup)
        owner.private_conversation.toggled.connect(self.privacy)

    def privacy(self, enabled):
        if enabled:
            self.close()

    def cleanup(self, *args):
        self.stop()
        self.handle.clear()
        self.output.clear()

    def stop(self, message='Disconnected'):
        self.timer.stop()
        self.banner.clear()
        self.ticker.stop()
        self.expiry = 0
        self.token = ''
        self.key.clear()
        self.key.setEnabled(True)
        self.connect_button.setText('Connect read-only')
        self.status.setText(message)
        self.readings.setText('No readings')
        self.pending = None
        self.official = False
        self.official_button.setEnabled(True)
        if self.pool:
            self.pool.shutdown(wait=False,cancel_futures=True)
            self.pool = None

    def official_running(self):
        worker = getattr(self.owner,'live_worker',None)
        return worker is not None and worker.isRunning()

    def use_official(self):
        if self.pool or self.official:
            self.stop()
            return
        if self.owner.private_conversation.isChecked():
            return
        if not self.official_running():
            self.status.setText('Connect official game telemetry under Operations first.')
            return
        self.official = True
        self.key.setEnabled(False)
        self.connect_button.setText('Disconnect')
        self.official_button.setEnabled(False)
        self.status.setText('Using official game telemetry…')
        self.watch = Watch()
        self.timer.start(250)

    def toggle(self):
        if self.pool or self.official:
            self.stop()
            return
        if self.owner.private_conversation.isChecked():
            return
        self.token = self.key.text().strip()
        self.key.clear()
        self.key.setEnabled(False)
        self.connect_button.setText('Disconnect')
        self.status.setText('Checking read access…')
        self.watch = Watch()
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.sent = time.monotonic()
        self.pending = self.pool.submit(poll,self.token,True)
        self.timer.start(250)

    def preview(self):
        self.expiry = time.monotonic()+1.6
        self.interval = 160
        self.geiger.setChecked(True)
        self.tick()

    def tick(self):
        if not self.geiger.isChecked() or time.monotonic() >= self.expiry or self.owner.closing:
            return
        if self.sound is None:
            try:
                from PySide6.QtMultimedia import QSoundEffect
                if not self.temp.isValid():
                    raise OSError()
                path = Path(self.temp.path())/'tick.wav'
                path.write_bytes(click_wav())
                self.sound = QSoundEffect(self)
                self.sound.setSource(QUrl.fromLocalFile(str(path)))
                self.sound.setVolume(.42)
            except (ImportError,OSError):
                self.output.appendPlainText('Geiger audio unavailable.')
                self.geiger.setChecked(False)
                return
        self.sound.play()
        self.ticker.start(max(55,round(self.interval*random.uniform(.55,1.45))))

    def step(self):
        if self.owner.closing or self.owner.private_conversation.isChecked():
            self.stop()
            return
        now = time.monotonic()
        if self.official:
            if not self.official_running():
                self.stop('Official game telemetry stopped.')
                return
            sections = self.owner.live_state.sections(now)
            if sections is None:
                self.watch = Watch()
                self.expiry = 0
                self.readings.setText('Waiting for fresh data…')
                return
            self.present_readings(*sections, now, 'Official telemetry')
            return
        if not self.pending.done():
            self.readings.setText('Waiting for fresh data…')
            return
        try:
            vehicle, actor = self.pending.result()
        except PermissionError:
            self.stop('Access denied. Check external token and read permissions.')
            return
        except Exception:
            self.stop('No usable response. Check SC Telemetry Deck on port 8743 and external token format.')
            return
        stale = now - self.sent > 1.5
        self.sent = now
        self.pending = self.pool.submit(poll,self.token,False)
        if stale:
            self.watch = Watch()
            self.expiry = 0
            self.readings.setText('Delayed response discarded.')
            return
        self.present_readings(vehicle, actor, now, 'Connected')

    def present_readings(self, vehicle, actor, now, label):
        self.status.setText(label + ' · vehicle ' + ('present' if vehicle else 'absent') +
                            ' · actor ' + ('present' if actor else 'absent'))
        rad, height, sink, calls = self.watch.update(vehicle, actor, now)
        self.expiry = now + .65 if rad else 0
        if rad:
            self.interval = max(75,700/(1+rad))
            if not self.ticker.isActive() and self.geiger.isChecked():
                self.tick()
        else:
            self.ticker.stop()
        altitude = f'{height:.1f} m' if height is not None else 'unknown'
        descent = f'{max(0,sink):.1f} m/s' if sink is not None else 'unknown'
        self.readings.setText(f'Radar height {altitude} · Sink {descent} · Radiation ' + (f'{rad:g} raw' if rad else 'none reported'))
        if calls:
            self.banner.setText(' '.join(calls))
            self.hide_banner.start(1800)
            self.output.appendPlainText(eastern.clock(time.time(),True)+' · '+' '.join(calls))
            if (self.voice.isChecked() and not self.owner.dialogue_queue and
                    self.owner.speech.state()==QProcess.ProcessState.NotRunning and
                    not (self.owner.neural and self.owner.neural.active)):
                from .voice_mood import mood_for_warning
                from .voice_clips import altitude
                said=altitude(calls[0]);self.owner.speak(said,mood=mood_for_warning(said))

    def review(self):
        path,_ = QFileDialog.getOpenFileName(self,'Review selected log','','Logs (*.log *.txt)')
        if path and not self.owner.private_conversation.isChecked():
            try:
                self.output.appendPlainText(read_log(path,self.handle.text()))
            except OSError:
                self.output.appendPlainText('Could not read selected log.')


def show_watch(owner):
    if owner.private_conversation.isChecked():
        owner.output.appendPlainText('Flight warnings and incident review unavailable in private mode.')
        return
    if getattr(owner,'flight_watch',None) is None:
        owner.flight_watch = FlightWatch(owner)
    owner.flight_watch.show()
    owner.flight_watch.raise_()
