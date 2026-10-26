#!/usr/bin/env python3
"""削过（票 05）：原来这里钉的是9 条英文句子断言（例如「at most one of --goal」），4 条整条用例（只判一句拼法或标题）；措辞不是产品面（PHILOSOPHY「判据只判事实」、test-disciplines §7/§8），删了的那一半，退出码与答案里的格子留下；产品若把这句话变成答案里的 code 格或标记，理由那一半可以重新立。
第四刀（票 07）：删掉的十一条是同一件坏事的变体与前置 —— 约束图的五种拒绝收成"给别的模型建的图"与"脏标记行被删"两条；逐字节相同的两个 fixture 臂留 single-leg-ik 一条；"只有第 12 帧变"留键那条；twist 的逐字节相同与 round-trip 的逐字节相同重复；"源不可复现"那一臂由 test_10_whole_motion_fold 的 BaselineNotRelaxedTest 判。重新立被删拒绝的条件：那条拒绝有不同的读侧原因。
票 15a 削过：删了拒绝里那句 "was removed"；退出码、盘上没有产物与没有 .partial 仍在判。重新立的条件：拒绝给出具名的 code 格。

票 02 改判：接管账没有了，「这一帧由 IK 驱动」= 这一帧有没有那个控制器（这条链的 IK 骨）的键。
- 抓一帧不再是命令行上的一个坐标：用 motion_set_key 给那根控制器写一个键，那一帧从此被它驱动。
- 由此，折叠对骨目标走的是**快照**（模型自带的求值器已经解好了）而不是我们自己的求解器；
  "折叠的产物重放出用户看到的画面"这条由 collapse.selfcheck 与 dump_bones 的位姿比对判。
- "转换后立刻折叠 == 源动作逐字节相同"只在**这份动作一根控制器键都没有**时成立（新的样机
  arms-without-ik 就是这份输入）；single-leg-ik.vmd 自己在 0/30 两帧带着 左足ＩＫ 的键，所以
  它就是被驱动的，折叠真的做活 —— 它从"意外"变成一条有判据守着的正控（见 RoundTripByteIdentityTest）。
- fk_to_ik 的默认目标从"末端骨"改成"模型自带的那根 IK 骨"（它才是这条链的控制器）；模型没有 IK 时
  仍落在末端骨上。
- --initial（求解初值）这一档在骨目标上不再有主体（快照不求解），它留给控制器目标的约束；
  这一档本模块判不了，写在票面的"判不了什么"里。"""
import json
import math
import os
import re
import shutil
import struct
import subprocess
import unittest
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402

import tmp_root

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
BUILD = os.path.join(ROOT, "build")
TMP = tmp_root.tmp_dir("fk-to-ik")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")

LEG_MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")
LEG_MOTION = os.path.join(FIXTURES, "single-leg-ik.vmd")
APPEND_MODEL = os.path.join(FIXTURES, "append-chain.pmx")
APPEND_MOTION = os.path.join(FIXTURES, "append-chain.vmd")
TOGGLE_OFF_MOTION = os.path.join(FIXTURES, "ik-toggle-off-nocam.vmd")
#   手臂有链、没有 IK，两根腿 IK 在这份动作里一根骨键都没有：转换后立刻折叠逐字节相同的那份输入。
ARMS_MODEL = os.path.join(FIXTURES, "arms-without-ik.pmx")
ARMS_MOTION = os.path.join(FIXTURES, "arms-without-ik.vmd")

HIP, KNEE, ANKLE, TOE, IK_BONE = 1, 2, 3, 4, 5
HIP_NAME, KNEE_NAME, ANKLE_NAME, IK_NAME = "左足", "左ひざ", "左足首", "左足ＩＫ"
LEG_CHAIN, LEG_END = "hip,knee", "ankle"
#   控制器的键落在世界坐标 (0.8, 0.45, 0) 上：左足ＩＫ 的静止位置是 (0.5, 0.75, 0)，父骨在原点、无旋转，
#   所以键里的平移就是"静止位置 -> 目标点"这一段。
CONTROLLER_AT_GOAL = "0.3,-0.3,0"
GOAL_MOVED = "0.8,0.45,0"
GOAL_AT_REST = tuple(float(v) for v in GOAL_MOVED.split(","))
APPEND_CHAIN, APPEND_END = "parent,rotate_child,move_child", "long_name"

IK_OFF_FRAME, IK_ON_FRAME = 12, 20
#   append-chain 没有 IK：它的目标（控制器）落在末端骨上。
APPEND_GOAL_BONE, APPEND_CONTROLLER_KEY = "abcd日本語ですテスト", "0.1,0.1,0.1"
APPEND_SHORT_BONE = "移動付与子"
TWIST_DEGREES = 35.0

RESIDUAL_RE = re.compile(r"collapse\.solve: frame=(-?\d+) constraint=(\S+) outcome=(\w+) residual=(\S+) "
                         r"iterations=(\d+) moved=(\w+) zero_displacement=(\w+)")
SELFCHECK_RE = re.compile(r"collapse\.selfcheck: frames=(\d+) samples=(\d+) max_position_error=(\S+) "
                          r"max_rotation_error=(\S+)")
DIFF_RE = re.compile(r"collapse\.diff: added=(\d+) changed=(\d+) removed=(\d+) frames=\[([^\]]*)\]")


def ensure_tmp():
    os.makedirs(TMP, exist_ok=True)


def tmp_path(name):
    ensure_tmp()
    return os.path.join(TMP, name)


def run_mmdm(*argv):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT)


sha256_file = hashing.sha256_file


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def convert(model, motion, chain, end, bindings, *extra):
    return run_mmdm("fk_to_ik", "--model", model, "--motion", motion, "--chain", chain, "--end", end,
                    "--bindings", bindings, *extra)


def take_over(model, bindings, *argv):
    return run_mmdm("ik_takeover", "--model", model, "--bindings", bindings, *argv)


def derive_all(model, bindings):
    """从模型自带的 PMX IK 派生整份图（每一根 IK 骨一条约束，控制器就是那根骨）。"""
    return run_mmdm("ik_graph_from_model", "--model", model, "--bindings", bindings)


def key_the_controller(model, motion, bone, frame, translation, output):
    """给控制器（IK 骨）写一个键：这一帧从此由它驱动，而键就是它的值。"""
    return run_mmdm("motion_set_key", "--model", model, "--motion", motion, "--bone", bone,
                    "--frame", str(frame), "--translation", translation, "--output", output)


TAKEOVER_RE = re.compile(r"collapse\.takeover: frames=(\d+)(?: \[([^\]]*)\])?(?: solves=(\d+))?")


def takeover_line(stdout):
    match = TAKEOVER_RE.search(stdout)
    if match is None:
        raise AssertionError("no collapse.takeover line: %s" % stdout)
    frames = [int(text) for text in (match.group(2) or "").split(",") if text.strip() != ""]
    return {"frames": int(match.group(1)), "list": frames, "solves": int(match.group(3) or 0)}


