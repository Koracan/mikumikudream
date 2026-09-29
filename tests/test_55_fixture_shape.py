#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 55（上半）的守门用例：三份**新样机**必须真的承载它们宣称的形状。

三份样机（都由 src/fixtures/fixture_specs.cpp 生成，生成物入库）：

  * assets/fixtures/content-rich.{pmx,vmd} —— 内容丰富的**入库动作**样机：16 骨、帧域 0..620、
    稀疏与局部稠密并存、逐键非默认曲线、记录按**帧号铺平**（不同骨名交错在一个扁平骨段里）、
    其中一部分键的 64 字节插值块**不是规范块**；
  * assets/fixtures/degenerate-clamp.{pmx,vmd} —— 退化形状 + 夹取样机：一根**零厚度盒**刚体、
    越界阻尼被夹取的两根（+ 合法高档反向对照）、摩擦/弹性 0、超大质量；
  * assets/fixtures/two-key-attribution.vmd —— 「两根键的曲线归属」的**采集材料**（复用单脚样机的
    PMX）：同一根骨两键、块不同、旋转 90°。

判据只判**结构**（全部由**独立字节读出器** tests/fixture_bytes.py 从字节读：不调 C++ 校验器、
不读 manifest、不读生成器的 spec）：键数 / 骨名 / 帧 / 两个块是否相同 / 非规范块数 / 记录顺序是否
交错 / 零厚度轴在哪一根 / 夹取的两根是谁。★ 归属本身**不判**（那要等人工 MMD 采集回来）。

反证（**全部在内存副本上做，不动仓库字节**；每条都必须红，而且红的时候点名它在判什么）：
  A. content-rich：把一块非规范块换成它自己的**规范块** ⇒ 「非规范块数」必须红；
  B. content-rich：把骨段记录改成**按骨名分组**（交错没了）⇒ 「记录按帧号铺平」必须红；
  C. two-key-attribution：把第二根键的块改成与第一根**逐字节相同** ⇒ 「两个块互不相同」必须红。

