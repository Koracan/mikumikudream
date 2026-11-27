#!/usr/bin/env python3
import struct


PMX_BONE_FLAG_TAIL_IS_BONE = 0x0001
PMX_BONE_FLAG_VISIBLE = 0x0008
PMX_BONE_FLAG_OPERABLE = 0x0010
PMX_BONE_FLAG_APPEND_ROTATE = 0x0100
PMX_BONE_FLAG_APPEND_MOVE = 0x0200
PMX_BONE_FLAG_FIXED_AXIS = 0x0400
PMX_BONE_FLAG_LOCAL_AXIS = 0x0800
PMX_BONE_FLAG_EXTERNAL_PARENT = 0x2000
PMX_BONE_FLAG_DEFORM_AFTER_PHYSICS = 0x1000
PMX_BONE_FLAG_IK = 0x0020

PMX_MORPH_GROUP = 0
PMX_MORPH_VERTEX = 1
PMX_MORPH_BONE = 2
PMX_MORPH_UV = 3
PMX_MORPH_UV_MAX = 7
PMX_MORPH_MATERIAL = 8
PMX_MORPH_FLIP = 9
PMX_MORPH_IMPULSE = 10


def pmx(data):
    assert data[:4] == b"PMX ", "not a PMX file"
    version = struct.unpack_from("<f", data, 4)[0]
    setting_count = data[8]
    encoding = data[9]
    additional_uv = data[10]
    widths = {
        "vertex_index_size": data[11],
        "texture_index_size": data[12],
        "material_index_size": data[13],
        "bone_index_size": data[14],
        "morph_index_size": data[15],
        "rigidbody_index_size": data[16],
    }
    off = 9 + setting_count

    def text(at):
        length = int.from_bytes(data[at:at + 4], "little")
        raw = data[at + 4:at + 4 + length]
        at += 4 + length
        codec = "utf-16-le" if encoding == 0 else "utf-8"
        return raw.decode(codec, "replace"), at

    def index(at, slot):
        size = widths[slot]
        raw = int.from_bytes(data[at:at + size], "little")
        limit = (1 << (8 * size)) - 1
        return (-1 if raw == limit else raw), at + size

    for _ in range(4):
        _value, off = text(off)

    vertex_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    for _ in range(vertex_count):
        off += 12 + 12 + 8 + additional_uv * 16
        skin_type = data[off]
        off += 1
        if skin_type == 0:
            off += widths["bone_index_size"]
        elif skin_type == 1:
            off += widths["bone_index_size"] * 2 + 4
        elif skin_type in (2, 4):
            off += widths["bone_index_size"] * 4 + 16
        elif skin_type == 3:
            off += widths["bone_index_size"] * 2 + 4 + 36
        else:
            raise AssertionError("unknown skinning type %d" % skin_type)
        off += 4

    index_count = int.from_bytes(data[off:off + 4], "little")
    off += 4 + index_count * widths["vertex_index_size"]

    texture_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    for _ in range(texture_count):
        _value, off = text(off)

    material_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    for _ in range(material_count):
        _value, off = text(off)
        _value, off = text(off)
        off += 16 + 12 + 4 + 12 + 1 + 16 + 4
        off += widths["texture_index_size"] * 2 + 1
        common_toon = data[off]
        off += 1
        off += 1 if common_toon else widths["texture_index_size"]
        _value, off = text(off)
        off += 4

    bone_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    bones = []
    for index_no in range(bone_count):
        name, off = text(off)
        name_en, off = text(off)
        off += 12
        parent, off = index(off, "bone_index_size")
        layer = int.from_bytes(data[off:off + 4], "little", signed=True)
        off += 4
        flags = int.from_bytes(data[off:off + 2], "little")
        off += 2
        off += widths["bone_index_size"] if (flags & PMX_BONE_FLAG_TAIL_IS_BONE) else 12
        append_parent = -1
        if flags & (PMX_BONE_FLAG_APPEND_ROTATE | PMX_BONE_FLAG_APPEND_MOVE):
            append_parent, off = index(off, "bone_index_size")
            off += 4
        if flags & PMX_BONE_FLAG_FIXED_AXIS:
            off += 12
        if flags & PMX_BONE_FLAG_LOCAL_AXIS:
            off += 24
        if flags & PMX_BONE_FLAG_EXTERNAL_PARENT:
            off += 4
        ik = None
        if flags & PMX_BONE_FLAG_IK:
            target, off = index(off, "bone_index_size")
            loop_count, angle_limit, link_count = struct.unpack_from("<ifI", data, off)
            off += 12
            links = []
            for _link in range(link_count):
                link_bone, off = index(off, "bone_index_size")
                has_limit = data[off]
                off += 1
                links.append(link_bone)
                if has_limit:
                    off += 24
            ik = {"target": target, "loop": loop_count, "angle_limit": angle_limit, "links": links}
        bones.append({"index": index_no, "name": name, "name_en": name_en, "parent": parent, "layer": layer,
                      "flags": flags, "append_parent": append_parent, "ik": ik})

    morph_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    morphs = []
    for _ in range(morph_count):
        name, off = text(off)
        _name_en, off = text(off)
        category = data[off]
        off += 1
        morph_type = data[off]
        off += 1
        count = int.from_bytes(data[off:off + 4], "little")
        off += 4
        for _k in range(count):
            if morph_type == PMX_MORPH_GROUP:
                off += widths["morph_index_size"] + 4
            elif morph_type == PMX_MORPH_VERTEX:
                off += widths["vertex_index_size"] + 12
            elif morph_type == PMX_MORPH_BONE:
                off += widths["bone_index_size"] + 28
            elif PMX_MORPH_UV <= morph_type <= PMX_MORPH_UV_MAX:
                off += widths["vertex_index_size"] + 16
            elif morph_type == PMX_MORPH_MATERIAL:
                off += widths["material_index_size"] + 1 + 16 + 12 + 4 + 12 + 16 + 4 + 48
            elif morph_type == PMX_MORPH_FLIP:
                off += widths["morph_index_size"] + 4
            elif morph_type == PMX_MORPH_IMPULSE:
                off += widths["rigidbody_index_size"] + 1 + 24
            else:
                raise AssertionError("unknown morph type %d" % morph_type)
        morphs.append({"name": name, "category": category, "type": morph_type, "count": count})

    frame_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    frames = []
    for _ in range(frame_count):
        name, off = text(off)
        _name_en, off = text(off)
        special_flag = data[off]
        off += 1
        count = int.from_bytes(data[off:off + 4], "little")
        off += 4
        elements = []
        for _k in range(count):
            target = data[off]
            off += 1
            if target == 0:
                element_index, off = index(off, "bone_index_size")
            elif target == 1:
                element_index, off = index(off, "morph_index_size")
            else:
                raise AssertionError("unknown frame element target %d" % target)
            elements.append({"target": target, "index": element_index})
        frames.append({"name": name, "special_flag": special_flag, "count": count, "elements": elements})

    rigid_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    rigid_bodies = []
    for rigid_index in range(rigid_count):
        name, off = text(off)
        name_en, off = text(off)
        offsets = {}
        offsets["bone"] = off
        bone, off = index(off, "bone_index_size")
        offsets["group"] = off
        group = data[off]
        off += 1
        offsets["mask"] = off
        mask = int.from_bytes(data[off:off + 2], "little")
        off += 2
        offsets["shape"] = off
        shape = data[off]
        off += 1
        offsets["size"] = off
        size = struct.unpack_from("<3f", data, off)
        off += 12
        offsets["position"] = off
        position = struct.unpack_from("<3f", data, off)
        off += 12
        offsets["rotation"] = off
        rotation = struct.unpack_from("<3f", data, off)
        off += 12
        offsets["mass"] = off
        (mass,) = struct.unpack_from("<f", data, off)
        off += 4
        offsets["move_damping"] = off
        (move_damping,) = struct.unpack_from("<f", data, off)
        off += 4
        offsets["rotation_damping"] = off
        (rotation_damping,) = struct.unpack_from("<f", data, off)
        off += 4
        offsets["restitution"] = off
        (restitution,) = struct.unpack_from("<f", data, off)
        off += 4
        offsets["friction"] = off
        (friction,) = struct.unpack_from("<f", data, off)
        off += 4
        offsets["mode"] = off
        mode = data[off]
        off += 1
        rigid_bodies.append({"index": rigid_index, "name": name, "name_en": name_en, "bone": bone,
                             "group": group, "mask": mask, "shape": shape, "size": size,
                             "position": position, "rotation": rotation, "mass": mass,
                             "move_damping": move_damping, "rotation_damping": rotation_damping,
                             "restitution": restitution, "friction": friction, "mode": mode,
                             "offsets": offsets})

    joint_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    joints = []
    for joint_index in range(joint_count):
        name, off = text(off)
        name_en, off = text(off)
        offsets = {}
        offsets["type"] = off
        joint_type = data[off]
        off += 1
        offsets["rigid_body_a"] = off
        rigid_body_a, off = index(off, "rigidbody_index_size")
        offsets["rigid_body_b"] = off
        rigid_body_b, off = index(off, "rigidbody_index_size")
        fields = {}
        for field in ("origin", "orientation", "linear_lower_limit", "linear_upper_limit",
                      "angular_lower_limit", "angular_upper_limit", "linear_stiffness",
                      "angular_stiffness"):
            offsets[field] = off
            fields[field] = struct.unpack_from("<3f", data, off)
            off += 12
        entry = {"index": joint_index, "name": name, "name_en": name_en, "type": joint_type,
                 "rigid_body_a": rigid_body_a, "rigid_body_b": rigid_body_b, "offsets": offsets}
        entry.update(fields)
        joints.append(entry)

    soft_body_count = 0
    if version >= 2.1:
        soft_body_count = int.from_bytes(data[off:off + 4], "little")
        off += 4
        for _ in range(soft_body_count):
            _name, off = text(off)
            _name_en, off = text(off)
            off += 1 + widths["material_index_size"] + 1 + 2 + 1 + 4 + 4 + 4 + 4 + 4
            off += 12 * 4 + 6 * 4
            off += 4 * 4
            off += 12
            anchors = int.from_bytes(data[off:off + 4], "little")
            off += 4
            off += anchors * (widths["rigidbody_index_size"] + widths["vertex_index_size"] + 1)
            pins = int.from_bytes(data[off:off + 4], "little")
            off += 4
            off += pins * widths["vertex_index_size"]

    return {"widths": widths, "end": off, "size": len(data), "bones": bones, "morphs": morphs,
            "frames": frames, "rigid_bodies": rigid_bodies, "joints": joints, "counts": {
                "vertices": vertex_count, "indices": index_count, "textures": texture_count,
                "materials": material_count, "bones": bone_count, "morphs": morph_count,
                "frames": frame_count, "rigid_bodies": rigid_count, "joints": joint_count,
                "soft_bodies": soft_body_count}}


