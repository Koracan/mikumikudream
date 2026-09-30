#!/usr/bin/env python3
"""票 39 的守门用例：样机 assets/fixtures/append-keys.{pmx,vmd} 必须**真的**承载
「付与子带非单位动画键」这个形状（旋转支 + 平移支）。

**为什么需要这条用例**（票 19 的 §R3 与它的穷尽扫描）：13 份旧样机里只有 2 份有付与子，
而**那两处的付与子都是 0 条键** ⇒ 「付与子的期望值**非单位**」这条用例在 tracked 样机里
一直没有载体，只能靠测试临时自造 VMD（临时文件：评审看不见、没有 sha 记账）。
本份样机就是那个载体，这条用例是它的**判据**。

判据（全部由**独立解析器**直接从字节读：不调用 C++ 侧、不读 manifest）：
  1. 模型里有付与子，且**付与率非 0**（率 0 = 付与根本不传播，形状就是空的）；
  2. **旋转支**：只开 回転付与（0x0100）的付与子，自己的键里有一条**非单位旋转**；
  3. **平移支**：只开 移動付与（0x0200）的付与子，自己的键里有一条**非单位平移**；
  4. 付与親自己的键也非单位，而且**父骨与子骨的键不同**（同一帧、值不同 —— 不是同一份键的复制）；
  5. **IK 骨 0 根**（本份故意不牵票 37 的 IK 拒绝路径）。

★ 期望值从**规范**来，不从生成器的输出反推：VMD 的旋转就是一个单位四元数，把角度按
  q = (sin(θ/2)·轴, cos(θ/2))
算出来；付与标记与付与率是 PMX 结构里的字段。★

反证（**全部在内存副本上做，不动仓库字节**；每条都必须红，而且红的时候点名它在判什么）：
  A. 把子骨的键改成**单位** ⇒ 判据必须红；
  B. 把**付与率**改成 0 ⇒ 判据必须红；
  C. 把**父骨的键原样抄给子骨** ⇒ 「父骨与子骨的键不同」必须红
     （这条防的是「判据只比了个数」：键数一样、值一样，形状已经不成立了）。

跑法：<python> tests/run_all.py（或 cmd /c tools\test.bat）
"""
import json
import math
import os
import struct
import subprocess
import unittest
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402 —— 唯一的 sha256 实现（只算字节；见 ADR-0016）

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")

MODEL = os.path.join(FIXTURES, "append-keys.pmx")
MOTION = os.path.join(FIXTURES, "append-keys.vmd")
MANIFEST = os.path.join(FIXTURES, "manifest.json")

# ---------------------------------------------------------------- 这份样机**声明**的形状
#
# 值来自票面与生成器的规格（src/fixtures/fixture_specs.cpp 的 make_append_keys），
# 以及 assets/fixtures/README.md / manifest 里那份 purpose —— 那是**评审看得见**的那一份。
PARENT_NAME = "付与親"
ROT_CHILD = "回転付与子"
MOVE_CHILD = "移動付与子"
CONTROL = "対照"
ROOT_NAME = "全ての親"
KEY_FRAME = 20            # 两个端点帧：0（单位）/ 20（非单位）
ROT_WEIGHT = 0.6          # 回転付与子 的付与率
MOVE_WEIGHT = 0.5         # 移動付与子 的付与率

TOL = 1e-6
IDENTITY_Q = (0.0, 0.0, 0.0, 1.0)

# PMX 的付与标记（src/io/pmx_file.h 的 pmx_bone_flag）
FLAG_IK = 0x0020
FLAG_APPEND_ROTATE = 0x0100
FLAG_APPEND_MOVE = 0x0200


def quaternion(axis, degrees):
    """单位四元数 q = (sin(θ/2)·轴, cos(θ/2))。**期望值的唯一来源**：VMD 的旋转字段就是这个定义。"""
    half = math.radians(degrees) / 2.0
    s = math.sin(half)
    return (s * axis[0], s * axis[1], s * axis[2], math.cos(half))


