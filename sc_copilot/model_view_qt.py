"""The 3D page: the model of a ship or character on the left, its item sockets and figures on the right (logic in model_view.py
and model_stats.py).

The picture is drawn off screen with OpenGL and painted like any other image, so the main window stays an ordinary window.
"""
import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QImage, QMatrix3x3, QMatrix4x4, QOffscreenSurface, QOpenGLContext, QPainter, QPen, QSurfaceFormat, QVector3D,
                           QVector4D)
from PySide6.QtOpenGL import (QOpenGLBuffer, QOpenGLFramebufferObject, QOpenGLFramebufferObjectFormat, QOpenGLShader,
                              QOpenGLShaderProgram, QOpenGLTexture)
from PySide6.QtWidgets import (QCheckBox, QGridLayout, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QPushButton, QScrollArea, QSizePolicy, QSplitter, QVBoxLayout, QWidget)
from shiboken6 import VoidPtr

from . import model_stats, model_view
from .core import DATA
from .mission_lifecycle import private_mode
from .theme import COLORS
from .wheel_guard import PageComboBox

FIELD = 35.0            # degrees the camera sees, top to bottom
MAX_SIDE = 2400         # pixels of the drawn picture

VERTEX = """
attribute vec3 position; attribute vec3 normal; attribute vec2 uv;
uniform mat4 mvp; uniform mat4 model; uniform mat3 turn;
varying vec3 at; varying vec3 facing; varying vec2 st;
void main() { at = vec3(model * vec4(position, 1.0)); facing = turn * normal; st = uv; gl_Position = mvp * vec4(position, 1.0); }
"""
# Key light from the camera's side, a softer one from above, and a rough highlight. Normal maps are laid on from screen slopes.
FRAGMENT = """
uniform vec4 tint; uniform float metal; uniform float rough; uniform vec3 eye; uniform vec3 key;
uniform sampler2D colorMap; uniform sampler2D normalMap; uniform sampler2D surfaceMap;
uniform bool hasColor; uniform bool hasNormal; uniform bool hasSurface; uniform bool hasShape;
uniform bool holo; uniform vec3 light; uniform float picked; uniform float line;
varying vec3 at; varying vec3 facing; varying vec2 st;
void main() {
    vec4 base = tint;
    if (hasColor) { vec4 t = texture2D(colorMap, st); base *= vec4(pow(t.rgb, vec3(2.2)), t.a); }
    vec3 v = normalize(eye - at);
    vec3 n = hasShape ? normalize(facing) : normalize(cross(dFdx(at), dFdy(at)));
    if (dot(n, v) < 0.0) n = -n;
    if (hasNormal) {
        vec3 p1 = dFdx(at), p2 = dFdy(at); vec2 u1 = dFdx(st), u2 = dFdy(st);
        vec3 a = cross(p2, n), b = cross(n, p1);
        vec3 t = a * u1.x + b * u2.x, s = a * u1.y + b * u2.y;
        float m = max(dot(t, t), dot(s, s));
        if (m > 0.0) { vec3 d = texture2D(normalMap, st).xyz * 2.0 - 1.0; n = normalize(mat3(t / sqrt(m), s / sqrt(m), n) * d); }
    }
    if (holo) {
        float rim = pow(1.0 - max(dot(n, v), 0.0), 2.0);
        float scan = 0.82 + 0.18 * step(0.5, fract(at.y * line));
        float grain = dot(base.rgb, vec3(0.3, 0.6, 0.1));
        gl_FragColor = vec4(light * (0.07 + 0.14 * grain + 0.45 * rim + picked * 0.35) * scan, 1.0);
        return;
    }
    float r = rough, mt = metal;
    if (hasSurface) { vec4 s = texture2D(surfaceMap, st); r *= s.g; mt *= s.b; }
    float sun = max(dot(n, key), 0.0), sky = 0.5 + 0.5 * n.y, front = max(dot(n, v), 0.0);
    float shine = pow(max(dot(n, normalize(key + v)), 0.0), mix(120.0, 4.0, r)) * (1.0 - r * 0.8);
    vec3 lit = base.rgb * (0.16 + 0.34 * sky + 1.1 * sun + 0.25 * front) * (1.0 - 0.35 * mt);
    lit += mix(vec3(0.04), base.rgb, mt) * (shine * 2.0 + mt * 0.35 * sky);
    vec3 shown = pow(clamp(lit, 0.0, 1.0), vec3(1.0 / 2.2));
    gl_FragColor = vec4(mix(shown, light, picked * (0.25 + 0.5 * pow(1.0 - front, 2.0))), base.a);
}
"""

GL_TRIANGLES, GL_DEPTH_TEST, GL_BLEND, GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA = 0x0004, 0x0B71, 0x0BE2, 0x0302, 0x0303
GL_COLOR_BUFFER_BIT, GL_DEPTH_BUFFER_BIT, GL_FLOAT = 0x4000, 0x0100, 0x1406
GL_ONE = 1


