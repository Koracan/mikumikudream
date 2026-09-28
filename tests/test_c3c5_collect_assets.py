#!/usr/bin/env python3
"""下一轮真值采集用的样机的守门用例（票 C3 / C5 / 14 / 16 的资源准备）。

这些断言只看**字节**与 **CLI**，不看任何 C++ 库：

* 每一份新 PMX 都能被**独立的最小解析器**走到骨骼段结束、且带 >= 1 个形态 + 一个 表情 表示枠
  （plan §20：真实 MMD 9.32 的硬要求，模型不满足它会「读完模型信息就挂住」）；
* sdef-skin.pmx 的顶点 22 **真的是 SDEF**（类型字节 3 + 9 个 float 的 C/R0/R1），
  而同位置的顶点 21 是 BDEF2 —— 除蒙皮类型外一切相同，所以真值里两者的差就是 SDEF 补正；
* append-translate.pmx 的两根付与子**只开** 移動付与（0x0200）、**不开** 回転付与（0x0100），
  付与率 1.0 / 0.5，另有一根没有付与标记的对照骨；
* deform-after-physics.pmx 的两根父骨除 0x1000（物理後変形）**一个位都不差**；
* ik-toggle-on.vmd / ik-toggle-off.vmd **除 IK 段外逐字节相同**（否则「唯一差别是 IK 轨」不成立）；
* pendulum-tilt.pmx / pendulum-free.pmx 除关节数（1 / 0）外一致；
* 每份新样机都能被我们自己的读侧接受（mmdm inspect 返回 0）。

跑法：<python> tests/run_all.py（或 cmd /c tools\test.bat）。
"""
import importlib.util
import json
import os
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")

NEW_PMX = [
    "append-translate.pmx",
    "deform-after-physics.pmx",
    "sdef-skin.pmx",
    "pendulum-tilt.pmx",
    "pendulum-free.pmx",
]
NEW_VMD = [
    "append-translate.vmd",
    "ik-toggle-on.vmd",
    "ik-toggle-off.vmd",
    "deform-after-physics.vmd",
    "sdef-skin.vmd",
    "pendulum-tilt.vmd",
    "pendulum-free.vmd",
]


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


