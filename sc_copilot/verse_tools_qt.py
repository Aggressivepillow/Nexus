"""Window.verse: hangar and keycard timers, server status, shard, and copies of the player's game settings."""
import time

from PySide6.QtWidgets import QInputDialog,QMessageBox

from . import game_backup,game_log,verse_tools
from .game_backup import asked as backup_asked
from .starstrings import load_state,resolve_game_dir


class Verse:
    def __init__(self,owner,data):self.owner=owner;self.data=data;self.worker=None

    def take(self,text,origin,who=None,heard=None):
        """True when text was one of these and was dealt with here."""
        kind=verse_tools.parse(text);backup=None if kind else backup_asked(text)
        if kind is None and backup is None:return False
        owner=self.owner
        if origin=='typed':owner.question.clear()
        owner.output.appendPlainText(('\nYou: ' if origin=='typed' else 'Voice command: ')+(heard or text))
        private=owner.private_conversation.isChecked();path=self.data/'hangar_timer.json'
        say=lambda value:self.reply(value,origin,who)
        if backup=='restore':say('Open Operations and press Restore a settings backup, so you can pick which one and confirm it.')
        elif backup=='backup':say(self.back_up())
        elif kind in ('saw-open','saw-closed'):
            if private:say('Private mode is on, so I did not save what you saw.')
            else:
                try:say(verse_tools.saw(path,kind,time.time()))
                except OSError:say('I could not save that just now.')
        elif kind in verse_tools.TIMERS:say(self.timer(kind))
        elif kind=='shard':say(self.shard())
        elif self.worker is not None:say('Still checking the last one.')
        else:
            operation=(lambda:verse_tools.hangar(path,time.time(),private=private)) if kind=='hangar' else (lambda:verse_tools.status(private=private))
            self.start(operation,say)
        return True

    def start(self,operation,say):
        from .desktop import Worker
        worker=self.worker=Worker(operation)
        worker.done.connect(lambda value:None if self.owner.closing else say(value))
        def finished():self.worker=None;worker.deleteLater()
        worker.finished.connect(finished);worker.start()

    def timer(self,kind):
        minutes,text=verse_tools.TIMERS[kind]
        try:self.owner.timed_reminders.add(minutes*60,text,kind='timer')
        except ValueError as exc:return str(exc)
        return f'{minutes} minute timer started.'

    def shard(self):
        reactions=self.owner.reactions
        if not reactions.log.isChecked():return 'Reading the log is switched off, so I cannot tell which server you are on.'
        try:
            path=game_log.locate(self.data)
            return verse_tools.shard_line(verse_tools.last_shard(path)) if path else 'I could not find the log.'
        except (OSError,ValueError):return 'I could not read the log just now.'

    def folders(self):
        live,_=resolve_game_dir(load_state(self.data))
        return live,self.data/'game_backups'

    def back_up(self):
        live,store=self.folders()
        if not live:return 'I could not find Star Citizen. Choose its folder under Settings first.'
        try:_,count=game_backup.backup(live,store)
        except ValueError as exc:return str(exc)
        except OSError:return 'I could not copy your settings just now.'
        return f'Saved a copy of your controls, settings and characters: {count} file'+('' if count==1 else 's')+'.'

    def open_restore(self):
        owner=self.owner;live,store=self.folders();found=game_backup.listing(store)
        if not live:owner.show_reply('I could not find Star Citizen. Choose its folder under Settings first.');return
        if not found:owner.show_reply('There is no settings backup yet.');return
        titles=[game_backup.title(f.name) for f in found]
        picked,ok=QInputDialog.getItem(owner,'Restore a settings backup','Backup from:',titles,0,False)
        if not ok:return
        name=found[titles.index(picked)].name
        if QMessageBox.question(owner,'Restore a settings backup',
                f'Put back your controls, settings and characters from {picked}?\n\nStar Citizen must be closed. '
                'The files there now are backed up first.')!=QMessageBox.StandardButton.Yes:return
        try:count,_=game_backup.restore(store/name,live,store)
        except ValueError as exc:owner.show_reply(str(exc));return
        except (OSError,RecursionError):owner.show_reply('The restore did not finish. Your earlier files are in the newest backup.');return
        owner.show_reply(f'Restored {count} file'+('' if count==1 else 's')+'. What was there before is in the newest backup.')

    def reply(self,text,origin,who):
        owner=self.owner;theirs=owner.crew.facts(who)
        if origin=='typed':owner.show_reply(text,theirs);return
        owner.output.appendPlainText(owner.crew.label(theirs)+text)
        if owner.background_authorized(origin):owner.crew.say(theirs,text)

    def close(self):
        if self.worker is not None:self.worker.wait(10000)
