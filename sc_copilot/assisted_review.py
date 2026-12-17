"""User-selected local screenshot review. No capture or automated game access."""
import os
import sqlite3
from PySide6.QtWidgets import QInputDialog, QMessageBox
from .core import DATA
from .hud_profiles import Profiles
from PySide6.QtCore import QRect, Signal
from PySide6.QtWidgets import QRubberBand
from PySide6.QtGui import QImage
from .hud_contrast import contrast_table
from pathlib import Path
from collections import defaultdict
from .hud_ocr import collect, resolve, LIMIT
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


class RegionLabel(QLabel):
    changed=Signal()
    def __init__(self,image):
        super().__init__()
        self.region=image.rect()
        self.origin=None
        self.band=QRubberBand(QRubberBand.Shape.Rectangle,self)
        self.setPixmap(QPixmap.fromImage(image))
        self.setFixedSize(image.size())
        self.setCursor(Qt.CursorShape.CrossCursor)

    def mousePressEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton:
            self.origin=event.position().toPoint()
            self.band.setGeometry(QRect(self.origin,self.origin))
            self.band.show()

    def mouseMoveEvent(self,event):
        if self.origin is not None:
            self.band.setGeometry(QRect(self.origin,event.position().toPoint()).normalized().intersected(self.rect()))

    def mouseReleaseEvent(self,event):
        if self.origin is None or event.button()!=Qt.MouseButton.LeftButton:return
        self.mouseMoveEvent(event)
        self.origin=None
        region=self.band.geometry()
        if region.width()>=16 and region.height()>=8:
            self.select_region(region)
        else:
            self.band.setGeometry(self.region)
            self.band.setVisible(self.region!=self.rect())

    def select_region(self, region):
        self.origin=None
        self.region=region
        self.band.setGeometry(region)
        self.band.setVisible(region!=self.rect())
        self.changed.emit()

    def reset(self):
        self.select_region(self.rect())


