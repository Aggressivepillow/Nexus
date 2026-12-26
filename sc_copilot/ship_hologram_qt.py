"""Draws the ship you are in as a hologram on the Ship display (logic in ship_hologram.py)."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QVector4D

from . import ship_hologram

SEEN_FROM = 34.0       # degrees above and behind the ship
ROOM = 1.12            # space left around the model for the shield ring
MAX_PIXELS = 720       # side of the drawn picture
REDRAW_S = 0.05        # the model is drawn at most 20 times a second; a still ship is not drawn again


class Hologram:
    def __init__(self, folder, loader=None):
        self.loader = loader or ship_hologram.Loader(folder)
        self.renderer = self.shown = self.image = self.key = None
        self.drawn, self.broken = 0.0, False

    def ready(self, ship_class):
        """True when there is a model to draw for this ship. Without 3D drawing on this PC it stays False."""
        model = None if self.broken else self.loader.get(ship_class)
        if model is None:
            return False
        if model is not self.shown:
            try:
                if self.renderer is None:
                    from .model_view_qt import Renderer
                    self.renderer = Renderer()
                self.renderer.show(model)
            except RuntimeError:
                self.broken = True
                return False
            self.shown, self.image, self.key = model, None, None
        return True

    def draw(self, p, box, now, bank, climb, colour):
        """Draw into the square `box`. Returns a function taking a model point to the screen, or None when it failed."""
        side = max(64, min(MAX_PIXELS, int(box.width() * p.device().devicePixelRatioF())))
        key = (side, round(bank), round(climb), colour.rgb())
        if self.image is None or (key != self.key and now - self.drawn >= REDRAW_S):
            try:
                self.image = self.renderer.draw(side, side, 0.0, SEEN_FROM, 1 / ROOM, (), QColor(0, 0, 0), colour,
                                                holo=True, tilt=(bank, climb))
            except RuntimeError:
                self.broken, self.shown = True, None
                return None
            self.key, self.drawn, self.lens = key, now, self.renderer.lens
        p.save()
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)   # black adds nothing: only the light shows
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawImage(box, self.image)
        p.restore()
        lens = self.lens

        def project(point):
            at = lens.map(QVector4D(point[0], point[1], point[2], 1.0))
            w = at.w() or 1e-6
            return QPointF(box.x() + (at.x() / w + 1) / 2 * box.width(), box.y() + (1 - at.y() / w) / 2 * box.height())
        return project
