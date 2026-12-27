"""Window.handy: handy.py's requests, answered at once, and the last thing Nexus said, for "say that again"."""
from . import eastern
from . import handy,learned
from .intelligence import preferences
from .settings import update

REPEAT_LIMIT=1500


class Handy:
    def __init__(self,owner,data):
        self.owner=owner;self.data=data
        self.kept=None       # what was said before radio chatter or one of these short replies took the voice
        self.aside=False     # one of these replies is being spoken: it is not what "say that again" means

    def speaking(self,aside):
        """Called as Nexus starts to speak, before spoken_text changes."""
        if aside or self.aside:
            if self.kept is None:self.kept=self.owner.spoken_text
        else:self.kept=None

    def last(self):
        return ' '.join((self.owner.spoken_text if self.kept is None else self.kept).split())[-REPEAT_LIMIT:]

    def take(self,text,origin,who=None,heard=None):
        """True when text was one of these and was dealt with here. A crew member called by name answers for themselves."""
        request=handy.parse(text)
        if request is None or who is not None:return False
        kind,item=request;owner=self.owner
        if kind=='again':reply=self.last() or 'I haven\'t said anything yet.'
        elif kind in ('slower','faster','louder','quieter'):reply=self.adjust(kind)
        elif kind=='clock':
            from datetime import datetime
            reply=handy.clock(eastern.now())
        elif kind=='unlearn':
            try:learned.forget(self.data);reply='Forgotten. I will ask the AI model again.'
            except OSError:reply='I could not delete them just now.'
        else:
            private=owner.private_conversation.isChecked() or preferences(owner.kb).get('private')=='on'
            reply=handy.apply(self.data,kind,item,private=private)
        if origin=='typed':owner.question.clear()
        owner.output.appendPlainText(('\nYou: ' if origin=='typed' else 'Voice command: ')+(heard or text))
        self.aside=True
        try:
            if origin=='typed':owner.show_reply(reply)
            else:
                owner.output.appendPlainText(reply)
                if owner.background_authorized(origin):owner.crew.say(owner.crew.facts(None),reply)
        finally:self.aside=False
        return True

    def adjust(self,kind):
        """One step on the Settings sliders for speech speed or volume, kept for next time."""
        owner=self.owner
        control,name,step=(owner.rate,'rate',handy.RATE_STEP) if kind in ('slower','faster') else (owner.volume,'volume',handy.VOLUME_STEP)
        before=control.value();control.setValue(before+(step if kind in ('faster','louder') else -step));after=control.value()
        if after==before:return f'I am already at my {dict(slower="slowest",faster="fastest",louder="loudest",quieter="quietest")[kind]}.'
        if owner.settings_problem!='locked':
            try:update(owner.settings_path,**{name:after})
            except (OSError,ValueError):return 'Done for now, but I couldn\'t save it for next time.'
        return dict(slower='Speaking slower.',faster='Speaking faster.',louder='Speaking louder.',quieter='Speaking quieter.')[kind]
