"""Diagnostics > Patch-day helper dialog and the local new-build notice. Logic lives in patch_day.py."""
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QCheckBox, QDialog, QDialogButtonBox, QLabel, QMessageBox, QVBoxLayout
from . import patch_day
from .core import DATA

NOTICE_DELAY_MS=8000


class Dialog(QDialog):
    """Shows what each step will do and lets the user untick any of them. Nothing runs until Start."""
    def __init__(self,window):
        super().__init__(window);self.setWindowTitle('Patch-day helper');self.w=window
        text,self.root,self.found,installed=patch_day.plan(DATA)
        layout=QVBoxLayout(self)
        intro=QLabel('Run after a Star Citizen update. Close Star Citizen and the RSI Launcher first.');intro.setWordWrap(True);layout.addWidget(intro)
        self.summary=QLabel(text);self.summary.setWordWrap(True);layout.addWidget(self.summary)
        self.shaders=QCheckBox('Clear the Star Citizen shader cache (asks before deleting)')
        self.shaders.setChecked(bool(self.found));self.shaders.setEnabled(bool(self.found));layout.addWidget(self.shaders)
        self.starstrings=QCheckBox('Install / update StarStrings (internet, backs up first)')
        self.starstrings.setChecked(installed);layout.addWidget(self.starstrings)
        self.knowledge=QCheckBox('Refresh the knowledge database (internet, 5-10 minutes)')
        self.knowledge.setChecked(True);layout.addWidget(self.knowledge)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel);self.start=buttons.addButton('Start',QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.accepted.connect(self.accept);buttons.rejected.connect(self.reject);layout.addWidget(buttons)

    def steps(self):
        return [name for name,box in (('shaders',self.shaders),('starstrings',self.starstrings),('knowledge',self.knowledge)) if box.isChecked()]


def confirm_delete(window,found):
    """Separate, explicit yes before any file is deleted. Default is No."""
    names=', '.join(f['name'] for f in found[:6])+(' …' if len(found)>6 else '')
    return QMessageBox.question(window,'Delete shader cache?',
        f'{patch_day.shader_summary(found)}\n\nDelete these folders from %LOCALAPPDATA%\\Star Citizen?\n{names}\n\n'
        'Star Citizen rebuilds them on the next start. Nothing else is deleted.',
        QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)==QMessageBox.StandardButton.Yes


def open_helper(window,dialog_factory=Dialog,confirm=confirm_delete):
    dialog=dialog_factory(window)
    if dialog.exec()!=QDialog.DialogCode.Accepted:return False
    steps=dialog.steps()
    if not steps:window.diagnostics.setPlainText('Patch-day helper: no steps selected.');return False
    if 'shaders' in steps and not confirm(window,dialog.found):steps.remove('shaders')
    if not steps:window.diagnostics.setPlainText('Patch-day helper: nothing deleted, no steps run.');return False
    root,names=dialog.root,[f['name'] for f in dialog.found]
    def progress(line):
        if not window.closing:window.diagnostics.appendPlainText(line)
    window.diagnostics.setPlainText('')
    return window.run_job(lambda report:patch_day.run(DATA,steps,root=root,names=names,kb=window.kb,progress=report),
                          window.diagnostics.setPlainText,progress=progress,label='Patch-day helper')


def schedule_notice(window,delay=NOTICE_DELAY_MS):
    """Local check of build_manifest.id shortly after start-up; tells the Command deck when the game build changed."""
    def check():
        if window.closing:return
        try:build=patch_day.new_build(DATA)
        except (OSError,ValueError):return
        if build:window.output.appendPlainText(f'New Star Citizen build detected ({build}). After a patch, run Diagnostics > Patch-day helper.')
    QTimer.singleShot(delay,check)
    return check
