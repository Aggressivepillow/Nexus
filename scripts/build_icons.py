"""Draw Nexus's own icon and the small stylesheet icons (needs PySide6 with pyside6-rcc).

Writes sc_copilot/icons_rc.py (compiled pictures) and installer/nexus.ico (the exe and installer icon).

Qt stylesheets can only take pictures from files or Qt resources; a compiled resource needs no extra packaging.
"""
import os
import struct
import subprocess
import tempfile
from pathlib import Path

INK={'check':'#201a2b','down':'#c9c2d6','up':'#c9c2d6'}
INK.update({'check-light':'#ffffff','down-light':'#4a4458','up-light':'#4a4458'})      # for the light look
LINES={'check':((12,25),(21,34),(37,15)),'down':((13,19),(24,30),(35,19)),'up':((13,30),(24,19),(35,30))}
LINES.update({name+'-light':points for name,points in LINES.items()})
APP_SIZES=(16,20,24,32,40,48,64,128,256)


def draw(folder):
    from PySide6.QtCore import QPointF,Qt
    from PySide6.QtGui import QColor,QImage,QPainter,QPen
    for name,points in LINES.items():
        image=QImage(48,48,QImage.Format.Format_ARGB32);image.fill(0);p=QPainter(image);p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(INK[name]),6 if name.startswith('check') else 5,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin))
        p.drawPolyline([QPointF(*xy) for xy in points]);p.end();image.save(str(folder/(name+'.png')))


def app_icon(size):
    """Nexus's icon: an N made of joined points, lilac on a dark grey tile. Small sizes drop the points so it stays sharp."""
    from PySide6.QtCore import QPointF,QRectF,Qt
    from PySide6.QtGui import QColor,QImage,QLinearGradient,QPainter,QPen
    image=QImage(size,size,QImage.Format.Format_ARGB32_Premultiplied);image.fill(0);p=QPainter(image);p.setRenderHint(QPainter.RenderHint.Antialiasing);p.scale(size/256,size/256)
    tile=QLinearGradient(0,0,0,256);tile.setColorAt(0,QColor('#33323d'));tile.setColorAt(1,QColor('#17171c'))
    p.setBrush(tile);p.setPen(QPen(QColor('#5d4d78'),5));p.drawRoundedRect(QRectF(6,6,244,244),56,56)
    small=size<=32;points=[QPointF(*xy) for xy in ((72,184),(72,72),(184,184),(184,72))]
    p.setBrush(Qt.BrushStyle.NoBrush);p.setPen(QPen(QColor('#c6b1e4'),36 if small else 24,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin));p.drawPolyline(points)
    if not small:
        p.setPen(Qt.PenStyle.NoPen)
        for point in points:
            p.setBrush(QColor('#efe6fb'));p.drawEllipse(point,25,25);p.setBrush(QColor('#53435f'));p.drawEllipse(point,10,10)
    p.end();return image


def write_ico(target,folder):
    """One Windows icon file holding every size as a PNG."""
    pictures=[(size,(folder/f'app-{size}.png').read_bytes()) for size in APP_SIZES]
    offset=6+16*len(pictures);entries=b''
    for size,data in pictures:
        entries+=struct.pack('<BBBBHHII',size%256,size%256,0,0,1,32,len(data),offset);offset+=len(data)
    target.write_bytes(struct.pack('<HHH',0,1,len(pictures))+entries+b''.join(data for _,data in pictures))


def main():
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    from PySide6.QtGui import QGuiApplication
    app=QGuiApplication.instance() or QGuiApplication([])
    root=Path(__file__).resolve().parents[1];target=root/'sc_copilot'/'icons_rc.py'
    with tempfile.TemporaryDirectory() as temp:
        folder=Path(temp);draw(folder)
        for size in APP_SIZES:app_icon(size).save(str(folder/f'app-{size}.png'))
        write_ico(root/'installer'/'nexus.ico',folder)
        (folder/'icons.qrc').write_text('<RCC><qresource prefix="/nexus">'+''.join(f'<file>{n}.png</file>' for n in [*LINES,*(f'app-{s}' for s in APP_SIZES)])+'</qresource></RCC>',encoding='utf-8')
        subprocess.run(['pyside6-rcc','--format-version','2','-o',str(target),str(folder/'icons.qrc')],check=True)
    print('Wrote',target.name,'and installer/nexus.ico');del app


if __name__=='__main__':main()
