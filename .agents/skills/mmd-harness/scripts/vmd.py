#!/usr/bin/env python3
"""VMD bone-key reader/writer, focused on byte 63 of the interpolation block.

111-byte bone record: 0..14 bone name (CP932), 15..18 frame, 19..30 translation (offset from
rest pose), 31..46 rotation, 47..110 interpolation block; byte 63 sits at record offset 110.
The block's first 16 bytes are four Bezier curves; the last 48 bytes are MMD's sliding copy,
where bytes 61 / 62 / 63 are always 0 in that copy. MMD's writer puts 0x40 on physics-bone
keys and 0 on non-physics bones; this module reads and writes whatever value is passed.
"""
import os
import struct

BONE_STRIDE = 111
BLOCK_AT = 47
FLAG_IN_BLOCK = 63

LINEAR = ((20, 20, 107, 107),) * 4


class VmdError(ValueError):
    """Not a VMD, bone name too long, or value out of range."""


def canonical_block(curve):
    """The 64 bytes identical to the C++ writer's output."""
    xx1, xy1, xx2, xy2 = curve[0]
    yx1, yy1, yx2, yy2 = curve[1]
    zx1, zy1, zx2, zy2 = curve[2]
    rx1, ry1, rx2, ry2 = curve[3]
    rows = [
        [xx1, yx1, 0, 0, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2],
        [yx1, zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0],
        [zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0],
        [rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0, 0],
    ]
    return bytes(v for row in rows for v in row)


class Bone(object):
    __slots__ = ("name", "frame", "pos", "rot", "block")

    def __init__(self, name, frame, pos, rot, block):
        self.name, self.frame, self.pos, self.rot, self.block = name, int(frame), pos, rot, block

    @property
    def flag(self):
        return self.block[FLAG_IN_BLOCK]

    def set_flag(self, value):
        if not 0 <= value <= 255:
            raise VmdError("byte 63 has to be in 0..255: %r" % value)
        self.block = (self.block[:FLAG_IN_BLOCK] + bytes([value])
                      + self.block[FLAG_IN_BLOCK + 1:])

    def bytes(self):
        name = self.name.encode("cp932")
        if len(name) > 15:
            raise VmdError("the bone name is over 15 bytes: %r" % self.name)
        return (name + b"\x00" * (15 - len(name))
                + struct.pack("<I", self.frame)
                + struct.pack("<3f", *self.pos)
                + struct.pack("<4f", *self.rot)
                + self.block)


class Vmd(object):
    def __init__(self, model_name="", bones=None, morphs=0, cameras=0, extras=None, version=2):
        self.model_name = model_name
        self.bones = bones or []
        self.morphs = morphs
        self.cameras = cameras
        self.extras = extras
        self.version = version


def read(path):
    data = open(path, "rb").read()
    if data[:20] != b"Vocaloid Motion Data":
        raise VmdError("%s: not a VMD (the first 20 bytes are %r)" % (path, data[:20]))
    model = data[30:50].split(b"\x00")[0].decode("cp932", "replace")
    count = struct.unpack_from("<i", data, 50)[0]
    bones = []
    for i in range(count):
        off = 54 + i * BONE_STRIDE
        name = data[off:off + 15].split(b"\x00")[0].decode("cp932", "replace")
        frame = struct.unpack_from("<I", data, off + 15)[0]
        pos = struct.unpack_from("<3f", data, off + 19)
        rot = struct.unpack_from("<4f", data, off + 31)
        block = data[off + BLOCK_AT:off + BLOCK_AT + 64]
        bones.append(Bone(name, frame, pos, rot, block))
    return Vmd(model_name=model, bones=bones)


def build(vmd):
    out = bytearray()
    out += b"Vocaloid Motion Data 0002" + b"\x00" * 5      # 25-byte name + 5 zero padding = 30
    name = vmd.model_name.encode("cp932")[:20]
    out += name + b"\x00" * (20 - len(name))
    out += struct.pack("<i", len(vmd.bones))
    for bone in vmd.bones:
        out += bone.bytes()
    out += struct.pack("<i", vmd.morphs)
    out += struct.pack("<i", vmd.cameras)
    # morph / camera / property sections are not written.
    return bytes(out)


def make_bone_keys(out_path, bone, frames, pos, flag=0, ramp=(0.0, 0.0, 0.0),
                   root_bone="全ての親", root_frames=(), model_name=""):
    """One key per frame on bone; frames=0 writes none; ramp adds linearly to pos."""
    bones = []
    span = max(1, frames - 1)
    for frame in range(frames):
        block = bytearray(canonical_block(LINEAR))
        block[FLAG_IN_BLOCK] = flag
        frame_pos = list(pos)
        for axis, delta in enumerate(ramp):
            frame_pos[axis] = frame_pos[axis] + delta * frame / span
        bones.append(Bone(bone, frame, tuple(frame_pos), (0.0, 0.0, 0.0, 1.0), bytes(block)))
    for frame in root_frames:
        block = bytearray(canonical_block(LINEAR))
        bones.append(Bone(root_bone, frame, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0), bytes(block)))
    bones.sort(key=lambda b: (b.name, b.frame))
    data = build(Vmd(model_name=model_name, bones=bones))
    with open(out_path, "wb") as handle:
        handle.write(data)
    return {"path": os.path.abspath(out_path), "bytes": len(data), "keys": len(bones),
            "bone": bone, "frames": frames, "flag63": flag}


def flag_histogram(path):
    """{value of byte 63: count}."""
    counts = {}
    for bone in read(path).bones:
        counts[bone.flag] = counts.get(bone.flag, 0) + 1
    return counts
