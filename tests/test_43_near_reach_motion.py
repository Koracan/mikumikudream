#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 43 的守门用例：两份**自造**动作（`single-leg-ik-near-reach.vmd` / `miku-leg-ik-near-reach.vmd`）
必须**真的**把模型自带 IK 的目标从「容易够到」扫到「近可及」（d/L = 0.60 → 0.96）。

**为什么需要这条用例**（票 43 的 A/B 两条采集都建在这两份动作上）：
采到真值之后要判的量是「d/L 落在哪一带 ⇒ 我们的解算器步长够不够」。这条结论**只**在两份动作
真的把 d/L 扫过那一带的前提下成立 —— 而 d/L 由**动作的偏移量 + 模型的骨长**决定，两处都能在
不跑采集的前提下从**字节**里判。判据写在这里，采集的 README 只负责把同一组数写成人工步骤。

判据（全部由**独立解析器**直接从字节读：不调用 C++ 侧、不把 manifest 的声明当"证据"）：
  1. 两份都是**模型动作**，而且**只有骨键**：121 条（帧 0..120、每帧恰好一条、同一根骨），
     0 形态键 / 0 相机键 / 0 光照键 / 0 自阴影键 / **0 IK 键** —— 后两个"0"是刻意留的：
     非空相机段会让真实 MMD 读不到它后面的段（plan §21.4 实测），而写 IK 段等于把票 16 那个
     未决问题（MMD 理不理 IK 开关轨）混进来；
  2. 旋转全程单位四元数（我们扫的是目标**位置**，不是姿态）；
  3. 每一帧的目标（= IK 骨静置原点 + 该帧平移）都落在**同一个方向**上（u = 从 -Y 向 +Z 倾 30°）
     ⇒ 逐帧唯一变化的量就是距离 d = |链根 − 目标|；
  4. **A**：几何（链根 左足 / 膝 左ひざ / 足首 左足首 / 目标骨 左足ＩＫ 的静置原点）由
     `single-leg-ik.pmx` 的**字节**算出来 ⇒ 逐帧 d/L 必须等于排程
     d/L(f) = 0.60 + 0.005·min(f,60) + 0.001·max(f-60,0)（f = 0..120）；
  5. **B**：几何常量是**冻结值**（那份模型 `.dsh/tda/miku.pmx` 不入库，见 tests/ground_truth.py 的
     「必需但不可提交的资产」一节）⇒ 逐帧 d/L 必须等于**同一条排程**，而且
     offset_B(f) − offset_B(0) = (L_B / L_A) · (offset_A(f) − offset_A(0))（两份扫的是同一个 d/L）。
     那份模型在本机时（tests/ground_truth.py 解析得到），再用独立解析器把四个静置原点复读一遍
     与冻结值互核；不在本机就把「为什么没读 + 找过的所有候选 + 取回命令」打出来（**不是** skip：
     上面那些断言照跑，主判据不靠它）。
  6. manifest 的记账：两条都是 pollution=""、tracks=["bone"]、measures="none"、
     counts={bone_keys:121, morph_keys:0, camera_keys:0, ik_keys:0}、key_frames.bone 逐条
     等于字节里的帧、sha256 等于仓库里那份字节。

反证（**全部在内存副本上做，不动仓库字节**；每条都必须红，且点名它在判什么）：
  A. 把某一帧的偏移**放大到 d/L > 1**（目标出界）⇒ 排程判据必须红；
  B. 把某一帧的偏移**清零**（d/L = 0）⇒ 排程判据必须红；
  C. 把某一帧的旋转改成**非单位四元数** ⇒ 必须红；
  D. 给动作**补一条 IK 键**（尾部 ik 计数 + 一条记录）⇒ 「0 IK 键」必须红；
  E. 给动作**补一条相机键** ⇒ 「0 相机键」必须红（相机段正是会污染后续段的那一种）。

