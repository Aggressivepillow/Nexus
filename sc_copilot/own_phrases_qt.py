"""Window.phrases: the "Your own phrases" card in Settings > Commands, and using, teaching and forgetting phrases by voice or in the chat.
Rules are in own_phrases.py."""
from PySide6.QtWidgets import QLabel,QLineEdit,QPushButton,QSizePolicy,QWidget

from .own_phrases import DO,MAX_PHRASE,MAX_PHRASES,MAX_TEXT,Phrases,SAY,described,folded,listed,managing,meaning,teaching
from .sections_qt import heading
from .settings_qt import Flow,Fold
from .wheel_guard import PageComboBox

HELP=('A phrase stands for one thing you could also say in full, such as "turn off the lights" or "where can I refuel?", or for a line I say back. It counts only when you say '
      'exactly those words. You can also teach me by voice: "when I say going dark, turn off the lights", and "forget the phrase going dark". Ship actions still go through the '
      'game\'s official action list, one per phrase. Self-destruct, eject, emergency exit and jettison always have to be said in full.')
TITLE=70


class OwnPhrases:
    def __init__(self,owner,form,data_dir):
        self.owner=owner;self.book=Phrases(data_dir)
        form.addRow(heading('Your own phrases'))
        self.phrase=QLineEdit();self.phrase.setMaxLength(MAX_PHRASE);self.phrase.setPlaceholderText('For example: going dark');form.addRow('When I say',self.phrase)
        self.does=PageComboBox();self.does.addItem('do what this means',DO);self.does.addItem('say this back',SAY);form.addRow('Nexus should',self.does)
        self.text=QLineEdit();self.text.setMaxLength(MAX_TEXT);form.addRow('Words',self.text)
        self.save=QPushButton('Add phrase');form.addRow(self.save)
        self.status=QLabel('');self.status.setObjectName('quiet');self.status.setWordWrap(True);form.addRow(self.status)
        self.holder=QWidget();self.holder.setObjectName('cardButtons');policy=QSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Minimum);policy.setHeightForWidth(True);self.holder.setSizePolicy(policy)
        self.flow=Flow(self.holder);form.addRow(self.holder);form.addRow(Fold('How do phrases work?',HELP))
        self.does.currentIndexChanged.connect(lambda _:self.example());self.save.clicked.connect(self.add)
        for field in (self.phrase,self.text):field.returnPressed.connect(self.add)
        self.example();self.show()

    # The card -------------------------------------------------------------------------------------------------------
    def example(self):self.text.setPlaceholderText('For example: turn off the lights' if self.does.currentData()==DO else 'For example: Good hunting, Captain.')

    def show(self,note=None):
        while self.flow.count():widget=self.flow.takeAt(0).widget();widget.hide();widget.deleteLater()
        for item in self.book.items:
            text=described(item);chip=QPushButton((text if len(text)<=TITLE else text[:TITLE-1]+'\u2026')+'  \u00d7');chip.setProperty('chip',True)
            chip.setToolTip('Remove '+text);chip.setAccessibleName('Remove the phrase '+item['phrase']);chip.clicked.connect(lambda _=False,phrase=item['phrase']:self.remove(phrase));self.flow.addWidget(chip)
        self.holder.setVisible(bool(self.book.items));self.flow.invalidate();self.holder.updateGeometry()
        self.status.setText(note if note is not None else f'{len(self.book.items)} of {MAX_PHRASES}. Press one to remove it.' if self.book.items else 'No phrases yet.')

    def learn(self,phrase,does,text):
        """What to tell the player after saving, or why it was not saved."""
        owner=self.owner
        try:item=self.book.add(phrase,does,text,catalog=owner.action_catalog,bindings=owner.action_bindings,taken=self.taken)
        except ValueError as exc:return False,str(exc)
        except OSError as exc:return False,f'I could not save that phrase ({type(exc).__name__}).'
        self.show();return True,f'Saved. When you say "{item["phrase"]}", I '+(f'say "{item["text"]}"' if does==SAY else f'take it as "{item["text"]}"')+'.'

    def taken(self,phrase):
        crew=self.owner.crew
        return crew.called(phrase)[1] is not None or crew.parse(phrase) is not None

    def add(self):
        saved,note=self.learn(self.phrase.text(),self.does.currentData(),self.text.text())
        if saved:self.phrase.clear();self.text.clear();self.phrase.setFocus()
        self.status.setText(note)

    def remove(self,phrase):self.show(self.forget(phrase))

    def forget(self,phrase):
        try:found=self.book.remove(phrase)
        except OSError as exc:return f'I could not remove that phrase ({type(exc).__name__}). Try again in a moment.'
        self.show();return f'Forgotten: "{folded(phrase)}".' if found else f'You have no phrase "{folded(phrase)}".'

    # Said or typed --------------------------------------------------------------------------------------------------
    def expand(self,text):
        """What the player means: the saved sentence when text is one of their phrases, else text itself. A crew member's name stays in front."""
        if not self.book.items:return text
        crew=self.owner.crew;said,who=crew.address(text);item=self.book.find(said)
        if item is None or item['does']!=DO:return text
        self.owner.output.appendPlainText(f'Your phrase "{item["phrase"]}" means: {item["text"]}')
        return crew.named(who,item['text']) if said!=text else item['text']

    def wants(self,text):
        """An open microphone heard this, clearly: a line to say back, or something about the phrases themselves?"""
        if (item:=self.book.find(text)) is not None:return item['does']==SAY
        if managing(text) is not None:return True
        taught=teaching(text)
        if taught is None:return False
        phrase,does,rest=taught      # "when I say something, he never listens" is talk in the room
        return bool(folded(phrase)) and (does==SAY or meaning(rest,self.owner.action_catalog,self.owner.action_bindings) is not None)

    def command(self,text,spoken=False):
        """The reply when text is a line to say back, teaches a phrase, or lists or forgets them; else None."""
        if (item:=self.book.find(text)) is not None:return item['text'] if item['does']==SAY else None
        asked=managing(text)
        if asked is not None:return listed(self.book.items) if asked[0]=='list' else self.forget(asked[1])
        taught=teaching(text)
        return self.learn(*taught)[1] if taught is not None and (not spoken or self.wants(text)) else None      # "when I say something, he ..." is not for Nexus