PARENT_ROT = quaternion((1.0, 0.0, 0.0), 30.0)   # 付与親：帧 20 转 30°x
CHILD_ROT = quaternion((0.0, 1.0, 0.0), 45.0)    # 回転付与子：帧 20 **自己**转 45°y（与父骨不同）
CHILD_MOVE = (0.0, 0.0, 0.25)                    # 移動付与子：帧 20 **自己**走到 (0,0,0.25)


# ---------------------------------------------------------------- 独立解析器（纯字节，不调 C++）
def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def sha256_of(data):
    return hashing.sha256_bytes(data)


def parse_pmx(data):
    """只按头部声明的宽度走的**独立**最小 PMX 遍历器（走到骨骼段为止，把付与/IK 字段读全）。

    与 tests/test_02_fixtures.py 里那份同源但**互不共享代码**（校验者独立于被校验者才算证据）。
    索引一律按**有符号**读：付与親不存在时写的是 -1。
    """
    assert data[:4] == b"PMX ", "不是 PMX 文件"
    setting_count = data[8]
    encoding = data[9]
    additional_uv = data[10]
    vertex_index_size = data[11]
    texture_index_size = data[12]
    bone_index_size = data[14]
    off = 9 + setting_count

    def text(at):
        length = int.from_bytes(data[at:at + 4], "little")
        raw = data[at + 4:at + 4 + length]
        at += 4 + length
        if encoding == 0:
            return raw.decode("utf-16-le", "replace"), at
        return raw.decode("utf-8", "replace"), at

    def signed(at, width):
        return int.from_bytes(data[at:at + width], "little", signed=True), at + width

    for _ in range(4):   # name / name_en / comment / comment_en
        _value, off = text(off)

    vertex_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    for _ in range(vertex_count):
        off += 12 + 12 + 8 + additional_uv * 16
        skin_type = data[off]
        off += 1
        if skin_type == 0:
            off += bone_index_size
        elif skin_type == 1:
            off += bone_index_size * 2 + 4
        elif skin_type in (2, 4):
            off += bone_index_size * 4 + 16
        elif skin_type == 3:
            off += bone_index_size * 2 + 4 + 36
        else:
            raise AssertionError("未知的蒙皮类型 %d" % skin_type)
        off += 4                                    # edge scale

    index_count = int.from_bytes(data[off:off + 4], "little")
    off += 4 + index_count * vertex_index_size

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
        off += texture_index_size * 2 + 1
        common_toon = data[off]
        off += 1
        off += 1 if common_toon else texture_index_size
        _value, off = text(off)
        off += 4

    bone_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    bones = []
    for index in range(bone_count):
        name, off = text(off)
        name_en, off = text(off)
        off += 12                                   # origin
        parent, off = signed(off, bone_index_size)
        off += 4                                    # deform layer + 物理後変形
        flags = int.from_bytes(data[off:off + 2], "little")
        off += 2
        off += bone_index_size if (flags & 0x0001) else 12
        append_parent = -1
        append_weight = 0.0
        append_weight_offset = None
        if flags & (FLAG_APPEND_ROTATE | FLAG_APPEND_MOVE):
            append_parent, off = signed(off, bone_index_size)
            append_weight_offset = off            # 反证 B 要在这个位置把率改成 0
            (append_weight,) = struct.unpack_from("<f", data, off)
            off += 4
        if flags & 0x0400:
            off += 12
        if flags & 0x0800:
            off += 24
        if flags & 0x2000:
            off += 4
        ik = None
        if flags & FLAG_IK:
            target, off = signed(off, bone_index_size)
            iterations, angle_limit, links = struct.unpack_from("<3i", data, off)
            off += 12
            off += links * (bone_index_size + 1 + 24)
            ik = {"target": target, "iterations": iterations, "angle_limit": angle_limit, "links": links}
        bones.append({"index": index, "name": name, "name_en": name_en, "parent": parent,
                      "flags": flags, "append_parent": append_parent,
                      "append_weight": append_weight, "append_weight_offset": append_weight_offset,
                      "append_rotate": bool(flags & FLAG_APPEND_ROTATE),
                      "append_move": bool(flags & FLAG_APPEND_MOVE),
                      "ik": ik})
    return {"bone_index_size": bone_index_size, "bones": bones}


