#!/usr/bin/env python3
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

import hashing  # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
TMP = os.path.join(ROOT, "build", "test-tmp", "whole-motion")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")

LEG_MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")
LEG_MOTION = os.path.join(FIXTURES, "single-leg-ik.vmd")
TOGGLE_ON_MOTION = os.path.join(FIXTURES, "ik-toggle-on-nocam.vmd")
TOGGLE_OFF_MOTION = os.path.join(FIXTURES, "ik-toggle-off-nocam.vmd")
APPEND_MODEL = os.path.join(FIXTURES, "append-chain.pmx")

HIP, KNEE, ANKLE, TOE, IK_BONE = 1, 2, 3, 4, 5
HIP_NAME, KNEE_NAME, ANKLE_NAME, TOE_NAME, IK_NAME = "左足", "左ひざ", "左足首", "左つま先", "左足ＩＫ"
LEG_CHAIN, LEG_END = "hip,knee", "ankle"
GOAL_MOVED = "0.8,0.45,0"

TOL_POSITION = 1.0e-4
TOL_ROTATION_DEGREES = 1.0e-3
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


sha256_file = hashing.sha256_file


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


VMD_BONE_STRIDE = 111


def vmd_name(text):
    return text.encode("cp932")[:15].ljust(15, b"\x00")


def write_vmd(path, model_name, bone_keys=(), ik_keys=(), ik_visible=1):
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
    out += struct.pack("<I", 0)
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


def vmd_ik_section_offset(data):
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
    data = read_bytes(path)
    offset = vmd_ik_section_offset(data)
    inner = bytearray(data)
    inner[offset:offset + 4] = struct.pack("<I", 0)
    with open(out_path, "wb") as handle:
        handle.write(bytes(inner[:offset + 4]))
    return out_path


def ik_state_at(records, bone_name, frame):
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


def dump_world(model, motion, tag, start=0, end=30):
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
    dot = sum(a[i] * b[i] for i in range(4))
    if dot < 0.0:
        dot = -dot
    sin_q = math.sqrt(max(0.0, 1.0 - dot * dot))
    return math.degrees(2.0 * math.atan2(sin_q, dot))


def world_position(m):
    return (m[3], m[7], m[11])


def compare_poses(before, after, label, skip_frames=()):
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


def build_graph(tag, motion=LEG_MOTION, model=LEG_MODEL, *extra):
    graph = tmp_path(tag + ".ikgraph")
    proc = convert(model, motion, graph, *extra)
    if proc.returncode != 0:
        raise AssertionError("fk_to_ik failed: %s%s" % (proc.stdout, proc.stderr))
    return graph


def whole_motion_pipeline(tag, motion=LEG_MOTION, goal_frame=None, goal=None, *extra):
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
    graph = build_graph(tag, motion)
    mark = take_over(LEG_MODEL, graph, "--frame", str(frame), "--goal", GOAL_MOVED)
    if mark.returncode != 0:
        raise AssertionError("ik_takeover failed: %s%s" % (mark.stdout, mark.stderr))
    output = tmp_path(tag + ".vmd")
    proc = collapse(LEG_MODEL, motion, output, "--bindings", graph, *extra)
    return output, proc


class MmdmTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.path.exists(MMDM):
            raise unittest.SkipTest("mmdm.exe is missing: %s (build it with cmd //c \"tools\\build.bat\")" % MMDM)
        ensure_tmp()


class WholeMotionConversionTest(MmdmTestCase):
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


