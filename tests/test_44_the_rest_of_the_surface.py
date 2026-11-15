#!/usr/bin/env python3
"""新的判据模块，还没有删过东西。射程：fixtures/specs/all-sections.spec 从零到落盘 —— 一条命令的退出码，以及
盘上那两份字节里构图结构与动作结构的每一个段：骨（含 IK 链与付与）、形态（六种偏移各一）、显示枠、刚体、关节、
软体（含锚点与钉住顶点），动作侧的骨键（含四条曲线）、形态键、IK 开关键与光照键。计数与字段由一个不 import 产品
代码的字节读者读出来，期望值手抄自那份规格与 io 的段结构（src/io/pmx_file.h、src/io/vmd_file.h 的字段）。

两件它判不到的事先说清楚。算子的写后复核（parse_* 读回 + compare_* 与规格逐字段比）与写入同源：同一个规格 POD
既写又比，所以它判不出「写侧把规格读错了」——那一半由本模块的字节读者判。写后复核的覆盖面（每一格都在比）不在
本模块判：那是 probe.cpp 自己的账，票面记了逐段的核对表。段名的未知词、枚举的未知词由本模块判（读数点名文件与
行号），规格文本的措辞不判。

反证打在哪两条上：把一个刚体的 shape 写成一个不存在的词（生成失败，读数点名文件、行与那张词表），以及把写出来
的那份 pmx 的关节类型字节改一个数（字节读者读到的类型跟着变，说明它读的正是那一格，不是对着自己点头）。

重新立的条件：规格语言长出新的一段（比如自阴影键、材质形态），或者某个段的字节布局换了次序时，这份账要跟着改。
"""
import os
import shutil
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import operator_script_support  # noqa: E402
import tmp_root  # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
WORK = tmp_root.tmp_dir("t234-all-sections")
SPECS = os.path.join(ROOT, "fixtures", "specs")
SAMPLE = "all-sections"

# 手抄自规格的段计数（规格里那几行是唯一来源，不由被测实现现算）。
COUNTS = {"vertices": 4, "indices": 6, "materials": 1, "bones": 11, "morphs": 6,
          "frames": 2, "rigid_bodies": 3, "joints": 2, "soft_bodies": 1, "textures": 0}

# 手抄自规格的骨：父骨下标、flags、IK 目标/循环/角限、付与父骨与权重、IK 链（骨下标、是否限位、min、max）。
BONES = [
    {"parent": -1, "flags": 0x001E, "ik": None, "append": None},
    {"parent": 0, "flags": 0x001E, "ik": None, "append": None},
    {"parent": 1, "flags": 0x001E, "ik": None, "append": None},
    {"parent": 2, "flags": 0x001E, "ik": None, "append": None},
    {"parent": 0, "flags": 0x0026, "ik": {"target": 3, "loop": 40, "angle_limit": 2.0,
                                          "links": [(3, False, None, None),
                                                    (2, True, (-2.2, -2.2, -2.2), (0.1, 0.1, 0.1))]},
     "append": None},
    {"parent": 0, "flags": 0x001E, "ik": None, "append": None},
    {"parent": 5, "flags": 0x001E, "ik": None, "append": None},
    {"parent": 6, "flags": 0x001E, "ik": None, "append": None},
    {"parent": 0, "flags": 0x0026, "ik": {"target": 7, "loop": 40, "angle_limit": 2.0,
                                          "links": [(7, True, (-0.5, -0.5, -0.5), (0.5, 0.5, 0.5)),
                                                    (6, True, (-2.2, 0.0, 0.0), (0.0, 0.0, 0.0))]},
     "append": None},
    {"parent": 0, "flags": 0x001E, "ik": None, "append": None},
    {"parent": 0, "flags": 0x0206, "ik": None, "append": (9, 1.0)},
]

# 手抄自规格的形态：(类别, 类型, 偏移数)。类别 0=system 1=eyebrow 2=eye 3=mouth 4=other；
# 类型 0=group 1=vertex 2=bone 3=uv 9=flip 10=impulse。
MORPHS = [(2, 1, 1), (2, 0, 1), (1, 2, 1), (3, 3, 1), (4, 9, 1), (0, 10, 1)]

# 手抄自规格的刚体：骨下标、组、掩码、形状（0=sphere 1=box 2=capsule）、尺寸、位置、质量、阻尼、反弹、摩擦、模式。
RIGID_BODIES = [
    {"bone": 0, "group": 0, "mask": 65535, "shape": 0, "size": (0.5, 0.5, 0.5), "position": (0.0, 8.0, 0.0),
     "mass": 1.0, "move_damping": 0.5, "rotation_damping": 0.5, "restitution": 0.1, "friction": 0.5, "mode": 1},
    {"bone": 7, "group": 1, "mask": 65534, "shape": 2, "size": (0.2, 0.5, 0.2), "position": (1.0, 0.5, 0.0),
     "mass": 2.0, "move_damping": 0.2, "rotation_damping": 0.3, "restitution": 0.2, "friction": 0.6, "mode": 2},
    {"bone": 0, "group": 2, "mask": 65533, "shape": 1, "size": (2.0, 0.05, 2.0), "position": (0.0, 0.0, 0.0),
     "mass": 0.0, "move_damping": 0.9, "rotation_damping": 0.9, "restitution": 0.0, "friction": 0.9, "mode": 0},
]

