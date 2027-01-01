"""Qt side of ready_records and stay_resident: the switch in Settings > Hardware, the background loading and the hold on Nexus's own memory.

The same look keeps the local AI loaded on its own GPU the whole time Nexus is open (owner request 2026-12-31, MemoryKeeper.keep_ai)."""
import sqlite3
import threading
import time

from PySide6.QtCore import QTimer

from . import ready_records
from .core import available_memory_bytes
from .intelligence import ai_own_gpu,preferences
from .model_diagnostics import held,keep_loaded,resident
from .settings_qt import Switch
from .desktop_tools import process_memory_bytes
from .stay_resident import Hold

LOW=2*1024**3          # free memory below which the records go again, also in the middle of play
LOOK=30                # seconds between two looks
AGAIN=120              # seconds before the AI is asked to load again when it still isn't
MB_PER_MILLION=3.7     # measured: 445 MB for the 121 million characters of the 4.10.3 records
OFF='Off. Records are read from the disk for every question, and Windows may move parts of Nexus out of memory.'
WAITING='The records are about to be loaded into memory. Until then they are read from the disk.'
LOADING='Loading the records into memory.'
SHORT='Not enough memory is free (4 GB before loading), so records are read from the disk.'
FAILED='The records could not be loaded into memory, so they are read from the disk. Trying again in a moment.'


def game_running(owner):
    """True, False, or None when Windows doesn't say. Telemetry answers for free; otherwise look at the process list."""
    if owner.live_state.snapshot()[2]:return True
    from .awareness import process_status
    return {'StarCitizen.exe observed':True,'not observed':False}.get(process_status())


class MemoryKeeper:
    def __init__(self,owner,form,settings):
        from .desktop import WrappedNote
        self.owner=owner;self.hold=Hold();self.worker=None;self.cancel=threading.Event();self.looked=None;self.woken=None;self.unloaded='';self.wake=False;self.note=WAITING if settings['ready_records'] else OFF
        self.enabled=Switch('Keep Nexus and my knowledge in memory');self.enabled.setChecked(settings['ready_records']);form.addRow(self.enabled)
        self.status=WrappedNote(self.note);form.addRow(self.status)
        self.enabled.toggled.connect(self.choose)
        self.timer=QTimer(owner);self.timer.setInterval(1000);self.timer.timeout.connect(self.tick)

    def start(self):self.timer.start()

    def choose(self,on):
        self.owner.remember_choice('ready_records',on);self.looked=None
        self.note=WAITING if on else OFF
        self.cancel.set()             # a load that still runs stops; the next look decides again
        self.tick()

    def tick(self):
        if self.owner.closing:return
        if self.status.text()!=self.note:self.status.setText(self.note)
        if self.worker is not None:
            if self.worker.is_alive():return
            self.worker=None
        if self.wake:self.wake=False;self.owner.warm_model()      # reads the settings, so it starts here on the window's thread
        now=time.monotonic()
        if self.looked is not None and now-self.looked<LOOK:return
        self.looked=now;self.cancel=threading.Event()
        self.worker=threading.Thread(target=self.look,args=(self.enabled.isChecked(),self.owner.model.text().strip(),now,self.cancel),daemon=True,name='ready-records');self.worker.start()

    def look(self,on,model,now,cancel):
        """On the background thread: touches no widget, only self.note and self.wake."""
        try:
            profile=preferences(self.owner.kb)
            self.keep_ai(model,profile,now)
            free=available_memory_bytes();held=ready_records._shelf is not None
            if cancel.is_set():return
            if on:self.hold.look(process_memory_bytes(),free)
            else:self.hold.release()
            if not on:
                ready_records.drop();note=OFF
            elif free is not None and free<(LOW if held else ready_records.NEEDED):ready_records.drop();note=SHORT
            elif ready_records.current(self.owner.kb):return
            else:
                if not held:self.note=LOADING
                count,size=ready_records.load(self.owner.kb,cancel)
                note=f'Ready: {count:,} records in memory, about {size/1e6*MB_PER_MILLION:,.0f} MB. Windows is asked to keep Nexus in memory.' if count else WAITING
        except (sqlite3.Error,OSError,MemoryError):ready_records.drop();note=FAILED
        if not cancel.is_set():self.note=note

    def keep_ai(self,model,profile,now):
        """The AI on its own GPU is never left unloaded while Nexus is open: renew its stay, and load it again when Ollama no longer has it,
        whatever let go of it. Not after the player unloaded it by hand, until it is used or loaded again."""
        if not model or not ai_own_gpu(profile) or profile.get('performance')=='offline' or profile.get('workload') in ('gameplay','desktop'):return
        if getattr(self.owner,'worker',None) is not None:return      # an answer or a model test is running; it may load and unload by itself
        try:
            if held(model):self.unloaded=''
            if model==self.unloaded or keep_loaded(model,profile):return
            if resident(model) and held(model):return                # no answer from Ollama raises, so a load is only asked for when it runs
            if self.woken is None or now-self.woken>=AGAIN:self.woken=now;self.wake=True      # warm_model loads it, or only renews it when it is there
        except (OSError,ValueError,TypeError,KeyError,RecursionError):pass      # Ollama is off or busy; the next look tries again

    def close(self):self.timer.stop();self.cancel.set();self.hold.release()