def collapse(model, motion, output, *argv):
    return run_mmdm("collapse", "--model", model, "--motion", motion, "--output", output, *argv)


def assert_identical_bytes(case, first_path, second_path, what):
    a = read_bytes(first_path)
    b = read_bytes(second_path)
    case.assertEqual(len(a), len(b), "%s: different size %d vs %d" % (what, len(a), len(b)))
    if a != b:
        at = next(i for i in range(len(a)) if a[i] != b[i])
        case.fail("%s: the bytes differ (first differing offset %d: %02x vs %02x; size %d/%d; sha256 %s vs %s)"
                  % (what, at, a[at], b[at], len(a), len(b), sha256_file(first_path), sha256_file(second_path)))


VMD_BONE_STRIDE = 111


def vmd_name(text):
    return text.encode("cp932")[:15].ljust(15, b"\x00")


def write_vmd(path, model_name, bone_keys=(), morph_keys=(), ik_keys=(), ik_visible=1):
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
    out += struct.pack("<I", len(morph_keys))
    for name, frame, weight in morph_keys:
        out += vmd_name(name)
        out += struct.pack("<I", frame)
        out += struct.pack("<f", weight)
    for _ in range(3):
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


def parse_vmd(path):
    data = read_bytes(path)
    assert data[0:20] == b"Vocaloid Motion Data", "not a VMD: %r" % data[0:20]
    offset = 50
    model_name = data[30:50].split(b"\x00")[0].decode("cp932", "replace")
    bone_count, = struct.unpack_from("<I", data, offset)
    offset += 4
    bones = []
    for _ in range(bone_count):
        raw = data[offset:offset + VMD_BONE_STRIDE]
        offset += VMD_BONE_STRIDE
        name = raw[0:15].split(b"\x00")[0].decode("cp932", "replace")
        frame, = struct.unpack_from("<I", raw, 15)
        bones.append({"name": name, "frame": frame, "raw": raw,
                      "position": struct.unpack_from("<3f", raw, 19),
                      "rotation": struct.unpack_from("<4f", raw, 31),
                      "curve": raw[47:111]})
    bone_section_end = offset
    morph_count, = struct.unpack_from("<I", data, offset)
    offset += 4
    morphs = []
    for _ in range(morph_count):
        name = data[offset:offset + 15].split(b"\x00")[0].decode("cp932", "replace")
        frame, = struct.unpack_from("<I", data, offset + 15)
        weight, = struct.unpack_from("<f", data, offset + 19)
        morphs.append({"name": name, "frame": frame, "weight": weight,
                       "raw": data[offset:offset + 23]})
        offset += 23
    camera_count, = struct.unpack_from("<I", data, offset)
    offset += 4
    cameras = []
    for _ in range(camera_count):
        cameras.append(data[offset:offset + 61])
        offset += 61
    light_count, = struct.unpack_from("<I", data, offset)
    offset += 4 + light_count * 28
    self_shadow_count, = struct.unpack_from("<I", data, offset)
    offset += 4 + self_shadow_count * 6
    ik_count, = struct.unpack_from("<I", data, offset)
    offset += 4
    iks = []
    for _ in range(ik_count):
        frame, visible, states = struct.unpack_from("<IBi", data, offset)
        offset += 9
        entries = {}
        for _ in range(states):
            name = data[offset:offset + 20].split(b"\x00")[0].decode("cp932", "replace")
            enabled = data[offset + 20]
            offset += 21
            entries[name] = enabled
        iks.append({"frame": frame, "visible": visible, "entries": entries})
    return {
        "size": len(data),
        "model_name": model_name,
        "bones": bones,
        "morphs": morphs,
        "cameras": cameras,
        "light_count": light_count,
        "self_shadow_count": self_shadow_count,
        "iks": iks,
        "bone_section_end": bone_section_end,
        "tail": data[bone_section_end:],
        "trailing": len(data) - offset,
    }


def bone_key_diff(first, second):
    old = {(k["name"], k["frame"]): k for k in parse_vmd(first)["bones"]}
    new = {(k["name"], k["frame"]): k for k in parse_vmd(second)["bones"]}
    details = []
    for key in sorted(set(old) | set(new), key=lambda item: (item[1], item[0])):
        if key not in old:
            details.append((key[0], key[1], "added"))
        elif key not in new:
            details.append((key[0], key[1], "removed"))
        elif old[key]["raw"] != new[key]["raw"]:
            details.append((key[0], key[1], "changed"))
    frames = sorted({frame for _, frame, _ in details})
    return frames, details


def dump_world_matrices(model, motion, tag, start, end):
    ensure_tmp()
    out = tmp_path(tag + ".jsonl")
    proc = run_mmdm("dump_bones", "--model", model, "--motion", motion, "--start", str(start), "--end", str(end),
                    "--output", out, "--format", "json")
    if proc.returncode != 0:
        raise AssertionError("dump_bones failed: %s%s" % (proc.stdout, proc.stderr))
    rows = {}
    with open(out, encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            rows.setdefault(row["frame"], {})[row["idx"]] = row["m"]
    return rows


def quat_from_matrix(m):
    trace = m[0] + m[5] + m[10]
    if trace > 0.0:
        s = math.sqrt(trace + 1.0) * 2.0
        return ((m[9] - m[6]) / s, (m[2] - m[8]) / s, (m[4] - m[1]) / s, 0.25 * s)
    if m[0] > m[5] and m[0] > m[10]:
        s = math.sqrt(1.0 + m[0] - m[5] - m[10]) * 2.0
        return (0.25 * s, (m[1] + m[4]) / s, (m[2] + m[8]) / s, (m[9] - m[6]) / s)
    if m[5] > m[10]:
        s = math.sqrt(1.0 + m[5] - m[0] - m[10]) * 2.0
        return ((m[1] + m[4]) / s, 0.25 * s, (m[6] + m[9]) / s, (m[2] - m[8]) / s)
    s = math.sqrt(1.0 + m[10] - m[0] - m[5]) * 2.0
    return ((m[2] + m[8]) / s, (m[6] + m[9]) / s, 0.25 * s, (m[4] - m[1]) / s)


def quat_angle_degrees(a, b):
    dot = abs(sum(a[i] * b[i] for i in range(4)))
    return math.degrees(2.0 * math.acos(max(-1.0, min(1.0, dot))))


def distance(a, b):
    return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3)))


def stable_rotation_degrees(a, b):
    na = math.sqrt(sum(v * v for v in a))
    nb = math.sqrt(sum(v * v for v in b))
    a = tuple(v / na for v in a)
    b = tuple(v / nb for v in b)
    dot = min(1.0, abs(sum(a[i] * b[i] for i in range(4))))
    sin_q = math.sqrt(max(0.0, 1.0 - dot * dot))
    return math.degrees(2.0 * math.atan2(sin_q, dot))


def pose_over_tolerance(before, after, position=1e-4, degrees=0.01):
    if set(before) != set(after):
        return True
    for index in before:
        if distance(world_position(before[index]), world_position(after[index])) > position:
            return True
        if stable_rotation_degrees(quat_from_matrix(before[index]), quat_from_matrix(after[index])) > degrees:
            return True
    return False