# 手抄自规格的关节：类型（0=generic6dof_spring 5=hinge）、两个刚体、平移限位、旋转限位、两个弹簧。
JOINTS = [
    {"type": 5, "a": 0, "b": 1, "translation": ((-0.1, -0.1, -0.1), (0.1, 0.1, 0.1)),
     "rotation_limit": ((-0.5, -0.5, -0.5), (0.5, 0.5, 0.5)), "spring": ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0))},
    {"type": 0, "a": 1, "b": 2, "translation": ((-0.2, -0.2, -0.2), (0.2, 0.2, 0.2)),
     "rotation_limit": ((-0.3, -0.3, -0.3), (0.3, 0.3, 0.3)), "spring": ((10.0, 10.0, 10.0), (5.0, 5.0, 5.0))},
]

# 手抄自规格的软体。
SOFT_BODY = {"shape": 0, "material": 0, "group": 3, "mask": 65532, "flags": 0x07, "blink_distance": 0,
             "cluster_count": 0, "total_mass": 5.0, "collision_margin": 0.1, "aero_model": 0,
             "anchors": [(0, 0, True), (1, 3, False)], "pinned": [1, 2]}

BONE_KEYS = [
    {"frame": 0, "curves": [(20, 20, 107, 107)] * 4},
    {"frame": 10, "curves": [(8, 12, 96, 100), (30, 5, 118, 90), (40, 60, 60, 40), (64, 8, 95, 96)]},
]


def run_specs(spec_dir, out_dir):
    proc = operator_script_support.run(MMDM, "generate_fixtures",
                                       {"spec-dir": spec_dir, "output-dir": out_dir})
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")

def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def scratch(name):
    path = os.path.join(WORK, name)
    shutil.rmtree(path, ignore_errors=True)
    return path


def f32(*values):
    return tuple(struct.unpack("<f", struct.pack("<f", value))[0] for value in values)


class Cursor(object):
    """字节读针：这个模块只按 io 的段结构走，不 import 任何产品代码。"""

    def __init__(self, data):
        self.data = data
        self.at = 0

    def take(self, size):
        chunk = self.data[self.at:self.at + size]
        if len(chunk) != size:
            raise AssertionError("the file ends at %d, %d more bytes were needed" % (self.at, size))
        self.at += size
        return chunk

    def u8(self):
        return self.take(1)[0]

    def u16(self):
        return int.from_bytes(self.take(2), "little")

    def u32(self):
        return int.from_bytes(self.take(4), "little")

    def i32(self):
        return int.from_bytes(self.take(4), "little", signed=True)

    def f32(self):
        return struct.unpack("<f", self.take(4))[0]

    def floats(self, count):
        return struct.unpack("<%df" % count, self.take(4 * count))

    def index(self, size):
        if size == 1:
            value = self.u8()
            return -1 if value == 0xFF else value
        if size == 2:
            value = self.u16()
            return -1 if value == 0xFFFF else value
        return self.i32()

    def text(self, encoding):
        length = self.i32()
        raw = self.take(length)
        return raw.decode("utf-16-le", "replace") if encoding == 0 else raw.decode("utf-8", "replace")

    def fixed(self, size):
        raw = self.take(size).split(b"\x00")[0]
        return raw.decode("cp932", "replace")


