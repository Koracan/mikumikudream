import struct
from dataclasses import dataclass


MAGIC = b'PMX '
_INDEX_SIZES = (1, 2, 4)
_ENCODINGS = {0: 'utf-16-le', 1: 'utf-8'}


class PmxError(ValueError):
    pass


class Reader:
    __slots__ = ('data', 'position')

    def __init__(self, data):
        self.data = data
        self.position = 0

    def take(self, count):
        end = self.position + count
        if count < 0 or end > len(self.data):
            raise PmxError('the file ends at byte %d, and reading needs %d more bytes at byte %d'
                           % (len(self.data), count, self.position))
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

    def vec2(self):
        return struct.unpack('<2f', self.take(8))

    def vec3(self):
        return struct.unpack('<3f', self.take(12))

    def vec4(self):
        return struct.unpack('<4f', self.take(16))

    def count(self, what):
        value = self.i32()
        if value < 0:
            raise PmxError('the %s count is %d, and a count cannot be negative' % (what, value))
        return value

    def text(self, encoding):
        length = self.i32()
        if length < 0:
            raise PmxError('a text field says it is %d bytes long, and a length cannot be negative' % length)
        raw = self.take(length)
        return raw.decode(encoding, 'replace')

    def index(self, size):
        raw = self.take(size)
        if size == 1:
            value = raw[0]
            return -1 if value == 0xff else value
        if size == 2:
            value = struct.unpack('<H', raw)[0]
            return -1 if value == 0xffff else value
        return struct.unpack('<i', raw)[0]


class Layout:
    __slots__ = ('encoding', 'additional_uvs', 'vertex_size', 'texture_size', 'material_size',
                 'bone_size', 'morph_size', 'rigid_size')

    def __init__(self, encoding, settings):
        self.encoding = encoding
        self.additional_uvs = settings[1]
        self.vertex_size = settings[2]
        self.texture_size = settings[3]
        self.material_size = settings[4]
        self.bone_size = settings[5]
        self.morph_size = settings[6]
        self.rigid_size = settings[7]


@dataclass(slots=True)
class Vertex:
    position: tuple
    normal: tuple
    uv: tuple
    additional_uvs: tuple
    skinning: int
    bones: tuple
    weights: tuple
    sdef_c: tuple
    sdef_r0: tuple
    sdef_r1: tuple
    edge: float


@dataclass(slots=True)
class Material:
    name: str
    name_en: str
    diffuse: tuple
    specular: tuple
    specularity: float
    ambient: tuple
    draw_flags: int
    edge_color: tuple
    edge_size: float
    diffuse_texture: int
    sphere_texture: int
    sphere_mode: int
    toon_shared: bool
    toon_index: int
    memo: str
    index_count: int


@dataclass(slots=True)
class IkLink:
    bone: int
    angle_limit: bool
    limit_min: tuple
    limit_max: tuple


@dataclass(slots=True)
class Bone:
    name: str
    name_en: str
    position: tuple
    parent: int
    layer: int
    flags: int
    tail_bone: int
    tail_offset: tuple
    append_parent: int
    append_weight: float
    fixed_axis: tuple
    local_axis_x: tuple
    local_axis_z: tuple
    external_key: int
    ik_target: int
    ik_loop: int
    ik_angle_limit: float
    ik_links: tuple


@dataclass(slots=True)
class Morph:
    name: str
    name_en: str
    category: int
    kind: int
    offsets: tuple


@dataclass(slots=True)
class DisplayFrame:
    name: str
    name_en: str
    special_flag: int
    elements: tuple


@dataclass(slots=True)
class RigidBody:
    name: str
    name_en: str
    bone: int
    group: int
    mask: int
    shape: int
    size: tuple
    position: tuple
    rotation: tuple
    mass: float
    linear_damping: float
    angular_damping: float
    restitution: float
    friction: float
    mode: int


@dataclass(slots=True)
class Joint:
    name: str
    name_en: str
    kind: int
    rigid_a: int
    rigid_b: int
    position: tuple
    rotation: tuple
    translation_min: tuple
    translation_max: tuple
    rotation_min: tuple
    rotation_max: tuple
    spring_translation: tuple
    spring_rotation: tuple


@dataclass(slots=True)
class SoftBody:
    name: str
    name_en: str
    shape: int
    material: int
    group: int
    mask: int
    flags: int
    blink_distance: int
    cluster_count: int
    total_mass: float
    collision_margin: float
    aero_model: int
    vcf: float
    dp: float
    dg: float
    lf: float
    pr: float
    vc: float
    df: float
    mt: float
    chr: float
    khr: float
    shr: float
    ahr: float
    srhr_cl: float
    skhr_cl: float
    sshr_cl: float
    sr_splt_cl: float
    sk_splt_cl: float
    ss_splt_cl: float
    v_it: int
    p_it: int
    d_it: int
    c_it: int
    lst: float
    ast: float
    vst: float
    anchors: tuple
    pinned: tuple


