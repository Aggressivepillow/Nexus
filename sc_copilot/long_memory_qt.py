"""Settings > Memory > What Nexus remembers: see, change, add and delete it. Logic in long_memory.py."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QAbstractItemView,QDialog,QHBoxLayout,QHeaderView,QLabel,QLineEdit,QMessageBox,QPushButton,QTableWidget,QTableWidgetItem,QVBoxLayout
from .settings_qt import QuietLabel,Switch
from .long_memory import KINDS,MAX_TEXT,LIMITS,_SECRET,day,tidy

LOCKED='Could not save: the memory file is in use by another program. Try again in a moment.'


class MemoryDialog(QDialog):
    def __init__(self,store,parent=None):
        super().__init__(parent);self.store=store;self.filling=False
        self.setWindowTitle('What Nexus remembers');self.resize(680,520);self.setMinimumSize(480,420)
        layout=QVBoxLayout(self)
        note=QLabel('Kept on this PC between sessions, and given to the local AI when it fits your question. Say "remember that my org is Red Wind", '
                    '"what do you remember" or "forget that". Double-click a line to change it.');note.setWordWrap(True);note.setObjectName('quiet');layout.addWidget(note)
        self.enabled=Switch('Remember things between sessions');self.enabled.setChecked(store.on);self.enabled.toggled.connect(self.switch);layout.addWidget(self.enabled)
        self.table=QTableWidget(0,3);self.table.setHorizontalHeaderLabels(['What','Kind','When']);self.table.verticalHeader().hide()
        self.table.setAccessibleName('What Nexus remembers');self.table.setWordWrap(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        header=self.table.horizontalHeader();header.setSectionResizeMode(0,QHeaderView.ResizeMode.Stretch)
        for column in (1,2):header.setSectionResizeMode(column,QHeaderView.ResizeMode.ResizeToContents)
        self.table.itemChanged.connect(self.changed);layout.addWidget(self.table,1)
        row=QHBoxLayout();layout.addLayout(row)
        self.new=QLineEdit();self.new.setMaxLength(MAX_TEXT);self.new.setPlaceholderText('Add something, for example: my org is Red Wind');self.new.setAccessibleName('Something to remember');row.addWidget(self.new)
        self.add_button=QPushButton('Add');self.add_button.clicked.connect(self.add);row.addWidget(self.add_button)
        self.status=QuietLabel();self.status.setWordWrap(True);layout.addWidget(self.status)
        row=QHBoxLayout();layout.addLayout(row)
        self.delete_button=QPushButton('Delete selected');self.delete_button.clicked.connect(self.delete);row.addWidget(self.delete_button)
        self.clear_button=QPushButton('Delete everything');self.clear_button.clicked.connect(self.clear);row.addWidget(self.clear_button)
        row.addStretch();close=QPushButton('Close');close.clicked.connect(self.close);row.addWidget(close)
        for button in (self.add_button,self.delete_button,self.clear_button,close):button.setAutoDefault(False)
        self.new.returnPressed.connect(self.add)
        try:store._refresh()
        except OSError:self.status.setText('The memory file is in use by another program, so this list may be out of date.')
        self.fill()
        if store.private:self.status.setText('Private mode is on: nothing new is kept and nothing here is used. You can still delete.')

    def fill(self):
        self.filling=True;today=self.store.today();items=self.store.items[::-1]
        self.table.setRowCount(len(items))
        for n,item in enumerate(items):
            for column,text in enumerate((item['text'],KINDS[item['kind']],day(item['said'],today))):
                cell=QTableWidgetItem(text)
                if column:cell.setFlags(cell.flags()&~Qt.ItemFlag.ItemIsEditable)
                else:cell.setData(Qt.ItemDataRole.UserRole,item['id'])
                self.table.setItem(n,column,cell)
        self.table.resizeRowsToContents();self.filling=False
        self.enabled.blockSignals(True);self.enabled.setChecked(self.store.on);self.enabled.blockSignals(False)
        ready=self.store.active();self.new.setEnabled(ready);self.add_button.setEnabled(ready)
        self.delete_button.setEnabled(bool(items));self.clear_button.setEnabled(bool(items))

    def run(self,change,done):
        try:result=change()
        except ValueError as exc:self.status.setText('Not saved. '+str(exc));self.fill();return None
        except OSError:self.status.setText(LOCKED);self.fill();return None
        self.fill();self.status.setText(done(result) if callable(done) else done);return result

    def switch(self,on):
        self.run(lambda:self.store.switch(on),'Nexus remembers new things again.' if on else 'Nexus keeps nothing new and leaves this list out of its answers. The list stays until you delete it.')

    def changed(self,cell):
        if self.filling or cell.column():return
        self.run(lambda:self.store.edit(cell.data(Qt.ItemDataRole.UserRole),cell.text()),'Changed.')

    def add(self):
        text=tidy(self.new.text())
        if not text:self.status.setText('Write something first.');return
        if _SECRET.search(text):self.status.setText("Not saved. Passwords and codes don't belong here.");return
        result=self.run(lambda:self.store.add('fact',text),lambda r:{'full':f'The list is full at {LIMITS["fact"]}. Delete something first.','off':'Not saved: remembering is off.','updated':'Updated.'}.get(r,'Added.'))
        if result in ('added','updated'):self.new.clear()

    def delete(self):
        idents=[self.table.item(index.row(),0).data(Qt.ItemDataRole.UserRole) for index in self.table.selectionModel().selectedRows()]
        if not idents:self.status.setText('Select a line first.');return
        self.run(lambda:self.store.delete(idents),lambda n:f'Deleted {n}.')

    def clear(self):
        if QMessageBox.question(self,'Delete everything?','Delete everything in this list for good?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        self.run(self.store.clear,'Everything is deleted.')
