"""Window.updater: tells the player about a new version of Nexus, and downloads and installs it when they press the button (self_update.py)."""
import threading

from PySide6.QtCore import QObject,QTimer
from PySide6.QtWidgets import QHBoxLayout,QLabel,QMessageBox,QPushButton,QWidget

from . import self_update
from .release import RELEASE_PAGE,VERSION
from .settings_qt import Switch

FIRST_MS=20000            # after a start, once the first downloads and greetings are on their way
RETRY_MS=60000            # while the player is busy
AGAIN_MS=6*60*60*1000


class Updater(QObject):
    def __init__(self,owner,data_dir,settings):
        super().__init__(owner);self.owner=owner;self.data=data_dir;self.settings=settings
        self.offer=None;self.ready=False;self.chosen=None;self.worker=None;self.cancel=None;self.in_game=False
        self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.timeout.connect(self.tick)
        self.banner=QWidget();row=QHBoxLayout(self.banner);row.setContentsMargins(0,0,0,0)
        self.note=QLabel('');self.note.setWordWrap(True);row.addWidget(self.note,1)
        self.go=QPushButton('Update now');self.go.setProperty('primary',True);self.go.clicked.connect(self.press);row.addWidget(self.go)
        self.later=QPushButton('Later');self.later.clicked.connect(self.put_off);row.addWidget(self.later)
        self.skip=QPushButton('Skip this version');self.skip.clicked.connect(self.skip_version);row.addWidget(self.skip)
        self.banner.hide()

    def rows(self,form,heading):
        """The first card of Settings > Updates."""
        form.addRow(heading('New versions'))
        self.auto=Switch('Tell me when a new version of Nexus is out (internet: GitHub)');self.auto.setToolTip('Looks at the public GitHub page after a start and every six hours. Nothing about you is sent, and nothing is installed until you press Update now.')
        self.auto.setChecked(self.settings.value('enabled','yes')=='yes');self.auto.toggled.connect(self.switched);form.addRow(self.auto)
        self.look=QPushButton('Check for a new version');self.look.clicked.connect(lambda:self.check(True));form.addRow(self.look)
        self.status=QLabel(f'You have version {VERSION}.');self.status.setWordWrap(True);form.addRow(self.status)

    def switched(self,on):
        self.settings.setValue('enabled','yes' if on else 'no');self.settings.sync()
        if on:self.timer.start(FIRST_MS)
        else:self.timer.stop()

    # Looking for a new version --------------------------------------------------------------------------------------------
    def start(self):
        """Once the window is up: say how the last update went, then look for the next one."""
        if self.owner.closing:return
        ended=self_update.outcome(self.data)
        if ended:
            arrived,version=ended
            self.tell(f'Nexus is updated to {VERSION}. Your settings and saved records are as you left them.' if arrived else
                      f'The update to {version} did not finish, so you still have {VERSION}. Your settings and saved records were not touched. You can try again when I offer it, or get the installer from {RELEASE_PAGE}.')
        if self.auto.isChecked():self.timer.start(FIRST_MS)

    def tick(self):
        if not self.auto.isChecked() or self.owner.closing:return
        if not self.owner.idle_for_checks() or not self.check():self.timer.start(RETRY_MS)

    def job(self,work,done):
        """Its own worker, so the rest of Nexus stays usable. done gets the worker's text."""
        from .desktop import Worker
        if self.worker is not None or self.owner.closing:return False
        worker=Worker(work,reports_progress=True);worker.progress.connect(self.progress);worker.done.connect(done)
        def finished():self.worker=None;self.cancel=None;worker.deleteLater()
        worker.finished.connect(finished);self.worker=worker;worker.start();return True

    def check(self,asked=False):
        found=[]
        def work(_):
            self_update.tidy(self.data);offer,text=self_update.check();found.append(offer);return text
        started=self.job(work,lambda text:self.checked(found[0] if found else None,text,asked))
        if started and asked:self.status.setText('Looking for a new version…')
        elif asked:self.status.setText('Another update step is still running. Try again in a moment.')
        return started

    def checked(self,offer,text,asked=False):
        if self.owner.closing:return
        self.status.setText(text)
        if self.auto.isChecked():self.timer.start(AGAIN_MS)
        if offer is None or not asked and self.settings.value('skipped','')==offer.version:return
        if offer!=self.offer:self.ready=False
        self.offer=offer;self.show_offer()
        if self.settings.value('told','')!=offer.version:
            self.settings.setValue('told',offer.version);self.settings.sync()
            self.tell(f'Nexus {offer.version} is out. You have {VERSION}. Press Update now at the top of the window when it suits you.')
            if self.owner.can_speak_notice():self.owner.speak('A new version of me is ready. Press Update now at the top of the window when it suits you.')

    # The bar at the top ---------------------------------------------------------------------------------------------------
    def show_offer(self,problem=''):
        here=self_update.installed_folder() is not None;version=self.offer.version
        if problem:self.note.setText(problem)
        elif not here:self.note.setText(f'Nexus {version} is out. This copy was not put here by the installer, so get the new one from the release page.')
        elif self.ready:self.note.setText(f'Nexus {version} is downloaded and checked. Star Citizen is running: Nexus closes for about a minute to install it.')
        else:self.note.setText(f'Nexus {version} is out ({max(1,self.offer.size//self_update.CHUNK)} MB). Nexus closes, installs it and opens again. Your settings and records stay.')
        self.go.setText('Open release page' if not here else 'Install now' if self.ready else 'Try again' if problem else 'Update now')
        self.go.setEnabled(True);self.later.setText('Later');self.skip.show();self.banner.show()

    def press(self):
        if self.offer is None:return
        if self_update.installed_folder() is None:self.owner.open_release_page();return
        if self.ready:self.close_and_install();return
        cancel=threading.Event();offer=self.offer;self.in_game=False
        def work(report):
            from .awareness import process_status
            problem=self_update.run(self.data,offer,report=report,cancel=cancel)
            self.in_game=not problem and process_status()=='StarCitizen.exe observed'
            return problem
        if not self.job(work,self.downloaded):self.note.setText('Still looking for the newest version. Press Update now again in a moment.');return
        self.cancel=cancel
        self.note.setText(f'Downloading Nexus {offer.version}…');self.go.setEnabled(False);self.later.setText('Stop');self.skip.hide()

    def progress(self,percent):
        if self.offer is not None and not self.owner.closing and not (self.cancel is not None and self.cancel.is_set()):self.note.setText(f'Downloading Nexus {self.offer.version}: {percent}%')

    def downloaded(self,problem):
        if self.owner.closing:return
        if not problem and self.cancel is not None and self.cancel.is_set():problem=self_update.STOPPED      # Stop was pressed as the download ended
        if problem:self.show_offer(problem);return
        self.ready=True
        if self.in_game or self.owner.live_state.snapshot()[0]=='Receiving frames':self.show_offer()      # not in the middle of the game: the player picks the moment
        else:self.close_and_install()

    def put_off(self):
        """Later: gone until the next check that finds it. During a download it stops the download."""
        if self.cancel is not None:self.cancel.set();self.note.setText('Stopping the download…');return
        self.banner.hide()

    def skip_version(self):
        self.settings.setValue('skipped',self.offer.version);self.settings.sync();self.banner.hide()
        self.status.setText(f'Nexus {self.offer.version} is skipped. Check for a new version offers it again.')

    def tell(self,text):self.owner.output.appendPlainText(text)

    # Installing -----------------------------------------------------------------------------------------------------------
    def close_and_install(self):
        self.chosen=self.offer;self.note.setText(f'Closing to install Nexus {self.offer.version}…');self.go.setEnabled(False);self.later.setEnabled(False);self.skip.hide()
        self.owner.close()

    def stop(self):
        """The window is closing."""
        if self.cancel is not None:self.cancel.set()

    def install(self):
        """The very last thing Nexus does, after its window and workers are gone."""
        if self.chosen is None:return
        target=self_update.installed_folder()
        problem=self_update.start(self.data,self.chosen,target) if target else 'This copy was not put here by the installer.'
        if problem:QMessageBox.warning(None,'The update was not installed',f'{problem}\n\nNexus {VERSION} is unchanged, and so are your settings and records. Open Nexus again to go on.')
