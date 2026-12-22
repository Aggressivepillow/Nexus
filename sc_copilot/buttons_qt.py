"""Settings rows for choosing a stick or mouse button, and the bridge from the reader thread to the Qt thread (buttons.py)."""
from PySide6.QtCore import QObject,Qt,QTimer,Signal
from PySide6.QtWidgets import QHBoxLayout,QLabel,QPushButton,QWidget

from .buttons import Reader,Tracker,parse

PICK_MS=10000
NAMES={'talk':'talking','silence':'stop talking'}


class ButtonInput(QObject):
    """Holds both choices. moved(name, down) is always delivered on the Qt thread. The reader runs only while it is needed."""
    moved=Signal(str,bool);picked=Signal(str);changed=Signal();trouble=Signal(str)

    def __init__(self,parent=None,reader=Reader):
        super().__init__(parent);self.chosen={'talk':None,'silence':None};self.live=False
        self.tracker=Tracker(self.moved.emit,lambda button:self.picked.emit(button.save()),self.changed.emit)
        self.reader=reader(self.tracker,self.trouble.emit)

    def choose(self,name,text):self.chosen[name]=parse(text);self.apply()
    def saved(self,name):return self.chosen[name].save() if self.chosen[name] else ''
    def start(self):self.live=True;self.run()
    def apply(self):self.tracker.choose(self.chosen);self.run()
    def run(self):
        needed=self.tracker.capturing or self.live and not self.tracker.idle()
        self.reader.start() if needed else self.reader.stop()
    def pick(self,on):self.tracker.capture(on);self.run()
    def connected(self,button):return self.tracker.connected(button)
    def close(self):self.live=False;self.tracker.capture(False);self.tracker.choose({});self.reader.stop()


class ButtonRow(QWidget):
    """The chosen button with Choose and Clear. saved(text) carries the new choice, '' for none."""
    saved=Signal(str)
    picking=None      # the one row that is waiting for a press

    def __init__(self,source,name,text=''):
        super().__init__();self.source=source;self.name=name;row=QHBoxLayout(self);row.setContentsMargins(0,0,0,0);row.setSpacing(8)
        self.shown=QLabel();self.shown.setWordWrap(True);row.addWidget(self.shown,1)
        self.pick=QPushButton('Choose button');self.pick.setAccessibleName(f'Choose a stick or mouse button for {NAMES[name]}');row.addWidget(self.pick)
        self.clear=QPushButton('Clear');self.clear.setAccessibleName(f'Clear the button for {NAMES[name]}');row.addWidget(self.clear)
        self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.setInterval(PICK_MS);self.timer.timeout.connect(lambda:self.stop('No press seen. Try again.'))
        self.pick.clicked.connect(self.toggle);self.clear.clicked.connect(self.remove)
        queued=Qt.ConnectionType.QueuedConnection
        source.picked.connect(self.took,queued);source.changed.connect(self.refresh,queued);source.trouble.connect(self.stop,queued)
        source.choose(name,text);self.refresh()

    def waiting(self):return self.timer.isActive()

    def refresh(self):
        if self.waiting():return
        button=self.source.chosen[self.name];self.clear.setEnabled(button is not None);self.pick.setText('Choose button')
        self.shown.setText('None' if button is None else button.label()+('' if self.source.connected(button) else ' (not connected)'))

    def toggle(self):
        if self.waiting():return self.stop()
        other=ButtonRow.picking
        if other is not None and other is not self:other.stop()
        ButtonRow.picking=self;self.timer.start();self.pick.setText('Cancel')
        self.shown.setText('Press the button on your stick, throttle or mouse now.');self.source.pick(True)

    def stop(self,message=''):
        if self.waiting():
            self.timer.stop();self.source.pick(False)
            if ButtonRow.picking is self:ButtonRow.picking=None
        self.refresh()
        if message:self.shown.setText(message)

    def took(self,text):
        if not self.waiting():return
        self.timer.stop();ButtonRow.picking=None;button=parse(text)
        if any(button.same(b) for name,b in self.source.chosen.items() if name!=self.name):
            self.source.apply();self.refresh();self.shown.setText('That button already has the other job. Choose a different one.');return
        self.source.choose(self.name,text);self.refresh();self.saved.emit(text)

    def remove(self):
        self.stop();self.source.choose(self.name,'');self.refresh();self.saved.emit('')