@dataclass(slots=True)
class Model:
    version: float
    version_code: int
    encoding_id: int
    encoding: str
    settings_count: int
    additional_uvs: int
    index_sizes: tuple
    model_name: str
    model_name_en: str
    comment: str
    comment_en: str
    vertices: tuple
    faces: tuple
    textures: tuple
    materials: tuple
    bones: tuple
    morphs: tuple
    display_frames: tuple
    rigid_bodies: tuple
    joints: tuple
    soft_bodies: tuple
    trailing: tuple


def read(path):
    with open(path, 'rb') as handle:
        return read_bytes(handle.read())


def read_bytes(data):
    reader = Reader(data)
    if reader.take(4) != MAGIC:
        raise PmxError('this is not a PMX file: its first four bytes are not the PMX signature')
    version_raw = reader.f32()
    if abs(version_raw - 2.0) < 0.001:
        version, version_code = 2.0, 20
    elif abs(version_raw - 2.1) < 0.001:
        version, version_code = 2.1, 21
    else:
        raise PmxError('this PMX says version %s, and only 2.0 and 2.1 are read' % version_raw)
    settings_count = reader.u8()
    if settings_count < 8:
        raise PmxError('this PMX header names %d settings, and a PMX header carries eight' % settings_count)
    settings = reader.take(settings_count)
    encoding_id = settings[0]
    if encoding_id not in _ENCODINGS:
        raise PmxError('this PMX names encoding %d, and PMX has UTF-16LE (0) and UTF-8 (1)' % encoding_id)
    for position, name in enumerate(('vertex', 'texture', 'material', 'bone', 'morph', 'rigid body'), start=2):
        if settings[position] not in _INDEX_SIZES:
            raise PmxError('this PMX gives the %s index %d bytes, and an index takes 1, 2 or 4'
                           % (name, settings[position]))
    layout = Layout(_ENCODINGS[encoding_id], settings)
    model_name = reader.text(layout.encoding)
    model_name_en = reader.text(layout.encoding)
    comment = reader.text(layout.encoding)
    comment_en = reader.text(layout.encoding)

    vertices = _records(reader, reader.count('vertex'), 'vertex', lambda: _parse_vertex(reader, layout))
    faces = _records(reader, reader.count('face index'), 'face index',
                     lambda: reader.index(layout.vertex_size))
    textures = _records(reader, reader.count('texture'), 'texture',
                        lambda: reader.text(layout.encoding))
    materials = _records(reader, reader.count('material'), 'material', lambda: _parse_material(reader, layout))
    bones = _records(reader, reader.count('bone'), 'bone', lambda: _parse_bone(reader, layout))
    morphs = _records(reader, reader.count('morph'), 'morph', lambda: _parse_morph(reader, layout))
    display_frames = _records(reader, reader.count('display frame'), 'display frame',
                              lambda: _parse_frame(reader, layout))
    rigid_bodies = _records(reader, reader.count('rigid body'), 'rigid body',
                            lambda: _parse_rigid(reader, layout))
    joints = _records(reader, reader.count('joint'), 'joint', lambda: _parse_joint(reader, layout))
    if version_code == 21:
        soft_bodies = _records(reader, reader.count('soft body'), 'soft body',
                               lambda: _parse_soft_body(reader, layout))
    else:
        soft_bodies = ()
    trailing_offset = reader.position
    trailing_size = len(data) - trailing_offset
    trailing = (trailing_offset, trailing_size, data[trailing_offset:trailing_offset + 512])
    return Model(version, version_code, encoding_id, layout.encoding, settings_count, layout.additional_uvs,
                 tuple(settings[2:8]), model_name, model_name_en, comment, comment_en, vertices, faces,
                 textures, materials, bones, morphs, display_frames, rigid_bodies, joints, soft_bodies, trailing)


def _records(reader, count, what, parse):
    out = []
    for index in range(count):
        try:
            out.append(parse())
        except PmxError as failure:
            raise PmxError('%s %d: %s' % (what, index, failure)) from None
    return tuple(out)