def world_position(matrix):
    return (matrix[3], matrix[7], matrix[11])


def rest_positions():
    out = tmp_path("rest-pose.json")
    proc = run_mmdm("internal_ik", "--model", LEG_MODEL, "--chain", LEG_CHAIN, "--end", LEG_END,
                    "--goal_bone", LEG_END, "--initial", "rest", "--output", out)
    if proc.returncode != 0:
        raise AssertionError("internal_ik failed: %s%s" % (proc.stdout, proc.stderr))
    with open(out, encoding="utf-8") as handle:
        data = json.load(handle)
    names = {bone["index"]: bone["name"] for bone in data["result"]["bones"]}
    assert names[HIP] == HIP_NAME and names[KNEE] == KNEE_NAME and names[ANKLE] == ANKLE_NAME, names
    return {bone["index"]: tuple(bone["initial"]["position"]) for bone in data["result"]["bones"]}


def twist_quaternion(rest):
    axis = [rest[ANKLE][i] - rest[HIP][i] for i in range(3)]
    length = math.sqrt(sum(value * value for value in axis))
    axis = [value / length for value in axis]
    half = math.radians(TWIST_DEGREES) / 2.0
    return (axis[0] * math.sin(half), axis[1] * math.sin(half), axis[2] * math.sin(half), math.cos(half))


def twisted_leg_motion(path, rest, frames=(0, 30)):
    quat = twist_quaternion(rest)
    keys = []
    for frame in frames:
        keys.append((HIP_NAME, frame, (0.0, 0.0, 0.0), quat))
    return write_vmd(path, "左脚ＩＫ", bone_keys=keys, ik_keys=[(0, [(IK_NAME, False)])])


def folded_leg_motion(path, degrees=40.0, frames=(0, 30)):
    half = math.radians(degrees) / 2.0
    quat = (math.sin(half), 0.0, 0.0, math.cos(half))
    keys = [(KNEE_NAME, frame, (0.0, 0.0, 0.0), quat) for frame in frames]
    return write_vmd(path, "左脚ＩＫ", bone_keys=keys, ik_keys=[(0, [(IK_NAME, False)])])


def dense_leg_motion(path, frames=range(0, 31)):
    keys = []
    for frame in frames:
        keys.append((HIP_NAME, frame, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0)))
    for frame in frames:
        keys.append((KNEE_NAME, frame, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0)))
    return write_vmd(path, "左脚ＩＫ", bone_keys=keys, ik_keys=[(0, [(IK_NAME, False)])])


def solve_lines(stdout):
    return [{"frame": int(m.group(1)), "constraint": m.group(2), "outcome": m.group(3),
             "residual": float(m.group(4)), "iterations": int(m.group(5)), "moved": m.group(6) == "true",
             "zero_displacement": m.group(7) == "true"}
            for m in RESIDUAL_RE.finditer(stdout)]


def selfcheck(stdout):
    match = SELFCHECK_RE.search(stdout)
    if match is None:
        raise AssertionError("no collapse.selfcheck line: %s" % stdout)
    return {"frames": int(match.group(1)), "samples": int(match.group(2)),
            "position": float(match.group(3)), "rotation": float(match.group(4))}


def tool_diff(stdout):
    match = DIFF_RE.search(stdout)
    if match is None:
        raise AssertionError("no collapse.diff line: %s" % stdout)
    frames = [int(text) for text in match.group(4).split(",") if text != ""]
    return {"added": int(match.group(1)), "changed": int(match.group(2)), "removed": int(match.group(3)),
            "frames": frames}


