"""A face for everyone on the crew (owner request 2026-12-22, Wingman AI's avatars as the example): a picture the player picks, or
their first letters on a colour of their own. Pictures are cut to a square, saved small in DATA/portraits under the member's name, and
never leave this PC. The same face is in the crew editor and beside their messages in the chat.
"""
import os
import re
import tempfile
import zlib
from pathlib import Path

from PySide6.QtCore import QRectF,Qt
from PySide6.QtGui import QColor,QFont,QImage,QPainter,QPainterPath,QPixmap

EDGE=256
HUES=(265,205,160,25,335,95,185,45)


def key(name):
    """The file name for a member: letters and digits only."""
    return re.sub(r'[^a-z0-9]+','-',name.casefold()).strip('-')[:60] if isinstance(name,str) else ''


def initials(name):
    words=re.findall(r'[^\W_]+',name);return ''.join(w[0] for w in words[:2]).upper() or '?'


class Portraits:
    def __init__(self,data_dir):self.folder=Path(data_dir)/'portraits';self.cache={}

    def path(self,name):return self.folder/(key(name)+'.png') if key(name) else None

    def has(self,name):path=self.path(name);return path is not None and path.is_file()

    def choose(self,name,source):
        """Save a picture as this member's face. Raises ValueError or OSError."""
        from .assisted_review import load_image
        target=self.path(name)
        if target is None:raise ValueError('Give them a name first.')
        image=load_image(Path(source));side=min(image.width(),image.height())
        if side<1:raise ValueError('That picture is empty.')
        image=image.copy((image.width()-side)//2,0 if image.height()>image.width() else (image.height()-side)//2,side,side)      # a tall picture keeps the top, where the face is
        image=image.scaled(EDGE,EDGE,Qt.AspectRatioMode.IgnoreAspectRatio,Qt.TransformationMode.SmoothTransformation)
        self.folder.mkdir(parents=True,exist_ok=True)
        fd,temp=tempfile.mkstemp(dir=self.folder,suffix='.part');os.close(fd)
        try:
            if not image.save(temp,'PNG'):raise OSError('not saved')
            os.replace(temp,target)
        finally:Path(temp).unlink(missing_ok=True)
        self.cache.clear()

    def remove(self,name):
        path=self.path(name)
        if path is not None:path.unlink(missing_ok=True)
        self.cache.clear()

    def rename(self,old,new):
        """Their picture goes along when the player gives them another name."""
        source,target=self.path(old),self.path(new)
        if source is not None and target is not None and source!=target and source.is_file():os.replace(source,target)
        self.cache.clear()

    def clear(self):
        """Every picture, with the rest of what the player saved about their crew."""
        if self.folder.is_dir():
            for path in self.folder.glob('*.png'):path.unlink(missing_ok=True)
        self.cache.clear()

    def face(self,name,size,ratio=1.0):
        """A round QPixmap of size logical pixels."""
        wanted=(key(name) or name,size,ratio)
        if wanted in self.cache:return self.cache[wanted]
        side=max(1,round(size*ratio));made=QPixmap(side,side);made.fill(Qt.GlobalColor.transparent)
        p=QPainter(made);p.setRenderHints(QPainter.RenderHint.Antialiasing|QPainter.RenderHint.SmoothPixmapTransform)
        round_=QPainterPath();round_.addEllipse(QRectF(0,0,side,side));p.setClipPath(round_)
        picture=QImage(str(self.path(name))) if self.has(name) else QImage()
        if not picture.isNull():p.drawImage(QRectF(0,0,side,side),picture)
        else:
            p.fillPath(round_,QColor.fromHsl(HUES[zlib.crc32(key(name).encode())%len(HUES)],95,88));p.setPen(QColor('#ffffff'))
            font=QFont();font.setPixelSize(max(6,round(side*.4)));font.setWeight(QFont.Weight.DemiBold);p.setFont(font);p.drawText(QRectF(0,0,side,side),Qt.AlignmentFlag.AlignCenter,initials(name))
        p.end();made.setDevicePixelRatio(ratio)
        if len(self.cache)>200:self.cache.clear()
        self.cache[wanted]=made;return made
