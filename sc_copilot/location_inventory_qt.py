"""Local inventory browser and quantity editor."""
import sqlite3

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QFormLayout, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QMessageBox, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout)
from .location_inventory import UNASSIGNED, rows, save
from .wheel_guard import PageComboBox, PageIntegerSpinBox


class InventoryDialog(QDialog):
    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.setWindowTitle('Inventory by location')
        self.resize(850, 640)
        layout = QVBoxLayout(self)
        note = QLabel('Saved on this PC. Use names such as Hurston / Lorville / Locker 2. '
                      'Select a row to edit or move some of its stock. Unassigned holds earlier counts.')
        note.setWordWrap(True)
        layout.addWidget(note)
        filters = QHBoxLayout()
        layout.addLayout(filters)
        self.location_filter = QLineEdit()
        self.item_filter = QLineEdit()
        for field, hint in ((self.location_filter,'Search planet, station or zone'),(self.item_filter,'Find an item across locations')):
            field.setPlaceholderText(hint)
            field.setClearButtonEnabled(True)
            field.textChanged.connect(self.filter)
            filters.addWidget(field)
        self.grid = QTableWidget(0,4)
        self.grid.setHorizontalHeaderLabels(['Location','Item','Quantity','Last updated'])
        self.grid.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.grid.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.grid.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.grid.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.grid.horizontalHeader().setSectionResizeMode(2,QHeaderView.ResizeMode.ResizeToContents)
        self.grid.verticalHeader().hide()
        self.grid.itemSelectionChanged.connect(self.select)
        layout.addWidget(self.grid)
        self.summary = QLabel()
        layout.addWidget(self.summary)
        form = QFormLayout()
        layout.addLayout(form)
        self.place, self.item, self.dest = (PageComboBox() for _ in range(3))
        self.qty = PageIntegerSpinBox()
        self.qty.setRange(0,1_000_000_000)
        self.qty.setValue(1)
        for box in (self.place,self.item,self.dest):
            box.setEditable(True)
            box.setInsertPolicy(PageComboBox.InsertPolicy.NoInsert)
            box.lineEdit().setMaxLength(160)
        form.addRow('Location',self.place)
        form.addRow('Item',self.item)
        form.addRow('Quantity',self.qty)
        form.addRow('Move to (optional)',self.dest)
        actions = QHBoxLayout()
        layout.addLayout(actions)
        for title, callback in [('Set count',lambda:self.apply(False)), ('Move quantity',lambda:self.apply(True)),
                                ('New entry',self.new),('Close',self.accept)]:
            button = QPushButton(title)
            button.setAutoDefault(False)
            button.clicked.connect(callback)
            actions.addWidget(button)
        self.status = QLabel('Set count replaces the recorded quantity. Use zero to remove an entry.')
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.status)
        owner.private_conversation.toggled.connect(self.reject)
        self.reload()

    def reload(self):
        with self.owner.kb.connect() as db:
            self.stock = rows(db)
        places = sorted({r[0] for r in self.stock} | {UNASSIGNED}, key=str.casefold)
        items = sorted({r[1] for r in self.stock},key=str.casefold)
        for field, options in ((self.place,places),(self.item,items),(self.dest,places)):
            field.clear()
            field.addItems(options)
        self.new()
        self.filter()

    def new(self):
        self.grid.clearSelection()
        self.place.setCurrentText('')
        self.item.setCurrentText('')
        self.dest.setCurrentText('')
        self.qty.setValue(1)

    def filter(self):
        place = self.location_filter.text().strip().casefold()
        item = self.item_filter.text().strip().casefold()
        self.visible = [r for r in self.stock if place in r[0].casefold() and item in r[1].casefold()]
        self.grid.clearContents()
        self.grid.setRowCount(len(self.visible))
        for i,(loc,n,q,stamp) in enumerate(self.visible):
            for j,val in enumerate((loc,n,str(q),stamp or 'Unknown')):
                self.grid.setItem(i,j,QTableWidgetItem(val))
        self.summary.setText(f'{len(self.visible)} entries · {len({r[0] for r in self.visible})} locations · '
                             f'{sum(r[2] for r in self.visible):,} units shown')

    def select(self):
        selected = self.grid.selectionModel().selectedRows()
        if selected:
            loc,n,q,_ = self.visible[selected[0].row()]
            self.place.setCurrentText(loc)
            self.item.setCurrentText(n)
            self.qty.setValue(q)
            self.dest.setCurrentText('')

    def apply(self, moving):
        qty = self.qty.value()
        dest = self.dest.currentText() if moving else None
        if not moving and self.dest.currentText().strip():
            self.status.setText('Clear the destination to set a count, or use Move quantity.')
            return
        if not moving and not qty:
            if QMessageBox.question(self,'Remove entry?', 'Remove this item from the selected location?',
                                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                return
        if self.owner.private_conversation.isChecked():
            self.reject()
            return
        try:
            place = self.place.currentText().strip()
            save(self.owner.kb,place,self.item.currentText(),qty,dest)
            self.location_filter.clear()
            self.item_filter.clear()
            self.reload()
            self.place.setCurrentText(place)
            self.item.setFocus()
            self.status.setText('Saved locally. No in-game items were changed.')
        except ValueError as exc:
            self.status.setText(str(exc))
        except sqlite3.Error:
            self.status.setText('Inventory database unavailable. Reopen to check the saved counts.')


def open_inventory(owner):
    if owner.private_conversation.isChecked():
        QMessageBox.information(owner,'Inventory','Unavailable in private mode.')
        return
    try:
        dialog = InventoryDialog(owner)
    except sqlite3.Error:
        QMessageBox.warning(owner,'Inventory','Local inventory unavailable.')
        return
    try:
        dialog.exec()
    finally:
        dialog.deleteLater()
