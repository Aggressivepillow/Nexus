"""The 3D page's facts: which converted models are on this PC and what is in one of them (no Qt).

Owner request 2026-12-23: ships and outfits in 3D. Nexus never opens the game's data files: the owner's separate add-on converts
them on their PC and leaves `<id>.glb` (plain glTF 2.0, everything inside the file) and `<id>.json` in DATA/models. Nothing from
the game is in this repository or the installer. The root's direct children are the parts the page can switch off.

A ship or outfit's note may list `points` (where something can be put on: name, type, sizes, matrix, fitted), and notes of kind
`item` describe the things that go there (type, size). The player's choices are kept in DATA/model_choices.json.
"""
import json
import math
import os
import struct
import tempfile
from pathlib import Path

FOLDER = 'models'
FORMAT = 'nexus-model-v1'
KINDS = ('ship', 'outfit', 'item')
CHOICES_FILE = 'model_choices.json'
BUILDS_FILE = 'model_builds.json'
MAX_BUILDS = 40        # named builds per ship or outfit
MAX_NOTE = 64 * 1024
MAX_POINTS = 100
MAX_FILE = 200 * 1024 * 1024
MAX_JSON = 16 * 1024 * 1024
MAX_MODELS = 3000
MAX_NODES = 20000
MAX_DEPTH = 64
MAX_DRAWS = 20000
SIZE = {5120: 1, 5121: 1, 5122: 2, 5123: 2, 5125: 4, 5126: 4}
WIDE = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}


def listing(folder):
    """[{id, name, kind, version, type, size, points, path}] in DATA/models, by kind and name. Broken notes are left out."""
    found = []
    try:
        notes = sorted((Path(folder) / FOLDER).glob('*.json'))[:MAX_MODELS]
    except OSError:
        return []
    for note in notes:
        model = note.with_suffix('.glb')
        try:
            with note.open('rb') as f:
                raw = f.read(MAX_NOTE + 1)
            data = json.loads(raw.decode('utf-8')) if len(raw) <= MAX_NOTE else None
            if not model.is_file():
                continue
        except (OSError, ValueError, RecursionError):
            continue
        if not isinstance(data, dict) or data.get('format') != FORMAT or data.get('kind') not in KINDS \
                or not isinstance(data.get('name'), str) or not data['name'].strip():
            continue
        found.append({'id': note.stem, 'name': data['name'].strip()[:120], 'kind': data['kind'],
                      'version': str(data.get('version') or '')[:80], 'type': str(data.get('type') or '')[:40],
                      'size': data['size'] if type(data.get('size')) is int else None,
                      'points': points(data.get('points')), 'path': model})
    return sorted(found, key=lambda m: (KINDS.index(m['kind']), m['name'].casefold()))


# ---- what goes where ----------------------------------------------------------------------------------------------------

def points(value):
    """The usable attach points of a note; a broken one is left out."""
    out, names = [], set()
    for point in value[:MAX_POINTS] if isinstance(value, list) else ():
        if not isinstance(point, dict) or not isinstance(point.get('name'), str) or not isinstance(point.get('type'), str):
            continue
        name = point['name'].strip()[:60]
        try:
            matrix = tuple(numbers(point.get('matrix'), 16))
        except ValueError:
            continue
        if not name or name in names:
            continue
        sizes = point.get('sizes')
        sizes = tuple(sizes) if isinstance(sizes, list) and len(sizes) == 2 and all(type(s) is int for s in sizes) else None
        fitted = point.get('fitted')
        names.add(name)
        out.append({'name': name, 'type': point['type'][:40], 'sizes': sizes, 'matrix': matrix,
                    'fitted': fitted if isinstance(fitted, str) else None})
    return out


def fits(point, item):
    if item['kind'] != 'item' or item['type'] != point['type']:
        return False
    return point['sizes'] is None or item['size'] is None or point['sizes'][0] <= item['size'] <= point['sizes'][1]


def chosen(entry, saved, items):
    """{point name: item id or ''} for one ship or outfit: the player's choice, else what the model came with."""
    mine = saved.get(entry['id'], {})
    out = {}
    for point in entry['points']:
        ident = mine.get(point['name'], point['fitted'] or '')
        out[point['name']] = ident if ident in items and fits(point, items[ident]) else ''
    return out