跑法：<python> tests/run_all.py（或 cmd /c tools\test.bat）
"""
import importlib.util
import json
import math
import os
import struct
import unittest
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402 —— 唯一的 sha256 实现（只算字节；见 ADR-0016）

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MANIFEST = os.path.join(FIXTURES, "manifest.json")

MODEL_A = os.path.join(FIXTURES, "single-leg-ik.pmx")
MOTION_A = os.path.join(FIXTURES, "single-leg-ik-near-reach.vmd")
MOTION_B = os.path.join(FIXTURES, "miku-leg-ik-near-reach.vmd")

# ---------------------------------------------------------------- 这份动作**声明**的形状
#
# ★ 排程的规格在生成器里（src/fixtures/fixture_specs.cpp 的 reach_d_over_l）与
#   assets/fixtures/README.md / manifest 的 purpose 里；这里按**独立实现**重算一遍 ——
#   判据的意义就是「第二个人按同一份规格算出来也一样」。★
LAST_FRAME = 120
COARSE_PER_FRAME = 0.005      # 帧 0..60：0.60 -> 0.90
FINE_PER_FRAME = 0.001        # 帧 61..120：0.90 -> 0.96
COARSE_END_FRAME = 60
START_RATIO = 0.60
END_RATIO = 0.96
TILT_DEGREES = 30.0           # 目标方向：模型空间里从 -Y 向 +Z 倾 30°

IK_BONE = "左足ＩＫ"

TOL_RATIO = 1e-5              # d/L 的容差（字节里是 float32 ⇒ 相对误差 ~1e-7）
TOL_DIR = 1e-6

# B 这一份的几何**冻结值**：.dsh/tda/miku.pmx（sha256 见下）的静置原点，读法：
#     mmdm inspect --model .dsh/tda/miku.pmx --format json
# 那份模型不入库（TDA Prohibitions #1：不得再分发未处理的原始模型）⇒ 本机没有它时这组常量
# 仍然钉着 B 那份动作的**字节**（它的作用就是"这份动作按 miku 的尺度放大"），只是没办法再
# 从模型复读一遍（见 test_b_geometry_constants_match_the_model_when_it_is_on_this_machine）。
MIKU_MODEL_SHA256 = "01ba8a3ce968fa14e9f9fa7958ca59264edf62bfc8d273e44166e44cdb685a47"
MIKU_GEOMETRY = {
    "左足": (0.896440029, 11.3646402, -0.337760061),
    "左ひざ": (0.972199976, 6.34978008, -0.0174900591),
    "左足首": (1.01300001, 0.795060158, 0.680529952),
    "左足ＩＫ": (1.01300001, 0.795060039, 0.680530012),
}
# 票 42 的 REPORT 从**世界矩阵**量到的是 5.025647822 / 5.598554333 / 10.624202155；
# 这里从**静置原点**算：差 2e-7（float32 的世界矩阵 vs 静置原点）—— 同一个量。
MIKU_L1_EXPECTED = 5.025647666
MIKU_L2_EXPECTED = 5.598554277
LEG_BONES = ("左足", "左ひざ", "左足首", "左足ＩＫ")


# ---------------------------------------------------------------- 独立解析器（纯字节，不调 C++）
def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def sha256_of(data):
    return hashing.sha256_bytes(data)


def parse_pmx_bones(data, wanted):
    """**独立**最小 PMX 遍历器：按头部声明的宽度走到骨骼段，返回 {骨名: (原点三个 float)}。

    只返回 wanted 里的那几根（其余骨名照样解出来只为诊断：骨数、缺谁）。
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

    for _ in range(4):                      # name / name_en / comment / comment_en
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
        off += 4                            # edge scale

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
    found = {}
    names = []
    for _index in range(bone_count):
        name, off = text(off)
        _name_en, off = text(off)
        origin = struct.unpack_from("<3f", data, off)
        off += 12
        _parent, off = signed(off, bone_index_size)
        off += 4                            # deform layer + 物理後変形
        flags = int.from_bytes(data[off:off + 2], "little")
        off += 2
        off += bone_index_size if (flags & 0x0001) else 12
        if flags & (0x0100 | 0x0200):
            _append_parent, off = signed(off, bone_index_size)
            off += 4
        if flags & 0x0400:
            off += 12
        if flags & 0x0800:
            off += 24
        if flags & 0x2000:
            off += 4
        if flags & 0x0020:                  # IK：目标 + loop(i32) + 単位角(f32) + links(i32)
            _target, off = signed(off, bone_index_size)
            _iterations, _angle_limit, links = struct.unpack_from("<3i", data, off)
            off += 12
            for _ in range(links):
                # ★ 每个 link 是**变长**的：索引 + 1 字节"有无角度限制"，**有**才跟 24 字节限位盒。
                #   （本仓的 IK links 全是"有" ⇒ 写死 27 字节在样机上碰巧对；miku 的
                #   左つま先ＩＫ 那条 link 是"无" ⇒ 写死会整段错位。这条是独立解析器的价值。）
                _link, off = signed(off, bone_index_size)
                has_limit = data[off]
                off += 1
                if has_limit:
                    off += 24
        names.append(name)
        if name in wanted:
            found[name] = (float(origin[0]), float(origin[1]), float(origin[2]))
    missing = [name for name in wanted if name not in found]
    assert not missing, "这份 PMX 里没有这些骨：%r（共 %d 根骨）" % (missing, len(names))
    return found