def read_text(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def write_text(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)

class ConversionIsConstraintOnlyTest(unittest.TestCase):
    def setUp(self):
        self.graph = tmp_path("convert.ikgraph")

    def test_conversion_writes_only_the_constraint_graph_and_leaves_the_motion_bytes_alone(self):
        before = sha256_file(LEG_MOTION)
        proc = convert(LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END, self.graph,
                       "--limits", "knee=-180,0,0,-0.5,0,0")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        after = sha256_file(LEG_MOTION)
        print("CONVERT motion sha256 %s -> %s (unchanged=%s)" % (before, after, before == after))
        self.assertEqual(before, after, "the transform rewrote the bytes of the motion file: it is only allowed to write the constraint graph")
        text = read_text(self.graph)
        raw = read_bytes(self.graph)
        print("GRAPH %d bytes %d lines, head=%r" % (len(raw), text.count("\n"), text.splitlines()[0]))
        self.assertTrue(text.startswith("mmdm.ik.constraint-graph/2\n"))
        self.assertIn("constraint.0.source=model\n", text,
                      "a converted constraint comes from the model and has to say so")
        self.assertIn("constraint.0.goal.kind=bone\n", text)
        self.assertIn("constraint.0.goal.bone.name=%s\n" % IK_NAME, text,
                      "the goal (and therefore the controller) of a chain the model has its own IK for is that IK bone")
        self.assertIn("constraint.0.pole.controller=\n", text,
                      "a conversion makes no pole vector, and the empty cell has to be written out")
        self.assertNotIn("takeover", text, "the graph still carries a per frame account")
        self.assertIn("constraint.0.link.1.lower.degrees=-180,0,0\n", text)
        self.assertNotIn(b"Vocaloid Motion Data", raw)
        self.assertFalse(raw.startswith(b"Pmx "), raw[:4])
        again = tmp_path("convert-again.ikgraph")
        second = convert(LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END, again, "--limits", "knee=-180,0,0,-0.5,0,0")
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        assert_identical_bytes(self, self.graph, again, "two conversions of the same input")

    def test_conversion_refuses_an_illegal_chain_and_writes_no_graph(self):
        illegal = tmp_path("illegal.ikgraph")
        if os.path.exists(illegal):
            os.remove(illegal)
        proc = convert(LEG_MODEL, LEG_MOTION, "knee,hip", LEG_END, illegal)
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertFalse(os.path.exists(illegal), "a constraint that cannot run must not leave a constraint graph behind")


class RoundTripByteIdentityTest(unittest.TestCase):
    """转换后立刻折叠：源动作一根控制器键都没有时逐字节相同；有键时就是"那些帧被驱动"，折叠真的做活。"""

    def test_a_motion_with_no_controller_key_round_trips_byte_for_byte(self):
        graph = tmp_path("arms-roundtrip.ikgraph")
        output = tmp_path("arms-roundtrip.vmd")
        derived = derive_all(ARMS_MODEL, graph)
        self.assertEqual(derived.returncode, 0, derived.stdout + derived.stderr)
        proc = collapse(ARMS_MODEL, ARMS_MOTION, output, "--bindings", graph)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("collapse.baseline:", proc.stdout)
        self.assertIn("identical=true", proc.stdout)
        reading = takeover_line(proc.stdout)
        self.assertEqual(reading["frames"], 0,
                         "no controller of this graph carries a key in this motion (%r), so no frame is driven"
                         % ("arms-without-ik.vmd keys センター/左腕/左ひじ/左手首, not the leg IK bones",))
        print("ROUNDTRIP arms-without-ik: source=%d bytes | collapsed=%d bytes | driven frames=%d"
              % (os.path.getsize(ARMS_MOTION), os.path.getsize(output), reading["frames"]))
        assert_identical_bytes(self, ARMS_MOTION, output, "derive -> collapse right away (arms-without-ik)")

    def test_the_leg_fixtures_own_controller_keys_make_it_driven(self):
        graph = tmp_path("leg-driven.ikgraph")
        output = tmp_path("leg-driven.vmd")
        derived = derive_all(LEG_MODEL, graph)
        self.assertEqual(derived.returncode, 0, derived.stdout + derived.stderr)
        proc = collapse(LEG_MODEL, LEG_MOTION, output, "--bindings", graph)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        reading = takeover_line(proc.stdout)
        print("ROUNDTRIP single-leg-ik: driven frames=%r solves=%d; %d bytes vs source %d"
              % (reading["list"], reading["solves"], os.path.getsize(output), os.path.getsize(LEG_MOTION)))
        self.assertEqual(reading["list"], [0, 30],
                         "this motion carries a key of the controller 左足ＩＫ on exactly frames 0 and 30, so exactly "
                         "those frames are driven by it (a key IS the value; there is no other record of who put it there)")
        self.assertEqual(reading["solves"], 0,
                         "a bone goal is folded as a SNAPSHOT: the model's own evaluator already solved it, our solver "
                         "must not run again")
        with self.assertRaises(AssertionError):
            assert_identical_bytes(self, LEG_MOTION, output, "a driven motion: this one is supposed to go red")
        source = parse_vmd(LEG_MOTION)
        collapsed = parse_vmd(output)
        self.assertEqual(source["morphs"], collapsed["morphs"], "the morph section is not this fold's business")
        self.assertEqual(source["cameras"], collapsed["cameras"], "the camera section is not this fold's business")
        self.assertEqual(source["self_shadow_count"], collapsed["self_shadow_count"])

        link_keys = {(record["name"], record["frame"]) for record in collapsed["bones"]
                     if record["name"] in (HIP_NAME, KNEE_NAME)}
        self.assertEqual(len(link_keys), 2 * (max(f for _, f in
                                                   {(r["name"], r["frame"]) for r in source["bones"]}) + 1),
                         "the fold writes the chain links densely over the whole motion: %d key(s)" % len(link_keys))
        check = selfcheck(proc.stdout)
        self.assertLess(check["position"], 1e-4, proc.stdout)
        self.assertLess(check["rotation"], 1e-4, proc.stdout)
        print("ROUNDTRIP single-leg-ik: %d dense chain-link keys; the product replays to the source pose "
              "(max position error %.3g)" % (len(link_keys), check["position"]))


def driven_dense_motion(path, ik_on=True, frame=12, translation=CONTROLLER_AT_GOAL):
    """整段动作的链键都是静止姿态，只有控制器在 frame 上有一个键：那一帧被它驱动，折叠把求值器解出来的
    那两只链骨的旋转写下来。"""
    keys = []
    for one in range(0, 31):
        keys.append((HIP_NAME, one, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0)))
        keys.append((KNEE_NAME, one, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0)))
    keys.append((IK_NAME, frame, tuple(float(v) for v in translation.split(",")), (0.0, 0.0, 0.0, 1.0)))
    return write_vmd(path, "左脚ＩＫ", bone_keys=keys, ik_keys=[(0, [(IK_NAME, ik_on)])])


