"""A field that takes the next key you press as its value. Which keys are allowed is decided in hotkey.py."""
from PySide6.QtCore import Qt,Signal
from PySide6.QtWidgets import QHBoxLayout,QLabel,QPushButton,QSizePolicy,QVBoxLayout,QWidget

from .hotkey import clean,parse

K=Qt.Key
NAMES={**{getattr(K,f'Key_F{n}'):f'F{n}' for n in range(1,25)},**{getattr(K,'Key_'+c):c for c in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'},
       K.Key_Pause:'Pause',K.Key_ScrollLock:'Scroll Lock',K.Key_Insert:'Insert',K.Key_Home:'Home',K.Key_End:'End',K.Key_PageUp:'Page Up',K.Key_PageDown:'Page Down',
       K.Key_Space:'Space',K.Key_Left:'Left',K.Key_Up:'Up',K.Key_Right:'Right',K.Key_Down:'Down'}
HELD=(K.Key_Control,K.Key_Shift,K.Key_Alt,K.Key_AltGr,K.Key_Meta)


def combo(event):
    """"Ctrl+F9" for a key press, None while only Ctrl, Alt or Shift is down."""
    if event.key() in HELD:return None
    mods=event.modifiers();held=[name for name,flag in (('Ctrl',Qt.KeyboardModifier.ControlModifier),('Alt',Qt.KeyboardModifier.AltModifier),('Shift',Qt.KeyboardModifier.ShiftModifier)) if mods&flag]
    code=event.nativeVirtualKey()      # Shift+1 arrives as "!", so digits come from the key itself
    key=chr(code) if 0x30<=code<=0x39 else NAMES.get(K(event.key()) if event.key() in {k.value for k in NAMES} else None,'?')
    return '+'.join([*held,key])


class Catcher(QPushButton):
    pressed_key=Signal(str);left=Signal()
    def __init__(self):super().__init__();self.setAutoDefault(False);self.setCheckable(True)
    def event(self,event):
        # Shortcuts such as Ctrl+G must reach this button while it waits, not the window.
        if event.type()==event.Type.ShortcutOverride and self.isChecked():event.accept();return True
        return super().event(event)
    def keyPressEvent(self,event):
        if not self.isChecked():return super().keyPressEvent(event)
        if event.key()==K.Key_Escape:self.left.emit();return
        text=combo(event)
        if text is not None:self.pressed_key.emit(text)
    def focusOutEvent(self,event):self.left.emit();super().focusOutEvent(event)


class KeyField(QWidget):
    """Press the button, then the key. `picked` carries the new key, '' when it is cleared."""
    picked=Signal(str)
    def __init__(self,key,empty=False):
        super().__init__();self.key=key;self.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Preferred)
        column=QVBoxLayout(self);column.setContentsMargins(0,0,0,0);column.setSpacing(4);row=QHBoxLayout();row.setSpacing(8);column.addLayout(row)
        self.button=Catcher();self.button.toggled.connect(self.wait);self.button.left.connect(lambda:self.button.setChecked(False));self.button.pressed_key.connect(self.take);row.addWidget(self.button,1)
        self.clear=QPushButton('Clear');self.clear.setAutoDefault(False);self.clear.setVisible(empty);self.clear.clicked.connect(lambda:self.choose(''));row.addWidget(self.clear)
        self.note=QLabel('');self.note.setObjectName('quiet');self.note.setWordWrap(True);self.note.hide();column.addWidget(self.note);self.show_key(key)
    def setAccessibleName(self,name):super().setAccessibleName(name);self.button.setAccessibleName(name)
    def show_key(self,key):self.key=key;self.button.setText(key or 'None: click to choose');self.clear.setEnabled(bool(key))
    def wait(self,on):
        self.button.setText('Press a key (Esc to keep it)' if on else self.key or 'None: click to choose');self.say('')
        if on:self.button.setFocus()
    def say(self,text):self.note.setText(text);self.note.setVisible(bool(text))
    def take(self,text):
        try:parse(text)
        except ValueError as exc:self.say(str(exc));return      # stay ready for another key
        self.button.setChecked(False);self.choose(clean(text))
    def choose(self,key):
        if key!=self.key:self.show_key(key);self.picked.emit(key)