def parse_vmd(data):
    """**独立**最小 VMD 遍历器：骨键逐条读出来，各段的**计数**也数出来（顺序即文件里的顺序）。"""
    assert data[:25].startswith(b"Vocaloid Motion Data"), "不是 VMD 文件"
    model_name = data[30:50].split(b"\x00")[0].decode("cp932", "replace")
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
    camera_count_offset = off
    camera_count = int.from_bytes(data[off:off + 4], "little")
    off += 4 + camera_count * 61
    light_count = int.from_bytes(data[off:off + 4], "little")
    off += 4 + light_count * 28
    shadow_count = int.from_bytes(data[off:off + 4], "little")
    off += 4 + shadow_count * 9
    ik_count_offset = off
    ik_count = int.from_bytes(data[off:off + 4], "little")
    off += 4 + ik_count * 9
    return {
        "model_name": model_name,
        "bone_keys": keys,
        "counts": {"bone": bone_count, "morph": morph_count, "camera": camera_count,
                   "light": light_count, "shadow": shadow_count, "ik": ik_count},
        "camera_count_offset": camera_count_offset,
        "ik_count_offset": ik_count_offset,
        "consumed": off,
        "total": len(data),
    }


def distance3(a, b):
    return math.sqrt(sum((float(x) - float(y)) ** 2 for x, y in zip(a, b)))


def expected_ratio(frame):
    """排程的**独立实现**：d/L(f) = 0.60 + 0.005·min(f,60) + 0.001·max(f-60,0)。"""
    coarse = COARSE_PER_FRAME * min(frame, COARSE_END_FRAME)
    fine = FINE_PER_FRAME * max(frame - COARSE_END_FRAME, 0)
    return START_RATIO + coarse + fine


def expected_direction():
    tilt = math.radians(TILT_DEGREES)
    return (0.0, -math.cos(tilt), math.sin(tilt))


def leg_geometry(origins):
    """{骨名: 原点} -> (链根, 膝, 足首, 目标骨, L1, L2)（缺一根就 AssertionError）。"""
    hip, knee, ankle, ik = (origins[name] for name in LEG_BONES)
    return hip, knee, ankle, ik, distance3(hip, knee), distance3(knee, ankle)


