"""Window.music: runs music.py's request beside everything else, so it also works while an answer is being written."""
from PySide6.QtCore import QProcess,QTimer

from . import music


class Music:
    def __init__(self,owner):self.owner=owner;self.process=None

    def take(self,text,origin,who=None,heard=None):
        """True when text was about the music and was dealt with here."""
        kind=music.parse(text)
        if kind is None:return False
        owner=self.owner
        if origin=='typed':owner.question.clear()
        owner.output.appendPlainText(('\nYou: ' if origin=='typed' else 'Voice command: ')+(heard or text))
        if self.process is not None:self.reply('Still busy with the last one.',origin,who);return True
        try:program,arguments=music.command()
        except RuntimeError:self.reply('I can only control music on Windows.',origin,who);return True
        process=self.process=QProcess(owner);timer=QTimer(process);timer.setSingleShot(True);ended=[]
        def finish(data):
            if ended:return
            ended.append(True);timer.stop();self.process=None;process.deleteLater()
            if not owner.closing:self.reply(music.reply(kind,data),origin,who)
        process.finished.connect(lambda code,_:finish(music.result(bytes(process.readAllStandardOutput())) if code==0 else {}))
        process.errorOccurred.connect(lambda error:finish({}) if error==QProcess.ProcessError.FailedToStart else None)
        timer.timeout.connect(process.kill);timer.start(music.TIMEOUT_MS)
        process.start(program,arguments);process.write(kind.encode('ascii'));process.closeWriteChannel()
        return True

    def reply(self,text,origin,who):
        owner=self.owner;theirs=owner.crew.facts(who)
        if origin=='typed':owner.show_reply(text,theirs);return
        owner.output.appendPlainText(owner.crew.label(theirs)+text)
        if owner.background_authorized(origin):owner.crew.say(theirs,text)

    def close(self):
        if self.process is not None:self.process.kill();self.process.waitForFinished(1000)