class PmxWalker:
    """只按头部声明的宽度走的**独立**最小 PMX 遍历器（与 test_02 里的那份同源、互不共享代码）。"""

    def __init__(self, data, path=""):
        assert data[:4] == b"PMX ", path
        self.d = data
        self.path = path
        self.o = 4
        (self.version,) = struct.unpack_from("<f", data, self.o)
        self.o += 4
        setting_count = data[self.o]
        self.o += 1
        globals_ = data[self.o:self.o + setting_count]
        self.o += setting_count
        assert setting_count == 8, path
        self.encoding = globals_[0]
        self.additional_uv = globals_[1]
        self.vertex_index_size = globals_[2]
        self.texture_index_size = globals_[3]
        self.material_index_size = globals_[4]
        self.bone_index_size = globals_[5]
        self.morph_index_size = globals_[6]
        self.rigidbody_index_size = globals_[7]

    def text(self):
        (length,) = struct.unpack_from("<i", self.d, self.o)
        self.o += 4
        raw = self.d[self.o:self.o + length]
        self.o += length
        return raw.decode("utf-16-le", "replace") if self.encoding == 0 else raw.decode("utf-8", "replace")

    def index(self, width):
        value = int.from_bytes(self.d[self.o:self.o + width], "little", signed=(width == 4))
        self.o += width
        if width == 1 and value == 0xFF:
            return -1
        if width == 2 and value == 0xFFFF:
            return -1
        return value

    def floats(self, count):
        values = struct.unpack_from("<%df" % count, self.d, self.o)
        self.o += 4 * count
        return values

    def walk_to_bones(self):
        for _ in range(4):
            self.text()
        (vertex_count,) = struct.unpack_from("<i", self.d, self.o)
        self.o += 4
        self.vertex_types = []
        for _ in range(vertex_count):
            self.o += 12 + 12 + 8 + 16 * self.additional_uv
            skin_type = self.d[self.o]
            self.o += 1
            self.vertex_types.append(skin_type)
            if skin_type == 0:
                self.o += self.bone_index_size
            elif skin_type == 1:
                self.o += 2 * self.bone_index_size + 4
            elif skin_type in (2, 4):
                self.o += 4 * self.bone_index_size + 16
            elif skin_type == 3:
                self.o += 2 * self.bone_index_size + 4 + 36
            else:
                raise AssertionError("unknown skinning type %d in %s" % (skin_type, self.path))
            self.o += 4
        (index_count,) = struct.unpack_from("<i", self.d, self.o)
        self.o += 4 + index_count * self.vertex_index_size
        (texture_count,) = struct.unpack_from("<i", self.d, self.o)
        self.o += 4
        for _ in range(texture_count):
            self.text()
        (material_count,) = struct.unpack_from("<i", self.d, self.o)
        self.o += 4
        for _ in range(material_count):
            self.text()
            self.text()
            self.o += 16 + 12 + 4 + 12 + 1 + 16 + 4 + 2 * self.texture_index_size + 1
            common_toon = self.d[self.o]
            self.o += 1
            self.o += 1 if common_toon else self.texture_index_size
            self.text()
            self.o += 4
        (bone_count,) = struct.unpack_from("<i", self.d, self.o)
        self.o += 4
        bones = []
        for i in range(bone_count):
            name = self.text()
            name_en = self.text()
            position = self.floats(3)
            parent = self.index(self.bone_index_size)
            (layer,) = struct.unpack_from("<i", self.d, self.o)
            self.o += 4
            (flags,) = struct.unpack_from("<H", self.d, self.o)
            self.o += 2
            tail_bone = None
            if flags & 0x0001:
                tail_bone = self.index(self.bone_index_size)
            else:
                self.o += 12
            append = None
            if flags & (0x0100 | 0x0200):
                append = (self.index(self.bone_index_size), self.floats(1)[0])
            if flags & 0x0400:
                self.o += 12
            if flags & 0x0800:
                self.o += 24
            if flags & 0x2000:
                self.o += 4
            if flags & 0x0020:
                self.index(self.bone_index_size)
                self.o += 4 + 4
                (links,) = struct.unpack_from("<i", self.d, self.o)
                self.o += 4
                for _ in range(links):
                    self.index(self.bone_index_size)
                    limited = self.d[self.o]
                    self.o += 1
                    if limited:
                        self.o += 24
            bones.append({"index": i, "name": name, "name_en": name_en, "position": position,
                          "parent": parent, "layer": layer, "flags": flags, "tail_bone": tail_bone,
                          "append": append})
        (morph_count,) = struct.unpack_from("<i", self.d, self.o)
        self.o += 4
        morphs = []
        for i in range(morph_count):
            name = self.text()
            name_en = self.text()
            category = self.d[self.o]
            morph_type = self.d[self.o + 1]
            self.o += 2
            (offset_count,) = struct.unpack_from("<i", self.d, self.o)
            self.o += 4
            morphs.append({"index": i, "name": name, "name_en": name_en, "category": category,
                           "type": morph_type, "offset_count": offset_count})
            for _ in range(offset_count):
                if morph_type == 0:
                    self.o += self.morph_index_size + 4
                elif morph_type == 1:
                    self.o += self.vertex_index_size + 12
                elif morph_type == 2:
                    self.o += self.bone_index_size + 12 + 16
                elif 3 <= morph_type <= 7:
                    self.o += self.vertex_index_size + 16
                elif morph_type == 9:
                    self.o += self.morph_index_size + 4
                elif morph_type == 10:
                    self.o += self.rigidbody_index_size + 1 + 24
                else:
                    raise AssertionError("unsupported morph type %d" % morph_type)
        (frame_count,) = struct.unpack_from("<i", self.d, self.o)
        self.o += 4
        frames = []
        for i in range(frame_count):
            name = self.text()
            name_en = self.text()
            special = self.d[self.o]
            self.o += 1
            (element_count,) = struct.unpack_from("<i", self.d, self.o)
            self.o += 4
            elements = []
            for _ in range(element_count):
                target = self.d[self.o]
                self.o += 1
                width = self.bone_index_size if target == 0 else self.morph_index_size
                elements.append((target, self.index(width)))
            frames.append({"index": i, "name": name, "name_en": name_en, "special": special,
                           "elements": elements})
        (rigid_count,) = struct.unpack_from("<i", self.d, self.o)
        self.o += 4
        rigid_bodies = []
        for i in range(rigid_count):
            name = self.text()
            name_en = self.text()
            bone = self.index(self.bone_index_size)
            group = self.d[self.o]
            self.o += 1
            (mask,) = struct.unpack_from("<H", self.d, self.o)
            self.o += 2
            shape = self.d[self.o]
            self.o += 1
            size = self.floats(3)
            position = self.floats(3)
            rotation = self.floats(3)
            mass, move_damping, rotation_damping, restitution, friction = self.floats(5)
            mode = self.d[self.o]
            self.o += 1
            rigid_bodies.append({"index": i, "name": name, "name_en": name_en, "bone": bone,
                                 "group": group, "mask": mask, "shape": shape, "size": size,
                                 "position": position, "rotation": rotation, "mass": mass,
                                 "move_damping": move_damping, "rotation_damping": rotation_damping,
                                 "restitution": restitution, "friction": friction, "mode": mode})
        (joint_count,) = struct.unpack_from("<i", self.d, self.o)
        self.o += 4
        joints = []
        for i in range(joint_count):
            name = self.text()
            name_en = self.text()
            joint_type = self.d[self.o]
            self.o += 1
            body_a = self.index(self.rigidbody_index_size)
            body_b = self.index(self.rigidbody_index_size)
            position = self.floats(3)
            rotation = self.floats(3)
            linear_lower = self.floats(3)
            linear_upper = self.floats(3)
            angular_lower = self.floats(3)
            angular_upper = self.floats(3)
            spring_translation = self.floats(3)
            spring_rotation = self.floats(3)
            joints.append({"index": i, "name": name, "type": joint_type, "rigidbody_a": body_a,
                           "rigidbody_b": body_b, "position": position, "rotation": rotation,
                           "linear_lower": linear_lower, "linear_upper": linear_upper,
                           "angular_lower": angular_lower, "angular_upper": angular_upper,
                           "spring_translation": spring_translation,
                           "spring_rotation": spring_rotation})
        self.bones = bones
        self.morphs = morphs
        self.frames = frames
        self.rigid_bodies = rigid_bodies
        self.joints = joints
        return self