# ---------------------------------------------------------------- 判据（纯函数：反证直接喂副本）
def motion_problems(vmd, hip, ik, l1, l2, ik_bone, last_frame=LAST_FRAME):
    """「这份动作确实把 d/L 扫过 0.60 → 0.96」的**唯一判据**（返回问题清单，空 = 合格）。

    输入是**解析结果 + 几何**（不是文件名、不是 manifest 的声明）：反证用例直接喂一份被篡改的
    解析结果进来，所以这条判据**必须**能对那些篡改变红。
    """
    problems = []
    counts = vmd["counts"]
    if counts["morph"] != 0:
        problems.append("形态段非空（%d 键）：本份只该有骨键" % counts["morph"])
    if counts["camera"] != 0:
        problems.append("相机段非空（%d 键）：模型动作里不许有相机帧 —— 真实 MMD 会读不到它后面的段"
                        % counts["camera"])
    if counts["light"] != 0:
        problems.append("光照段非空（%d 键）：本份不该带光照" % counts["light"])
    if counts["shadow"] != 0:
        problems.append("自阴影段非空（%d 键）：本份不该带自阴影" % counts["shadow"])
    if counts["ik"] != 0:
        problems.append("IK 段非空（%d 键）：本份要判的是**模型自带 IK** 的解算结果，写 IK 段等于把"
                        "「MMD 理不理 IK 开关轨」这个未决问题混进来" % counts["ik"])
    if vmd["consumed"] != vmd["total"]:
        problems.append("按段结构读到的字节 %d ≠ 文件长度 %d（段计数与字节不符）"
                        % (vmd["consumed"], vmd["total"]))

    keys = vmd["bone_keys"]
    frames = [key["frame"] for key in keys]
    if len(keys) != last_frame + 1:
        problems.append("骨键 %d 条 ≠ %d 条（帧 0..%d 每帧一条）"
                        % (len(keys), last_frame + 1, last_frame))
    if sorted(frames) != list(range(last_frame + 1)):
        problems.append("骨键的帧号不是 0..%d 各一次" % last_frame)
    wrong_name = sorted({key["name"] for key in keys if key["name"] != ik_bone})
    if wrong_name:
        problems.append("有骨键打在别的骨上：%r（本份只该动 %r）" % (wrong_name, ik_bone))

    length = l1 + l2
    if length <= 0.0:
        problems.append("骨长算出来是 0（几何没读到？L1=%.9f L2=%.9f）" % (l1, l2))
        return problems

    unit = expected_direction()
    by_frame = {}
    for key in keys:
        if key["frame"] in by_frame:
            problems.append("帧 %d 上有两条键" % key["frame"])
        by_frame[key["frame"]] = key

    deltas = set()
    previous = None
    for frame in range(last_frame + 1):
        key = by_frame.get(frame)
        if key is None:
            continue
        rotation = key["rotation"]
        if any(abs(a - b) > 1e-6 for a, b in zip(rotation, (0.0, 0.0, 0.0, 1.0))):
            problems.append("帧 %d 的旋转不是单位四元数（我们扫的是目标**位置**，不是姿态）：%r"
                            % (frame, rotation))
        target = tuple(ik[i] + float(key["position"][i]) for i in range(3))
        delta = tuple(target[i] - hip[i] for i in range(3))
        d = math.sqrt(sum(component * component for component in delta))
        ratio = d / length
        want = expected_ratio(frame)
        if abs(ratio - want) > TOL_RATIO:
            problems.append("帧 %d 的 d/L = %.6f ≠ 排程 %.6f（d=%.6f，L=%.6f）"
                            % (frame, ratio, want, d, length))
        if d > 1e-9:                        # 方向必须与 u 同向（d = 0 的退化情形由排程判据抓）
            cos_angle = sum(component * unit[i] for i, component in enumerate(delta)) / d
            if abs(cos_angle - 1.0) > TOL_DIR:
                problems.append("帧 %d 的目标方向不是 u（cos = %.9f）—— 两份/逐帧之间唯一该变的"
                                "是 d/L，方向必须一致" % (frame, cos_angle))
        if previous is not None and ratio + 1e-9 < previous:
            problems.append("帧 %d 的 d/L 比上一帧小（%.6f < %.6f）：排程是单调不减的"
                            % (frame, ratio, previous))
        previous = ratio
        deltas.add(round(ratio - want, 9))
    nonzero = sorted(step for step in deltas if abs(step) > 1e-7)
    if nonzero:
        problems.append("排程自洽性：逐帧 d/L 与规格的偏差出现了非零值 %r" % nonzero)
    return problems


# ---------------------------------------------------------------- 字节级篡改（只动内存副本）
def _replace(data, at, raw):
    mutated = bytearray(data)
    mutated[at:at + len(raw)] = raw
    return bytes(mutated)


def offset_scaled(data, target_frame, factor):
    """反证 A/B：把某一帧的平移乘一个系数（1.2 = 出界；0.0 = 归零）。"""
    vmd = parse_vmd(data)
    for key in vmd["bone_keys"]:
        if key["frame"] != target_frame:
            continue
        scaled = struct.pack("<3f", *[factor * value for value in key["position"]])
        return _replace(data, key["offset"] + 19, scaled)
    raise AssertionError("副本里没有帧 %d 的键" % target_frame)


def rotation_non_identity(data, target_frame):
    """反证 C：把某一帧的旋转改成非单位四元数（绕 X 30°）。"""
    vmd = parse_vmd(data)
    for key in vmd["bone_keys"]:
        if key["frame"] != target_frame:
            continue
        half = math.radians(30.0) / 2.0
        return _replace(data, key["offset"] + 31,
                        struct.pack("<4f", math.sin(half), 0.0, 0.0, math.cos(half)))
    raise AssertionError("副本里没有帧 %d 的键" % target_frame)