class WholeMotionFoldTest(MmdmTestCase):
    def test_a_single_frame_takeover_keeps_every_other_frame_at_the_source_pose(self):
        output, proc = single_frame_pipeline("fold-single", LEG_MOTION)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        source = dump_world(LEG_MODEL, LEG_MOTION, "fold-single-src")
        product = dump_world(LEG_MODEL, output, "fold-single-out")
        worst_pos, worst_rot = compare_poses(source, product, "fold-single", skip_frames=[12])
        self.assertLess(worst_pos[0], TOL_POSITION, proc.stdout)
        self.assertLess(worst_rot[0], TOL_ROTATION_DEGREES, proc.stdout)
        moved = changed_frames(source, product)
        print("FOLD single frame 12: frames whose POSE differs beyond tolerance = %s" % moved)
        self.assertEqual(moved, [12], "只接管了一帧 ⇒ 只有那一帧的姿势可以变")
        self.assertIn("collapse.pmx_ik.whole_motion:", proc.stdout)
        goal = tuple(float(v) for v in GOAL_MOVED.split(","))
        reach = math.dist(world_position(product[(12, ANKLE_NAME)]), goal)
        print("FOLD single frame 12: effector to the given goal=%.9g" % reach)
        self.assertLess(reach, TOL_POSITION, proc.stdout)

    def test_the_whole_motion_reproduces_the_source_pose_at_every_frame(self):
        output, marks, proc = whole_motion_pipeline("fold-whole-snapshot", LEG_MOTION)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        source = dump_world(LEG_MODEL, LEG_MOTION, "fold-whole-src")
        product = dump_world(LEG_MODEL, output, "fold-whole-out")
        worst_pos, worst_rot = compare_poses(source, product, "fold-whole-snapshot")
        self.assertLess(worst_pos[0], TOL_POSITION, proc.stdout)
        self.assertLess(worst_rot[0], TOL_ROTATION_DEGREES, proc.stdout)
        self.assertEqual(selfcheck(proc.stdout)["frames"], 31, proc.stdout)

    def test_a_source_with_the_ik_on_the_whole_time_is_folded_too(self):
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


class PureFkDisclosureTest(MmdmTestCase):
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


class CounterProofTest(MmdmTestCase):
    def test_without_the_fold_the_untouched_frames_drift(self):
        output, proc = single_frame_pipeline("no-fold", LEG_MOTION, 12, "--pmx_ik_fold", "off")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("pmx_ik_fold=off", proc.stdout)
        check = selfcheck(proc.stdout)
        self.assertLess(check["position"], 1e-4, proc.stdout)
        self.assertEqual(check["frames"], 1, proc.stdout)
        source = dump_world(LEG_MODEL, LEG_MOTION, "no-fold-src")
        product = dump_world(LEG_MODEL, output, "no-fold-out")
        worst_pos, worst_rot = compare_poses(source, product, "no-fold")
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
    def test_with_the_whole_motion_taken_over_the_knob_is_inert_and_the_product_stays_correct(self):
        output, marks, proc = whole_motion_pipeline("inert", LEG_MOTION, 12, GOAL_MOVED, "--pmx_ik_fold", "off")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("pmx_ik_fold=off", proc.stdout)
        records = parse_vmd_ik(output)["records"]
        states = sorted({ik_state_at(records, IK_NAME, frame) for frame in range(0, 31)})
        print("INERT (--frames all + --pmx_ik_fold off): sampled IK state over 0..30 = %s, ik record frames = %s"
              % (states, sorted({entry["frame"] for entry in records})))
        self.assertEqual(states, [False], "整段都不解算那根模型自带 IK（所以消费者看到的还是纯 FK）")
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


class PmxStaysUntouchedTest(MmdmTestCase):
    def _read_only_copy(self, tag):
        ensure_tmp()
        copy = tmp_path(tag + ".pmx")
        if os.path.exists(copy):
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
        with self.assertRaises(PermissionError):
            open(model, "wb")
        print("PMX read-only counter proof: opening it for writing raises PermissionError "
              "(so 'nobody wrote it' is not vacuous)")


