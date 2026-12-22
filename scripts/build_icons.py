"""Draw the small stylesheet icons and compile them into sc_copilot/icons_rc.py (needs PySide6 with pyside6-rcc).

Qt stylesheets can only take pictures from files or Qt resources; a compiled resource needs no extra packaging.
"""
import os
import subprocess
import tempfile
from pathlib import Path

INK={'check':'#201a2b','down':'#c9c2d6','up':'#c9c2d6'}
INK.update({'check-light':'#ffffff','down-light':'#4a4458','up-light':'#4a4458'})      # for the light look
LINES={'check':((12,25),(21,34),(37,15)),'down':((13,19),(24,30),(35,19)),'up':((13,30),(24,19),(35,30))}
LINES.update({name+'-light':points for name,points in LINES.items()})


def draw(folder):
    from PySide6.QtCore import QPointF,Qt
    from PySide6.QtGui import QColor,QImage,QPainter,QPen
    for name,points in LINES.items():
        image=QImage(48,48,QImage.Format.Format_ARGB32);image.fill(0);p=QPainter(image);p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(INK[name]),6 if name.startswith('check') else 5,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin))
        p.drawPolyline([QPointF(*xy) for xy in points]);p.end();image.save(str(folder/(name+'.png')))


def main():
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    target=Path(__file__).resolve().parents[1]/'sc_copilot'/'icons_rc.py'
    with tempfile.TemporaryDirectory() as temp:
        folder=Path(temp);draw(folder)
        (folder/'icons.qrc').write_text('<RCC><qresource prefix="/nexus">'+''.join(f'<file>{n}.png</file>' for n in LINES)+'</qresource></RCC>',encoding='utf-8')
        subprocess.run(['pyside6-rcc','--format-version','2','-o',str(target),str(folder/'icons.qrc')],check=True)
    print('Wrote',target.name)


if __name__=='__main__':main()