def ik_bones(pmx):
    return [bone for bone in pmx["bones"] if bone["flags"] & FLAG_IK]


def parse_vmd(data):
    """VMD 的骨键段：定长 111 字节/键（名字 15 + 帧 4 + 平移 12 + 旋转 16 + 插值 64）。

    顺带把每一段的**键数**数出来（骨/形态/相机/光照/自阴影/IK），段的先后顺序就是文件里的顺序。
    """
    assert data[:25].startswith(b"Vocaloid Motion Data"), "不是 VMD 文件"
    off = 50
    bone_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    keys = []
    for _ in range(bone_count):
        name = data[off:off + 15].split(b"\x00")[0].decode("cp932")
        frame = int.from_bytes(data[off + 15:off + 19], "little")
        position = struct.unpack_from("<3f", data, off + 19)
        rotation = struct.unpack_from("<4f", data, off + 31)
        keys.append({"name": name, "frame": frame, "position": position, "rotation": rotation,
                     "offset": off})
        off += 111
    morph_count = int.from_bytes(data[off:off + 4], "little")
    off += 4 + morph_count * 23
    camera_count = int.from_bytes(data[off:off + 4], "little")
    off += 4 + camera_count * 61
    light_count = int.from_bytes(data[off:off + 4], "little")
    off += 4 + light_count * 28
    shadow_count = int.from_bytes(data[off:off + 4], "little")
    off += 4 + shadow_count * 9
    ik_count = int.from_bytes(data[off:off + 4], "little")
    return {"bone_keys": keys, "counts": {"bone": bone_count, "morph": morph_count,
                                          "camera": camera_count, "light": light_count,
                                          "shadow": shadow_count, "ik": ik_count}}


def keys_of(vmd, name):
    """{帧: (平移, 旋转)}。同名同帧出现两次 = 文件坏了，这里直接抛。"""
    out = {}
    for key in vmd["bone_keys"]:
        if key["name"] != name:
            continue
        assert key["frame"] not in out, "%s 在帧 %d 上有两条键" % (name, key["frame"])
        out[key["frame"]] = (tuple(key["position"]), tuple(key["rotation"]))
    return out


def is_identity_rotation(rotation):
    return all(abs(a - b) < TOL for a, b in zip(rotation, IDENTITY_Q))


def is_zero_translation(position):
    return all(abs(a) < TOL for a in position)


