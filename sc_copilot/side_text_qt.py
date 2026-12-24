"""The text panel at the side: the chat on the Command deck and the results on Diagnostics and Knowledge.

Owner request 2026-12-23: each tab's main screen fills the window, and the text shows when wanted. Hidden, the question
box stays along the bottom of the Command deck. It opens by itself only when the text is what was asked for (a typed
question, a button whose result is written there, an action waiting for a yes); otherwise the button gets a dot."""
import time
from PySide6.QtCore import QObject, Qt
from PySide6.QtWidgets import QPushButton

NAME='Text panel';UNREAD=NAME+' •'
SOON=5.0          # seconds after a click in which new text counts as its result
ANY=(1<<24)-1     # Qt's "no maximum height"


class SideText(QObject):
    def __init__(self,window,row):
        super().__init__(window);self.window=window;self.expected=None;self.ready=False
        self.button=QPushButton(NAME);self.button.setCheckable(True)
        self.button.setToolTip('Show or hide the written side: the chat, and the results on Diagnostics and Knowledge.')
        self.button.setChecked(window.window_settings.value('side_text')=='1')
        self.button.toggled.connect(self.apply);self.button.clicked.connect(self.remember);row.addWidget(self.button)

    def watch(self):
        """Call once the chat and the results log exist."""
        self.ready=True
        for view in (self.window.output,self.window.diagnostics):view.textChanged.connect(self.written)
        self.apply()

    @property
    def shown(self):return self.button.isChecked()

    def remember(self,on):self.window.window_settings.setValue('side_text','1' if on else '0')

    def open(self):
        """Show it for something that has to be read. Not remembered: only the player's own press is."""
        self.button.setChecked(True)

    def expect(self,*_):
        """A button or a typed question: what gets written next is its answer."""
        self.expected=time.monotonic()

    def written(self):
        if self.shown:return
        if self.expected is not None and time.monotonic()-self.expected<SOON:self.open()
        else:self.button.setText(UNREAD)

    def apply(self,*_):
        if not self.ready:return
        window=self.window;shown=self.shown
        if shown:self.button.setText(NAME)
        window.output.setVisible(shown);window.diagnostics_log.setVisible(shown)
        deck=window.deck_splitter;chat=window.output.parentWidget()
        side=shown and getattr(window,'wide',False)
        deck.setOrientation(Qt.Orientation.Horizontal if side else Qt.Orientation.Vertical)
        deck.setHandleWidth(18 if getattr(window,'wide',False) else 10)
        chat.setMinimumHeight(130 if shown else 0)
        chat.setMaximumHeight(ANY if shown else chat.sizeHint().height())
        if shown:window.size_split(deck)
