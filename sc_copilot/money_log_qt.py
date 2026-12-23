"""Settings > Memory > Money log: read it, name a change, delete entries. Logic in money_log.py."""
import time

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QAbstractItemView,QComboBox,QDialog,QHBoxLayout,QHeaderView,QLabel,QMessageBox,QPushButton,QTableWidget,QTableWidgetItem,QVBoxLayout

from .money_log import KINDS,summary,within
from .settings_qt import QuietLabel,Switch

NOTE=('Nexus sees how much your wallet changes while telemetry is connected, but not what you bought or sold. It knows a contract or a fine when '
      'the contract is tracked or the live log names it. For the rest, say "I sold 96 SCU of Agricium for 250k" or "that was for a P4-AR", or double-click a reason here.')
LOCKED='Changed here, but not saved yet: the file is in use by another program. Nexus keeps trying while it is open.'
CHOICES=(('Today','today'),('Last 7 days','week'),('Last 30 days','month'),('Everything','all'))


class MoneyDialog(QDialog):
    def __init__(self,keeper,parent=None):
        super().__init__(parent);self.log=keeper.log;self.filling=False;keeper.flush(keeper.moved)
        self.setWindowTitle('Money log');self.resize(920,560);self.setMinimumSize(640,480)
        layout=QVBoxLayout(self)
        note=QLabel(NOTE);note.setWordWrap(True);note.setObjectName('quiet');layout.addWidget(note)
        row=QHBoxLayout();layout.addLayout(row)
        self.enabled=Switch('Keep a money log');self.enabled.setChecked(self.log.on);self.enabled.toggled.connect(self.switch);row.addWidget(self.enabled);row.addStretch()
        self.period=QComboBox();self.period.setAccessibleName('Show entries from')
        for title,key in CHOICES:self.period.addItem(title,key)
        self.period.setCurrentIndex(1);self.period.currentIndexChanged.connect(self.fill);row.addWidget(self.period)
        self.total=QLabel('');self.total.setWordWrap(True);layout.addWidget(self.total)
        self.table=QTableWidget(0,5);self.table.setHorizontalHeaderLabels(['When','aUEC','Kind','Reason','Known from']);self.table.verticalHeader().hide()
        self.table.setAccessibleName('Money log');self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        header=self.table.horizontalHeader()
        for column in range(5):header.setSectionResizeMode(column,QHeaderView.ResizeMode.Stretch if column==3 else QHeaderView.ResizeMode.ResizeToContents)
        self.table.itemChanged.connect(self.changed);layout.addWidget(self.table,1)
        self.status=QuietLabel();self.status.setWordWrap(True);layout.addWidget(self.status)
        row=QHBoxLayout();layout.addLayout(row)
        self.delete_button=QPushButton('Delete selected');self.delete_button.clicked.connect(self.delete);row.addWidget(self.delete_button)
        self.clear_button=QPushButton('Delete everything');self.clear_button.clicked.connect(self.clear);row.addWidget(self.clear_button)
        row.addStretch();close=QPushButton('Close');close.clicked.connect(self.close);row.addWidget(close)
        for button in (self.delete_button,self.clear_button,close):button.setAutoDefault(False)
        self.fill()
        if self.log.private:self.status.setText('Private mode is on: nothing new is logged. You can still change and delete entries.')

    def fill(self,*_):
        self.filling=True;log=self.log
        entries=sorted(within(log.entries,self.period.currentData(),log.clock()),key=lambda e:-e['at'])
        text=summary(entries)
        if self.period.currentData()=='all' and log.older['count']:text+=f' Older entries, totals only: {log.older["count"]:,}, wallet {log.older["in"]:,} in and {log.older["out"]:,} out.'
        self.total.setText(text if entries or log.entries else 'Nothing logged yet.');self.table.setRowCount(len(entries))
        for n,entry in enumerate(entries):
            source='Wallet' if entry['seen'] else 'Your word'
            if entry['likely']:source+=', likely'
            when=time.strftime('%Y-%m-%d %H:%M',time.localtime(entry['at']))+(' · '+entry['place'] if entry['place'] else '')
            for column,value in enumerate((when,f'{entry["amount"]:+,}',KINDS[entry['kind']],entry['what'],source)):
                cell=QTableWidgetItem(value)
                if column==1:cell.setTextAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter)
                if column==3:cell.setData(Qt.ItemDataRole.UserRole,entry['id'])
                else:cell.setFlags(cell.flags()&~Qt.ItemFlag.ItemIsEditable)
                self.table.setItem(n,column,cell)
        self.filling=False
        self.delete_button.setEnabled(bool(entries));self.clear_button.setEnabled(bool(log.entries or log.older['count']))

    def said(self,text):self.status.setText(LOCKED if self.log.unsaved else text)

    def switch(self,on):
        self.log.switch(on);self.said('Nexus logs money again.' if on else 'Nexus logs nothing new. The list stays until you delete it.')

    def changed(self,cell):
        if self.filling or cell.column()!=3:return
        try:self.log.edit(cell.data(Qt.ItemDataRole.UserRole),cell.text())
        except ValueError as exc:self.status.setText(str(exc));self.fill();return
        self.fill();self.said('Changed.')

    def delete(self):
        idents=[self.table.item(index.row(),3).data(Qt.ItemDataRole.UserRole) for index in self.table.selectionModel().selectedRows()]
        if not idents:self.status.setText('Select a line first.');return
        count=self.log.delete(idents);self.fill();self.said(f'Deleted {count}.')

    def clear(self):
        if QMessageBox.question(self,'Delete everything?','Delete the whole money log for good?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        try:self.log.clear()
        except OSError:self.status.setText('Could not delete it: the file is in use by another program. Try again in a moment.');return
        self.fill();self.status.setText('Everything is deleted.')
