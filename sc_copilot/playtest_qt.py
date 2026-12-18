"""Play-test checklist window: a step list with Do/Expect, Pass/Fail/Skip buttons, a note, and Report bug for the step."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog,QHBoxLayout,QLabel,QLineEdit,QListWidget,QListWidgetItem,QPushButton,QVBoxLayout,QMessageBox
from . import playtest

MARKS={'pass':'PASS','fail':'FAIL','skip':'SKIP','not_run':'    '}


class PlaytestDialog(QDialog):
    def __init__(self,window,path,parent=None):
        super().__init__(parent or window)
        self.window=window;self.path=path;self.results=playtest.load(path)
        self.setWindowTitle('Play-test checklist');self.resize(900,560)
        outer=QHBoxLayout(self)
        self.steps=QListWidget();self.steps.setMinimumWidth(330);outer.addWidget(self.steps)
        right=QVBoxLayout();outer.addLayout(right,1)
        self.title=QLabel('');self.title.setStyleSheet('font-size:18px; font-weight:bold;');self.title.setWordWrap(True);right.addWidget(self.title)
        self.do=QLabel('');self.expect=QLabel('')
        for label,widget in (('Do',self.do),('Expect',self.expect)):
            heading=QLabel(label);heading.setStyleSheet('font-weight:bold;');right.addWidget(heading)
            widget.setWordWrap(True);widget.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse);right.addWidget(widget)
        self.note=QLineEdit();self.note.setMaxLength(playtest.NOTE_LIMIT);self.note.setPlaceholderText('Optional note: what you saw')
        right.addWidget(self.note)
        row=QHBoxLayout();right.addLayout(row)
        for label,status in (('Pass','pass'),('Fail','fail'),('Skip','skip'),('Clear','not_run')):
            b=QPushButton(label);b.clicked.connect(lambda _=False,s=status:self.mark(s));row.addWidget(b)
        report=QPushButton('Report bug for this step');report.clicked.connect(self.report);right.addWidget(report)
        right.addStretch(1)
        self.summary=QLabel('');self.summary.setWordWrap(True);right.addWidget(self.summary)
        reset=QPushButton('Start over (clear all results)');reset.clicked.connect(self.reset);right.addWidget(reset)
        self.steps.currentRowChanged.connect(self.show_step)
        self.refresh();upcoming=playtest.next_step(self.results)
        self.steps.setCurrentRow(playtest.IDS.index(upcoming.id) if upcoming else 0)

    def refresh(self):
        current=max(0,self.steps.currentRow());self.steps.blockSignals(True);self.steps.clear()
        for step in playtest.STEPS:
            status=self.results.get(step.id,{}).get('status','not_run')
            item=QListWidgetItem(f'{MARKS[status]}  {step.id}  {step.title}');item.setData(Qt.ItemDataRole.UserRole,step.id)
            item.setToolTip(step.phase);self.steps.addItem(item)
        self.steps.setCurrentRow(current);self.steps.blockSignals(False)
        tally=playtest.counts(self.results)
        self.summary.setText(f"{tally['pass']} pass · {tally['fail']} fail · {tally['skip']} skipped · {tally['not_run']} not run")
        self.show_step(self.steps.currentRow())

    def current(self):
        row=self.steps.currentRow()
        return playtest.STEPS[row] if 0<=row<len(playtest.STEPS) else None

    def show_step(self,row):
        if not 0<=row<len(playtest.STEPS):return
        step=playtest.STEPS[row];saved=self.results.get(step.id,{})
        self.title.setText(f'{step.id} · {step.phase} · {step.title}');self.do.setText(step.do);self.expect.setText(step.expect)
        self.note.setText(saved.get('note',''))

    def mark(self,status):
        step=self.current()
        if step is None:return
        try:self.results=playtest.record(self.path,step.id,status,self.note.text())
        except OSError as exc:self.summary.setText('Could not save the result ('+type(exc).__name__+').');return
        upcoming=playtest.next_step(self.results,step.id) if status!='not_run' else step
        self.refresh()
        if upcoming is not None:self.steps.setCurrentRow(playtest.IDS.index(upcoming.id))
        if status=='fail':self.summary.setText(self.summary.text()+' · Press Report bug for this step to send the details.')

    def report(self):
        from .bug_report_qt import open_report
        step=self.current();self.bug_dialog=open_report(self.window,step.id if step else None)

    def reset(self,confirm=True):
        if confirm and QMessageBox.question(self,'Start over','Clear every play-test result?')!=QMessageBox.StandardButton.Yes:return
        playtest.reset(self.path);self.results={};self.refresh();self.steps.setCurrentRow(0)


def open_playtest(window):
    from .core import DATA
    dialog=PlaytestDialog(window,DATA/'playtest-results.json');dialog.show();return dialog
