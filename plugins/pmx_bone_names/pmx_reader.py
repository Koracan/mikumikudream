import struct

MAGIC = b'PMX '
VERSIONS = (2.0, 2.1)

_UTF16LE = 0
_UTF8 = 1


class PmxError(Exception):
    pass


class Model:
    __slots__ = ('version', 'encoding', 'counts', 'bone_names', 'morph_names', 'rigid_bones')

    def __init__(self, version, encoding, counts, bone_names, morph_names, rigid_bones):
        self.version = version
        self.encoding = encoding
        self.counts = counts
        self.bone_names = bone_names
        self.morph_names = morph_names
        self.rigid_bones = rigid_bones


class Document:
    __slots__ = ('data', 'model', '_spans')

    def __init__(self, data, model, spans):
        self.data = data
        self.model = model
        self._spans = spans

    def renamed(self, changes):
        #   Only the bytes a renamed bone name occupies are rebuilt, so every other field reaches the written file
        #   exactly as it was read: this model keeps its geometry, its indices and its layout.
        pieces = []
        position = 0
        for index, (start, end) in enumerate(self._spans):
            new_name = changes.get(index)
            if new_name is None:
                continue
            payload = new_name.encode(self.model.encoding)
            pieces.append(self.data[position:start])
            pieces.append(struct.pack('<i', len(payload)))
            pieces.append(payload)
            position = end
        pieces.append(self.data[position:])
        return b''.join(pieces)


def read(path):
    with open(path, 'rb') as handle:
        data = handle.read()
    return read_bytes(data)


def read_bytes(data):
    model, spans = _walk(data)
    return Document(data, model, spans)


def problems_after_write(before, after, changes):
    found = []
    if after.version != before.version:
        found.append('version %s became %s' % (before.version, after.version))
    if after.encoding != before.encoding:
        found.append('encoding %s became %s' % (before.encoding, after.encoding))
    for section in sorted(before.counts):
        if after.counts.get(section) != before.counts[section]:
            found.append('%s count %s became %s' % (section, before.counts[section], after.counts.get(section)))
    if len(after.bone_names) != len(before.bone_names):
        found.append('bones count %d became %d' % (len(before.bone_names), len(after.bone_names)))
    else:
        for index, name in enumerate(before.bone_names):
            wanted = changes.get(index, name)
            if after.bone_names[index] != wanted:
                found.append('bone %d reads %s where %s was written' % (index, after.bone_names[index], wanted))
    return tuple(found)


class _Reader:
    __slots__ = ('data', 'position')

    def __init__(self, data):
        self.data = data
        self.position = 0

    def take(self, count):
        end = self.position + count
        if count < 0 or end > len(self.data):
            raise PmxError('the file ends at byte %d, and reading this model needs %d' % (len(self.data), end))
        chunk = self.data[self.position:end]
        self.position = end
        return chunk

    def skip(self, count):
        self.take(count)

    def u8(self):
        return self.take(1)[0]

    def u16(self):
        return struct.unpack('<H', self.take(2))[0]

    def i32(self):
        return struct.unpack('<i', self.take(4))[0]

    def f32(self):
        return struct.unpack('<f', self.take(4))[0]

    def text(self, encoding):
        start = self.position
        length = self.i32()
        raw = self.take(length) if length > 0 else b''
        return start, self.position, raw.decode(encoding, 'replace')

    def index(self, size):
        raw = self.take(size)
        if size == 1:
            return -1 if raw[0] == 0xff else raw[0]
        if size == 2:
            value = struct.unpack('<H', raw)[0]
            return -1 if value == 0xffff else value
        return struct.unpack('<i', raw)[0]


