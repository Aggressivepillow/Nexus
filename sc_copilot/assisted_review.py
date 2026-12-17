"""User-selected local screenshot review. No capture or automated game access."""
from pathlib import Path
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
        form.addRow(label,field)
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
        picture.clear()
        dialog.deleteLater()
