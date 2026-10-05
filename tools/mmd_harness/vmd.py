# -*- coding: utf-8 -*-
"""VMD 骨键的读写：把「插值块第 63 字节」当一等公民。

111 字节的骨记录布局：

    0..14   15 字节 CP932 骨名
    15..18  uint32 帧号
    19..30  float32 平移 x, y, z（**相对静置位的偏移**）
    31..46  float32 旋转 x, y, z, w
    47..110 64 字节插值块      -> 「byte 63」= 记录偏移 110

块的前 16 字节是四条贝塞尔曲线（通道*16 + k，k 取 0/4/8/12）；后 48 字节是 MMD 写的滑动副本，
其中块内偏移 61 / 62 / 63 是本仓规范重建**恒写 0** 的三个。第三个就是票 08 观测的那个字节：
**MMD 自己的写侧给物理骨（被动态刚体驱动的骨）的键写 0x40、给非物理骨的键写 0**，
而本仓写侧恒写 0（观测报告 .scratch/physics-preroll/research-08-vmd-flag.md）。

本模块只做字节；「这个字节有什么作用」是研究结论，不是这里的事。
"""
import os
import struct

BONE_STRIDE = 111
BLOCK_AT = 47
FLAG_IN_BLOCK = 63
FLAG_AT = BLOCK_AT + FLAG_IN_BLOCK          # 110
CANONICAL_ZERO_IN_BLOCK = (61, 62, 63)

#: MMD 默认的线性骨曲线。
LINEAR = ((20, 20, 107, 107),) * 4


class VmdError(ValueError):
    """不是 VMD / 骨名太长 / 值越界。"""


def canonical_block(curve):
    """与 src/io/vmd_file.cpp 写出来的那 64 字节逐字节相同。"""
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
        """插值块第 63 字节（记录偏移 110）。"""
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
    out += b"Vocaloid Motion Data 0002" + b"\x00" * 5      # 25 字节串 + 5 字节补零 = 30
    name = vmd.model_name.encode("cp932")[:20]
    out += name + b"\x00" * (20 - len(name))
    out += struct.pack("<i", len(vmd.bones))
    for bone in vmd.bones:
        out += bone.bytes()
    out += struct.pack("<i", vmd.morphs)
    out += struct.pack("<i", vmd.cameras)
    # 形态 / 相机 / 属性段都不写（本仓的测试动作里没有它们）
    return bytes(out)


def make_bone_keys(out_path, bone, frames, pos, flag=0, ramp=(0.0, 0.0, 0.0),
                   root_bone="全ての親", root_frames=(), model_name=""):
    """生成一份只有骨键的 VMD：bone 每帧一个键，root_bone 只打若干帧。

    frames = 0 表示不给 bone 打键（对照臂）。ramp 会在键区间上线性加到 pos 上。
    """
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
    """{byte 63 的取值: 出现次数}。"""
    counts = {}
    for bone in read(path).bones:
        counts[bone.flag] = counts.get(bone.flag, 0) + 1
    return counts


def set_flag(src, dst, value, bone=None):
    vmd = read(src)
    touched = 0
    for bone_key in vmd.bones:
        if bone and bone_key.name != bone:
            continue
        bone_key.set_flag(value)
        touched += 1
    with open(dst, "wb") as handle:
        handle.write(build(vmd))
    return touched
