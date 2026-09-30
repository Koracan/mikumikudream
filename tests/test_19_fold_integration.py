#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 19 的 ③：目标编辑 -> **整段折叠** -> 三生产者判据（本文件 = 能在套件里跑的那部分）。

★ 分工（照票 10 的惯例）★：`tools/blender_motion_check.bat` 那条**手工验收**不在本文件里跑
（`tests/test_10_whole_motion_fold.py:27-28` 就是这么定的）；本文件跑**不需要 Blender** 的那三条，
它们照样有牙 —— 反证（稀疏 + fold off）在本文件里**必须红**。

配方（票 10 的 whole_motion_pipeline，复用不复制）：fk_to_ik -> ik_takeover --frames all ->
ik_takeover --frame 12 --goal 0.8,0.45,0 -> collapse --pmx_ik_fold on。

判据 A（字节/稠密）/ B（重放）/ C（差分：**除被编辑帧外**产物与「同管线、无编辑」基线逐位相同）。
★ 两条**基线不许合并**：**B3** `ik-toggle-off-nocam.vmd` = 这台**仪器**对这份样机的底噪（资格由结构证明）；
**B4** = 同管线 + 快照目标（无编辑）= 「**这次编辑**增加了什么」（现建，实测 eps=0）。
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

CLI = os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")
SOURCE = os.path.join(FIXTURES, "single-leg-ik.vmd")
TOGGLE_OFF = os.path.join(FIXTURES, "ik-toggle-off-nocam.vmd")
TMP = os.path.join(ROOT, "build", "test-tmp", "t19-fold")
GOAL = "0.8,0.45,0"
EDITED_FRAME = 12
HIP, KNEE, ANKLE = "左足", "左ひざ", "左足首"
IK_BONE = "左足ＩＫ"


def parse_vmd(path):
    """零依赖解析 VMD（骨 / 相机计数 / IK 段）。IK 段布局用「正好吃到文件尾」验证出来。"""
    with open(path, "rb") as handle:
        data = handle.read()
    offset = 50
    bone_count = struct.unpack_from("<I", data, offset)[0]
    offset += 4
    bones = []
    for _ in range(bone_count):
        name = data[offset:offset + 15].split(bytes([0]))[0].decode("cp932", "replace")
        frame = struct.unpack_from("<I", data, offset + 15)[0]
        translate = struct.unpack_from("<3f", data, offset + 19)
        rotate = struct.unpack_from("<4f", data, offset + 31)
        bones.append((name, frame, translate, rotate))
        offset += 111
    morph_count = struct.unpack_from("<I", data, offset)[0]
    offset += 4 + morph_count * 23
    camera_count = struct.unpack_from("<I", data, offset)[0]
    offset += 4 + camera_count * 61
    light_count = struct.unpack_from("<I", data, offset)[0]
    offset += 4 + light_count * 28
    tail = data[offset:]
    ik = None
    for skip in range(0, 10):
        cursor = skip
        try:
            count = struct.unpack_from("<I", tail, cursor)[0]
            cursor += 4
            records = []
            for _ in range(count):
                frame = struct.unpack_from("<I", tail, cursor)[0]
                cursor += 5
                entries = struct.unpack_from("<I", tail, cursor)[0]
                cursor += 4
                pairs = []
                for _ in range(entries):
                    bone = tail[cursor:cursor + 20].split(bytes([0]))[0].decode("cp932", "replace")
                    cursor += 20
                    pairs.append((bone, tail[cursor]))
                    cursor += 1
                records.append((frame, pairs))
            if cursor == len(tail):
                ik = records
                break
        except Exception:
            pass
    if ik is None:
        raise AssertionError("定位不到 %s 的 IK 段" % path)
    return {"bones": bones, "camera_keys": camera_count, "ik": ik, "size": len(data),
            "sha256": hashing.sha256_bytes(data)}


def tracks_of(parsed):
    out = {}
    for name, frame, translate, rotate in parsed["bones"]:
        out.setdefault(name, []).append((frame, translate, rotate))
    return {name: sorted(entries) for name, entries in out.items()}


def ik_state(parsed, bone):
    state = {}
    for frame, pairs in parsed["ik"]:
        for name, enabled in pairs:
            if name == bone:
                state[frame] = enabled
    return state


def need_cli():
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("缺 %s；补：cmd //c tools\\build.bat" % CLI)


def run_cli(*argv):
    need_cli()
    proc = subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=600, cwd=ROOT)
    if proc.returncode != 0:
        raise AssertionError(" | ".join(argv) + " 失败：" + proc.stdout + proc.stderr)
    return proc