class ControllerKeyBoundaryTest(unittest.TestCase):
    """一次抓取 = 控制器上的一个键：折叠把那一帧求值器解出来的姿态写下来，其余帧的位姿不动。"""

    @classmethod
    def setUpClass(cls):
        cls.dense = driven_dense_motion(tmp_path("dense-boundary.vmd"))

    def _collapse(self, tag, motion, *marks):
        graph = tmp_path(tag + ".ikgraph")
        output = tmp_path(tag + "-collapsed.vmd")
        self.assertEqual(convert(LEG_MODEL, motion, LEG_CHAIN, LEG_END, graph).returncode, 0)
        keyed = motion
        for index, (frame, translation) in enumerate(marks):
            keyed_next = tmp_path("%s-keyed-%d.vmd" % (tag, index))
            wrote = key_the_controller(LEG_MODEL, keyed, IK_NAME, frame, translation, keyed_next)
            self.assertEqual(wrote.returncode, 0, wrote.stdout + wrote.stderr)
            keyed = keyed_next
        proc = collapse(LEG_MODEL, keyed, output, "--bindings", graph)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        print("CONTROLLER-KEY %s: %s" % (tag, takeover_line(proc.stdout)))
        return keyed, output, proc

    def test_a_keyed_frame_is_folded_and_the_goal_is_reached(self):
        keyed, output, proc = self._collapse("dense-key12", self.dense, (12, CONTROLLER_AT_GOAL))
        reading = takeover_line(proc.stdout)
        self.assertEqual(reading["list"], [12], "exactly the keyed frame is driven")
        check = selfcheck(proc.stdout)
        self.assertLess(check["position"], 1e-4, proc.stdout)
        self.assertLess(check["rotation"], 1e-4, proc.stdout)
        world = dump_world_matrices(LEG_MODEL, output, "dense-key12-world", 12, 12)[12]
        reached = world_position(world[ANKLE])
        evaluated = world_position(dump_world_matrices(LEG_MODEL, keyed, "dense-key12-eval", 12, 12)[12][ANKLE])
        print("CONTROLLER-KEY the product's end effector at frame 12 = (%.6f,%.6f,%.6f); the source's own "
              "evaluated pose is %.9g away; the keyed goal (%.3f,%.3f,%.3f) is %.3g away (that residual is the "
              "evaluator's own, the fixture's knee box clamps it)"
              % (reached[0], reached[1], reached[2], distance(reached, evaluated), GOAL_AT_REST[0], GOAL_AT_REST[1],
                 GOAL_AT_REST[2], distance(reached, GOAL_AT_REST)))
        self.assertLess(distance(reached, evaluated), 1e-6,
                        "the fold's product does not reproduce the pose the model's own evaluator produced")
        self.assertLess(distance(reached, GOAL_AT_REST), 1e-3,
                        "the fold's product does not reach the goal the controller's own key names")
        source = parse_vmd(keyed)
        collapsed = parse_vmd(output)
        #   IK 段会动，而且正是被驱动的那一帧：折叠把模型自带的 IK 在那一帧关掉再还原，消费者才不会自己重解。
        self.assertEqual([entry["morphs"] if False else entry for entry in source["morphs"]], collapsed["morphs"])
        self.assertEqual(source["cameras"], collapsed["cameras"])
        self.assertNotEqual(source["iks"], collapsed["iks"],
                            "the fold left the model's own IK live on a driven frame: a consumer would re-solve it")
        frames, details = bone_key_diff(keyed, output)
        self.assertEqual(frames, list(range(0, 31)),
                         "the fold re-keys the two chain-link tracks densely over the whole motion (ticket 10)")
        self.assertEqual(sorted({d[0] for d in details}), sorted([HIP_NAME, KNEE_NAME]),
                         "only the two chain-link tracks may be rewritten, got %r" % sorted({d[0] for d in details}))
        self.assertEqual({d[2] for d in details}, {"changed"},
                         "the dense write must not add or drop records here (this motion is already dense)")
        source_world = dump_world_matrices(LEG_MODEL, keyed, "dense-key12-src", 0, 30)
        output_world = dump_world_matrices(LEG_MODEL, output, "dense-key12-out", 0, 30)
        moved = sorted(frame for frame in source_world
                       if pose_over_tolerance(source_world[frame], output_world[frame]))
        self.assertEqual(moved, [], "the fold changed what a consumer sees: %r" % moved)
        self.assertEqual(source["size"], collapsed["size"],
                         "this motion is already dense, so the fold rewrites records and adds none")
        untouched = {(k["name"], k["frame"]): k["raw"] for k in source["bones"]
                     if k["name"] not in (HIP_NAME, KNEE_NAME)}
        after = {(k["name"], k["frame"]): k["raw"] for k in collapsed["bones"]
                 if k["name"] not in (HIP_NAME, KNEE_NAME)}
        self.assertEqual(untouched, after, "a bone that is not a chain link was rewritten")
        self.assertEqual(tool_diff(proc.stdout)["frames"], list(range(0, 31)))
        self.assertEqual(tool_diff(proc.stdout)["changed"], 62)
        self.assertEqual(tool_diff(proc.stdout)["added"], 0)
        print("CONTROLLER-KEY %d non-link records byte identical; the two link tracks are rewritten over %d frames; "
              "no frame's pose moved" % (len(untouched), len(frames)))

    def test_the_repo_fixture_gains_one_driven_frame_and_keeps_every_other_record(self):
        keyed = tmp_path("sparse-keyed.vmd")
        wrote = key_the_controller(LEG_MODEL, LEG_MOTION, IK_NAME, 22, CONTROLLER_AT_GOAL, keyed)
        self.assertEqual(wrote.returncode, 0, wrote.stdout + wrote.stderr)
        graph = tmp_path("sparse-keyed.ikgraph")
        output = tmp_path("sparse-keyed-collapsed.vmd")
        self.assertEqual(convert(LEG_MODEL, keyed, LEG_CHAIN, LEG_END, graph).returncode, 0)
        proc = collapse(LEG_MODEL, keyed, output, "--bindings", graph)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        reading = takeover_line(proc.stdout)
        print("CONTROLLER-KEY sparse: %r" % (reading,))
        self.assertEqual(reading["list"], [0, 22, 30],
                         "this motion keys the controller on 0 and 30, and the grab added 22")
        source, collapsed = parse_vmd(keyed), parse_vmd(output)
        frames, details = bone_key_diff(keyed, output)
        print("BOUNDARY sparse key-level: %d changed/added record(s) over frames %s..%s (the fold re-keys the two "
              "link tracks densely)" % (len(details), frames[0], frames[-1]))
        self.assertEqual(frames, list(range(0, 31)), "the dense fold of ticket 10: the chain-link bones carry keys over the whole segment")
        self.assertEqual(sorted({d[0] for d in details}), sorted([HIP_NAME, KNEE_NAME]),
                         "only those two tracks of the chain-link bones were rewritten")
        untouched = {(k["name"], k["frame"]): k["raw"] for k in source["bones"]}
        untouched_count = 0
        for record in collapsed["bones"]:
            key = (record["name"], record["frame"])
            if key in untouched and record["name"] not in (HIP_NAME, KNEE_NAME):
                self.assertEqual(record["raw"], untouched[key], "the original record of %s was changed" % (key,))
                untouched_count += 1
        print("BOUNDARY sparse: %d record(s) of the untouched bones are byte identical" % untouched_count)
        source_world = dump_world_matrices(LEG_MODEL, keyed, "sparse-pose-src", 0, 30)
        output_world = dump_world_matrices(LEG_MODEL, output, "sparse-pose-out", 0, 30)
        bit_different = sorted(frame for frame in source_world if source_world[frame] != output_world[frame])
        moved = sorted(frame for frame in source_world
                       if pose_over_tolerance(source_world[frame], output_world[frame]))
        print("BOUNDARY sparse pose: frames over tolerance=%s (frames with any bit difference=%s)"
              % (moved, bit_different))
        self.assertEqual(moved, [], "the fold changed what a consumer sees: %r" % moved)
        self.assertEqual(source_world[0][0], output_world[0][0])
        self.assertLess(selfcheck(proc.stdout)["position"], 1e-4, proc.stdout)


class TwistAmbiguityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rest = rest_positions()
        cls.baseline = write_vmd(tmp_path("baseline-leg.vmd"), "左脚ＩＫ",
                                 bone_keys=[(HIP_NAME, 0, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0)),
                                            (HIP_NAME, 30, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0))],
                                 ik_keys=[(0, [(IK_NAME, False)])])
        cls.twist = twisted_leg_motion(tmp_path("twist-leg.vmd"), cls.rest)
        cls.quat = twist_quaternion(cls.rest)

    def test_the_twisted_pose_keeps_the_end_position_and_rolls_the_hip_35_degrees(self):
        base = dump_world_matrices(LEG_MODEL, self.baseline, "twist-base", 0, 30)
        twisted = dump_world_matrices(LEG_MODEL, self.twist, "twist-pose", 0, 30)
        worst = 0.0
        for frame in base:
            worst = max(worst, distance(world_position(base[frame][ANKLE]), world_position(twisted[frame][ANKLE])))
        hip_roll = quat_angle_degrees(quat_from_matrix(base[0][HIP]), quat_from_matrix(twisted[0][HIP]))
        print("TWIST end position max delta=%.9g (acceptance: < 1e-7) hip roll=%.6f deg (acceptance: ~35)"
              % (worst, hip_roll))
        self.assertLess(worst, 1e-7)
        self.assertAlmostEqual(hip_roll, TWIST_DEGREES, places=3)
        toe_delta = max(distance(world_position(base[f][TOE]), world_position(twisted[f][TOE])) for f in base)
        knee_roll = quat_angle_degrees(quat_from_matrix(base[0][KNEE]), quat_from_matrix(twisted[0][KNEE]))
        knee_position = max(distance(world_position(base[f][KNEE]), world_position(twisted[f][KNEE])) for f in base)
        print("TWIST toe position delta=%.6f (the spec's Further Notes say 0.083) | knee roll=%.6f deg | "
              "knee position delta=%.9g (the knee is on the axis, so it is not supposed to move)" % (toe_delta, knee_roll, knee_position))
        self.assertGreater(toe_delta, 0.05)
        self.assertAlmostEqual(knee_roll, TWIST_DEGREES, places=3)
        self.assertLess(knee_position, 1e-7)

    def test_the_twist_the_evaluator_produced_survives_the_fold(self):
        #   --initial 这一档在本模块判不了：骨目标走快照，我们的求解器不上场（它留给控制器目标的约束）。
        #   这里判的是同一件事实的另一半 —— 求值器解出来的那个扭转，折叠之后还在、而且和求值器一致。
        graph = tmp_path("twist-fold.ikgraph")
        output = tmp_path("twist-fold.vmd")
        self.assertEqual(convert(LEG_MODEL, self.twist, LEG_CHAIN, LEG_END, graph).returncode, 0)
        keyed = tmp_path("twist-fold-keyed.vmd")
        wrote = key_the_controller(LEG_MODEL, self.twist, IK_NAME, 12, "0,0,0", keyed)
        self.assertEqual(wrote.returncode, 0, wrote.stdout + wrote.stderr)
        proc = collapse(LEG_MODEL, keyed, output, "--bindings", graph)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        reading = takeover_line(proc.stdout)
        self.assertEqual(reading["list"], [12], "the keyed frame is the driven one")
        source = dump_world_matrices(LEG_MODEL, keyed, "twist-fold-src", 0, 30)
        product = dump_world_matrices(LEG_MODEL, output, "twist-fold-out", 0, 30)
        moved = sorted(frame for frame in source if pose_over_tolerance(source[frame], product[frame]))
        self.assertEqual(moved, [], "the fold changed what a consumer sees: %r" % moved)
        check = selfcheck(proc.stdout)
        self.assertLess(check["position"], 1e-4, proc.stdout)
        self.assertLess(check["rotation"], 1e-4, proc.stdout)
        print("TWIST-FOLD driven=%r selfcheck=%.3g/%.3g, no frame's pose moved"
              % (reading["list"], check["position"], check["rotation"]))

