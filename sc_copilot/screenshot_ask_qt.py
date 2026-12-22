"""Qt side of asking about a screenshot: the settings, the file dialog, shrinking the picture, and showing or speaking the answer.

Rules and the model request are in screenshot_ask.py.
"""
import threading
import time
from pathlib import Path

from PySide6.QtCore import QBuffer,QIODevice,Qt,QTimer
from PySide6.QtWidgets import QFileDialog,QLabel,QLineEdit,QPushButton

from . import screenshot_ask

NOTE=('Nexus looks only when you ask, at one screenshot you took. It never captures the screen. The picture is read by a model on this PC and is not '
      'sent anywhere or copied. CIG has not approved this: its license agreement does not mention screenshots, but it bars unauthorized software that '
      '"collects information from or through the Game", so any penalty would land on your account.')
MEMORY=(f'The picture model {screenshot_ask.MODEL} is a {screenshot_ask.DOWNLOADS[screenshot_ask.MODEL]} download and needs about 4.7 GB of graphics memory while it '
        'looks. A 12 GB card can not hold it beside a 14b chat model, so Ollama swaps them: expect a wait before the answer, and again '
        'while the chat model loads back.')


def encoded(path):
    """The screenshot, shrunk and re-encoded in memory, so nothing but the pixels is passed on."""
    from .assisted_review import load_image
    image=load_image(path)
    if max(image.width(),image.height())>screenshot_ask.EDGE:
        image=image.scaled(screenshot_ask.EDGE,screenshot_ask.EDGE,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation)
    buffer=QBuffer();buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.convertToFormat(image.Format.Format_RGB888).save(buffer,'JPEG',92):raise ValueError('Cannot prepare the screenshot.')
    return bytes(buffer.data())