def vertex_records(path):
    """顶点段的**逐顶点**记录（只按声明宽度走；SDEF 会多读出 C/R0/R1）。"""
    data = read_bytes(path)
    walker = PmxWalker(data, path)
    for _ in range(4):
        walker.text()
    (count,) = struct.unpack_from("<i", data, walker.o)
    walker.o += 4
    records = []
    for i in range(count):
        position = walker.floats(3)
        walker.o += 12 + 8 + 16 * walker.additional_uv
        skin_type = data[walker.o]
        walker.o += 1
        record = {"index": i, "type": skin_type, "position": position}
        if skin_type == 0:
            record["bones"] = [walker.index(walker.bone_index_size)]
        elif skin_type == 1:
            record["bones"] = [walker.index(walker.bone_index_size), walker.index(walker.bone_index_size)]
            weight0 = walker.floats(1)[0]
            record["weights"] = [weight0, 1.0 - weight0]
        elif skin_type in (2, 4):
            record["bones"] = [walker.index(walker.bone_index_size) for _ in range(4)]
            record["weights"] = list(walker.floats(4))
        elif skin_type == 3:
            record["bones"] = [walker.index(walker.bone_index_size), walker.index(walker.bone_index_size)]
            weight0 = walker.floats(1)[0]
            record["weights"] = [weight0, 1.0 - weight0]
            record["sdef"] = {"c": walker.floats(3), "r0": walker.floats(3), "r1": walker.floats(3)}
        else:
            raise AssertionError("unknown skinning type %d" % skin_type)
        walker.floats(1)  # edge scale
        records.append(record)
    return records