VMD_BONE_STRIDE = 111
VMD_MORPH_STRIDE = 23
VMD_CAMERA_STRIDE = 61
VMD_LIGHT_STRIDE = 28
VMD_SELF_SHADOW_STRIDE = 9
VMD_IK_ENABLE_STRIDE = 21
VMD_INTERPOLATION_OFFSET = 15 + 4 + 12 + 16
DEFAULT_CURVES = ((20, 20, 107, 107),) * 4


def curve_fields(block):
    curves = []
    for channel in range(4):
        values = block[channel * 16:(channel + 1) * 16]
        curves.append((values[0], values[4], values[8], values[12]))
    return curves


def canonical_bone_block(curves):
    (xx1, xy1, xx2, xy2), (yx1, yy1, yx2, yy2), (zx1, zy1, zx2, zy2), (rx1, ry1, rx2, ry2) = curves
    rows = [
        [xx1, yx1, 0, 0, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2],
        [yx1, zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0],
        [zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0],
        [rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0, 0],
    ]
    out = bytearray()
    for row in rows:
        out += bytes(row)
    return bytes(out)


def golden_default_block():
    return bytes([
        20, 20, 0, 0, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107,
        20, 20, 20, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107, 0,
        20, 20, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107, 0, 0,
        20, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107, 0, 0, 0,
    ])