def read_pmx(path):
    data = read_bytes(path)
    if data[:4] != b"PMX ":
        raise AssertionError("the magic number of %s is not PMX" % path)
    cursor = Cursor(data)
    cursor.at = 4
    version = cursor.f32()
    setting_count = cursor.u8()
    encoding = cursor.u8()
    additional_uv = cursor.u8()
    vertex_size = cursor.u8()
    texture_size = cursor.u8()
    material_size = cursor.u8()
    bone_size = cursor.u8()
    morph_size = cursor.u8()
    rigid_size = cursor.u8()
    for _ in range(8, setting_count):
        cursor.u8()
    header = [cursor.text(encoding) for _ in range(4)]

    vertex_count = cursor.i32()
    skin_types = set()
    for _ in range(vertex_count):
        cursor.floats(3)
        cursor.floats(3)
        cursor.floats(2)
        cursor.floats(additional_uv * 4)
        skin_type = cursor.u8()
        skin_types.add(skin_type)
        if skin_type == 0:
            cursor.index(bone_size)
        elif skin_type == 1:
            cursor.index(bone_size), cursor.index(bone_size), cursor.floats(1)
        elif skin_type == 2:
            [cursor.index(bone_size) for _ in range(4)]
            cursor.floats(4)
        elif skin_type == 3:
            cursor.index(bone_size), cursor.index(bone_size), cursor.floats(1)
            cursor.floats(3), cursor.floats(3), cursor.floats(3)
        elif skin_type == 4:
            [cursor.index(bone_size) for _ in range(4)]
            cursor.floats(4)
        else:
            raise AssertionError("unknown skinning type %d in %s" % (skin_type, path))
        cursor.floats(1)

    index_count = cursor.i32()
    indices = [cursor.index(vertex_size) for _ in range(index_count)]

    texture_count = cursor.i32()
    textures = [cursor.text(encoding) for _ in range(texture_count)]

    material_count = cursor.i32()
    materials = []
    for _ in range(material_count):
        name = cursor.text(encoding)
        name_en = cursor.text(encoding)
        diffuse = cursor.floats(4)
        cursor.floats(3), cursor.floats(1), cursor.floats(3)
        draw_flag = cursor.u8()
        cursor.floats(4), cursor.floats(1)
        diffuse_texture = cursor.index(texture_size)
        sphere_texture = cursor.index(texture_size)
        sphere_mode = cursor.u8()
        common_toon = cursor.u8()
        cursor.u8() if common_toon else cursor.index(texture_size)
        memo = cursor.text(encoding)
        materials.append({"name": name, "name_en": name_en, "diffuse": diffuse, "draw_flag": draw_flag,
                          "diffuse_texture_index": diffuse_texture, "sphere_texture_index": sphere_texture,
                          "sphere_mode": sphere_mode, "memo": memo, "index_count": cursor.i32()})

    bone_count = cursor.i32()
    bones = []
    for _ in range(bone_count):
        name = cursor.text(encoding)
        name_en = cursor.text(encoding)
        position = cursor.floats(3)
        parent = cursor.index(bone_size)
        layer = cursor.i32()
        flags = cursor.u16()
        tail = cursor.index(bone_size) if (flags & 0x0001) else cursor.floats(3)
        append = None
        if flags & (0x0100 | 0x0200):
            append = (cursor.index(bone_size), cursor.f32())
        fixed_axis = cursor.floats(3) if (flags & 0x0400) else None
        local_axis = (cursor.floats(3), cursor.floats(3)) if (flags & 0x0800) else None
        external = cursor.i32() if (flags & 0x2000) else None
        ik = None
        if flags & 0x0020:
            target = cursor.index(bone_size)
            loop = cursor.i32()
            angle_limit = cursor.f32()
            links = []
            for _ in range(cursor.i32()):
                link_bone = cursor.index(bone_size)
                limited = cursor.u8() != 0
                limits = (cursor.floats(3), cursor.floats(3)) if limited else (None, None)
                links.append((link_bone, limited, limits[0], limits[1]))
            ik = {"target": target, "loop": loop, "angle_limit": angle_limit, "links": links}
        bones.append({"name": name, "name_en": name_en, "position": position, "parent": parent, "layer": layer,
                      "flags": flags, "tail": tail, "append": append, "fixed_axis": fixed_axis,
                      "local_axis": local_axis, "external": external, "ik": ik})

    morph_count = cursor.i32()
    morphs = []
    for _ in range(morph_count):
        name = cursor.text(encoding)
        name_en = cursor.text(encoding)
        category = cursor.u8()
        morph_type = cursor.u8()
        offsets = []
        for _ in range(cursor.i32()):
            if morph_type == 0:
                offsets.append((cursor.index(morph_size), cursor.f32()))
            elif morph_type == 1:
                offsets.append((cursor.index(vertex_size), cursor.floats(3)))
            elif morph_type == 2:
                offsets.append((cursor.index(bone_size), cursor.floats(3), cursor.floats(4)))
            elif morph_type in (3, 4, 5, 6, 7):
                offsets.append((cursor.index(vertex_size), cursor.floats(4)))
            elif morph_type == 9:
                offsets.append((cursor.index(morph_size), cursor.f32()))
            elif morph_type == 10:
                offsets.append((cursor.index(rigid_size), cursor.u8() != 0, cursor.floats(3), cursor.floats(3)))
            else:
                raise AssertionError("unsupported morph type %d in %s" % (morph_type, path))
        morphs.append({"name": name, "name_en": name_en, "category": category, "type": morph_type,
                       "offsets": offsets})

    frame_count = cursor.i32()
    frames = []
    for _ in range(frame_count):
        name = cursor.text(encoding)
        name_en = cursor.text(encoding)
        special_flag = cursor.u8()
        elements = []
        for _ in range(cursor.i32()):
            target = cursor.u8()
            elements.append((target, cursor.index(bone_size if target == 0 else morph_size)))
        frames.append({"name": name, "name_en": name_en, "special_flag": special_flag, "elements": elements})

    rigid_count = cursor.i32()
    rigid_bodies = []
    modes = []
    for _ in range(rigid_count):
        name = cursor.text(encoding)
        name_en = cursor.text(encoding)
        bone = cursor.index(bone_size)
        group = cursor.u8()
        mask = cursor.u16()
        shape = cursor.u8()
        size = cursor.floats(3)
        position = cursor.floats(3)
        rotation = cursor.floats(3)
        mass = cursor.f32()
        move_damping = cursor.f32()
        rotation_damping = cursor.f32()
        restitution = cursor.f32()
        friction = cursor.f32()
        modes.append(cursor.at)
        mode = cursor.u8()
        rigid_bodies.append({"name": name, "name_en": name_en, "bone": bone, "group": group, "mask": mask,
                             "shape": shape, "size": size, "position": position, "rotation": rotation,
                             "mass": mass, "move_damping": move_damping, "rotation_damping": rotation_damping,
                             "restitution": restitution, "friction": friction, "mode": mode})

    joint_count = cursor.i32()
    joints = []
    types = []
    for _ in range(joint_count):
        name = cursor.text(encoding)
        name_en = cursor.text(encoding)
        types.append(cursor.at)
        joint_type = cursor.u8()
        a = cursor.index(rigid_size)
        b = cursor.index(rigid_size)
        position = cursor.floats(3)
        rotation = cursor.floats(3)
        translation_limit = (cursor.floats(3), cursor.floats(3))
        rotation_limit = (cursor.floats(3), cursor.floats(3))
        spring = (cursor.floats(3), cursor.floats(3))
        joints.append({"name": name, "name_en": name_en, "type": joint_type, "a": a, "b": b,
                       "position": position, "rotation": rotation, "translation_limit": translation_limit,
                       "rotation_limit": rotation_limit, "spring": spring})

    soft_bodies = []
    if version >= 2.1009 or abs(version - 2.1) < 1e-6:
        for _ in range(cursor.i32()):
            name = cursor.text(encoding)
            name_en = cursor.text(encoding)
            shape = cursor.u8()
            material = cursor.index(material_size)
            group = cursor.u8()
            mask = cursor.u16()
            flags = cursor.u8()
            blink_distance = cursor.i32()
            cluster_count = cursor.i32()
            total_mass = cursor.f32()
            collision_margin = cursor.f32()
            aero_model = cursor.i32()
            aero = cursor.floats(12)
            soft = cursor.floats(6)
            iteration = (cursor.i32(), cursor.i32(), cursor.i32(), cursor.i32())
            shape_params = cursor.floats(3)
            anchors = []
            for _ in range(cursor.i32()):
                anchors.append((cursor.index(rigid_size), cursor.index(vertex_size), cursor.u8() != 0))
            pinned = [cursor.index(vertex_size) for _ in range(cursor.i32())]
            soft_bodies.append({"name": name, "name_en": name_en, "shape": shape, "material": material,
                                "group": group, "mask": mask, "flags": flags, "blink_distance": blink_distance,
                                "cluster_count": cluster_count, "total_mass": total_mass,
                                "collision_margin": collision_margin, "aero_model": aero_model, "aero": aero,
                                "soft": soft, "iteration": iteration, "shape_params": shape_params,
                                "anchors": anchors, "pinned": pinned})

    if cursor.at != len(data):
        raise AssertionError("%s was not read to the last byte: %d of %d" % (path, cursor.at, len(data)))
    return {"version": version, "encoding": encoding, "header": header, "counts": {
        "vertices": vertex_count, "indices": index_count, "textures": texture_count,
        "materials": material_count, "bones": bone_count, "morphs": morph_count, "frames": frame_count,
        "rigid_bodies": rigid_count, "joints": joint_count, "soft_bodies": len(soft_bodies)},
        "indices": indices, "materials": materials, "bones": bones, "morphs": morphs, "frames": frames,
        "rigid_bodies": rigid_bodies, "joints": joints, "soft_bodies": soft_bodies, "skin_types": skin_types,
        "textures": textures, "offsets": {"rigid_body_mode": modes, "joint_type": types}}