def vmd_ik_section(path):
    """VMD 的 IK 段（注意 count 是**分段交错**的）与其在文件里的起始偏移。"""
    data = read_bytes(path)
    offset = 30 + 20
    (bone_count,) = struct.unpack_from("<i", data, offset)
    offset += 4 + bone_count * 111
    for stride in (34, 61, 28):
        (count,) = struct.unpack_from("<i", data, offset)
        offset += 4 + count * stride
    (self_shadow,) = struct.unpack_from("<i", data, offset)
    assert self_shadow == 0, (path, self_shadow)
    offset += 4
    ik_start = offset
    (ik_count,) = struct.unpack_from("<i", data, offset)
    offset += 4
    frames = []
    for _ in range(ik_count):
        (frame,) = struct.unpack_from("<I", data, offset)
        offset += 4
        visible = data[offset]
        offset += 1
        (entry_count,) = struct.unpack_from("<i", data, offset)
        offset += 4
        entries = []
        for _ in range(entry_count):
            name = data[offset:offset + 20].split(b"\x00")[0].decode("cp932", "replace")
            offset += 20
            entries.append((name, data[offset]))
            offset += 1
        frames.append({"frame": frame, "visible": visible, "enables": entries})
    assert offset == len(data), (path, offset, len(data))
    return ik_start, frames, data


