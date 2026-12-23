"""Qt side of sound_recovery: tries a lost microphone or speaker again and follows devices that are plugged in or out."""
import time

from PySide6.QtCore import QTimer

from .sound_recovery import Flow,Retry

SETTLE_MS=1500      # Windows reports one headset as several changes in a row


class SoundRecovery:
    def __init__(self,owner):
        self.owner=owner;self.mic=Retry();self.voice=Retry();self.flow=Flow();self.changed=False;self.devices=None
        self.missing=''      # name of the chosen microphone while it is not connected and the Windows default stands in
        self.speaker=''      # the same for the chosen speaker, when it was not there as Nexus started
        self.timer=QTimer(owner);self.timer.setInterval(1000);self.timer.timeout.connect(self.tick)
        self.settle=QTimer(owner);self.settle.setSingleShot(True);self.settle.setInterval(SETTLE_MS);self.settle.timeout.connect(self.look)

    def start(self):
        """Once the window is up: hear from Windows when a sound device comes or goes. No polling."""
        if self.owner.closing or self.devices is not None:return
        from PySide6.QtMultimedia import QMediaDevices
        self.devices=QMediaDevices(self.owner)
        for signal in (self.devices.audioInputsChanged,self.devices.audioOutputsChanged):signal.connect(self.settle.start)

    def close(self):self.timer.stop();self.settle.stop()

    def look(self):
        if self.owner.closing:return
        self.changed=True;now=time.monotonic();self.mic.soon(now);self.voice.soon(now);self.timer.start();self.tick()

    def mic_failed(self):self.mic.failed(time.monotonic());self.timer.start()
    def voice_failed(self):self.voice.failed(time.monotonic());self.timer.start()

    def silent(self,endpointer):
        """The open microphone delivers nothing any more."""
        lost=self.flow.lost(endpointer,time.monotonic())
        if not lost and endpointer.frames and not self.mic.waiting:self.mic.works()
        return lost

    def tick(self):
        owner=self.owner;now=time.monotonic()
        if owner.closing:self.close();return
        if not (self.changed or self.mic.waiting or self.voice.waiting):self.timer.stop();return
        if not (self.changed or self.mic.ready(now) or self.voice.ready(now)):return
        try:
            if not owner.rescan_sound():return      # someone is talking: try again in a second
            self.changed=False;self.find_microphone();self.find_speaker()
        except Exception as exc:owner.voice_status.setText('Sound devices could not be read: '+type(exc).__name__)
        self.changed=False
        if self.mic.waiting:self.mic.tried()
        if self.voice.waiting:self.voice.tried();owner.kokoro_broken=False

    def find_microphone(self):
        """The device numbers have moved. Keep the same microphone by name; use the Windows default while it is gone."""
        from .voice import devices
        owner=self.owner;box=owner.mic;label=box.currentText() if box.currentData() is not None else ''
        before=box.currentText();wanted=owner.everyday.name(label) if label else self.missing
        found=devices();box.blockSignals(True)
        try:
            box.clear();box.addItem('System default',None)
            for number,name in found:box.addItem(f'{number}: {name}',number)
            at=next((i for i in range(1,box.count()) if wanted and owner.everyday.name(box.itemText(i))==wanted),0);box.setCurrentIndex(at)
        finally:box.blockSignals(False)
        if box.currentText()!=before:owner.noise_reference=None;owner.noise_device=None      # measured with another device or number
        if at and self.missing:owner.voice_status.setText('Microphone connected again: '+wanted)
        elif wanted and not at and not self.missing:owner.voice_status.setText(f'Microphone not found: {wanted}. Using the Windows default until it is back.')
        self.missing=wanted if wanted and not at else ''

    def find_speaker(self):
        """Pick the remembered speaker once it is there. One lost later stays chosen: it is looked up by name for each reply."""
        if not self.speaker:return
        owner=self.owner;wanted=self.speaker;owner.refresh_outputs();box=owner.audio_output
        at=next((i for i in range(1,box.count()) if box.itemText(i)==wanted),0)
        if at:box.setCurrentIndex(at);self.speaker='';owner.voice_status.setText('Speaker connected again: '+wanted)

    def chosen(self):
        """The player picked a microphone by hand, so the lost one is no longer waited for."""
        self.missing='';self.mic.works()