class ControllerKeysAreWhatDrivesTest(unittest.TestCase):
    """那一份"这一帧由 IK 驱动"的账换成了动作里的键：没键 = 逐字节相同，有键 = 折叠真的做活。"""

    def test_keying_every_frame_of_the_motion_is_not_a_verbatim_copy(self):
        graph = tmp_path("all-frames.ikgraph")
        output = tmp_path("all-frames-collapsed.vmd")
        clean = tmp_path("all-frames-clean.vmd")
        self.assertEqual(derive_all(ARMS_MODEL, graph).returncode, 0)
        green = collapse(ARMS_MODEL, ARMS_MOTION, clean, "--bindings", graph)
        self.assertEqual(green.returncode, 0, green.stdout + green.stderr)
        assert_identical_bytes(self, ARMS_MOTION, clean, "the control group: no controller key at all")
        self.assertEqual(takeover_line(green.stdout)["frames"], 0)
        keyed = tmp_path("all-frames-keyed.vmd")
        marking = take_over(ARMS_MODEL, graph, "--motion", ARMS_MOTION, "--frames", "all", "--output", keyed)
        self.assertEqual(marking.returncode, 0, marking.stdout + marking.stderr)
        self.assertNotEqual(read_bytes(keyed), read_bytes(ARMS_MOTION),
                            "keying every frame wrote nothing at all (the operator has no product)")
        proc = collapse(ARMS_MODEL, keyed, output, "--bindings", graph)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        frames, details = bone_key_diff(keyed, output)
        print("ALL-FRAMES %s" % takeover_line(proc.stdout))
        print("ALL-FRAMES changed frames=%d first=%s last=%s" % (len(frames), frames[:4], frames[-4:]))
        print("ALL-FRAMES collapsed=%d bytes vs the keyed motion=%d bytes"
              % (os.path.getsize(output), os.path.getsize(keyed)))
        reading = takeover_line(proc.stdout)
        self.assertEqual(reading["list"], list(range(0, 31)),
                         "every frame of this motion carries the controller's key, so every frame is driven")
        self.assertGreater(len(frames), 20, "a driven motion must really be folded somewhere")
        with self.assertRaises(AssertionError):
            assert_identical_bytes(self, keyed, output, "a fully keyed motion: this one is supposed to go red")
        print("ALL-FRAMES the byte identity assertion is RED for the keyed motion (as required)")



class ModelOwnIkTest(unittest.TestCase):
    def test_without_the_ik_off_key_the_consumers_replay_would_land_elsewhere(self):
        #   目标点由控制器自己的键给出（键里的平移把左足ＩＫ 放到世界坐标 (0.8,0.45,0) 上），
        #   求值器在那一帧解好了它，折叠把解出来的姿态写下来并用 IK 段把消费者那边的重解关掉。
        keyed = tmp_path("pmxik-keyed.vmd")
        wrote = key_the_controller(LEG_MODEL, LEG_MOTION, IK_NAME, IK_ON_FRAME, CONTROLLER_AT_GOAL, keyed)
        self.assertEqual(wrote.returncode, 0, wrote.stdout + wrote.stderr)
        graph = tmp_path("pmxik-on-b.ikgraph")
        output = tmp_path("pmxik-on-collapsed-b.vmd")
        self.assertEqual(convert(LEG_MODEL, keyed, LEG_CHAIN, LEG_END, graph).returncode, 0)
        proc = collapse(LEG_MODEL, keyed, output, "--bindings", graph)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn(IK_ON_FRAME, takeover_line(proc.stdout)["list"])
        source = parse_vmd(keyed)
        keys = [(record["name"], record["frame"], record["position"], record["rotation"])
                for record in parse_vmd(output)["bones"]]
        ik_keys = [(entry["frame"], [(name, enabled != 0) for name, enabled in entry["entries"].items()])
                   for entry in source["iks"]]
        rebuilt = write_vmd(tmp_path("pmxik-rebuilt.vmd"), "左脚ＩＫ", bone_keys=keys, ik_keys=ik_keys)
        kept = dump_world_matrices(LEG_MODEL, output, "pmxik-kept", IK_ON_FRAME, IK_ON_FRAME)[IK_ON_FRAME]
        replayed = dump_world_matrices(LEG_MODEL, rebuilt, "pmxik-replayed", IK_ON_FRAME, IK_ON_FRAME)[IK_ON_FRAME]
        goal = world_position(kept[ANKLE])
        drift = distance(world_position(replayed[ANKLE]), goal)
        print("PMX-IK counter proof at frame %d: the product's end effector = (%.6f,%.6f,%.6f); a consumer that "
              "re-solves on its own lands %.3g away from it" % (IK_ON_FRAME, *(goal + (drift,))))
        self.assertLess(distance(goal, GOAL_AT_REST), 1e-3,
                        "the product's end effector is not at the goal the controller's key names")
        self.assertGreater(drift, 1e-5,
                           "with the model's own IK left live the consumer landed exactly where the product did: this "
                           "criterion cannot tell the two apart")

    def test_a_controller_key_on_a_frame_that_is_already_ik_off_leaves_the_ik_section_alone(self):
        keyed = tmp_path("pmxik-off-keyed.vmd")
        wrote = key_the_controller(LEG_MODEL, TOGGLE_OFF_MOTION, IK_NAME, IK_OFF_FRAME, CONTROLLER_AT_GOAL, keyed)
        self.assertEqual(wrote.returncode, 0, wrote.stdout + wrote.stderr)
        graph = tmp_path("pmxik-off.ikgraph")
        output = tmp_path("pmxik-off-collapsed.vmd")
        self.assertEqual(convert(LEG_MODEL, keyed, LEG_CHAIN, LEG_END, graph).returncode, 0)
        proc = collapse(LEG_MODEL, keyed, output, "--bindings", graph)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        source, collapsed = parse_vmd(keyed), parse_vmd(output)
        self.assertEqual(source["iks"], collapsed["iks"], "not one byte of the IK section may move")
        self.assertEqual(source["cameras"], collapsed["cameras"])
        print("PMX-IK frame %d: the IK section is untouched (%d entries) because the source says off the whole time"
              % (IK_OFF_FRAME, len(collapsed["iks"])))
        legacy = tmp_path("pmxik-off-legacy.vmd")
        legacy_proc = collapse(LEG_MODEL, keyed, legacy, "--bindings", graph,
                               "--pmx_ik_fold", "off")
        self.assertEqual(legacy_proc.returncode, 0, legacy_proc.stdout + legacy_proc.stderr)
        self.assertIn("state=off_in_the_source", legacy_proc.stdout)
        self.assertEqual(parse_vmd(legacy)["iks"], source["iks"], "on the counter-evidence path the IK section likewise keeps the state of the source motion")