def read_vmd(path):
    data = read_bytes(path)
    if data[:25] != b"Vocaloid Motion Data 0002":
        raise AssertionError("the signature of %s is not a VMD" % path)
    cursor = Cursor(data)
    cursor.at = 30
    model_name = cursor.fixed(20)

    bone_keys = []
    for _ in range(cursor.i32()):
        bone_name = cursor.fixed(15)
        frame = cursor.u32()
        position = cursor.floats(3)
        rotation = cursor.floats(4)
        block = cursor.take(64)
        curves = [(block[ch * 16 + 0], block[ch * 16 + 4], block[ch * 16 + 8], block[ch * 16 + 12])
                  for ch in range(4)]
        bone_keys.append({"bone_name": bone_name, "frame": frame, "position": position, "rotation": rotation,
                          "curves": curves, "interp": block})

    morph_keys = []
    for _ in range(cursor.i32()):
        morph_keys.append({"morph_name": cursor.fixed(15), "frame": cursor.u32(), "weight": cursor.f32()})

    camera_keys = []
    for _ in range(cursor.i32()):
        frame = cursor.u32()
        distance = cursor.f32()
        position = cursor.floats(3)
        rotation = cursor.floats(3)
        block = cursor.take(24)
        curves = [(block[ch * 4 + 0], block[ch * 4 + 2], block[ch * 4 + 1], block[ch * 4 + 3])
                  for ch in range(6)]
        camera_keys.append({"frame": frame, "distance": distance, "position": position, "rotation": rotation,
                            "curves": curves, "fov": cursor.i32(), "projection": cursor.u8()})

    light_keys = []
    for _ in range(cursor.i32()):
        light_keys.append({"frame": cursor.u32(), "color": cursor.floats(3), "position": cursor.floats(3)})

    self_shadow_keys = []
    for _ in range(cursor.i32()):
        self_shadow_keys.append({"frame": cursor.u32(), "mode": cursor.u8(), "distance": cursor.f32()})

    ik_keys = []
    for _ in range(cursor.i32()):
        frame = cursor.u32()
        visible = cursor.u8() != 0
        enables = []
        for _ in range(cursor.i32()):
            enables.append({"bone_name": cursor.fixed(20), "enabled": cursor.u8() != 0})
        ik_keys.append({"frame": frame, "visible": visible, "ik_enables": enables})

    if cursor.at != len(data):
        raise AssertionError("%s was not read to the last byte: %d of %d" % (path, cursor.at, len(data)))
    return {"model_name": model_name, "bone_keys": bone_keys, "morph_keys": morph_keys,
            "camera_keys": camera_keys, "light_keys": light_keys, "self_shadow_keys": self_shadow_keys,
            "ik_keys": ik_keys}


