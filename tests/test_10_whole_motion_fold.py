#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 10（整段动作批量转换与导出塌陷）的 CLI 缝测试。

票面的四条验收各自对应一个类：
  * WholeMotionConversionTest  「一条命令把整段动作转成约束驱动」= ik_takeover --frames all（票 10 的第一条）
  * WholeMotionFoldTest        导出塌陷成**纯 FK**：未接管的帧在**姿势层面**逐帧等于源动作（用户故事 2 的
                               整段形态），模型自带 IK 在整段上 off，改一帧的目标只改那一帧
  * PureFkDisclosureTest       ADR-0010 的零开销：产物里那几类**非骨键**的东西，消费者不解算它会发生什么
                               —— 每一类都给机器判据（IK 记录：源里 on 的帧上折叠是不动点、源里 off 的帧上
                               让位是承重的）
  * CounterProofTest           ★ 会失败的那条 ★ 把 IK 让位/折叠拆掉（--pmx_ik_fold off = 票 08 的行为）
                               ⇒ WholeMotionFoldTest 用的**同一个**比对 helper 必须红，并点名哪根骨、差多少
  * CounterProofIsSparseOnlyTest  ★ tech lead 复核要求的区别 ★ --pmx_ik_fold off 只在**没把整段**标成
                                接管的图上才是反证（--frames all 时它 inert：那一格不能失败，也就不是证据）
  * PmxStaysUntouchedTest      **不写回 PMX**：整条流水线在**只读**的 PMX 副本上照样 rc=0，sha256 前后不变；
                               反证：对那份副本写一个字节确实会失败（判据不是空的）
  * HarnessBatchHygieneTest    ★ 真缺陷的钉子 ★ tools/blender_motion_check.bat 的 echo 行里出现 cmd
                               元字符（'->' 被当成重定向：吞掉 compare 横幅 + 在调用者目录里造文件）
  * BaselineNotRelaxedTest     判据不许放宽：没有接管时仍然与源文件**逐字节**相同；基线检查在折叠模式下
                               照样先拒不可复现的源文件；--pmx_ik_fold 的坏值被拒

缝只有 CLI（subprocess 跑 mmdm + 本文件**独立**解析 VMD 的字节 / 读 dump_bones 的 JSONL）。所有数字都从
资产与自己跑出来的产物上量，期望值不来自被测实现：源姿态来自**源动作**（dump_bones 跑它），
目标来自**用户给的命令行参数**，只读 PMX 的 sha256 来自文件本身。

Blender + mmd_tools 的离线验收（本文件不跑，见报告的原始输出）：
    cmd //c "tools\\blender_motion_check.bat" assets\\fixtures\\single-leg-ik.pmx <out.vmd> 0 30
