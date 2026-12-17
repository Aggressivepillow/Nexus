"""User-selected local screenshot review. No capture or automated game access."""
import os
from pathlib import Path
from .hud_ocr import suggestions, LIMIT
from PySide6.QtCore import QProcess, QTimer
from PySide6.QtWidgets import QPushButton, QHBoxLayout
from PySide6.QtCore import Qt, QByteArray, QBuffer, QIODevice
from PySide6.QtGui import QImageReader, QPixmap
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QVBoxLayout, QScrollArea, QFormLayout
from .wheel_guard import PageIntegerSpinBox, PageComboBox
from .manual_awareness import LABELS


def load_image(path):
    with Path(path).open('rb') as source:
        raw=source.read(32*1024**2+1)
    if len(raw)>32*1024**2:
        raise ValueError('Choose an image under 32 MiB.')
    if raw.startswith(b'\x89PNG\r\n\x1a\n'):
        fmt=b'png'
    elif raw.startswith(b'\xff\xd8\xff'):
        fmt=b'jpeg'
    else:
        raise ValueError('Choose a PNG or JPEG screenshot.')
    buf=QBuffer()
    buf.setData(QByteArray(raw))
    buf.open(QIODevice.OpenModeFlag.ReadOnly)
    reader=QImageReader(buf,QByteArray(fmt))
    reader.setAutoDetectImageFormat(False)
    size=reader.size()
    if size.isEmpty() or max(size.width(),size.height())>8192 or size.width()*size.height()>20000000:
        raise ValueError('Invalid image or image exceeds the 20-megapixel limit.')
    image=reader.read()
    if image.isNull():
        raise ValueError('Cannot decode screenshot.')
    return image


def review(parent,path):
    image=load_image(path)
    dialog=QDialog(parent)
    dialog.setWindowTitle('Review a screenshot locally')
    dialog.resize(900,680)
    layout=QVBoxLayout(dialog)
    info=QLabel('Enter only readings you can confirm are still current. Blank fields leave prior readings unchanged. Confirmed values expire after 120 seconds.')
    info.setWordWrap(True)
    layout.addWidget(info)
    area=QScrollArea()
    picture=QLabel()
    pixmap=QPixmap.fromImage(image)
    picture.setPixmap(pixmap)
    picture.resize(pixmap.size())
    area.setWidget(picture)
    layout.addWidget(area,1)
    form=QFormLayout()
    layout.addLayout(form)
    fields={}
    offers={}
    engine=Path(os.environ.get('ProgramFiles',r'C:\Program Files'))/'Tesseract-OCR'/'tesseract.exe'
    available=engine.is_absolute() and engine.is_file()
    status=QLabel('Reading English labels locally…' if available else
                  'Manual entry available. Optional OCR needs Tesseract with English data in Program Files/Tesseract-OCR.')
    status.setWordWrap(True)
    layout.addWidget(status)
    for key,label in LABELS.items():
        if key=='environment_breathable':
            field=PageComboBox()
            field.addItems(['Unchanged','Breathable','Non-breathable'])
        else:
            field=PageIntegerSpinBox()
            field.setRange(-1,100)
            field.setSpecialValueText('Unchanged')
            field.setSuffix('%')
            field.setValue(-1)
        fields[key]=field
        row=QHBoxLayout()
        row.addWidget(field)
        if key!='environment_breathable':
            offer=QPushButton()
            offer.hide()
            offers[key]=offer
            row.addWidget(offer)
        form.addRow(label,row)
    process=QProcess(dialog)
    timer=QTimer(dialog)
    timer.setSingleShot(True)
    output=bytearray()
    stopped=False

    def stop():
        nonlocal stopped
        stopped=True
        timer.stop()
        if process.state()!=QProcess.ProcessState.NotRunning:process.kill()

    def failed(*_):
        if stopped:return
        stop()
        status.setText('OCR unavailable or interrupted. Enter readings manually.')

    def drain():
        if stopped:return
        output.extend(bytes(process.readAllStandardOutput()))
        if len(output)>LIMIT:failed()

    def finished(code,exit_status):
        if stopped:return
        timer.stop()
        drain()
        if stopped:return
        if code or exit_status!=QProcess.ExitStatus.NormalExit:
            failed()
            return
        try:found=suggestions(output)
        except ValueError:
            failed()
            return
        output.clear()
        status.setText('Check each suggestion against the image. Scores show the lowest word confidence out of 100. Click Use to fill a field, then confirm.' if found else
                       'No clear labeled percentages found. Enter readings manually.')
        for key,(value,score) in found.items():
            offer=offers[key]
            offer.setText(f'Use {value}%  ·  OCR {score}/100')
            offer.clicked.connect(lambda checked=False,k=key,v=value:fields[k].setValue(v))
            offer.show()

    def send_image():
        if stopped:return
        buf=QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        if not image.save(buf,'PNG'):
            failed()
            return
        if process.write(buf.data())!=buf.size():
            failed()
            return
        process.closeWriteChannel()

    if available:
        process.setWorkingDirectory(str(engine.parent))
        process.setStandardErrorFile(QProcess.nullDevice())
        process.started.connect(send_image)
        process.readyReadStandardOutput.connect(drain)
        process.errorOccurred.connect(failed)
        process.finished.connect(finished)
        timer.timeout.connect(failed)
        timer.start(30000)
        process.start(str(engine),['stdin','stdout','-l','eng','--psm','11','tsv'])
    buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
    buttons.button(QDialogButtonBox.StandardButton.Ok).setText('Confirm current readings')
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    try:
        if dialog.exec()!=QDialog.DialogCode.Accepted:return {}
        values={}
        for key,field in fields.items():
            if key=='environment_breathable':
                if field.currentIndex():values[key]=field.currentIndex()==1
            elif field.value()>=0:values[key]=field.value()
        return values
    finally:
        stop()
        output.clear()
        picture.clear()
        dialog.deleteLater()
