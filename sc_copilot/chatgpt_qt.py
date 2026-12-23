"""The ChatGPT plan card in Settings > Local AI and the line beside the chat box. Logic is in chatgpt.py and chatgpt_signin.py."""
import threading

from PySide6.QtCore import QObject,QThread,Qt,QUrl,Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QDialog,QDialogButtonBox,QLabel,QMessageBox,QPlainTextEdit,QPushButton,QVBoxLayout

from .chatgpt import USAGE,Plan,Unavailable
from .chatgpt_signin import SignInError
from .sections_qt import heading
from .settings_qt import Switch
from .wheel_guard import PageComboBox

ABOUT=('Let ChatGPT write the answers to open questions, on your own ChatGPT Plus or Pro plan. There is no key to copy and nothing to pay to Nexus. '
       'Warnings, callouts and ship commands never use it, and your local model takes over whenever ChatGPT can not answer.')
READS=('For a new wording or a follow-up, ChatGPT picks which Nexus lookup answers you. It can never pick a ship action. Sent: your words, the list of lookups, and your last question when '
       'yours leans on it, with its answer only if ChatGPT wrote that. Each time counts toward your plan. '
       'Needs "Understand new wordings" in Settings > Memory.')
WEB=('For open questions about something recent, like a new patch, news or a guide, OpenAI searches the web and the answer lists the pages. You can also ask for it: "search the web for mining guides". '
     'Your question and the search words go online, and each answer shows the words that were used. Off until you switch it on, and never in private mode. Pages can be wrong or out of date.')
SENDS=('For an answer, each question goes to OpenAI with matching public records, how your character speaks, and the last few questions ChatGPT answered. What you say is sent as text, never as sound. '
       'Your money, game log and inventory are never added. Private mode sends nothing. ChatGPT can only write: it can not press anything in your ship.')
WELCOME=('Nexus now uses your ChatGPT plan for open questions.\n\nThey count toward the same limits as your other ChatGPT use. You can see and manage that in your ChatGPT settings. '
         'Nexus never buys credits, but if you allow paid credits there, OpenAI decides when they are used.')


class Job(QThread):
    """One slow step (sign in, sign out, list the models) away from the window."""
    done=Signal(str,bool)
    def __init__(self,work,parent):super().__init__(parent);self.work=work
    def run(self):
        try:text,good=self.work() or '',True
        except (SignInError,Unavailable) as exc:text,good=str(exc),False
        except Exception as exc:text,good='That did not work ('+type(exc).__name__+').',False
        self.done.emit(text,good)


