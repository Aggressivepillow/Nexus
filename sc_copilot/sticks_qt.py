"""Flight sticks window: which stick is js1/js2, swap check and fixes. Logic lives in sticks.py; nothing is sent to the game."""
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton,
                               QVBoxLayout, QWidget)
from . import keybinds, sticks
from .core import DATA
from .theme import COLORS

HINT=('How it works: Star Citizen numbers sticks js1 and js2 in the order Windows lists them, and your bindings follow '
      'the number. Nexus reads your exported layout and the game\'s active profile (actionmaps.xml) to see which stick '
      'has which number. The game updates actionmaps.xml itself, so after plugging sticks in or out, start the game once '
      'and press Reload. If both sticks show the same name, give each its own name or product id in the maker\'s tool '
      '(VKBDevCfg for VKB) and export your controls again.')
INK={'ok':'ok','swapped':'critical','same':'caution'}      # names in theme.COLORS; anything else is quiet


class SticksWindow(QWidget):
    def __init__(self,window):
        super().__init__(window,Qt.WindowType.Window)
        self.w=window;self.report=None
        self.setWindowTitle('Nexus - flight sticks');self.resize(900,640)
        layout=QVBoxLayout(self)
        self.headline=QLabel('');self.headline.setWordWrap(True);layout.addWidget(self.headline)
        pick=QHBoxLayout();layout.addLayout(pick)
        pick.addWidget(QLabel('Left stick'));self.left=QComboBox();pick.addWidget(self.left,1)
        pick.addWidget(QLabel('should be'));self.left_js=QComboBox()
        for label,value in (('as in my layout',0),('js1',1),('js2',2)):self.left_js.addItem(label,value)
        pick.addWidget(self.left_js)
        self.left.activated.connect(self.save_choice);self.left_js.activated.connect(self.save_choice)
        self.text=QPlainTextEdit();self.text.setReadOnly(True);layout.addWidget(self.text,1)
        row=QHBoxLayout();layout.addLayout(row)
        for label,fn in (('Reload',self.refresh),('Copy console fix',self.copy_fix),('Save corrected layout copy...',self.save_copy),
                         ('Choose layout file',self.choose_layout)):
            b=QPushButton(label);b.clicked.connect(fn);row.addWidget(b);setattr(self,'button_'+label.split()[0].casefold(),b)
        self.notify=QCheckBox('Tell me when my sticks look swapped');row.addWidget(self.notify)
        self.notify.setChecked(sticks.load_state(DATA).get('notify',True));self.notify.toggled.connect(self.save_notify)
        note=QLabel(HINT);note.setWordWrap(True);layout.addWidget(note)
        self.status=QLabel('Read-only: Nexus never presses keys or changes game settings.');self.status.setWordWrap(True);layout.addWidget(self.status)
        self.refresh()

    def refresh(self):
        self.report=report=sticks.build(DATA)
        c=report.check;state=sticks.load_state(DATA)
        color=COLORS[INK.get(c.status,'muted')]
        self.headline.setText(f'<span style="font-size:18px; color:{color}"><b>{sticks.STATUS_TEXT.get(c.status,c.status)}</b></span>')
        self.text.setPlainText(sticks.render(report))
        self.left.clear();self.left.addItem('From the stick names',''); seen=set()
        for s in c.active+c.layout:
            if s.key in seen:continue
            seen.add(s.key);self.left.addItem(f'{s.name or "unnamed"} [{s.vid or "?"}:{s.pid or "?"}]',s.key)
        i=self.left.findData(state.get('left_key',''));self.left.setCurrentIndex(max(0,i))
        i=self.left_js.findData(state.get('left_js',0));self.left_js.setCurrentIndex(max(0,i))
        self.button_save.setEnabled(report.layout_path is not None and len(c.layout)>=2)
        self.button_copy.setEnabled(c.swapped)
        return report

    def save_choice(self,*_):
        try:sticks.save_state(DATA,left_key=self.left.currentData() or '',left_js=int(self.left_js.currentData() or 0))
        except (OSError,ValueError) as exc:self.status.setText(f'Not saved ({type(exc).__name__}).');return
        self.refresh()

    def save_notify(self,on):
        try:sticks.save_state(DATA,notify=bool(on))
        except (OSError,ValueError) as exc:self.status.setText(f'Not saved ({type(exc).__name__}).')

    def copy_fix(self):
        fix=sticks.console_fix(self.report.check.swap if self.report else ())
        QApplication.clipboard().setText(fix)
        self.status.setText(f'Copied "{fix}". In the game press ~ (in the Universe or Arena Commander), paste or type it, press Enter.')

    def save_copy(self):
        report=self.report or self.refresh()
        if report.layout_path is None:return
        a,b=report.check.swap or (1,2)
        try:
            with open(report.layout_path,'rb') as fh:raw=fh.read(keybinds.MAX_XML+1)
            fixed=sticks.swap_layout(raw,a,b)
        except (OSError,ValueError) as exc:
            self.status.setText(str(exc) if isinstance(exc,ValueError) else f'Layout not read ({type(exc).__name__}).');return
        folder=sticks.mappings_dir(keybinds.game_dir(DATA)) or Path(report.layout_path).parent
        path,_=QFileDialog.getSaveFileName(self,f'Save a copy with js{a} and js{b} swapped',str(Path(folder)/sticks.copy_name(report.layout_path)),'XML (*.xml)')
        if not path:return
        try:dest=sticks.save_copy(fixed,path)
        except FileExistsError:self.status.setText('That file already exists. Nexus never overwrites a file; choose a new name.');return
        except (OSError,ValueError) as exc:self.status.setText(str(exc) if isinstance(exc,ValueError) else f'Not saved ({type(exc).__name__}).');return
        self.status.setText(f'Saved {dest.name}. In the game: Options > Keybindings > Advanced Controls Customization > Control Profiles, '
                            'load it, then check one stick input before flying.')

    def choose_layout(self):
        start=sticks.mappings_dir(keybinds.game_dir(DATA))
        path,_=QFileDialog.getOpenFileName(self,'Choose your exported Star Citizen layout',str(start) if start else '','XML (*.xml)')
        if not path:return
        try:keybinds.set_option(DATA,'file',path)
        except (OSError,ValueError) as exc:self.status.setText(str(exc) if isinstance(exc,ValueError) else f'Not saved ({type(exc).__name__}).');return
        self.refresh()


def open_sticks(window):
    existing=getattr(window,'sticks_window',None)
    if existing is None:
        existing=SticksWindow(window);window.sticks_window=existing
    existing.show();existing.raise_();existing.activateWindow();existing.refresh()
    return existing