def spec_lines():
    with open(os.path.join(SPECS, SAMPLE + ".spec"), encoding="utf-8") as handle:
        return handle.read().splitlines()


def write_spec_into(scene, lines):
    specs = os.path.join(scene, "specs")
    os.makedirs(specs, exist_ok=True)
    with open(os.path.join(specs, SAMPLE + ".spec"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")
    return specs


def line_of(lines, needle):
    for number, line in enumerate(lines, start=1):
        if needle in line:
            return number
    return 0


class TheWholeSurfaceLandsOnDiskTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.out = scratch("first")
        cls.rc, cls.log = run_specs(SPECS, cls.out)

    def test_the_command_ends_green_and_names_each_file(self):
        self.assertEqual(0, self.rc, "the spec dir did not generate:\n%s" % self.log)
        for name in (SAMPLE + ".pmx", SAMPLE + ".vmd"):
            self.assertIn("[OK] " + name, self.log, "the reading does not name " + name + ":\n%s" % self.log)
            path = os.path.join(self.out, name)
            self.assertTrue(os.path.isfile(path), "the artifact is missing: " + name)
            self.assertGreater(os.path.getsize(path), 0, "the artifact is empty: " + name)

    def test_the_independent_reader_finds_every_section_count(self):
        model = read_pmx(os.path.join(self.out, SAMPLE + ".pmx"))
        self.assertEqual(COUNTS, model["counts"], "the pmx sections do not hold what the spec declares")
        self.assertEqual("all-sections", model["header"][1], "the model header is not the one the spec names")
        self.assertEqual([0, 1, 2, 0, 2, 3], model["indices"],
                         "the quad's two triangles are not the forward winding the spec declares")
        self.assertEqual({0}, model["skin_types"], "the quad is not a plain one-bone skin")

        motion = read_vmd(os.path.join(self.out, SAMPLE + ".vmd"))
        self.assertEqual(model["header"][0], motion["model_name"],
                         "the motion names another model than the model it belongs to")
        self.assertEqual(2, len(motion["bone_keys"]), "the motion does not hold the two bone keys")
        self.assertEqual(2, len(motion["morph_keys"]), "the motion does not hold the two morph keys")
        self.assertEqual(0, len(motion["camera_keys"]), "a model motion carries no camera key")
        self.assertEqual(1, len(motion["light_keys"]), "the motion does not hold the one light key")
        self.assertEqual(0, len(motion["self_shadow_keys"]), "the motion does not declare a self shadow key")
        self.assertEqual(2, len(motion["ik_keys"]), "the motion does not hold the two ik keys")


class TheCompositionSectionsCarryTheirFieldsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.out = scratch("fields")
        cls.rc, cls.log = run_specs(SPECS, cls.out)
        cls.model = read_pmx(os.path.join(cls.out, SAMPLE + ".pmx"))

    def test_the_bones_carry_their_ik_chains_and_their_append(self):
        self.assertEqual(0, self.rc, "the spec dir did not generate:\n%s" % self.log)
        bones = self.model["bones"]
        for index, (got, want) in enumerate(zip(bones, BONES)):
            where = "bone %d" % index
            self.assertEqual(want["parent"], got["parent"], where + ": the parent index is not the declared one")
            self.assertEqual(want["flags"], got["flags"], where + ": the flags are not the declared words")
            self.assertEqual(want["append"], got["append"], where + ": the append pair is not the declared one")
            if want["ik"] is None:
                self.assertIsNone(got["ik"], where + ": an ik chain appears on a bone that declares none")
                continue
            self.assertIsNotNone(got["ik"], where + ": the ik chain the spec declares is missing")
            self.assertEqual(want["ik"]["target"], got["ik"]["target"], where + ": the ik target is not the declared one")
            self.assertEqual(want["ik"]["loop"], got["ik"]["loop"], where + ": the ik loop count is not the declared one")
            self.assertEqual(f32(want["ik"]["angle_limit"]), f32(got["ik"]["angle_limit"]),
                             where + ": the ik angle limit is not the declared one")
            links = got["ik"]["links"]
            self.assertEqual(len(want["ik"]["links"]), len(links), where + ": the ik link count is not the declared one")
            for k, (link, want_link) in enumerate(zip(links, want["ik"]["links"])):
                self.assertEqual(want_link[0], link[0], where + ": ik link %d points at another bone" % k)
                self.assertEqual(want_link[1], link[1], where + ": ik link %d's angle limit flag" % k)
                if want_link[1]:
                    self.assertEqual(f32(*want_link[2]), f32(*link[2]), where + ": ik link %d's limit_min" % k)
                    self.assertEqual(f32(*want_link[3]), f32(*link[3]), where + ": ik link %d's limit_max" % k)

    def test_the_morphs_carry_one_offset_of_each_kind(self):
        morphs = self.model["morphs"]
        self.assertEqual(len(MORPHS), len(morphs), "the model does not hold the six morphs the spec declares")
        for index, (got, want) in enumerate(zip(morphs, MORPHS)):
            where = "morph %d" % index
            self.assertEqual(want[0], got["category"], where + ": the category is not the declared word")
            self.assertEqual(want[1], got["type"], where + ": the type is not the declared word")
            self.assertEqual(want[2], len(got["offsets"]), where + ": the offset list is not the declared length")
        self.assertEqual((0, f32(0.0, 0.5, 0.0)), self.model["morphs"][0]["offsets"][0],
                         "the vertex offset is not the declared one")
        self.assertEqual((0, f32(0.5)[0]), self.model["morphs"][1]["offsets"][0],
                         "the group offset is not the declared one")
        self.assertEqual((0, f32(0.0, 0.2, 0.0), f32(0.0, 0.0, 0.0, 1.0)), self.model["morphs"][2]["offsets"][0],
                         "the bone offset is not the declared one")
        self.assertEqual((1, f32(0.0, 0.0, 0.1, 0.0)), self.model["morphs"][3]["offsets"][0],
                         "the uv offset is not the declared one")
        self.assertEqual((0, f32(1.0)[0]), self.model["morphs"][4]["offsets"][0],
                         "the flip offset is not the declared one")
        self.assertEqual((0, True, f32(0.0, 5.0, 0.0), f32(0.0, 0.0, 0.0)), self.model["morphs"][5]["offsets"][0],
                         "the impulse offset is not the declared one")

    def test_the_display_frames_list_their_elements(self):
        frames = self.model["frames"]
        self.assertEqual(2, len(frames), "the model does not hold the two display frames")
        self.assertEqual(0, frames[0]["special_flag"], "the body frame is not an ordinary frame")
        self.assertEqual([(0, 0), (0, 5)], frames[0]["elements"],
                         "the body frame does not list the two bones the spec names")
        self.assertEqual(1, frames[1]["special_flag"], "the expression frame is not the special frame")
        self.assertEqual([(1, 0), (1, 2)], frames[1]["elements"],
                         "the expression frame does not list the two morphs the spec names")

    def test_the_rigid_bodies_carry_shape_group_mask_and_mode(self):
        bodies = self.model["rigid_bodies"]
        self.assertEqual(len(RIGID_BODIES), len(bodies), "the model does not hold the three rigid bodies")
        for index, (got, want) in enumerate(zip(bodies, RIGID_BODIES)):
            where = "rigid body %d" % index
            self.assertEqual(want["bone"], got["bone"], where + ": the bone index is not the declared one")
            self.assertEqual(want["group"], got["group"], where + ": the group is not the declared one")
            self.assertEqual(want["mask"], got["mask"], where + ": the mask is not the declared one")
            self.assertEqual(want["shape"], got["shape"], where + ": the shape is not the declared word")
            self.assertEqual(want["mode"], got["mode"], where + ": the mode is not the declared word")
            self.assertEqual(f32(*want["size"]), f32(*got["size"]), where + ": the size is not the declared one")
            self.assertEqual(f32(*want["position"]), f32(*got["position"]),
                             where + ": the position is not the declared one")
            for field in ("mass", "move_damping", "rotation_damping", "restitution", "friction"):
                self.assertEqual(f32(want[field]), f32(got[field]), where + ": " + field)

    def test_the_joints_carry_their_type_their_bodies_and_their_springs(self):
        joints = self.model["joints"]
        self.assertEqual(len(JOINTS), len(joints), "the model does not hold the two joints")
        for index, (got, want) in enumerate(zip(joints, JOINTS)):
            where = "joint %d" % index
            self.assertEqual(want["type"], got["type"], where + ": the type is not the declared word")
            self.assertEqual((want["a"], want["b"]), (got["a"], got["b"]),
                             where + ": the two rigid bodies are not the declared ones")
            self.assertEqual((f32(*want["translation"][0]), f32(*want["translation"][1])),
                             (f32(*got["translation_limit"][0]), f32(*got["translation_limit"][1])),
                             where + ": the translation limits are not the declared ones")
            self.assertEqual((f32(*want["rotation_limit"][0]), f32(*want["rotation_limit"][1])),
                             (f32(*got["rotation_limit"][0]), f32(*got["rotation_limit"][1])),
                             where + ": the rotation limits are not the declared ones")
            self.assertEqual((f32(*want["spring"][0]), f32(*want["spring"][1])),
                             (f32(*got["spring"][0]), f32(*got["spring"][1])),
                             where + ": the springs are not the declared ones")

    def test_the_soft_body_carries_its_parameters_its_anchors_and_its_pinned_vertices(self):
        bodies = self.model["soft_bodies"]
        self.assertEqual(1, len(bodies), "the model does not hold the one soft body")
        body = bodies[0]
        for field in ("shape", "material", "group", "mask", "flags", "blink_distance", "cluster_count",
                      "aero_model"):
            self.assertEqual(SOFT_BODY[field], body[field], "soft body: " + field)
        self.assertEqual(f32(SOFT_BODY["total_mass"]), f32(body["total_mass"]),
                         "soft body: the total mass is not the declared one")
        self.assertEqual(f32(SOFT_BODY["collision_margin"]), f32(body["collision_margin"]),
                         "soft body: the collision margin is not the declared one")
        self.assertEqual(f32(1.0, 0.0, 0.0, 0.0, 0.0, 0.0), f32(*body["aero"][:6]),
                         "soft body: the six aero parameters do not start with the declared vcf=1")
        self.assertEqual(f32(0.5, 0.5, 0.5, 0.5, 0.5, 0.5), f32(*body["aero"][6:]),
                         "soft body: the last six aero parameters are not the declared 0.5s")
        self.assertEqual(f32(0.5, 0.8, 0.8, 0.5, 0.5, 0.5), f32(*body["soft"]),
                         "soft body: the six cluster coefficients are not the declared ones")
        self.assertEqual((5, 5, 1, 0), body["iteration"], "soft body: the four iteration counts")
        self.assertEqual(f32(0.5, 0.5, 0.5), f32(*body["shape_params"]), "soft body: lst/ast/vst")
        self.assertEqual(SOFT_BODY["anchors"], body["anchors"], "soft body: the anchors are not the declared ones")
        self.assertEqual(SOFT_BODY["pinned"], body["pinned"],
                         "soft body: the pinned vertices are not the declared ones")


class TheMotionSectionsCarryTheirKeysTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.out = scratch("motion")
        cls.rc, cls.log = run_specs(SPECS, cls.out)
        cls.model = read_pmx(os.path.join(cls.out, SAMPLE + ".pmx"))
        cls.motion = read_vmd(os.path.join(cls.out, SAMPLE + ".vmd"))

    def test_the_bone_keys_carry_their_frame_and_four_curves(self):
        self.assertEqual(0, self.rc, "the spec dir did not generate:\n%s" % self.log)
        keys = self.motion["bone_keys"]
        self.assertEqual([want["frame"] for want in BONE_KEYS], [key["frame"] for key in keys],
                         "the bone keys are not in the declared order, or their frames are not the declared ones")
        self.assertEqual(self.model["bones"][0]["name"], keys[0]["bone_name"],
                         "the first bone key does not drive the first bone the spec names")
        self.assertEqual(self.model["bones"][8]["name"], keys[1]["bone_name"],
                         "the second bone key does not drive the ik bone the spec names")
        for index, (key, want) in enumerate(zip(keys, BONE_KEYS)):
            self.assertEqual(want["curves"], key["curves"],
                             "bone key %d: the four curves are not the declared ones (a reader that looks at "
                             "bytes 0/4/8/12 of each 16 byte channel block would see them transposed)" % index)
        self.assertNotEqual(keys[0]["curves"], keys[1]["curves"],
                            "both bone keys carry the same curve block: this sample cannot tell a transposed "
                            "writer from a correct one")
        self.assertEqual(f32(0.5, 7.0, 0.0), f32(*keys[1]["position"]),
                         "the second bone key's position is not the declared one")

    def test_the_morph_keys_the_ik_keys_and_the_light_key(self):
        morph_keys = self.motion["morph_keys"]
        self.assertEqual([0, 10], [key["frame"] for key in morph_keys],
                         "the morph keys are not in the declared order")
        self.assertEqual([f32(0.5), f32(1.0)], [f32(key["weight"]) for key in morph_keys],
                         "the morph key weights are not the declared ones")
        self.assertEqual(self.model["morphs"][0]["name"], morph_keys[0]["morph_name"],
                         "the morph key does not drive the morph the spec names")

        lights = self.motion["light_keys"]
        self.assertEqual(1, len(lights), "the motion does not hold the one light key")
        self.assertEqual(0, lights[0]["frame"], "the light key's frame is not the declared one")
        self.assertEqual(f32(0.6, 0.6, 0.6), f32(*lights[0]["color"]),
                         "the light key's colour is not the declared one")
        self.assertEqual(f32(-0.5, -1.0, -0.5), f32(*lights[0]["position"]),
                         "the light key's position is not the declared one")

        ik_keys = self.motion["ik_keys"]
        self.assertEqual([0, 10], [key["frame"] for key in ik_keys], "the ik keys are not in the declared order")
        self.assertEqual([True, False], [key["visible"] for key in ik_keys],
                         "the ik keys' visible flags are not the declared ones")
        arm_ik = self.model["bones"][4]["name"]
        leg_ik = self.model["bones"][8]["name"]
        self.assertEqual([(arm_ik, True), (leg_ik, True)],
                         [(entry["bone_name"], entry["enabled"]) for entry in ik_keys[0]["ik_enables"]],
                         "the first ik key's enable list is not the declared one")
        self.assertEqual([(arm_ik, False), (leg_ik, True)],
                         [(entry["bone_name"], entry["enabled"]) for entry in ik_keys[1]["ik_enables"]],
                         "the second ik key's enable list is not the declared one")


class TheDeclarationOrderIsTheWriteOrderTest(unittest.TestCase):

    def test_reversed_records_land_on_disk_in_the_order_they_are_declared(self):
        lines = spec_lines()
        joints = [line for line in lines if line.startswith("joint ")]
        self.assertEqual(2, len(joints), "the sample no longer declares two joints")
        reordered = list(lines)
        seats = [index for index, line in enumerate(reordered) if line.startswith("joint ")]
        for seat, line in zip(seats, reversed(joints)):
            reordered[seat] = line
        key_seats = [index for index, line in enumerate(reordered) if line.startswith("bone_key ")]
        self.assertEqual(2, len(key_seats), "the sample no longer declares two bone keys")
        for seat, line in zip(key_seats, reversed([reordered[index] for index in key_seats])):
            reordered[seat] = line

        scene = scratch("reordered")
        specs = write_spec_into(scene, reordered)
        out = os.path.join(scene, "out")
        rc, log = run_specs(specs, out)
        self.assertEqual(0, rc, "the reordered spec dir did not generate:\n%s" % log)

        model = read_pmx(os.path.join(out, SAMPLE + ".pmx"))
        self.assertEqual([JOINTS[1]["type"], JOINTS[0]["type"]], [joint["type"] for joint in model["joints"]],
                         "the joints on disk are not in the order the spec declares them (a sorter would keep "
                         "the first declaration first)")
        self.assertEqual([JOINTS[1]["a"], JOINTS[0]["a"]], [joint["a"] for joint in model["joints"]],
                         "the joint fields did not travel with their own lines")
        motion = read_vmd(os.path.join(out, SAMPLE + ".vmd"))
        self.assertEqual([10, 0], [key["frame"] for key in motion["bone_keys"]],
                         "the bone keys on disk are not in the order the spec declares them")


class AnUnknownEnumIsRejectedWithItsLineTest(unittest.TestCase):

    def _reject(self, old, new, expected):
        lines = spec_lines()
        seat = line_of(lines, old)
        self.assertNotEqual(0, seat, "the sample no longer declares " + old)
        lines[seat - 1] = lines[seat - 1].replace(old, new, 1)
        scene = scratch("reject-" + new.replace("=", "-"))
        specs = write_spec_into(scene, lines)
        out = os.path.join(scene, "out")
        rc, log = run_specs(specs, out)
        self.assertEqual(1, rc, "a spec with an unknown word came back green:\n%s" % log)
        self.assertIn("%s.spec:%d: %s" % (SAMPLE, seat, expected), log,
                      "the failure does not name the file, the line and what is wrong:\n%s" % log)
        self.assertFalse(os.path.isfile(os.path.join(out, SAMPLE + ".pmx")),
                         "a spec that failed to parse still left a model on disk")

    def test_an_unknown_shape_is_named_with_the_words_the_field_takes(self):
        self._reject("shape=sphere", "shape=pyramid",
                     "rigid_body: shape: no such word: \"pyramid\" (this field takes: sphere, box, capsule)")

    def test_an_unknown_mode_is_named_with_the_words_the_field_takes(self):
        self._reject("mode=static", "mode=sleeping",
                     "rigid_body: mode: no such word: \"sleeping\" (this field takes: static, dynamic, "
                     "dynamic_with_bone_position)")

    def test_an_unknown_joint_type_is_named_with_the_words_the_field_takes(self):
        self._reject("type=hinge", "type=gummy",
                     "joint: type: no such word: \"gummy\" (this field takes: generic6dof_spring, generic6dof, "
                     "point2point, cone_twist, slider, hinge)")

    def test_an_unknown_morph_category_is_named_with_the_words_the_field_takes(self):
        self._reject("category=eyebrow", "category=cheek",
                     "morph: category: no such word: \"cheek\" (this field takes: system, eyebrow, eye, mouth, "
                     "other)")

    def test_an_unknown_flag_is_named_with_the_words_the_field_takes(self):
        self._reject("flags=(rotatable, movable, ik)", "flags=(rotatable, movable, ik, wobble)",
                     "bone: flags: no such flag: \"wobble\"")

    def test_an_unknown_record_keyword_is_named_with_the_line(self):
        lines = spec_lines()
        seat = line_of(lines, "rigid_body name=")
        self.assertNotEqual(0, seat, "the sample no longer declares a rigid body")
        lines[seat - 1] = lines[seat - 1].replace("rigid_body ", "rigidbody ", 1)
        scene = scratch("reject-keyword")
        specs = write_spec_into(scene, lines)
        out = os.path.join(scene, "out")
        rc, log = run_specs(specs, out)
        self.assertEqual(1, rc, "an unknown record keyword came back green:\n%s" % log)
        self.assertIn("%s.spec:%d: unknown record \"rigidbody\"" % (SAMPLE, seat), log,
                      "the failure does not name the file, the line and the unknown keyword:\n%s" % log)


class TheByteTheReaderReadsTest(unittest.TestCase):
    """反证：字节读者读的正是关节类型的那一格 —— 改一个数，它读到的类型就跟着变。"""

    def test_flipping_the_joint_type_byte_changes_what_the_reader_reports(self):
        out = scratch("patch")
        rc, log = run_specs(SPECS, out)
        self.assertEqual(0, rc, "the spec dir did not generate:\n%s" % log)
        path = os.path.join(out, SAMPLE + ".pmx")
        data = bytearray(read_bytes(path))
        model = read_pmx(path)
        seats = model["offsets"]["joint_type"]
        self.assertEqual(len(JOINTS), len(seats), "the reader did not find the two joint type bytes")
        for seat, want in zip(seats, JOINTS):
            self.assertEqual(want["type"], data[seat],
                             "the reader's joint type and the byte at its own offset disagree")
        patched = bytearray(data)
        patched[seats[0]] = 3
        temporary = os.path.join(out, "patched.pmx")
        with open(temporary, "wb") as handle:
            handle.write(bytes(patched))
        again = read_pmx(temporary)
        self.assertEqual(3, again["joints"][0]["type"],
                         "the reader did not read the byte this test flipped (offset %d)" % seats[0])
        self.assertNotEqual(JOINTS[0]["type"], again["joints"][0]["type"],
                            "the joint type on disk is not distinguishable from the declared one: an expectation "
                            "of %d would stay green" % JOINTS[0]["type"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
