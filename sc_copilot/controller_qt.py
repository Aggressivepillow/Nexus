"""Qt side of the crew: who is called, who answers in which voice, and the traffic controller's switch, voice and hails.

Logic is in crew_members.py (the members the player makes) and controller.py (the traffic controller). A member only changes who says
an answer: their words go through the window's own handlers, so the action gate and its confirmations are the same for everyone. A hail goes out only through Window.send_or_ask, the same gate and limits as every other request, and
only because the player just asked for it.
"""
import sqlite3
import time
from contextlib import contextmanager
from dataclasses import replace

from PySide6.QtWidgets import QPushButton

from . import controller,crew_members,crew_skills
from .kokoro_voice import VOICES
from .settings_qt import Switch

SAMPLE='Control here, Marlow speaking. Hold clear of the doors until your hangar is called, then follow the marker and bring it in slow.'


class Controller:
    def __init__(self,owner,form,combo,settings):
        self.owner=owner;self.desk=controller.Desk();self.calling=None;self.last=None;self.speaking=self.asked=None;self.turn=0;self.lines={};self.phrasing={}
        self.enabled=Switch('Traffic controller: answers "Control", "Tower" or "ATC" and handles landing calls');self.enabled.setChecked(settings['controller'])
        self.voices=combo
        for key,label in VOICES.items():combo.addItem(label,key)
        combo.setCurrentIndex(max(0,combo.findData(settings['controller_voice'])))
        self.hear=QPushButton('Hear the controller');self.hear.clicked.connect(lambda:self.speak(SAMPLE))
        self.enabled.toggled.connect(lambda on:owner.remember_choice('controller',on));combo.activated.connect(lambda _:owner.remember_choice('controller_voice',combo.currentData()))
        form.addRow(self.enabled);form.addRow("Controller's voice (Kokoro)",combo);form.addRow(self.hear)
        self.reload()

    # The crew -----------------------------------------------------------------------------------------------------
    def reload(self):
        """Read the crew again, after a change in the editor or a memory reset."""
        from .intelligence import ship_names
        kb=self.owner.kb
        try:saved=crew_members.load(kb)
        except sqlite3.Error:saved=[]
        self.changed=next((m for m in saved if m.control),None);self.members=[]
        for m in saved:
            if m.control:continue
            try:loose=not ship_names(kb,m.name,{})
            except (sqlite3.Error,ValueError):loose=False
            self.members.append(replace(m,loose=loose))
        self.last=None;self.lines={};self.phrasing={}

    def marlow(self):
        """The traffic controller, with the name and story the player gave them. The switch and voice are the two saved settings."""
        voice=self.voices.currentData() or controller.VOICE
        return replace(self.changed,voice=voice,enabled=self.enabled.isChecked()) if self.changed else crew_members.marlow(voice,self.enabled.isChecked())

    def crew(self):return [self.marlow(),*self.members]

    def voice_for(self,who):return crew_members.spare_voice(who,self.crew(),self.owner.kokoro_voice.currentData())

    def voice(self):
        """Never the ship computer's own voice, or the two could not be told apart."""
        return self.voice_for(self.marlow())

    # Who is meant -------------------------------------------------------------------------------------------------
    def parse(self,text,who=None):
        """A call for the traffic controller. who: the member already called; then only landing business counts."""
        name=self.marlow().name
        if name!=controller.CHARACTER['name']:
            from .own_character import called
            text=called(text,name,'Marlow, ')
        call=controller.parse(text,self.desk.recent(time.monotonic()) and self.recent() in (None,controller))
        if call is None or who is not None and call.kind not in ('land','leave','hail','cleared','which','queue'):return None
        return call if self.enabled.isChecked() or call.kind in ('on','off') else None

    def recent(self):
        """Who of the crew spoke a moment ago: a Member, controller for the traffic controller, or None."""
        if self.last is None or not 0<=time.monotonic()-self.last[1]<=crew_members.RECENT:return None
        return controller if self.last[0].control else self.last[0]

    def called(self,text):
        """(the words for them, the Member the player called) or (text, None)."""
        rest,who=crew_members.address(text,self.members)
        if who is not None:return rest,who
        call=self.parse(text)
        return (call.rest,self.marlow()) if call is not None and call.kind=='talk' else (text,None)

    def address(self,text):
        """(what was said, who answers): "Tower, how do I land?" -> ("how do I land?", Marlow). None is the ship computer.
        A short follow-up stays with the member who just spoke."""
        rest,who=self.called(text)
        if who is None and self.parse(text) is None:
            recent=self.recent()
            if recent not in (None,controller) and (crew_members.still(text) or crew_members.small_talk(recent,text) in ('thanks','again')):return text,recent
        return rest,who

    def for_filter(self,text):
        """The words as the open microphone's question filter should judge them. A member called by name counts like Nexus called by name."""
        rest,who=self.called(text)
        return 'Nexus, '+rest if who is not None and not who.control and rest else rest

    def named(self,who,text):
        """Words to run again for the same member."""
        return text if who is None or who.control and not who.off else f'{who.name}, {text}'

    def wants(self,text,warnings=(),origin='wake'):
        """An open microphone heard this: is it one of the crew's own phrases? Badly heard words never send or change
        anything, and a hail needs more than a follow-up."""
        rest,who=self.address(text)
        if who is not None and not who.control:
            if crew_members.small_talk(who,rest):return True
            text=rest
        elif crew_members.roster_asked(text):return True
        if not warnings and not (who is not None and who.control) and self.owner.phrases.wants(text):return True
        call=self.parse(text,who)
        return call is not None and call.kind!='talk' and (call.kind in controller.READ_ONLY or not warnings and origin=='wake')

    # Answering ----------------------------------------------------------------------------------------------------
    def listening(self):
        reader=self.owner.reactions.reader
        return reader is not None and reader.status=='reading'

    def handle(self,text,origin,who=None):
        """(reply, who says it) for one of the crew's own phrases, else None. who: the member who was called, with their name taken off text."""
        owner=self.owner;now=time.monotonic()
        if who is not None and who.control:return None
        if who is not None:
            kind=crew_members.small_talk(who,text)
            if kind:
                owner.anticipator.activity(now);self.turn+=1
                return crew_members.small_answer(who,kind,self.turn,self.lines.get(who.id,''),owner.callsign.text().strip()),who
        elif crew_members.roster_asked(text):return crew_members.roster(self.crew()),None
        reply=owner.phrases.command(text,origin=='voice')      # the player's own phrases: a line to say back, teaching, listing, forgetting
        if reply is not None:owner.anticipator.activity(now);return reply,who
        call=self.parse(text,who)
        if call is None or call.kind=='talk':return None
        marlow=self.marlow();owner.anticipator.activity(now);owner.session_memory.take()   # an older open question lapses
        if call.kind in ('on','off'):
            self.enabled.setChecked(call.kind=='on')
            return (marlow.name+' is on the comms. Say "Control" and ask.' if call.kind=='on' else 'The traffic controller is off. I\'ll handle it from here.'),None
        if call.kind in controller.READ_ONLY:return self.desk.answer(call,now,name=owner.callsign.text().strip(),listening=self.listening(),me=marlow.name),None if call.computer else marlow
        reply,theirs=self.hail(call,origin);return reply,marlow if theirs else None

    def hail(self,call,origin):
        """Call the station through the game's own action. The ship computer explains when that can't be done."""
        from .game_actions import allowed_actions,normalized
        owner=self.owner;kind=call.kind
        if kind=='hail':kind='leave' if self.desk.landed else 'land'
        if not owner.action_catalog:return 'I can\'t reach the station yet. Connect game telemetry with Game Telemetry Actions on, then ask again. Nothing was sent.',False
        allowed=allowed_actions(owner.action_catalog);bound=owner.action_bindings.get(normalized(call.rest))
        action=next((a for a in allowed if a.name==bound),None) or controller.hail_action(allowed,kind)
        if action is None:return 'The ship gives me no way to call the station. Hail Landing Services from your comms screen or mobiGlas. Nothing was sent.',False
        try:proposal=owner.action_gate.propose(action,origin=origin)
        except (PermissionError,ValueError) as exc:return str(exc),False
        from .game_actions import needs_confirmation
        if needs_confirmation(proposal.action,owner.action_confirm.currentData(),proposal.origin):
            self.calling=(kind,proposal.action);return proposal.describe(),False
        failed=owner.send_pending_action(switch=False)
        if failed:return failed,False
        self.calling=(kind,proposal.action)
        return self.desk.sending(kind,owner.callsign.text().strip()),True

    def result(self,text):
        """The game's answer to an action. Only an accepted hail counts as a request; a failed one is said out loud."""
        if self.calling is None:return
        kind,action=self.calling;head=f'Game action {action}: '
        if not text.startswith(head):return      # another action
        self.calling=None;reason=text[len(head):]
        if reason=='Sent to the game.':self.desk.sent(kind,time.monotonic());return
        owner=self.owner
        line=f'The {"departure" if kind=="leave" else "landing"} call did not go through. {reason}'
        owner.output.appendPlainText(line)
        if owner.speak_alerts.isChecked() and not owner.capturing() and owner.voice_worker is None:owner.speak(line)

    def finish(self,who,text):
        """A model answer in a member's name, without any clearance it made up."""
        if not controller.checked(text)==text.strip():return controller.checked(text,self.desk.status(time.monotonic(),listening=self.listening()))
        return text

    def news(self,reaction,values):
        """The controller's wording of a reaction that is theirs to say, or None."""
        if not self.enabled.isChecked() or reaction.kind not in controller.CONTROL_NEWS:return None
        return self.desk.news(reaction.kind,reaction.fact,values.get('landed') is False and values.get('actor_crew_role')=='ACTOR_CREW_ROLE_PILOT')

    # Speaking -----------------------------------------------------------------------------------------------------
    @contextmanager
    def floor(self,who):
        """While who has the floor, the instant lines (Window.voice_lines) are theirs."""
        before=self.speaking,self.asked;self.speaking,self.asked=self.facts(who),who
        try:yield
        finally:self.speaking,self.asked=before

    def sheet(self,who):
        """The character sheet of who, with whom to ask instead when some skills are off."""
        made=who.sheet()
        return {**made,'helpers':{skill:crew_skills.helper(skill,who,self.crew()) for skill in who.off}} if who.off else made

    def denied(self,skill):
        """The refusal of whoever was called when the player switched skill off for them, else None. The ship computer has no limits."""
        return crew_skills.denied(self.sheet(self.asked),skill) if self.asked is not None and self.asked.off else None

    def denied_command(self,command):
        return crew_skills.denied_command(self.sheet(self.asked),command) if self.asked is not None and self.asked.off else None

    def uses(self):
        """The lookups the model may pick for whoever was called, or None for all. Read it before a worker starts: asked is only set on the floor."""
        return crew_skills.uses(self.sheet(self.asked)) if self.asked is not None and self.asked.off else None

    def speaking_pack(self):return crew_members.pack(self.speaking.sheet())

    @staticmethod
    def facts(who):
        """Who reads out an answer Nexus looked up: the member who was asked, but the ship computer when it was the tower."""
        return who if who is not None and not who.control else None

    def face(self,line,size,ratio):
        """The face for a chat message that starts with a crew member's name, or None."""
        said,sign,_=line.partition(': ')
        if not sign:return None
        name=self.marlow().name if said=='Control' else next((m.name for m in self.members if m.name==said),None)
        return self.owner.portraits.face(name,size,ratio) if name else None

    def label(self,who):return '' if who is None else 'Control: ' if who.control else who.name+': '
    def args(self,who):
        if who is None:return {}
        return {'speaker':controller.CHARACTER if who.control and self.changed is None else self.sheet(who)}

    def took(self,who,text):
        """who starts to say text; short follow-ups are for them now."""
        now=time.monotonic();self.last=(who,now)
        if who.control:self.desk.said(text,now)
        else:self.lines[who.id]=text

    def say(self,who,text,**kw):
        """Speak as who, None being the ship computer."""
        if who is None:self.owner.speak(text,**kw);return
        self.took(who,text);self.owner.speak(text,voice=self.voice_for(who),**({} if who.control else {'who':who.name}),**kw)

    def speak(self,text,**kw):self.say(self.marlow(),text,**kw)