def _parse_vertex(reader, layout):
    position = reader.vec3()
    normal = reader.vec3()
    uv = reader.vec2()
    additional = tuple(reader.vec4() for _ in range(layout.additional_uvs))
    skin = reader.u8()
    bones = ()
    weights = ()
    sdef_c = sdef_r0 = sdef_r1 = ()
    if skin == 0:
        bones = (reader.index(layout.bone_size),)
    elif skin == 1:
        bones = (reader.index(layout.bone_size), reader.index(layout.bone_size))
        weight = reader.f32()
        weights = (weight, 1.0 - weight)
    elif skin == 2:
        bones = tuple(reader.index(layout.bone_size) for _ in range(4))
        weights = tuple(reader.f32() for _ in range(4))
    elif skin == 3:
        bones = (reader.index(layout.bone_size), reader.index(layout.bone_size))
        weight = reader.f32()
        weights = (weight, 1.0 - weight)
        sdef_c = reader.vec3()
        sdef_r0 = reader.vec3()
        sdef_r1 = reader.vec3()
    elif skin == 4:
        bones = tuple(reader.index(layout.bone_size) for _ in range(4))
        weights = tuple(reader.f32() for _ in range(4))
    else:
        raise PmxError('skinning type %d is not a PMX skinning type' % skin)
    edge = reader.f32()
    return Vertex(position, normal, uv, additional, skin, bones, weights, sdef_c, sdef_r0, sdef_r1, edge)


def _parse_material(reader, layout):
    name = reader.text(layout.encoding)
    name_en = reader.text(layout.encoding)
    diffuse = reader.vec4()
    specular = reader.vec3()
    specularity = reader.f32()
    ambient = reader.vec3()
    draw_flags = reader.u8()
    edge_color = reader.vec4()
    edge_size = reader.f32()
    diffuse_texture = reader.index(layout.texture_size)
    sphere_texture = reader.index(layout.texture_size)
    sphere_mode = reader.u8()
    toon_shared = reader.u8() != 0
    if toon_shared:
        toon_index = reader.u8()
    else:
        toon_index = reader.index(layout.texture_size)
    memo = reader.text(layout.encoding)
    index_count = reader.i32()
    return Material(name, name_en, diffuse, specular, specularity, ambient, draw_flags, edge_color, edge_size,
                    diffuse_texture, sphere_texture, sphere_mode, toon_shared, toon_index, memo, index_count)


def _parse_bone(reader, layout):
    name = reader.text(layout.encoding)
    name_en = reader.text(layout.encoding)
    position = reader.vec3()
    parent = reader.index(layout.bone_size)
    layer = reader.i32()
    flags = reader.u16()
    tail_bone = -1
    tail_offset = ()
    if flags & 0x0001:
        tail_bone = reader.index(layout.bone_size)
    else:
        tail_offset = reader.vec3()
    append_parent = -1
    append_weight = 0.0
    if flags & 0x0300:
        append_parent = reader.index(layout.bone_size)
        append_weight = reader.f32()
    fixed_axis = ()
    if flags & 0x0400:
        fixed_axis = reader.vec3()
    local_axis_x = local_axis_z = ()
    if flags & 0x0800:
        local_axis_x = reader.vec3()
        local_axis_z = reader.vec3()
    external_key = None
    if flags & 0x2000:
        external_key = reader.i32()
    ik_target = -1
    ik_loop = 0
    ik_angle_limit = 0.0
    ik_links = ()
    if flags & 0x0020:
        ik_target = reader.index(layout.bone_size)
        ik_loop = reader.i32()
        ik_angle_limit = reader.f32()
        link_count = reader.count('IK link')
        links = []
        for link_index in range(link_count):
            try:
                bone = reader.index(layout.bone_size)
                has_limit = reader.u8() != 0
                limit_min = reader.vec3() if has_limit else ()
                limit_max = reader.vec3() if has_limit else ()
                links.append(IkLink(bone, has_limit, limit_min, limit_max))
            except PmxError as failure:
                raise PmxError('IK link %d: %s' % (link_index, failure)) from None
        ik_links = tuple(links)
    return Bone(name, name_en, position, parent, layer, flags, tail_bone, tail_offset, append_parent,
                append_weight, fixed_axis, local_axis_x, local_axis_z, external_key, ik_target, ik_loop,
                ik_angle_limit, ik_links)


def _parse_morph(reader, layout):
    name = reader.text(layout.encoding)
    name_en = reader.text(layout.encoding)
    category = reader.u8()
    kind = reader.u8()
    if kind > 10:
        raise PmxError('morph type %d is not a PMX morph type' % kind)
    offset_count = reader.count('morph offset')
    offsets = []
    for offset_index in range(offset_count):
        try:
            offsets.append(_parse_morph_offset(reader, layout, kind))
        except PmxError as failure:
            raise PmxError('offset %d: %s' % (offset_index, failure)) from None
    return Morph(name, name_en, category, kind, tuple(offsets))