class NewCollectAssetsTest(unittest.TestCase):
    def test_every_new_pmx_parses_to_eof_and_can_load_in_mmd_shape(self):
        """① 独立遍历器走到底；② >= 1 形态；③ 有 表情 表示枠且元素数 == 形态数（plan §20 硬要求）。"""
        for name in NEW_PMX:
            path = os.path.join(FIXTURES, name)
            self.assertTrue(os.path.isfile(path), name + " 不存在（需要 mmdm generate_fixtures）")
            walker = PmxWalker(read_bytes(path), name).walk_to_bones()
            # 骨骼段之后还能继续（说明前面没走偏），且形态/表示枠都合法
            self.assertGreaterEqual(len(walker.morphs), 1, name + " 必须带 >= 1 个形态（MMD 9.32 的硬要求）")
            names = [frame["name"] for frame in walker.frames]
            self.assertIn("表情", names, name + " 必须有 表情 表示枠")
            self.assertEqual(names[0], "Root", name + " 的第一个表示枠必须是 Root")
            exp = walker.frames[names.index("表情")]
            self.assertEqual(exp["special"], 1, name + " 的 表情 必须是特殊枠")
            self.assertEqual(len(exp["elements"]), len(walker.morphs),
                             name + " 的 表情 元素数必须 == 形态数")
            self.assertTrue(all(target == 1 for target, _ in exp["elements"]),
                            name + " 的 表情 只能引用形态")
            # 走完之后文件必须**恰好**被读完（等价于"解析到 EOF 精确"）
            self.assertEqual(walker.o, len(read_bytes(path)), name + " 没有走到文件末尾")

    def test_strict_parser_agrees_to_eof(self):
        """tools/pmx_strict_parser.py（另一份独立实现）也必须判每份新 PMX '解析到 EOF 精确'。"""
        spec = importlib.util.spec_from_file_location("mmdm_pmx_strict_parser",
                                                      os.path.join(ROOT, "tools", "pmx_strict_parser.py"))
        module = importlib.util.module_from_spec(spec)
        sys.modules["mmdm_pmx_strict_parser"] = module   # dataclass 需要能查到 __module__
        spec.loader.exec_module(module)
        for name in NEW_PMX:
            path = os.path.join(FIXTURES, name)
            report = module.analyze(name, read_bytes(path))
            self.assertTrue(report["ok"], name + " 严格解析器判 FAIL: %s" % report["errors"])
            self.assertEqual(report["end"], report["size"], name + " 没解析到 EOF")

    def test_sdef_vertex_is_really_sdef_and_has_a_bdef2_twin(self):
        names = [b["name"] for b in PmxWalker(read_bytes(os.path.join(FIXTURES, "sdef-skin.pmx")),
                                              "sdef-skin.pmx").walk_to_bones().bones]
        self.assertIn("肘", names)
        records = vertex_records(os.path.join(FIXTURES, "sdef-skin.pmx"))
        sdef = [r for r in records if r["type"] == 3]
        self.assertEqual(len(sdef), 1, "恰好一个 SDEF 顶点（其余 23 个是 BDEF1/2/4）")
        vertex22 = records[22]
        vertex21 = records[21]
        self.assertEqual(vertex22["type"], 3, "顶点 22 的类型字节必须是 3（SDEF）")
        self.assertEqual(vertex21["type"], 1, "顶点 21 的类型字节必须是 1（BDEF2，SDEF 的孪生对照）")
        self.assertEqual(vertex21["position"], vertex22["position"], "孪生顶点的静置位置必须逐位相同")
        self.assertEqual(vertex21["bones"], vertex22["bones"], "孪生顶点的骨必须相同")
        self.assertEqual(vertex21["weights"], vertex22["weights"], "孪生顶点的权重必须相同")
        self.assertEqual([round(v, 6) for v in vertex22["sdef"]["c"]], [0.5, 1.0, 0.0], "C = 肘 的静置原点")
        want = struct.unpack("<3f", struct.pack("<3f", 0.35, 1.0, 0.0))
        self.assertEqual(vertex22["sdef"]["r0"], want, "R0 = 顶点静置位置")
        self.assertEqual(vertex22["sdef"]["r1"], want, "R1 = 顶点静置位置")

    def test_append_translate_isolates_the_translation_append_bit(self):
        walker = PmxWalker(read_bytes(os.path.join(FIXTURES, "append-translate.pmx")),
                           "append-translate.pmx").walk_to_bones()
        by_name = {bone["name"]: bone for bone in walker.bones}
        for name, ratio in (("移動付与子1", 1.0), ("移動付与子2", 0.5)):
            bone = by_name[name]
            self.assertTrue(bone["flags"] & 0x0200, name + " 必须开 移動付与（0x0200）")
            self.assertFalse(bone["flags"] & 0x0100, name + " 不能开 回転付与（0x0100，隔离变量）")
            self.assertEqual(bone["append"][1], ratio, name + " 的付与率")
        self.assertEqual(by_name["移動付与子1"]["append"][0], by_name["付与親"]["index"])
        control = by_name["対照"]
        self.assertFalse(control["flags"] & 0x0300, "対照 骨不能有任何付与标记（内部负控）")
        self.assertIsNone(control["append"], "対照 骨的付与字段根本不该被写出")

    def test_deform_after_physics_bones_differ_only_by_that_bit(self):
        walker = PmxWalker(read_bytes(os.path.join(FIXTURES, "deform-after-physics.pmx")),
                           "deform-after-physics.pmx").walk_to_bones()
        by_name = {bone["name"]: bone for bone in walker.bones}
        flagged = by_name["物理親あり"]
        plain = by_name["物理親なし"]
        self.assertTrue(flagged["flags"] & 0x1000, "物理親あり 必须开 物理後変形（0x1000）")
        self.assertFalse(plain["flags"] & 0x1000, "物理親なし 不能开 物理後変形")
        self.assertEqual(flagged["flags"], plain["flags"] | 0x1000, "两根父骨的 flags 只许差 0x1000")
        modes = {body["name"]: body["mode"] for body in walker.rigid_bodies}
        self.assertEqual(modes["剛体あり"], 2, "被标记的骨必须由模式 2（物理演算+ボーン位置合わせ）驱动")
        self.assertEqual(modes["剛体なし"], 2, "对照骨也必须由模式 2 驱动")
        self.assertEqual(walker.rigid_bodies[1]["group"], 1)
        self.assertEqual(walker.rigid_bodies[2]["group"], 2)
        self.assertEqual(walker.rigid_bodies[1]["mask"], 0x0001)
        self.assertEqual(walker.rigid_bodies[2]["mask"], 0x0002)
        # 下游骨：一根是标记骨的孩子，一根是对照骨的孩子
        self.assertEqual(by_name["下游あり"]["parent"], flagged["index"])
        self.assertEqual(by_name["下游なし"]["parent"], plain["index"])

    def test_ik_toggle_pair_differs_only_in_the_ik_section(self):
        start_on, frames_on, bytes_on = vmd_ik_section(os.path.join(FIXTURES, "ik-toggle-on.vmd"))
        start_off, frames_off, bytes_off = vmd_ik_section(os.path.join(FIXTURES, "ik-toggle-off.vmd"))
        self.assertEqual(start_on, start_off, "两份的 IK 段必须落在同一个偏移")
        self.assertEqual(len(bytes_on), len(bytes_off), "两份必须等长")
        self.assertEqual(bytes_on[:start_on], bytes_off[:start_on],
                         "IK 段之前的字节必须逐字节相同（骨键/形态/相机/光照/自阴影）")
        self.assertNotEqual(bytes_on[start_on:], bytes_off[start_on:], "IK 段必须真的不同")
        for frame in frames_on:
            self.assertEqual([entry[1] for entry in frame["enables"]], [1] * len(frame["enables"]),
                             "ik-toggle-on 必须全程 enabled=1")
        for frame in frames_off:
            self.assertEqual([entry[1] for entry in frame["enables"]], [0] * len(frame["enables"]),
                             "ik-toggle-off 必须全程 enabled=0")
        self.assertEqual([frame["frame"] for frame in frames_on],
                         [frame["frame"] for frame in frames_off])
        self.assertEqual([entry[0] for entry in frames_on[0]["enables"]],
                         [entry[0] for entry in frames_off[0]["enables"]])
        self.assertTrue(frames_on and frames_on[0]["enables"][0][0],
                        "IK 骨名必须是非空的 PMX 原名（否则 IK 完全不会被应用）")

    def test_pendulum_pair_differs_only_by_the_joint(self):
        tilt = PmxWalker(read_bytes(os.path.join(FIXTURES, "pendulum-tilt.pmx")), "pendulum-tilt.pmx")
        free = PmxWalker(read_bytes(os.path.join(FIXTURES, "pendulum-free.pmx")), "pendulum-free.pmx")
        tilt.walk_to_bones()
        free.walk_to_bones()
        self.assertEqual([b["name"] for b in tilt.bones], [b["name"] for b in free.bones])
        self.assertEqual([(b["name"], b["flags"], b["parent"]) for b in tilt.bones],
                         [(b["name"], b["flags"], b["parent"]) for b in free.bones])
        self.assertEqual(len(tilt.rigid_bodies), len(free.rigid_bodies))
        for a, b in zip(tilt.rigid_bodies, free.rigid_bodies):
            self.assertEqual((a["name"], a["bone"], a["mode"], a["mass"], a["position"]),
                             (b["name"], b["bone"], b["mode"], b["mass"], b["position"]))
        self.assertEqual(len(tilt.joints), 1, "pendulum-tilt 必须有那个 P2P 关节")
        self.assertEqual(tilt.joints[0]["type"], 2, "P2P = 关节类型字节 2")
        self.assertEqual((tilt.joints[0]["rigidbody_a"], tilt.joints[0]["rigidbody_b"]), (0, 1))
        self.assertEqual(len(free.joints), 0, "pendulum-free 必须没有关节（唯一差别）")
        # 摆臂水平：棒 的静置原点相对 支点 正好是 +X 方向（离重力 90°），刚体胶囊同向
        rod = next(b for b in tilt.bones if b["name"] == "棒")
        pivot = next(b for b in tilt.bones if b["name"] == "支点")
        self.assertAlmostEqual(rod["position"][1], pivot["position"][1], places=6)
        self.assertGreater(rod["position"][0] - pivot["position"][0], 0.4)
        # 动作只给帧 0 的单位键（支点静置）
        for name in ("pendulum-tilt.vmd", "pendulum-free.vmd"):
            start, frames, _data = vmd_ik_section(os.path.join(FIXTURES, name))
            self.assertEqual(frames, [], name + " 不应带 IK 轨（真实 MMD 产出的 tok.vmd 也是 0 帧）")

    def test_manifest_lists_every_new_file_with_its_purpose(self):
        manifest = json.loads(read_bytes(os.path.join(FIXTURES, "manifest.json")).decode("utf-8"))
        listed = {entry["path"].split("assets/fixtures/", 1)[1] for entry in manifest["fixtures"]}
        for name in NEW_PMX + NEW_VMD:
            self.assertIn(name, listed, name + " 不在 manifest 里")
        by_path = {entry["path"].split("assets/fixtures/", 1)[1]: entry for entry in manifest["fixtures"]}
        self.assertEqual(by_path["sdef-skin.pmx"]["serves"], "14")
        self.assertEqual(by_path["append-translate.pmx"]["serves"], "C3")
        self.assertEqual(by_path["deform-after-physics.pmx"]["serves"], "C5")
        self.assertEqual(by_path["ik-toggle-on.vmd"]["serves"], "16")
        for name in NEW_PMX + NEW_VMD:
            self.assertTrue(by_path[name]["purpose"], name + " 没有用途说明")
            self.assertTrue(by_path[name]["notes"], name + " 没有备注（采集的人要照着读）")

    def test_our_reader_accepts_every_new_file(self):
        if not os.path.isfile(MMDM):
            self.skipTest("mmdm.exe 不存在（需要先构建）")
        partners = {"append-translate.pmx": "append-translate.vmd",
                        "deform-after-physics.pmx": "deform-after-physics.vmd",
                        "sdef-skin.pmx": "sdef-skin.vmd",
                        "pendulum-tilt.pmx": "pendulum-tilt.vmd",
                       "pendulum-free.pmx": "pendulum-free.vmd"}
        for name in NEW_PMX:
            argv = [MMDM, "inspect", "--model", os.path.join(FIXTURES, name),
                    "--motion", os.path.join(FIXTURES, partners[name]), "--format", "json"]
            proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace")
            self.assertEqual(proc.returncode, 0, name + ": " + (proc.stdout or "") + (proc.stderr or ""))
        for name in ("ik-toggle-on.vmd", "ik-toggle-off.vmd"):
            proc = subprocess.run([MMDM, "inspect", "--model", os.path.join(FIXTURES, "single-leg-ik.pmx"),
                                   "--motion", os.path.join(FIXTURES, name), "--format", "json"],
                                  capture_output=True, text=True, encoding="utf-8", errors="replace")
            self.assertEqual(proc.returncode, 0, name + ": " + (proc.stdout or "") + (proc.stderr or ""))


if __name__ == "__main__":
    unittest.main(verbosity=2)
