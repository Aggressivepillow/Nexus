"""Report bug dialog: describe the problem, preview the scrubbed bundle, save it to the reports folder and the Desktop
(or to a file you choose with Save as)."""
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
           'game_log':str(getattr(getattr(getattr(window,'reactions',None),'reader',None),'status','not reading')),
           'injuries_heard':str(len(getattr(getattr(window,'reactions',None),'hurts',()) or ())),
           # The game's own ids, so a command that finds no action can be traced.
           'ship_command_actions':' '.join(sorted(a.name for a in getattr(window,'action_catalog',()) or () if any(w in a.name for w in ('countermeasure','scan_mode','power_set','engineering_assignment','flightready'))))[:500],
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
        for label,slot in (('Preview',self.preview),('Save report',lambda _=False:self.save_default()),
                           ('Save as…',lambda _=False:self.save_as()),('Close',self.reject)):
            b=QPushButton(label);b.clicked.connect(slot);row.addWidget(b)
        self.preview()

    def body(self):
        report=collect(self.window,description=self.description.toPlainText(),step=self.step,
                       include_chat=self.include_chat.isChecked(),include_situation=self.include_situation.isChecked())
        return bug_report.render(report,getattr(self.window,'telemetry_passphrase',None))

    def preview(self):
        try:self.preview_box.setPlainText(self.body());self.result.setText('')
        except ValueError as exc:self.preview_box.setPlainText('');self.result.setText(str(exc))

    def save_default(self,data_dir=None,desktop=None):
        """One click, no file dialog: save to DATA/reports and put a copy on the Windows Desktop."""
        from .core import DATA
        if desktop is None:
            from PySide6.QtCore import QStandardPaths
            desktop=QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DesktopLocation)  # follows OneDrive redirection
        name=bug_report.default_name();saved=self.save(Path(data_dir or DATA)/'reports'/name)
        if saved is None:return None
        try:
            if not desktop or not Path(desktop).is_dir():raise FileNotFoundError
            copy=bug_report.save(saved.read_text(encoding='utf-8'),Path(desktop)/name)
            self.result.setText(f'Saved {name} to your Desktop ({copy}) and to {saved.parent}. Attach it in the project thread.')
        except (OSError,ValueError) as exc:
            self.result.setText(f'Saved {saved} (Desktop copy not saved: {type(exc).__name__}). Attach it in the project thread.')
        return saved

    def save_as(self):
        path,_=QFileDialog.getSaveFileName(self,'Save bug report',str(Path.home()/bug_report.default_name()),'JSON (*.json)')
        return self.save(path) if path else None

    def save(self,path):
        try:body=self.body()
        except ValueError as exc:self.result.setText(str(exc));return None
        self.preview_box.setPlainText(body)
        try:self.saved=bug_report.save(body,path)
        except FileExistsError:self.result.setText('A file with that name already exists. Choose another name.');return None
        except OSError as exc:self.result.setText('Could not save the report ('+type(exc).__name__+').');return None
        self.result.setText('Saved '+self.saved.name+'. Attach it in the project thread or open it in a text editor to check it first.')
        return self.saved


def open_report(window,step=None):
    dialog=ReportDialog(window,step);dialog.show();return dialog
