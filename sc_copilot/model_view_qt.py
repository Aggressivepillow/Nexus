"""The 3D page: ships and outfits the owner's add-on converted, turned with the mouse, parts on and off (logic in model_view.py).

The picture is drawn off screen with OpenGL and painted like any other image, so the main window stays an ordinary window.
"""
import math

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import (QImage, QMatrix3x3, QMatrix4x4, QOffscreenSurface, QOpenGLContext, QPainter, QSurfaceFormat, QVector3D,
                           QVector4D)
from PySide6.QtOpenGL import (QOpenGLBuffer, QOpenGLFramebufferObject, QOpenGLFramebufferObjectFormat, QOpenGLShader,
                              QOpenGLShaderProgram, QOpenGLTexture)
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton,
                               QScrollArea, QSplitter, QVBoxLayout, QWidget)
from shiboken6 import VoidPtr

from . import model_view
from .core import DATA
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
    float r = rough, mt = metal;
    if (hasSurface) { vec4 s = texture2D(surfaceMap, st); r *= s.g; mt *= s.b; }
    float sun = max(dot(n, key), 0.0), sky = 0.5 + 0.5 * n.y, front = max(dot(n, v), 0.0);
    float shine = pow(max(dot(n, normalize(key + v)), 0.0), mix(120.0, 4.0, r)) * (1.0 - r * 0.8);
    vec3 lit = base.rgb * (0.16 + 0.34 * sky + 1.1 * sun + 0.25 * front) * (1.0 - 0.35 * mt);
    lit += mix(vec3(0.04), base.rgb, mt) * (shine * 2.0 + mt * 0.35 * sky);
    gl_FragColor = vec4(pow(clamp(lit, 0.0, 1.0), vec3(1.0 / 2.2)), base.a);
}
"""

GL_TRIANGLES, GL_DEPTH_TEST, GL_BLEND, GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA = 0x0004, 0x0B71, 0x0BE2, 0x0302, 0x0303
GL_COLOR_BUFFER_BIT, GL_DEPTH_BUFFER_BIT, GL_FLOAT = 0x4000, 0x0100, 0x1406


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

    def draw(self, width, height, yaw, pitch, zoom, hidden, background):
        """The picture as a QImage. yaw and pitch in degrees; zoom 1 fits the whole model."""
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
            program = self.program
            program.bind()
            program.setUniformValue('eye', eye)
            program.setUniformValue('key', light)
            for unit, name in enumerate(('colorMap', 'normalMap', 'surfaceMap')):
                program.setUniformValue1i(program.uniformLocation(name), unit)
            shown = [d for d in self.model['draws'] if d['part'] not in hidden]
            for see_through in (False, True):
                if see_through:
                    gl.glEnable(GL_BLEND)
                    gl.glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
                    gl.glDepthMask(False)
                for item in shown:
                    if item['blend'] == see_through:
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
    """The picture. Drag to turn, wheel to zoom, double-click to start over."""
    def __init__(self):
        super().__init__()
        self.renderer, self.image, self.hidden_parts, self.drag = None, None, set(), None
        self.message = 'Nothing to show yet.'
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

    def close_model(self, message):
        self.message, self.image = message, None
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
                                            self.zoom, self.hidden_parts, self.palette().window().color())
        except RuntimeError as exc:
            self.message, self.image, self.renderer = str(exc), None, None

    def paintEvent(self, event):
        if self.image is None and self.renderer is not None and self.renderer.model is not None:
            self.render_now()
        painter = QPainter(self)
        if self.image is not None:
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawImage(self.rect(), self.image)
        else:
            painter.setPen(COLORS['muted'])
            painter.drawText(self.rect().adjusted(20, 20, -20, -20), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self.message)
        painter.end()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.image = None

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag = event.position()

    def mouseReleaseEvent(self, event):
        self.drag = None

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


class ModelPage(QWidget):
    def __init__(self, folder=None):
        super().__init__()
        self.folder = folder or DATA
        self.found, self.shown, self.looked = [], None, False
        self.items, self.loaded, self.base, self.picks, self.combos = {}, {}, None, {}, {}
        self.saved = model_view.read_choices(self.folder)
        column = QVBoxLayout(self)
        column.setContentsMargins(14, 10, 8, 8)
        self.split = QSplitter(Qt.Orientation.Horizontal)
        self.split.setChildrenCollapsible(False)
        self.split.setHandleWidth(10)
        column.addWidget(self.split, 1)
        left = QWidget()
        lines = QVBoxLayout(left)
        lines.setContentsMargins(0, 0, 0, 0)
        self.models = QListWidget()
        self.models.setAccessibleName('Converted ships and outfits')
        self.models.setWordWrap(True)
        self.again = QPushButton('Look again')
        lines.addWidget(self.models, 2)
        lines.addWidget(self.again)
        lines.addWidget(words('Parts', 'sectionHeading'))
        self.parts = QListWidget()
        self.parts.setAccessibleName('Parts of the model')
        self.parts.setWordWrap(True)
        lines.addWidget(self.parts, 2)
        self.attach_title = words('Attached', 'sectionHeading')
        lines.addWidget(self.attach_title)
        self.attach = QScrollArea()
        self.attach.setWidgetResizable(True)
        self.attach.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        lines.addWidget(self.attach, 4)
        self.attach_title.hide()
        self.attach.hide()
        left.setMinimumWidth(170)
        self.split.addWidget(left)
        self.view = ModelView()
        self.view.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.split.addWidget(self.view)
        self.split.setStretchFactor(1, 1)
        self.split.setSizes([230, 900])
        foot = QHBoxLayout()
        column.addLayout(foot)
        self.about = words('', 'quiet')
        foot.addWidget(self.about, 1)
        self.over = QPushButton('Reset view')
        foot.addWidget(self.over)
        self.again.clicked.connect(self.refresh)
        self.over.clicked.connect(self.view.reset)
        self.models.currentRowChanged.connect(self.open_row)
        self.parts.itemChanged.connect(self.switched)

    def showEvent(self, event):
        super().showEvent(event)
        if not self.looked:
            QTimer.singleShot(0, self.refresh)

    def refresh(self):
        self.looked = True
        keep = self.shown['id'] if self.shown else None
        everything = model_view.listing(self.folder)
        self.found = [m for m in everything if m['kind'] != 'item']
        self.items = {m['id']: m for m in everything if m['kind'] == 'item'}
        self.loaded = {}
        self.models.blockSignals(True)
        self.models.clear()
        for model in self.found:
            self.models.addItem(f"{model['name']}\n{'Ship' if model['kind'] == 'ship' else 'Outfit'}")
        self.models.blockSignals(False)
        self.shown = None
        if not self.found:
            self.parts.clear()
            self.draw_picks(None)
            self.view.close_model(EMPTY)
            self.about.setText('')
            return
        row = next((i for i, m in enumerate(self.found) if m['id'] == keep), 0)
        self.models.setCurrentRow(row)
        if self.shown is None:
            self.open_row(row)

    def open_row(self, row):
        if not 0 <= row < len(self.found):
            return
        entry = self.found[row]
        self.parts.blockSignals(True)
        self.parts.clear()
        self.parts.blockSignals(False)
        self.draw_picks(None)
        self.setCursor(Qt.CursorShape.WaitCursor)
        try:
            self.base = model_view.load(entry['path'])
        except (OSError, ValueError) as exc:
            self.fail(exc)
            return
        finally:
            self.unsetCursor()
        self.shown = entry
        self.picks = model_view.chosen(entry, self.saved, self.items)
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
        self.draw_picks(entry)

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
        said = (f"{entry['name']} · {size} m · made from game version {entry['version'] or 'unknown'}. "
                'Drag to turn, scroll to zoom.')
        self.about.setText(said + (' Could not read: ' + ', '.join(broken) + '.' if broken else ''))
        return True

    def draw_picks(self, entry):
        """One pick list per attach point."""
        self.combos = {}
        holder = QWidget()
        holder.setObjectName('cardBody')
        holder.setMinimumWidth(1)
        lines = QVBoxLayout(holder)
        lines.setContentsMargins(0, 0, 4, 0)
        lines.setSpacing(3)
        for point in entry['points'] if entry else ():
            size = point['sizes']
            title = point['name'] + ('' if size is None else f' · size {size[0]}' if size[0] == size[1] else f' · size {size[0]} to {size[1]}')
            lines.addWidget(words(title))
            box = PageComboBox()
            box.setAccessibleName(point['name'])
            box.setMinimumContentsLength(10)
            box.setSizeAdjustPolicy(box.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            box.addItem('Nothing', '')
            for ident, item in self.items.items():
                if model_view.fits(point, item):
                    box.addItem(item['name'], ident)
            box.setCurrentIndex(max(0, box.findData(self.picks.get(point['name'], ''))))
            box.activated.connect(lambda at, name=point['name'], box=box: self.pick(name, box.itemData(at)))
            lines.addWidget(box)
            self.combos[point['name']] = box
        lines.addStretch(1)
        self.attach.setWidget(holder)
        has = bool(entry and entry['points'])
        self.attach_title.setVisible(has)
        self.attach.setVisible(has)

    def pick(self, point, ident):
        if self.shown is None or self.picks.get(point, '') == ident:
            return
        self.picks[point] = ident
        self.saved.setdefault(self.shown['id'], {})[point] = ident
        try:
            model_view.write_choices(self.folder, self.saved)
        except (OSError, ValueError):
            pass                                   # the choice still shows; it is only not remembered
        self.show_model(keep=True)

    def switched(self, item):
        self.view.show_part(item.data(Qt.ItemDataRole.UserRole), item.checkState() == Qt.CheckState.Checked)
