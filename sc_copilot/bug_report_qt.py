"""Report bug dialog: describe the problem, preview the scrubbed bundle, save it to a file you choose."""
from pathlib import Path
from PySide6.QtWidgets import QCheckBox,QDialog,QFileDialog,QHBoxLayout,QLabel,QPlainTextEdit,QPushButton,QVBoxLayout
from . import bug_report,playtest


def collect(window,*,description='',step=None,include_chat=False,include_situation=False):
    """Gather the report from the running window. The passphrase is passed only so it can be redacted."""
    from .core import DATA
    from .release import diagnostic_report
    from .settings import load
    try:diagnostics=diagnostic_report(window.kb)
    except Exception as exc:diagnostics={'diagnostic_report_error':type(exc).__name__}
    try:settings=load(window.settings_path)
    except Exception:settings={}
    state=getattr(window,'live_state',None)
    extra={'pending_game_action':'yes' if getattr(getattr(window,'action_gate',None),'pending',None) else 'no',
           'game_actions_listed':str(len(getattr(window,'action_catalog',()) or ())),
           'glance_view':'on' if getattr(window,'glance_view_button',None) is not None and window.glance_view_button.isChecked() else 'off'}
    failure=getattr(window,'telemetry_failure',None)
    if failure:extra['last_telemetry_failure']=failure
    return bug_report.build(description=description,step=step,diagnostics=diagnostics,recorder=getattr(window,'bug_recorder',None),
                            live_status=getattr(state,'status',None),playtest_results=playtest.load(DATA/'playtest-results.json'),
                            settings=settings,diagnostics_text=window.diagnostics.toPlainText(),chat_text=window.output.toPlainText(),
                            include_chat=include_chat,include_situation=include_situation,data_dir=DATA,extra=extra,
                            passphrase=getattr(window,'telemetry_passphrase',None))


class ReportDialog(QDialog):
    def __init__(self,window,step=None,parent=None):
        super().__init__(parent or window)
        self.window=window;self.step=step if step in playtest.BY_ID else None;self.saved=None
        self.setWindowTitle('Report bug');self.resize(760,620)
        layout=QVBoxLayout(self)
        heading='What went wrong?'+(f' (play-test {self.step}: {playtest.BY_ID[self.step].title})' if self.step else '')
        layout.addWidget(QLabel(heading))
        self.description=QPlainTextEdit();self.description.setPlaceholderText('What you did, what you expected, and what happened instead.')
        self.description.setMaximumHeight(140);layout.addWidget(self.description)
        self.include_situation=QCheckBox('Include location, quantum travel and contract fields from recent telemetry')
        self.include_chat=QCheckBox('Include the last 40 lines of the Command deck (may contain your questions)')
        for box in (self.include_situation,self.include_chat):layout.addWidget(box)
        note=QLabel('Always left out: the telemetry passphrase, tokens, file paths, emails, your Windows user name and raw Game.log lines. '
                    'Preview shows exactly what will be saved.');note.setWordWrap(True);layout.addWidget(note)
        self.preview_box=QPlainTextEdit();self.preview_box.setReadOnly(True);layout.addWidget(self.preview_box,1)
        self.result=QLabel('');self.result.setWordWrap(True);layout.addWidget(self.result)
        row=QHBoxLayout();layout.addLayout(row)
        for label,slot in (('Preview',self.preview),('Save report…',self.save),('Close',self.reject)):
            b=QPushButton(label);b.clicked.connect(slot);row.addWidget(b)
        self.preview()

    def body(self):
        report=collect(self.window,description=self.description.toPlainText(),step=self.step,
                       include_chat=self.include_chat.isChecked(),include_situation=self.include_situation.isChecked())
        return bug_report.render(report,getattr(self.window,'telemetry_passphrase',None))

    def preview(self):
        try:self.preview_box.setPlainText(self.body());self.result.setText('')
        except ValueError as exc:self.preview_box.setPlainText('');self.result.setText(str(exc))

    def save(self,path=None):
        try:body=self.body()
        except ValueError as exc:self.result.setText(str(exc));return None
        self.preview_box.setPlainText(body)
        if path is None:
            path,_=QFileDialog.getSaveFileName(self,'Save bug report',str(Path.home()/bug_report.default_name()),'JSON (*.json)')
            if not path:return None
        try:self.saved=bug_report.save(body,path)
        except FileExistsError:self.result.setText('A file with that name already exists. Choose another name.');return None
        except OSError as exc:self.result.setText('Could not save the report ('+type(exc).__name__+').');return None
        self.result.setText('Saved '+self.saved.name+'. Attach it in the project thread or open it in a text editor to check it first.')
        return self.saved


def open_report(window,step=None):
    dialog=ReportDialog(window,step);dialog.show();return dialog