def vmd(data):
    assert data[:25] == b"Vocaloid Motion Data 0002", "not a VMD 0002 file"
    off = 30 + 20
    out = {"model_name_field": data[30:50]}
    bone_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    bone_keys = []
    for index in range(bone_count):
        raw = data[off:off + VMD_BONE_STRIDE]
        block = raw[VMD_INTERPOLATION_OFFSET:VMD_INTERPOLATION_OFFSET + 64]
        bone_keys.append({"index": index,
                          "name": raw[:15].split(b"\x00", 1)[0].decode("cp932", "replace"),
                          "frame": struct.unpack_from("<I", raw, 15)[0],
                          "position": struct.unpack_from("<3f", raw, 19),
                          "rotation": struct.unpack_from("<4f", raw, 31),
                          "block": block, "record": raw, "offset": off})
        off += VMD_BONE_STRIDE
    out["bone_keys"] = bone_keys
    out["bone_end"] = off

    morph_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    morph_keys = []
    for index in range(morph_count):
        raw = data[off:off + VMD_MORPH_STRIDE]
        morph_keys.append({"index": index,
                           "name": raw[:15].split(b"\x00", 1)[0].decode("cp932", "replace"),
                           "frame": struct.unpack_from("<I", raw, 15)[0],
                           "weight": struct.unpack_from("<f", raw, 19)[0],
                           "offset": off})
        off += VMD_MORPH_STRIDE
    out["morph_keys"] = morph_keys

    camera_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    camera_frames = []
    camera_records = []
    for _ in range(camera_count):
        camera_frames.append(int.from_bytes(data[off:off + 4], "little"))
        camera_records.append({
            "frame": int.from_bytes(data[off:off + 4], "little"),
            "distance": struct.unpack_from("<f", data, off + 4)[0],
            "look_at": struct.unpack_from("<3f", data, off + 8),
            "angle": struct.unpack_from("<3f", data, off + 20),
            "interpolation": data[off + 32:off + 56],
            "fov": struct.unpack_from("<i", data, off + 56)[0],
            # VMD writes one byte: 0 is the perspective camera and 1 the orthographic one.
            "perspective": data[off + 60] == 0,
            "record": data[off:off + VMD_CAMERA_STRIDE],
            "offset": off,
        })
        off += VMD_CAMERA_STRIDE
    out["camera_keys"] = camera_frames
    out["camera_records"] = camera_records

    light_count = int.from_bytes(data[off:off + 4], "little")
    off += 4 + light_count * VMD_LIGHT_STRIDE
    out["light_keys"] = light_count

    shadow_count = int.from_bytes(data[off:off + 4], "little")
    off += 4 + shadow_count * VMD_SELF_SHADOW_STRIDE
    out["self_shadow_keys"] = shadow_count

    ik_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    ik_keys = []
    for _ in range(ik_count):
        frame = int.from_bytes(data[off:off + 4], "little")
        visible = data[off + 4] != 0
        entries = int.from_bytes(data[off + 5:off + 9], "little")
        off += 9
        enables = []
        for _entry in range(entries):
            enables.append((data[off:off + 15].split(b"\x00", 1)[0].decode("cp932", "replace"),
                            data[off + 20] != 0))
            off += VMD_IK_ENABLE_STRIDE
        ik_keys.append({"frame": frame, "visible": visible, "enables": enables})
    out["ik_keys"] = ik_keys
    out["end"] = off
    out["size"] = len(data)
    return out


