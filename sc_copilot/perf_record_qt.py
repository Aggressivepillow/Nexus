"""Qt side of perf_record: the switch in Diagnostics, a reading every half minute on its own thread, and the file on the Desktop."""
import threading
import time
from pathlib import Path

from PySide6.QtCore import QStandardPaths,QTimer

from . import perf_record,voice_latency
from .intelligence import preferences
from .ready_records_qt import game_running
from .settings_qt import Switch

LABEL='Record how the PC performs while I play (saves a file to your Desktop)'
NOTE=('On by default: it starts with Nexus and saves a file only if Star Citizen ran, finished when you close Nexus. Every 30 seconds it notes processor, memory, both graphics cards, the game\'s frame rate, '
      'the AI model, your AI settings and how long voice answers took. No chat, speech, names or file paths. Nothing is sent anywhere.')
SAVE_EVERY=10        # samples, so about five minutes


class Recorder:
    def __init__(self,owner,data,*,on=False,every=perf_record.EVERY,desktop=None,meter=perf_record.Meter,hardware=perf_record.hardware):
        self.owner=owner;self.data=Path(data);self.desktop=desktop;self.meter_of=meter;self.hardware=hardware
        self.record=None;self.meter=None;self.path=None;self.thread=None;self.ready=[];self.seen=set();self.unsaved=0;self.waiting=False
        self.switch=Switch(LABEL);self.switch.setToolTip(NOTE);self.switch.setChecked(on);self.switch.toggled.connect(self.choose)
        self.timer=QTimer(owner);self.timer.setInterval(every*1000);self.timer.timeout.connect(self.tick)

    def settings(self):
        owner=self.owner;profile=preferences(owner.kb)
        out={'model':owner.model.text().strip()[:128],'performance':profile.get('performance','light'),'ai_on_its_own_card':profile.get('ai_gpu','dedicated')!='shared'}
        for key in ('context_cap','generation_cap','temperature_percent','cpu_threads','gpu_layers','adaptive','tools','semantic','workload'):
            if profile.get(key):out[key]=profile[key]
        out['natural_voice']=owner.kokoro_enabled.isChecked()
        out['knowledge_in_memory']=owner.memory_keeper.enabled.isChecked()
        return out

    def folder(self):
        desktop=self.desktop if self.desktop is not None else QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DesktopLocation)
        return Path(desktop) if desktop and Path(desktop).is_dir() else self.data/'reports'

    def choose(self,on):
        self.owner.remember_choice('performance_record',on)
        if on:self.start()
        else:self.stop()

    def start_saved(self):
        """At launch, when the switch was left on. Nobody clicked, so nothing is written until the game has been seen running."""
        if self.switch.isChecked() and not self.owner.closing:self.start(wait_for_game=True)

    def start(self,wait_for_game=False):
        if self.record is not None:return
        self.waiting=wait_for_game
        self.record=perf_record.Record(self.settings(),self.hardware());self.meter=self.meter_of();self.ready=[];self.unsaved=0
        self.seen={id(t) for t in voice_latency.HISTORY};self.path=self.folder()/perf_record.file_name()
        self.timer.start()
        if not wait_for_game:self.say('Recording performance. Switch it off when you are done playing and the file is saved.')

    def say(self,text):
        if not self.owner.closing:self.owner.diagnostics.appendPlainText(text)

    def tick(self):
        """Take in the reading that finished, then start the next one. The slow part never runs on the window's thread."""
        if self.record is None:return
        self.collect()
        if self.thread is not None and self.thread.is_alive():return
        values,fresh=self.owner.live_state.snapshot()[1:]
        game={}
        if fresh:
            for key,name in (('perf_fps','game_fps'),('perf_frame_ms','game_frame_ms'),('perf_gpu_ms','game_gpu_ms')):
                if values.get(key) is not None:game[name]=round(values[key],1)
        meter,ready,settings,owner=self.meter,self.ready,self.settings(),self.owner
        def work():
            try:sample={'game_running':game_running(owner),**meter.read()}
            except Exception as exc:sample={'reading_failed':type(exc).__name__}
            ready.append(({**game,**sample},settings))
        self.thread=threading.Thread(target=work,daemon=True,name='performance-record');self.thread.start()

    def collect(self):
        while self.ready:
            sample,settings=self.ready.pop(0);self.record.add(sample,settings);self.unsaved+=1
            if sample.get('game_running'):self.waiting=False
        for trace in list(voice_latency.HISTORY):
            if id(trace) not in self.seen:self.seen.add(id(trace));self.record.answer(trace.summary())
        if self.unsaved>=SAVE_EVERY:self.save()

    def save(self):
        if self.waiting:return False
        try:perf_record.write(self.path,self.record.render())
        except OSError as exc:
            self.say(f'The performance record could not be saved ({type(exc).__name__}).');return False
        self.unsaved=0;return True

    def stop(self,wait=3.0):
        if self.record is None:return None
        self.timer.stop()
        if self.thread is not None:self.thread.join(wait)
        self.collect();saved=self.save();path=self.path;self.record=None;self.thread=None
        if saved:self.say(f'Performance record saved as {path.name} in {"your Nexus reports folder" if path.parent==self.data/"reports" else "your Desktop folder"}. Attach it in the project thread.')
        return path if saved else None
