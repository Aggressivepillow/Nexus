"""Settings > Star Citizen > How names are said: edit the player's pronunciations.txt and hear a name. Logic in pronunciations.py."""
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QDialog,QVBoxLayout,QHBoxLayout,QPushButton,QLabel,QPlainTextEdit
from .pronunciations import read,save,MAX_BYTES,NAME


class PronunciationEditor(QDialog):
    def __init__(self,data_dir,speak=None,parent=None):
        super().__init__(parent);self.data_dir=data_dir;self.speak=speak
        self.setWindowTitle('Pronunciations');self.resize(620,520)
        layout=QVBoxLayout(self)
        note=QLabel('One name per line: Name = how it sounds. Use hyphens between syllables and CAPITALS for the stressed one, '
                    'for example Quantanium = kwon-TAY-nee-um. Your lines win over the built-in names and work with every voice; '
                    'phonemes between slashes work with Kokoro only.');note.setWordWrap(True);layout.addWidget(note)
        self.text=QPlainTextEdit();layout.addWidget(self.text)
        self.status=QLabel('');self.status.setWordWrap(True);layout.addWidget(self.status)
        row=QHBoxLayout();layout.addLayout(row)
        for label,fn in (('Save',self.save),('Hear this line',self.hear),('Close',self.close)):
            b=QPushButton(label);b.clicked.connect(fn);row.addWidget(b)
        self.locked=False
        try:self.text.setPlainText(read(data_dir))
        except OSError:
            self.locked=True;self.text.setReadOnly(True)
            self.status.setText('Your list is in use by another program, so it can\'t be edited now. Close that program and open this window again.')
        row.itemAt(0).widget().setEnabled(not self.locked)
        self.hear_button=row.itemAt(1).widget();self.hear_button.setEnabled(speak is not None and not self.locked)

    def save(self):
        if self.locked:return False
        text=self.text.toPlainText()
        if len(text.encode('utf-8'))>MAX_BYTES:self.status.setText(f'The list is over {MAX_BYTES//1000} KB.');return False
        try:problems=save(self.data_dir,text)
        except OSError as exc:self.status.setText('Could not save the list ('+type(exc).__name__+').');return False
        if problems:
            self.status.setText('Not saved. '+' '.join(f'Line {n}: {why}' for n,why in problems[:5])+(' ...' if len(problems)>5 else ''))
            line,_=problems[0]
            if line>0:
                cursor=self.text.textCursor();cursor.movePosition(QTextCursor.MoveOperation.Start)
                cursor.movePosition(QTextCursor.MoveOperation.Down,QTextCursor.MoveMode.MoveAnchor,line-1);self.text.setTextCursor(cursor)
            return False
        self.status.setText('Saved. New names are used from the next sentence Nexus speaks.');return True

    def current_name(self):
        line=self.text.textCursor().block().text().split('#',1)[0]
        name=line.partition('=')[0].strip()
        return name if NAME.fullmatch(name) else ''

    def hear(self):
        name=self.current_name()
        if not name:self.status.setText('Put the cursor on a line with a name first.');return
        if self.save() and self.speak:self.speak(f'{name}. Setting course for {name}.')