class CollapseGuardsTest(unittest.TestCase):

    def test_a_constraint_graph_built_for_another_model_is_refused(self):
        graph = tmp_path("cross-model.ikgraph")
        self.assertEqual(convert(LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END, graph).returncode, 0)
        proc = collapse(APPEND_MODEL, APPEND_MOTION, tmp_path("cross-model.vmd"), "--bindings", graph)
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        proc2 = take_over(APPEND_MODEL, graph, "--frame", "1")
        self.assertNotEqual(proc2.returncode, 0, proc2.stdout + proc2.stderr)

    def test_a_dropped_or_misspelled_line_is_refused(self):
        good = read_text(tmp_path("guards-good.ikgraph")) if os.path.exists(tmp_path("guards-good.ikgraph")) else None
        graph = tmp_path("guards-good.ikgraph")
        self.assertEqual(convert(LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END, graph).returncode, 0)
        good = read_text(graph)
        for name, broken, needle in (
                ("dropped", good.replace("constraint.0.goal.kind=bone\n", ""),
                 "missing key 'constraint.0.goal.kind'"),
                ("misspelled", good.replace("constraint.0.goal.kind=", "constraint.0.goal.knd="),
                 "missing key 'constraint.0.goal.kind'"),
                ("extra", good + "constraint.0.bogus=1\n", "unknown key 'constraint.0.bogus'")):
            with self.subTest(case=name):
                path = tmp_path("guards-%s.ikgraph" % name)
                write_text(path, broken)
                output = tmp_path("guards-%s.vmd" % name)
                if os.path.exists(output):
                    os.remove(output)
                proc = collapse(LEG_MODEL, LEG_MOTION, output, "--bindings", path)
                self.assertNotEqual(proc.returncode, 0, "%s: %s" % (name, proc.stdout + proc.stderr))
                self.assertIn(needle, proc.stdout + proc.stderr,
                              "%s: the refusal does not name what is wrong: %s" % (name, proc.stdout + proc.stderr))
                self.assertFalse(os.path.exists(output), "%s: a refused run left a product behind" % name)


class DeterminismTest(unittest.TestCase):
    def test_collapse_twice_is_byte_identical(self):
        graph = tmp_path("determinism.ikgraph")
        first = tmp_path("determinism-a.vmd")
        second = tmp_path("determinism-b.vmd")
        self.assertEqual(convert(LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END, graph).returncode, 0)
        keyed = tmp_path("determinism-keyed.vmd")
        self.assertEqual(key_the_controller(LEG_MODEL, LEG_MOTION, IK_NAME, 12, CONTROLLER_AT_GOAL, keyed).returncode, 0)
        a = collapse(LEG_MODEL, keyed, first, "--bindings", graph)
        b = collapse(LEG_MODEL, keyed, second, "--bindings", graph)
        for proc in (a, b):
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        assert_identical_bytes(self, first, second, "collapse twice")
        normalize = lambda text: text.replace(first, "<out>").replace(second, "<out>")
        self.assertEqual(normalize(a.stdout), normalize(b.stdout),
                         "the logs of collapsing the same input twice must be the same too (determinism; normalise the output paths before comparing)")
        print("DETERMINISM collapse twice: %d bytes, sha256=%s" % (os.path.getsize(first), sha256_file(first)))