跑法：<python> tests/run_all.py（或 cmd /c tools\test.bat）
"""
import os
import struct
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import fixture_bytes as fb  # noqa: E402  —— 本票的独立字节读出器（纯 Python）

CONTENT_PMX = os.path.join(FIXTURES, "content-rich.pmx")
CONTENT_VMD = os.path.join(FIXTURES, "content-rich.vmd")
DEGENERATE_PMX = os.path.join(FIXTURES, "degenerate-clamp.pmx")
DEGENERATE_VMD = os.path.join(FIXTURES, "degenerate-clamp.vmd")
TWO_KEY_VMD = os.path.join(FIXTURES, "two-key-attribution.vmd")
TWO_KEY_MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")

# ---- content-rich：**声明**的结构事实（值来自生成器规格 src/fixtures/fixture_specs.cpp 的
# make_content_rich；改了规格就要在这里**显式**改，改不动就说明判据在拦你）----
CONTENT_BONES = 16
CONTENT_BONE_KEYS = 119
CONTENT_PATH_LAST_FRAME = 620
CONTENT_NON_CANONICAL = 107          # = 119 条键里除帧 0 那 12 条之外的每一条
CONTENT_TRACKS = 12
CONTENT_MORPH_BONE = "テスト押上"

# ---- degenerate-clamp ----
DEGENERATE_BODIES = 7
PLATE_BODY = "薄板"                  # 零厚度盒：z 半宽恰好 0
SPHERE_BODY = "貫通球"
CLAMPED_ANGULAR = "角減衰"           # 角阻尼 2.0 → 夹到 1.0
CLAMPED_LINEAR = "線減衰"            # 线阻尼 1.5 → 夹到 1.0（每步线速度清零）
LEGAL_HIGH = "合法高"                # 线 0.9999 / 角 0.99：**不许**误报为夹取
ZERO_FRICTION = "摩擦零"             # 摩擦 0 / 弹性 0
HUGE_MASS = "巨質量"                 # 质量 1e30

# ---- two-key-attribution ----
TWO_KEY_BONE = "全ての親"
TWO_KEY_FRAMES = [0, 30]


def read(path):
    with open(path, "rb") as handle:
        return handle.read()


def angle_degrees(quaternion):
    """四元数 (x, y, z, w) 的旋转角（度）。"""
    import math
    w = max(-1.0, min(1.0, abs(quaternion[3])))
    return math.degrees(2.0 * math.acos(w))


def runs_of(records):
    """扁平记录里「同一根骨名连续出现」的段数（= 交错程度的度量）。"""
    runs = 0
    previous = None
    for record in records:
        name = record["name"]
        if name != previous:
            runs += 1
            previous = name
    return runs


# ---------------------------------------------------------------- 纯判据（反证直接喂副本进来）


def content_rich_problems(pmx, parsed):
    """content-rich 的结构事实（纯函数：输入是**解析结果**，不是文件名）。"""
    problems = []
    if pmx["end"] != pmx["size"]:
        problems.append("content-rich.pmx 没有被完整读完（%d/%d 字节）" % (pmx["end"], pmx["size"]))
    if pmx["counts"]["bones"] != CONTENT_BONES:
        problems.append("content-rich.pmx 的骨数 = %d，声明的 %d" % (pmx["counts"]["bones"], CONTENT_BONES))
    if pmx["counts"]["rigid_bodies"] != 0:
        problems.append("content-rich.pmx 不该有刚体（%d 根）" % pmx["counts"]["rigid_bodies"])
    ik = [bone for bone in pmx["bones"] if bone["name"] == "左足ＩＫ"]
    if len(ik) != 1:
        problems.append("content-rich.pmx 里没有唯一的 IK 骨 左足ＩＫ")
    else:
        if ik[0]["ik"] is None or sorted(ik[0]["ik"]["links"]) != [1, 2]:
            problems.append("左足ＩＫ 的 IK 链节不是 [左足, 左ひざ]：%r" % (ik[0]["ik"],))
    children = [bone for bone in pmx["bones"]
                if bone["flags"] & (fb.PMX_BONE_FLAG_APPEND_ROTATE | fb.PMX_BONE_FLAG_APPEND_MOVE)]
    if len(children) != 2:
        problems.append("content-rich.pmx 的付与子不是 2 根：%r" % ([b["name"] for b in children],))

    if parsed["end"] != parsed["size"]:
        problems.append("content-rich.vmd 没有被完整读完（%d/%d 字节）" % (parsed["end"], parsed["size"]))
    keys = parsed["bone_keys"]
    if len(keys) != CONTENT_BONE_KEYS:
        problems.append("content-rich.vmd 的骨键数 = %d，声明的 %d" % (len(keys), CONTENT_BONE_KEYS))
    frames = [key["frame"] for key in keys]
    if max(frames) != CONTENT_PATH_LAST_FRAME:
        problems.append("content-rich.vmd 的末帧 = %d，声明的 %d" % (max(frames), CONTENT_PATH_LAST_FRAME))
    if 0 not in frames or CONTENT_PATH_LAST_FRAME not in frames:
        problems.append("content-rich.vmd 的帧域不是 0..%d" % CONTENT_PATH_LAST_FRAME)
    tracks = {}
    for key in keys:
        tracks.setdefault(key["name"], []).append(key["frame"])
    if len(tracks) != CONTENT_TRACKS:
        problems.append("content-rich.vmd 的骨名数 = %d，声明的 %d" % (len(tracks), CONTENT_TRACKS))
    names = {bone["name"] for bone in pmx["bones"]}
    for name in tracks:
        if name not in names:
            problems.append("content-rich.vmd 里的骨名 %r 不是这份 PMX 的原名" % (name,))

    non_canonical = fb.non_canonical_blocks(parsed)
    if len(non_canonical) != CONTENT_NON_CANONICAL:
        problems.append("content-rich.vmd 的非规范插值块 = %d，声明的 %d"
                        % (len(non_canonical), CONTENT_NON_CANONICAL))
    # 两种块都要在**同一份文件**里：否则「原字节 vs 规范重建」这条判据没有对照。
    if not non_canonical or len(non_canonical) == len(keys):
        problems.append("content-rich.vmd 里只有一种插值块（非规范 %d / 共 %d）"
                        % (len(non_canonical), len(keys)))

    # 记录顺序：帧号**非降**（按帧铺平），而且真的**交错**（同一骨名的连续段数 > 轨数）。
    if frames != sorted(frames):
        problems.append("content-rich.vmd 的骨段不是按帧号铺平的（帧号出现回退）")
    flat_runs = runs_of(keys)
    if flat_runs <= len(tracks):
        problems.append("content-rich.vmd 的记录没有交错：同一骨名的连续段数 %d <= 轨数 %d"
                        % (flat_runs, len(tracks)))

    # 稀疏 + 局部稠密：センター 有一段逐 2 帧的稠密区；頭 只有两个端点。
    center = sorted(tracks.get("センター", []))
    if len(center) < 20:
        problems.append("content-rich.vmd 的 センター 只有 %d 条键（不再是局部稠密）" % len(center))
    else:
        steps = [b - a for a, b in zip(center, center[1:])]
        if min(steps) != 2:
            problems.append("content-rich.vmd 的 センター 最小键距 = %d（不是局部稠密的 2 帧）" % min(steps))
    head = sorted(tracks.get("頭", []))
    if head != [0, CONTENT_PATH_LAST_FRAME]:
        problems.append("content-rich.vmd 的 頭 不是稀疏的两个端点：%r" % (head,))
    if 518 not in center:
        problems.append("content-rich.vmd 的 センター 在帧 518 上没有键（那是盘上那份动作的「看得见的一帧」）")

    # 段：模型动作，不许有相机/光照；IK 段三键（关 / 开 / 关）。
    if parsed["camera_keys"] or parsed["light_keys"] or parsed["self_shadow_keys"]:
        problems.append("content-rich.vmd 含相机/光照/自阴影段：cams=%r lights=%d shadows=%d"
                        % (parsed["camera_keys"], parsed["light_keys"], parsed["self_shadow_keys"]))
    ik_frames = [key["frame"] for key in parsed["ik_keys"]]
    enabled = [entry[1] for key in parsed["ik_keys"] for entry in key["enables"]]
    if ik_frames != [0, 300, CONTENT_PATH_LAST_FRAME] or enabled != [False, True, False]:
        problems.append("content-rich.vmd 的 IK 开关键不是 0 关 / 300 开 / %d 关：%r %r"
                        % (CONTENT_PATH_LAST_FRAME, ik_frames, enabled))
    # 链节骨自己的键只许落在 IK **关闭**的帧上（否则与 IK 解出的姿态打架）。
    for link in ("左ひざ", "左足首"):
        if link not in tracks:
            problems.append("content-rich.vmd 里没有 IK 链节骨 %s 自己的键" % link)
        elif [frame for frame in tracks[link] if frame not in (0, CONTENT_PATH_LAST_FRAME)]:
            problems.append("%s 的键落在了 IK 打开的区间上：%r" % (link, tracks[link]))
    # 付与子自己的键（票 41 的反证②要「源动作给付与子带键」）。
    for child in ("回転付与子", "移動付与子"):
        if not tracks.get(child):
            problems.append("content-rich.vmd 里付与子 %s 一条键都没有" % child)
    return problems


def degenerate_clamp_problems(pmx, parsed):
    """degenerate-clamp 的结构事实（纯函数）。"""
    problems = []
    if pmx["end"] != pmx["size"]:
        problems.append("degenerate-clamp.pmx 没有被完整读完（%d/%d 字节）" % (pmx["end"], pmx["size"]))
    bodies = {body["name"]: body for body in pmx["rigid_bodies"]}
    if len(bodies) != DEGENERATE_BODIES:
        problems.append("degenerate-clamp.pmx 的刚体数 = %d，声明的 %d" % (len(bodies), DEGENERATE_BODIES))
    plate = bodies.get(PLATE_BODY)
    if plate is None:
        problems.append("没有 %s 这根刚体（零厚度盒）" % PLATE_BODY)
    else:
        if plate["shape"] != 1:
            problems.append("%s 不是盒（shape 字节 %d）" % (PLATE_BODY, plate["shape"]))
        # float32：0.3 存不住，所以按容差比（「z 那一轴恰好 0」是精确的，0 在 float32 里就是 0）。
        if any(abs(a - b) > 1e-6 for a, b in zip(plate["size"], (0.3, 0.3, 0.0))):
            problems.append("%s 的半宽不是 (0.3, 0.3, 0)：%r" % (PLATE_BODY, plate["size"]))
        if plate["size"][2] != 0.0:
            problems.append("%s 的 z 半宽不是**恰好 0**（那就不是零厚度盒了）：%r"
                            % (PLATE_BODY, plate["size"][2]))
        if plate["mode"] != 0:
            problems.append("%s 不是模式 0（静态）：%d" % (PLATE_BODY, plate["mode"]))
    sphere = bodies.get(SPHERE_BODY)
    if sphere is None:
        problems.append("没有 %s 这根刚体（贯穿的球）" % SPHERE_BODY)
    elif plate is not None:
        # 几何穿透深度 = 半径 - 球心到**板面**的距离（板是 z 半宽 0 的平面）。
        import math
        dx = sphere["position"][0] - plate["position"][0]
        dy = sphere["position"][1] - plate["position"][1]
        dz = sphere["position"][2] - plate["position"][2]
        depth = sphere["size"][0] - math.sqrt(dx * dx + dy * dy + dz * dz)
        if depth <= 0.05:
            problems.append("球与板的几何穿透深度 %.4f 不大于默认容差 0.05 ⇒ 「持续穿透」这条判据数不到它"
                            % depth)
    for name, axis, value in ((CLAMPED_ANGULAR, "rotation_damping", 2.0),
                              (CLAMPED_LINEAR, "move_damping", 1.5)):
        body = bodies.get(name)
        if body is None:
            problems.append("没有 %s 这根刚体（越界阻尼）" % name)
        elif body[axis] != value:
            problems.append("%s 的 %s = %r，声明的 %r" % (name, axis, body[axis], value))
        elif body["mode"] == 0:
            problems.append("%s 是模式 0（静态）：夹取要在**动力学**刚体上才看得出后果" % name)
    legal = bodies.get(LEGAL_HIGH)
    if legal is None:
        problems.append("没有 %s 这根刚体（合法高档的反向对照）" % LEGAL_HIGH)
    else:
        if not (0.0 <= legal["move_damping"] <= 1.0 and 0.0 <= legal["rotation_damping"] <= 1.0):
            problems.append("%s 的阻尼不在 [0,1] 里（那就不是「合法高档」对照了）：%r / %r"
                            % (LEGAL_HIGH, legal["move_damping"], legal["rotation_damping"]))
        if legal["move_damping"] < 0.99 or legal["rotation_damping"] < 0.99:
            problems.append("%s 的阻尼低于 0.99（不是「合法高档」那一档）：%r / %r"
                            % (LEGAL_HIGH, legal["move_damping"], legal["rotation_damping"]))
    zero = bodies.get(ZERO_FRICTION)
    if zero is None:
        problems.append("没有 %s 这根刚体（摩擦/弹性 0）" % ZERO_FRICTION)
    elif zero["friction"] != 0.0 or zero["restitution"] != 0.0:
        problems.append("%s 的摩擦/弹性不是 0：%r / %r" % (ZERO_FRICTION, zero["friction"], zero["restitution"]))
    huge = bodies.get(HUGE_MASS)
    if huge is None:
        problems.append("没有 %s 这根刚体（超大质量）" % HUGE_MASS)
    elif not (huge["mass"] > 1e29):
        problems.append("%s 的质量 = %r（不是超大质量那一档）" % (HUGE_MASS, huge["mass"]))

    if parsed["end"] != parsed["size"]:
        problems.append("degenerate-clamp.vmd 没有被完整读完（%d/%d 字节）" % (parsed["end"], parsed["size"]))
    if parsed["camera_keys"] or parsed["light_keys"]:
        problems.append("degenerate-clamp.vmd 含相机/光照段（模型动作里不许有）")
    names = {bone["name"] for bone in pmx["bones"]}
    for key in parsed["bone_keys"]:
        if key["name"] not in names:
            problems.append("degenerate-clamp.vmd 里的骨名 %r 不是这份 PMX 的原名" % (key["name"],))
    if [key["frame"] for key in parsed["bone_keys"]] != [0, 30]:
        problems.append("degenerate-clamp.vmd 的骨键帧不是 [0, 30]：%r"
                        % ([key["frame"] for key in parsed["bone_keys"]],))
    return problems


def two_key_problems(parsed):
    """two-key-attribution 的结构事实（纯函数）。

    ★ 这里**只判结构**：判「两个块互不相同」这句话本身能不能失败；**归属**（区间由哪一根键的块
    管辖）是这次人工采集要回答的问题，绝不在本文件里下结论。★
    """
    problems = []
    if parsed["end"] != parsed["size"]:
        problems.append("two-key-attribution.vmd 没有被完整读完（%d/%d 字节）" % (parsed["end"], parsed["size"]))
    keys = parsed["bone_keys"]
    if len(keys) != 2:
        problems.append("two-key-attribution.vmd 的骨键数 = %d，声明的 2" % len(keys))
    names = sorted({key["name"] for key in keys})
    if names != [TWO_KEY_BONE]:
        problems.append("two-key-attribution.vmd 的骨名 = %r，声明的 [%r]" % (names, TWO_KEY_BONE))
    frames = sorted(key["frame"] for key in keys)
    if frames != TWO_KEY_FRAMES:
        problems.append("two-key-attribution.vmd 的帧 = %r，声明的 %r" % (frames, TWO_KEY_FRAMES))
    if len(keys) == 2 and keys[0]["block"] == keys[1]["block"]:
        problems.append("two-key-attribution.vmd 的两根键插值块**逐字节相同** ⇒ 判不出"
                        "「段由哪一根键的块管辖」")
    if parsed["morph_keys"]:
        problems.append("two-key-attribution.vmd 有形态键（%d 条）—— 本份只留骨键" % len(parsed["morph_keys"]))
    if parsed["camera_keys"]:
        problems.append("two-key-attribution.vmd 有相机键（%r）" % (parsed["camera_keys"],))
    if parsed["light_keys"] or parsed["self_shadow_keys"]:
        problems.append("two-key-attribution.vmd 有光照/自阴影段（%d / %d）"
                        % (parsed["light_keys"], parsed["self_shadow_keys"]))
    if parsed["ik_keys"]:
        problems.append("two-key-attribution.vmd 有 IK 段（%d 条）—— 本份只留骨键" % len(parsed["ik_keys"]))
    return problems


# ---------------------------------------------------------------- 正控：仓库里那三份


class ContentRichStructureTest(unittest.TestCase):
    """正控：仓库里的 content-rich 必须真的承载「内容」（判据见 content_rich_problems）。"""

    @classmethod
    def setUpClass(cls):
        cls.raw_pmx = read(CONTENT_PMX)
        cls.raw_vmd = read(CONTENT_VMD)
        cls.pmx = fb.pmx(cls.raw_pmx)
        cls.parsed = fb.vmd(cls.raw_vmd)

    def test_the_bytes_are_self_consistent(self):
        self.assertEqual(self.pmx["end"], self.pmx["size"], "PMX 没被完整读完")
        self.assertEqual(self.parsed["end"], self.parsed["size"], "VMD 没被完整读完")
        self.assertEqual(fb.canonical_bone_block(fb.DEFAULT_CURVES), fb.golden_default_block(),
                         "规范插值块的自检黄金字节对不上 —— 本文件的第二实现漂了")

    def test_the_declared_structure_holds(self):
        self.assertEqual([], content_rich_problems(self.pmx, self.parsed))

    def test_the_numbers_are_printed(self):
        """把实测数字打出来（评审要能一眼看到「内容」到底有多少，而不是只看到一句 OK）。"""
        non_canonical = fb.non_canonical_blocks(self.parsed)
        frames = [key["frame"] for key in self.parsed["bone_keys"]]
        print("[t55] content-rich：骨 %d / 骨键 %d / 骨名 %d / 帧 %d..%d / 非规范块 %d / 规范块 %d / "
              "交错段 %d"
              % (self.pmx["counts"]["bones"], len(self.parsed["bone_keys"]),
                 len({key["name"] for key in self.parsed["bone_keys"]}), min(frames), max(frames),
                 len(non_canonical), len(self.parsed["bone_keys"]) - len(non_canonical),
                 runs_of(self.parsed["bone_keys"])))

    def test_a_non_canonical_block_really_differs_from_its_canonical_form(self):
        """非规范块的口径必须自洽：它的曲线字段解出来的规范块与它**不同**（否则计数是空的）。"""
        non_canonical = fb.non_canonical_blocks(self.parsed)
        self.assertTrue(non_canonical, "一条非规范块都没有 —— 「原字节」这一档没有载体")
        for key in non_canonical[:5]:
            rebuilt = fb.canonical_bone_block(fb.curve_fields(key["block"]))
            self.assertNotEqual(key["block"], rebuilt, "%s@%d 的块其实是规范块" % (key["name"], key["frame"]))


class DegenerateClampStructureTest(unittest.TestCase):
    """正控：仓库里的 degenerate-clamp 必须真的带着那几个形状（判据见 degenerate_clamp_problems）。"""

    @classmethod
    def setUpClass(cls):
        cls.pmx = fb.pmx(read(DEGENERATE_PMX))
        cls.parsed = fb.vmd(read(DEGENERATE_VMD))

    def test_the_declared_structure_holds(self):
        self.assertEqual([], degenerate_clamp_problems(self.pmx, self.parsed))

    def test_the_numbers_are_printed(self):
        for body in self.pmx["rigid_bodies"]:
            print("[t55] degenerate-clamp：刚体 %-6s shape=%d size=%r mass=%r move=%r rot=%r "
                  "friction=%r restitution=%r mode=%d"
                  % (body["name"], body["shape"], body["size"], body["mass"], body["move_damping"],
                     body["rotation_damping"], body["friction"], body["restitution"], body["mode"]))


class TwoKeyAttributionStructureTest(unittest.TestCase):
    """正控：采集材料 two-key-attribution.vmd 的**结构**（归属本身不判）。"""

    @classmethod
    def setUpClass(cls):
        cls.parsed = fb.vmd(read(TWO_KEY_VMD))

    def test_the_declared_structure_holds(self):
        self.assertEqual([], two_key_problems(self.parsed))

    def test_the_carrier_model_has_this_bone_and_it_is_not_ik_driven(self):
        """载体：单脚样机的 PMX。骨名必须在它的**原名**里，而且是根骨（父骨 = -1、不是 IK 骨）。

        为什么这条重要（上一轮踩过）：那份模型的腿骨由 左足ＩＫ 驱动，IK 默认开 ⇒ MMD 会用 IK 的
        结果**覆盖**被驱动的腿骨旋转，采到的就不是「曲线的形状」而是「IK 求解的结果」。
        """
        pmx = fb.pmx(read(TWO_KEY_MODEL))
        matches = [bone for bone in pmx["bones"] if bone["name"] == TWO_KEY_BONE]
        self.assertEqual(1, len(matches), "载体模型里没有唯一的 %s" % TWO_KEY_BONE)
        self.assertEqual(0, matches[0]["index"], "%s 不是 bone[0]（采集配方按它写）" % TWO_KEY_BONE)
        self.assertEqual(-1, matches[0]["parent"], "%s 不是根骨（父骨 = %d）" % (TWO_KEY_BONE, matches[0]["parent"]))
        self.assertIsNone(matches[0]["ik"], "%s 自己就是 IK 骨" % TWO_KEY_BONE)
        links = [bone["name"] for bone in pmx["bones"] if bone["ik"] is not None for _l in bone["ik"]["links"]]
        self.assertNotIn(TWO_KEY_BONE, links, "%s 在任何 IK 链里 ⇒ MMD 会覆盖它的旋转" % TWO_KEY_BONE)

    def test_the_two_keys_are_far_apart_and_the_blocks_are_canonical(self):
        """两根键的旋转差 ≥ 60°（两种归属在中帧才分得开），而且两个块都是**规范块**（可独立重算）。"""
        keys = self.parsed["bone_keys"]
        self.assertEqual(2, len(keys))
        angle = angle_degrees(keys[1]["rotation"])
        print("[t55] two-key-attribution：块 0 = %s" % keys[0]["block"].hex())
        print("[t55] two-key-attribution：块 1 = %s" % keys[1]["block"].hex())
        print("[t55] two-key-attribution：帧 %d 的旋转 %.4f°" % (keys[1]["frame"], angle))
        self.assertGreaterEqual(angle, 60.0, "帧 %d 的旋转只有 %.4f°" % (keys[1]["frame"], angle))
        for key in keys:
            self.assertEqual(fb.canonical_bone_block(fb.curve_fields(key["block"])), key["block"],
                             "%s@%d 的块不是它自己那四条曲线的规范编码" % (key["name"], key["frame"]))
        self.assertNotEqual(keys[0]["block"], keys[1]["block"])


# ---------------------------------------------------------------- 反证（内存副本，必须红）


def mutated_content_vmd(drop_non_canonical=False, group_by_name=False):
    """在**内存副本**上改 content-rich.vmd 的骨段：

      * drop_non_canonical：把第一条非规范块换成它自己的规范块（非规范块数 -1）；
      * group_by_name：把骨段记录重排成**按骨名分组**（交错没了）。
    """
    raw = read(CONTENT_VMD)
    parsed = fb.vmd(raw)
    keys = parsed["bone_keys"]
    header = raw[:parsed["bone_end"] - len(keys) * fb.VMD_BONE_STRIDE]
    tail = raw[parsed["bone_end"]:]
    records = [bytearray(key["record"]) for key in keys]
    if drop_non_canonical:
        for index, key in enumerate(keys):
            if key["block"] != fb.canonical_bone_block(fb.curve_fields(key["block"])):
                rebuilt = fb.canonical_bone_block(fb.curve_fields(key["block"]))
                records[index][fb.VMD_INTERPOLATION_OFFSET:] = rebuilt
                break
    if group_by_name:
        order = sorted(range(len(keys)), key=lambda index: (keys[index]["name"], keys[index]["frame"]))
        records = [records[index] for index in order]
    return header + b"".join(bytes(record) for record in records) + tail


class ContentRichReverseProofTest(unittest.TestCase):
    """★ 反证 A/B ★：判据必须有牙（改一个字/改顺序 ⇒ 红），而且红的时候点名它在判什么。"""

    @classmethod
    def setUpClass(cls):
        cls.raw_pmx = read(CONTENT_PMX)
        cls.pmx = fb.pmx(cls.raw_pmx)
        cls.good = fb.vmd(read(CONTENT_VMD))

    def test_the_pristine_copy_is_clean(self):
        self.assertEqual([], content_rich_problems(self.pmx, self.good), "先决条件：仓库里那份必须干净")

    def test_reverse_proof_a_one_block_rebuilt_canonically(self):
        stolen = fb.non_canonical_blocks(self.good)[0]
        mutated_bytes = mutated_content_vmd(drop_non_canonical=True)
        self.assertNotEqual(mutated_bytes, read(CONTENT_VMD), "副本没被改动 —— 这条反证什么都没测")
        mutated = fb.vmd(mutated_bytes)
        counts = len(fb.non_canonical_blocks(mutated))
        self.assertEqual(CONTENT_NON_CANONICAL - 1, counts, "非规范块数没有减 1")
        problems = content_rich_problems(self.pmx, mutated)
        self.assertTrue(problems, "把一块非规范块换成规范块，判据却没红 —— 「非规范块」这句话是空的")
        joined = " ".join(problems)
        print("[t55] 反证 A（%s@%d 的块 -> 规范重建）红：%s" % (stolen["name"], stolen["frame"], joined))
        self.assertIn("非规范插值块", joined)

    def test_reverse_proof_b_records_grouped_by_bone_name(self):
        mutated_bytes = mutated_content_vmd(group_by_name=True)
        self.assertNotEqual(mutated_bytes, read(CONTENT_VMD), "副本没被改动 —— 这条反证什么都没测")
        mutated = fb.vmd(mutated_bytes)
        self.assertEqual(mutated["size"], mutated["end"], "重排后的副本自己就不完整了")
        problems = content_rich_problems(self.pmx, mutated)
        self.assertTrue(problems, "把记录改成按骨名分组，判据却没红 —— 「交错」这句话是空的")
        joined = " ".join(problems)
        print("[t55] 反证 B（骨段 -> 按骨名分组的顺序）红：%s" % joined)
        self.assertIn("按帧号铺平", joined)


class TwoKeyAttributionReverseProofTest(unittest.TestCase):
    """★ 反证 C ★：把第二根键的块改成与第一根**逐字节相同** ⇒ 「两个块互不相同」必须红。"""

    def test_the_pristine_copy_is_clean(self):
        self.assertEqual([], two_key_problems(fb.vmd(read(TWO_KEY_VMD))), "先决条件：仓库里那份必须干净")

    def test_reverse_proof_c_make_the_two_blocks_equal(self):
        raw = read(TWO_KEY_VMD)
        parsed = fb.vmd(raw)
        keys = parsed["bone_keys"]
        self.assertEqual(2, len(keys))
        mutated = bytearray(raw)
        second = keys[1]["offset"] + fb.VMD_INTERPOLATION_OFFSET
        mutated[second:second + 64] = keys[0]["block"]
        self.assertNotEqual(bytes(mutated), raw, "副本没被改动 —— 这条反证什么都没测")
        problems = two_key_problems(fb.vmd(bytes(mutated)))
        self.assertTrue(problems, "两个块改成一样了，判据却没红 —— 「两个块不同」这句话是空的")
        joined = " ".join(problems)
        print("[t55] 反证 C（键 30 的块 -> 键 0 的块）红：%s" % joined)
        self.assertIn("逐字节相同", joined)


# ================================================================ 票 55b：样机 4「内容丰富 + 可收缩的尾巴」
#
# ★ 上面那三份样机的判据**一个字都没动** —— 这一节只**追加**第四份 ★
#
# 为什么需要它：**活范围是派生量**（骨 / 形态 / IK / 相机四类键的最大帧）。「末帧上的键被删掉之后活范围
# 变小」这件事只有在**末帧上只剩骨键**时才判得出来 —— IK 段或形态段只要在末帧上还有键，范围就被它们
# 钉住。反过来，收缩之后新末帧落在**形态段**上（而不是骨段）也必须能被判定。
SHRINKABLE_VMD = os.path.join(FIXTURES, "shrinkable-tail.vmd")
SHRINKABLE_BONE_KEYS = 111
SHRINKABLE_LAST_FRAME = 620
SHRINKABLE_KEYS_AT_LAST_FRAME = ["センター", "頭"]      # 末帧上**只有这两条**骨键
SHRINKABLE_MORPH_FRAME = 615                            # 形态段那一帧（收缩之后的新末帧）
SHRINKABLE_IK_FRAMES = [0, 300, 610]                    # 关 / 开 / 关（**不是**末帧）
SHRINKABLE_NON_CANONICAL = 99                           # = 111 条键里除帧 0 那 12 条之外的每一条
SHRINKABLE_RAW_NAME_FRAMES = [605, 608]                 # 名字段不是合法 CP932 的那两条
SHRINKABLE_TRACKS = 13                                  # 12 条正常轨 + 1 条**名字段非法**的轨
SHRINKABLE_CARRIER_PMX = os.path.join(FIXTURES, "content-rich.pmx")


def tail_range_after_deleting_the_last_frame(parsed):
    """「删掉末帧上的**每一条**骨键」前后的活范围，(before, after)。

    活范围的定义与实现同一条（src/gui/timeline.cpp 的 true_max_key_frame / src/eval/motion_edit.cpp 的
    stale_max_frame_warning）：骨 / 形态 / IK / 相机四类键的帧号最大值。
    """
    frames = [key["frame"] for key in parsed["bone_keys"]]
    before = max(frames) if frames else 0
    others = ([key["frame"] for key in parsed["morph_keys"]] + [key["frame"] for key in parsed["ik_keys"]]
              + list(parsed["camera_keys"]))
    remaining = [frame for frame in frames if frame != before] + others
    return before, (max(remaining) if remaining else 0)


def shrinkable_tail_problems(parsed):
    """shrinkable-tail 的结构事实（纯函数：输入是**解析结果**，不是文件名）。"""
    problems = []
    if parsed["end"] != parsed["size"]:
        problems.append("shrinkable-tail.vmd 没有被完整读完（%d/%d 字节）" % (parsed["end"], parsed["size"]))
    keys = parsed["bone_keys"]
    if len(keys) != SHRINKABLE_BONE_KEYS:
        problems.append("shrinkable-tail.vmd 的骨键数 = %d，声明的 %d" % (len(keys), SHRINKABLE_BONE_KEYS))
    frames = [key["frame"] for key in keys]
    if frames != sorted(frames):
        problems.append("shrinkable-tail.vmd 的骨段不是按帧号铺平的（帧号出现回退）")
    if max(frames) != SHRINKABLE_LAST_FRAME or 0 not in frames:
        problems.append("shrinkable-tail.vmd 的帧域不是 0..%d（实测 %d..%d）"
                        % (SHRINKABLE_LAST_FRAME, min(frames), max(frames)))
    tracks = {}
    for key in keys:
        tracks.setdefault(key["name"], []).append(key["frame"])
    if len(tracks) != SHRINKABLE_TRACKS:
        problems.append("shrinkable-tail.vmd 的骨名数 = %d，声明的 %d" % (len(tracks), SHRINKABLE_TRACKS))
    runs = runs_of(keys)
    if runs <= len(tracks):
        problems.append("shrinkable-tail.vmd 的记录没有交错：同一骨名的连续段数 %d <= 轨数 %d"
                        % (runs, len(tracks)))

    non_canonical = fb.non_canonical_blocks(parsed)
    if len(non_canonical) != SHRINKABLE_NON_CANONICAL:
        problems.append("shrinkable-tail.vmd 的非规范插值块 = %d，声明的 %d"
                        % (len(non_canonical), SHRINKABLE_NON_CANONICAL))
    if not non_canonical or len(non_canonical) == len(keys):
        problems.append("shrinkable-tail.vmd 里只有一种插值块（非规范 %d / 共 %d）"
                        % (len(non_canonical), len(keys)))

    # 名字段不是合法 CP932 的记录（我们的读侧必须把原字节原样带走）。
    strict_bad = []
    for key in keys:
        semantic = key["record"][:15].split(b"\x00")[0]
        try:
            semantic.decode("cp932")
        except UnicodeDecodeError:
            strict_bad.append(key["frame"])
    if sorted(strict_bad) != SHRINKABLE_RAW_NAME_FRAMES:
        problems.append("shrinkable-tail.vmd 里名字段不是合法 CP932 的记录在帧 %r，声明的 %r"
                        % (sorted(strict_bad), SHRINKABLE_RAW_NAME_FRAMES))

    # 段：模型动作（不许有相机/光照/自阴影）；形态段一条（615）；IK 段三条（0 关 / 300 开 / 610 关）。
    if parsed["camera_keys"] or parsed["light_keys"] or parsed["self_shadow_keys"]:
        problems.append("shrinkable-tail.vmd 含相机/光照/自阴影段：cams=%r lights=%d shadows=%d"
                        % (parsed["camera_keys"], parsed["light_keys"], parsed["self_shadow_keys"]))
    morph_frames = [key["frame"] for key in parsed["morph_keys"]]
    if morph_frames != [SHRINKABLE_MORPH_FRAME]:
        problems.append("shrinkable-tail.vmd 的形态键帧 = %r，声明的 [%d]"
                        % (morph_frames, SHRINKABLE_MORPH_FRAME))
    ik_frames = [key["frame"] for key in parsed["ik_keys"]]
    enabled = [entry[1] for key in parsed["ik_keys"] for entry in key["enables"]]
    if ik_frames != SHRINKABLE_IK_FRAMES or enabled != [False, True, False]:
        problems.append("shrinkable-tail.vmd 的 IK 开关键不是 0 关 / 300 开 / 610 关：%r %r"
                        % (ik_frames, enabled))

    # ★ 判据本体：删掉末帧上的每一条骨键之后，活范围必须**真的**变小，而且新值必须是**形态段**那一帧
    #   （「活范围要算进形态段」这句话的可判定形式）。★
    before, after = tail_range_after_deleting_the_last_frame(parsed)
    if not (after < before):
        problems.append("shrinkable-tail.vmd 的活范围收不小（删掉末帧骨键前后都是 %d）—— "
                        "末帧上还有别的段的键在钉着它" % before)
    elif after != SHRINKABLE_MORPH_FRAME:
        problems.append("shrinkable-tail.vmd 的活范围收缩后落在 %d，声明的新末帧（形态段）是 %d"
                        % (after, SHRINKABLE_MORPH_FRAME))
    return problems


class ShrinkableTailStructureTest(unittest.TestCase):
    """正控：仓库里的 shrinkable-tail 必须真的带着「可收缩的尾巴」（判据见 shrinkable_tail_problems）。"""

    @classmethod
    def setUpClass(cls):
        cls.raw = read(SHRINKABLE_VMD)
        cls.parsed = fb.vmd(cls.raw)

    def test_the_declared_structure_holds(self):
        self.assertEqual([], shrinkable_tail_problems(self.parsed))

    def test_the_numbers_are_printed(self):
        parsed = self.parsed
        before, after = tail_range_after_deleting_the_last_frame(parsed)
        non_canonical = fb.non_canonical_blocks(parsed)
        print("[t55b] shrinkable-tail：骨键 %d / 骨名 %d / 帧域 %d..%d / 非规范块 %d / 交错段 %d"
              % (len(parsed["bone_keys"]), len({key["name"] for key in parsed["bone_keys"]}),
                 min(key["frame"] for key in parsed["bone_keys"]),
                 max(key["frame"] for key in parsed["bone_keys"]),
                 len(non_canonical), runs_of(parsed["bone_keys"])))
        print("[t55b] shrinkable-tail：末帧 %d 上的骨键 = %r；形态键帧 = %r；IK 帧 = %r"
              % (before, [key["name"] for key in parsed["bone_keys"] if key["frame"] == before],
                 [key["frame"] for key in parsed["morph_keys"]], [key["frame"] for key in parsed["ik_keys"]]))
        print("[t55b] shrinkable-tail：★ 活范围（删末帧骨键之前 -> 之后）= %d -> %d ★" % (before, after))

    def test_the_carrier_model_owns_the_track_names(self):
        """载体 = content-rich 的 PMX：骨名必须是它的**原名**（VMD 按原名匹配）。

        为什么这条重要：这份动作是要拿**入库的完整人物模型**（.dsh/tda/miku.pmx）跑的（票 17/20/33/36
        都走 require_miku），骨名不在那份模型里的话，编辑算子会**点名拒绝**（票 32 的 RefusalTest）。
        所以这里的骨名一律用标准骨架名。
        """
        pmx = fb.pmx(read(SHRINKABLE_CARRIER_PMX))
        names = {bone["name"] for bone in pmx["bones"]}
        for key in self.parsed["bone_keys"]:
            try:
                semantic = key["record"][:15].split(b"\x00")[0].decode("cp932")
            except UnicodeDecodeError:
                continue                     # 名字段非法的那两条：它们本来就不指向任何骨
            self.assertIn(semantic, names,
                          "shrinkable-tail.vmd 里的骨名 %r 不是载体 PMX 的原名" % (semantic,))


class ShrinkableTailReverseProofTest(unittest.TestCase):
    """★ 反证 D ★：把 IK 的关关键从 610 挪回**末帧** 620（内存副本）⇒「活范围可收缩」必须红。

    这条反证把「样机的形状」与「它撑起的判据」焊在一起：末帧上多一条别的段的键，范围就收不小 ——
    这正是票 51 里那 8 个模块的判据当初没能落在库内字节上的原因。
    """

    def _with_ik_key_moved_to_the_last_frame(self):
        """把 IK 段的关关键（610）改成 **620**（只改那 4 个字节，文件长度不变）。"""
        raw = read(SHRINKABLE_VMD)
        parsed = fb.vmd(raw)
        offset = parsed["bone_end"]
        offset += 4 + len(parsed["morph_keys"]) * fb.VMD_MORPH_STRIDE
        offset += 4 + len(parsed["camera_keys"]) * fb.VMD_CAMERA_STRIDE
        offset += 4 + parsed["light_keys"] * fb.VMD_LIGHT_STRIDE
        offset += 4 + parsed["self_shadow_keys"] * fb.VMD_SELF_SHADOW_STRIDE
        count = int.from_bytes(raw[offset:offset + 4], "little")
        offset += 4
        moved = None
        mutated = bytearray(raw)
        for _ in range(count):
            frame = int.from_bytes(raw[offset:offset + 4], "little")
            entries = int.from_bytes(raw[offset + 5:offset + 9], "little")
            if frame == SHRINKABLE_IK_FRAMES[-1]:
                moved = offset
                struct.pack_into("<I", mutated, offset, SHRINKABLE_LAST_FRAME)
            offset += 9 + entries * fb.VMD_IK_ENABLE_STRIDE
        self.assertIsNotNone(moved, "副本里没找到帧 %d 的 IK 记录" % SHRINKABLE_IK_FRAMES[-1])
        return raw, bytes(mutated)

    def test_the_pristine_copy_is_clean(self):
        self.assertEqual([], shrinkable_tail_problems(fb.vmd(read(SHRINKABLE_VMD))),
                         "先决条件：仓库里那份必须干净")

    def test_reverse_proof_d_the_ik_key_back_on_the_last_frame(self):
        raw, mutated = self._with_ik_key_moved_to_the_last_frame()
        self.assertNotEqual(mutated, raw, "副本没被改动 —— 这条反证什么都没测")
        copy = fb.vmd(mutated)
        self.assertEqual(copy["end"], copy["size"], "改过之后的副本自己就不完整了")
        before, after = tail_range_after_deleting_the_last_frame(copy)
        self.assertEqual((before, after), (SHRINKABLE_LAST_FRAME, SHRINKABLE_LAST_FRAME),
                         "把 IK 关键挪回末帧之后活范围还是收缩了 —— 这条反证没有分量")
        problems = shrinkable_tail_problems(copy)
        self.assertTrue(problems, "IK 关键挪回末帧了，判据却没红 —— 「活范围可收缩」这句话是空的")
        joined = " ".join(problems)
        print("[t55b] 反证 D（IK 关关键 610 -> 620）红：%s" % joined)
        self.assertIn("活范围收不小", joined)


if __name__ == "__main__":
    unittest.main(verbosity=2)