def camera_section_bounds(data):
    """镜头那一段在文件里的起止：起点是形态键之后，终点是它自己的计数器加它自己的条数（容器分段）。"""
    parsed = vmd(data)
    start = parsed["bone_end"] + 4 + len(parsed["morph_keys"]) * VMD_MORPH_STRIDE
    if int.from_bytes(data[start:start + 4], "little") != len(parsed["camera_keys"]):
        raise AssertionError("the camera section of this file does not start at byte %d (the count there is not the"
                             " %d key(s) this file parses to)" % (start, len(parsed["camera_keys"])))
    return start, start + 4 + len(parsed["camera_keys"]) * VMD_CAMERA_STRIDE


def without_the_camera_section(data):
    """一份 VMD 去掉镜头那一段之后的字节：计数器写 0，其余部分原样（模型那一半的容器形状）。"""
    start, end = camera_section_bounds(data)
    return data[:start] + b"\x00\x00\x00\x00" + data[end:]


def camera_section_records(data):
    start, end = camera_section_bounds(data)
    return data[start + 4:end]


def non_canonical_blocks(parsed):
    return [key for key in parsed["bone_keys"]
            if key["block"] != canonical_bone_block(curve_fields(key["block"]))]


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def patched_body_floats(data, patches):
    out = bytearray(data)
    parsed = pmx(bytes(out))
    bodies = {body["name"]: body for body in parsed["rigid_bodies"]}
    for name, field, value in patches:
        if name not in bodies:
            raise AssertionError("the copy has no rigid body named %r" % (name,))
        base = field
        extra = 0
        if "[" in field:
            base, _, rest = field.partition("[")
            extra = 4 * int(rest.rstrip("]"))
        if base not in bodies[name]["offsets"]:
            raise AssertionError("the rigid body %r has no field %r" % (name, field))
        struct.pack_into("<f", out, bodies[name]["offsets"][base] + extra, value)
    return bytes(out)


