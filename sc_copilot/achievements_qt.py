"""Local achievements and explicit, session-only kill tracking."""
from pathlib import Path
import sqlite3

from PySide6.QtCore import Qt, QTemporaryDir, QTimer, QUrl
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QDialog, QFileDialog,
    QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPushButton, QSlider,
    QTableWidget, QTableWidgetItem, QVBoxLayout)

from . import eastern
from .achievements import GOALS, KillReader, Progress, mission_event, tone
from .theme import COLORS


class Awards(QDialog):
    def __init__(self, owner, path, entry):
        super().__init__(owner)
        self.owner, self.path, self.entry = owner, path, entry
        self.store = self.reader = None
        self.sounds = {}
        self.temp = QTemporaryDir()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.setWindowTitle('Achievements and sounds')
        self.resize(780,620)
        layout = QVBoxLayout(self)
        self.summary = QLabel()
        self.summary.setProperty('ink','accent');self.summary.setStyleSheet('font-size: 18px; font-weight: bold')
        layout.addWidget(self.summary)
        self.table = QTableWidget(len(GOALS),4)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setHorizontalHeaderLabels(['Achievement','Goal','Progress','Unlocked'])
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table)
        self.options = {}
        for key,title in [('chime','Achievement chime'),('kill','Kill sound')]:
            row = QHBoxLayout()
            check = QCheckBox(title)
            self.options[key] = check
            check.toggled.connect(lambda enabled,k=key:self.setting(k,int(enabled)))
            row.addWidget(check)
            preview = QPushButton('Preview')
            preview.clicked.connect(lambda checked=False,k=key:self.play(k))
            row.addWidget(preview)
            layout.addLayout(row)
        self.volume = QSlider(Qt.Orientation.Horizontal)
        self.volume.setRange(0,100)
        self.volume.setTracking(False)
        self.volume.valueChanged.connect(lambda v:self.setting('volume',v))
        layout.addWidget(QLabel('Effects volume'))
        layout.addWidget(self.volume)
        note = QLabel('Optional kill tracking reads new Actor Death entries in your chosen Game.log. '
                      'Only kills credited to your handle count. Tracking continues when this panel closes '
                      'until stopped, private mode starts or the app exits. Muting sound keeps counting. '
                      'Players report that recent Star Citizen builds no longer write these entries; then nothing is counted.')
        note.setWordWrap(True)
        layout.addWidget(note)
        self.handle = QLineEdit()
        self.handle.setPlaceholderText('Exact player handle · this session only')
        layout.addWidget(self.handle)
        self.toggle = QPushButton('Choose Game.log and start kill tracking')
        self.toggle.clicked.connect(self.choose)
        layout.addWidget(self.toggle)
        self.status = QLabel('Tracking off. No historical kill import.')
        layout.addWidget(self.status)
        entry.clicked.connect(self.open_panel)
        owner.private_conversation.toggled.connect(self.privacy)
        self.privacy(owner.private_conversation.isChecked())

    def privacy(self, enabled):
        self.entry.setEnabled(not enabled)
        if enabled:
            self.stop()
            self.close()
            self.handle.clear()
            for effect in self.sounds.values():
                effect.stop()
        elif self.store is None:
            try:
                self.store = Progress(self.path)
                prefs = self.store.settings()
                for key,widget in {**self.options,'volume':self.volume}.items():
                    widget.blockSignals(True)
                    if key=='volume':
                        widget.setValue(prefs[key])
                    else:
                        widget.setChecked(bool(prefs[key]))
                    widget.blockSignals(False)
                history, _ = self.owner.mission_ledger.fleet_records()
                self.store.record(mission_event(row) for row in history)
            except (OSError,sqlite3.Error,ValueError,AttributeError):
                self.status.setText('Local progress or mission history unavailable.')

    def open_panel(self):
        if self.owner.private_conversation.isChecked():
            return
        if self.store is None:
            self.privacy(False)
        self.refresh()
        self.show()
        self.raise_()

    def refresh(self):
        if not self.store:
            return
        try:
            totals,earned = self.store.state()
        except sqlite3.Error:
            self.status.setText('Could not read achievements.')
            return
        self.summary.setText(f'{len(earned)} of {len(GOALS)} unlocked  ·  {totals.get("kills",0)} kills')
        for i,(title,key,goal,description) in enumerate(GOALS):
            progress = f'{min(goal,totals.get(key,0)):,} / {goal:,}'
            for j,text in enumerate((title,description,progress,eastern.shown(earned.get(title,'Locked')))):
                cell = QTableWidgetItem(text)
                if title in earned:
                    from PySide6.QtGui import QColor
                    cell.setForeground(QColor(COLORS['accent']))
                self.table.setItem(i,j,cell)

    def setting(self,key,value):
        if self.store:
            try:
                self.store.setting(key,value)
            except sqlite3.Error:
                self.status.setText('Could not save audio settings.')
        if key in self.sounds and not value:
            self.sounds[key].stop()

    def play(self,key):
        if self.owner.private_conversation.isChecked() or self.volume.value()==0:
            return
        try:
            if key not in self.sounds:
                from PySide6.QtMultimedia import QSoundEffect
                if not self.temp.isValid():
                    raise OSError()
                path = Path(self.temp.path())/(key+'.wav')
                path.write_bytes(tone(key))
                effect = QSoundEffect(self)
                effect.setSource(QUrl.fromLocalFile(str(path)))
                self.sounds[key] = effect
            effect = self.sounds[key]
            effect.setVolume(self.volume.value()/100)
            effect.play()
        except (ImportError,OSError,RuntimeError):
            self.status.setText('Sound output unavailable.')

    def record(self,events):
        if not self.store or self.owner.private_conversation.isChecked():
            return
        try:
            titles,kills = self.store.record(events)
        except (sqlite3.Error,OSError):
            self.status.setText('Progress could not be saved.')
            return
        if kills and self.options['kill'].isChecked() and not self.owner.event_sounds.uses('kill'):
            self.play('kill')
        if titles:
            self.owner.output.appendPlainText('Achievement unlocked · '+', '.join(titles))
            if self.options['chime'].isChecked():
                self.play('chime')
        if self.isVisible():
            self.refresh()

    def mission(self,record):
        event = mission_event(record)
        if event:
            self.record([event])

    def choose(self):
        if self.reader:
            self.stop()
            return
        if not self.handle.text().strip():
            self.status.setText('Enter your exact handle before selecting Game.log.')
            return
        path,_ = QFileDialog.getOpenFileName(self,'Track new kills for this session','','Game log (Game.log)')
        if path and not self.owner.private_conversation.isChecked():
            self.start(path)

    def start(self,path):
        try:
            self.reader = KillReader(path,self.handle.text())
        except (OSError,ValueError):
            self.status.setText('Check your handle and select a readable Game.log.')
            return
        self.handle.setEnabled(False)
        self.toggle.setText('Stop kill tracking')
        self.entry.setText('Achievements · Tracking kills')
        self.status.setText('Tracking new kills in this session.')
        self.timer.start(400)

    def poll(self):
        if self.reader is None or self.owner.private_conversation.isChecked():
            self.stop()
            return
        try:
            events = self.reader.poll()
            if events:
                self.record(events)
        except OSError:
            self.stop()
            self.status.setText('Game.log changed or became unavailable. Select it again.')

    def stop(self):
        self.timer.stop()
        self.reader = None
        self.handle.setEnabled(True)
        self.toggle.setText('Choose Game.log and start kill tracking')
        self.entry.setText('Achievements and sounds')
        self.status.setText('Tracking off.')
