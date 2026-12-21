"""Play-test checklist window: a step list with Do/Expect, Pass/Fail/Skip buttons, a note, Report bug for the step,
voice timings for voice steps and Export report."""
import time
from pathlib import Path
from PySide6.QtCore import Qt,QTimer
from PySide6.QtWidgets import QApplication,QComboBox,QDialog,QHBoxLayout,QLabel,QLineEdit,QListWidget,QListWidgetItem,QPushButton,QVBoxLayout,QMessageBox
from . import playtest,voice_latency

MARKS={'pass':'PASS','fail':'FAIL','skip':'SKIP','not_run':'    ','retest':'RETEST'}
FILTERS=(('All steps','all'),('Still to do (not run or re-test)','todo'),('New features only (P37 onwards)','new'))


class PlaytestDialog(QDialog):
    def __init__(self,window,path,parent=None,reports_dir=None,desktop=None):
        super().__init__(parent or window)
        self.window=window;self.path=path;self.results=playtest.load(path);self.shown_at=time.monotonic()
        self.reports_dir=reports_dir;self.desktop=desktop;self.exported=None
        self.setWindowTitle('Play-test checklist');self.resize(940,600)
        outer=QHBoxLayout(self)
        left=QVBoxLayout();outer.addLayout(left)
        self.filter=QComboBox()
        for label,key in FILTERS:self.filter.addItem('Show: '+label,key)
        left.addWidget(self.filter)
        self.steps=QListWidget();self.steps.setMinimumWidth(340);left.addWidget(self.steps,1)
        right=QVBoxLayout();outer.addLayout(right,1)
        self.title=QLabel('');self.title.setStyleSheet('font-size:18px; font-weight:bold;');self.title.setWordWrap(True);right.addWidget(self.title)
        self.do=QLabel('');self.expect=QLabel('')
        for label,widget in (('Do',self.do),('Expect',self.expect)):
            heading=QLabel(label);heading.setStyleSheet('font-weight:bold;');right.addWidget(heading)
            widget.setWordWrap(True);widget.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse);right.addWidget(widget)
        self.timing=QLabel('');self.timing.setWordWrap(True);right.addWidget(self.timing)
        self.note=QLineEdit();self.note.setMaxLength(playtest.NOTE_LIMIT);self.note.setPlaceholderText('Optional note: what you saw')
        right.addWidget(self.note)
        row=QHBoxLayout();right.addLayout(row)
        for label,status in (('Pass','pass'),('Fail','fail'),('Skip','skip'),('Clear','not_run')):
            b=QPushButton(label);b.clicked.connect(lambda _=False,s=status:self.mark(s));row.addWidget(b)
        report=QPushButton('Report bug for this step');report.clicked.connect(self.report);right.addWidget(report)
        right.addStretch(1)
        self.summary=QLabel('');self.summary.setWordWrap(True);right.addWidget(self.summary)
        self.export_result=QLabel('');self.export_result.setWordWrap(True);self.export_result.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        right.addWidget(self.export_result)
        bottom=QHBoxLayout();right.addLayout(bottom)
        export=QPushButton('Export report (save + copy)');export.setToolTip('Saves a Markdown report to the reports folder and your Desktop and copies it to paste in the project thread.')
        export.clicked.connect(self.export);bottom.addWidget(export)
        reset=QPushButton('Start over (clear all results)');reset.clicked.connect(self.reset);bottom.addWidget(reset)
        self.steps.currentRowChanged.connect(self.show_step);self.filter.currentIndexChanged.connect(self.apply_filter)
        # Voice steps: refresh the timings seen so far while the step is open (memory only, no I/O).
        self.timer=QTimer(self);self.timer.setInterval(2000);self.timer.timeout.connect(self.show_timing);self.timer.start()
        self.refresh();upcoming=playtest.next_step(self.results)
        self.steps.setCurrentRow(playtest.IDS.index(upcoming.id) if upcoming else 0)

    def visible_ids(self):
        key=self.filter.currentData()
        if key=='todo':return {s.id for s in playtest.STEPS if playtest.pending(self.results,s.id)}
        if key=='new':return {s.id for s in playtest.STEPS if s.phase.startswith('New')}
        return set(playtest.IDS)

    def refresh(self):
        current=max(0,self.steps.currentRow());self.steps.blockSignals(True);self.steps.clear()
        for step in playtest.STEPS:
            row=self.results.get(step.id,{});status='retest' if playtest.needs_retest(step.id,row) else row.get('status','not_run')
            item=QListWidgetItem(f'{MARKS[status]:6}  {step.id}  {step.title}'+(' (voice)' if step.voice else ''));item.setData(Qt.ItemDataRole.UserRole,step.id)
            item.setToolTip(step.phase+(' · recorded on Nexus '+row['build'] if row.get('build') else ''));self.steps.addItem(item)
        self.steps.setCurrentRow(current);self.steps.blockSignals(False)
        self.apply_filter()
        tally=playtest.counts(self.results);again=playtest.retests(self.results)
        self.summary.setText(f"{tally['pass']} pass · {tally['fail']} fail · {tally['skip']} skipped · {tally['not_run']} not run"+(f' · {len(again)} to re-test' if again else ''))
        self.show_step(self.steps.currentRow())

    def apply_filter(self,_=None):
        """Hide steps outside the chosen filter; if the current step is hidden, move to the next one to do."""
        shown=self.visible_ids()
        for row,step in enumerate(playtest.STEPS):self.steps.item(row).setHidden(step.id not in shown)
        step=self.current()
        if step is not None and step.id in shown:return
        upcoming=playtest.next_step(self.results,only=shown) or next((s for s in playtest.STEPS if s.id in shown),None)
        if upcoming is not None:self.steps.setCurrentRow(playtest.IDS.index(upcoming.id))

    def current(self):
        row=self.steps.currentRow()
        return playtest.STEPS[row] if 0<=row<len(playtest.STEPS) else None

    def show_step(self,row):
        if not 0<=row<len(playtest.STEPS):return
        step=playtest.STEPS[row];saved=self.results.get(step.id,{});self.shown_at=time.monotonic()
        retest=' · fixed since your last test: run it again' if playtest.needs_retest(step.id,saved) else ''
        self.title.setText(f'{step.id} · {step.phase} · {step.title}{retest}');self.do.setText(step.do);self.expect.setText(step.expect)
        self.note.setText(saved.get('note',''));self.show_timing()

    def step_timing(self):
        return voice_latency.brief(voice_latency.since(self.shown_at))

    def show_timing(self):
        step=self.current()
        if step is None or not step.voice:self.timing.setText('');return
        saved=self.results.get(step.id,{}).get('timing','');now=self.step_timing()
        text='Voice timings while this step is open: '+(now or 'none yet (speak in co-pilot mode; they are saved with your result).')
        self.timing.setText(text+('\nSaved last time: '+saved if saved else ''))

    def mark(self,status):
        step=self.current()
        if step is None:return
        timing=self.step_timing() if step.voice else ''
        try:self.results=playtest.record(self.path,step.id,status,self.note.text(),timing or self.results.get(step.id,{}).get('timing',''))
        except OSError as exc:self.summary.setText('Could not save the result ('+type(exc).__name__+').');return
        upcoming=playtest.next_step(self.results,step.id,self.visible_ids()) if status!='not_run' else step
        self.refresh()
        if upcoming is not None:self.steps.setCurrentRow(playtest.IDS.index(upcoming.id))
        if status=='fail':self.summary.setText(self.summary.text()+' · Press Report bug for this step to send the details.')

    def report(self):
        from .bug_report_qt import open_report
        step=self.current();self.bug_dialog=open_report(self.window,step.id if step else None)

    def export(self):
        """Save the scrubbed Markdown report to DATA/reports and the Desktop, and copy it to the clipboard."""
        from . import bug_report
        from .core import DATA
        secrets=bug_report.known_secrets(getattr(self.window,'telemetry_passphrase',None))
        try:body=playtest.report(self.results,voice_latency.report() if voice_latency.HISTORY else '',secrets)
        except ValueError as exc:self.export_result.setText(str(exc));return None
        name=playtest.report_name()
        try:saved=bug_report.save(body,Path(self.reports_dir or DATA/'reports')/name)
        except OSError as exc:self.export_result.setText('Could not save the report ('+type(exc).__name__+').');return None
        QApplication.clipboard().setText(body);text=f'Saved {saved.name} and copied it: paste it in the project thread.'
        desktop=self.desktop
        if desktop is None:
            from PySide6.QtCore import QStandardPaths
            desktop=QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DesktopLocation)  # follows OneDrive redirection
        try:
            if not desktop or not Path(desktop).is_dir():raise FileNotFoundError
            bug_report.save(body,Path(desktop)/name);text+=' A copy is on your Desktop.'
        except OSError as exc:text+=f' (Desktop copy not saved: {type(exc).__name__}.)'
        self.export_result.setText(text);self.exported=saved;return saved

    def reset(self,confirm=True):
        if confirm and QMessageBox.question(self,'Start over','Clear every play-test result?')!=QMessageBox.StandardButton.Yes:return
        playtest.reset(self.path);self.results={};self.refresh();self.steps.setCurrentRow(0)

    def closeEvent(self,event):
        self.timer.stop();super().closeEvent(event)


def open_playtest(window):
    from .core import DATA
    dialog=PlaytestDialog(window,DATA/'playtest-results.json');dialog.show();return dialog
