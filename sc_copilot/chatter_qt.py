"""Qt side of the radio chatter: its card in Settings > Character, when it has to be quiet, and saying one line at a time.

Each line goes through Window.speak like any other, so the microphone is closed while it plays, "stop talking" ends it and a warning cuts
it off. Between lines the microphone listens again; when somebody starts to talk, the exchange is over.
"""
import time

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QPushButton

from . import chatter,combat_watch
from .sections_qt import heading
from .settings_qt import Switch
from .wheel_guard import PageComboBox,PageIntegerSpinBox

NOTE=('Made-up talk between other ships, the traffic controller and your crew, for atmosphere. None of it is real information and nobody is talking to you. '
      'It needs the Kokoro voices and game telemetry, and stays quiet in a fight, during warnings, while you land and while you or Nexus talk. '
      'Say "radio chatter off" at any time.')
SAMPLE=(('Marigold','am_puck','Quiet out here today.'),('Tin Whistle','af_bella','I like quiet.'),('Marigold','am_puck','Same here. Just wanted to tell somebody.'))
EFFECT='ship'          # always sounds like a radio, so it is never mistaken for a real call


class ChatterFeed:
    def __init__(self,owner,form,settings):
        from .desktop import WrappedNote
        self.owner=owner;self.exchanges=chatter.Exchanges();self.watch=combat_watch.Tracker()
        self.lines=[];self.speaking=False;self.next_at=0;self.sample=False;self.last=('',0.0);self.busy_at=self.due=None
        form.addRow(heading('Radio chatter'))
        self.enabled=Switch('Radio chatter: short exchanges between other ships and your crew');self.enabled.setChecked(settings['chatter']);form.addRow(self.enabled)
        self.often=PageComboBox()
        for key,label in chatter.OFTEN.items():self.often.addItem(label,key)
        self.often.setCurrentIndex(max(0,self.often.findData(settings['chatter_often'])));form.addRow('How often',self.often)
        self.level=PageIntegerSpinBox();self.level.setRange(10,100);self.level.setSuffix('%');self.level.setValue(settings['chatter_volume']);form.addRow('Loudness beside the voice of Nexus',self.level)
        self.hear=QPushButton('Hear an example');self.hear.clicked.connect(self.example);form.addRow(self.hear)
        self.status=WrappedNote('Starting.');form.addRow(self.status);form.addRow(WrappedNote(NOTE))
        self.enabled.toggled.connect(self.choose);self.often.activated.connect(lambda _:self.pace());self.level.valueChanged.connect(lambda v:owner.remember_choice('chatter_volume',v))
        self.timer=QTimer(owner);self.timer.setInterval(250);self.timer.timeout.connect(self.tick)

    def start(self):self.timer.start()

    # Choices ----------------------------------------------------------------------------------------------------
    def choose(self,on):
        self.owner.remember_choice('chatter',on);self.due=None
        if not on:self.cut()

    def pace(self):self.owner.remember_choice('chatter_often',self.often.currentData());self.due=None

    def command(self,text):
        """The reply to "radio chatter off" and the like, or None."""
        want=chatter.switch(text)
        if want is None:return None
        if want in ('on','off'):
            self.enabled.setChecked(want=='on');return 'Radio chatter is on.' if want=='on' else 'Radio chatter is off.'
        if want=='less' and self.often.currentIndex()==0:return 'That is the least I can do. Say "radio chatter off" for none at all.'
        self.often.setCurrentIndex(max(0,min(self.often.count()-1,self.often.currentIndex()+(1 if want=='more' else -1))))
        self.enabled.setChecked(True);self.pace()
        return 'All right, '+('more' if want=='more' else 'less')+' radio chatter.'

    # When to be quiet ---------------------------------------------------------------------------------------------
    def unavailable(self,fresh):
        """What is missing for any chatter at all, in words for the settings page, or ''."""
        owner=self.owner
        if not self.enabled.isChecked():return 'Off.'
        if not owner.speak_alerts.isChecked() or owner.volume.value()==0:return 'Quiet: spoken alerts are off.'
        if not self.voices():return 'Quiet: it needs the Kokoro voices (Settings > Voice).'
        return '' if fresh else 'Quiet: waiting for game telemetry, which shows when there is a fight.'

    def voices(self):
        from .kokoro_setup import installed,target
        from . import desktop
        owner=self.owner
        return owner.kokoro_enabled.isChecked() and not getattr(owner,'kokoro_broken',False) and installed(target(desktop.DATA))

    def danger(self,values,now):
        """A fight, a warning or a landing: stop at once."""
        owner=self.owner;self.watch.update(values,now);self.watch.drain(now)
        from .anticipation import under_fire
        from .situations import GEAR
        desk=owner.crew.desk
        return bool(self.watch.current is not None or under_fire(values) or owner.live_state.life is not None or owner.combat_speaker.waiting
                    or any(key.startswith('warning_') and combat_watch.major(value) for key,value in values.items())
                    or values.get('landed') is False and values.get('landing_gear') in (GEAR+'DEPLOYED',GEAR+'DEPLOYING')
                    or owner.reactions.urgent() or any(at is not None and 0<=now-at<180 for at in (desk.asked and desk.asked[1],desk.ready,desk.place and desk.place[1])))

    def occupied(self):
        """The player or Nexus is busy with each other."""
        owner=self.owner
        return bool(owner.capturing() or owner.voice_worker is not None or owner.worker is not None or owner.action_worker is not None or owner.action_gate.pending is not None
                    or owner.dialogue_queue or owner.listening_hold or owner.wake_trial is not None or owner.followup_pending or owner.background_capture
                    or owner.question.text().strip() or owner.session_memory.expects() or owner.reactions.waiting() or owner.event_sounds.active)

    # Speaking -----------------------------------------------------------------------------------------------------
    def tick(self):
        owner=self.owner
        if owner.closing:return
        now=time.monotonic();_,values,fresh=owner.live_state.snapshot();values=values if fresh else {}
        danger=self.danger(values,now)
        if self.lines or self.speaking:
            if danger or not self.sample and (self.unavailable(fresh) or not self.speaking and self.occupied()):self.cut();return
            if self.speaking:
                if owner.talking():return
                self.speaking=False;self.next_at=now+chatter.GAP;self.last=(self.last[0],now)
                if not self.lines:self.finished(now)
                return
            if owner.talking() or owner.capturing():self.cut();return
            if now>=self.next_at:self.say(now)
            return
        why=self.unavailable(fresh)
        if self.status.text()!=(why or 'On.'):self.status.setText(why or 'On.')
        if self.due is None or why:self.due=now+self.exchanges.wait(self.often.currentData())
        if why or danger or owner.talking() or self.occupied() or self.busy_at is None:self.busy_at=now;return
        if now<self.due or now-self.busy_at<chatter.CALM:return
        self.due=now+self.exchanges.wait(self.often.currentData())
        self.lines=self.exchanges.next(owner.crew.crew(),owner.kokoro_voice.currentData(),port=values.get('landed') is True or values.get('armistice_zone') is True,avoid=(owner.callsign.text(),))
        if self.lines:self.sample=False;self.say(now,first=True)

    def say(self,now,first=False):
        (name,voice,text),*rest=self.lines;sample=self.sample
        self.owner.speak(text,sequence=not first,voice=voice,who=name,radio=(EFFECT,self.level.value()))     # clears an unfinished exchange when it is the first line
        if not self.owner.talking():self.cut();return      # the voice or the microphone was not free
        self.lines=rest;self.speaking=True;self.sample=sample;self.last=(text,now)

    def finished(self,now):self.sample=False;self.busy_at=now

    def example(self):
        """Hear it now. Asked for, so it does not wait for the game."""
        owner=self.owner
        if not self.voices():self.status.setText('The example needs the Kokoro voices. Download them in Settings > Voice.');return
        if owner.talking() or owner.capturing() or owner.voice_worker is not None:return
        self.lines=[line for line in SAMPLE];self.sample=True;self.say(time.monotonic(),first=True)

    def forget(self):
        """Something else took the voice, or the player asked for silence: the rest is not said."""
        if self.lines or self.speaking:self.finished(time.monotonic())
        self.lines=[];self.speaking=False

    def cut(self):
        """Stop what is being said now."""
        if self.speaking and self.owner.talking():self.owner.stop_speech()
        self.forget()

    def heard(self,text):
        """The microphone picked up the end of a line from the speakers."""
        line,at=self.last
        return bool(line) and time.monotonic()-at<=chatter.ECHO and chatter.echo(text,line)