def _read(folder, name):
    try:
        with (Path(folder) / name).open('rb') as f:
            raw = f.read(1024 * 1024 + 1)
        data = json.loads(raw.decode('utf-8')) if len(raw) <= 1024 * 1024 else None
    except (OSError, ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


def _picks(value):
    return {p: i for p, i in value.items() if isinstance(i, str)} if isinstance(value, dict) else {}


def read_choices(folder):
    """{model id: {point name: item id}}. A missing or damaged file gives an empty one."""
    return {k: _picks(v) for k, v in _read(folder, CHOICES_FILE).items() if isinstance(v, dict)}


def read_builds(folder):
    """{model id: {build name: {point name: item id}}}."""
    return {k: {n: _picks(b) for n, b in list(v.items())[:MAX_BUILDS] if 0 < len(n) <= 60}
            for k, v in _read(folder, BUILDS_FILE).items() if isinstance(v, dict)}


def write_choices(folder, data):
    _write(folder, CHOICES_FILE, data)


def write_builds(folder, data):
    _write(folder, BUILDS_FILE, data)


def _write(folder, name, data):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    handle, temp = tempfile.mkstemp(dir=folder, suffix='.part')
    try:
        with os.fdopen(handle, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(temp, folder / name)
    finally:
        Path(temp).unlink(missing_ok=True)


def compose(base, attached):
    """The base model with items on it. attached: [(point, item id, item model or None)], one per point, in point order;
    each point is a part after the base's own, so part numbers stay the same whatever is picked."""
    out = {**base, 'parts': list(base['parts']), 'draws': list(base['draws']), 'meshes': dict(base['meshes']),
           'images': dict(base['images'])}
    low, high = list(base['low']), list(base['high'])
    for point, ident, item in attached:
        part = len(out['parts'])
        out['parts'].append(point['name'])
        if item is None:
            continue
        out['meshes'].update({(ident, key): shape for key, shape in item['meshes'].items()})
        out['images'].update({(ident, key): picture for key, picture in item['images'].items()})
        for draw in item['draws']:
            place = multiply(point['matrix'], draw['matrix'])
            out['draws'].append({**draw, 'part': part, 'matrix': place, 'mesh': (ident, draw['mesh']),
                                 'textures': {k: (ident, v) for k, v in draw['textures'].items()}})
            stretch(low, high, place, item['meshes'][draw['mesh']]['box'])
        if len(out['draws']) > MAX_DRAWS:
            raise ValueError('That is more than the viewer can show at once.')
        out['triangles'] += item['triangles']
    out['low'], out['high'] = tuple(low), tuple(high)
    return out


def stretch(low, high, place, box):
    a, b = box
    for corner in ((x, y, z) for x in (a[0], b[0]) for y in (a[1], b[1]) for z in (a[2], b[2])):
        point = apply(place, corner)
        for i in range(3):
            low[i], high[i] = min(low[i], point[i]), max(high[i], point[i])


# ---- the .glb file ------------------------------------------------------------------------------------------------------

def chunks(data):
    """(json object, binary bytes) of a .glb. Raises ValueError."""
    if len(data) < 20 or data[:4] != b'glTF' or struct.unpack_from('<I', data, 4)[0] != 2:
        raise ValueError('This is not a glTF 2.0 model file.')
    length, kind = struct.unpack_from('<II', data, 12)
    if kind != 0x4E4F534A or length > MAX_JSON or 20 + length > len(data):
        raise ValueError('The model file is damaged.')
    doc = json.loads(data[20:20 + length].decode('utf-8'))
    at, blob = 20 + length, b''
    if at + 8 <= len(data):
        size, kind = struct.unpack_from('<II', data, at)
        if kind == 0x004E4942 and at + 8 + size <= len(data):
            blob = memoryview(data)[at + 8:at + 8 + size]
    if not isinstance(doc, dict):
        raise ValueError('The model file is damaged.')
    if doc.get('extensionsRequired'):
        raise ValueError('The model uses extensions this viewer does not read.')
    return doc, blob


def index(value, many):
    if type(value) is not int or not 0 <= value < len(many):
        raise ValueError('The model file points outside itself.')
    return many[value]


def natural(value):
    if type(value) is not int or value < 0:
        raise ValueError('The model file is damaged.')
    return value


def view(doc, blob, number):
    part = index(number, doc.get('bufferViews', []))
    if part.get('buffer', 0) != 0:
        raise ValueError('The model keeps data outside the file.')
    start, size = natural(part.get('byteOffset', 0)), natural(part.get('byteLength'))
    if start + size > len(blob):
        raise ValueError('The model file is cut short.')
    return blob[start:start + size], part.get('byteStride')


def accessor(doc, blob, number):
    """(tightly packed bytes, component type, values per element, count) of one accessor."""
    spec = index(number, doc.get('accessors', []))
    kind, wide, count = spec.get('componentType'), WIDE.get(spec.get('type')), natural(spec.get('count'))
    if kind not in SIZE or wide is None or 'sparse' in spec or 'bufferView' not in spec:
        raise ValueError('The model stores data in a way this viewer does not read.')
    raw, stride = view(doc, blob, spec['bufferView'])
    start, item = natural(spec.get('byteOffset', 0)), SIZE[kind] * wide
    step = item if stride is None else natural(stride)
    if step < item or (count and start + step * (count - 1) + item > len(raw)):
        raise ValueError('The model file is cut short.')
    if step == item:
        return bytes(raw[start:start + item * count]), kind, wide, count
    return b''.join(raw[start + i * step:start + i * step + item] for i in range(count)), kind, wide, count


# ---- placing ------------------------------------------------------------------------------------------------------------
# Matrices are 16 numbers, column by column, as glTF and OpenGL keep them.

IDENTITY = (1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0)


def multiply(a, b):
    return tuple(sum(a[row + 4 * k] * b[k + 4 * col] for k in range(4)) for col in range(4) for row in range(4))


def numbers(value, count):
    if not isinstance(value, list) or len(value) != count or not all(type(v) in (int, float) and math.isfinite(v) for v in value):
        raise ValueError('The model file is damaged.')
    return [float(v) for v in value]


def local(node):
    if 'matrix' in node:
        return tuple(numbers(node['matrix'], 16))
    tx, ty, tz = numbers(node.get('translation', [0, 0, 0]), 3)
    x, y, z, w = numbers(node.get('rotation', [0, 0, 0, 1]), 4)
    sx, sy, sz = numbers(node.get('scale', [1, 1, 1]), 3)
    return ((1 - 2 * (y * y + z * z)) * sx, 2 * (x * y + z * w) * sx, 2 * (x * z - y * w) * sx, 0,
            2 * (x * y - z * w) * sy, (1 - 2 * (x * x + z * z)) * sy, 2 * (y * z + x * w) * sy, 0,
            2 * (x * z + y * w) * sz, 2 * (y * z - x * w) * sz, (1 - 2 * (x * x + y * y)) * sz, 0,
            tx, ty, tz, 1)


def apply(m, p):
    return tuple(m[i] * p[0] + m[4 + i] * p[1] + m[8 + i] * p[2] + m[12 + i] for i in range(3))


def material(doc, number):
    """{'color': rgba, 'metal', 'rough', 'blend', 'textures': {'color'|'normal'|'surface': image number}}."""
    out = {'color': [1.0, 1.0, 1.0, 1.0], 'metal': 1.0, 'rough': 1.0, 'blend': False, 'textures': {}}
    if number is None:
        out.update(color=[.7, .7, .72, 1.0], metal=0.0)
        return out
    spec = index(number, doc.get('materials', []))
    pbr = spec.get('pbrMetallicRoughness') or {}
    if 'baseColorFactor' in pbr:
        out['color'] = numbers(pbr['baseColorFactor'], 4)
    out['metal'] = numbers([pbr.get('metallicFactor', 1.0)], 1)[0]
    out['rough'] = numbers([pbr.get('roughnessFactor', 1.0)], 1)[0]
    out['blend'] = spec.get('alphaMode') == 'BLEND'
    for key, ref in (('color', pbr.get('baseColorTexture')), ('surface', pbr.get('metallicRoughnessTexture')),
                     ('normal', spec.get('normalTexture'))):
        if isinstance(ref, dict):
            source = index(ref.get('index'), doc.get('textures', [])).get('source')
            index(source, doc.get('images', []))
            out['textures'][key] = source
    return out


def parse(data):
    """{'parts': [name], 'draws': [...], 'images': {number: bytes}, 'low': (x,y,z), 'high': (x,y,z), 'triangles': n}."""
    doc, blob = chunks(data)
    nodes = doc.get('nodes', [])
    if not isinstance(nodes, list) or len(nodes) > MAX_NODES:
        raise ValueError('The model has too many parts.')
    scenes = doc.get('scenes', [])
    roots = index(doc.get('scene', 0), scenes).get('nodes', [])
    if len(roots) == 1 and index(roots[0], nodes).get('children') and 'mesh' not in index(roots[0], nodes):
        top, base = index(roots[0], nodes)['children'], local(index(roots[0], nodes))
    else:
        top, base = roots, IDENTITY
    parts, draws, images, meshes = [], [], {}, {}
    low, high, triangles, visited = [math.inf] * 3, [-math.inf] * 3, 0, set()

    def walk(number, parent, part, depth):
        nonlocal triangles
        node = index(number, nodes)
        if number in visited or depth > MAX_DEPTH:
            raise ValueError('The model file is damaged.')
        visited.add(number)
        place = multiply(parent, local(node))
        if 'mesh' in node:
            mesh = index(node['mesh'], doc.get('meshes', []))
            for at, prim in enumerate(mesh.get('primitives', [])):
                attributes = prim.get('attributes', {})
                if prim.get('mode', 4) != 4 or 'POSITION' not in attributes or 'indices' not in prim:
                    continue
                key = (node['mesh'], at)
                if key not in meshes:
                    position = accessor(doc, blob, attributes['POSITION'])
                    spec = doc['accessors'][attributes['POSITION']]
                    if position[1:3] != (5126, 3):
                        raise ValueError('The model stores positions in a way this viewer does not read.')
                    normal = accessor(doc, blob, attributes['NORMAL']) if 'NORMAL' in attributes else None
                    uv = accessor(doc, blob, attributes['TEXCOORD_0']) if 'TEXCOORD_0' in attributes else None
                    if any(extra is not None and extra[3] != position[3] for extra in (normal, uv)):
                        raise ValueError('The model file is damaged.')
                    indices = accessor(doc, blob, prim['indices'])
                    if indices[2] != 1 or indices[1] not in (5121, 5123, 5125):
                        raise ValueError('The model file is damaged.')
                    if indices[3] and max(memoryview(indices[0]).cast({5121: 'B', 5123: 'H', 5125: 'I'}[indices[1]])) >= position[3]:
                        raise ValueError('The model file points outside itself.')
                    meshes[key] = {'position': position, 'normal': normal, 'uv': uv, 'indices': indices,
                                   'box': (numbers(spec.get('min'), 3), numbers(spec.get('max'), 3))}
                shape = meshes[key]
                look = material(doc, prim.get('material'))
                for image in look['textures'].values():
                    if image not in images:
                        entry = doc['images'][image]
                        if 'bufferView' not in entry:
                            raise ValueError('The model keeps pictures outside the file.')
                        images[image] = bytes(view(doc, blob, entry['bufferView'])[0])
                draws.append({'part': part, 'matrix': place, 'mesh': key, **look})
                if len(draws) > MAX_DRAWS:
                    raise ValueError('The model has too many parts.')
                triangles += shape['indices'][3] // 3
                stretch(low, high, place, shape['box'])
        for child in node.get('children', []):
            walk(child, place, part, depth + 1)

    for number in top:
        name = str(index(number, nodes).get('name') or f'Part {len(parts) + 1}')[:80]
        parts.append(name)
        walk(number, base, len(parts) - 1, 0)
    if not draws:
        raise ValueError('There is nothing to show in this model.')
    return {'parts': parts, 'draws': draws, 'meshes': meshes, 'images': images, 'low': tuple(low), 'high': tuple(high),
            'triangles': triangles}


def load(path):
    """Parse one model file. Raises ValueError or OSError."""
    with Path(path).open('rb') as f:
        data = f.read(MAX_FILE + 1)
    if len(data) > MAX_FILE:
        raise ValueError('The model file is too large.')
    try:
        return parse(data)
    except (KeyError, TypeError, AttributeError, RecursionError, struct.error):
        raise ValueError('The model file is damaged.') from None