class Renderer:
    """One model on the graphics card, drawn into an image. Raises RuntimeError where OpenGL can't be had."""
    def __init__(self):
        form = QSurfaceFormat()
        form.setDepthBufferSize(24)
        self.context = QOpenGLContext()
        self.context.setFormat(form)
        if not self.context.create():
            raise RuntimeError('This PC did not give Nexus a 3D drawing surface.')
        self.surface = QOffscreenSurface()
        self.surface.setFormat(self.context.format())
        self.surface.create()
        self.current()
        self.gl = self.context.functions()
        self.program = QOpenGLShaderProgram()
        if not (self.program.addShaderFromSourceCode(QOpenGLShader.ShaderTypeBit.Vertex, VERTEX)
                and self.program.addShaderFromSourceCode(QOpenGLShader.ShaderTypeBit.Fragment, FRAGMENT)):
            raise RuntimeError('This graphics driver could not prepare the 3D view.')
        for number, name in enumerate(('position', 'normal', 'uv')):
            self.program.bindAttributeLocation(name, number)
        if not self.program.link():
            raise RuntimeError('This graphics driver could not prepare the 3D view.')
        self.buffers, self.textures, self.model, self.target = {}, {}, None, None
        self.lens = None          # the camera of the last picture, to find points of the model on screen

    def current(self):
        if not self.context.makeCurrent(self.surface):
            raise RuntimeError('The 3D drawing surface was lost.')

    def buffer(self, data, kind=QOpenGLBuffer.Type.VertexBuffer):
        made = QOpenGLBuffer(kind)
        if not made.create() or not made.bind():
            raise RuntimeError('The graphics card did not take the model.')
        made.allocate(data, len(data))
        made.release()
        return made

    def clear(self):
        self.current()
        for shape in self.buffers.values():
            for item in shape.values():
                if item is not None:
                    item[0].destroy()
        for texture in self.textures.values():
            if texture is not None:
                texture.destroy()
        self.buffers, self.textures, self.model = {}, {}, None

    def show(self, model):
        self.clear()
        for key, shape in model['meshes'].items():
            made = {}
            for name in ('position', 'normal', 'uv'):
                made[name] = None if shape[name] is None else (self.buffer(shape[name][0]), shape[name][1], shape[name][2])
            data, kind, _, count = shape['indices']
            made['indices'] = (self.buffer(data, QOpenGLBuffer.Type.IndexBuffer), kind, count)
            self.buffers[key] = made
        for number, data in model['images'].items():
            image = QImage.fromData(data)
            if image.isNull() or image.width() > 8192 or image.height() > 8192:
                self.textures[number] = None
                continue
            texture = QOpenGLTexture(image.convertToFormat(QImage.Format.Format_RGBA8888))
            texture.setMinificationFilter(QOpenGLTexture.Filter.LinearMipMapLinear)
            texture.setMagnificationFilter(QOpenGLTexture.Filter.Linear)
            texture.setWrapMode(QOpenGLTexture.WrapMode.Repeat)
            self.textures[number] = texture
        self.model = model

    def draw(self, width, height, yaw, pitch, zoom, hidden, background, glow=None, picked=None, holo=False, tilt=None):
        """The picture as a QImage. yaw and pitch in degrees; zoom 1 fits the whole model. `picked` is a part number to
        light up in the `glow` colour; holo draws the whole model as a hologram in that colour. tilt=(bank, climb) in degrees
        turns the model itself: right wing down and nose up, for a ship that faces -z."""
        self.current()
        if self.target is None or (self.target.width(), self.target.height()) != (width, height):
            form = QOpenGLFramebufferObjectFormat()
            form.setAttachment(QOpenGLFramebufferObject.Attachment.Depth)
            form.setSamples(4)
            self.target = QOpenGLFramebufferObject(width, height, form)
        self.target.bind()
        gl = self.gl
        gl.glViewport(0, 0, width, height)
        gl.glClearColor(background.redF(), background.greenF(), background.blueF(), 1.0)
        gl.glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
        gl.glEnable(GL_DEPTH_TEST)
        if self.model:
            low, high = self.model['low'], self.model['high']
            middle = QVector3D(*((a + b) / 2 for a, b in zip(low, high)))
            radius = max(.01, math.dist(low, high) / 2)
            narrow = min(1.0, width / max(1, height))
            away = radius / math.sin(math.atan(math.tan(math.radians(FIELD / 2)) * narrow)) / zoom
            around, up = math.radians(yaw), math.radians(pitch)
            eye = middle + QVector3D(math.cos(up) * math.sin(around), math.sin(up), math.cos(up) * math.cos(around)) * away
            lens = QMatrix4x4()
            lens.perspective(FIELD, width / max(1, height), max(radius / 200, away - radius * 3), away + radius * 3)
            lens.lookAt(eye, middle, QVector3D(0, 1, 0))
            light = QVector3D(math.sin(around + .7) * .7, .65, math.cos(around + .7) * .7).normalized()
            if tilt:
                turned = QMatrix4x4()
                turned.translate(middle)
                turned.rotate(-tilt[0], 0, 0, 1)
                turned.rotate(tilt[1], 1, 0, 0)
                turned.translate(-middle)
                lens = lens * turned
                eye = turned.inverted()[0].map(eye)          # the rim light is worked out in the model's own space
            program = self.program
            program.bind()
            program.setUniformValue('eye', eye)
            program.setUniformValue('key', light)
            self.lens = lens
            program.setUniformValue1i(program.uniformLocation('holo'), int(holo))
            colour = glow or background
            program.setUniformValue('light', QVector3D(colour.redF(), colour.greenF(), colour.blueF()))
            program.setUniformValue1f(program.uniformLocation('line'), float(60 / radius))
            for unit, name in enumerate(('colorMap', 'normalMap', 'surfaceMap')):
                program.setUniformValue1i(program.uniformLocation(name), unit)
            shown = [d for d in self.model['draws'] if d['part'] not in hidden]
            if holo:                                  # light added up, so the far side shows through
                gl.glDisable(GL_DEPTH_TEST)
            for see_through in (True,) if holo else (False, True):
                if see_through:
                    gl.glEnable(GL_BLEND)
                    gl.glBlendFunc(GL_ONE, GL_ONE) if holo else gl.glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
                    gl.glDepthMask(False)
                for item in shown:
                    if holo or item['blend'] == see_through:
                        program.setUniformValue1f(program.uniformLocation('picked'), 1.0 if item['part'] == picked else 0.0)
                        self.one(program, lens, item)
            gl.glDepthMask(True)
            gl.glDisable(GL_BLEND)
            program.release()
        self.target.release()
        return self.target.toImage()

    def one(self, program, lens, item):
        m = item['matrix']
        place = QMatrix4x4(*(m[row + 4 * col] for row in range(4) for col in range(4)))
        turn = place.normalMatrix()
        program.setUniformValue('model', place)
        program.setUniformValue('mvp', lens * place)
        program.setUniformValue(program.uniformLocation('turn'), turn if isinstance(turn, QMatrix3x3) else QMatrix3x3())
        program.setUniformValue('tint', QVector4D(*item['color']))
        program.setUniformValue1f(program.uniformLocation('metal'), float(item['metal']))
        program.setUniformValue1f(program.uniformLocation('rough'), float(item['rough']))
        shape = self.buffers[item['mesh']]
        for unit, (name, flag) in enumerate((('color', 'hasColor'), ('normal', 'hasNormal'), ('surface', 'hasSurface'))):
            texture = self.textures.get(item['textures'].get(name))
            usable = texture is not None and shape['uv'] is not None
            program.setUniformValue1i(program.uniformLocation(flag), int(usable))
            if usable:
                texture.bind(unit)
        program.setUniformValue1i(program.uniformLocation('hasShape'), int(shape['normal'] is not None))
        for number, name in enumerate(('position', 'normal', 'uv')):
            if shape[name] is None:
                program.disableAttributeArray(number)
                continue
            data, kind, wide = shape[name]
            data.bind()
            program.enableAttributeArray(number)
            program.setAttributeBuffer(number, kind, 0, wide)
            data.release()
        indices, kind, count = shape['indices']
        indices.bind()
        self.gl.glDrawElements(GL_TRIANGLES, count, kind, VoidPtr(0))    # from the start of the bound buffer
        indices.release()


