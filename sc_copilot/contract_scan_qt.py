"""The "Add hauling contract from screenshot" button: pick a picture, check what was read, save."""
import time

from PySide6.QtCore import QProcess,QTimer
from PySide6.QtWidgets import QFileDialog,QMessageBox

from .contract_scan import TIMEOUT_MS,add,command,legs,picture
from .hauling import path as hauling_path,words


def scan(window,data):
    if getattr(window,'contract_reader',None) is not None:return
    file,_=QFileDialog.getOpenFileName(window,'Choose a screenshot of the contract','','Screenshots (*.png *.jpg *.jpeg)')
    if not file:return
    try:target=picture(file);program,arguments=command()
    except (OSError,ValueError,RuntimeError) as exc:
        QMessageBox.warning(window,'Contract screenshot',str(exc));return
    process=QProcess(window);window.contract_reader=process
    timer=QTimer(process);timer.setSingleShot(True);timer.timeout.connect(process.kill)

    def done(code=1,*_):
        if window.contract_reader is not process:return
        window.contract_reader=None;timer.stop()
        raw=bytes(process.readAllStandardOutput())[:200000]
        process.deleteLater()
        show(window,data,code,raw.decode('utf-8','replace'))
    process.finished.connect(done)
    process.errorOccurred.connect(lambda *_:done() if process.state()==QProcess.ProcessState.NotRunning else None)
    process.start(program,arguments);timer.start(TIMEOUT_MS)
    process.write(target.encode('utf-8'));process.closeWriteChannel()


def show(window,data,code,text):
    found=legs(text) if code==0 else []
    if not found:
        QMessageBox.information(window,'Contract screenshot',
            'Windows could not read that picture.' if code else
            'I found no cargo objectives in that picture. Open the contract\'s objective list in mobiGlas and take the screenshot again.')
        return
    listed='\n'.join(f'{words(f)} {"at" if f["action"]=="pick" else "to"} {f["place"]}'.capitalize() for f in found)
    if QMessageBox.question(window,'Add to your hauling list?',listed)!=QMessageBox.StandardButton.Yes:return
    try:new=add(found,hauling_path(data),now=time.time())
    except (OSError,ValueError):
        QMessageBox.warning(window,'Contract screenshot','I could not save the hauling list.');return
    QMessageBox.information(window,'Contract screenshot',f'Added {new} stop{"s" if new!=1 else ""}. Ask "what are my hauling stops?".')
