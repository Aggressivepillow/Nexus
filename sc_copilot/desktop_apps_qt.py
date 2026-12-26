"""Window.apps: runs desktop_apps.py's requests."""
from PySide6.QtCore import QProcess,QTimer,QUrl
from PySide6.QtGui import QDesktopServices

from . import desktop_apps
from .intelligence import preferences


class Apps:
    def __init__(self,owner):self.owner=owner;self.process=None

    def take(self,text,origin,who=None,heard=None):
        """True when text was one of these and was dealt with here."""
        request=desktop_apps.parse(text)
        if request is None:return False
        kind,value=request;owner=self.owner
        if origin=='typed':owner.question.clear()
        owner.output.appendPlainText(('\nYou: ' if origin=='typed' else 'Voice command: ')+(heard or text))
        private=owner.private_conversation.isChecked() or preferences(owner.kb).get('private')=='on'
        if kind=='app':self.launch(value,origin,who)
        elif kind=='folder':self.folder(value,origin,who)
        elif private:self.reply('Private mode is on, so I\'m leaving your files and searches alone.',origin,who)
        elif kind=='find':self.find(value,origin,who)
        else:
            service,words=value;name={'spotify':'Spotify','tidal':'TIDAL'}[service]
            opened=QDesktopServices.openUrl(QUrl.fromEncoded(desktop_apps.link(service,words).encode('ascii')))
            self.reply(f'I opened the {name} search for {words}. Pick it there and it plays.' if opened else f'I could not open {name}.',origin,who)
        return True

    def folder(self,key,origin,who):
        from pathlib import Path
        path=Path.home()/desktop_apps.FOLDERS[key]
        opened=path.is_dir() and QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        self.reply(f'Opened your {key} folder.' if opened else f'I did not find your {key} folder.',origin,who)

    def find(self,name,origin,who):
        found=desktop_apps.find(name)
        if not found:self.reply(f'I found no file called {name} on the desktop, in Documents or in Downloads.',origin,who);return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(found[0].parent)))     # its folder: nothing is run
        more=f' I also found {len(found)-1} more.' if len(found)>1 else ''
        self.reply(f'Found {found[0].name}. I opened its folder, {found[0].parent.name}.'+more,origin,who)

    def launch(self,name,origin,who):
        if self.process is not None:self.reply('Still busy with the last one.',origin,who);return
        try:program,arguments=desktop_apps.command()
        except RuntimeError:self.reply('I can only open apps on Windows.',origin,who);return
        process=self.process=QProcess(self.owner);timer=QTimer(process);timer.setSingleShot(True);ended=[]
        def finish(code):
            if ended:return
            ended.append(True);timer.stop();self.process=None;process.deleteLater()
            if not self.owner.closing:
                self.reply({0:f'Opening {name}.',3:f'I don\'t see an app called {name}.',4:'I don\'t open that one.'}.get(code,f'Windows did not open {name}.'),origin,who)
        process.finished.connect(lambda code,_:finish(code))
        process.errorOccurred.connect(lambda error:finish(-1) if error==QProcess.ProcessError.FailedToStart else None)
        timer.timeout.connect(process.kill);timer.start(desktop_apps.TIMEOUT_MS)
        process.start(program,arguments);process.write(name.encode('utf-8'));process.closeWriteChannel()

    def reply(self,text,origin,who):
        owner=self.owner;theirs=owner.crew.facts(who)
        if origin=='typed':owner.show_reply(text,theirs);return
        owner.output.appendPlainText(owner.crew.label(theirs)+text)
        if owner.background_authorized(origin):owner.crew.say(theirs,text)

    def close(self):
        if self.process is not None:self.process.kill();self.process.waitForFinished(1000)
