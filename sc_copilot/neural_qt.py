"""Qt adapter for optional, interruptible local neural speech."""
import tempfile
from pathlib import Path
from PySide6.QtCore import QObject, QProcess, QTimer, QUrl, Signal
from PySide6.QtMultimedia import QAudioOutput, QMediaDevices, QMediaPlayer
from .neural import invocation, validate_wav


def remove_temp(temp,tries=6):
    """Delete the generated speech folder. On Windows the media backend can hold the WAV for a moment after
    setSource(QUrl()), so let Qt release it (bounded, ~0.3 s), then retry once more later instead of leaking it."""
    import time
    from PySide6.QtCore import QCoreApplication
    for attempt in range(tries):
        try:temp.cleanup();return True
        except OSError:
            if attempt+1<tries:QCoreApplication.processEvents();time.sleep(0.05)
    QTimer.singleShot(2000,lambda:remove_temp(temp,1))
    return False


class NeuralPlayback(QObject):
    status = Signal(str)
    completed = Signal(bool)
    def __init__(self,parent=None):
        super().__init__(parent)
        self.process=QProcess(self); self.player=QMediaPlayer(self); self.audio=QAudioOutput(self)
        self.player.setAudioOutput(self.audio); self.timer=QTimer(self); self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.timeout)
        self.process.started.connect(self.send); self.process.finished.connect(self.finished)
        self.process.errorOccurred.connect(self.failed)
        self.process.readyReadStandardOutput.connect(self.process.readAllStandardOutput)
        self.process.readyReadStandardError.connect(self.process.readAllStandardError)
        self.player.mediaStatusChanged.connect(self.media_status); self.player.errorOccurred.connect(self.playback_error)
        self.temp=None; self.path=None; self.payload=b''; self.active=False
    def start(self, executable, model, text, volume, rate, device_id):
        self.stop()
        self.temp=tempfile.TemporaryDirectory(prefix='sc-copilot-voice-'); self.path=Path(self.temp.name)/'speech.wav'
        try:
            program,args,self.payload=invocation(executable,model,self.path,text)
            selected=next((d for d in QMediaDevices.audioOutputs() if bytes(d.id()).hex()==device_id),None) if device_id else QMediaDevices.defaultAudioOutput()
            if selected is None or selected.isNull(): raise ValueError('Selected audio output is unavailable; refresh devices.')
            self.audio.setDevice(selected); self.audio.setVolume(volume/100); self.player.setPlaybackRate(max(0.5,min(2.0,1+rate*0.05)))
            self.active=True; self.timer.start(90000); self.process.start(program,args)
            self.status.emit('Synthesizing speech locally…')
        except Exception:
            self.stop(); raise
    def send(self):
        self.process.write(self.payload); self.process.closeWriteChannel(); self.payload=b''
    def finished(self,code,status):
        if not self.active:return
        self.timer.stop()
        try:
            if code or status!=QProcess.ExitStatus.NormalExit:raise ValueError('Neural engine failed.')
            validate_wav(self.path); self.player.setSource(QUrl.fromLocalFile(str(self.path))); self.player.play(); self.status.emit('Playing local neural voice.')
        except Exception:
            self.stop(); self.status.emit('Neural speech failed; check engine, voice and WAV output.')
    def failed(self,*_):
        if self.active:self.stop(); self.status.emit('Neural engine could not start.')
    def timeout(self):
        self.stop(); self.status.emit('Neural synthesis timed out.')
    def media_status(self,status):
        if self.active and status==QMediaPlayer.MediaStatus.EndOfMedia:
            self.stop(success=True)
    def playback_error(self,*_):
        if self.active:self.stop(); self.status.emit('Neural audio playback failed.')
    def stop(self,success=False):
        was_active=self.active
        self.active=False; self.timer.stop(); self.payload=b''
        if self.process.state()!=QProcess.ProcessState.NotRunning:
            self.process.kill(); self.process.waitForFinished(1500)
        self.player.stop(); self.player.setSource(QUrl())
        if self.temp:remove_temp(self.temp)
        self.temp=None; self.path=None
        if was_active:self.completed.emit(success)
