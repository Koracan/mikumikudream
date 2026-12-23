import struct
from dataclasses import dataclass


SIGNATURE_PREFIX = b'Vocaloid Motion Data'
CODE_PAGE = 'cp932'
SIGNATURE_BYTES = 30
MODEL_NAME_BYTES = 20
NAME_BYTES = 15
IK_NAME_BYTES = 20
_BONE_STRIDE = 111
_MORPH_STRIDE = 23
_CAMERA_STRIDE = 61
_LIGHT_STRIDE = 28
_SHADOW_STRIDE = 9
_IK_MIN_STRIDE = 9
_IK_ENABLE_STRIDE = 21


class VmdError(ValueError):
    pass


class Reader:
    __slots__ = ('data', 'position')

    def __init__(self, data):
        self.data = data
        self.position = 0

    def remaining(self):
        return len(self.data) - self.position

    def take(self, count):
        end = self.position + count
        if count < 0 or end > len(self.data):
            raise VmdError('the file ends at byte %d, and reading needs %d more bytes at byte %d'
                           % (len(self.data), count, self.position))
        chunk = self.data[self.position:end]
        self.position = end
        return chunk

    def u8(self):
        return self.take(1)[0]

    def u32(self):
        return struct.unpack('<I', self.take(4))[0]

    def i32(self):
        return struct.unpack('<i', self.take(4))[0]

    def f32(self):
        return struct.unpack('<f', self.take(4))[0]

    def vec3(self):
        return struct.unpack('<3f', self.take(12))

    def vec4(self):
        return struct.unpack('<4f', self.take(16))

    def fixed(self, size):
        return _decode_fixed(self.take(size))


@dataclass(slots=True)
class BoneKey:
    name: str
    frame: int
    translation: tuple
    rotation: tuple
    interpolation: bytes


@dataclass(slots=True)
class MorphKey:
    name: str
    frame: int
    weight: float


@dataclass(slots=True)
class CameraKey:
    frame: int
    distance: float
    position: tuple
    rotation: tuple
    interpolation: bytes
    fov: int
    projection: int


@dataclass(slots=True)
class LightKey:
    frame: int
    color: tuple
    direction: tuple


@dataclass(slots=True)
class ShadowKey:
    frame: int
    mode: int
    distance: float


@dataclass(slots=True)
class IkKey:
    frame: int
    visible: bool
    entries: tuple


@dataclass(slots=True)
class File:
    signature: str
    signature_bytes: bytes
    version: int
    model_name: str
    bone_keys: tuple
    morph_keys: tuple
    camera_keys: tuple
    light_keys: tuple
    shadow_keys: tuple
    ik_keys: tuple
    trailing: tuple


def read(path):
    with open(path, 'rb') as handle:
        return read_bytes(handle.read())


