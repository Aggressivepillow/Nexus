"""Qt side of the crew: the controller's switch and voice in Settings, and the way between the player, controller.Desk and the voice.

Logic is in controller.py. A hail goes out only through Window.send_or_ask, the same gate and limits as every other request, and
only because the player just asked for it.
"""
import time

from PySide6.QtWidgets import QPushButton

from . import controller
from .kokoro_voice import VOICES
from .settings_qt import Switch

SAMPLE='Control here, Marlow speaking. Hold clear of the doors until your hangar is called, then follow the marker and bring it in slow.'


class Controller:
    def __init__(self,owner,form,combo,settings):
        self.owner=owner;self.desk=controller.Desk();self.calling=None
        self.enabled=Switch('Traffic controller: Marlow answers "Control", "Tower" or "ATC" and handles landing calls');self.enabled.setChecked(settings['controller'])
        self.voices=combo
        for key,label in VOICES.items():combo.addItem(label,key)
        combo.setCurrentIndex(max(0,combo.findData(settings['controller_voice'])))
        self.hear=QPushButton('Hear the controller');self.hear.clicked.connect(lambda:self.speak(SAMPLE))
        self.enabled.toggled.connect(lambda on:owner.remember_choice('controller',on));combo.activated.connect(lambda _:owner.remember_choice('controller_voice',combo.currentData()))
        form.addRow(self.enabled);form.addRow("Controller's voice (Kokoro)",combo);form.addRow(self.hear)

    def voice(self):
        """Never the ship computer's own voice, or the two could not be told apart."""
        chosen=self.voices.currentData() or controller.VOICE
        return chosen if chosen!=self.owner.kokoro_voice.currentData() else controller.SPARE if chosen==controller.VOICE else controller.VOICE

    # Who is meant -------------------------------------------------------------------------------------------------
    def parse(self,text):
        call=controller.parse(text,self.desk.recent(time.monotonic()))
        return call if call is not None and (self.enabled.isChecked() or call.kind in ('on','off')) else None

    def address(self,text):
        """(what was said, whether it is for the controller): "Tower, how do I land?" -> ("how do I land?", True)."""
        call=self.parse(text)
        return (call.rest,True) if call is not None and call.kind=='talk' else (text,False)

    def wants(self,text,warnings=(),origin='wake'):
        """An open microphone heard this: is it one of the controller's own phrases? Badly heard words never send or change
        anything, and a hail needs more than a follow-up."""
        call=self.parse(text)
        return call is not None and call.kind!='talk' and (call.kind in controller.READ_ONLY or not warnings and origin=='wake')

    # Answering ----------------------------------------------------------------------------------------------------
    def listening(self):
        reader=self.owner.reactions.reader
        return reader is not None and reader.status=='reading'

    def handle(self,text,origin):
        """(reply, True when the controller says it) for one of their own phrases, else None."""
        call=self.parse(text)
        if call is None or call.kind=='talk':return None
        owner=self.owner;now=time.monotonic();owner.anticipator.activity(now);owner.session_memory.take()   # an older open question lapses
        if call.kind in ('on','off'):
            self.enabled.setChecked(call.kind=='on')
            return ('Marlow is on the comms. Say "Control" and ask.' if call.kind=='on' else 'The traffic controller is off. I\'ll handle it from here.'),False
        if call.kind in controller.READ_ONLY:return self.desk.answer(call,now,name=owner.callsign.text().strip(),listening=self.listening()),not call.computer
        return self.hail(call,origin)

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

    def finish(self,text):
        """A model answer in the controller's name, without any clearance it made up."""
        return controller.checked(text,self.desk.status(time.monotonic(),listening=self.listening()))

    def news(self,reaction,values):
        """The controller's wording of a reaction that is theirs to say, or None."""
        if not self.enabled.isChecked() or reaction.kind not in controller.CONTROL_NEWS:return None
        return self.desk.news(reaction.kind,reaction.fact,values.get('landed') is False and values.get('actor_crew_role')=='ACTOR_CREW_ROLE_PILOT')

    def speak(self,text,**kw):
        self.desk.said(text,time.monotonic());self.owner.speak(text,voice=self.voice(),**kw)