"""
import io
import json
import math
import os
import re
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

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
TMP = os.path.join(ROOT, "build", "test-tmp", "whole-motion")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")

LEG_MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")
LEG_MOTION = os.path.join(FIXTURES, "single-leg-ik.vmd")            # 模型自带 IK: 帧 0 关 / 15 开 / 30 关
TOGGLE_ON_MOTION = os.path.join(FIXTURES, "ik-toggle-on-nocam.vmd")  # 模型自带 IK: 全程开
TOGGLE_OFF_MOTION = os.path.join(FIXTURES, "ik-toggle-off-nocam.vmd")  # 模型自带 IK: 全程关
APPEND_MODEL = os.path.join(FIXTURES, "append-chain.pmx")

HIP, KNEE, ANKLE, TOE, IK_BONE = 1, 2, 3, 4, 5
HIP_NAME, KNEE_NAME, ANKLE_NAME, TOE_NAME, IK_NAME = "左足", "左ひざ", "左足首", "左つま先", "左足ＩＫ"
LEG_CHAIN, LEG_END = "hip,knee", "ankle"
GOAL_MOVED = "0.8,0.45,0"

# 姿势比对的容差（MMD 单位 / 度）。实测（本文件打印）：折叠模式下未接管帧的最大偏差 ~3e-07 单位、
# ~5e-05 度（VMD 的 float32 键 + 四元数往返的余量），而反证那一侧的偏差是 0.564 单位 / 94.67 度 ——
# 两者差 3 个数量级以上，这条线抓得住。
TOL_POSITION = 1.0e-4
TOL_ROTATION_DEGREES = 1.0e-3
# 反证的判据（量出来的数字，写死在断言里：不再"大概很大"）。
LEGACY_DRIFT_UNITS = 0.564432408
LEGACY_DRIFT_DEGREES = 94.6731237
LEGACY_DRIFT_BONE = "左つま先"
LEGACY_DRIFT_ROT_BONE = "左ひざ"
LEGACY_DRIFT_FRAME = 0


def ensure_tmp():
    os.makedirs(TMP, exist_ok=True)


def tmp_path(name):
    ensure_tmp()
    return os.path.join(TMP, name)


def run_mmdm(*argv, timeout=600, cwd=ROOT):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=cwd)


sha256_file = hashing.sha256_file   # 唯一实现在 tools/hashing.py（只算字节；ADR-0016）


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def convert(model, motion, bindings, *extra):
    return run_mmdm("fk_to_ik", "--model", model, "--motion", motion, "--chain", LEG_CHAIN,
                    "--end", LEG_END, "--bindings", bindings, *extra)


def take_over(model, bindings, *argv):
    return run_mmdm("ik_takeover", "--model", model, "--bindings", bindings, *argv)


def collapse(model, motion, output, *argv):
    return run_mmdm("collapse", "--model", model, "--motion", motion, "--output", output, *argv)


# ---------------------------------------------------------------- VMD 的**独立**解析（测试自用）
#
# 布局来源：src/io/vmd_file.h / src/io/vmd_reader.cpp。本文件只用它做被测程序管不着的事：
# ① 数 IK 段有哪几帧、每帧每根骨的开关；② 把 IK 段整个删掉（"消费者完全不解算 IK 段"的那条重放路）。

VMD_BONE_STRIDE = 111


def vmd_name(text):
    return text.encode("cp932")[:15].ljust(15, b"\x00")


def write_vmd(path, model_name, bone_keys=(), ik_keys=(), ik_visible=1):
    """只写骨键 + IK 段（其余段 0 键）。ik_visible = 表示枠记录里那个字节（票 25 的反证旋钮）。"""
    ensure_tmp()
    out = bytearray()
    out += b"Vocaloid Motion Data 0002".ljust(30, b"\x00")
    out += model_name.encode("cp932")[:20].ljust(20, b"\x00")
    out += struct.pack("<I", len(bone_keys))
    for name, frame, position, quat in bone_keys:
        out += vmd_name(name)
        out += struct.pack("<I", frame)
        out += struct.pack("<3f", *position)
        out += struct.pack("<4f", *quat)
        out += bytes(64)
    out += struct.pack("<I", 0)          # morph
    for _ in range(3):                    # camera / light / self shadow
        out += struct.pack("<I", 0)
    out += struct.pack("<I", len(ik_keys))
    for frame, states in ik_keys:
        out += struct.pack("<IBi", frame, ik_visible, len(states))
        for name, enabled in states:
            out += vmd_name(name).ljust(20, b"\x00")
            out += struct.pack("<B", 1 if enabled else 0)
    with open(path, "wb") as handle:
        handle.write(bytes(out))
    return path


def vmd_ik_section_offset(data):
    """返回 IK 段**键数那个 u32**的偏移（前面各段按布局扫过去）。"""
    offset = 50
    bone_count, = struct.unpack_from("<I", data, offset)
    offset += 4 + bone_count * VMD_BONE_STRIDE
    morph_count, = struct.unpack_from("<I", data, offset)
    offset += 4 + morph_count * 23
    camera_count, = struct.unpack_from("<I", data, offset)
    offset += 4 + camera_count * 61
    light_count, = struct.unpack_from("<I", data, offset)
    offset += 4 + light_count * 28
    self_shadow_count, = struct.unpack_from("<I", data, offset)
    offset += 4 + self_shadow_count * 6
    return offset


def parse_vmd_ik(path):
    """IK 段：逐帧的 {骨名: enabled}（外加文件大小与尾部字节），独立于被测程序。"""
    data = read_bytes(path)
    offset = vmd_ik_section_offset(data)
    ik_count, = struct.unpack_from("<I", data, offset)
    offset += 4
    records = []
    for _ in range(ik_count):
        frame, visible, states = struct.unpack_from("<IBi", data, offset)
        offset += 9
        entries = {}
        for _ in range(states):
            name = data[offset:offset + 20].split(b"\x00")[0].decode("cp932", "replace")
            entries[name] = data[offset + 20] != 0
            offset += 21
        records.append({"frame": frame, "visible": visible, "entries": entries})
    return {"size": len(data), "records": records, "tail": data[offset:]}


def strip_ik_section(path, out_path):
    """把 IK 段整段删掉（键数写 0）——"消费者一个 IK 记录都不解算"的那条重放路。

    骨段与其余段**逐字节原样**（只动 IK 段的键数），所以这条重放路与产物唯一的差别就是
    "模型自带 IK 是活的"。"""
    data = read_bytes(path)
    offset = vmd_ik_section_offset(data)
    inner = bytearray(data)
    inner[offset:offset + 4] = struct.pack("<I", 0)
    with open(out_path, "wb") as handle:
        handle.write(bytes(inner[:offset + 4]))
    return out_path


def ik_state_at(records, bone_name, frame):
    """动作采样对 IK 开关的口径（motion_sampler.h）：取帧号 <= frame 的最后一个键；
    早于第一个键时取第一个键的值；一个键都没提这根骨时**默认开**。"""
    relevant = [entry for entry in records if bone_name in entry["entries"]]
    if not relevant:
        return True
    best = None
    for entry in relevant:
        if entry["frame"] <= frame:
            if best is None or entry["frame"] > best["frame"]:
                best = entry
    if best is None:
        best = min(relevant, key=lambda entry: entry["frame"])
    return best["entries"][bone_name]


# ---------------------------------------------------------------- 姿态比对

def dump_world(model, motion, tag, start=0, end=30):
    """{(frame, bone_name): 16 个 float 的行主序世界矩阵}（dump_bones 的 JSONL）。"""
    ensure_tmp()
    out = tmp_path(tag + ".jsonl")
    proc = run_mmdm("dump_bones", "--model", model, "--motion", motion, "--start", str(start),
                    "--end", str(end), "--output", out, "--format", "json")
    if proc.returncode != 0:
        raise AssertionError("dump_bones failed: %s%s" % (proc.stdout, proc.stderr))
    rows = {}
    for line in open(out, encoding="utf-8"):
        row = json.loads(line)
        rows[(row["frame"], row["bone"])] = row["m"]
    return rows


def quat_from_matrix(m):
    trace = m[0] + m[5] + m[10]
    if trace > 0.0:
        s = math.sqrt(trace + 1.0) * 2.0
        q = ((m[9] - m[6]) / s, (m[2] - m[8]) / s, (m[4] - m[1]) / s, 0.25 * s)
    elif m[0] > m[5] and m[0] > m[10]:
        s = math.sqrt(1.0 + m[0] - m[5] - m[10]) * 2.0
        q = (0.25 * s, (m[1] + m[4]) / s, (m[2] + m[8]) / s, (m[9] - m[6]) / s)
    elif m[5] > m[10]:
        s = math.sqrt(1.0 + m[5] - m[0] - m[10]) * 2.0
        q = ((m[1] + m[4]) / s, 0.25 * s, (m[6] + m[9]) / s, (m[2] + m[8]) / s)
    else:
        s = math.sqrt(1.0 + m[10] - m[0] - m[5]) * 2.0
        q = ((m[2] + m[8]) / s, (m[6] + m[9]) / s, 0.25 * s, (m[4] - m[1]) / s)
    norm = math.sqrt(sum(value * value for value in q))
    return tuple(value / norm for value in q)


def rotation_degrees(a, b):
    """两个四元数之间的测地角（度）。**不用** 2*acos(|dot|)：dot 在 1 附近时 float32 噪声会被
    acos 放大（src/eval/ik_pose.h 里有同一条说明）。用 atan2(|sin|, cos) 再乘 2（四元数空间 ->
    旋转空间），与矩阵迹公式交叉验证过：94.6731237 度两边一致。"""
    dot = sum(a[i] * b[i] for i in range(4))
    if dot < 0.0:
        dot = -dot
    sin_q = math.sqrt(max(0.0, 1.0 - dot * dot))
    return math.degrees(2.0 * math.atan2(sin_q, dot))


def world_position(m):
    return (m[3], m[7], m[11])


def compare_poses(before, after, label, skip_frames=()):
    """逐帧逐骨比对两份 dump_world。返回 (worst_pos, worst_rot_deg, worst_pos_at, worst_rot_at)。

    skip_frames：被接管的帧**本来就要变**（用户改过那一帧的目标），比对时把它们排除掉。"""
    skip = set(skip_frames)
    worst_pos = (0.0, None, None)
    worst_rot = (0.0, None, None)
    for key in sorted(set(before) | set(after)):
        if key not in before or key not in after:
            raise AssertionError("%s：两份 dump 的键不同 %s" % (label, key))
        frame, bone = key
        if frame in skip:
            continue
        delta = math.dist(world_position(before[key]), world_position(after[key]))
        angle = rotation_degrees(quat_from_matrix(before[key]), quat_from_matrix(after[key]))
        if delta > worst_pos[0]:
            worst_pos = (delta, frame, bone)
        if angle > worst_rot[0]:
            worst_rot = (angle, frame, bone)
        if delta > TOL_POSITION or angle > TOL_ROTATION_DEGREES:
            print("   %s frame=%d bone=%s position_delta=%.9g rotation_delta=%.9g deg"
                  % (label, frame, bone, delta, angle))
    print("   WORST %s position=%.9g (frame=%s bone=%s) rotation=%.9g deg (frame=%s bone=%s)"
          % (label, worst_pos[0], worst_pos[1], worst_pos[2], worst_rot[0], worst_rot[1], worst_rot[2]))
    return worst_pos, worst_rot


def changed_frames(before, after, tol_position=TOL_POSITION, tol_degrees=TOL_ROTATION_DEGREES):
    """姿势**超出容差**的帧号（不是「字节不同」：VMD 的 float32 键与四元数往返会带来 ~1e-7 的余量，
    逐位比较会把 5 个帧的末位差当成「姿势变了」，那是个假的判据）。"""
    moved = set()
    for (frame, _bone) in before:
        delta = math.dist(world_position(before[(frame, _bone)]), world_position(after[(frame, _bone)]))
        angle = rotation_degrees(quat_from_matrix(before[(frame, _bone)]),
                                 quat_from_matrix(after[(frame, _bone)]))
        if delta > tol_position or angle > tol_degrees:
            moved.add(frame)
    return sorted(moved)


def selfcheck(stdout):
    match = re.search(r"collapse\.selfcheck: frames=(\d+) samples=(\d+) max_position_error=(\S+) "
                      r"max_rotation_error=(\S+)", stdout)
    if match is None:
        raise AssertionError("没有 collapse.selfcheck 行：%s" % stdout)
    return {"frames": int(match.group(1)), "samples": int(match.group(2)),
            "position": float(match.group(3)), "rotation": float(match.group(4))}


# ---------------------------------------------------------------- 流水线助手

def build_graph(tag, motion=LEG_MOTION, model=LEG_MODEL, *extra):
    graph = tmp_path(tag + ".ikgraph")
    proc = convert(model, motion, graph, *extra)
    if proc.returncode != 0:
        raise AssertionError("fk_to_ik failed: %s%s" % (proc.stdout, proc.stderr))
    return graph


def whole_motion_pipeline(tag, motion=LEG_MOTION, goal_frame=None, goal=None, *extra):
    """转换 -> --frames all（整段接管）-> [改一帧的目标] -> 塌陷。返回 (output, marks, proc)。"""
    graph = build_graph(tag, motion)
    marks = [take_over(LEG_MODEL, graph, "--motion", motion, "--frames", "all")]
    if goal_frame is not None:
        marks.append(take_over(LEG_MODEL, graph, "--frame", str(goal_frame), "--goal", goal))
    for mark in marks:
        if mark.returncode != 0:
            raise AssertionError("ik_takeover failed: %s%s" % (mark.stdout, mark.stderr))
    output = tmp_path(tag + ".vmd")
    proc = collapse(LEG_MODEL, motion, output, "--bindings", graph, *extra)
    return output, marks, proc


def single_frame_pipeline(tag, motion=LEG_MOTION, frame=12, *extra):
    """票 08 的场景（只接管一帧）：折叠模式下它也必须让其余帧保持源姿态。"""
    graph = build_graph(tag, motion)
    mark = take_over(LEG_MODEL, graph, "--frame", str(frame), "--goal", GOAL_MOVED)
    if mark.returncode != 0:
        raise AssertionError("ik_takeover failed: %s%s" % (mark.stdout, mark.stderr))
    output = tmp_path(tag + ".vmd")
    proc = collapse(LEG_MODEL, motion, output, "--bindings", graph, *extra)
    return output, proc


class MmdmTestCase(unittest.TestCase):
    """共同的前置：被测程序在。"""

    @classmethod
    def setUpClass(cls):
        if not os.path.exists(MMDM):
            raise unittest.SkipTest("mmdm.exe is missing: %s (build it with cmd //c \"tools\\build.bat\")" % MMDM)
        ensure_tmp()


# ---------------------------------------------------------------- 票面第一条：一条命令把整段转成约束驱动

class WholeMotionConversionTest(MmdmTestCase):
    """ik_takeover --frames all：把 [0..max_frame] 全标成接管（每一帧都能反复微调），一条命令。"""

    def test_frames_all_marks_every_frame_of_the_motion(self):
        graph = build_graph("all-frames")
        mark = take_over(LEG_MODEL, graph, "--motion", LEG_MOTION, "--frames", "all")
        self.assertEqual(mark.returncode, 0, mark.stdout + mark.stderr)
        self.assertIn("ik_takeover.all:", mark.stdout)
        text = open(graph, encoding="utf-8").read()
        marked = sorted(int(m.group(1)) for m in re.finditer(r"takeover\.\d+\.frame=(-?\d+)", text))
        print("ALL-FRAMES graph marks %d frame(s): %s" % (len(marked), marked))
        self.assertEqual(marked, list(range(0, 31)), "整段接管 = 0..max_frame 全标上")

    def test_frames_all_needs_a_motion(self):
        graph = build_graph("all-no-motion")
        mark = take_over(LEG_MODEL, graph, "--frames", "all")
        self.assertNotEqual(mark.returncode, 0, mark.stdout + mark.stderr)
        self.assertIn("--motion", mark.stdout)
        text = open(graph, encoding="utf-8").read()
        self.assertEqual(re.findall(r"takeover\.\d+\.frame=", text), [], "被拒时一个标记都不许写下")

    def test_frames_all_refuses_a_single_goal(self):
        graph = build_graph("all-with-goal")
        mark = take_over(LEG_MODEL, graph, "--motion", LEG_MOTION, "--frames", "all", "--goal", GOAL_MOVED)
        self.assertNotEqual(mark.returncode, 0, mark.stdout + mark.stderr)
        self.assertIn("--goal", mark.stdout)

    def test_frame_all_is_refused_by_the_single_frame_form(self):
        graph = build_graph("frame-all")
        mark = take_over(LEG_MODEL, graph, "--motion", LEG_MOTION, "--frame", "all")
        self.assertNotEqual(mark.returncode, 0, mark.stdout + mark.stderr)
        self.assertIn("--frame", mark.stdout)

    def test_frames_all_refuses_a_motion_without_a_single_keyframe(self):
        empty = write_vmd(tmp_path("empty-motion.vmd"), "左脚ＩＫ")
        graph = build_graph("all-empty")
        mark = take_over(LEG_MODEL, graph, "--motion", empty, "--frames", "all")
        self.assertNotEqual(mark.returncode, 0, mark.stdout + mark.stderr)
        self.assertIn("no bone, morph or camera tracks at all", mark.stdout)


# ---------------------------------------------------------------- 整段折叠：未接管的帧逐帧等于源姿态

class WholeMotionFoldTest(MmdmTestCase):
    """交付的 VMD 对消费者是**纯 FK**：模型自带 IK 不再改动被接管的链，其余帧的姿势逐帧不变。"""

    def test_a_single_frame_takeover_keeps_every_other_frame_at_the_source_pose(self):
        """票 08 的场景（只接管帧 12）+ 票 10 的折叠：其余帧**姿势**逐帧不变。

        反证见 CounterProofTest（同一份比对 helper 换成 --pmx_ik_fold off ⇒ 必须红）。"""
        output, proc = single_frame_pipeline("fold-single", LEG_MOTION)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        # ★ 承重的那条断言放最前面 ★：姿势的比对**先**判，日志行的检查放最后 —— 反证运行时要点名
        #   「哪根骨、差多少」，而不是先说「日志里少了一行」。
        source = dump_world(LEG_MODEL, LEG_MOTION, "fold-single-src")
        product = dump_world(LEG_MODEL, output, "fold-single-out")
        worst_pos, worst_rot = compare_poses(source, product, "fold-single", skip_frames=[12])
        self.assertLess(worst_pos[0], TOL_POSITION, proc.stdout)
        self.assertLess(worst_rot[0], TOL_ROTATION_DEGREES, proc.stdout)
        moved = changed_frames(source, product)
        print("FOLD single frame 12: frames whose POSE differs beyond tolerance = %s" % moved)
        self.assertEqual(moved, [12], "只接管了一帧 ⇒ 只有那一帧的姿势可以变")
        self.assertIn("collapse.pmx_ik.whole_motion:", proc.stdout)
        # 被接管的那一帧上目标真的被够到了（期望值 = 命令行给的点）
        goal = tuple(float(v) for v in GOAL_MOVED.split(","))
        reach = math.dist(world_position(product[(12, ANKLE_NAME)]), goal)
        print("FOLD single frame 12: effector to the given goal=%.9g" % reach)
        self.assertLess(reach, TOL_POSITION, proc.stdout)

    def test_the_whole_motion_reproduces_the_source_pose_at_every_frame(self):
        """整段接管（全部快照目标）= 一次"不移动任何东西"的编辑 ⇒ 产物逐帧等于源动作。"""
        output, marks, proc = whole_motion_pipeline("fold-whole-snapshot", LEG_MOTION)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        source = dump_world(LEG_MODEL, LEG_MOTION, "fold-whole-src")
        product = dump_world(LEG_MODEL, output, "fold-whole-out")
        worst_pos, worst_rot = compare_poses(source, product, "fold-whole-snapshot")
        self.assertLess(worst_pos[0], TOL_POSITION, proc.stdout)
        self.assertLess(worst_rot[0], TOL_ROTATION_DEGREES, proc.stdout)
        self.assertEqual(selfcheck(proc.stdout)["frames"], 31, proc.stdout)

    def test_a_source_with_the_ik_on_the_whole_time_is_folded_too(self):
        """模型自带 IK 全程开着（ik-toggle-on）：整段快照接管 ⇒ 产物逐帧等于源动作。"""
        output, marks, proc = whole_motion_pipeline("fold-whole-toggle-on", TOGGLE_ON_MOTION)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        source = dump_world(LEG_MODEL, TOGGLE_ON_MOTION, "fold-toggle-src")
        product = dump_world(LEG_MODEL, output, "fold-toggle-out")
        worst_pos, worst_rot = compare_poses(source, product, "fold-whole-toggle-on")
        self.assertLess(worst_pos[0], TOL_POSITION, proc.stdout)
        self.assertLess(worst_rot[0], TOL_ROTATION_DEGREES, proc.stdout)

    def test_one_goal_changes_exactly_that_frame_and_the_other_frames_keep_the_source_pose(self):
        output, marks, proc = whole_motion_pipeline("fold-whole-goal", LEG_MOTION,
                                                    goal_frame=12, goal=GOAL_MOVED)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        source = dump_world(LEG_MODEL, LEG_MOTION, "fold-goal-src")
        product = dump_world(LEG_MODEL, output, "fold-goal-out")
        moved = changed_frames(source, product)
        print("FOLD goal at frame 12: frames whose POSE differs beyond tolerance = %s" % moved)
        self.assertEqual(moved, [12])
        goal = tuple(float(v) for v in GOAL_MOVED.split(","))
        end_reach = math.dist(world_position(product[(12, ANKLE_NAME)]), goal)
        ik_reach = math.dist(world_position(product[(12, IK_NAME)]), goal)
        print("FOLD goal: effector(左足首) to goal=%.9g (the IK bone 左足ＩＫ to goal=%.9g)"
              % (end_reach, ik_reach))
        self.assertLess(end_reach, TOL_POSITION, proc.stdout)

    def test_the_models_own_ik_is_off_at_every_frame_of_the_product(self):
        """机器判据：产物里模型自带 IK 在 [0..max_frame] 上**每一帧**都是关的 ⇒ 消费者不会解算它。"""
        for tag, motion in (("off-all-leg", LEG_MOTION), ("off-all-toggle", TOGGLE_ON_MOTION)):
            output, marks, proc = whole_motion_pipeline(tag, motion)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            section = parse_vmd_ik(output)
            states = [ik_state_at(section["records"], IK_NAME, frame) for frame in range(0, 31)]
            print("PURE-FK %s: ik_frames=%d distinct states over 0..30=%s"
                  % (tag, len(section["records"]), sorted(set(states))))
            self.assertEqual(sorted(set(states)), [False], "整段都必须是 off（一次解算都不发生）")
            self.assertIn("is OFF over the whole motion", proc.stdout)

    def test_the_source_ik_records_are_kept_and_overridden_to_off(self):
        """源动作自己的 IK 记录帧**还在**（只把 on 改成 off）：帧号与记录数不变。"""
        output, marks, proc = whole_motion_pipeline("ik-override", LEG_MOTION)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        source = parse_vmd_ik(LEG_MOTION)
        product = parse_vmd_ik(output)
        self.assertEqual([r["frame"] for r in product["records"]], [r["frame"] for r in source["records"]])
        self.assertEqual([r["visible"] for r in product["records"]], [r["visible"] for r in source["records"]])
        print("IK-OVERRIDE source frames=%s states=%s | product frames=%s states=%s"
              % ([r["frame"] for r in source["records"]],
                 [r["entries"].get(IK_NAME) for r in source["records"]],
                 [r["frame"] for r in product["records"]],
                 [r["entries"].get(IK_NAME) for r in product["records"]]))
        self.assertEqual([r["entries"].get(IK_NAME) for r in source["records"]], [False, True, False])
        self.assertEqual([r["entries"].get(IK_NAME) for r in product["records"]], [False, False, False])

    def test_no_ik_record_is_added_when_the_source_says_off_the_whole_time(self):
        """源动作自己整段关着 ⇒ 让位不需要写任何东西（IK 段逐字节不变）。"""
        output, marks, proc = whole_motion_pipeline("ik-off-source", TOGGLE_OFF_MOTION)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        source = parse_vmd_ik(TOGGLE_OFF_MOTION)
        product = parse_vmd_ik(output)
        print("IK-OFF-SOURCE source records=%d product records=%d (identical=%s)"
              % (len(source["records"]), len(product["records"]), source["records"] == product["records"]))
        self.assertEqual(source["records"], product["records"], "整段 off 的源动作不需要改 IK 段")

    def test_collapsing_twice_with_the_fold_is_byte_identical(self):
        output, marks, proc = whole_motion_pipeline("fold-determinism", LEG_MOTION, goal_frame=12,
                                                    goal=GOAL_MOVED)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        first = read_bytes(output)
        second_out = tmp_path("fold-determinism-2.vmd")
        graph = tmp_path("fold-determinism.ikgraph")
        again = collapse(LEG_MODEL, LEG_MOTION, second_out, "--bindings", graph)
        self.assertEqual(again.returncode, 0, again.stdout + again.stderr)
        self.assertEqual(read_bytes(second_out), first, "同一份输入两次塌陷必须逐字节相同")
        print("FOLD determinism: %d bytes sha256=%s" % (len(first), sha256_file(output)))


# ---------------------------------------------------------------- 零开销披露（ADR-0010 / MUST 4）

class PureFkDisclosureTest(MmdmTestCase):
    """产物里有哪几类**非骨键**的东西？消费者**不解算**它们会发生什么？每一类一条机器判据。

    第 1 类：**IK 记录**（帧 0 一条 off + 源动作自己那几帧的 on 被改写成 off）。
      * 消费者按 VMD 规范解释它（MMD / mmd_tools 都解释；ADR-0004 的 2026-09-28 补记在真 MMD 上验过）
        ⇒ 模型自带 IK 在整段上都不解算，我们折进键里的姿态被原样播出来；
      * 消费者**完全不解算 IK 段**（本用例把 IK 段整段删掉 = 模型自带 IK 全程活着，即 internal_ik 的
        --pmx_ik on 那条路）⇒ 在**源动作里 IK 本来就开着**的帧上，折叠是不动点（键里写的就是那个解），
        姿态不变；在**源动作里 IK 关着**的帧上，那根 IK 会**真的解一遍**，姿态会变 —— 判据就是下面
        那两个断言（一个绿、一个红，红的那条量出数字）。
    """

    def test_the_ik_records_are_load_bearing_and_the_fold_is_a_fixed_point(self):
        output, marks, proc = whole_motion_pipeline("disclosure", LEG_MOTION)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        killed = strip_ik_section(output, tmp_path("disclosure-no-ik-section.vmd"))
        product = dump_world(LEG_MODEL, output, "disclosure-product")
        no_ik = dump_world(LEG_MODEL, killed, "disclosure-no-ik")

        section = parse_vmd_ik(LEG_MOTION)
        live = [f for f in range(0, 31) if ik_state_at(section["records"], IK_NAME, f)]
        idle = [f for f in range(0, 31) if not ik_state_at(section["records"], IK_NAME, f)]
        print("DISCLOSURE single-leg-ik.vmd: model IK live on %d frame(s) [%d..%d], off on %d frame(s) [%s]"
              % (len(live), live[0], live[-1], len(idle), ",".join(str(f) for f in idle)))
        self.assertTrue(live and idle, "这条判据要两个集合都非空")

        worst_live = max(math.dist(world_position(product[(f, ANKLE_NAME)]),
                                    world_position(no_ik[(f, ANKLE_NAME)])) for f in live)
        worst_idle = max(math.dist(world_position(product[(f, ANKLE_NAME)]),
                                    world_position(no_ik[(f, ANKLE_NAME)])) for f in idle)
        print("DISCLOSURE ankle delta when the consumer IGNORES the IK section: IK-live frames=%.9g "
              "(fixed point) | IK-idle frames=%.9g (the off record is load bearing)" % (worst_live, worst_idle))
        self.assertLess(worst_live, 1e-3, proc.stdout)
        self.assertGreater(worst_idle, 0.05, proc.stdout)


# ---------------------------------------------------------------- 反证：把让位/折叠拆掉必须红

class CounterProofTest(MmdmTestCase):
    """★ 票面第四条的会失败路径 ★：产物里出现"需要消费者解算 IK 才有意义"的东西 ⇒ 验收必须红。

    --pmx_ik_fold off = 票 08 的行为（只在接管帧写 off@f + f+1 还原、不折叠）。它让**同一个**比对
    helper 红，并且点名哪根骨、差多少。
    """

    def test_without_the_fold_the_untouched_frames_drift(self):
        output, proc = single_frame_pipeline("no-fold", LEG_MOTION, 12, "--pmx_ik_fold", "off")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("pmx_ik_fold=off", proc.stdout)
        # 旧自检（只看接管帧）在这里**是绿的** —— 这正是票 10 要闭合的洞：它看不见姿势漂了。
        check = selfcheck(proc.stdout)
        self.assertLess(check["position"], 1e-4, proc.stdout)
        self.assertEqual(check["frames"], 1, proc.stdout)
        source = dump_world(LEG_MODEL, LEG_MOTION, "no-fold-src")
        product = dump_world(LEG_MODEL, output, "no-fold-out")
        worst_pos, worst_rot = compare_poses(source, product, "no-fold")
        # ★ 这条断言就是 WholeMotionFoldTest 那条的**反面**：同一个 helper，换成 --pmx_ik_fold off ⇒ 红 ★
        self.assertGreater(worst_pos[0], 0.5, proc.stdout)
        self.assertGreater(worst_rot[0], 90.0, proc.stdout)
        self.assertEqual(worst_pos[2], LEGACY_DRIFT_BONE, "点名：漂得最狠的是这根骨")
        self.assertEqual(worst_pos[1], LEGACY_DRIFT_FRAME)
        self.assertAlmostEqual(worst_pos[0], LEGACY_DRIFT_UNITS, places=6,
                               msg="实测的漂移量变了：这条判据要么跟着更新、要么说明实现变了")
        self.assertAlmostEqual(worst_rot[0], LEGACY_DRIFT_DEGREES, places=4)
        print("COUNTER-PROOF (--pmx_ik_fold off, only frame 12 taken over): %s at frame %d drifts %.9g MMD "
              "units; %s rotates %.9g deg -- the old per-frame self check was GREEN here (%d frame checked)"
              % (worst_pos[2], worst_pos[1], worst_pos[0], LEGACY_DRIFT_ROT_BONE, worst_rot[0], check["frames"]))
        self.assertTrue(ik_state_at(parse_vmd_ik(output)["records"], IK_NAME, 20),
                        "票 08 的行为：接管帧之外 IK 保持源动作的样子（所以消费者会解算）")

    def test_the_counter_proof_knob_is_documented_and_typed(self):
        proc = run_mmdm("collapse", "--help")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("--pmx_ik_fold", proc.stdout)
        self.assertIn("COUNTER PROOF", proc.stdout)
        graph = build_graph("bad-fold-value")
        bad = collapse(LEG_MODEL, LEG_MOTION, tmp_path("bad-fold.vmd"), "--bindings", graph,
                       "--pmx_ik_fold", "maybe")
        self.assertNotEqual(bad.returncode, 0, bad.stdout + bad.stderr)
        self.assertIn("--pmx_ik_fold must be 'on' or 'off'", bad.stdout)


class CounterProofIsSparseOnlyTest(MmdmTestCase):
    """★ tech lead 复核（票 10 合并时）要求钉住的区别 ★：--pmx_ik_fold off **只在约束图没有把整段标成
    接管时**才是反证。

    他第一次复现时把反证产物建在 --frames all 的流上，在 Blender + mmd_tools 上与 fold-on **逐字节同结果**
    ⇒ "分辨不出来"。原因是那种配置下**整段让位由另一条路径完成**：每一帧都是接管帧 ⇒ 逐帧 off@f + f+1
    还原在整段上都成立（采样口径是"帧号 <= f 的最后一个键"），键也由解算路径逐帧稠密写出。⇒ 两种配置的
    语义都必须被钉住，否则下一个人会把"这个开关是死的"当成结论。
    """

    def test_with_the_whole_motion_taken_over_the_knob_is_inert_and_the_product_stays_correct(self):
        # 全位置参数：helper 的签名是 (tag, motion, goal_frame, goal, *extra)，关键字参数后面不能再跟位置参数
        output, marks, proc = whole_motion_pipeline("inert", LEG_MOTION, 12, GOAL_MOVED, "--pmx_ik_fold", "off")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("pmx_ik_fold=off", proc.stdout)
        # 机制：整段上没有一个帧是"模型自带 IK 开着"的（逐帧 off@f 在整段上成立）
        records = parse_vmd_ik(output)["records"]
        states = sorted({ik_state_at(records, IK_NAME, frame) for frame in range(0, 31)})
        print("INERT (--frames all + --pmx_ik_fold off): sampled IK state over 0..30 = %s, ik record frames = %s"
              % (states, sorted({entry["frame"] for entry in records})))
        self.assertEqual(states, [False], "整段都不解算那根模型自带 IK（所以消费者看到的还是纯 FK）")
        # 姿势：除被改的那一帧外逐帧等于源动作 ⇒ 消费者侧是对的 ⇒ 这个配置**不是**反证
        source = dump_world(LEG_MODEL, LEG_MOTION, "inert-src")
        product = dump_world(LEG_MODEL, output, "inert-out")
        worst_pos, worst_rot = compare_poses(source, product, "inert", skip_frames=[12])
        moved = changed_frames(source, product)
        print("INERT: frames whose POSE differs = %s; worst elsewhere position=%.9g units rotation=%.9g deg"
              % (moved, worst_pos[0], worst_rot[0]))
        self.assertEqual(moved, [12])
        self.assertLess(worst_pos[0], TOL_POSITION, proc.stdout)
        self.assertLess(worst_rot[0], TOL_ROTATION_DEGREES, proc.stdout)

    def test_the_same_knob_breaks_a_sparse_graph_and_this_is_the_regression_recipe(self):
        """反面（回归就用这条口径）：只接管一帧 + 同一个开关 ⇒ 整段漂，数字与 CounterProofTest 同源。"""
        output, proc = single_frame_pipeline("sparse-recipe", LEG_MOTION, 12, "--pmx_ik_fold", "off")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("pmx_ik_fold=off", proc.stdout)
        source = dump_world(LEG_MODEL, LEG_MOTION, "sparse-recipe-src")
        product = dump_world(LEG_MODEL, output, "sparse-recipe-out")
        worst_pos, worst_rot = compare_poses(source, product, "sparse-recipe")
        moved = changed_frames(source, product)
        print("SPARSE RECIPE (--frame 12 + --pmx_ik_fold off): %d frame(s) drift, worst = %s at frame %d "
              "position=%.9g units rotation=%.9g deg -- take over a FEW frames to regression this, never an "
              "'--frames all' graph" % (len(moved), worst_pos[2], worst_pos[1], worst_pos[0], worst_rot[0]))
        self.assertGreater(len(moved), 1, "只接管一帧却整段漂：这就是反证要用的配置")
        self.assertEqual(worst_pos[2], LEGACY_DRIFT_BONE, "点名漂得最狠的那根骨")
        self.assertAlmostEqual(worst_pos[0], LEGACY_DRIFT_UNITS, places=6)
        self.assertGreater(worst_rot[0], 90.0)


# ---------------------------------------------------------------- 不写回 PMX

class PmxStaysUntouchedTest(MmdmTestCase):
    """**PMX 是只读资产**（ADR-0010）：整条流水线前后 sha256 不变；连只读的 PMX 都不影响它 rc=0。

    反证：对那份只读副本写一个字节**确实会失败** —— 证明"只读"这条守卫不是空的（若哪天有代码去写 PMX，
    它会在同一处炸出来，而不是静默改掉用户的资产）。
    """

    def _read_only_copy(self, tag):
        ensure_tmp()
        copy = tmp_path(tag + ".pmx")
        if os.path.exists(copy):          # 上一次跑留下的只读副本：先解掉只读再删
            os.chmod(copy, 0o666)
            os.remove(copy)
        with open(LEG_MODEL, "rb") as src, open(copy, "wb") as dst:
            dst.write(src.read())
        os.chmod(copy, 0o444)
        return copy

    def test_the_whole_pipeline_leaves_a_read_only_pmx_byte_identical(self):
        model = self._read_only_copy("read-only-model")
        before = sha256_file(model)
        graph = tmp_path("read-only.ikgraph")
        steps = [
            convert(model, LEG_MOTION, graph),
            take_over(model, graph, "--motion", LEG_MOTION, "--frames", "all"),
            take_over(model, graph, "--frame", "12", "--goal", GOAL_MOVED),
        ]
        output = tmp_path("read-only-out.vmd")
        steps.append(collapse(model, LEG_MOTION, output, "--bindings", graph))
        for step in steps:
            self.assertEqual(step.returncode, 0, step.stdout + step.stderr)
        after = sha256_file(model)
        print("PMX read-only run: sha256 %s -> %s (unchanged=%s), product=%d bytes"
              % (before, after, before == after, os.path.getsize(output)))
        self.assertEqual(before, after, "整条流水线不许改 PMX 一个字节")
        # 反证：这份副本**真的**写不进去（否则上面那条断言是空的）
        with self.assertRaises(PermissionError):
            open(model, "wb")
        print("PMX read-only counter proof: opening it for writing raises PermissionError "
              "(so 'nobody wrote it' is not vacuous)")


# ---------------------------------------------------------------- 判据不许放宽

class BaselineNotRelaxedTest(MmdmTestCase):
    """collapse 的逐字节基线检查一个字不许动：折叠模式开不开都一样先验、照样拒。"""

    def test_zero_takeover_is_still_byte_identical_with_the_fold_default_on(self):
        cases = [("baseline-leg", LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END),
                 ("baseline-append", APPEND_MODEL, os.path.join(FIXTURES, "append-chain.vmd"),
                  "parent,rotate_child,move_child", "long_name")]
        for tag, model, source, chain, end in cases:
            graph = tmp_path(tag + ".ikgraph")
            output = tmp_path(tag + ".vmd")
            proc = run_mmdm("fk_to_ik", "--model", model, "--motion", source, "--chain", chain,
                            "--end", end, "--bindings", graph)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            run = collapse(model, source, output, "--bindings", graph)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            self.assertIn("collapse.baseline:", run.stdout)
            self.assertIn("identical=true", run.stdout)
            self.assertIn("collapse.takeover: frames=0", run.stdout)
            self.assertEqual(read_bytes(source), read_bytes(output), "%s：没有接管 ⇒ 逐字节相同" % tag)
            print("BASELINE %s: %d bytes byte-identical (fold default on, sha256=%s)"
                  % (tag, os.path.getsize(output), sha256_file(output)))

    def test_a_takeover_does_not_let_a_non_reproducible_source_through(self):
        """**判据没放宽** ⇒ 基线检查拒绝，**即使这次要接管几帧**。

        票 25 换了这条反证的形态（票 23 用的是**交错**轨道）：交错现在能逐字节交还了
        （BoneKeyframe::file_record，见 tests/test_25_interleaved_tracks.py）。装不下的是表示枠记录里
        **visible = 2**（内部只有 bool ⇒ 写回去只能是 0/1）。骨键仍然交错且**乱序**，用来证明
        「这次拒的不是交错」。
        """
        interleaved = write_vmd(tmp_path("interleaved-10.vmd"), "付与チェーン",
                                bone_keys=[("親", 0, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0)),
                                           ("abcd日本語ですテスト", 10, (0.0, 0.2, 0.0), (0.0, 0.0, 0.0, 1.0)),
                                           ("親", 20, (0.0, -1.0, 0.5), (0.258819, 0.0, 0.0, 0.965926))],
                                ik_keys=[(0, [("親", True)])], ik_visible=2)
        graph = tmp_path("interleaved-10.ikgraph")
        converted = run_mmdm("fk_to_ik", "--model", APPEND_MODEL, "--motion", interleaved,
                             "--chain", "parent,rotate_child", "--end", "long_name",
                             "--bindings", graph)
        self.assertEqual(converted.returncode, 0, converted.stdout + converted.stderr)
        self.assertEqual(take_over(APPEND_MODEL, graph, "--frames", "0-5").returncode, 0)
        output = tmp_path("interleaved-10-out.vmd")
        if os.path.exists(output):
            os.remove(output)
        proc = collapse(APPEND_MODEL, interleaved, output, "--bindings", graph)
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("collapse.source_not_reproducible", proc.stdout)
        self.assertFalse(os.path.exists(output))
        print("BASELINE guard with a takeover: refused (%s)" % proc.stdout.strip().splitlines()[-1][:140])



class HarnessBatchHygieneTest(MmdmTestCase):
    """★ tech lead 复核时抓到的**真缺陷**★：tools/blender_motion_check.bat 的 echo 行 + cmd 的元字符。

    那条（修之前的） echo [INFO] compare (world matrices -> deformation matrices, tolerance %TOL%) 里的
    '>' 被 cmd.exe 当成**重定向**：调用者的目录里冒出未跟踪文件 deformation（60 字节 = 那行被吞掉的
    文字），而那行 compare 消息**一个字都没打进日志**。两件事都不是"无害"：污染调用者目录，
    以及一条用户可见的消息悄悄变成没有的。

    判据（**不需要 Blender**：用真实 cmd.exe 逐条执行 bat 里的 echo 行，再整只 bat 在临时 cwd 里跑一遍）：
      * 每条 echo 行的**文本真的出现在输出里**（stdout + stderr 合起来看； 1>&2 是本仓库有意的 stderr
        重定向，白名单式地先剥掉再比）；
      * 跑完**调用者的目录里不许出现新文件**（重定向的硬症状：目录前后文件集合必须相同）；
      * compare 那行**必须带容差数字**（用 TOL=1e-4 再跑一遍那行，断言渲染出来的文本含 "tolerance 1e-4"）；
      * 文本层面再把 bat 里每个 --out/--output/--output-dir 的落点钉在 %WORK% 里。
    反证（报告里给三次原始输出）：把那条 echo 行换回 '->' ⇒ 前两条用例都红（文本没打出来 + 目录里多了
    deformation）。
    """

    HARNESS = os.path.join(ROOT, "tools", "blender_motion_check.bat")
    COMPARE_BANNER = "compare (world matrices to deformation matrices, tolerance "
    REDIRECT_TAIL = re.compile(r"[ ]+1>&2[ ]*$")

    def _env(self, extra=None):
        """最小环境：cmd.exe 要的几项 + 让 %VAR% 保持字面（不然期望文本没法独立算出来）。"""
        env = {
            "SystemRoot": os.environ.get("SystemRoot", "C:\\Windows"),
            "PATH": os.environ.get("PATH", ""),
            "PATHEXT": os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD"),
            "COMSPEC": os.environ.get("COMSPEC", "C:\\Windows\\System32\\cmd.exe"),
        }
        env.update(extra or {})
        return env

    def _echo_lines(self, path):
        """整行（含 echo 关键字）：要把它交给 cmd 跑，光有文本会被 cmd 当成命令去执行。"""
        lines = []
        for raw in io.open(path, encoding="utf-8").read().splitlines():
            stripped = raw.strip()
            if stripped.lower() == "echo":
                continue
            if stripped.lower().startswith("echo "):
                lines.append(stripped)
        return lines

    def _expected_text(self, line):
        """cmd 会剥掉 ^ 转义、把 1>&2 当重定向：两者都先还原成"应该打出来的文本"。"""
        return self.REDIRECT_TAIL.sub("", line[5:]).replace("^", "")

    def _probe_line(self, line, work, extra_env=None):
        before = sorted(os.listdir(work))
        # 字符串形式（不是 argv 列表）逐字交给 CreateProcess：列表形式会让 Python 把行里的双引号转义成
        # "（cmd 会把它原样打出来），而这里要判的正是 cmd 怎么解析这一行。
        proc = subprocess.run("cmd /c " + line, cwd=work, env=self._env(extra_env),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        after = sorted(os.listdir(work))
        return proc, before, after

    def test_every_echo_line_prints_its_text_and_creates_no_file(self):
        """反证前必须红的那条：cmd 的元字符（> < | &）会把 echo 变成重定向/管道。"""
        work = tmp_path("bat-probe")
        os.makedirs(work, exist_ok=True)
        for stale in os.listdir(work):
            os.remove(os.path.join(work, stale))
        lines = self._echo_lines(self.HARNESS)
        # 正控：真的读到了 echo 行（否则"没东西可查"会假装绿）
        self.assertGreaterEqual(len(lines), 5, "bat 里的 echo 行没读到：检查被改了？")
        print("BAT-PROBE: %d echo line(s) in %s" % (len(lines), os.path.relpath(self.HARNESS, ROOT)))
        for line in lines:
            proc, before, after = self._probe_line(line, work)
            expected = self._expected_text(line)
            combined = proc.stdout.decode("utf-8", "replace") + proc.stderr.decode("utf-8", "replace")
            print("BAT-PROBE: %-26s -> rc=%d %s" % (expected[:26], proc.returncode,
                                                    "text printed" if expected in combined else
                                                    "TEXT LOST (cmd ate it: metacharacter?)"))
            self.assertIn(expected, combined,
                          "echo 行的文本没打出来（cmd 把元字符当成了重定向/管道）：%r" % line)
            self.assertEqual(before, after,
                             "echo 行在调用者目录里造了文件（%r）：新增 %s"
                             % (line, sorted(set(after) - set(before))))

    def test_the_compare_banner_reaches_the_log_with_the_tolerance(self):
        """那行 compare 横幅必须在、而且带容差数字（修之前它被整行吞掉）。"""
        banners = [line for line in self._echo_lines(self.HARNESS) if self.COMPARE_BANNER in line]
        self.assertEqual(len(banners), 1,
                         "bat 里必须正好有一条 compare 横幅 %r（现在 %d 条：%s）"
                         % (self.COMPARE_BANNER, len(banners), banners))
        work = tmp_path("bat-probe")
        os.makedirs(work, exist_ok=True)
        proc, before, after = self._probe_line(banners[0], work, {"TOL": "1e-4"})
        combined = proc.stdout.decode("utf-8", "replace") + proc.stderr.decode("utf-8", "replace")
        print("BAT-PROBE banner with the tolerance set to 1e-4: %s" % combined.strip())
        self.assertIn(self.COMPARE_BANNER + "1e-4)", combined,
                      "compare 横幅没有把容差数字打出来：%r" % banners[0])
        self.assertEqual(before, after)

    def test_the_whole_harness_leaves_the_callers_directory_alone(self):
        """整只 bat 在一个临时 cwd 里跑：**不管 rc 是多少**，调用者目录的文件集合不许变。

        （Blender 不在本机时 bat 会在 :no_blender 退出；在的话会真跑完 —— 两种情况下这条判据都成立，
        所以它不 skip、也不随机器变严。）"""
        work = tmp_path("bat-cwd")
        os.makedirs(work, exist_ok=True)
        for stale in os.listdir(work):
            os.remove(os.path.join(work, stale))
        before = sorted(os.listdir(work))
        # argv 列表 + cmd /c <bat> <args>：实测过的形式。字符串形式带引号会被 cmd 的引号规则弄坏
        # （"The filename, directory name, or volume label syntax is incorrect."，rc=1、bat 没跑起来）。
        proc = subprocess.run(["cmd", "/c", self.HARNESS, LEG_MODEL, LEG_MOTION, "0", "30"], cwd=work,
                              env=self._env(), stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, timeout=900)
        after = sorted(os.listdir(work))
        out = (proc.stdout + proc.stderr).decode("utf-8", "replace")
        banner = [line for line in out.splitlines() if self.COMPARE_BANNER in line]
        print("BAT-CWD: rc=%d | caller dir before=%s after=%s | compare banner in the log: %s"
              % (proc.returncode, before, after, banner[:1] or "no (Blender missing, or the banner is eaten)"))
        if not banner:
            print("BAT-CWD log tail:" + chr(10) + chr(10).join(out.strip().splitlines()[-8:]))
        self.assertEqual(before, after, "整只 bat 在调用者目录里造了文件：%s" % sorted(set(after) - set(before)))

    def test_every_output_path_of_the_harness_is_under_work(self):
        """文本层面：bat 里每个 --out/--output/--output-dir 的落点都必须在 %WORK% 下（不许是相对路径）。"""
        text = io.open(self.HARNESS, encoding="utf-8").read()
        hits = re.findall(r"--(?:out|output|output-dir)[ ]+(\"[^\"]*\"|[^ \r\n]+)", text)
        self.assertGreaterEqual(len(hits), 4, "没读到 --out/--output 的落点（bat 被改了？）：%s" % hits)
        for target in hits:
            print("BAT-PATHS: --out/--output -> %s" % target)
            self.assertTrue(target.startswith('"%WORK%\\'),
                            "输出落点不在 %%WORK%% 下（会把文件写进调用者目录）：%s" % target)



# ---------------------------------------------------------------- 票 35：插入键的曲线规则（折叠这一侧）

APPEND_CHAIN, APPEND_END = "parent,rotate_child", "long_name"
DEFAULT_KEY_CURVES = ((20, 20, 107, 107), (20, 20, 107, 107), (20, 20, 107, 107), (20, 20, 107, 107))


def bone_records_of(blob):
    """骨段：[(名字, 帧, 111 字节原始记录)]（本文件独立解析，不用被测实现的任何东西）。"""
    count = struct.unpack_from("<i", blob, 50)[0]
    out = []
    for index in range(count):
        rec = blob[54 + index * 111:54 + (index + 1) * 111]
        name = rec[:15].split(b"\x00", 1)[0].decode("cp932", "replace")
        out.append((name, struct.unpack_from("<I", rec, 15)[0], rec))
    return out


def record_curves(rec):
    """一条记录的 4 条曲线：每条 = (x1,y1,x2,y2)（64 字节块的滑窗布局，见 src/io/vmd_file.cpp）。"""
    blk = rec[47:111]
    return tuple(tuple(blk[c * 16:c * 16 + 16][k] for k in (0, 4, 8, 12)) for c in range(4))


def canonical_curve_block(curves):
    """规范插值块（src/io/vmd_file.cpp canonical_bone_interpolation_block 的布局，按文档重写一遍）。"""
    (xx1, xy1, xx2, xy2), (yx1, yy1, yx2, yy2), (zx1, zy1, zx2, zy2), (rx1, ry1, rx2, ry2) = curves
    rows = [[xx1, yx1, 0, 0, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2],
            [yx1, zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0],
            [zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0],
            [rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0, 0]]
    return bytes(v for row in rows for v in row)


class InsertedLinkKeyCurvesTest(MmdmTestCase):
    """★ 票 35 的牙口（折叠这一侧）★：折叠时**新插入的链节键**的曲线只有一份实现。

    被测的那条规则：右邻（帧号 > f 里最小的）优先 → 左邻（帧号 < f 里最大的）→ MMD 默认
    （线性 20,20,107,107）。它现在住在 eval/vmd_draft.h 的 inserted_key_curves，折叠的 write_link_key
    与编辑的 fill_inserted_curves 都只调它 —— 所以改那条规则，**这一条用例与 test_32_motion_edit 的
    对应用例必须一起红**。

    期望值**不来自被测实现**：本文件按 VMD 的字节布局独立解析源文件与产物，再按上面那条规则自己算
    一遍 64 字节块。样机 assets/fixtures/append-chain.vmd 正好把两档都逼出来：
      * 親 在帧 0 与 20 有源键（两条的曲线**不同**）⇒ 帧 1..19 的新键取的是**右邻 親@20**；
      * 回転付与子 一个源键都没有 ⇒ 新键取**默认**。
    """

    @classmethod
    def setUpClass(cls):
        super(InsertedLinkKeyCurvesTest, cls).setUpClass()
        cls.model = os.path.join(FIXTURES, "append-chain.pmx")
        cls.source = os.path.join(FIXTURES, "append-chain.vmd")

    def test_the_python_layout_matches_the_frozen_golden_block(self):
        """本文件重写的规范块布局先钉在票 25 的默认块上（20,20,107,107 那张 4x16 滑窗）。"""
        golden = bytes([20, 20, 0, 0, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107,
                        20, 20, 20, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107, 0,
                        20, 20, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107, 0, 0,
                        20, 20, 20, 20, 20, 107, 107, 107, 107, 107, 107, 107, 107, 0, 0, 0])
        self.assertEqual(canonical_curve_block(DEFAULT_KEY_CURVES), golden,
                         "本文件的规范块布局与票 25 的黄金字节不一致")

    def fold_whole_motion(self, tag):
        graph = tmp_path(tag + ".ikgraph")
        output = tmp_path(tag + ".vmd")
        converted = run_mmdm("fk_to_ik", "--model", self.model, "--motion", self.source,
                             "--chain", APPEND_CHAIN, "--end", APPEND_END, "--bindings", graph)
        self.assertEqual(converted.returncode, 0, converted.stdout + converted.stderr)
        marked = take_over(self.model, graph, "--motion", self.source, "--frames", "all")
        self.assertEqual(marked.returncode, 0, marked.stdout + marked.stderr)
        proc = collapse(self.model, self.source, output, "--bindings", graph)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        return output, proc

    def test_an_inserted_link_key_takes_its_right_neighbours_curves(self):
        output, proc = self.fold_whole_motion("t35-append")
        source = bone_records_of(read_bytes(self.source))
        product = bone_records_of(read_bytes(output))
        source_keys = {(name, frame): rec for name, frame, rec in source}
        # 判据不是空的：源里 親@0 与 親@20 的曲线必须**不同**（否则「右邻优先」这条规则测不出来）。
        left_curves = record_curves(source_keys[("親", 0)])
        right_curves = record_curves(source_keys[("親", 20)])
        self.assertNotEqual(left_curves, right_curves, "亲@0 与 親@20 的曲线相同 ⇒ 这条判据抓不住右邻优先")
        self.assertNotEqual(right_curves, DEFAULT_KEY_CURVES, "親@20 的曲线就是默认曲线 ⇒ 抓不住右邻优先")
        checked = 0
        for name, frame, rec in product:
            if (name, frame) in source_keys:
                continue                       # 源文件自己的记录：本用例不管（折叠会改它的旋转）
            if name != "親":
                continue
            # 右邻 = 源里帧号 > frame 的最小者 = 親@20（帧 1..19 都有右邻，所以期望值全是它）
            expected = canonical_curve_block(right_curves)
            self.assertEqual(rec[47:111], expected,
                             "親@%d 的新键没有取右邻（親@20）的曲线：%s" % (frame, proc.stdout[-400:]))
            checked += 1
        self.assertEqual(checked, 19, "親 的插入键应当正好是帧 1..19（实际 %d 条）" % checked)
        print("T35 FOLD: 親 的 %d 条新键全部取了右邻 親@20 的曲线 %s" % (checked, right_curves))

    def test_a_link_bone_with_no_source_keys_uses_the_default_curve(self):
        output, _proc = self.fold_whole_motion("t35-append-default")
        source = bone_records_of(read_bytes(self.source))
        product = bone_records_of(read_bytes(output))
        source_keys = {(name, frame) for name, frame, _rec in source}
        expected = canonical_curve_block(DEFAULT_KEY_CURVES)
        checked = 0
        for name, frame, rec in product:
            if name != "回転付与子":
                continue
            self.assertNotIn((name, frame), source_keys, "回転付与子 在源里居然有键？这份样机的前提不成立")
            self.assertEqual(rec[47:111], expected,
                             "回転付与子@%d 的默认曲线不对（它一条源键都没有 ⇒ 只能取默认）" % frame)
            checked += 1
        self.assertEqual(checked, 21, "回転付与子 的插入键应当正好是帧 0..20（实际 %d 条）" % checked)
        print("T35 FOLD: 回転付与子 的 %d 条新键全部是默认曲线块" % checked)


if __name__ == "__main__":
    unittest.main(verbosity=2)
