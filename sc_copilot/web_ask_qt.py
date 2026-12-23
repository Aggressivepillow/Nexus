"""Window.web: a web search the player asked for in so many words. The rules are in web_ask.py, the request in chatgpt.Plan.write."""
import threading

from . import web_ask


class WebAsk:
    def __init__(self,owner):self.owner=owner

    def take(self,text,origin,who=None,heard=None):
        """True when text asked for a web search and was dealt with here."""
        query=web_ask.parse(text)
        if query is None or who is not None and who.control:return False
        owner=self.owner;spoken=origin!='typed';plan=owner.chatgpt.plan;before='' if owner.talk.spoken and not plan.choices['spoken'] else owner.talk.last()[0]
        query=web_ask.topic(query,before);problem=plan.searching(private=owner.private_conversation.isChecked(),spoken=spoken) or ('' if query else web_ask.READY)
        if problem:
            if not spoken:owner.question.clear()
            owner.output.appendPlainText(('Voice command: ' if spoken else '\nYou: ')+(heard or text));self.reply(problem,origin,who);return True
        cancel=threading.Event();crew_args=owner.crew.args(who)
        def work():
            from .core import answer
            return answer(query,owner.kb,None,cancel=cancel,spoken=spoken,cloud=plan,web=True,**crew_args)
        def finished(reply):
            if spoken:
                if owner.voice_cancel is cancel:owner.voice_cancel=None
            else:owner.generation_cancel=None;owner.cancel_generation_button.setEnabled(False);owner.generation_progress.clear()
            owner.chatgpt.show()
            if cancel.is_set():owner.output.appendPlainText('Stopped the web search.');return
            self.reply(reply,origin,who,generation)
        if not owner.run_job(work,finished,label='Searching the web'):
            busy='Another operation is running. Ask for the web search again in a moment.'
            if spoken:owner.output.appendPlainText('Voice command: '+(heard or text));self.reply(busy,origin,who)      # said out loud: silence would seem like not being heard
            else:owner.output.appendPlainText(busy)
            return True
        if not spoken:owner.question.clear()
        owner.output.appendPlainText(('Voice command: ' if spoken else '\nYou: ')+(heard or text))
        if not owner.private_conversation.isChecked():owner.talk.asked(query,spoken=spoken)
        if spoken:owner.voice_cancel=cancel;owner.crew.say(owner.crew.facts(who),'Searching the web.')
        else:owner.generation_cancel=cancel;owner.cancel_generation_button.setEnabled(True);owner.generation_progress.setText('Searching the web…')
        generation=owner.followup_generation
        return True

    def reply(self,text,origin,who,generation=None):
        owner=self.owner;theirs=owner.crew.facts(who)
        if origin=='typed':owner.show_reply(text,theirs);return
        from .immersion import in_universe
        from .voice_review import reply_for_speech
        text=in_universe(text);owner.output.appendPlainText(owner.crew.label(theirs)+text)
        if generation is not None and generation!=owner.followup_generation or not owner.background_authorized(origin):return
        owner.crew.say(theirs,reply_for_speech(text,owner.verbosity_fields['speech_verbosity'].currentText()))
