"""Qt side of the reactions: the switch, the half-second timer and the model's remark.

Logic is in reactions.py. This class only moves things between it, the telemetry and the voice.
"""
import time
from collections import deque
from copy import copy

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QCheckBox

from . import reactions


class ReactionFeed:
    def __init__(self,owner,layout,settings):
        self.owner=owner;self.reactor=reactions.Reactor();self.names={};self.recent=deque(maxlen=6)
        self.pending=None;self.worker=None;self.remark=''
        self.enabled=QCheckBox('Reactions: Nexus comments on zones, CrimeStat, money, arrivals, ships, food and water');self.enabled.setChecked(settings['reactions'])
        self.enabled.toggled.connect(self.choose);layout.addWidget(self.enabled)
        self.timer=QTimer(owner);self.timer.setInterval(500);self.timer.timeout.connect(self.tick)

    def start(self):
        self.timer.start()

    def choose(self,on):
        self.reactor=reactions.Reactor();self.pending=None
        self.owner.remember_choice('reactions',on)

    def ship(self,class_name):
        """A ship's name for speech, looked up once per class."""
        if not isinstance(class_name,str) or not class_name:return ''
        if class_name not in self.names:
            import sqlite3
            from .ship_catalog import by_class
            def known(base):
                try:row=by_class(self.owner.kb,base)
                except (sqlite3.Error,OSError):return None
                return row.get('name') if row else None
            if len(self.names)>200:self.names.clear()
            self.names[class_name]=reactions.ship_name(class_name,known)
        return self.names[class_name]

    # Speaking ---------------------------------------------------------------------------------------------------
    def tick(self):
        owner=self.owner
        if owner.closing:return
        if not self.enabled.isChecked():return
        now=time.monotonic();_,values,fresh=owner.live_state.snapshot();values=values if fresh else {}
        if values:self.reactor.update(values,now,ship=self.ship(values.get('ship_class')),law=not owner.travel_alerts.isChecked())
        from .anticipation import under_fire
        fighting=under_fire(values) or owner.live_state.life is not None
        if self.pending is not None and self.pending[0].level!=reactions.URGENT and any(r.level==reactions.URGENT for r in self.reactor.waiting):
            self.pending=None;self.remark=''      # something urgent came up; the other one keeps its place in the queue
        if self.pending is not None:self.finish(now,fighting);return
        reaction=self.reactor.next(now,fighting=fighting)
        if reaction is None or self.quiet():return
        self.pending=(reaction,now+(reactions.REMARK_WAIT if self.ask(reaction) else 0));self.finish(now,fighting)

    def quiet(self):
        """Someone is talking or an answer is on its way, so this can wait."""
        owner=self.owner
        return owner.talking() or owner.capturing() or owner.voice_worker is not None or owner.worker is not None or owner.action_gate.pending is not None

    def ask(self,reaction):
        """Let the local model write the remark, only when it is already loaded. True when it was asked."""
        owner=self.owner;self.remark=''
        if reaction.kind not in reactions.REMARKABLE or self.worker is not None or not owner.speak_alerts.isChecked():return False
        from .core import Ollama
        from .intelligence import preferences
        from .desktop import Worker
        try:
            profile=preferences(owner.kb);provider=Ollama(owner.model.text().strip(),profile.get('performance','light')).configured(profile)
            if not provider.performance[0] or not provider.is_warm():return False
        except (OSError,ValueError,KeyError):return False
        provider=copy(provider);provider.performance=(provider.performance[0],reactions.REMARK_TOKENS,provider.performance[2]);provider.temperature=0.8
        messages=reactions.remark_prompt(reaction,owner.voice_lines().prompt_rule(),self.recent)
        worker=Worker(lambda:provider.chat(messages));self.worker=worker
        def answered(text):
            if self.pending is not None and self.pending[0] is reaction:
                self.remark=reactions.checked(text,reaction,owner.callsign.text());self.pending=(reaction,0)
        def ended():
            if self.worker is worker:self.worker=None
            worker.deleteLater()
        worker.done.connect(answered);worker.finished.connect(ended);worker.start()
        return True

    def finish(self,now,fighting):
        reaction,wait=self.pending
        if now-reaction.created>reactions.KEEP[reaction.level] or fighting and reaction.level!=reactions.URGENT:
            self.pending=None;self.remark='';return      # it stays in the queue, which drops it or brings it back
        if now<wait or self.quiet():return
        owner=self.owner;aloud=owner.speak_alerts.isChecked();urgent=reaction.level==reactions.URGENT
        if aloud and not owner.can_speak_notice(urgent=urgent):return
        remark='' if urgent else self.remark or (reaction.remark if owner.voice_lines().flavoured else '')
        if self.remark:self.recent.append(self.remark)
        text=reaction.fact+(' '+remark if remark else '')
        self.pending=None;self.remark='';self.reactor.done(reaction,now)
        owner.output.appendPlainText('Nexus: '+text)
        if aloud:owner.speak(text,**({'mood':'alert'} if urgent else {}))
