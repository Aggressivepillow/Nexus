"""Diagnostics controls for the StarStrings installer. Logic lives in starstrings.py."""
from PySide6.QtCore import QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFileDialog, QLabel, QMessageBox
from . import starstrings, text_stats
from .settings_qt import Switch
from .core import DATA

LAUNCH_DELAY_MS=20000
LAUNCH_RETRY_MS=60000
LAUNCH_TRIES=5
HEADLINES=('StarStrings installed','New StarStrings release','Latest StarStrings release','StarStrings not installed',
           'StarStrings install failed','Windows refused','StarStrings download','Star Citizen LIVE folder not found')


class Controls:
    """Install/update button, folder override, restore, and the opt-in launch check (off by default)."""
    def __init__(self,window,layout,button):
        self.w=window;self.tries=0
        state=starstrings.load_state(DATA)
        button(layout,'Install / update StarStrings (internet, backs up first)',self.install)
        button(layout,'Check StarStrings version (internet)',self.check)
        button(layout,'Choose Star Citizen folder for StarStrings',self.choose,False)
        button(layout,'Restore files from before last StarStrings install',self.restore)
        button(layout,'Open StarStrings page',lambda:QDesktopServices.openUrl(QUrl(starstrings.REPO_PAGE)),False)
        self.launch=Switch('Check for a StarStrings update when Nexus starts (internet)')
        self.launch.setChecked(bool(state.get('check_on_launch')));self.launch.toggled.connect(self.set_launch);layout.addWidget(self.launch)
        self.auto=Switch('Install StarStrings updates automatically when found at start-up')
        self.auto.setChecked(bool(state.get('auto_install')));self.auto.setEnabled(self.launch.isChecked())
        self.auto.toggled.connect(lambda on:self.save('auto_install',on));layout.addWidget(self.auto)
        self.stats=Switch('Add stats, crafting recipes and more part labels to the item texts (from your saved knowledge and other packs)')
        self.stats.setChecked(state.get('add_stats') is not False);self.stats.toggled.connect(self.set_stats);layout.addWidget(self.stats)
        self.notice=QLabel('StarStrings: not checked this session.');self.notice.setWordWrap(True);layout.addWidget(self.notice)
        if self.launch.isChecked():QTimer.singleShot(LAUNCH_DELAY_MS,self.launch_check)

    def save(self,key,value):
        try:starstrings.set_option(DATA,key,value)
        except (OSError,ValueError) as exc:self.show(f'StarStrings setting not saved: {exc if isinstance(exc,ValueError) else type(exc).__name__}.')

    def set_launch(self,on):
        self.save('check_on_launch',on);self.auto.setEnabled(on)
        if not on:self.auto.setChecked(False)

    def set_stats(self,on):
        self.save('add_stats',on);self.notice.setText('Install StarStrings again to '+('add the extra facts.' if on else 'get the pack without the extra facts.'))

    def extras(self):return text_stats.chosen(DATA,self.w.kb)

    def show(self,text):
        lines=text.splitlines() or ['']
        self.notice.setText(next((l for l in lines if l.startswith(HEADLINES)),lines[-1])[:300]);self.w.diagnostics.setPlainText(text)

    def install(self):
        report,_,live=starstrings.local_status(DATA)
        if live is None:
            self.show(report);return
        if QMessageBox.question(self.w,'Install StarStrings',
                'Download the latest StarStrings global.ini from GitHub (MrKraken/StarStrings), back up your current '
                'global.ini and user.cfg into the Nexus data folder, then install it into your Star Citizen LIVE folder?\n\n'
                +('Nexus also adds stats and crafting recipes from your saved knowledge to the item texts, and downloads two other '
                'packs (BeltaKoda and ExoAE on GitHub) for part labels StarStrings leaves out.\n\n' if self.stats.isChecked() else '')+
                'StarStrings is a community English text pack, not made or endorsed by CIG. Close Star Citizen first.')!=QMessageBox.StandardButton.Yes:return
        self.w.run_job(lambda:starstrings.install_latest(DATA,force=True,extras=self.extras()),self.show)

    def check(self):
        self.w.run_job(lambda:starstrings.check(DATA)[0],self.show)

    def choose(self):
        path=QFileDialog.getExistingDirectory(self.w,'Choose the Star Citizen LIVE folder (or the StarCitizen folder above it)')
        if not path:return
        try:starstrings.set_option(DATA,'game_dir',path);self.show('StarStrings will use the chosen Star Citizen LIVE folder.')
        except (OSError,ValueError) as exc:self.show(str(exc) if isinstance(exc,ValueError) else f'Folder not saved ({type(exc).__name__}).')

    def restore(self):
        if QMessageBox.question(self.w,'Restore StarStrings backup','Put back the global.ini and user.cfg saved before the last StarStrings install?')!=QMessageBox.StandardButton.Yes:return
        def work():
            try:return starstrings.restore_latest(DATA)
            except (OSError,ValueError) as exc:return f'Restore failed: {exc if isinstance(exc,ValueError) else type(exc).__name__}.'
        self.w.run_job(work,self.show)

    def launch_check(self):
        """One check per start-up, opted in. Retries a few times if another job is busy, then gives up quietly."""
        if self.w.closing or not self.launch.isChecked():return
        auto=self.auto.isChecked()
        def work():
            report,release,update=starstrings.check(DATA)
            if update and release and auto and starstrings.load_state(DATA).get('installed'):return starstrings.install_latest(DATA,extras=self.extras())
            return report if update else ''
        if self.w.worker is not None or not self.w.run_job(work,self.launch_result):
            self.tries+=1
            if self.tries<LAUNCH_TRIES:QTimer.singleShot(LAUNCH_RETRY_MS,self.launch_check)

    def launch_result(self,text):
        if not text:
            self.notice.setText('StarStrings: up to date (checked at start-up).');return
        lines=text.splitlines()
        head=next((l for l in lines if l.startswith(HEADLINES)),lines[-1])
        self.notice.setText(head[:300])
        hint=' Diagnostics > Install / update StarStrings.' if 'release' in head and 'installed' not in head else ''
        self.w.output.appendPlainText(head[:300]+hint)