# ---------------------------------------------------------------- 判据（纯函数：反证直接喂副本进来）
def shape_problems(pmx, vmd):
    """「这份样机确实承载了那个形状」的**唯一判据**（纯函数，返回值 = 问题清单，空 = 合格）。

    输入是**解析结果**（不是文件名、不是 manifest 的声明）：反证用例直接喂一份被篡改的副本进来，
    所以这条判据**必须**能对那些篡改变红。
    """
    problems = []
    bones = pmx["bones"]

    # 5) IK 骨 0 根：本份故意不牵票 37 的 IK 拒绝路径。
    iks = ik_bones(pmx)
    if iks:
        problems.append("IK 骨有 %d 根（%s）—— 本份样机声明的是 0 根：它不该牵进票 37 的 IK 拒绝路径"
                        % (len(iks), ", ".join(b["name"] for b in iks)))

    children = [bone for bone in bones if bone["append_rotate"] or bone["append_move"]]
    if not children:
        problems.append("模型里一根付与子都没有（付与标记 0x0100/0x0200 全没开）—— 形状无从谈起")
        return problems

    for bone in children:
        if abs(bone["append_weight"]) < TOL:
            problems.append("付与子 %s 的付与率是 0 ⇒ 付与根本不传播（判据要求**非 0**）" % bone["name"])
        if bone["append_parent"] < 0:
            problems.append("付与子 %s 开了付与标记却没有付与親（append_parent = -1）" % bone["name"])
        elif bone["append_parent"] >= len(bones):
            problems.append("付与子 %s 的付与親下标 %d 越界（骨数 %d）"
                            % (bone["name"], bone["append_parent"], len(bones)))

    # 2) 旋转支：只开 回転付与 的付与子，自己的键里要有一条**非单位旋转**。
    rotate_children = [b for b in children if b["append_rotate"]]
    if not rotate_children:
        problems.append("没有开 回転付与（0x0100）的付与子 ⇒ **旋转支**不存在")
    rotate_ok = False
    for bone in rotate_children:
        own = keys_of(vmd, bone["name"])
        if not own:
            problems.append("旋转支的付与子 %s 在动作里**一条键都没有**（旧样机 append-chain 就是这个形状）"
                            % bone["name"])
            continue
        if any(not is_identity_rotation(rot) for _pos, rot in own.values()):
            rotate_ok = True
    if rotate_children and not rotate_ok:
        problems.append("旋转支的付与子（%s）自己**没有**任何非单位旋转键 ⇒ 这份样机给不出「期望值非单位」的输入"
                        % ", ".join(b["name"] for b in rotate_children))

    # 3) 平移支：开 移動付与 的付与子，自己的键里要有一条**非单位平移**。
    move_children = [b for b in children if b["append_move"]]
    if not move_children:
        problems.append("没有开 移動付与（0x0200）的付与子 ⇒ **平移支**不存在")
    move_ok = False
    for bone in move_children:
        own = keys_of(vmd, bone["name"])
        if not own:
            problems.append("平移支的付与子 %s 在动作里**一条键都没有**（append-translate 就是这个形状）"
                            % bone["name"])
            continue
        if any(not is_zero_translation(pos) for pos, _rot in own.values()):
            move_ok = True
    if move_children and not move_ok:
        problems.append("平移支的付与子（%s）自己**没有**任何非单位平移键 ⇒ 票 38 要的形状不存在"
                        % ", ".join(b["name"] for b in move_children))

    # 4) 付与親自己也要有非单位的键，而且**父骨与子骨的键不同**。
    for bone in children:
        if bone["append_parent"] < 0 or bone["append_parent"] >= len(bones):
            continue
        parent = bones[bone["append_parent"]]
        parent_keys = keys_of(vmd, parent["name"])
        own_keys = keys_of(vmd, bone["name"])
        if not parent_keys:
            problems.append("付与子 %s 的付与親 %s 在动作里没有键 ⇒ 付与没有来源"
                            % (bone["name"], parent["name"]))
            continue
        if all(is_identity_rotation(rot) for _pos, rot in parent_keys.values()) and \
           all(is_zero_translation(pos) for pos, _rot in parent_keys.values()):
            problems.append("付与親 %s 的键全是单位 ⇒ 「父骨转了/走了、子骨自己也动了」这个故事不成立"
                            % parent["name"])
        if own_keys == parent_keys:
            problems.append("付与子 %s 的键与付与親 %s **完全相同**（同帧、同值）⇒ "
                            "「父骨与子骨的键不同」不成立（这份样机退化成了父子共用一份键）"
                            % (bone["name"], parent["name"]))
    return problems


# ---------------------------------------------------------------- 篡改（只动内存里的副本）
def _patch(data, at, raw):
    mutated = bytearray(data)
    mutated[at:at + len(raw)] = raw
    return bytes(mutated)


def child_key_to_identity(vmd_bytes, child_name, frame=KEY_FRAME):
    """反证 A：把子骨在 frame 上的键改成**单位**（平移清零、旋转 = 单位四元数）。"""
    vmd = parse_vmd(vmd_bytes)
    for key in vmd["bone_keys"]:
        if key["name"] == child_name and key["frame"] == frame:
            raw = struct.pack("<3f", 0.0, 0.0, 0.0) + struct.pack("<4f", 0.0, 0.0, 0.0, 1.0)
            return _patch(vmd_bytes, key["offset"] + 19, raw)
    raise AssertionError("副本里找不到 %s@%d" % (child_name, frame))