def read_bytes(data):
    reader = Reader(data)
    if len(data) < SIGNATURE_BYTES + MODEL_NAME_BYTES:
        raise VmdError('the file is %d bytes long, and a VMD header needs %d'
                       % (len(data), SIGNATURE_BYTES + MODEL_NAME_BYTES))
    raw_signature = data[:SIGNATURE_BYTES]
    if raw_signature[:20] != SIGNATURE_PREFIX:
        raise VmdError('this is not a VMD file: its first 20 bytes are not the VMD signature')
    signature_bytes = reader.take(SIGNATURE_BYTES)
    signature = signature_bytes.split(b'\x00', 1)[0].decode('ascii', 'replace').rstrip()
    version = 1 if signature_bytes[24:25] == b'1' else 2
    model_name = reader.fixed(MODEL_NAME_BYTES)

    bone_count = _count(reader, 'bone keyframe')
    _fits(reader, bone_count, _BONE_STRIDE, 'bone keyframe')
    bone_keys = []
    for index in range(bone_count):
        try:
            name = reader.fixed(NAME_BYTES)
            frame = reader.u32()
            translation = reader.vec3()
            rotation = reader.vec4()
            interpolation = reader.take(64)
            bone_keys.append(BoneKey(name, frame, translation, rotation, interpolation))
        except VmdError as failure:
            raise VmdError('bone keyframe %d: %s' % (index, failure)) from None

    morph_count = _count(reader, 'morph keyframe')
    _fits(reader, morph_count, _MORPH_STRIDE, 'morph keyframe')
    morph_keys = []
    for index in range(morph_count):
        try:
            morph_keys.append(MorphKey(reader.fixed(NAME_BYTES), reader.u32(), reader.f32()))
        except VmdError as failure:
            raise VmdError('morph keyframe %d: %s' % (index, failure)) from None

    camera_count = _count(reader, 'camera keyframe')
    _fits(reader, camera_count, _CAMERA_STRIDE, 'camera keyframe')
    camera_keys = []
    for index in range(camera_count):
        try:
            frame = reader.u32()
            distance = reader.f32()
            position = reader.vec3()
            rotation = reader.vec3()
            interpolation = reader.take(24)
            fov = reader.i32()
            projection = reader.u8()
            camera_keys.append(CameraKey(frame, distance, position, rotation, interpolation, fov, projection))
        except VmdError as failure:
            raise VmdError('camera keyframe %d: %s' % (index, failure)) from None

    light_count = _count(reader, 'light keyframe')
    _fits(reader, light_count, _LIGHT_STRIDE, 'light keyframe')
    light_keys = []
    for index in range(light_count):
        try:
            light_keys.append(LightKey(reader.u32(), reader.vec3(), reader.vec3()))
        except VmdError as failure:
            raise VmdError('light keyframe %d: %s' % (index, failure)) from None

    shadow_count = _count(reader, 'self shadow keyframe')
    _fits(reader, shadow_count, _SHADOW_STRIDE, 'self shadow keyframe')
    shadow_keys = []
    for index in range(shadow_count):
        try:
            shadow_keys.append(ShadowKey(reader.u32(), reader.u8(), reader.f32()))
        except VmdError as failure:
            raise VmdError('self shadow keyframe %d: %s' % (index, failure)) from None

    ik_keys = []
    if reader.remaining() >= 4:
        ik_count = _count(reader, 'IK keyframe')
        _fits(reader, ik_count, _IK_MIN_STRIDE, 'IK keyframe')
        for index in range(ik_count):
            try:
                frame = reader.u32()
                visible = reader.u8() != 0
                entry_count = _count(reader, 'IK enable')
                _fits(reader, entry_count, _IK_ENABLE_STRIDE, 'IK enable')
                entries = []
                for entry_index in range(entry_count):
                    try:
                        entries.append((reader.fixed(IK_NAME_BYTES), reader.u8() != 0))
                    except VmdError as failure:
                        raise VmdError('entry %d: %s' % (entry_index, failure)) from None
                ik_keys.append(IkKey(frame, visible, tuple(entries)))
            except VmdError as failure:
                raise VmdError('IK keyframe %d: %s' % (index, failure)) from None

    trailing_offset = reader.position
    trailing_size = len(data) - trailing_offset
    trailing = (trailing_offset, trailing_size, data[trailing_offset:trailing_offset + 512])
    return File(signature, signature_bytes, version, model_name, tuple(bone_keys), tuple(morph_keys),
                tuple(camera_keys), tuple(light_keys), tuple(shadow_keys), tuple(ik_keys), trailing)


def _decode_fixed(raw):
    cut = raw.find(b'\x00')
    return (raw if cut < 0 else raw[:cut]).decode(CODE_PAGE, 'replace')


def _count(reader, what):
    value = reader.i32()
    if value < 0:
        raise VmdError('the %s count is %d, and a count cannot be negative' % (what, value))
    return value


def _fits(reader, count, stride, what):
    if count != 0 and stride > reader.remaining() // count:
        raise VmdError('the declared %d %s records (%d bytes) do not fit in the %d bytes left'
                       % (count, what, count * stride, reader.remaining()))


def bone_curves(block):
    curves = []
    for channel in range(4):
        values = block[channel * 16:channel * 16 + 16]
        curves.append((values[0], values[4], values[8], values[12]))
    return tuple(curves)


def camera_curves(block):
    curves = []
    for channel in range(6):
        values = block[channel * 4:channel * 4 + 4]
        curves.append((values[0], values[2], values[1], values[3]))
    return tuple(curves)
