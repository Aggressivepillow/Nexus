"""Settings > Character > Write your own character. Rules, storage and prompt text are in own_character.py."""
import sqlite3

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QComboBox,QDialog,QFrame,QHBoxLayout,QLabel,QLineEdit,QPlainTextEdit,QPushButton,QScrollArea,QVBoxLayout,QWidget

from .settings_qt import QuietLabel
from .own_character import DEFAULT_MANNER,EXAMPLE,LIMITS,MANNERS,clean,pack,save
from .persona_lines import Voice


class CharacterEditor(QDialog):
    saved=Signal(object)

    def __init__(self,kb,character=None,speak=None,parent=None):
        super().__init__(parent);self.kb=kb;self.speak=speak;self.greeting=0
        self.setWindowTitle('Write your own character');self.resize(720,800)
        outer=QVBoxLayout(self);area=QScrollArea();area.setWidgetResizable(True);area.setFrameShape(QFrame.Shape.NoFrame);outer.addWidget(area)
        page=QWidget();layout=QVBoxLayout(page);area.setWidget(page)
        layout.addWidget(self.note('Write who your co-pilot is, as if you were telling them: "You were the flight computer of...". '
                                   'Facts, numbers and warnings stay the same whoever is speaking, and the voice stays the one you picked in Settings > Voice.'))
        self.name=QLineEdit();self.name.setMaxLength(LIMITS['name']);self.name.setPlaceholderText('For example Aurora')
        self.attitude=QPlainTextEdit();self.attitude.setPlaceholderText('How they talk and treat you, for example: dry, precise, quietly loyal');self.attitude.setFixedHeight(84)
        self.backstory=QPlainTextEdit();self.backstory.setPlaceholderText('Where they come from and what they have been through');self.backstory.setFixedHeight(150)
        for field in (self.attitude,self.backstory):field.setTabChangesFocus(True)
        self.manner=QComboBox()
        for key,(label,_,_) in MANNERS.items():self.manner.addItem(label,key)
        self.attitude_count=QLabel();self.backstory_count=QLabel()
        for label,field in ((QLabel('Name'),self.name),(self.attitude_count,self.attitude),(self.backstory_count,self.backstory),
                            (self.note('Quick replies (short instant lines, such as after a ship action)'),self.manner)):
            label.setBuddy(field);layout.addWidget(label);layout.addWidget(field)
        self.preview=self.note('');layout.addWidget(self.preview)
        layout.addWidget(self.note('Everything else is written by your local AI from the attitude and backstory. In Light performance, everyday answers use '
                                   'the attitude and the start of the backstory; ask "what\'s your story?" and they use all of it.'))
        layout.addStretch(1)
        self.status=QuietLabel();self.status.setWordWrap(True);outer.addWidget(self.status)
        row=QHBoxLayout();outer.addLayout(row)
        self.buttons={}
        for label,fn in (('Save and use',self.store),('Hear a greeting',self.hear),('Fill in an example',self.example),('Close',self.close)):
            b=QPushButton(label);b.setAutoDefault(False);b.clicked.connect(lambda _=False,f=fn:f());row.addWidget(b);self.buttons[label]=b
        self.buttons['Save and use'].setProperty('primary',True);self.buttons['Hear a greeting'].setEnabled(speak is not None)
        self.name.textChanged.connect(self.refresh);self.manner.currentIndexChanged.connect(self.refresh)
        self.attitude.textChanged.connect(self.refresh);self.backstory.textChanged.connect(self.refresh)
        self.fill(character or {'manner':DEFAULT_MANNER});self.original=self.values()

    @staticmethod
    def note(text):
        label=QLabel(text);label.setWordWrap(True);return label

    def fill(self,values):
        self.name.setText(values.get('name',''));self.attitude.setPlainText(values.get('attitude',''));self.backstory.setPlainText(values.get('backstory',''))
        self.manner.setCurrentIndex(max(0,self.manner.findData(values.get('manner'))));self.refresh()

    def values(self):
        return {'name':self.name.text(),'attitude':self.attitude.toPlainText(),'backstory':self.backstory.toPlainText(),'manner':self.manner.currentData()}

    def refresh(self,*_):
        for key,field,label in (('attitude',self.attitude,self.attitude_count),('backstory',self.backstory,self.backstory_count)):
            used=len(' '.join(field.toPlainText().split()));label.setText(f'{key.title()} ({used} of {LIMITS[key]} characters)'+(': shorten it to save' if used>LIMITS[key] else ''))
        lines=Voice('balanced','',pack(clean({'name':'Preview','manner':self.manner.currentData()})))
        self.preview.setText('Sounds like: "'+lines.action_sent('v_shield_raise_level_front')+'" or "'+lines.wrap('Home is Area18.','note')+'"')

    def example(self):
        current=self.values()
        if any(current[k].strip() for k in LIMITS) and current!=self.original:
            self.status.setText('You have unsaved writing here. Clear it first if you want the example instead.');return
        self.fill(EXAMPLE);self.original=self.values();self.status.setText('This is only an example. Change anything you like, then press Save and use.')

    def checked(self):
        from .crew_members import folded,load
        try:character=clean(self.values());taken=next((m for m in load(self.kb) if folded(m.name)==folded(character['name'])),None)
        except ValueError as exc:self.status.setText(str(exc));return None
        except sqlite3.Error:return character
        if taken:self.status.setText(f'{taken.name} is already on your crew. Pick another name, so it is clear who you mean.');return None
        return character

    def hear(self):
        character=self.checked()
        if character is None:return
        ready=pack(character);lines=(ready.greeting,)+ready.greetings
        self.speak(lines[self.greeting%len(lines)]);self.greeting+=1

    def store(self):
        character=self.checked()
        if character is None:return
        try:character=save(self.kb,character)
        except sqlite3.Error as exc:self.status.setText('Not saved ('+type(exc).__name__+'). Try again.');return
        self.original=self.values();self.status.setText(f"Saved. {character['name']} is your co-pilot now.");self.saved.emit(character)

    def reject(self):
        """Close or Escape: the first press warns when there is unsaved writing."""
        if self.values()!=self.original and not getattr(self,'warned',False):
            self.warned=True;self.status.setText('Not saved yet. Press Save and use to keep it, or close again to throw it away.');return
        super().reject()

    def closeEvent(self,event):
        if self.values()!=self.original and not getattr(self,'warned',False):self.reject();event.ignore();return
        super().closeEvent(event)
