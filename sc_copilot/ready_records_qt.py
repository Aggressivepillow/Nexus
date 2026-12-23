"""Qt side of ready_records: the switch in Settings > Hardware, looking for the running game, and the background loading.

The same look keeps the local AI loaded on its own GPU while the game runs (model_diagnostics.keep_loaded)."""
import sqlite3
import threading
import time

from PySide6.QtCore import QTimer

from . import ready_records
from .core import available_memory_bytes
from .intelligence import ai_own_gpu,preferences
from .model_diagnostics import held,keep_loaded
from .settings_qt import Switch

LOW=3*1024**3          # free memory below which the records go again, also in the middle of play
LOOK=30                # seconds between two looks for the game
MB_PER_MILLION=3.7     # measured: 445 MB for the 121 million characters of the 4.10.3 records
OFF='Off. Records are read from the disk for every question.'
WAITING='Waiting for Star Citizen. Until then records are read from the disk.'
LOADING='Star Citizen is running. Loading the records into memory.'
SHORT='Not enough memory is free (8 GB before loading), so records are read from the disk.'
FAILED='The records could not be loaded into memory, so they are read from the disk. Trying again in a moment.'


def game_running(owner):
    """True, False, or None when Windows doesn't say. Telemetry answers for free; otherwise look at the process list."""
    if owner.live_state.snapshot()[2]:return True
    from .awareness import process_status
    return {'StarCitizen.exe observed':True,'not observed':False}.get(process_status())


class MemoryKeeper:
    def __init__(self,owner,form,settings):
        from .desktop import WrappedNote
        self.owner=owner;self.watch=ready_records.Watch();self.worker=None;self.cancel=threading.Event();self.looked=None;self.met=self.wake=False;self.note=WAITING if settings['ready_records'] else OFF
        self.enabled=Switch('Keep my knowledge in memory while Star Citizen runs');self.enabled.setChecked(settings['ready_records']);form.addRow(self.enabled)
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
            playing=game_running(self.owner) if on or ai_own_gpu(profile) else False
            self.keep_ai(playing,model,profile)
            free=available_memory_bytes();held=ready_records._shelf is not None
            wanted=self.watch.wanted(playing,now) if on else False
            if wanted is None or cancel.is_set():return
            if not wanted:
                ready_records.drop();note=WAITING if on else OFF
            elif free is not None and free<(LOW if held else ready_records.NEEDED):ready_records.drop();note=SHORT
            elif ready_records.current(self.owner.kb):return
            else:
                if not held:self.note=LOADING
                count,size=ready_records.load(self.owner.kb,cancel)
                note=f'Ready: {count:,} records in memory, about {size/1e6*MB_PER_MILLION:,.0f} MB. They go when Star Citizen closes.' if count else WAITING
        except (sqlite3.Error,OSError,MemoryError):ready_records.drop();note=FAILED
        if not cancel.is_set():self.note=note

    def keep_ai(self,playing,model,profile):
        """Load the AI once when the game is first seen, if it isn't loaded any more, then keep it from unloading while the game runs."""
        if playing is not True:
            if playing is False:self.met=False
            return
        try:
            if keep_loaded(model,profile):pass
            elif not self.met and model and not held(model):self.wake=True      # warm_model checks the settings itself
            self.met=True
        except (OSError,ValueError,TypeError,KeyError,RecursionError):pass      # Ollama is off or busy; the next look tries again

    def close(self):self.timer.stop();self.cancel.set()
