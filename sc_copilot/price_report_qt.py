"""The "Report a terminal price to UEX" dialog."""
from PySide6.QtWidgets import (QComboBox,QCompleter,QDialog,QDialogButtonBox,QFormLayout,QLabel,QLineEdit,
                               QMessageBox,QPushButton,QSpinBox)

from .price_report import choices,load_keys,report,save_keys,send


def open_report(window,kb,data,*,private=False):
    if private:
        QMessageBox.information(window,'Price report','Private mode is on, so nothing can be sent.');return
    known=choices(kb)
    if not known:
        QMessageBox.information(window,'Price report','There are no saved prices yet. Let knowledge sync run first.');return
    dialog=QDialog(window);dialog.setWindowTitle('Report a terminal price to UEX');form=QFormLayout(dialog)
    note=QLabel('This sends one report, under your own UEX account, to uexcorp.uk. Enter only what the terminal shows you.')
    note.setWordWrap(True);form.addRow(note)

    def picker(items):
        box=QComboBox();box.setEditable(True);box.addItems(sorted(items));box.setCurrentIndex(-1)
        box.completer().setCompletionMode(QCompleter.CompletionMode.PopupCompletion);return box
    commodity=picker({c for c,_ in known});terminal=picker({t for _,t in known})
    side=QComboBox();side.addItems(['sell (the terminal buys from you)','buy (you buy from the terminal)'])
    price=QSpinBox();price.setRange(0,100000000);scu=QSpinBox();scu.setRange(0,1000000)
    status=QSpinBox();status.setRange(1,7)
    form.addRow('Commodity',commodity);form.addRow('Terminal',terminal);form.addRow('You',side)
    form.addRow('Price per SCU',price);form.addRow('SCU shown',scu);form.addRow('Stock level (1 empty, 7 full)',status)
    token=QLineEdit();secret=QLineEdit()
    for field in (token,secret):field.setEchoMode(QLineEdit.EchoMode.Password)
    saved=load_keys(data)
    token.setPlaceholderText('saved' if saved else 'from uexcorp.space/api/apps')
    secret.setPlaceholderText('saved' if saved else 'from your UEX profile')
    form.addRow('UEX app token',token);form.addRow('UEX secret key',secret)
    buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
    go=QPushButton('Send');buttons.addButton(go,QDialogButtonBox.ButtonRole.ActionRole);form.addRow(buttons)
    buttons.rejected.connect(dialog.reject)

    def submit():
        try:
            if token.text() or secret.text():save_keys(data,token.text().strip(),secret.text().strip())
            ids=known.get((commodity.currentText(),terminal.currentText()))
            if ids is None:raise ValueError('That terminal has no saved price for that commodity.')
            body=report(ids[1],ids[0],'sell' if side.currentIndex()==0 else 'buy',price.value(),scu.value(),status.value())
        except (OSError,ValueError) as exc:
            QMessageBox.warning(dialog,'Price report',str(exc));return
        line=f'{commodity.currentText()} at {terminal.currentText()}: {price.value():,} aUEC per SCU, {scu.value():,} SCU.'
        if QMessageBox.question(dialog,'Send this to UEX?',line)!=QMessageBox.StandardButton.Yes:return
        go.setEnabled(False)
        QMessageBox.information(dialog,'Price report',send(body,load_keys(data)))
        dialog.accept()
    go.clicked.connect(submit)
    dialog.exec()