def append_weight_to_zero(pmx_bytes, child_name):
    """反证 B：把付与子的**付与率**改成 0（其余字节一字不动）。"""
    pmx = parse_pmx(pmx_bytes)
    for bone in pmx["bones"]:
        if bone["name"] != child_name:
            continue
        assert bone["append_weight_offset"] is not None, "%s 没有付与率字段（反证无从下手）" % child_name
        return _patch(pmx_bytes, bone["append_weight_offset"], struct.pack("<f", 0.0))
    raise AssertionError("副本里找不到付与骨 %s" % child_name)


def parent_keys_copied_into_child(vmd_bytes, parent_name, child_name, frame=KEY_FRAME):
    """反证 C：把**父骨的键原样抄给子骨**（键数不变、帧不变，只有值变）。"""
    vmd = parse_vmd(vmd_bytes)
    source = None
    target = None
    for key in vmd["bone_keys"]:
        if key["frame"] != frame:
            continue
        if key["name"] == parent_name:
            source = key
        if key["name"] == child_name:
            target = key
    assert source is not None and target is not None, \
        "副本里找不到 %s/%s@%d" % (parent_name, child_name, frame)
    raw = struct.pack("<3f", *source["position"]) + struct.pack("<4f", *source["rotation"])
    return _patch(vmd_bytes, target["offset"] + 19, raw)