def profile_controls(layout, picture, mode, area, rescan, scan_all=None, ship=""):
    store = Profiles(DATA / 'hud-profiles.sqlite3', picture.width(), picture.height(), ship)
    row = QHBoxLayout()
    layout.addLayout(row)
    scope = 'Ship' if ship else 'Shared'
    row.addWidget(QLabel(f'{scope} · {picture.width()} × {picture.height()}'))
    profiles = PageComboBox()
    profiles.setToolTip('Only profiles saved for this exact screenshot resolution appear here.')
    row.addWidget(profiles, 1)
    apply_button = QPushButton('Apply')
    save_button = QPushButton('Save as…')
    remove_button = QPushButton('Delete')
    for button in (apply_button, save_button, remove_button):
        row.addWidget(button)

    batch = QPushButton('Scan all profiles')
    batch.setToolTip('Scan every saved region for this resolution using its own contrast setting.')
    row.addWidget(batch)

    def copy_shared():
        try:
            count = store.copy_shared()
            refresh()
            QMessageBox.information(picture, 'Shared HUD profiles',
                f'Copied {count} profiles for this resolution. Existing ship profiles were kept.')
        except (OSError, sqlite3.Error):
            unavailable()

    if ship:
        copy = QPushButton('Copy shared')
        copy.setToolTip('Add shared profiles for this resolution without replacing ship profiles.')
        copy.clicked.connect(copy_shared)
        row.addWidget(copy)

    def scan_saved():
        scan_all([profiles.itemData(i) for i in range(profiles.count())])

    batch.clicked.connect(scan_saved)

    def unavailable():
        QMessageBox.warning(picture, 'HUD profiles', 'Cannot access local profiles. Manual selection is still available.')

    def refresh(selected=None):
        profiles.clear()
        try:
            for name, values in store.layouts().items():
                profiles.addItem(name, values)
        except (OSError, sqlite3.Error):
            profiles.setPlaceholderText('Storage unavailable')
            save_button.setEnabled(False)
        if selected is not None:
            profiles.setCurrentText(selected)
        apply_button.setEnabled(bool(profiles.count()))
        batch.setEnabled(scan_all is not None and profiles.count() > 0)
        remove_button.setEnabled(bool(profiles.count()))

    def save():
        name, ok = QInputDialog.getText(picture, 'Save HUD profile', 'Name for this region and contrast setting')
        if not ok:
            return
        name = name.strip()
        args = name, picture.region.getRect(), mode.currentIndex()
        try:
            try:
                store.save(*args)
            except sqlite3.IntegrityError:
                if QMessageBox.question(picture, 'Replace profile?', 'Replace the existing profile with this name?',
                                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                        QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                    return
                store.save(*args, replace=True)
            refresh(name)
        except ValueError as exc:
            QMessageBox.warning(picture, 'HUD profiles', str(exc))
        except (OSError, sqlite3.Error):
            unavailable()

    def remove():
        if QMessageBox.question(picture, 'Delete profile?', 'Delete the selected profile for this resolution?',
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        try:
            store.delete(profiles.currentText())
            refresh()
        except (OSError, sqlite3.Error):
            unavailable()

    def apply():
        x, y, w, h, index = profiles.currentData()
        picture.select_region(QRect(x, y, w, h))
        mode.setCurrentIndex(index)
        area.ensureVisible(x+w//2, y+h//2, w//2, h//2)
        rescan()

    save_button.clicked.connect(save)
    remove_button.clicked.connect(remove)
    apply_button.clicked.connect(apply)
    refresh()
    return batch


def prepare(image,region,mode):
    if region.isEmpty() or not image.rect().contains(region):raise ValueError('Invalid selection.')
    crop=image.copy(region) if region!=image.rect() else image
    if mode==0:return crop
    gray=crop.convertToFormat(QImage.Format.Format_Grayscale8)
    if gray.isNull():raise ValueError('Image conversion failed.')
    stride=gray.bytesPerLine()
    raw=bytes(gray.constBits())
    # Sample visible pixels only, excluding scanline padding.
    step=max(1,gray.width()//256)
    sample=b''.join(raw[y*stride:y*stride+gray.width():step] for y in range(0,gray.height(),max(1,gray.height()//256)))
    pixels=raw.translate(contrast_table(sample,mode==2))
    result=QImage(pixels,gray.width(),gray.height(),stride,QImage.Format.Format_Grayscale8).copy()
    if result.width()<=2048 and result.height()<=1024:
        result=result.scaled(result.width()*2,result.height()*2,Qt.AspectRatioMode.IgnoreAspectRatio,Qt.TransformationMode.SmoothTransformation)
    return result


class PreparedReview:
    """One in-memory screenshot and its pending suggestions. Only present() opens UI."""
    def __init__(self, busy, present, cleanup):
        self.busy=busy
        self._present=present
        self._cleanup=cleanup

    def discard(self):
        if self._cleanup is not None:
            self._cleanup()
            self._cleanup=self._present=self.busy=None

    def present(self):
        if self._present is None:return {}
        try:return self._present()
        finally:self.discard()


def review(parent,path,*,auto_profiles=False):
    return prepare_review(parent,path,auto_profiles=auto_profiles).present()


def prepare_review(parent,path,*,auto_profiles=True):
    image=load_image(path)
    dialog=QDialog(parent)
    ship=getattr(getattr(parent,'hud_history',None),'ship','')
    dialog.setWindowTitle('HUD review — '+(ship or 'Session only')+' — '+Path(path).name)
    dialog.resize(900,680)
    layout=QVBoxLayout(dialog)
    info=QLabel('Enter only readings you can confirm are still current. Blank fields leave prior readings unchanged. Confirmed values expire after 120 seconds.')
    info.setWordWrap(True)
    layout.addWidget(info)
    controls=QHBoxLayout()
    layout.addLayout(controls)
    selection=QLabel('Drag around a label and its percentage')
    controls.addWidget(selection,1)
    mode=PageComboBox()
    mode.addItems(['Original','Boost contrast','Boost and invert'])
    controls.addWidget(mode)
    reset=QPushButton('Full image')
    controls.addWidget(reset)
    scan=QPushButton('Rescan')
    controls.addWidget(scan)
    area=QScrollArea()
    picture=RegionLabel(image)
    area.setWidget(picture)
    layout.addWidget(area,1)
    profile_row=QVBoxLayout()
    layout.addLayout(profile_row)
    form=QFormLayout()
    layout.addLayout(form)
    fields={}
    offers={}
    pending={}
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
            offer.clicked.connect(lambda checked=False,k=key:fields[k].setValue(pending[k]) if k in pending else None)
            offers[key]=offer
            row.addWidget(offer)
        form.addRow(label,row)
    cancel=QPushButton('Stop scan')
    controls.addWidget(cancel)
    cancel.hide()
    active=[]
    jobs=[]
    candidates=defaultdict(dict)
    advance=QTimer(dialog)
    advance.setSingleShot(True)
    total=0
    failures=0
    def invalidate(*_):
        advance.stop()
        jobs.clear()
        candidates.clear()
        cancel.hide()
        while active:active.pop()()
        pending.clear()
        for offer in offers.values():
            offer.hide()
            offer.setText('')
        r=picture.region
        selection.setText('Drag to select · '+str(r.width())+' × '+str(r.height()))
        if available:status.setText('Rescan to update suggestions. Previously entered fields are retained.')

    def rescan(*_):
        start([(*picture.region.getRect(), mode.currentIndex())])

    def start(regions):
        nonlocal total, failures
        invalidate()
        if not available or not regions:return
        jobs.extend(reversed(regions))
        total=len(jobs)
        failures=0
        cancel.show()
        next_region()

    def complete(error=False):
        nonlocal failures
        active.clear()
        failures+=int(error)
        if jobs:
            advance.start(0)
            return
        cancel.hide()
        found,conflicts=resolve(candidates)
        candidates.clear()
        notes=[]
        if total>1:notes.append(f'Scanned {total-failures} of {total} profiles.')
        if failures:notes.append(f'OCR failed for {failures} region(s).')
        if conflicts:
            notes.append('Conflicting values withheld for '+', '.join(LABELS[k] for k in conflicts)+'.')
        notes.append('Verify each value against the screenshot, click Use, then confirm.' if found else
                     'No clear labeled percentages found. Enter readings manually.')
        status.setText(' '.join(notes))
        for key,(value,score) in found.items():
            offer=offers[key]
            offer.setText(f'Use {value}%  ·  OCR {score}/100')
            pending[key]=value
            offer.show()

    def next_region():
        if not jobs:return
        x,y,w,h,index=jobs.pop()
        status.setText(f'Reading region {total-len(jobs)} of {total} locally…')
        try:prepared=prepare(image,QRect(x,y,w,h),index)
        except (ValueError,MemoryError):
            complete(True)
            return
        process=QProcess(dialog)
        timer=QTimer(dialog)
        timer.setSingleShot(True)
        output=bytearray()
        stopped=False

        def stop():
            nonlocal stopped
            if stopped:return
            stopped=True
            timer.stop()
            output.clear()
            if process.state()!=QProcess.ProcessState.NotRunning:process.kill()
            process.deleteLater()
            timer.deleteLater()

        def failed(*_):
            if stopped:return
            stop()
            complete(True)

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
            try:collect(output,candidates)
            except ValueError:
                failed()
                return
            stop()
            complete()

        def send_image():
            if stopped:return
            buf=QBuffer()
            buf.open(QIODevice.OpenModeFlag.WriteOnly)
            if not prepared.save(buf,'PNG'):
                failed()
                return
            if process.write(buf.data())!=buf.size():
                failed()
                return
            process.closeWriteChannel()

        if available:
            active.append(stop)
            process.setWorkingDirectory(str(engine.parent))
            process.setStandardErrorFile(QProcess.nullDevice())
            process.started.connect(send_image)
            process.readyReadStandardOutput.connect(drain)
            process.errorOccurred.connect(failed)
            process.finished.connect(finished)
            timer.timeout.connect(failed)
            timer.start(30000)
            process.start(str(engine),['stdin','stdout','-l','eng','--psm','11','tsv'])
    advance.timeout.connect(next_region)
    cancel.clicked.connect(invalidate)
    batch=profile_controls(profile_row, picture, mode, area, rescan, start if available else None, ship)
    picture.changed.connect(invalidate)
    mode.currentIndexChanged.connect(invalidate)
    reset.clicked.connect(picture.reset)
    scan.clicked.connect(rescan)
    scan.setEnabled(available)
    if (auto_profiles or ship) and batch.isEnabled():batch.click()
    elif available:rescan()
    buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
    buttons.button(QDialogButtonBox.StandardButton.Ok).setText('Confirm current readings')
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    def present():
        if dialog.exec()!=QDialog.DialogCode.Accepted:return {}
        values={}
        for key,field in fields.items():
            if key=='environment_breathable':
                if field.currentIndex():values[key]=field.currentIndex()==1
            elif field.value()>=0:values[key]=field.value()
        return values
    def cleanup():
        invalidate()
        picture.clear()
        dialog.deleteLater()
    return PreparedReview(lambda:bool(active or jobs),present,cleanup)
