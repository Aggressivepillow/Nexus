"""In-memory history of explicitly confirmed screenshot percentages."""
from collections import deque
from datetime import datetime
from .manual_awareness import LABELS

FIELDS = ('shield_pct', 'hull_pct', 'hydrogen_fuel_pct', 'quantum_fuel_pct')
LIMIT = 100


class HudHistory:
    def __init__(self):
        self.entries = deque(maxlen=LIMIT)

    def clear(self):
        self.entries.clear()

    def record(self, values):
        readings = tuple(values.get(key) for key in FIELDS)
        if all(v is None for v in readings):
            return
        if any(v is not None and (type(v) is not int or not 0 <= v <= 100) for v in readings):
            raise ValueError('Invalid HUD percentage.')
        self.entries.append((datetime.now(), readings))

    def rows(self):
        previous = [None] * len(FIELDS)
        result = []
        for stamp, readings in self.entries:
            row = [stamp.strftime('%Y-%m-%d %H:%M:%S')]
            for i, value in enumerate(readings):
                if value is None:
                    row.append('—')
                    continue
                change = '' if previous[i] is None else f' ({value-previous[i]:+d} pp)'
                row.append(f'{value}%{change}')
                previous[i] = value
            result.append(row)
        return result[::-1]

    def summary(self):
        parts = []
        for i, key in enumerate(FIELDS):
            series = [values[i] for _, values in self.entries if values[i] is not None]
            if len(series) >= 2:
                parts.append(f'{LABELS[key]} {series[0]}% → {series[-1]}% ({series[-1]-series[0]:+d} pp)')
        return '   •   '.join(parts) or 'Confirm the same reading twice to compare it.'


def show_history(parent, history):
    from PySide6.QtWidgets import (QDialog, QVBoxLayout, QLabel, QTableWidget,
        QTableWidgetItem, QAbstractItemView, QDialogButtonBox, QHeaderView, QMessageBox)
    dialog = QDialog(parent)
    dialog.setWindowTitle('Screenshot history and trends')
    dialog.resize(970, 520)
    layout = QVBoxLayout(dialog)
    note = QLabel(f'Last {LIMIT} confirmed screenshot reviews this session, newest first. '
                  'Times show local confirmation time. Changes compare each field with its previous '
                  'reading in percentage points (pp). Gaps mean no reading. These are historical observations. '
                  'Clear history when switching ships.')
    note.setWordWrap(True)
    layout.addWidget(note)
    heading = QLabel('Net change from first to last recorded value')
    font = heading.font()
    font.setBold(True)
    heading.setFont(font)
    layout.addWidget(heading)
    summary = QLabel(history.summary())
    summary.setWordWrap(True)
    layout.addWidget(summary)
    rows = history.rows()
    table = QTableWidget(len(rows), len(FIELDS)+1)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setHorizontalHeaderLabels(['Confirmed'] + [LABELS[key] for key in FIELDS])
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
    table.verticalHeader().hide()
    for index, row in enumerate(rows):
        for column, text in enumerate(row):
            table.setItem(index, column, QTableWidgetItem(text))
    layout.addWidget(table)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
    buttons.rejected.connect(dialog.reject)
    clear = buttons.addButton('Clear history', QDialogButtonBox.ButtonRole.ActionRole)
    clear.setEnabled(bool(rows))

    def reset():
        if QMessageBox.question(dialog, 'Clear screenshot history?',
                'Remove the session history and keep current HUD readings?',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes:
            history.clear()
            table.setRowCount(0)
            summary.setText(history.summary())
            clear.setEnabled(False)

    clear.clicked.connect(reset)
    layout.addWidget(buttons)
    try:
        dialog.exec()
    finally:
        dialog.deleteLater()