class AppendFixtureShapeTest(unittest.TestCase):
    """正控 = 仓库里那份；反证 = 内存副本上的三种篡改（必须红）。"""

    def setUp(self):
        self.pmx_bytes = read_bytes(MODEL)
        self.vmd_bytes = read_bytes(MOTION)
        self.pmx = parse_pmx(self.pmx_bytes)
        self.vmd = parse_vmd(self.vmd_bytes)

    # ------------------------------------------------------------ 正控
    def test_the_fixture_carries_the_shape(self):
        """★ 正控 ★：仓库里这份样机必须**不带任何问题**地承载票 39 的形状。"""
        problems = shape_problems(self.pmx, self.vmd)
        # 把量出来的东西打出来：判据红的时候，这段输出就是「期望 vs 实际」的那一半。
        print("[t39] 样机 %s" % MODEL)
        print("[t39] 动作 %s" % MOTION)
        for bone in self.pmx["bones"]:
            print("[t39]   骨 %-8s parent=%-2d append(rot=%s move=%s parent=%d ratio=%.6f) ik=%s"
                  % (bone["name"], bone["parent"], bone["append_rotate"], bone["append_move"],
                     bone["append_parent"], bone["append_weight"], bool(bone["ik"])))
        for key in self.vmd["bone_keys"]:
            print("[t39]   键 %-8s f=%-2d pos=(%s) rot=(%s)"
                  % (key["name"], key["frame"],
                     ", ".join("%.6f" % v for v in key["position"]),
                     ", ".join("%.6f" % v for v in key["rotation"])))
        print("[t39] IK 骨 %d 根；VMD 段计数 %s" % (len(ik_bones(self.pmx)), self.vmd["counts"]))
        self.assertEqual([], problems)

    def test_exact_values_match_the_declared_shape(self):
        """正控的**数值**那一半：帧 20 上的键就是票面写的那几个数（期望值由四元数定义算出）。"""
        bones = {bone["name"]: bone for bone in self.pmx["bones"]}
        self.assertEqual(sorted([ROOT_NAME, PARENT_NAME, ROT_CHILD, MOVE_CHILD, CONTROL]),
                         sorted(bones), "骨名/骨数不是这份样机声明的那 5 根")
        rotate_child = bones[ROT_CHILD]
        self.assertTrue(rotate_child["append_rotate"] and not rotate_child["append_move"],
                        "回転付与子 必须**只开** 回転付与（两支各自只留一个付与位）")
        self.assertAlmostEqual(ROT_WEIGHT, rotate_child["append_weight"], places=6)
        move_child = bones[MOVE_CHILD]
        self.assertTrue(move_child["append_move"] and not move_child["append_rotate"],
                        "移動付与子 必须**只开** 移動付与")
        self.assertAlmostEqual(MOVE_WEIGHT, move_child["append_weight"], places=6)
        self.assertFalse(bones[CONTROL]["append_rotate"] or bones[CONTROL]["append_move"],
                         "対照 骨是样机内部的负控，**不许**带付与标记")
        self.assertEqual(PARENT_NAME, self.pmx["bones"][rotate_child["append_parent"]]["name"])
        self.assertEqual(PARENT_NAME, self.pmx["bones"][move_child["append_parent"]]["name"])
        self.assertEqual(0, len(ik_bones(self.pmx)), "本份样机声明 IK 骨 0 根（不牵票 37）")

        parent_keys = keys_of(self.vmd, PARENT_NAME)
        child_keys = keys_of(self.vmd, ROT_CHILD)
        move_keys = keys_of(self.vmd, MOVE_CHILD)
        for label, table in (("付与親", parent_keys), ("回転付与子", child_keys), ("移動付与子", move_keys)):
            self.assertEqual([0, KEY_FRAME], sorted(table), "%s 的键应当只在帧 0 / %d 上" % (label, KEY_FRAME))
        self.assertTrue(is_identity_rotation(parent_keys[0][1]) and is_zero_translation(parent_keys[0][0]),
                        "帧 0 必须是单位键（形状的两端才读得出来）")
        for label, expected, got in (("付与親 帧 20 的旋转", PARENT_ROT, parent_keys[KEY_FRAME][1]),
                                     ("回転付与子 帧 20 的旋转", CHILD_ROT, child_keys[KEY_FRAME][1])):
            for index, (want, actual) in enumerate(zip(expected, got)):
                self.assertAlmostEqual(want, actual, places=6, msg="%s 的第 %d 个分量" % (label, index))
        self.assertAlmostEqual(0.5, parent_keys[KEY_FRAME][0][0], places=6,
                               msg="付与親 帧 20 的平移应当是 +0.5x（平移付与的来源）")
        for index, expected in enumerate(CHILD_MOVE):
            self.assertAlmostEqual(expected, move_keys[KEY_FRAME][0][index], places=6,
                                   msg="移動付与子 帧 20 的平移（平移支自己的键）")
        self.assertTrue(is_identity_rotation(move_keys[KEY_FRAME][1]),
                        "平移支的旋转全程单位 —— 位移只能来自平移付与（变量隔离）")
        # 内部负控：対照 与 回転付与子 逐键相同，唯一差别是模型里那个付与标记。
        self.assertEqual(child_keys, keys_of(self.vmd, CONTROL),
                         "対照 必须与 回転付与子 **逐键相同**（唯一差别是它没有付与标记）")
        # 模型动作里不许有相机键（通道纪律，plan §21.4）——本份也不牵票 37（0 个 IK 键）。
        self.assertEqual(0, self.vmd["counts"]["camera"])
        self.assertEqual(0, self.vmd["counts"]["light"])
        self.assertEqual(0, self.vmd["counts"]["ik"])

    def test_manifest_accounts_for_the_fixture(self):
        """manifest 的记账：sha 与**实际字节**互核、key_frames 就是那两个端点帧。"""
        manifest = json.loads(read_bytes(MANIFEST).decode("utf-8"))
        entries = {entry["path"].split("assets/fixtures/", 1)[1]: entry
                   for entry in manifest["fixtures"]}
        for name, data, kind in (("append-keys.pmx", self.pmx_bytes, "pmx"),
                                 ("append-keys.vmd", self.vmd_bytes, "vmd")):
            self.assertIn(name, entries, "manifest 里没有 " + name)
            entry = entries[name]
            self.assertEqual(kind, entry["kind"], name)
            # PMX 条目没有 pollution 字段（那段记账只对 VMD 条目写，见 fixtures_operator.cpp）。
            self.assertEqual("", entry.get("pollution", ""), name + " 是新样机，不许写 pollution")
            self.assertEqual(sha256_of(data), entry["sha256"], name + " 的 manifest sha256 与实际字节不一致")
            self.assertTrue(entry["purpose"], name + " 没有用途说明")
            self.assertTrue(entry["notes"], name + " 没有备注")
        vmd_entry = entries["append-keys.vmd"]
        self.assertEqual("model_motion", vmd_entry["vmd_kind"])
        self.assertEqual(["bone"], vmd_entry["tracks"], "本份只有骨键段（0 相机 / 0 光照 / 0 IK）")
        self.assertEqual(8, vmd_entry["counts"]["bone_keys"])
        # key_frames.bone 是**逐条骨键**的帧（按文件顺序），不是去重集合 —— 与独立解析器逐条比。
        self.assertEqual([key["frame"] for key in self.vmd["bone_keys"]],
                         vmd_entry["key_frames"]["bone"],
                         "manifest 记的骨键帧与字节里的逐条帧不一致")
        self.assertEqual([0, KEY_FRAME], sorted(set(vmd_entry["key_frames"]["bone"])),
                         "骨键只该落在帧 0 与 %d 上（这条样机的形状就是两个端点）" % KEY_FRAME)
        self.assertEqual([], vmd_entry["key_frames"]["camera"])
        self.assertEqual([], vmd_entry["key_frames"]["ik"])
        self.assertEqual(5, entries["append-keys.pmx"]["counts"]["bones"])

    def test_our_reader_reads_the_same_numbers(self):
        """第二条实现：CLI 的 inspect 必须与上面那份**独立解析器**读出同一组数（互相印证）。"""
        if not os.path.isfile(MMDM):
            self.fail("需要 mmdm.exe 才能验「我们的读侧也认这份样机」：%s 不存在；"
                      "先构建 cmd //c \"tools\\build.bat\"（带 Qt 时另设 MMDM_QT_ROOT）" % MMDM)
        proc = subprocess.run([MMDM, "inspect", "--model", MODEL, "--motion", MOTION, "--format", "json"],
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              cwd=ROOT, timeout=300)
        self.assertEqual(0, proc.returncode, "inspect 读不了这份样机：\n%s%s" % (proc.stdout, proc.stderr))
        document = json.loads(proc.stdout)
        model = document["models"][0]
        bones = {bone["name"]: bone for bone in model["bones"]}
        self.assertAlmostEqual(ROT_WEIGHT, bones[ROT_CHILD]["append"]["ratio"], places=6)
        self.assertTrue(bones[ROT_CHILD]["append"]["orientation"])
        self.assertFalse(bones[ROT_CHILD]["append"]["translation"])
        self.assertTrue(bones[MOVE_CHILD]["append"]["translation"])
        self.assertFalse(bones[MOVE_CHILD]["append"]["orientation"])
        self.assertEqual(PARENT_NAME, model["bones"][bones[ROT_CHILD]["append"]["parent"]]["name"])
        self.assertEqual(0, sum(1 for bone in model["bones"] if bone["ik"]["enabled"]))
        tracks = {track["bone_name"]: {key["frame"]: key for key in track["keyframes"]}
                  for track in model["motion"]["bone_tracks"]}
        for name, frame, want_pos, want_rot, where in (
                (PARENT_NAME, KEY_FRAME, (0.5, 0.0, 0.0), PARENT_ROT, "付与親@20"),
                (ROT_CHILD, KEY_FRAME, (0.0, 0.0, 0.0), CHILD_ROT, "回転付与子@20"),
                (MOVE_CHILD, KEY_FRAME, CHILD_MOVE, IDENTITY_Q, "移動付与子@20")):
            key = tracks[name][frame]
            for index, expected in enumerate(want_pos):
                self.assertAlmostEqual(expected, key["translation"][index], places=6,
                                       msg="%s 的平移第 %d 个分量" % (where, index))
            for index, expected in enumerate(want_rot):
                self.assertAlmostEqual(expected, key["rotation"][index], places=6,
                                       msg="%s 的旋转第 %d 个分量" % (where, index))
        # 同一份字节，两条实现（独立解析器 vs CLI）必须逐个数相同。
        independent = {key["name"]: key for key in self.vmd["bone_keys"] if key["frame"] == KEY_FRAME}
        for name in (PARENT_NAME, ROT_CHILD, MOVE_CHILD, CONTROL):
            key = tracks[name][KEY_FRAME]
            for index in range(3):
                self.assertAlmostEqual(independent[name]["position"][index], key["translation"][index],
                                       places=6, msg="%s 的平移（两条实现）" % name)
            for index in range(4):
                self.assertAlmostEqual(independent[name]["rotation"][index], key["rotation"][index],
                                       places=6, msg="%s 的旋转（两条实现）" % name)

    # ------------------------------------------------------------ 反证
    def test_red_when_the_child_key_becomes_identity(self):
        """★ 反证 A ★：把子骨的键改成**单位** ⇒ 判据必须红，且点名是哪根骨。"""
        self.assertEqual([], shape_problems(self.pmx, self.vmd),
                         "先决条件：原始样机必须干净（否则下面的红说明不了什么）")
        for child in (ROT_CHILD, MOVE_CHILD):
            mutated = child_key_to_identity(self.vmd_bytes, child)
            self.assertNotEqual(self.vmd_bytes, mutated,
                                "副本没被改动（%s）—— 这条反证什么都没测" % child)
            problems = shape_problems(self.pmx, parse_vmd(mutated))
            self.assertTrue(problems, "%s 的键改成单位后判据没红 —— 这条判据是空的" % child)
            joined = " ".join(problems)
            self.assertIn(child, joined, "红的时候必须点名是哪根骨：%s" % joined)
            print("[t39] 反证 A（%s 的键 -> 单位）红：%s" % (child, joined))

    def test_red_when_the_append_weight_becomes_zero(self):
        """★ 反证 B ★：把付与率改成 0 ⇒ 判据必须红（率 0 = 不传播，形状是空的）。"""
        self.assertEqual([], shape_problems(self.pmx, self.vmd), "先决条件：原始样机必须干净")
        for child in (ROT_CHILD, MOVE_CHILD):
            mutated = append_weight_to_zero(self.pmx_bytes, child)
            self.assertNotEqual(self.pmx_bytes, mutated, "副本没被改动（%s）" % child)
            patched = parse_pmx(mutated)
            weights = {bone["name"]: bone["append_weight"] for bone in patched["bones"]}
            self.assertEqual(0.0, weights[child], "副本里 %s 的付与率没被改到 0（反证是空的）" % child)
            problems = shape_problems(patched, self.vmd)
            self.assertTrue(problems, "%s 的付与率改成 0 后判据没红 —— 这条判据是空的" % child)
            joined = " ".join(problems)
            self.assertIn(child, joined, "红的时候必须点名是哪根骨：%s" % joined)
            self.assertIn("付与率", joined)
            print("[t39] 反证 B（%s 的付与率 -> 0）红：%s" % (child, joined))

    def test_red_when_the_child_key_is_copied_from_the_parent(self):
        """★ 反证 C ★：「父骨与子骨的键不同」这条必须**有牙**：值抄过去就必须红（键数不变）。"""
        self.assertEqual([], shape_problems(self.pmx, self.vmd), "先决条件：原始样机必须干净")
        mutated = parent_keys_copied_into_child(self.vmd_bytes, PARENT_NAME, ROT_CHILD)
        self.assertNotEqual(self.vmd_bytes, mutated, "副本没被改动 —— 这条反证什么都没测")
        patched = parse_vmd(mutated)
        self.assertEqual(keys_of(self.vmd, ROT_CHILD)[0], keys_of(patched, ROT_CHILD)[0],
                         "帧 0 不该被动到（只改帧 %d 那条）" % KEY_FRAME)
        self.assertEqual(len(keys_of(self.vmd, ROT_CHILD)), len(keys_of(patched, ROT_CHILD)),
                         "键数不该变 —— 这条反证要证明判据不是「只比个数」")
        problems = shape_problems(self.pmx, patched)
        self.assertTrue(problems, "子骨的键抄成父骨的后判据没红 —— 「父骨与子骨的键不同」是空的")
        joined = " ".join(problems)
        self.assertIn("与付与親", joined, joined)
        print("[t39] 反证 C（把父骨的键抄给子骨）红：%s" % joined)


if __name__ == "__main__":
    unittest.main(verbosity=2)
