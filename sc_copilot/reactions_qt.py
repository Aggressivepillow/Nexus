"""Qt side of the reactions: the two switches, the half-second timer, the log reader and the model's remark.

Logic is in reactions.py and game_log.py. This class only moves things between them, the telemetry and the voice.
"""
import time
from collections import deque
from copy import copy

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QLabel

from . import game_log,reactions,ship_remarks
from .body_ask import latest
from .settings_qt import Switch

LOOK_AGAIN=60      # seconds between searches for the installed game while it is not found
NOTE=('CIG has not approved reading this log. Its license agreement bars unauthorized software that "collects information from or through the Game", '
      'so any penalty would land on your account. Switch it off to stop reading it.')
STATUS={'reading':'Reading the game log live.','missing':'Waiting for Star Citizen to write its log.',
        'unreadable':'The game log can not be read right now. Trying again.','waiting':'Starting to read the game log.'}


class ReactionFeed:
    def __init__(self,owner,layout,data_dir,settings):
        self.hurts=[]      # injuries the log reported this run (body_ask), never saved
        self.owner=owner;self.data=data_dir
        self.reactor=reactions.Reactor();self.reader=None;self.looked=None
        self.names={};self.boarding=ship_remarks.Boarding();self.kills=0;self.recent=deque(maxlen=6)
        self.pending=None;self.worker=None;self.remark=''
        self.enabled=Switch('Reactions: Nexus comments on contracts, zones, injuries, money, arrivals and ships');self.enabled.setChecked(settings['reactions'])
        self.log=Switch('Read the game log live (read only): contracts, injuries, hangar calls and destroyed ships');self.log.setChecked(settings['game_log'])
        self.ships=Switch('Ship remarks: a short word about a ship you board, from the saved records, never in a fight');self.ships.setChecked(settings['ship_remarks'])
        self.note=QLabel(NOTE);self.note.setWordWrap(True)
        self.status=QLabel('');self.status.setWordWrap(True)
        self.enabled.toggled.connect(lambda on:self.choose('reactions',on));self.log.toggled.connect(lambda on:self.choose('game_log',on))
        self.ships.toggled.connect(lambda on:self.choose('ship_remarks',on))
        for widget in (self.enabled,self.ships,self.log,self.note,self.status):layout.addWidget(widget)
        self.timer=QTimer(owner);self.timer.setInterval(500);self.timer.timeout.connect(self.tick)
        self.show_status()

    def start(self):
        self.timer.start()

    def choose(self,key,on):
        if key=='game_log' and not on:self.reader=None;self.looked=None
        if key=='ship_remarks':self.boarding.waiting=None
        if key=='reactions':self.reactor=reactions.Reactor();self.pending=None
        self.owner.remember_choice(key,on);self.show_status()

    def show_status(self):
        text='Not reading the game log.' if not self.log.isChecked() else STATUS[self.reader.status] if self.reader is not None else \
            'Star Citizen was not found. Choose its LIVE folder above to read its log.' if self.looked is not None else STATUS['waiting']
        if text!=self.status.text():self.status.setText(text)

    # Reading ----------------------------------------------------------------------------------------------------
    def reading(self):
        """Whether the game log, the only place injuries are told, is being read."""
        return self.reader is not None and self.reader.status=='reading'

    def events(self,now):
        if not self.log.isChecked():return []
        if self.looked is None or now-self.looked>=LOOK_AGAIN:     # again later too: the player may move from LIVE to PTU
            self.looked=now
            try:path=game_log.locate(self.data)
            except (OSError,ValueError):path=None
            if path is not None and (self.reader is None or path!=getattr(self.reader,'path',path)):self.reader=game_log.Reader(path)
        found=self.reader.poll() if self.reader is not None else []
        self.show_status()
        return found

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
            self.names[class_name]=game_log.ship_name(class_name,known)
        return self.names[class_name]

    def record(self,name='',class_name=''):
        """The saved record of a ship, by the name on the visor or by the telemetry's class."""
        import sqlite3
        from .ship_catalog import by_class
        try:return by_class(self.owner.kb,class_name) if class_name else ship_remarks.find(self.owner.kb,name)
        except (sqlite3.Error,OSError):return None

    def board(self,found,values,now):
        """Which ship was just boarded: the game log's channel message, or the pilot seat in the telemetry."""
        if not self.ships.isChecked():return
        warm=self.owner.voice_lines().flavoured
        for event in found:
            if event.kind in ship_remarks.TROUBLE:self.boarding.trouble(now)
            elif event.kind=='boarded':self.boarding.board(self.record(name=event.name),now,warm)
            elif event.kind=='ship-left':self.boarding.left(event.name)
        class_name=values.get('ship_class') if values.get('actor_crew_role')=='ACTOR_CREW_ROLE_PILOT' else None
        if class_name!=self.boarding.seat:
            self.boarding.seat=class_name
            if class_name:self.boarding.board(self.record(class_name=class_name),now,warm)

    def fighting(self,values,now):
        from .anticipation import under_fire
        owner=self.owner;speaker=owner.combat_speaker;tracker=owner.live_state.combat_tracker
        return (under_fire(values) or owner.live_state.life is not None or bool(speaker.waiting)
                or speaker.last is not None and 0<=now-speaker.last<ship_remarks.CALM
                or owner.coach.tracker.current is not None or tracker is not None and tracker.current is not None)

    def say_ship(self,values,now):
        """Say the remark that is due, when nothing else wants to be heard."""
        owner=self.owner
        text=self.boarding.due(now,fighting=self.fighting(values,now))
        if not text or self.pending is not None or self.urgent() or self.quiet():return
        aloud=owner.speak_alerts.isChecked()
        if aloud and not owner.can_speak_notice():return
        self.boarding.done()
        owner.output.appendPlainText('Nexus: '+text)
        if aloud:owner.speak(text)

    def keep_blueprint(self,event):
        from . import blueprints_owned
        from .intelligence import preferences
        if self.owner.private_conversation.isChecked() or preferences(self.owner.kb).get('private')=='on':return
        try:blueprints_owned.add(event.name,blueprints_owned.path(self.data))
        except (OSError,ValueError):pass      # held by another program: the player can still say it

    def keep_missions(self,events):
        from . import missions_log
        from .intelligence import preferences
        if not any(e.kind in missions_log.KINDS for e in events):return
        if self.owner.private_conversation.isChecked() or preferences(self.owner.kb).get('private')=='on':return
        try:missions_log.follow(events,missions_log.path(self.data))
        except (OSError,ValueError):pass      # held by another program: the next log line tries again

    def keep_hauls(self,events):
        from . import hauling
        from .intelligence import preferences
        if not any(e.kind in hauling.KINDS for e in events):return
        if self.owner.private_conversation.isChecked() or preferences(self.owner.kb).get('private')=='on':return
        try:hauling.follow(events,hauling.path(self.data))
        except (OSError,ValueError):pass      # held by another program: the next log line tries again

    def kill(self,event,now):
        from .combat_watch import URGENT
        owner=self.owner;self.kills+=1;line=reactions.kill_line(self.ship(event.name),self.kills)
        owner.output.appendPlainText('Combat: '+line)
        if owner.awards.reader is None:owner.awards.record([game_log.kill_mark(event)])   # the older kill tracker counts on its own
        if owner.combat_alerts.isChecked():
            owner.combat_speaker.add(((URGENT,line),),time.monotonic())   # not `now`: the kill sound may have taken seconds to start
            if not owner.terrain_timer.isActive():owner.combat_tick()

    # Speaking ---------------------------------------------------------------------------------------------------
    def tick(self):
        owner=self.owner
        if owner.closing:return
        now=time.monotonic();found=self.events(now)
        _,values,fresh=owner.live_state.snapshot();values=values if fresh else {}
        reacting=self.enabled.isChecked()
        owner.anticipator.log_live=reacting and self.reader is not None and self.reader.status=='reading' and self.reader.player is not None
        alive=owner.live_state.life is None
        if owner.live_state.life=='dead':self.hurts.clear()      # a new body after respawning
        for e in found:
            if e.kind=='injury':self.hurts.append((e.name,e.extra,e.amount,now))
            elif e.kind=='healed':self.hurts=[h for h in self.hurts if h[0] not in e.name.split(',')]
        del self.hurts[:-12]
        owner.live_state.injuries=tuple((part,severity,tier) for part,severity,tier,_ in latest(self.hurts))   # the body display
        owner.crew.desk.update(values);owner.money.update(values,now)
        for event in found:
            owner.black_box.event(event,now)
            owner.money.event(event,now)
            owner.crew.desk.event(event,now)
            if event.kind=='blueprint':self.keep_blueprint(event)
            if event.kind=='kill':self.kill(event,now)
            elif reacting:self.reactor.event(event,now,ship=self.ship(event.name) if event.kind=='ship-lost' else '',tracked=bool(values.get('contract_title')),alive=alive)
        self.keep_hauls(found)
        self.keep_missions(found)
        owner.event_sounds.update(found,values,now,self.ship)
        self.board(found,values,now)
        if not reacting:self.say_ship(values,now);return
        if values:self.reactor.update(values,now,ship=self.ship(values.get('ship_class')),law=not owner.travel_alerts.isChecked())
        if self.ships.isChecked() and self.boarding.covered:   # the remark says welcome aboard itself
            self.reactor.waiting=[r for r in self.reactor.waiting if r.kind!='aboard']
        from .anticipation import under_fire
        fighting=under_fire(values) or not alive
        if self.pending is not None and self.pending[0].level!=reactions.URGENT and any(r.level==reactions.URGENT for r in self.reactor.waiting):
            self.pending=None;self.remark=''      # something urgent came up; the other one keeps its place in the queue
        if self.pending is not None:self.finish(now,fighting);return
        reaction=self.reactor.next(now,fighting=fighting)
        if reaction is None:self.say_ship(values,now);return
        if self.quiet():return
        self.pending=(reaction,now+(reactions.REMARK_WAIT if self.ask(reaction) else 0));self.finish(now,fighting)

    def waiting(self):
        """There is a comment to make as soon as nobody talks."""
        return self.enabled.isChecked() and (self.pending is not None or bool(self.reactor.waiting))

    def urgent(self):
        return self.waiting() and any(r.level==reactions.URGENT for r in self.reactor.waiting)

    def quiet(self):
        """Someone is talking or an answer is on its way, so this can wait."""
        owner=self.owner
        return owner.talking() or owner.held is not None or owner.capturing() or owner.voice_worker is not None or owner.worker is not None or owner.action_gate.pending is not None

    def ask(self,reaction):
        """Let the local model write the remark, only when it is already loaded. True when it was asked."""
        owner=self.owner;self.remark=''
        if reaction.kind not in reactions.REMARKABLE or self.worker is not None or not owner.speak_alerts.isChecked():return False
        from .core import DEDICATED_KEEP_ALIVE,Ollama
        from .intelligence import ai_own_gpu,preferences
        from .desktop import Worker
        try:
            profile=preferences(owner.kb);provider=Ollama(owner.model.text().strip(),profile.get('performance','light')).configured(profile)
            if not provider.performance[0] or not provider.is_warm():return False
        except (OSError,ValueError,KeyError):return False
        provider=copy(provider);provider.performance=(provider.performance[0],reactions.REMARK_TOKENS,DEDICATED_KEEP_ALIVE if ai_own_gpu(profile) else provider.performance[2]);provider.temperature=0.8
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
        _,values,fresh=owner.live_state.snapshot();control=owner.crew.news(reaction,values if fresh else {})   # hangar calls are the controller's
        text=control or text
        owner.output.appendPlainText(('Control: ' if control else 'Nexus: ')+text)
        if aloud:(owner.crew.speak if control else owner.speak)(text,**({'mood':'alert'} if urgent else {}))