def add_ik_key(data, name):
    """反证 D：尾部 IK 计数 0 -> 1，并补一条记录（VMD 段顺序：... light / shadow / ik）。"""
    vmd = parse_vmd(data)
    assert vmd["counts"]["ik"] == 0, "先决条件：原件的 IK 段必须是空的"
    at = vmd["ik_count_offset"]
    mutated = _replace(data, at, struct.pack("<I", 1))
    record = struct.pack("<I", 0) + b"\x01" + struct.pack("<I", 1)
    record += name.encode("cp932").ljust(15, b"\x00") + b"\x00" * 5 + b"\x01"
    return mutated + record


def add_camera_key(data):
    """反证 E：在相机段（骨键/形态键之后）插入一条相机键，计数 0 -> 1。"""
    vmd = parse_vmd(data)
    assert vmd["counts"]["camera"] == 0, "先决条件：原件的相机段必须是空的"
    at = vmd["camera_count_offset"]
    camera_key = struct.pack("<I", 0) + struct.pack("<3f", 0.0, 0.0, 0.0)
    camera_key += struct.pack("<3f", 0.0, 0.0, 0.0) + struct.pack("<I", 30)
    camera_key += bytes(range(24))
    return _replace(data, at, struct.pack("<I", 1) + camera_key)