def build_product(tag, frames_all, goal, fold):
    graph = os.path.join(TMP, tag + ".ikgraph")
    product = os.path.join(TMP, tag + ".vmd")
    run_cli("fk_to_ik", "--model", MODEL, "--motion", SOURCE, "--chain", HIP + "," + KNEE,
            "--end", ANKLE, "--bindings", graph)
    if frames_all:
        run_cli("ik_takeover", "--model", MODEL, "--bindings", graph, "--motion", SOURCE, "--frames", "all")
    if goal is not None:
        run_cli("ik_takeover", "--model", MODEL, "--bindings", graph, "--frame", str(EDITED_FRAME),
                "--goal", goal)
    run_cli("collapse", "--model", MODEL, "--motion", SOURCE, "--bindings", graph, "--output",
            product, "--pmx_ik_fold", "on" if fold else "off")
    return product


def replay(motion, tag):
    out = os.path.join(TMP, tag + ".jsonl")
    run_cli("dump_bones", "--model", MODEL, "--motion", motion, "--start", "0", "--end", "30",
            "--output", out, "--format", "json")
    frames = {}
    with open(out, encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            row = json.loads(line)
            frames[(row["frame"], row["bone"])] = row["m"]
    return frames


def position(matrix):
    return (matrix[3], matrix[7], matrix[11])


def distance(a, b):
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def worst_position_delta(left, right, frames):
    worst = 0.0
    where = None
    for frame in frames:
        for key, matrix in left.items():
            if key[0] != frame:
                continue
            other = right.get(key)
            if other is None:
                continue
            delta = distance(position(matrix), position(other))
            if delta > worst:
                worst = delta
                where = key
    return worst, where


_CACHE = {}


def products():
    if not _CACHE:
        os.makedirs(TMP, exist_ok=True)
        _CACHE["p1"] = build_product("p1", True, GOAL, True)      # 本票的产物
        _CACHE["p2"] = build_product("p2", False, GOAL, False)    # 反证：稀疏 + 不折
        _CACHE["b4"] = build_product("b4", True, None, True)      # B4：同管线、无编辑
    return _CACHE


def bake_product():
    if "bake" not in _CACHE:
        out = os.path.join(TMP, "bake")
        run_cli("bake", "--model", MODEL, "--motion", SOURCE, "--output-dir", out,
                "--physics", "off", "--profile", "none")
        names = [n for n in os.listdir(out) if n.endswith(".vmd")]
        if len(names) != 1:
            raise AssertionError("bake 应当正好写一份 VMD，实到 %r" % names)
        _CACHE["bake"] = os.path.join(out, names[0])
    return _CACHE["bake"]


class ByteLevelTest(unittest.TestCase):
    """判据 A：产物的**字节**说的是什么（我的解析器读，零依赖）。"""

    def test_the_fold_turns_the_models_own_ik_off_over_the_whole_motion(self):
        source = ik_state(parse_vmd(SOURCE), IK_BONE)
        self.assertEqual(source, {0: 0, 15: 1, 30: 0},
                         "源动作的 IK 开关不是 关/开/关 ⇒ 下面的判据没有判别力")
        product = ik_state(parse_vmd(products()["p1"]), IK_BONE)
        self.assertEqual(product, {0: 0, 15: 0, 30: 0},
                         "产物里那条 IK 的开关应当被整段关掉（源在帧 15 是开）")

    def test_the_link_tracks_are_dense_over_the_whole_motion(self):
        tracks = tracks_of(parse_vmd(products()["p1"]))
        for bone in (HIP, KNEE):
            frames = sorted(frame for frame, _, _ in tracks.get(bone, []))
            self.assertEqual(frames, list(range(0, 31)), "%s 的轨不是 0..30 逐帧稠密" % bone)
        self.assertEqual(len(tracks[IK_BONE]), 2, "IK 骨自己不该被折叠加键（它只承载让位记录）")

    def test_collapse_carries_the_camera_section_but_bake_does_not(self):
        """「消费者无关」这句只对 bake 的产物成立（collapse 带 camera_keys=3 ⇒ ADR-0004:18-20）。"""
        self.assertEqual(parse_vmd(products()["p1"])["camera_keys"], 3)
        self.assertEqual(parse_vmd(bake_product())["camera_keys"], 0)


class ReplayTest(unittest.TestCase):
    """判据 B/C：我们的求值器重放产物，逐帧逐骨对源动作与命令行目标。"""

    def test_untouched_frames_match_the_source_and_the_edited_frame_lands_on_the_goal(self):
        source = replay(SOURCE, "src")
        product = replay(products()["p1"], "p1")
        untouched = [f for f in range(0, 31) if f != EDITED_FRAME]
        worst, where = worst_position_delta(source, product, untouched)
        self.assertLess(worst, 1e-6, "未触碰帧漂移 %.9g at %s" % (worst, where))
        goal = tuple(float(v) for v in GOAL.split(","))
        delta = distance(position(product[(EDITED_FRAME, ANKLE)]), goal)
        self.assertLess(delta, 1e-5, "帧 %d 的末端离命令行目标 %.9g" % (EDITED_FRAME, delta))
        moved = distance(position(source[(EDITED_FRAME, ANKLE)]), position(product[(EDITED_FRAME, ANKLE)]))
        self.assertGreater(moved, 1e-3, "帧 %d 的末端几乎没动（%.9g）⇒ 这条编辑没有判别力" % (EDITED_FRAME, moved))

    def test_outside_the_edited_frame_the_product_is_bit_identical_to_the_no_edit_pipeline(self):
        """判据 C 的强表述：**除被编辑帧外逐位相同**（Blender 侧实测 182/186 的同一句话）。"""
        baseline = replay(products()["b4"], "b4")
        product = replay(products()["p1"], "p1")
        differ = sorted(key for key in product if product[key] != baseline.get(key))
        self.assertTrue(differ, "产物与无编辑基线一模一样 ⇒ 这次编辑什么都没做（没有判别力）")
        frames = sorted({key[0] for key in differ})
        self.assertEqual(frames, [EDITED_FRAME], "除帧 %d 外还有别的帧不同：%s" % (EDITED_FRAME, frames))


class CounterProofTest(unittest.TestCase):
    """反证：票 08 那条路（只接管帧 12 + fold off）必须**红**。"""

    def test_the_sparse_recipe_without_the_fold_drifts(self):
        source = replay(SOURCE, "src-counter")
        product = replay(products()["p2"], "p2")
        untouched = [f for f in range(0, 31) if f != EDITED_FRAME]
        worst, where = worst_position_delta(source, product, untouched)
        self.assertGreater(worst, 0.1, "反证没有红（未触碰帧只漂了 %.9g at %s）⇒ 判据没有牙" % (worst, where))
        tracks = tracks_of(parse_vmd(products()["p2"]))
        frames = sorted(frame for frame, _, _ in tracks[KNEE])
        self.assertNotEqual(frames, list(range(0, 31)), "反证的链节轨也稠密了 ⇒ 这不是票 08 的行为")


class BaselineEligibilityTest(unittest.TestCase):
    """两条基线的**资格**：B3 管仪器的底噪，B4 管这次编辑增加了什么 —— 不许合并。"""

    def test_the_instrument_baseline_is_the_same_curves_with_the_ik_off(self):
        """B3 = 与源动作**骨记录逐位相同**、IK 全关、camera_keys=0 ⇒ 同一台仪器、同一套曲线、没有折叠。"""
        source = parse_vmd(SOURCE)
        baseline = parse_vmd(TOGGLE_OFF)
        self.assertEqual(baseline["bones"], source["bones"],
                         "B3 与源动作的骨记录不是逐位相同 ⇒ 它不是同一套曲线，不能当仪器基线")
        self.assertEqual(ik_state(baseline, IK_BONE), {0: 0, 15: 0, 30: 0}, "B3 的 IK 不是全程关")
        self.assertEqual(baseline["camera_keys"], 0, "B3 带相机段 ⇒ 它自己就踩 ADR-0004:18-20 那条纪律")

    def test_the_no_edit_baseline_has_the_same_shape_as_the_edited_product(self):
        """B4 = 同管线、同形状（稠密链节轨 + IK 全关），与产物只差帧 12 那一次目标。"""
        product = parse_vmd(products()["p1"])
        baseline = parse_vmd(products()["b4"])
        self.assertEqual(ik_state(baseline, IK_BONE), ik_state(product, IK_BONE))
        # 只比**形状**（帧集合），不比键值 —— 两者的帧 12 键值本来就该不同（那正是这次编辑）
        self.assertEqual([f for f, _, _ in tracks_of(baseline)[KNEE]],
                         [f for f, _, _ in tracks_of(product)[KNEE]])


if __name__ == "__main__":
    unittest.main()