def _parse_morph_offset(reader, layout, kind):
    if kind == 0:
        return (reader.index(layout.morph_size), reader.f32())
    if kind == 1:
        return (reader.index(layout.vertex_size), reader.vec3())
    if kind == 2:
        return (reader.index(layout.bone_size), reader.vec3(), reader.vec4())
    if kind in (3, 4, 5, 6, 7):
        return (reader.index(layout.vertex_size), reader.vec4())
    if kind == 8:
        return (reader.index(layout.material_size), reader.u8(), reader.vec4(), reader.vec3(), reader.f32(),
                reader.vec3(), reader.vec4(), reader.f32(), reader.vec4(), reader.vec4(), reader.vec4())
    if kind == 9:
        return (reader.index(layout.morph_size), reader.f32())
    return (reader.index(layout.rigid_size), reader.u8() != 0, reader.vec3(), reader.vec3())


def _parse_frame(reader, layout):
    name = reader.text(layout.encoding)
    name_en = reader.text(layout.encoding)
    special_flag = reader.u8()
    count = reader.count('display frame element')
    elements = []
    for element_index in range(count):
        try:
            target = reader.u8()
            size = layout.bone_size if target == 0 else layout.morph_size
            elements.append((target, reader.index(size)))
        except PmxError as failure:
            raise PmxError('element %d: %s' % (element_index, failure)) from None
    return DisplayFrame(name, name_en, special_flag, tuple(elements))


def _parse_rigid(reader, layout):
    name = reader.text(layout.encoding)
    name_en = reader.text(layout.encoding)
    bone = reader.index(layout.bone_size)
    group = reader.u8()
    mask = reader.u16()
    shape = reader.u8()
    size = reader.vec3()
    position = reader.vec3()
    rotation = reader.vec3()
    mass = reader.f32()
    linear_damping = reader.f32()
    angular_damping = reader.f32()
    restitution = reader.f32()
    friction = reader.f32()
    mode = reader.u8()
    return RigidBody(name, name_en, bone, group, mask, shape, size, position, rotation, mass,
                     linear_damping, angular_damping, restitution, friction, mode)


def _parse_joint(reader, layout):
    name = reader.text(layout.encoding)
    name_en = reader.text(layout.encoding)
    kind = reader.u8()
    rigid_a = reader.index(layout.rigid_size)
    rigid_b = reader.index(layout.rigid_size)
    position = reader.vec3()
    rotation = reader.vec3()
    translation_min = reader.vec3()
    translation_max = reader.vec3()
    rotation_min = reader.vec3()
    rotation_max = reader.vec3()
    spring_translation = reader.vec3()
    spring_rotation = reader.vec3()
    return Joint(name, name_en, kind, rigid_a, rigid_b, position, rotation, translation_min, translation_max,
                 rotation_min, rotation_max, spring_translation, spring_rotation)


def _parse_soft_body(reader, layout):
    name = reader.text(layout.encoding)
    name_en = reader.text(layout.encoding)
    shape = reader.u8()
    material = reader.index(layout.material_size)
    group = reader.u8()
    mask = reader.u16()
    flags = reader.u8()
    blink_distance = reader.i32()
    cluster_count = reader.i32()
    total_mass = reader.f32()
    collision_margin = reader.f32()
    aero_model = reader.i32()
    vcf, dp, dg, lf, pr, vc = (reader.f32() for _ in range(6))
    df, mt, chr, khr, shr, ahr = (reader.f32() for _ in range(6))
    srhr_cl, skhr_cl, sshr_cl = (reader.f32() for _ in range(3))
    sr_splt_cl, sk_splt_cl, ss_splt_cl = (reader.f32() for _ in range(3))
    v_it, p_it, d_it, c_it = (reader.i32() for _ in range(4))
    lst, ast, vst = (reader.f32() for _ in range(3))
    anchor_count = reader.count('soft body anchor')
    anchors = []
    for anchor_index in range(anchor_count):
        try:
            rigid = reader.index(layout.rigid_size)
            vertex = reader.index(layout.vertex_size)
            near = reader.u8() != 0
            anchors.append((rigid, vertex, near))
        except PmxError as failure:
            raise PmxError('anchor %d: %s' % (anchor_index, failure)) from None
    pin_count = reader.count('pinned vertex')
    pinned = []
    for pin_index in range(pin_count):
        try:
            pinned.append(reader.index(layout.vertex_size))
        except PmxError as failure:
            raise PmxError('pinned vertex %d: %s' % (pin_index, failure)) from None
    return SoftBody(name, name_en, shape, material, group, mask, flags, blink_distance, cluster_count,
                    total_mass, collision_margin, aero_model, vcf, dp, dg, lf, pr, vc, df, mt, chr, khr, shr,
                    ahr, srhr_cl, skhr_cl, sshr_cl, sr_splt_cl, sk_splt_cl, ss_splt_cl, v_it, p_it, d_it,
                    c_it, lst, ast, vst, tuple(anchors), tuple(pinned))