# ---------------------------------------------------------------- 真值现场（只有 miku 那一份要）
def load_ground_truth():
    """把 tests/ground_truth.py 当模块加载（纯 stdlib、不 import 项目里的任何东西）。"""
    path = os.path.join(HERE, "ground_truth.py")
    spec = importlib.util.spec_from_file_location("_t43_ground_truth", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class NearReachMotionTest(unittest.TestCase):
    """正控 = 仓库里那两份；反证 = 内存副本上的五种篡改（必须红）。"""

    def setUp(self):
        self.motion_a = read_bytes(MOTION_A)
        self.motion_b = read_bytes(MOTION_B)
        self.vmd_a = parse_vmd(self.motion_a)
        self.vmd_b = parse_vmd(self.motion_b)
        self.origins_a = parse_pmx_bones(read_bytes(MODEL_A), set(LEG_BONES))
        self.hip_a, _knee_a, _ankle_a, self.ik_a, self.l1_a, self.l2_a = \
            leg_geometry(self.origins_a)
        self.hip_b, _knee_b, _ankle_b, self.ik_b, self.l1_b, self.l2_b = \
            leg_geometry(MIKU_GEOMETRY)

    def _problems(self, data, side):
        if side == "a":
            return motion_problems(parse_vmd(data), self.hip_a, self.ik_a, self.l1_a, self.l2_a, IK_BONE)
        return motion_problems(parse_vmd(data), self.hip_b, self.ik_b, self.l1_b, self.l2_b, IK_BONE)

    # ------------------------------------------------------------ 正控
    def test_a_repo_asset_motion_sweeps_0_60_to_0_96(self):
        """★ 正控 A ★：仓库资产那一份 —— d/L 从 0.60 单调走到 0.96（帧 0..120 每帧一条键）。"""
        problems = self._problems(self.motion_a, "a")
        print("[t43] A 动作 %s" % MOTION_A)
        print("[t43] A 几何：L1=%.9f L2=%.9f L=%.9f 链根=%r 目标骨原点=%r"
              % (self.l1_a, self.l2_a, self.l1_a + self.l2_a, self.hip_a, self.ik_a))
        print("[t43] A 段计数 = %r" % (self.vmd_a["counts"],))
        for frame in (0, 30, 60, 90, 120):
            key = next(key for key in self.vmd_a["bone_keys"] if key["frame"] == frame)
            target = tuple(self.ik_a[i] + float(key["position"][i]) for i in range(3))
            d = distance3(self.hip_a, target)
            print("[t43]   f=%3d 目标=%r d=%.7f d/L=%.6f（排程 %.6f）"
                  % (frame, tuple(round(v, 6) for v in target), d, d / (self.l1_a + self.l2_a),
                     expected_ratio(frame)))
        self.assertEqual([], problems)

    def test_b_miku_motion_uses_the_same_schedule_scaled_to_miku(self):
        """★ 正控 B ★：miku 那一份 —— 同一条排程，但按那份模型的尺度放大。"""
        problems = self._problems(self.motion_b, "b")
        self.assertAlmostEqual(MIKU_L1_EXPECTED, self.l1_b, places=6, msg="冻结的 L1 漂了")
        self.assertAlmostEqual(MIKU_L2_EXPECTED, self.l2_b, places=6, msg="冻结的 L2 漂了")
        scale = (self.l1_b + self.l2_b) / (self.l1_a + self.l2_a)
        by_frame_a = {key["frame"]: key["position"] for key in self.vmd_a["bone_keys"]}
        by_frame_b = {key["frame"]: key["position"] for key in self.vmd_b["bone_keys"]}
        anchor_a = tuple(self.hip_a[i] - self.ik_a[i] for i in range(3))
        anchor_b = tuple(self.hip_b[i] - self.ik_b[i] for i in range(3))
        for frame in (0, 60, 120):
            for i in range(3):
                want = anchor_b[i] + scale * (float(by_frame_a[frame][i]) - anchor_a[i])
                self.assertAlmostEqual(want, float(by_frame_b[frame][i]), places=5,
                                       msg="帧 %d 的第 %d 个分量：两份不是同一条 d/L 排程"
                                           % (frame, i))
        for frame in (0, 60, 120):
            key = next(key for key in self.vmd_b["bone_keys"] if key["frame"] == frame)
            target = tuple(self.ik_b[i] + float(key["position"][i]) for i in range(3))
            d = distance3(self.hip_b, target)
            print("[t43] B f=%3d d=%.7f d/L=%.6f（排程 %.6f）"
                  % (frame, d, d / (self.l1_b + self.l2_b), expected_ratio(frame)))
        print("[t43] B 段计数 = %r；缩放 L_B/L_A = %.6f" % (self.vmd_b["counts"], scale))
        self.assertEqual([], problems)

    def test_b_geometry_constants_match_the_model_when_it_is_on_this_machine(self):
        """交叉核对：那份模型在本机时，用独立解析器把四个静置原点复读一遍（**不是** skip）。

        那份模型**不入库**（TDA Prohibitions #1），所以本机没有它是合法状态 —— 但那时这条
        **子检查**就没跑。这时必须把「为什么没跑 + 找过的所有候选 + 取回命令」打出来，
        因为「静默没跑」正是本仓最不想要的假绿。上面那些断言不依赖这条，照跑。
        """
        ground = load_ground_truth()
        path = ground.miku_path()
        if path is None:
            print("[t43][NOTE] 这份模型不在本机 ⇒ **没有**复读冻结的几何常量（主判据不受影响）。")
            print("[t43][NOTE] 找过的候选（按查找顺序）：")
            for label, candidate in ground.miku_candidates():
                print("[t43][NOTE]   %s -> %s%s"
                      % (label, candidate, "(存在)" if os.path.isfile(candidate) else "(不存在)"))
            print("[t43][NOTE] 取回命令：去 %s 下载，解压到 <repo>/.dsh/tda/（最终路径 = "
                  "<repo>/.dsh/tda/miku.pmx）。" % ground.MIKU_DOWNLOAD_URL)
            print("[t43][NOTE] 冻结的常量仍然钉着 B 那份动作的字节，只是无法与模型互核。")
            return
        self.assertEqual(MIKU_MODEL_SHA256, sha256_of(read_bytes(path)),
                         "本机那份模型不是票 42/43 记录的那一份（sha256 对不上）")
        origins = parse_pmx_bones(read_bytes(path), set(LEG_BONES))
        for name in sorted(MIKU_GEOMETRY):
            for i in range(3):
                self.assertAlmostEqual(MIKU_GEOMETRY[name][i], origins[name][i], places=6,
                                       msg="%s 的第 %d 个分量：冻结的常量与本机模型不一致"
                                           % (name, i))
        print("[t43] 本机模型的四个静置原点与冻结常量一致：%s" % path)

    def test_manifest_accounts_for_both_motions(self):
        """manifest 的账目：sha 与实际字节互核；两条都是**只有骨键**的模型动作。"""
        manifest = json.loads(read_bytes(MANIFEST).decode("utf-8"))
        entries = {entry["path"].split("assets/fixtures/", 1)[1]: entry
                   for entry in manifest["fixtures"]}
        for name, data in (("single-leg-ik-near-reach.vmd", self.motion_a),
                           ("miku-leg-ik-near-reach.vmd", self.motion_b)):
            self.assertIn(name, entries, "manifest 里没有 " + name)
            entry = entries[name]
            self.assertEqual("vmd", entry["kind"], name)
            self.assertEqual("", entry["pollution"], name + " 是新样机，不许写 pollution")
            self.assertEqual("model_motion", entry["vmd_kind"], name)
            self.assertEqual(["bone"], entry["tracks"], name)
            self.assertEqual("none", entry["measures"], name)
            self.assertEqual({"bone_keys": 121, "morph_keys": 0, "camera_keys": 0, "ik_keys": 0},
                             entry["counts"], name)
            self.assertEqual(list(range(121)), entry["key_frames"]["bone"], name)
            self.assertEqual([], entry["key_frames"]["camera"], name)
            self.assertEqual([], entry["key_frames"]["ik"], name)
            self.assertEqual(sha256_of(data), entry["sha256"],
                             name + " 的 manifest sha256 与实际字节不一致")
            self.assertTrue(entry["purpose"], name + " 没有用途说明")
            self.assertTrue(entry["notes"], name + " 没有备注")
        for name in ("single-leg-ik-near-reach.pmx", "miku-leg-ik-near-reach.pmx"):
            self.assertNotIn(name, entries, name + " 不该存在（两份都复用既有/外部模型）")

    # ------------------------------------------------------------ 反证（只动内存副本）
    def test_red_when_one_frame_goes_out_of_reach(self):
        """★ 反证 A ★：把某一帧放大到 d/L > 1（目标出界）⇒ 排程判据必须红。"""
        for side, data in (("a", self.motion_a), ("b", self.motion_b)):
            mutated = offset_scaled(data, 120, 1.2)
            self.assertNotEqual(data, mutated, "副本没被改动 —— 这条反证什么都没测")
            problems = self._problems(mutated, side)
            self.assertTrue(problems, "出界之后判据没红（%s 那一份）" % side)
            joined = " ".join(problems)
            self.assertIn("帧 120", joined)
            print("[t43] 反证 A（%s 侧帧 120 出界）红：%s" % (side, joined.split("；")[0]))

    def test_red_when_one_frame_is_zeroed(self):
        """★ 反证 B ★：把某一帧的偏移清零（d/L = 0）⇒ 排程判据必须红。"""
        mutated = offset_scaled(self.motion_a, 60, 0.0)
        self.assertNotEqual(self.motion_a, mutated, "副本没被改动")
        problems = self._problems(mutated, "a")
        self.assertTrue(problems, "归零之后判据没红")
        joined = " ".join(problems)
        self.assertIn("帧 60", joined)
        print("[t43] 反证 B（帧 60 归零）红：%s" % joined.split("；")[0])

    def test_red_when_one_rotation_is_not_identity(self):
        """★ 反证 C ★：某一帧的旋转改成非单位 ⇒ 必须红（我们扫的是位置，不是姿态）。"""
        mutated = rotation_non_identity(self.motion_a, 30)
        self.assertNotEqual(self.motion_a, mutated, "副本没被改动")
        problems = self._problems(mutated, "a")
        self.assertTrue(problems, "非单位旋转没让判据红")
        joined = " ".join(problems)
        self.assertIn("旋转", joined)
        print("[t43] 反证 C（帧 30 旋转非单位）红：%s" % joined.split("；")[0])

    def test_red_when_an_ik_key_is_added(self):
        """★ 反证 D ★：补一条 IK 键 ⇒ 「0 IK 键」必须红（那会把票 16 的未决问题混进来）。"""
        mutated = add_ik_key(self.motion_a, IK_BONE)
        self.assertNotEqual(self.motion_a, mutated, "副本没被改动")
        patched = parse_vmd(mutated)
        self.assertEqual(1, patched["counts"]["ik"], "先决条件：副本的 IK 段应当非空")
        problems = self._problems(mutated, "a")
        self.assertTrue(problems, "补了 IK 键却没红")
        joined = " ".join(problems)
        self.assertIn("IK 段非空", joined)
        print("[t43] 反证 D（补一条 IK 键）红：%s" % joined.split("；")[0])

    def test_red_when_a_camera_key_is_added(self):
        """★ 反证 E ★：补一条相机键 ⇒ 「0 相机键」必须红（相机段会污染它后面的段）。"""
        mutated = add_camera_key(self.motion_a)
        self.assertNotEqual(self.motion_a, mutated, "副本没被改动")
        patched = parse_vmd(mutated)
        self.assertEqual(1, patched["counts"]["camera"], "先决条件：副本的相机段应当非空")
        problems = self._problems(mutated, "a")
        self.assertTrue(problems, "补了相机键却没红")
        joined = " ".join(problems)
        self.assertIn("相机段非空", joined)
        print("[t43] 反证 E（补一条相机键）红：%s" % joined.split("；")[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
