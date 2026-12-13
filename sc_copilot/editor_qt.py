"""Modal graphical loadout draft editor. All selections remain local."""
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QFormLayout,QComboBox,QLineEdit,QPushButton,QLabel,QPlainTextEdit)
from .editor import names, build_details, candidates, change
from .advanced import build_command


class LoadoutEditor(QDialog):
    def __init__(self,kb,parent=None):
        super().__init__(parent); self.kb=kb; self.rows=[]
        self.setWindowTitle('Ship loadout drafts'); self.resize(760,650)
        layout=QVBoxLayout(self); form=QFormLayout(); layout.addLayout(form)
        self.ship=QComboBox(); self.ship.setEditable(True); form.addRow('Snapshot ship',self.ship)
        self.draft=QLineEdit(); self.draft.setMaxLength(100); form.addRow('New draft name',self.draft)
        self.build=QComboBox(); self.port=QComboBox(); self.kind=QComboBox(); self.item=QComboBox()
        self.status=QLabel('Candidate substitutions only; verify complete fit in game.'); self.status.setWordWrap(True)
        self.result=QPlainTextEdit(); self.result.setReadOnly(True)
        def button(label,fn):
            b=QPushButton(label); b.clicked.connect(lambda:self.guard(fn)); form.addRow(b)
        button('Create stock-based draft',self.create)
        for label,field in [('Saved draft',self.build),('Editable leaf hardpoint',self.port),('Component type',self.kind),('Candidate component',self.item)]: form.addRow(label,field)
        button('Load selected draft / refresh hardpoints',self.load_build)
        button('Find compatible candidates',self.find_parts)
        button('Save selected substitution',self.save_part)
        button('Remove selected substitution',self.remove_part)
        button('Inspect complete draft',self.inspect)
        layout.addWidget(self.status); layout.addWidget(self.result)
        self.build.currentIndexChanged.connect(self.invalidate)
        self.port.currentIndexChanged.connect(self.select_port)
        self.kind.currentIndexChanged.connect(lambda _:self.item.clear())
        self.guard(self.refresh)
    def guard(self,fn):
        try: fn()
        except ValueError as exc: self.status.setText(str(exc))
        except Exception as exc: self.status.setText('Operation failed: '+type(exc).__name__)
    def refresh(self):
        ships,builds=names(self.kb); self.ship.clear(); self.ship.addItems(ships); self.build.clear(); self.build.addItems(builds)
    def invalidate(self,*_):
        self.rows=[]; self.port.clear(); self.kind.clear(); self.item.clear(); self.result.clear()
    def create(self):
        name=self.draft.text().strip(); self.status.setText(build_command(self.kb,'/build-create',[name,self.ship.currentText()]))
        self.refresh(); self.build.setCurrentText(name); self.load_build()
    def load_build(self):
        self.invalidate(); _,self.rows=build_details(self.kb,self.build.currentText())
        self.port.addItems([n for n,_,_ in self.rows]); self.select_port(); self.inspect()
    def select_port(self,*_):
        self.kind.clear(); self.item.clear(); name=self.port.currentText()
        for n,kinds,edit in self.rows:
            if n==name:
                self.kind.addItems(kinds)
                self.status.setText('Saved substitution: '+edit[1] if edit else 'Stock-based hardpoint; no substitution saved.')
                break
    def find_parts(self):
        self.item.clear(); self.item.addItems(candidates(self.kb,self.build.currentText(),self.port.currentText(),self.kind.currentText()))
        self.status.setText(f'{self.item.count()} candidates pass basic snapshot checks; no live fit guarantee.')
    def save_part(self):
        self.status.setText(change(self.kb,self.build.currentText(),self.port.currentText(),self.kind.currentText(),self.item.currentText())); self.load_build()
    def remove_part(self):
        self.status.setText(build_command(self.kb,'/build-remove',[self.build.currentText(),self.port.currentText()])); self.load_build()
    def inspect(self):
        self.result.setPlainText(build_command(self.kb,'/build-show',[self.build.currentText()]))
