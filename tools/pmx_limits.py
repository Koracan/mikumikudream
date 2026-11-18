#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""直接从 PMX 字节里读关节限位、连接的两颗刚体与每颗刚体挂在哪根骨上。

骨段还读父骨下标与物理演算後标志；判物理能碰到哪些骨要用层级，只能按资产口径读。
只读到 joints 段为止，不实现软体。
这份读侧独立于产品，避免被测实现的读侧同时决定期望值。
"""
import struct

SETTING_ORDER = (
    "encoding",            # 0 = UTF-16LE, 1 = UTF-8
    "additional_uv",
    "vertex_index_size",
    "texture_index_size",
    "material_index_size",
    "bone_index_size",
    "morph_index_size",
    "rigidbody_index_size",
)

BONE_TAIL_IS_BONE = 0x0001
BONE_APPEND_ROTATE = 0x0100
BONE_APPEND_MOVE = 0x0200
BONE_FIXED_AXIS = 0x0400
BONE_LOCAL_AXIS = 0x0800
BONE_EXTERNAL_PARENT = 0x2000
BONE_IK = 0x0020
#: 物理演算後变形：这批骨的姿态由物理之后的第二遍求值决定。
BONE_DEFORM_AFTER_PHYSICS = 0x1000

MORPH_GROUP, MORPH_VERTEX, MORPH_BONE = 0, 1, 2
MORPH_UV = 3
MORPH_UV_MAX = 7
MORPH_MATERIAL, MORPH_FLIP, MORPH_IMPULSE = 8, 9, 10

FRAME_TARGET_BONE, FRAME_TARGET_MORPH = 0, 1


class PmxError(Exception):
    """字节流在这个位置读不下去（不是读到了别的值）。"""


class _Reader(object):
    def __init__(self, data, path=""):
        self.data = data
        self.path = path
        self.at = 0
        self.widths = {}

    def take(self, count):
        end = self.at + count
        if end > len(self.data):
            raise PmxError("%s: the byte stream is too short at %d (wanted %d bytes, only %d are left)"
                           % (self.path, self.at, count, len(self.data) - self.at))
        chunk = self.data[self.at:end]
        self.at = end
        return chunk

    def u8(self):
        return self.take(1)[0]

    def u16(self):
        return struct.unpack_from("<H", self.take(2))[0]

    def i32(self):
        return struct.unpack_from("<i", self.take(4))[0]

    def f32(self):
        return struct.unpack_from("<f", self.take(4))[0]

    def floats(self, count):
        return list(struct.unpack_from("<%df" % count, self.take(4 * count)))

    def vec3(self):
        return tuple(self.floats(3))

    def text(self):
        size = self.i32()
        if size < 0:
            raise PmxError("%s: the string length is negative (%d), the byte layout here has already drifted" % (self.path, size))
        raw = self.take(size)
        return raw.decode("utf-16-le" if self.widths["encoding"] == 0 else "utf-8", "replace")

    def index(self, slot):
        size = self.widths[slot]
        if size == 1:
            value = self.u8()
        elif size == 2:
            value = self.u16()
        elif size == 4:
            value = self.i32()
        else:
            raise PmxError("%s: the index width %r=%d is not 1/2/4" % (self.path, slot, size))
        # PMX 用全 F 表示「无」（各宽度各写各的），读出来归一成 -1。
        return -1 if value == (1 << (8 * size)) - 1 else value


def _read_header(r):
    if r.data[:4] != b"PMX ":
        raise PmxError("%s: the magic is not 'PMX '" % r.path)
    r.at = 4
    r.version = struct.unpack_from("<f", r.take(4))[0]
    setting_count = r.u8()
    if setting_count < 8:
        raise PmxError("%s: setting_count=%d < 8" % (r.path, setting_count))
    for offset, name in enumerate(SETTING_ORDER):
        r.widths[name] = r.u8()
    for _ in range(setting_count - len(SETTING_ORDER)):
        r.u8()
    r.name = r.text()
    r.name_en = r.text()
    r.comment = r.text()
    r.comment_en = r.text()


def _skip_vertices(r):
    count = r.i32()
    for _ in range(count):
        r.floats(3)
        r.floats(3)
        r.floats(2)
        r.floats(r.widths["additional_uv"] * 4)
        skin = r.u8()
        if skin == 0:
            r.take(r.widths["bone_index_size"])
        elif skin == 1:
            r.take(2 * r.widths["bone_index_size"])
            r.f32()
        elif skin == 2:
            r.take(4 * r.widths["bone_index_size"])
            r.floats(4)
        elif skin == 3:
            r.take(2 * r.widths["bone_index_size"])
            r.f32()
            r.floats(9)
        elif skin == 4:
            r.take(4 * r.widths["bone_index_size"])
            r.floats(4)
        else:
            raise PmxError("%s: the vertex skin type %d is not in 0..4" % (r.path, skin))
        r.f32()


def _skip_faces(r):
    count = r.i32()
    r.take(count * r.widths["vertex_index_size"])


def _skip_textures(r):
    count = r.i32()
    for _ in range(count):
        r.text()


def _skip_materials(r):
    count = r.i32()
    for _ in range(count):
        r.text()
        r.text()
        r.floats(4)
        r.floats(3)
        r.f32()
        r.floats(3)
        r.u8()
        r.floats(4)
        r.f32()
        r.take(r.widths["texture_index_size"])
        r.take(r.widths["texture_index_size"])
        r.u8()
        shared = r.u8()
        r.take(1 if shared != 0 else r.widths["texture_index_size"])
        r.text()
        r.i32()


def _read_bones(r):
    count = r.i32()
    bones = []
    for _ in range(count):
        name = r.text()
        r.text()
        origin = r.vec3()
        parent = r.index("bone_index_size")
        r.i32()
        flags = r.u16()
        if flags & BONE_TAIL_IS_BONE:
            r.take(r.widths["bone_index_size"])
        else:
            r.floats(3)
        if flags & (BONE_APPEND_ROTATE | BONE_APPEND_MOVE):
            r.take(r.widths["bone_index_size"])
            r.f32()
        if flags & BONE_FIXED_AXIS:
            r.floats(3)
        if flags & BONE_LOCAL_AXIS:
            r.floats(6)
        if flags & BONE_EXTERNAL_PARENT:
            r.i32()
        if flags & BONE_IK:
            r.take(r.widths["bone_index_size"])
            r.i32()
            r.f32()
            links = r.i32()
            for _ in range(links):
                r.take(r.widths["bone_index_size"])
                if r.u8():
                    r.floats(3)
                    r.floats(3)
        bones.append({"name": name, "origin": origin, "parent": parent,
                      "deform_after_physics": bool(flags & BONE_DEFORM_AFTER_PHYSICS)})
    return bones


def _skip_morphs(r):
    count = r.i32()
    for _ in range(count):
        r.text()
        r.text()
        r.u8()
        mtype = r.u8()
        offsets = r.i32()
        for _ in range(offsets):
            if mtype == MORPH_GROUP:
                r.take(r.widths["morph_index_size"])
                r.f32()
            elif mtype == MORPH_VERTEX:
                r.take(r.widths["vertex_index_size"])
                r.floats(3)
            elif mtype == MORPH_BONE:
                r.take(r.widths["bone_index_size"])
                r.floats(3)
                r.floats(4)
            elif MORPH_UV <= mtype <= MORPH_UV_MAX:
                r.take(r.widths["vertex_index_size"])
                r.floats(4)
            elif mtype == MORPH_MATERIAL:
                r.take(r.widths["material_index_size"])
                r.u8()
                r.floats(4)
                r.floats(3)
                r.f32()
                r.floats(3)
                r.floats(4)
                r.f32()
                r.floats(4)
                r.floats(4)
                r.floats(4)
            elif mtype == MORPH_FLIP:
                r.take(r.widths["morph_index_size"])
                r.f32()
            elif mtype == MORPH_IMPULSE:
                r.take(r.widths["rigidbody_index_size"])
                r.u8()
                r.floats(3)
                r.floats(3)
            else:
                raise PmxError("%s: the morph type %d is not in 0..10" % (r.path, mtype))


def _skip_frames(r):
    count = r.i32()
    for _ in range(count):
        r.text()
        r.text()
        r.u8()
        elements = r.i32()
        for _ in range(elements):
            target = r.u8()
            if target == FRAME_TARGET_BONE:
                r.take(r.widths["bone_index_size"])
            elif target == FRAME_TARGET_MORPH:
                r.take(r.widths["morph_index_size"])
            else:
                raise PmxError("%s: the show-frame element target=%d is not 0/1" % (r.path, target))


def _read_rigid_bodies(r):
    count = r.i32()
    bodies = []
    for _ in range(count):
        name = r.text()
        r.text()
        bone = r.index("bone_index_size")
        group = r.u8()
        mask = r.u16()
        shape = r.u8()
        size = r.vec3()
        position = r.vec3()
        orientation = r.vec3()
        mass = r.f32()
        r.f32()
        r.f32()
        r.f32()
        r.f32()
        mode = r.u8()
        bodies.append({"name": name, "bone": bone, "group": group, "mask": mask, "shape": shape,
                       "size": size, "position": position, "orientation": orientation,
                       "mass": mass, "mode": mode})
    return bodies


def _read_joints(r):
    count = r.i32()
    joints = []
    for _ in range(count):
        name = r.text()
        r.text()
        jtype = r.u8()
        rb_a = r.index("rigidbody_index_size")
        rb_b = r.index("rigidbody_index_size")
        origin = r.vec3()
        orientation = r.vec3()
        linear_lower = r.vec3()
        linear_upper = r.vec3()
        angular_lower = r.vec3()
        angular_upper = r.vec3()
        linear_stiffness = r.vec3()
        angular_stiffness = r.vec3()
        joints.append({"name": name, "type": jtype, "rigid_body_a": rb_a, "rigid_body_b": rb_b,
                       "origin": origin, "orientation": orientation,
                       "linear_lower_limit": linear_lower, "linear_upper_limit": linear_upper,
                       "angular_lower_limit": angular_lower, "angular_upper_limit": angular_upper,
                       "linear_stiffness": linear_stiffness, "angular_stiffness": angular_stiffness})
    return joints


def read(path):
    """读一份 PMX 的骨（名字+静置原点）、刚体（挂在哪根骨）、关节（限位盒）。"""
    with open(path, "rb") as handle:
        data = handle.read()
    r = _Reader(data, path)
    _read_header(r)
    _skip_vertices(r)
    _skip_faces(r)
    _skip_textures(r)
    _skip_materials(r)
    bones = _read_bones(r)
    _skip_morphs(r)
    _skip_frames(r)
    bodies = _read_rigid_bodies(r)
    joints = _read_joints(r)
    return {"path": path, "name": r.name, "version": r.version, "bones": bones,
            "rigid_bodies": bodies, "joints": joints, "bytes_read": r.at, "bytes_total": len(data)}


def scale_diagonal(model):
    """模型的静置尺度：骨架静置原点的包围盒对角线，判据余量按它定。"""
    axes = [0.0, 0.0, 0.0]
    if not model["bones"]:
        return 0.0
    for axis in range(3):
        values = [bone["origin"][axis] for bone in model["bones"]]
        axes[axis] = max(values) - min(values)
    return (axes[0] ** 2 + axes[1] ** 2 + axes[2] ** 2) ** 0.5


def main(argv=None):
    import argparse
    import json
    parser = argparse.ArgumentParser(description="prints the bones / rigid bodies / joints of a PMX (an independent read side)")
    parser.add_argument("model")
    parser.add_argument("--joints-only", action="store_true")
    args = parser.parse_args(argv)
    model = read(args.model)
    payload = {"path": model["path"], "name": model["name"], "version": model["version"],
               "scale_diagonal": scale_diagonal(model), "bones": len(model["bones"]),
               "rigid_bodies": len(model["rigid_bodies"]), "joints": len(model["joints"])}
    if not args.joints_only:
        payload["detail"] = model["joints"]
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())
