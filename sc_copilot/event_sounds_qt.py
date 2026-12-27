"""Qt side of the player's own sounds: the card in Settings > Voice and the player.

One sound at a time, at most event_sounds.SECONDS long. The microphone that is always open is closed while it plays, so nothing in the
file can be taken for a command, and a sound never starts while the player is talking. It gets quieter while Nexus speaks.
"""
import time

from PySide6.QtCore import QTimer,QUrl
from PySide6.QtWidgets import QFileDialog,QPushButton

from .event_sounds import EVENTS,FROM_LOG,Library,RANK,SECONDS,TYPES,WAIT,Watcher
from .sections_qt import heading
from .settings_qt import Switch
from .wheel_guard import PageComboBox,PageIntegerSpinBox

UNDER_SPEECH=0.3
NOTE=(f'Pick something that happens in the game, then a sound file. Nexus keeps its own copy and plays up to {SECONDS} seconds of it. Nexus does not listen while a sound plays, so short ones work best. '
      'Events marked "game log" need Operations > Read the game log live; the rest come from game telemetry.')


class EventSounds:
    def __init__(self,owner,form,data_dir,settings):
        from .desktop import WrappedNote
        self.owner=owner;self.library=Library(data_dir/'sounds');self.watcher=Watcher()
        self.player=self.audio=None;self.key=None;self.started=0;self.waiting=None      # waiting: (event, when it happened)
        form.addRow(heading('Your own sounds'))
        self.enabled=Switch('Play my own sounds when something happens');self.enabled.setChecked(settings['event_sounds']);form.addRow(self.enabled)
        self.level=PageIntegerSpinBox();self.level.setRange(0,100);self.level.setSuffix('%');self.level.setValue(settings['event_sounds_volume']);form.addRow('Loudness',self.level)
        self.events=PageComboBox()
        for key in EVENTS:self.events.addItem('',key)
        form.addRow('When this happens',self.events)
        self.pick,self.hear,self.drop=(QPushButton(t) for t in ('Choose a sound','Hear it','Remove it'))
        for button in (self.pick,self.hear,self.drop):form.addRow(button)
        self.status=WrappedNote('');form.addRow(self.status);form.addRow(WrappedNote(NOTE))
        self.enabled.toggled.connect(self.choose);self.level.valueChanged.connect(lambda v:owner.remember_choice('event_sounds_volume',v))
        self.events.currentIndexChanged.connect(lambda _:self.show_choice());self.pick.clicked.connect(self.browse);self.hear.clicked.connect(self.example);self.drop.clicked.connect(self.remove)
        self.timer=QTimer(owner);self.timer.setInterval(100);self.timer.timeout.connect(self.tick);self.refresh()
        from .death_screen_qt import DeathScreen
        self.screen=DeathScreen(owner,self,form,data_dir,settings)

    # The card -----------------------------------------------------------------------------------------------------
    def current(self):return self.events.currentData()

    def refresh(self):
        for i,key in enumerate(EVENTS):
            name=self.library.name(key);self.events.setItemText(i,EVENTS[key]+(' (game log)' if key in FROM_LOG else '')+(': '+name if name else ''))
        self.show_choice()

    def show_choice(self):
        name=self.library.name(self.current())
        self.hear.setEnabled(bool(name));self.drop.setEnabled(bool(name));self.status.setText(f'Plays {name}.' if name else 'No sound chosen for this.')

    def choose(self,on):
        self.owner.remember_choice('event_sounds',on)
        if not on:self.stop()

    def browse(self):
        path,_=QFileDialog.getOpenFileName(self.owner,'Choose a sound','','Sounds ('+' '.join('*'+t for t in TYPES)+')')
        if path:self.use(path)

    def use(self,path):
        self.stop()      # Windows keeps a playing file locked
        try:self.library.choose(self.current(),path)
        except ValueError as exc:self.status.setText(str(exc));return
        except OSError as exc:self.status.setText('Could not copy that file ('+type(exc).__name__+').');return
        self.refresh()

    def remove(self):
        self.stop()
        try:self.library.remove(self.current())
        except OSError as exc:self.status.setText('Could not remove it ('+type(exc).__name__+'). Try again in a moment.');return
        self.refresh()

    def example(self):
        if self.owner.capturing():return
        self.stop();self.play(self.current())

    # What happened ------------------------------------------------------------------------------------------------
    def update(self,events,values,now,ship):
        """Called by the reactions timer with what it just read."""
        found=self.watcher.update(events,values,self.owner.live_state.life,now,ship)
        lost=next((e.name for e in events if e.kind=='ship-lost'),'')
        taken=self.screen.happened(found,now,ship(lost) if lost else '')
        if self.enabled.isChecked() and self.level.value():
            key=next((k for k in found if k not in taken and self.library.file(k)),None)
            if key is not None:self.want(key,now)

    def uses(self,key):
        """The player has a sound of their own for this, so a built-in one stays silent."""
        return self.enabled.isChecked() and self.level.value()>0 and self.library.file(key) is not None

    def want(self,key,now,path=None):
        """path: play this file for the event, not the one chosen on the card."""
        for other in (self.key,self.waiting and self.waiting[0]):
            if other is not None and RANK[other]<=RANK[key]:return
        self.waiting=(key,now,path);self.timer.start();self.tick()

    def tick(self):
        owner=self.owner;now=time.monotonic()
        if owner.closing:self.stop();return
        if self.waiting is not None:
            key,at,path=self.waiting
            if now-at>WAIT:self.waiting=None
            elif not (owner.capturing() or owner.voice_worker is not None):self.waiting=None;self.play(key,path)
        if self.key is not None:
            self.loudness()
            if now-self.started>=SECONDS:self.finish()
        elif self.waiting is None:self.timer.stop()

    # Playing ------------------------------------------------------------------------------------------------------
    @property
    def active(self):return self.key is not None

    def loudness(self):
        if self.audio is not None:self.audio.setVolume(self.level.value()/100*(UNDER_SPEECH if self.owner.talking() else 1))

    def open(self):
        """The media player, on the output chosen for the voice."""
        from PySide6.QtMultimedia import QAudioOutput,QMediaDevices,QMediaPlayer
        if self.player is None:
            self.player=QMediaPlayer(self.owner);self.audio=QAudioOutput(self.owner);self.player.setAudioOutput(self.audio)
            self.player.mediaStatusChanged.connect(lambda s:self.finish() if s==QMediaPlayer.MediaStatus.EndOfMedia else self.failed() if s==QMediaPlayer.MediaStatus.InvalidMedia else None)
            self.player.errorOccurred.connect(lambda *_:self.failed())
        wanted=self.owner.audio_output.currentData()
        self.audio.setDevice(next((d for d in QMediaDevices.audioOutputs() if bytes(d.id()).hex()==wanted),QMediaDevices.defaultAudioOutput()))

    def play(self,key,path=None):
        path=path or self.library.file(key);owner=self.owner
        if path is None:return
        if owner.wake_listening_only() and not owner.stop_wake():return
        self.finish()
        try:self.open()
        except (ImportError,RuntimeError):self.failed();return
        self.key=key;self.started=time.monotonic();self.loudness();self.timer.start()
        self.player.setSource(QUrl.fromLocalFile(str(path)));self.player.play()

    def failed(self):
        self.finish();self.status.setText('That sound could not be played. Try a WAV or MP3 file, and check your audio output.')

    def finish(self):
        self.key=None
        if self.player is not None:self.player.stop();self.player.setSource(QUrl())

    def stop(self):self.waiting=None;self.finish()