class ScreenshotAsk:
    def __init__(self,owner,data_dir,settings):
        self.owner=owner;self.data=data_dir;self.last=None      # the picture asked about last, for "that screenshot"
        self.model=QLineEdit(settings['vision_model']);self.model.setMaxLength(128)
        self.folder=QLineEdit(settings['screenshot_folder']);self.folder.setPlaceholderText("Star Citizen's own screenshot folder")

    def add_settings(self,form,note):
        form.addRow('Picture model',self.model)
        setup=QPushButton('Set up picture model');setup.clicked.connect(lambda:self.set_up());form.addRow(setup);self.owner.buttons.append(setup)
        form.addRow(note(MEMORY))
        form.addRow('Screenshot folder',self.folder)
        browse=QPushButton('Choose screenshot folder');browse.clicked.connect(lambda:self.browse());form.addRow(browse)
        form.addRow(note('Say or type "look at my screenshot", or put a question in it: "what does this screenshot say I should do?" '
                         'Nexus takes the newest picture in that folder. Small print and numbers read from a picture can be wrong.'))
        form.addRow(note(NOTE))

    def saved(self):return {'vision_model':self.model.text().strip() or screenshot_ask.MODEL,'screenshot_folder':self.folder.text().strip()}

    def browse(self):
        path=QFileDialog.getExistingDirectory(self.owner,'Choose your screenshot folder',self.folder.text())
        if path:self.folder.setText(path)

    def name(self):return self.model.text().strip() or screenshot_ask.MODEL

    def set_up(self):
        """Check the picture model; the download itself asks first (Window.offer_model_download)."""
        owner=self.owner;model=self.name()
        def finished(text):
            if text=='':owner.settings_message(f'{model} is installed. Ask "look at my screenshot".')
            elif text==screenshot_ask.missing(model):QTimer.singleShot(0,lambda:owner.offer_model_download(model))
            else:owner.settings_message(text)
        owner.run_job(lambda:self.checked(model),finished)

    @staticmethod
    def checked(model):
        try:return screenshot_ask.ready(model)
        except ValueError as exc:return str(exc)[:200]
        except OSError:return 'The local AI does not answer, so I can not look at pictures. Start Ollama, then ask again.'

    # Asking -------------------------------------------------------------------------------------------------------
    def choose(self):
        """The button beside the question box: any picture, with the typed question or a general one."""
        owner=self.owner
        start=screenshot_ask.folder(self.data,self.folder.text().strip())
        path,_=QFileDialog.getOpenFileName(owner,'Ask about a screenshot',str(start or ''),'Screenshots (*.png *.jpg *.jpeg)')
        if not path:return
        question=owner.question.text().strip()
        if self.start(Path(path),question or screenshot_ask.DEFAULT_QUESTION,'typed',None):owner.question.clear()

    def take(self,text,origin,who=None,heard=None):
        """True when text asked about a screenshot and was dealt with here."""
        asked=screenshot_ask.parse(text)
        if asked is None:return False
        which,question=asked;path=self.last if which=='same' and self.last is not None and self.last.is_file() else None;problem=''
        if path is None:
            try:
                place=screenshot_ask.folder(self.data,self.folder.text().strip())
                if place is None:problem='I can not find your screenshot folder. Choose it under Settings, Local AI, Screenshots.'
                else:
                    path,_=screenshot_ask.newest(place)
                    if path is None:problem='There is no screenshot in that folder yet. Take one, then ask me again.'
            except OSError:problem='I can not read your screenshot folder right now.'
        if origin=='typed':self.owner.question.clear()
        if problem:self.owner.output.appendPlainText(('\nYou: ' if origin=='typed' else 'Voice command: ')+(heard or text));self.reply(problem,origin,who)
        else:self.start(path,question,origin,who,heard or text)
        return True

    def start(self,path,question,origin,who,shown=None):
        owner=self.owner;model=self.name();cancel=threading.Event();spoken=origin!='typed'
        try:when=screenshot_ask.age(max(0,time.time()-path.stat().st_mtime))
        except OSError:self.reply('That screenshot is gone.',origin,who);return False
        ok=[];asked=[]
        def work():
            problem=self.checked(model)
            if problem:return problem
            try:picture=encoded(path)
            except (OSError,ValueError,MemoryError):return 'I can not open that screenshot. It may still be saving, or be too large.'
            asked.append(True)
            try:text=screenshot_ask.look(model,picture,question,cancel,spoken=spoken)
            except (OSError,ValueError) as exc:
                return '' if cancel.is_set() else f'The picture model gave no usable answer ({type(exc).__name__}). Try again in a moment.'
            ok.append(True);return text
        def finished(text):
            if spoken:
                if owner.voice_cancel is cancel:owner.voice_cancel=None
            else:owner.generation_cancel=None;owner.cancel_generation_button.setEnabled(False);owner.generation_progress.clear()
            if asked:self.reload_chat(model)
            if cancel.is_set():owner.output.appendPlainText('Stopped looking at the screenshot.');return
            if not ok:
                self.reply(text,origin,who,generation)
                if not spoken and text==screenshot_ask.missing(model):QTimer.singleShot(0,lambda:owner.offer_model_download(model))
                return
            self.last=path
            if not owner.private_conversation.isChecked():self.remember(question,text)
            self.reply(text,origin,who,generation)
            owner.output.appendPlainText(f'Read from {path.name}, saved {when}, by {model} on this PC. Check small print and numbers yourself.')
        if not owner.run_job(work,finished,label='Looking at a screenshot'):
            owner.output.appendPlainText('Another operation is running. Ask about the screenshot again in a moment.');return False
        owner.output.appendPlainText(('\nYou: ' if not spoken else 'Voice command: ')+(shown or question))
        if spoken:owner.voice_cancel=cancel;owner.crew.say(owner.crew.facts(who),'Taking a look.')
        else:owner.generation_cancel=cancel;owner.cancel_generation_button.setEnabled(True);owner.generation_progress.setText(f'Looking at {path.name}, saved {when}…')
        generation=owner.followup_generation
        return True

    def remember(self,question,text):
        """So "and what about the second one?" has something to refer to. The picture itself is not kept."""
        import sqlite3
        from .resource_limits import MAX_HISTORY_ANSWER,MAX_HISTORY_QUESTION
        try:self.owner.kb.remember(('About a screenshot: '+question)[:MAX_HISTORY_QUESTION],text[:MAX_HISTORY_ANSWER])
        except (sqlite3.Error,OSError):pass

    def reload_chat(self,model):
        """Ollama may have dropped the chat model to make room, so nothing may count on it being loaded; load it back."""
        from .core import _WARM
        chat=self.owner.model.text().strip()
        if chat!=model:_WARM.pop(chat,None);self.owner.warm_model()

    def reply(self,text,origin,who,generation=None):
        owner=self.owner;theirs=owner.crew.facts(who)
        if origin=='typed':owner.show_reply(text,theirs);return
        from .immersion import in_universe
        from .voice_review import reply_for_speech
        text=in_universe(text);owner.output.appendPlainText(owner.crew.label(theirs)+text)
        if generation is not None and generation!=owner.followup_generation or not owner.background_authorized(origin):return
        owner.crew.say(theirs,reply_for_speech(text,owner.verbosity_fields['speech_verbosity'].currentText()))