def _walk(data):
    reader = _Reader(data)
    if reader.take(4) != MAGIC:
        raise PmxError('this is not a PMX file: its first four bytes are not the PMX signature')
    version = reader.f32()
    if version not in VERSIONS:
        raise PmxError('this PMX says version %s, and only 2.0 and 2.1 are read' % version)
    settings_count = reader.u8()
    if settings_count < 8:
        raise PmxError('this PMX header names %d settings, and a PMX header carries eight' % settings_count)
    settings = reader.take(settings_count)
    encoding = 'utf-16-le' if settings[_UTF16LE] == _UTF16LE else 'utf-8'
    additional_uvs = settings[1]
    vertex_index, texture_index, material_index, bone_index, morph_index, rigid_index = settings[2:8]

    for _ in range(4):
        reader.text(encoding)

    counts = {}
    counts['vertices'] = vertex_count = reader.i32()
    for vertex in range(vertex_count):
        reader.skip(32 + 16 * additional_uvs)
        skin = reader.u8()
        if skin == 0:
            reader.skip(bone_index)
        elif skin == 1:
            reader.skip(bone_index * 2 + 4)
        elif skin == 2:
            reader.skip(bone_index * 4 + 16)
        elif skin == 3:
            reader.skip(bone_index * 2 + 40)
        elif skin == 4:
            reader.skip(bone_index * 4 + 16)
        else:
            raise PmxError('vertex %d says skinning type %d, which PMX does not have' % (vertex, skin))
        reader.skip(4)

    counts['faces'] = face_count = reader.i32()
    reader.skip(face_count * vertex_index)

    counts['textures'] = texture_count = reader.i32()
    for _ in range(texture_count):
        reader.text(encoding)

    counts['materials'] = material_count = reader.i32()
    for _ in range(material_count):
        reader.text(encoding)
        reader.text(encoding)
        reader.skip(44)
        reader.skip(1)
        reader.skip(20)
        reader.skip(texture_index * 2)
        reader.skip(1)
        shared_toon = reader.u8()
        reader.skip(1 if shared_toon else texture_index)
        reader.text(encoding)
        reader.skip(4)

    counts['bones'] = bone_count = reader.i32()
    bone_names = []
    spans = []
    for _ in range(bone_count):
        start, end, name = reader.text(encoding)
        bone_names.append(name)
        spans.append((start, end))
        reader.text(encoding)
        reader.skip(12)
        reader.skip(bone_index)
        reader.skip(4)
        flags = reader.u16()
        reader.skip(bone_index if flags & 0x0001 else 12)
        if flags & 0x0300:
            reader.skip(bone_index + 4)
        if flags & 0x0400:
            reader.skip(12)
        if flags & 0x0800:
            reader.skip(24)
        if flags & 0x2000:
            reader.skip(4)
        if flags & 0x0020:
            reader.skip(bone_index + 8)
            for _ in range(reader.i32()):
                reader.skip(bone_index)
                if reader.u8():
                    reader.skip(24)

    counts['morphs'] = morph_count = reader.i32()
    morph_names = []
    strides = {0: morph_index + 4, 1: vertex_index + 12, 2: bone_index + 28, 3: vertex_index + 16,
               4: vertex_index + 16, 5: vertex_index + 16, 6: vertex_index + 16, 7: vertex_index + 16,
               8: material_index + 113, 9: morph_index + 4, 10: rigid_index + 25}
    for morph in range(morph_count):
        _, _, name = reader.text(encoding)
        morph_names.append(name)
        reader.text(encoding)
        reader.skip(1)
        kind = reader.u8()
        if kind not in strides:
            raise PmxError('morph %d says type %d, which PMX does not have' % (morph, kind))
        reader.skip(reader.i32() * strides[kind])

    counts['display_frames'] = frame_count = reader.i32()
    for _ in range(frame_count):
        reader.text(encoding)
        reader.text(encoding)
        reader.skip(1)
        for _ in range(reader.i32()):
            kind = reader.u8()
            reader.skip(bone_index if kind == 0 else morph_index)

    counts['rigid_bodies'] = rigid_count = reader.i32()
    rigid_bones = set()
    for _ in range(rigid_count):
        reader.text(encoding)
        reader.text(encoding)
        rigid_bones.add(reader.index(bone_index))
        reader.skip(4)
        reader.skip(36)
        reader.skip(20)
        reader.skip(1)

    counts['joints'] = joint_count = reader.i32()
    for _ in range(joint_count):
        reader.text(encoding)
        reader.text(encoding)
        reader.skip(1)
        reader.skip(rigid_index * 2)
        reader.skip(96)

    model = Model(version, encoding, counts, tuple(bone_names), tuple(morph_names),
                  frozenset(rigid_bones - {-1}))
    return model, tuple(spans)