class PlanControls(QObject):
    opened=Signal(str)      # worker thread -> Qt thread: the browser is opened there
    def __init__(self,owner,form,folder,plan=None):
        super().__init__(owner);self.owner=owner;self.plan=plan or Plan(folder);self.job=None;self.cancel=None;self.busy=''
        form.addRow(heading('ChatGPT plan (optional)'));form.addRow(self.note(ABOUT))
        self.status=self.note('');form.addRow(self.status)
        def button(text,run):b=QPushButton(text);b.clicked.connect(lambda:run());form.addRow(b);return b
        self.sign_in=button('Continue with ChatGPT',self.start_sign_in);self.other=button('Use a different account',lambda:self.start_sign_in(True))
        self.stop=button('Cancel sign-in',self.cancel_sign_in);self.sign_out=button('Sign out',self.start_sign_out);self.usage=button('Manage usage',lambda:QDesktopServices.openUrl(QUrl(USAGE)))
        choices=self.plan.choices;self.switches={}
        def switch(key,text):
            box=Switch(text);box.setChecked(choices[key]);box.toggled.connect(lambda on:self.choose(**{key:on}));form.addRow(box);self.switches[key]=box
        switch('enabled','Answer open questions with ChatGPT')
        switch('understand','Let ChatGPT work out what you mean');form.addRow(self.note(READS))
        switch('web','Let ChatGPT search the web');form.addRow(self.note(WEB))
        self.model=PageComboBox();self.model.activated.connect(self.pick_model);form.addRow('ChatGPT model',self.model)
        self.list=button('Refresh ChatGPT models',self.start_models)
        form.addRow(self.note(SENDS))
        switch('spoken','Also for questions you speak (the microphone is always open, so a misheard remark can be sent too)')
        switch('ship','Also send your ship, its condition, your location, contract and the ships you own')
        switch('about','Also send your callsign, home, profile, and what Nexus remembers about you')
        self.show_sent=button('See exactly what was sent last',self.open_sent)
        self.line=QLabel('');self.line.setObjectName('quiet');self.line.setWordWrap(True);self.line.setTextFormat(Qt.TextFormat.RichText)
        self.line.linkActivated.connect(lambda _:QDesktopServices.openUrl(QUrl(USAGE)))
        self.opened.connect(lambda url:QDesktopServices.openUrl(QUrl(url)));self.fill_models();self.show()

    @staticmethod
    def note(text):
        label=QLabel(text);label.setWordWrap(True);label.setTextFormat(Qt.TextFormat.PlainText);return label

    def covered(self,text):
        """Without the account's e-mail address and the other private details while those are hidden on screen."""
        everyday=getattr(self.owner,'everyday',None);return everyday.covered(text) if everyday is not None else text

    def private(self):return self.owner.private_conversation.isChecked()

    def show(self,message=''):
        """Bring the card and the chat line up to date."""
        plan=self.plan;signed=plan.session.signed_in;free=self.job is None
        state=self.busy or message or ('Signed in'+(' as '+plan.session.email if plan.session.email else '')+'.' if signed else 'Not signed in. Nothing is sent to OpenAI.')
        if signed and free and not message and plan.used and plan.paused:state+=' Paused: '+plan.reason+'.'
        self.status.setText(self.covered(state));self.sign_in.setEnabled(free);self.sign_in.setText('Continue with ChatGPT')
        self.other.setEnabled(free and bool(plan.session.record['accounts']));self.stop.setEnabled(self.cancel is not None);self.sign_out.setEnabled(free and signed)
        self.list.setEnabled(free and signed);self.model.setEnabled(free and signed);self.show_sent.setEnabled(bool(plan.last_sent))
        for key,box in self.switches.items():
            box.blockSignals(True);box.setChecked(plan.choices[key] and (key not in ('enabled','understand','web') or signed));box.blockSignals(False);box.setEnabled(free and signed);box.aim(box.isChecked())
        from html import escape
        from .theme import COLORS
        text=plan.line(self.private());self.line.setVisible(bool(text));self.line.setText(escape(text)+f' · <a href="usage" style="color:{COLORS["accent"]}">Manage usage</a>' if text else '')

    def fill_models(self):
        choices=self.plan.choices;rows=self.plan.models or ([(choices['model'],choices['model_name'] or choices['model'])] if choices['model'] else [])
        self.model.clear()
        for slug,name in rows:self.model.addItem(name,slug)
        if not rows:self.model.addItem('Sign in first' if not self.plan.session.signed_in else 'Refresh the list first',None)
        self.model.setCurrentIndex(max(0,self.model.findData(choices['model'])))

    def pick_model(self,_):
        if self.model.currentData():self.choose(model=self.model.currentData(),model_name=self.model.currentText())

    def choose(self,**changes):
        try:self.plan.choose(**changes);self.show()
        except OSError as exc:self.show('That choice could not be saved ('+type(exc).__name__+'), so it holds until Nexus closes.')

    def begin(self,busy,work,after):
        if self.job is not None or self.owner.closing:return False
        self.busy=busy;job=self.job=Job(work,self)
        result=[]
        job.done.connect(lambda text,good:result.append((text,good)))
        def finished():
            self.job=None;self.cancel=None;self.busy='';job.deleteLater()
            if self.owner.closing:return
            text,good=result[0] if result else ('That did not work.',False);self.fill_models();after(text,good)
        job.finished.connect(finished);job.start();self.show();return True

    def start_sign_in(self,new_account=False):
        self.cancel=cancel=threading.Event()
        def after(text,good):
            self.show('' if good else text)
            if good and self.plan.choices['enabled']:self.welcome()
        if not self.begin('Your browser is opening OpenAI\'s sign-in page. Finish there, then come back.',lambda:self.plan.sign_in(self.opened.emit,cancel,new_account=new_account),after):self.cancel=None

    def cancel_sign_in(self):
        if self.cancel is not None:self.cancel.set()

    def welcome(self):
        """Once, after the first sign-in, as OpenAI's guidelines ask."""
        marker=self.plan.folder/'chatgpt-welcome-seen'
        if marker.exists():return
        try:marker.write_text('1',encoding='utf-8')
        except OSError:pass
        box=QMessageBox(QMessageBox.Icon.Information,'Using your ChatGPT plan',WELCOME,parent=self.owner);usage=box.addButton('Manage usage',QMessageBox.ButtonRole.ActionRole)
        box.setDefaultButton(box.addButton('Got it',QMessageBox.ButtonRole.AcceptRole));box.exec()
        if box.clickedButton() is usage:QDesktopServices.openUrl(QUrl(USAGE))

    def start_sign_out(self):
        def work():return '' if self.plan.sign_out() else 'Signed out here, but OpenAI did not confirm it. You can also disconnect Nexus in your ChatGPT settings.'
        self.begin('Signing out…',work,lambda text,good:self.show(text))

    def start_models(self):
        def work():self.plan.refresh_models();self.plan.resume();return ''
        self.begin('Reading the models your plan offers…',work,lambda text,good:self.show(text))

    def open_sent(self):
        box=QDialog(self.owner);box.setWindowTitle('Sent to ChatGPT with your last question');box.resize(760,560);layout=QVBoxLayout(box)
        layout.addWidget(self.note('The whole request, word for word. It is kept only until Nexus closes. Your sign-in goes along with it and is not shown here.'))
        text=QPlainTextEdit(self.covered(self.plan.last_sent));text.setReadOnly(True);layout.addWidget(text,1)
        close=QDialogButtonBox(QDialogButtonBox.StandardButton.Close);close.rejected.connect(box.reject);layout.addWidget(close);box.exec()

    def private_changed(self,on):
        if on:self.plan.forget()
        self.show()