class ClearedInitialIsChainScopedTest(unittest.TestCase):
    def test_cleared_clears_only_the_chain_and_the_models_own_ik_keeps_its_animated_pose(self):
        graph = tmp_path("cleared-scope.ikgraph")
        source_out = tmp_path("cleared-scope-source.vmd")
        cleared_out = tmp_path("cleared-scope-cleared.vmd")
        #   这条判的是"清空只清链上那几节"：控制器在 10/11/12 三帧各有键，链上的求值结果不因它而漂。
        keyed = tmp_path("cleared-scope-keyed.vmd")
        current = LEG_MOTION
        for index, frame in enumerate((10, 11, 12)):
            step = tmp_path("cleared-scope-keyed-%d.vmd" % index)
            wrote = key_the_controller(LEG_MODEL, current, IK_NAME, frame, CONTROLLER_AT_GOAL, step)
            self.assertEqual(wrote.returncode, 0, wrote.stdout + wrote.stderr)
            current = step
        keyed = current
        self.assertEqual(convert(LEG_MODEL, keyed, LEG_CHAIN, LEG_END, graph,
                                 "--limits", "knee=-180,0,0,-0.5,0,0").returncode, 0)
        cleared = collapse(LEG_MODEL, keyed, cleared_out, "--bindings", graph, "--initial", "cleared")
        self.assertEqual(cleared.returncode, 0, cleared.stdout + cleared.stderr)
        source = collapse(LEG_MODEL, keyed, source_out, "--bindings", graph)
        self.assertEqual(source.returncode, 0, source.stdout + source.stderr)
        check = selfcheck(cleared.stdout)
        self.assertLess(check["position"], 1e-4, cleared.stdout)
        self.assertLess(check["rotation"], 1e-4, cleared.stdout)
        rest = rest_positions()
        source_world = dump_world_matrices(LEG_MODEL, keyed, "cleared-scope-src", 10, 12)
        for frame in (10, 11, 12):
            drift = distance(world_position(source_world[frame][IK_BONE]), rest[IK_BONE])
            print("CLEARED-SCOPE frame %d 左足ＩＫ |pos - rest| = %.9f (this is exactly the number selfcheck named before the fix)"
                  % (frame, drift))
            self.assertGreater(drift, 0.1, "this criterion has to tell clearing-outside-the-chain from clearing-only-the-chain apart")
        output_world = dump_world_matrices(LEG_MODEL, cleared_out, "cleared-scope-out", 10, 12)
        for frame in (10, 11, 12):
            self.assertEqual(output_world[frame][IK_BONE], source_world[frame][IK_BONE],
                             "frame %d: the out-of-chain 左足ＩＫ must keep the animated pose of the source motion" % frame)
            self.assertEqual(output_world[frame][0], source_world[frame][0], "frame %d: the root bone must keep the source motion too" % frame)
        assert_identical_bytes(self, source_out, cleared_out, "source vs cleared (the same product on this fixture)")
        print("CLEARED-SCOPE frames 10-12: rc=0 on both sides, selfcheck=%.3g / %.3g, the products are byte for byte identical (%d bytes)"
              % (check["position"], check["rotation"], os.path.getsize(cleared_out)))

    def test_the_goal_is_the_controller_key_and_does_not_move_with_the_initial(self):
        #   骨目标是快照：--initial 不改变一件已经解好的事。判的是"目标来自控制器自己的键（那一帧的求值姿态），
        #   不是来自清空之后的初值"。
        bent = folded_leg_motion(tmp_path("folded-leg.vmd"), degrees=40.0)
        keyed = tmp_path("folded-leg-keyed.vmd")
        wrote = key_the_controller(LEG_MODEL, bent, IK_NAME, 12, "0,0,0", keyed)
        self.assertEqual(wrote.returncode, 0, wrote.stdout + wrote.stderr)
        graph = tmp_path("folded-leg.ikgraph")
        self.assertEqual(convert(LEG_MODEL, keyed, LEG_CHAIN, LEG_END, graph).returncode, 0)
        source_out = tmp_path("folded-leg-source.vmd")
        cleared_out = tmp_path("folded-leg-cleared.vmd")
        source = collapse(LEG_MODEL, keyed, source_out, "--bindings", graph)
        self.assertEqual(source.returncode, 0, source.stdout + source.stderr)
        proc = collapse(LEG_MODEL, keyed, cleared_out, "--bindings", graph, "--initial", "cleared")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        source_end = world_position(dump_world_matrices(LEG_MODEL, keyed, "folded-src", 12, 12)[12][ANKLE])
        rest_end = rest_positions()[ANKLE]
        solved_end = world_position(dump_world_matrices(LEG_MODEL, cleared_out, "folded-out", 12, 12)[12][ANKLE])
        separation = distance(source_end, rest_end)
        print("FOLDED-LEG end-effector: the controller's key puts it at (%.6f,%.6f,%.6f) (= the frame's own "
              "evaluated pose); the rest pose is %.6f away"
              % (source_end[0], source_end[1], source_end[2], separation))
        print("FOLDED-LEG --initial cleared end effector=(%.6f,%.6f,%.6f): to the source pose %.9f, to the rest pose %.6f"
              % (*solved_end, distance(solved_end, source_end), distance(solved_end, rest_end)))
        self.assertGreater(separation, 0.1, "the two candidate points are too close, this criterion has no resolving power")
        self.assertLess(distance(solved_end, source_end), 1e-3, proc.stdout)
        self.assertGreater(distance(solved_end, rest_end), 0.1, proc.stdout)
        assert_identical_bytes(self, source_out, cleared_out,
                               "a bone goal is a snapshot: --initial must not change one byte of the product")


class RefusalLeavesNoProductTest(unittest.TestCase):
    def test_a_refused_run_leaves_no_product_and_no_partial_file(self):
        #   append-chain 的末端骨名字太长（20 CP932 字节 > 15 字节的 VMD 名字段），它的动作写回去就不再是
        #   源文件的那份字节，于是 collapse 在写之前按名拒绝。这一条判的仍是那件产品级承诺：拒绝时盘上既没有
        #   产物也没有 .partial。（原来这一条用的是"附与父骨在链上"那条自检拒绝；本票之后那条拒绝在 CLI 上
        #   造不出来了：它的控制器就是那根名字过长的末端骨，给它写键这一步本身就会毁掉源字节。）
        graph = tmp_path("append-in-chain.ikgraph")
        output = tmp_path("append-in-chain.vmd")
        for stale in (output, output + ".partial"):
            if os.path.exists(stale):
                os.remove(stale)
        #   这份模型的末端骨名字是 20 个 CP932 字节（> VMD 的 15 字节名字段），所以给它写键这一步之后
        #   动作就不再是源文件的那份字节：折叠在写产物之前按名拒绝。
        #   （原来这一条用的是"附与父骨在链上，自检拒绝"；本票之后那条路在 CLI 上造不出来了 —— 骨目标走快照，
        #   快照的产物就等于求值器的答案，自检会放行。见票面"判不了什么"。）
        self.assertEqual(convert(APPEND_MODEL, APPEND_MOTION, "parent,rotate_child", APPEND_END, graph).returncode, 0)
        keyed = tmp_path("append-in-chain-keyed.vmd")
        wrote = key_the_controller(APPEND_MODEL, APPEND_MOTION, APPEND_GOAL_BONE, 10, APPEND_CONTROLLER_KEY, keyed)
        self.assertEqual(wrote.returncode, 0, wrote.stdout + wrote.stderr)
        proc = collapse(APPEND_MODEL, keyed, output, "--bindings", graph)
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("collapse.source_not_reproducible", proc.stdout + proc.stderr,
                      "the refusal came from somewhere else:\n%s" % (proc.stdout + proc.stderr))
        self.assertFalse(os.path.exists(output), "the refused run left the product on disk: %s" % output)
        self.assertFalse(os.path.exists(output + ".partial"), "the refused run left a .partial on disk")
        print("REFUSAL append-chain (its end bone name does not fit the VMD field): rc=%d, no product on disk and "
              "no .partial" % proc.returncode)

    def test_a_successful_collapse_replaces_an_existing_output_and_leaves_no_partial(self):
        graph = tmp_path("replace.ikgraph")
        output = tmp_path("replace.vmd")
        partial = output + ".partial"
        self.assertEqual(convert(LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END, graph).returncode, 0)
        keyed = tmp_path("replace-keyed.vmd")
        self.assertEqual(key_the_controller(LEG_MODEL, LEG_MOTION, IK_NAME, 12, CONTROLLER_AT_GOAL, keyed).returncode, 0)
        first = collapse(LEG_MODEL, keyed, output, "--bindings", graph)
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        first_bytes = read_bytes(output)
        second = collapse(LEG_MODEL, keyed, output, "--bindings", graph)
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        self.assertEqual(read_bytes(output), first_bytes, "what is written the second time must be byte for byte identical to the first")
        self.assertFalse(os.path.exists(partial), "a .partial must not be left behind after success")
        print("PRODUCT the same-name output was written twice: both replace cleanly (%d bytes, sha256=%s), no .partial left behind"
              % (len(first_bytes), sha256_file(output)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