class ModelView(QWidget):
    """The picture. Drag to turn, wheel to zoom, double-click to start over, click a ring to choose that socket."""
    ringed = Signal(str)

    def __init__(self):
        super().__init__()
        self.renderer, self.image, self.hidden_parts, self.drag = None, None, set(), None
        self.message = 'Nothing to show yet.'
        self.marks, self.rings, self.picked, self.holo, self.pressed = [], [], None, False, None
        self.setMinimumSize(240, 200)
        self.setAccessibleName('3D view')
        self.reset()

    def reset(self):
        self.yaw, self.pitch, self.zoom = 35.0, 15.0, 1.0
        self.again()

    def open(self, model, keep=False):
        """Show a parsed model; keep=True leaves the camera and switched-off parts (something was attached).
        Returns False, with the reason on screen, where it can't be drawn."""
        try:
            if self.renderer is None:
                self.renderer = Renderer()
            self.renderer.show(model)
        except RuntimeError as exc:
            self.close_model(str(exc))
            return False
        self.message = ''
        if keep:
            self.again()
        else:
            self.hidden_parts = set()
            self.reset()
        return True

    def mark(self, marks, picked=None):
        """marks: [(name, (x, y, z), filled)] ringed on the picture; picked: (name, part number) of the chosen socket."""
        self.marks, self.picked = marks, picked
        self.again()

    def hologram(self, on):
        self.holo = bool(on)
        self.again()

    def close_model(self, message):
        self.message, self.image, self.marks, self.rings, self.picked = message, None, [], [], None
        if self.renderer is not None:
            try:
                self.renderer.clear()
            except RuntimeError:
                self.renderer = None
        self.update()

    def show_part(self, part, on):
        self.hidden_parts.discard(part) if on else self.hidden_parts.add(part)
        self.again()

    def again(self):
        self.image = None
        self.update()

    def render_now(self):
        ratio = self.devicePixelRatioF()
        width, height = self.width() * ratio, self.height() * ratio
        shrink = min(1.0, MAX_SIDE / max(width, height, 1))
        try:
            self.image = self.renderer.draw(max(1, int(width * shrink)), max(1, int(height * shrink)), self.yaw, self.pitch,
                                            self.zoom, self.hidden_parts, self.palette().window().color(),
                                            QColor(COLORS['accent']), self.picked[1] if self.picked else None, self.holo)
        except RuntimeError as exc:
            self.message, self.image, self.renderer = str(exc), None, None

    def paintEvent(self, event):
        if self.image is None and self.renderer is not None and self.renderer.model is not None:
            self.render_now()
        painter = QPainter(self)
        if self.image is not None:
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawImage(self.rect(), self.image)
            self.draw_rings(painter)
        else:
            painter.setPen(COLORS['muted'])
            painter.drawText(self.rect().adjusted(20, 20, -20, -20), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self.message)
        painter.end()

    def draw_rings(self, painter):
        """A ring on the picture where each socket is; the chosen one is named."""
        self.rings = []
        if self.renderer is None or self.renderer.lens is None:
            return
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        chosen = self.picked[0] if self.picked else None
        for name, place, filled in self.marks:
            seen = self.renderer.lens.map(QVector4D(*place, 1.0))
            if seen.w() <= 0:
                continue
            spot = QPointF((seen.x() / seen.w() + 1) / 2 * self.width(), (1 - seen.y() / seen.w()) / 2 * self.height())
            self.rings.append((name, spot))
            painter.setPen(QPen(QColor(COLORS['accent' if name == chosen else 'muted']), 2.5 if name == chosen else 1.5))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            size = 10 if name == chosen else 6
            painter.drawEllipse(spot, size, size)
            if not filled:
                painter.drawLine(spot + QPointF(-3, 0), spot + QPointF(3, 0))
                painter.drawLine(spot + QPointF(0, -3), spot + QPointF(0, 3))
            if name == chosen:
                tag = QRectF(painter.fontMetrics().boundingRect(name)).adjusted(-7, -3, 7, 3).translated(spot + QPointF(20, 5))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(COLORS['surface']))
                painter.drawRoundedRect(tag, 5, 5)
                painter.setPen(QColor(COLORS['title']))
                painter.drawText(spot + QPointF(20, 5), name)

    def ring_at(self, spot):
        near = [(math.hypot(p.x() - spot.x(), p.y() - spot.y()), name) for name, p in self.rings]
        return min(near)[1] if near and min(near)[0] <= 14 else None

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.image = None

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag = self.pressed = event.position()

    def mouseReleaseEvent(self, event):
        clicked = self.pressed is not None and (event.position() - self.pressed).manhattanLength() < 5
        self.drag = self.pressed = None
        name = self.ring_at(event.position()) if clicked else None
        if name:
            self.ringed.emit(name)

    def mouseMoveEvent(self, event):
        if self.drag is None:
            return
        moved, self.drag = event.position() - self.drag, event.position()
        self.turn(moved.x(), moved.y())

    def turn(self, across, down):
        self.yaw = (self.yaw - across * .45) % 360
        self.pitch = max(-85.0, min(85.0, self.pitch + down * .45))
        self.again()

    def wheelEvent(self, event):
        self.zoom = max(.4, min(8.0, self.zoom * 1.0015 ** event.angleDelta().y()))
        self.again()
        event.accept()

    def mouseDoubleClickEvent(self, event):
        self.reset()

    def keyPressEvent(self, event):
        step = {Qt.Key.Key_Left: (20, 0), Qt.Key.Key_Right: (-20, 0), Qt.Key.Key_Up: (0, -20), Qt.Key.Key_Down: (0, 20)}.get(event.key())
        if step:
            self.turn(*step)
        else:
            super().keyPressEvent(event)