class BaselineNotRelaxedTest(MmdmTestCase):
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
    HARNESS = os.path.join(ROOT, "tools", "blender_motion_check.bat")
    COMPARE_BANNER = "compare (world matrices to deformation matrices, tolerance "
    REDIRECT_TAIL = re.compile(r"[ ]+1>&2[ ]*$")

    def _env(self, extra=None):
        env = {
            "SystemRoot": os.environ.get("SystemRoot", "C:\\Windows"),
            "PATH": os.environ.get("PATH", ""),
            "PATHEXT": os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD"),
            "COMSPEC": os.environ.get("COMSPEC", "C:\\Windows\\System32\\cmd.exe"),
        }
        env.update(extra or {})
        return env

    def _echo_lines(self, path):
        lines = []
        for raw in io.open(path, encoding="utf-8").read().splitlines():
            stripped = raw.strip()
            if stripped.lower() == "echo":
                continue
            if stripped.lower().startswith("echo "):
                lines.append(stripped)
        return lines

    def _expected_text(self, line):
        return self.REDIRECT_TAIL.sub("", line[5:]).replace("^", "")

    def _probe_line(self, line, work, extra_env=None):
        before = sorted(os.listdir(work))
        proc = subprocess.run("cmd /c " + line, cwd=work, env=self._env(extra_env),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        after = sorted(os.listdir(work))
        return proc, before, after

    def test_every_echo_line_prints_its_text_and_creates_no_file(self):
        work = tmp_path("bat-probe")
        os.makedirs(work, exist_ok=True)
        for stale in os.listdir(work):
            os.remove(os.path.join(work, stale))
        lines = self._echo_lines(self.HARNESS)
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
        work = tmp_path("bat-cwd")
        os.makedirs(work, exist_ok=True)
        for stale in os.listdir(work):
            os.remove(os.path.join(work, stale))
        before = sorted(os.listdir(work))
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
        text = io.open(self.HARNESS, encoding="utf-8").read()
        hits = re.findall(r"--(?:out|output|output-dir)[ ]+(\"[^\"]*\"|[^ \r\n]+)", text)
        self.assertGreaterEqual(len(hits), 4, "没读到 --out/--output 的落点（bat 被改了？）：%s" % hits)
        for target in hits:
            print("BAT-PATHS: --out/--output -> %s" % target)
            self.assertTrue(target.startswith('"%WORK%\\'),
                            "输出落点不在 %%WORK%% 下（会把文件写进调用者目录）：%s" % target)


APPEND_CHAIN, APPEND_END = "parent,rotate_child", "long_name"
# 64 字节插值块的规范布局（VMD 格式；同 src/io/vmd_file.cpp 的 canonical_bone_interpolation_block）
DEFAULT_KEY_CURVES = ((20, 20, 107, 107), (20, 20, 107, 107), (20, 20, 107, 107), (20, 20, 107, 107))


def bone_records_of(blob):
    count = struct.unpack_from("<i", blob, 50)[0]
    out = []
    for index in range(count):
        rec = blob[54 + index * 111:54 + (index + 1) * 111]
        name = rec[:15].split(b"\x00", 1)[0].decode("cp932", "replace")
        out.append((name, struct.unpack_from("<I", rec, 15)[0], rec))
    return out


def record_curves(rec):
    blk = rec[47:111]
    return tuple(tuple(blk[c * 16:c * 16 + 16][k] for k in (0, 4, 8, 12)) for c in range(4))


def canonical_curve_block(curves):
    (xx1, xy1, xx2, xy2), (yx1, yy1, yx2, yy2), (zx1, zy1, zx2, zy2), (rx1, ry1, rx2, ry2) = curves
    rows = [[xx1, yx1, 0, 0, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2],
            [yx1, zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0],
            [zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0],
            [rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0, 0]]
    return bytes(v for row in rows for v in row)


class InsertedLinkKeyCurvesTest(MmdmTestCase):
    @classmethod
    def setUpClass(cls):
        super(InsertedLinkKeyCurvesTest, cls).setUpClass()
        cls.model = os.path.join(FIXTURES, "append-chain.pmx")
        cls.source = os.path.join(FIXTURES, "append-chain.vmd")

    def test_the_python_layout_matches_the_frozen_golden_block(self):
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
        left_curves = record_curves(source_keys[("親", 0)])
        right_curves = record_curves(source_keys[("親", 20)])
        self.assertNotEqual(left_curves, right_curves, "亲@0 与 親@20 的曲线相同 ⇒ 这条判据抓不住右邻优先")
        self.assertNotEqual(right_curves, DEFAULT_KEY_CURVES, "親@20 的曲线就是默认曲线 ⇒ 抓不住右邻优先")
        checked = 0
        for name, frame, rec in product:
            if (name, frame) in source_keys:
                continue
            if name != "親":
                continue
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