# PMX 索引槽的宽度由文件头的 bone_index_size / rigidbody_index_size 决定，-1 写成该宽度的全 F
FIELD_KINDS = {
    "bone": "index", "group": "u8", "mask": "u16", "shape": "u8", "size": "vec3",
    "position": "vec3", "rotation": "vec3", "mass": "f32", "move_damping": "f32",
    "rotation_damping": "f32", "restitution": "f32", "friction": "f32", "mode": "u8",
    "type": "u8", "rigid_body_a": "index", "rigid_body_b": "index", "origin": "vec3",
    "orientation": "vec3", "linear_lower_limit": "vec3", "linear_upper_limit": "vec3",
    "angular_lower_limit": "vec3", "angular_upper_limit": "vec3", "linear_stiffness": "vec3",
    "angular_stiffness": "vec3",
}


def patched_pmx(data, body_patches=(), joint_patches=()):
    out = bytearray(data)
    parsed = pmx(bytes(out))
    widths = parsed["widths"]

    def slot(entries, key, what):
        for entry in entries:
            if entry["name"] == key or entry["index"] == key:
                return entry
        raise AssertionError("the copy has no %s %r (the ones it has are %r)"
                             % (what, key, [entry["name"] for entry in entries]))

    def write(entry, field, value, what):
        if field not in FIELD_KINDS or field not in entry["offsets"]:
            raise AssertionError("%s %r has no field %r" % (what, entry["name"], field))
        kind = FIELD_KINDS[field]
        at = entry["offsets"][field]
        if kind == "u8":
            struct.pack_into("<B", out, at, int(value) & 0xFF)
        elif kind == "u16":
            struct.pack_into("<H", out, at, int(value) & 0xFFFF)
        elif kind == "f32":
            struct.pack_into("<f", out, at, float(value))
        elif kind == "vec3":
            x, y, z = value
            struct.pack_into("<3f", out, at, float(x), float(y), float(z))
        elif kind == "index":
            size = widths["bone_index_size"] if field == "bone" else widths["rigidbody_index_size"]
            raw = (1 << (8 * size)) - 1 if int(value) < 0 else int(value)
            out[at:at + size] = raw.to_bytes(size, "little")
        else:
            raise AssertionError("unknown field kind %r" % kind)

    for key, field, value in body_patches:
        write(slot(parsed["rigid_bodies"], key, "rigid body"), field, value, "rigid body")
    for key, field, value in joint_patches:
        write(slot(parsed["joints"], key, "joint"), field, value, "joint")
    return bytes(out)