def words(text, name='cardNote'):
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    label.setObjectName(name)
    return label


EMPTY = ('No 3D models yet. Your separate add-on makes them from your own game files and saves them in the models folder '
         'of Nexus. Press Look again after it has run.')


NARROW = 760       # below this the sockets go under the model
NOW = 'Current'    # the first entry of the builds list: what is on the model now


def plain():
    widget = QWidget()
    widget.setObjectName('cardBody')
    widget.setMinimumWidth(1)
    return widget


def combo(name, length):
    box = PageComboBox()
    box.setAccessibleName(name)
    box.setMinimumContentsLength(length)
    box.setSizeAdjustPolicy(box.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    return box


def empty(layout):
    while layout.count():
        old = layout.takeAt(0).widget()
        if old is not None:
            old.hide()
            old.deleteLater()


class Socket(QPushButton):
    """One socket. Drop something from the list on it, or right-click it to empty it."""
    dropped = Signal(str)
    emptied = Signal()

    def __init__(self, source):
        super().__init__()
        self.source = source
        self.setAcceptDrops(True)

    def dragEnterEvent(self, event):
        if event.source() is self.source:
            event.acceptProposedAction()

    def dropEvent(self, event):
        entry = self.source.currentItem()
        if event.source() is self.source and entry is not None:
            event.acceptProposedAction()
            self.dropped.emit(entry.data(Qt.ItemDataRole.UserRole))

    def contextMenuEvent(self, event):
        self.emptied.emit()


class ModelPage(QWidget):
    def __init__(self, owner=None, folder=None):
        super().__init__()
        self.owner, self.folder = owner, folder or DATA
        self.found, self.shown, self.looked = [], None, False
        self.items, self.loaded, self.base, self.picks, self.sockets = {}, {}, None, {}, {}
        self.records, self.matched, self.chosen_point = None, {}, None
        self.saved = model_view.read_choices(self.folder)
        self.builds = model_view.read_builds(self.folder)
        column = QVBoxLayout(self)
        column.setContentsMargins(14, 10, 8, 8)

        top = QHBoxLayout()
        column.addLayout(top)
        self.models = combo('Converted ships and characters', 6)
        self.build = combo('Saved builds', 5)
        self.save = QPushButton('Save build')
        self.drop = QPushButton('Delete build')
        self.again = QPushButton('Look again')
        for name, box, stretch in (('Model', self.models, 2), ('Build', self.build, 1)):
            top.addWidget(QLabel(name))
            top.addWidget(box, stretch)
        for button in (self.save, self.drop, self.again):
            top.addWidget(button)

        self.split = QSplitter(Qt.Orientation.Horizontal)
        self.split.setChildrenCollapsible(False)
        self.split.setHandleWidth(10)
        column.addWidget(self.split, 1)
        self.view = ModelView()
        self.view.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.split.addWidget(self.view)

        self.panel = QScrollArea()
        self.panel.setWidgetResizable(True)
        self.panel.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inside = plain()
        side = QVBoxLayout(inside)
        side.setContentsMargins(0, 0, 8, 0)
        self.socket_title = words('Sockets', 'sectionHeading')
        side.addWidget(self.socket_title)
        holder = plain()
        self.grid = QGridLayout(holder)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setColumnStretch(0, 1)
        self.columns = 0
        side.addWidget(holder)
        self.choice_title = words('', 'sectionHeading')
        side.addWidget(self.choice_title)
        self.search = QLineEdit()
        self.search.setPlaceholderText('Search what fits')
        self.search.setAccessibleName('Search what fits')
        self.search.setClearButtonEnabled(True)
        side.addWidget(self.search)
        self.choices = QListWidget()
        self.choices.setDragEnabled(True)
        self.choices.setAccessibleName('Things that fit this socket')
        self.choices.setWordWrap(True)
        self.choices.setMinimumHeight(180)
        side.addWidget(self.choices)
        self.detail = words('')
        side.addWidget(self.detail)
        self.total_title = words('This build', 'sectionHeading')
        side.addWidget(self.total_title)
        holder = plain()
        self.figures = QVBoxLayout(holder)
        self.figures.setContentsMargins(0, 0, 0, 0)
        side.addWidget(holder)
        self.part_title = words('Parts shown', 'sectionHeading')
        side.addWidget(self.part_title)
        self.parts = QListWidget()
        self.parts.setAccessibleName('Parts of the model')
        self.parts.setWordWrap(True)
        self.parts.setMaximumHeight(130)
        side.addWidget(self.parts)
        side.addStretch(1)
        self.panel.setWidget(inside)
        self.panel.setMinimumWidth(300)
        self.split.addWidget(self.panel)
        self.split.setStretchFactor(0, 3)
        self.split.setStretchFactor(1, 2)
        self.split.setSizes([700, 430])

        foot = QHBoxLayout()
        column.addLayout(foot)
        self.about = words('', 'quiet')
        self.about.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        foot.addWidget(self.about, 1)
        self.holo = QCheckBox('Hologram')
        foot.addWidget(self.holo)
        self.over = QPushButton('Reset view')
        foot.addWidget(self.over)

        self.again.clicked.connect(self.refresh)
        self.over.clicked.connect(self.view.reset)
        self.holo.toggled.connect(self.view.hologram)
        self.models.currentIndexChanged.connect(self.open_row)
        self.build.activated.connect(self.load_build)
        self.save.clicked.connect(self.save_build)
        self.drop.clicked.connect(self.delete_build)
        self.parts.itemChanged.connect(self.switched)
        self.choices.itemClicked.connect(self.clicked)
        self.choices.itemActivated.connect(self.clicked)
        self.view.ringed.connect(self.choose)
        self.search.textChanged.connect(self.filter)
        self.split.splitterMoved.connect(lambda *_: self.arrange())
        self.draw_sockets()

    def showEvent(self, event):
        super().showEvent(event)
        if not self.looked:
            QTimer.singleShot(0, self.refresh)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        way = Qt.Orientation.Vertical if self.width() < NARROW else Qt.Orientation.Horizontal
        if self.split.orientation() != way:
            self.split.setOrientation(way)
        QTimer.singleShot(0, self.arrange)

    # ---- the models ----

    def refresh(self):
        self.looked = True
        keep = self.shown['id'] if self.shown else None
        everything = model_view.listing(self.folder)
        self.found = [m for m in everything if m['kind'] != 'item']
        self.items = {m['id']: m for m in everything if m['kind'] == 'item'}
        kb = getattr(self.owner, 'kb', None)
        self.loaded, self.matched, self.records = {}, {}, model_stats.Records(kb) if kb else None
        if kb:
            from .hull_schematic import catalog
            known={m['id'].casefold() for m in self.found}
            self.found.extend(m for m in catalog(kb) if m['id'] not in known)
        self.models.blockSignals(True)
        self.models.clear()
        for model in self.found:
            self.models.addItem('Schematic: '+model['name'] if 'schematic' in model else f"{'Ship' if model['kind'] == 'ship' else 'Character'}: {model['name']}")
        self.models.blockSignals(False)
        for widget in (self.models, self.build, self.save):
            widget.setEnabled(bool(self.found))
        if not self.found:
            self.shown = None
            self.drop.setEnabled(False)
            self.parts.clear()
            self.draw_sockets()
            self.view.close_model(EMPTY)
            self.about.setText('')
            return
        row = next((i for i, m in enumerate(self.found) if m['id'] == keep), 0)
        self.models.blockSignals(True)
        self.models.setCurrentIndex(row)
        self.models.blockSignals(False)
        self.open_row(row)

    def open_row(self, row):
        if not 0 <= row < len(self.found):
            return
        entry = self.found[row]
        self.parts.blockSignals(True)
        self.parts.clear()
        self.parts.blockSignals(False)
        self.shown, self.chosen_point = None, None
        self.draw_sockets()
        self.setCursor(Qt.CursorShape.WaitCursor)
        try:
            from .hull_schematic import build
            self.base = build(entry['schematic']) if 'schematic' in entry else model_view.load(entry['path'])
        except (OSError, ValueError) as exc:
            self.fail(exc)
            return
        finally:
            self.unsetCursor()
        self.shown = entry
        self.picks = model_view.chosen(entry, self.saved, self.items)
        self.chosen_point = entry['points'][0]['name'] if entry['points'] else None
        if not self.show_model(keep=False):
            return
        self.parts.blockSignals(True)
        for number, name in enumerate(self.base['parts']):
            item = QListWidgetItem(name)
            item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            item.setData(Qt.ItemDataRole.UserRole, number)
            item.setCheckState(Qt.CheckState.Checked)
            self.parts.addItem(item)
        self.parts.blockSignals(False)
        self.draw_sockets()
        self.draw_builds()
        for widget in (self.build,self.save):
            widget.setEnabled('schematic' not in entry)
        if 'schematic' in entry:self.drop.setEnabled(False)

    def fail(self, exc):
        self.view.close_model(str(exc) if isinstance(exc, ValueError) else 'That model file could not be read.')
        self.about.setText('')

    def item_model(self, ident):
        """An item's parsed model, read once; None when its file can't be used."""
        if ident not in self.loaded:
            try:
                self.loaded[ident] = model_view.load(self.items[ident]['path'])
            except (OSError, ValueError):
                self.loaded[ident] = None
        return self.loaded[ident]

    def show_model(self, keep):
        entry = self.shown
        attached, broken = [], []
        for point in entry['points']:
            ident = self.picks.get(point['name'], '')
            item = self.item_model(ident) if ident else None
            if ident and item is None:
                broken.append(self.items[ident]['name'])
            attached.append((point, ident, item))
        try:
            model = model_view.compose(self.base, attached)
        except ValueError as exc:
            self.fail(exc)
            return False
        if not self.view.open(model, keep):
            self.about.setText('')
            return False
        size = ' x '.join(f'{b - a:.1f}' for a, b in zip(model['low'], model['high']))
        said = f"{size} m · made from game version {entry['version'] or 'unknown'}. Drag to turn, scroll to zoom."
        if 'schematic' in entry:said=f'Approximate hull schematic · {size} m (width, height, length). No model sockets.'
        self.about.setText(said + (' Could not read: ' + ', '.join(broken) + '.' if broken else ''))
        self.about.setToolTip(self.about.text())
        self.mark()
        return True

    # ---- sockets ----

    def record(self, ident):
        if ident not in self.matched:
            self.matched[ident] = self.records.match(self.items[ident]) if self.records and ident in self.items else None
        return self.matched[ident]

    def name_of(self, ident):
        return model_stats.title(self.items[ident], self.record(ident)) if ident in self.items else 'Empty'

    def point(self, name):
        return next((p for p in self.shown['points'] if p['name'] == name), None) if self.shown else None

    def mark(self):
        """Ring each socket on the picture: the middle of what is in it, else the point itself."""
        marks, picked = [], None
        for number, point in enumerate(self.shown['points']):
            ident = self.picks.get(point['name'])
            item = self.item_model(ident) if ident else None
            if item is not None:
                middle = model_view.apply(point['matrix'], tuple((a + b) / 2 for a, b in zip(item['low'], item['high'])))
                marks.append((point['name'], tuple(middle), True))
            elif tuple(point['matrix']) != tuple(model_view.IDENTITY):      # armor pieces have no one spot when empty
                marks.append((point['name'], tuple(point['matrix'][12:15]), False))
            if point['name'] == self.chosen_point:
                picked = (point['name'], len(self.base['parts']) + number)
        self.view.mark(marks, picked)

    def draw_sockets(self):
        empty(self.grid)
        self.sockets = {}
        points = self.shown['points'] if self.shown else []
        for number, point in enumerate(points):
            ident = self.picks.get(point['name'], '')
            size = point['sizes']
            tag = '' if size is None else f' · S{size[0]}' if size[0] == size[1] else f' · S{size[0]}-{size[1]}'
            name = self.name_of(ident)
            button = Socket(self.choices)
            button.setObjectName('socket')
            button.setCheckable(True)
            button.setChecked(point['name'] == self.chosen_point)
            button.setProperty('filled', bool(ident))
            button.setMinimumWidth(1)
            button.setText(f"{point['name']}{tag}\n{name if len(name) <= 22 else name[:21] + '…'}")
            button.setAccessibleName(f"{point['name']}{tag}: {name}")
            button.setToolTip(f"{point['name']}{tag}: {name}\nRight-click to empty it.")
            button.clicked.connect(lambda _=False, key=point['name']: self.choose(key))
            button.dropped.connect(lambda ident, key=point['name']: self.drop_on(key, ident))
            button.emptied.connect(lambda key=point['name']: self.pick(key, ''))
            self.sockets[point['name']] = button
        self.arrange(anew=True)
        for widget in (self.socket_title, self.choice_title, self.search, self.choices, self.detail, self.total_title):
            widget.setVisible(bool(points))
        self.part_title.setVisible(self.shown is not None)
        self.parts.setVisible(self.shown is not None)
        self.draw_choices()
        self.draw_totals()

    def arrange(self, anew=False):
        """Two sockets side by side where both texts fit, else one under the other."""
        if not self.sockets:
            self.columns = 0
            return
        for button in self.sockets.values():
            button.ensurePolished()
        widest = max(button.sizeHint().width() for button in self.sockets.values())
        columns = 2 if 2 * widest + 8 <= self.panel.viewport().width() - 8 else 1
        if columns == self.columns and not anew:
            return
        self.columns = columns
        for number, button in enumerate(self.sockets.values()):
            self.grid.addWidget(button, number // columns, number % columns)
        self.grid.setColumnStretch(1, columns - 1)

    def draw_choices(self):
        self.choices.clear()
        point = self.point(self.chosen_point)
        if point is None:
            self.detail.setText('')
            return
        self.choice_title.setText(f"Fits {point['name']}")
        now = self.picks.get(point['name'], '')
        fitting = [i for i, item in self.items.items() if model_view.fits(point, item)]

        def order(ident):               # things with records first, strongest first, then by name
            row = self.record(ident)
            return (row is None, -model_stats.strength(row), self.name_of(ident).casefold())

        for ident in [''] + sorted(fitting, key=order):
            text = 'Empty'
            if ident:
                figures = model_stats.short(self.items[ident], self.record(ident))
                text = self.name_of(ident) + (f'\n{figures}' if figures else '')
            entry = QListWidgetItem(text)
            entry.setData(Qt.ItemDataRole.UserRole, ident)
            self.choices.addItem(entry)
            if ident == now:
                self.choices.setCurrentItem(entry)
        self.filter()
        if now:
            figures = model_stats.lines(self.items[now], self.record(now))
            self.detail.setText(self.name_of(now) + '\n' + ' · '.join(figures))
        else:
            self.detail.setText('Nothing fitted here.' if fitting else 'Nothing converted fits here yet.')

    def filter(self):
        """Hide what the search words don't match."""
        wanted = self.search.text().casefold().split()
        for row in range(self.choices.count()):
            entry = self.choices.item(row)
            entry.setHidden(bool(entry.data(Qt.ItemDataRole.UserRole)) and not all(w in entry.text().casefold() for w in wanted))

    def drop_on(self, point, ident):
        """Something dragged onto a socket goes in only if it fits there."""
        spot = self.point(point)
        if spot and (not ident or ident in self.items and model_view.fits(spot, self.items[ident])):
            self.pick(point, ident)
        elif spot:
            self.about.setText(f'That does not fit {point}.')

    def draw_totals(self):
        empty(self.figures)
        if not self.shown or not self.shown['points']:
            return
        build, stock = [], []
        for point in self.shown['points']:
            for into, ident in ((build, self.picks.get(point['name'])), (stock, point['fitted'])):
                if ident and ident in self.items and model_view.fits(point, self.items[ident]):
                    into.append((point['type'], self.record(ident)))
        lines = model_stats.totals(build, stock)
        if not lines:
            self.figures.addWidget(words('Nothing fitted.'))
        for line in lines:
            was = f"  (came with {line['was']})" if line['was'] else ''
            label = words(f"{line['name']}: {line['value']}{was}" + (f"\n{line['note']}" if line['note'] else ''))
            if line['good'] is not None:
                label.setProperty('ink', 'accent' if line['good'] else 'caution')
            self.figures.addWidget(label)

    def choose(self, name):
        if self.point(name) is None:
            return
        self.chosen_point = name
        for key, button in self.sockets.items():
            button.setChecked(key == name)
        self.draw_choices()
        self.mark()

    def clicked(self, entry):
        self.pick(self.chosen_point, entry.data(Qt.ItemDataRole.UserRole))

    def pick(self, point, ident):
        if self.shown is None or point is None or self.picks.get(point, '') == ident:
            return
        self.picks[point] = ident
        self.saved.setdefault(self.shown['id'], {})[point] = ident
        self.chosen_point = point
        if self.show_model(keep=True):
            self.draw_sockets()
            self.build.setCurrentIndex(0)
            self.drop.setEnabled(False)
        self.remember(model_view.write_choices, self.saved)

    def remember(self, write, data):
        """Kept on disk unless private mode is on."""
        if private_mode(self.owner):
            return
        try:
            write(self.folder, data)
        except (OSError, ValueError):
            self.about.setText('That could not be saved on this PC. It stays until Nexus closes.')

    # ---- named builds ----

    def draw_builds(self, current=''):
        self.build.blockSignals(True)
        self.build.clear()
        self.build.addItem(NOW, '')
        for name in sorted(self.builds.get(self.shown['id'], {}) if self.shown else {}, key=str.casefold):
            self.build.addItem(name, name)
        self.build.setCurrentIndex(max(0, self.build.findData(current)))
        self.build.blockSignals(False)
        self.drop.setEnabled(self.build.currentIndex() > 0)

    def load_build(self, at):
        name = self.build.itemData(at)
        self.drop.setEnabled(bool(name))
        if not name or self.shown is None:
            return
        kept = self.builds.get(self.shown['id'], {}).get(name, {})
        self.picks = model_view.chosen(self.shown, {self.shown['id']: kept}, self.items)
        self.saved[self.shown['id']] = dict(self.picks)
        self.build.setCurrentIndex(at)
        if self.show_model(keep=True):
            self.draw_sockets()
        self.remember(model_view.write_choices, self.saved)

    def ask_name(self):
        name, ok = QInputDialog.getText(self, 'Save build', 'Name this build:', text=self.build.currentData() or '')
        return name.strip()[:60] if ok else ''

    def save_build(self):
        if self.shown is None:
            return
        name = self.ask_name()
        if not name:
            return
        mine = self.builds.setdefault(self.shown['id'], {})
        if name not in mine and len(mine) >= model_view.MAX_BUILDS:
            self.about.setText('This one has as many builds as Nexus keeps. Delete one first.')
            return
        mine[name] = dict(self.picks)
        self.draw_builds(name)
        self.remember(model_view.write_builds, self.builds)

    def delete_build(self):
        name = self.build.currentData()
        if self.shown and name and self.builds.get(self.shown['id'], {}).pop(name, None) is not None:
            self.draw_builds()
            self.remember(model_view.write_builds, self.builds)

    def switched(self, item):
        self.view.show_part(item.data(Qt.ItemDataRole.UserRole), item.checkState() == Qt.CheckState.Checked)
