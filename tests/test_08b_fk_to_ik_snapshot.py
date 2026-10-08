#!/usr/bin/env python3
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

HIP, KNEE, ANKLE, TOE, IK_BONE = 1, 2, 3, 4, 5
HIP_NAME, KNEE_NAME, ANKLE_NAME, IK_NAME = "左足", "左ひざ", "左足首", "左足ＩＫ"
LEG_CHAIN, LEG_END = "hip,knee", "ankle"
APPEND_CHAIN, APPEND_END = "parent,rotate_child,move_child", "long_name"

GOAL_MOVED = "0.8,0.45,0"
IK_OFF_FRAME, IK_ON_FRAME = 12, 20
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


def run_mmdm(*argv, timeout=600):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=ROOT)


sha256_file = hashing.sha256_file


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def convert(model, motion, chain, end, bindings, *extra):
    return run_mmdm("fk_to_ik", "--model", model, "--motion", motion, "--chain", chain, "--end", end,
                    "--bindings", bindings, *extra)


def take_over(model, bindings, *argv):
    return run_mmdm("ik_takeover", "--model", model, "--bindings", bindings, *argv)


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


# VMD 的字节布局（同 src/io/vmd_file.cpp 的写侧与 src/io/vmd_reader.cpp 的重走原始字节那几段）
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
        self.assertIn("fk_to_ik.takeover: frames=0", proc.stdout)
        after = sha256_file(LEG_MOTION)
        print("CONVERT motion sha256 %s -> %s (unchanged=%s)" % (before, after, before == after))
        self.assertEqual(before, after, "the transform rewrote the bytes of the motion file: it is only allowed to write the constraint graph")
        text = read_text(self.graph)
        raw = read_bytes(self.graph)
        print("GRAPH %d bytes %d lines, head=%r" % (len(raw), text.count("\n"), text.splitlines()[0]))
        self.assertTrue(text.startswith("mmdm.ik.constraint-graph/1\n"))
        self.assertIn("takeover.count=0\n", text)
        self.assertIn("constraint.0.link.1.lower.degrees=-180,0,0\n", text)
        self.assertNotIn(b"Vocaloid Motion Data", raw)
        self.assertFalse(raw.startswith(b"Pmx "), raw[:4])
        again = tmp_path("convert-again.ikgraph")
        second = convert(LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END, again, "--limits", "knee=-180,0,0,-0.5,0,0")
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        assert_identical_bytes(self, self.graph, again, "two conversions of the same input")

    def test_deleting_the_constraint_graph_does_not_change_the_deliverable(self):
        with_graph = tmp_path("delete-with-graph.vmd")
        without_graph = tmp_path("delete-without-graph.vmd")
        after_delete = tmp_path("delete-after.vmd")
        self.assertEqual(convert(LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END, self.graph).returncode, 0)
        first = collapse(LEG_MODEL, LEG_MOTION, with_graph, "--bindings", self.graph)
        second = collapse(LEG_MODEL, LEG_MOTION, without_graph)
        for proc in (first, second):
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        os.remove(self.graph)
        third = collapse(LEG_MODEL, LEG_MOTION, after_delete)
        self.assertEqual(third.returncode, 0, third.stdout + third.stderr)
        print("DELETE-GRAPH sizes=%s" % [os.path.getsize(p) for p in (LEG_MOTION, with_graph, without_graph,
                                                                     after_delete)])
        assert_identical_bytes(self, LEG_MOTION, with_graph, "collapse with the constraint graph vs the input")
        assert_identical_bytes(self, LEG_MOTION, without_graph, "collapse without the constraint graph vs the input")
        assert_identical_bytes(self, LEG_MOTION, after_delete, "collapse after deleting the constraint graph vs the input")
        self.assertNotIn(b"mmdm.ik.constraint-graph", read_bytes(with_graph))
        self.assertNotIn(b"constraint.0.link", read_bytes(with_graph))

    def test_conversion_refuses_an_illegal_chain_and_writes_no_graph(self):
        illegal = tmp_path("illegal.ikgraph")
        if os.path.exists(illegal):
            os.remove(illegal)
        proc = convert(LEG_MODEL, LEG_MOTION, "knee,hip", LEG_END, illegal)
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("internal_ik.invalid_constraint", proc.stdout)
        self.assertFalse(os.path.exists(illegal), "a constraint that cannot run must not leave a constraint graph behind")

    def test_conversion_refuses_a_goal_and_a_goal_bone_together(self):
        proc = convert(LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END, tmp_path("both-goals.ikgraph"),
                       "--goal", GOAL_MOVED, "--goal_bone", "ankle")
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("at most one of --goal", proc.stdout)

    def test_conversion_requires_a_bindings_path(self):
        proc = run_mmdm("fk_to_ik", "--model", LEG_MODEL, "--motion", LEG_MOTION, "--chain", LEG_CHAIN,
                        "--end", LEG_END)
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("--bindings", proc.stdout + proc.stderr)


class RoundTripByteIdentityTest(unittest.TestCase):
    def _round_trip(self, tag, model, motion, chain, end):
        graph = tmp_path(tag + ".ikgraph")
        output = tmp_path(tag + "-collapsed.vmd")
        conversion = convert(model, motion, chain, end, graph)
        self.assertEqual(conversion.returncode, 0, conversion.stdout + conversion.stderr)
        proc = collapse(model, motion, output, "--bindings", graph)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("collapse.baseline:", proc.stdout)
        self.assertIn("identical=true", proc.stdout)
        self.assertIn("collapse.takeover: frames=0", proc.stdout)
        return output, proc

    def _assert_round_trip_identity(self, tag, model, motion, chain, end):
        output, proc = self._round_trip(tag, model, motion, chain, end)
        print("ROUNDTRIP %-14s source=%d bytes sha256=%s | collapsed=%d bytes sha256=%s"
              % (tag, os.path.getsize(motion), sha256_file(motion), os.path.getsize(output), sha256_file(output)))
        assert_identical_bytes(self, motion, output, "convert -> collapse right away (%s)" % tag)

    def test_repo_fixture_single_leg_ik(self):
        self._assert_round_trip_identity("single-leg-ik", LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END)

    def test_repo_fixture_append_chain(self):
        self._assert_round_trip_identity("append-chain", APPEND_MODEL, APPEND_MOTION, APPEND_CHAIN, APPEND_END)

    def test_the_untouched_frames_are_the_sources_own_111_byte_records(self):
        dense = dense_leg_motion(tmp_path("dense-identity.vmd"))
        output, _ = self._round_trip("dense-identity", LEG_MODEL, dense, LEG_CHAIN, LEG_END)
        source_records = {(k["name"], k["frame"]): k["raw"] for k in parse_vmd(dense)["bones"]}
        output_records = {(k["name"], k["frame"]): k["raw"] for k in parse_vmd(output)["bones"]}
        self.assertEqual(len(source_records), 62)
        self.assertEqual(source_records, output_records)
        print("ROUNDTRIP %d bone records identical byte for byte (111 bytes each)" % len(source_records))


class TakeoverBoundaryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dense = dense_leg_motion(tmp_path("dense-boundary.vmd"))

    def _takeover(self, tag, motion, *argv):
        graph = tmp_path(tag + ".ikgraph")
        output = tmp_path(tag + "-collapsed.vmd")
        self.assertEqual(convert(LEG_MODEL, motion, LEG_CHAIN, LEG_END, graph).returncode, 0)
        marked = take_over(LEG_MODEL, graph, *argv)
        self.assertEqual(marked.returncode, 0, marked.stdout + marked.stderr)
        proc = collapse(LEG_MODEL, motion, output, "--bindings", graph)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        print("TAKEOVER %s mark=%s" % (tag, marked.stdout.strip().splitlines()[-1]))
        return output, proc

    def test_dense_motion_only_that_frames_keys_change(self):
        output, proc = self._takeover("dense-mark12", self.dense, "--frame", "12", "--goal", GOAL_MOVED)
        frames, details = bone_key_diff(self.dense, output)
        print("BOUNDARY dense changed frames=%s details=%s" % (frames, details))
        print("BOUNDARY tool said %s" % tool_diff(proc.stdout))
        self.assertEqual(frames, [12], "only the key at frame 12 may differ")
        self.assertEqual(sorted(d[0] for d in details), sorted([HIP_NAME, KNEE_NAME]))
        self.assertEqual({d[2] for d in details}, {"changed"})
        source, collapsed = parse_vmd(self.dense), parse_vmd(output)
        self.assertEqual(source["size"], collapsed["size"])
        self.assertEqual(source["tail"], collapsed["tail"], "the bytes after the bone section must not change")
        untouched = {(k["name"], k["frame"]): k["raw"] for k in source["bones"] if k["frame"] != 12}
        after = {(k["name"], k["frame"]): k["raw"] for k in collapsed["bones"] if k["frame"] != 12}
        self.assertEqual(untouched, after)
        print("BOUNDARY %d untouched records byte identical; %d changed records at frame 12"
              % (len(untouched), len(details)))
        self.assertEqual(tool_diff(proc.stdout)["frames"], [12])
        self.assertEqual(tool_diff(proc.stdout)["changed"], 2)
        self.assertEqual(tool_diff(proc.stdout)["added"], 0)

    def test_dense_motion_only_that_frames_pose_changes(self):
        output, proc = self._takeover("dense-pose12", self.dense, "--frame", "12", "--goal", GOAL_MOVED)
        source_world = dump_world_matrices(LEG_MODEL, self.dense, "dense-pose-src", 0, 30)
        output_world = dump_world_matrices(LEG_MODEL, output, "dense-pose-out", 0, 30)
        changed = sorted(frame for frame in source_world if source_world[frame] != output_world[frame])
        print("BOUNDARY dense pose changed frames=%s (of %d)" % (changed, len(source_world)))
        self.assertEqual(changed, [12])
        for frame in (0, 11, 13, 30):
            self.assertEqual(source_world[frame], output_world[frame], "the pose of frame %d must be bit for bit identical" % frame)
        print("BOUNDARY frame 11 hip matrix identical: %s" % (source_world[11][HIP] == output_world[11][HIP]))
        solves = solve_lines(proc.stdout)
        self.assertEqual([entry["frame"] for entry in solves], [12])
        self.assertLess(solves[0]["residual"], 1e-4)
        self.assertTrue(solves[0]["moved"])
        self.assertLess(selfcheck(proc.stdout)["position"], 1e-4)

    def test_sparse_repo_fixture_changes_only_that_frames_pose_and_reports_the_segment(self):
        output, proc = self._takeover("sparse-mark12", LEG_MOTION, "--frame", "12", "--goal", GOAL_MOVED)
        source, collapsed = parse_vmd(LEG_MOTION), parse_vmd(output)
        frames, details = bone_key_diff(LEG_MOTION, output)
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
        source_world = dump_world_matrices(LEG_MODEL, LEG_MOTION, "sparse-pose-src", 0, 30)
        output_world = dump_world_matrices(LEG_MODEL, output, "sparse-pose-out", 0, 30)
        bit_different = sorted(frame for frame in source_world if source_world[frame] != output_world[frame])
        moved = sorted(frame for frame in source_world
                       if pose_over_tolerance(source_world[frame], output_world[frame]))
        print("BOUNDARY sparse pose: frames over tolerance=%s (frames with any bit difference=%s)"
              % (moved, bit_different))
        self.assertEqual(moved, [12], "only the pose of the taken-over frame may exceed the tolerance")
        self.assertEqual(source_world[0][0], output_world[0][0])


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

    def test_conversion_and_collapse_keep_the_twist_bit_for_bit(self):
        graph = tmp_path("twist.ikgraph")
        output = tmp_path("twist-collapsed.vmd")
        self.assertEqual(convert(LEG_MODEL, self.twist, LEG_CHAIN, LEG_END, graph).returncode, 0)
        proc = collapse(LEG_MODEL, self.twist, output, "--bindings", graph)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        print("TWIST roundtrip sha256 %s == %s" % (sha256_file(self.twist), sha256_file(output)))
        assert_identical_bytes(self, self.twist, output, "convert -> collapse of the twist motion")
        source_record = [k for k in parse_vmd(self.twist)["bones"] if k["name"] == HIP_NAME and k["frame"] == 0][0]
        output_record = [k for k in parse_vmd(output)["bones"] if k["name"] == HIP_NAME and k["frame"] == 0][0]
        self.assertEqual(source_record["raw"], output_record["raw"])
        rolled = quat_from_matrix(dump_world_matrices(LEG_MODEL, output, "twist-out-pose", 0, 30)[0][HIP])
        print("TWIST hip roll after the round trip=%.6f deg (quat=%s)"
              % (quat_angle_degrees(rolled, (0.0, 0.0, 0.0, 1.0)), rolled))
        self.assertAlmostEqual(quat_angle_degrees(rolled, (0.0, 0.0, 0.0, 1.0)), TWIST_DEGREES, places=2)

    def test_twist_is_the_initial_value_of_the_solve(self):
        goal = ("--frame", "12", "--goal", GOAL_MOVED)

        def solve_with(tag, motion, *extra):
            graph = tmp_path(tag + ".ikgraph")
            output = tmp_path(tag + "-collapsed.vmd")
            self.assertEqual(convert(LEG_MODEL, motion, LEG_CHAIN, LEG_END, graph).returncode, 0)
            marked = take_over(LEG_MODEL, graph, *goal)
            self.assertEqual(marked.returncode, 0, marked.stdout + marked.stderr)
            proc = collapse(LEG_MODEL, motion, output, "--bindings", graph, *extra)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            solves = solve_lines(proc.stdout)
            self.assertEqual(len(solves), 1, proc.stdout)
            world = dump_world_matrices(LEG_MODEL, output, tag + "-world", 12, 12)[12]
            return {"output": output, "proc": proc, "solve": solves[0], "world": world,
                    "hip": quat_from_matrix(world[HIP]), "end": world_position(world[ANKLE])}

        baseline = solve_with("initial-baseline", self.baseline)
        source = solve_with("initial-source", self.twist)
        cleared = solve_with("initial-cleared", self.twist, "--initial", "cleared")
        print("INITIAL residual: baseline=%.9g source=%.9g cleared=%.9g"
              % (baseline["solve"]["residual"], source["solve"]["residual"], cleared["solve"]["residual"]))
        print("INITIAL hip roll: source vs cleared=%.6f deg | source vs baseline=%.6f deg | cleared vs baseline=%.6f deg"
              % (quat_angle_degrees(source["hip"], cleared["hip"]),
                 quat_angle_degrees(source["hip"], baseline["hip"]),
                 quat_angle_degrees(cleared["hip"], baseline["hip"])))
        print("INITIAL end position delta: source vs cleared=%.9g | source vs baseline=%.9g"
              % (distance(source["end"], cleared["end"]), distance(source["end"], baseline["end"])))
        for entry in (baseline, source, cleared):
            self.assertEqual(entry["solve"]["outcome"], "converged")
            self.assertLess(entry["solve"]["residual"], 1e-4)
        self.assertLess(distance(source["end"], cleared["end"]), 1e-5)
        self.assertLess(distance(source["end"], baseline["end"]), 1e-5)
        self.assertGreater(quat_angle_degrees(source["hip"], cleared["hip"]), 30.0)
        self.assertGreater(quat_angle_degrees(source["hip"], baseline["hip"]), 30.0)
        self.assertLess(quat_angle_degrees(cleared["hip"], baseline["hip"]), 1.0)

class DirtyMarkIsLoadBearingTest(unittest.TestCase):
    def test_taking_over_every_frame_is_not_a_verbatim_copy(self):
        graph = tmp_path("all-frames.ikgraph")
        output = tmp_path("all-frames-collapsed.vmd")
        clean = tmp_path("all-frames-clean.vmd")
        self.assertEqual(convert(LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END, graph).returncode, 0)
        green = collapse(LEG_MODEL, LEG_MOTION, clean, "--bindings", graph)
        self.assertEqual(green.returncode, 0, green.stdout + green.stderr)
        assert_identical_bytes(self, LEG_MOTION, clean, "the control group: no takeover")
        marked = take_over(LEG_MODEL, graph, "--frames", "0-30")
        self.assertEqual(marked.returncode, 0, marked.stdout + marked.stderr)
        proc = collapse(LEG_MODEL, LEG_MOTION, output, "--bindings", graph)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        frames, details = bone_key_diff(LEG_MOTION, output)
        print("ALL-FRAMES dirty: %s" % tool_diff(proc.stdout))
        print("ALL-FRAMES changed frames=%d first=%s last=%s" % (len(frames), frames[:4], frames[-4:]))
        print("ALL-FRAMES collapsed=%d bytes vs source=%d bytes"
              % (os.path.getsize(output), os.path.getsize(LEG_MOTION)))
        self.assertGreater(len(frames), 20, "a whole-frame takeover must really write something")
        with self.assertRaises(AssertionError):
            assert_identical_bytes(self, LEG_MOTION, output, "the all-frames takeover: this one is supposed to go red")
        print("ALL-FRAMES the byte identity assertion is RED for the all-frames case (as required)")

    def test_taking_over_a_single_frame_is_the_green_control(self):
        graph = tmp_path("one-frame.ikgraph")
        output = tmp_path("one-frame-collapsed.vmd")
        self.assertEqual(convert(LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END, graph).returncode, 0)
        self.assertEqual(take_over(LEG_MODEL, graph, "--frame", "12").returncode, 0)
        proc = collapse(LEG_MODEL, LEG_MOTION, output, "--bindings", graph)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        frames, details = bone_key_diff(LEG_MOTION, output)
        print("ONE-FRAME dirty keys (ticket 10 folds the two link tracks densely over the whole motion): %s"
              % tool_diff(proc.stdout))
        self.assertEqual(frames, list(range(0, 31)), "the dense fold of ticket 10: the chain-link bones carry keys over the whole segment")
        self.assertEqual(tool_diff(proc.stdout)["frames"], list(range(0, 31)))
        self.assertEqual(solve_lines(proc.stdout), [],
                         "a snapshot frame (no --goal) must not reach the solver: %s" % solve_lines(proc.stdout)[:2])
        takeover_lines = [line for line in proc.stdout.splitlines() if "collapse.takeover:" in line]
        self.assertTrue(takeover_lines, "no collapse.takeover line: %s" % proc.stdout[-800:])
        self.assertIn("solves=0", takeover_lines[0],
                      "solves is not 0 in a snapshot takeover run: %s" % takeover_lines[0])
        source_world = dump_world_matrices(LEG_MODEL, LEG_MOTION, "one-frame-src", 0, 30)
        output_world = dump_world_matrices(LEG_MODEL, output, "one-frame-out", 0, 30)
        moved = sorted(frame for frame in source_world
                       if pose_over_tolerance(source_world[frame], output_world[frame]))
        print("ONE-FRAME pose changed frames=%s (a snapshot takeover moves nothing)" % moved)
        self.assertEqual(moved, [])


class ModelOwnIkTest(unittest.TestCase):
    def test_a_taken_over_frame_that_the_models_own_ik_drives_gets_an_ik_off_key(self):
        graph = tmp_path("pmxik-on.ikgraph")
        output = tmp_path("pmxik-on-collapsed.vmd")
        self.assertEqual(convert(LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END, graph).returncode, 0)
        self.assertEqual(take_over(LEG_MODEL, graph, "--frame", str(IK_ON_FRAME), "--goal", GOAL_MOVED).returncode, 0)
        proc = collapse(LEG_MODEL, LEG_MOTION, output, "--bindings", graph)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("collapse.pmx_ik.whole_motion:", proc.stdout)
        self.assertIn("is OFF over the whole motion", proc.stdout)
        records = {entry["frame"]: entry["entries"] for entry in parse_vmd(output)["iks"]}
        print("PMX-IK output ik frames: %s (ticket 10: off over the whole motion)" % sorted(records))
        self.assertEqual(records[0][IK_NAME], 0, "frame 0 must be off (the sampling before the first key takes the value of the first key)")
        self.assertEqual(records[15][IK_NAME], 0, "the on of the source motion itself was rewritten to off: yielding for the whole segment")
        self.assertEqual(records[30][IK_NAME], 0)

        def state_at(frame):
            best = None
            for entry in parse_vmd(output)["iks"]:
                if entry["frame"] <= frame and (best is None or entry["frame"] > best["frame"]):
                    best = entry
            return 1 if best is None else best["entries"][IK_NAME]

        states = {state_at(frame) for frame in range(0, 31)}
        print("PMX-IK sampled state over 0..30: %s (the concession is an off record at frame 0 plus the source's "
              "own record frames; a recorder only writes at key frames)" % sorted(states))
        self.assertEqual(sorted(states), [0], "that model-native IK is not solved for the whole segment")
        self.assertLess(selfcheck(proc.stdout)["position"], 1e-4)
        world = dump_world_matrices(LEG_MODEL, output, "pmxik-on-world", IK_ON_FRAME, IK_ON_FRAME)[IK_ON_FRAME]
        reach = distance(world_position(world[ANKLE]), tuple(float(v) for v in GOAL_MOVED.split(",")))
        print("PMX-IK replay: end position error to the goal=%.9g" % reach)
        self.assertLess(reach, 1e-4)

    def test_without_the_ik_off_key_the_consumers_replay_would_not_reach_the_goal(self):
        graph = tmp_path("pmxik-on-b.ikgraph")
        output = tmp_path("pmxik-on-collapsed-b.vmd")
        self.assertEqual(convert(LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END, graph).returncode, 0)
        self.assertEqual(take_over(LEG_MODEL, graph, "--frame", str(IK_ON_FRAME), "--goal", GOAL_MOVED).returncode, 0)
        self.assertEqual(collapse(LEG_MODEL, LEG_MOTION, output, "--bindings", graph).returncode, 0)
        source = parse_vmd(LEG_MOTION)
        keys = [(record["name"], record["frame"], record["position"], record["rotation"])
                for record in parse_vmd(output)["bones"]]
        ik_keys = [(entry["frame"], [(name, enabled != 0) for name, enabled in entry["entries"].items()])
                   for entry in source["iks"]]
        rebuilt = write_vmd(tmp_path("pmxik-rebuilt.vmd"), "左脚ＩＫ", bone_keys=keys, ik_keys=ik_keys)
        kept = dump_world_matrices(LEG_MODEL, output, "pmxik-kept", IK_ON_FRAME, IK_ON_FRAME)[IK_ON_FRAME]
        replayed = dump_world_matrices(LEG_MODEL, rebuilt, "pmxik-replayed", IK_ON_FRAME, IK_ON_FRAME)[IK_ON_FRAME]
        goal = tuple(float(v) for v in GOAL_MOVED.split(","))
        print("PMX-IK counter proof: end-to-goal with the off key=%.9g, without it=%.9g"
              % (distance(world_position(kept[ANKLE]), goal), distance(world_position(replayed[ANKLE]), goal)))
        self.assertLess(distance(world_position(kept[ANKLE]), goal), 1e-4)
        self.assertGreater(distance(world_position(replayed[ANKLE]), goal), 1e-2)

    def test_a_taken_over_frame_that_is_already_ik_off_leaves_the_ik_section_alone(self):
        graph = tmp_path("pmxik-off.ikgraph")
        output = tmp_path("pmxik-off-collapsed.vmd")
        self.assertEqual(convert(LEG_MODEL, TOGGLE_OFF_MOTION, LEG_CHAIN, LEG_END, graph).returncode, 0)
        self.assertEqual(take_over(LEG_MODEL, graph, "--frame", str(IK_OFF_FRAME), "--goal", GOAL_MOVED).returncode, 0)
        proc = collapse(LEG_MODEL, TOGGLE_OFF_MOTION, output, "--bindings", graph)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        source, collapsed = parse_vmd(TOGGLE_OFF_MOTION), parse_vmd(output)
        self.assertEqual(source["iks"], collapsed["iks"], "not one byte of the IK section may move")
        self.assertEqual(source["cameras"], collapsed["cameras"])
        print("PMX-IK frame %d: the IK section is untouched (%d entries) because the source says off the whole time"
              % (IK_OFF_FRAME, len(collapsed["iks"])))
        legacy = tmp_path("pmxik-off-legacy.vmd")
        legacy_proc = collapse(LEG_MODEL, TOGGLE_OFF_MOTION, legacy, "--bindings", graph,
                               "--pmx_ik_fold", "off")
        self.assertEqual(legacy_proc.returncode, 0, legacy_proc.stdout + legacy_proc.stderr)
        self.assertIn("state=off_in_the_source", legacy_proc.stdout)
        self.assertEqual(parse_vmd(legacy)["iks"], source["iks"], "on the counter-evidence path the IK section likewise keeps the state of the source motion")


class CollapseGuardsTest(unittest.TestCase):
    def test_a_source_motion_that_cannot_be_reproduced_byte_for_byte_is_refused(self):
        interleaved = write_vmd(tmp_path("interleaved.vmd"), "付与チェーン",
                               bone_keys=[("親", 0, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0)),
                                          ("abcd日本語ですテスト", 10, (0.0, 0.2, 0.0), (0.0, 0.0, 0.0, 1.0)),
                                          ("親", 20, (0.0, -1.0, 0.5), (0.258819, 0.0, 0.0, 0.965926))],
                               ik_keys=[(0, [("親", True)])], ik_visible=2)
        output = tmp_path("interleaved-collapsed.vmd")
        if os.path.exists(output):
            os.remove(output)
        proc = collapse(APPEND_MODEL, interleaved, output)
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("collapse.source_not_reproducible", proc.stdout)
        self.assertFalse(os.path.exists(output), "on refusal it must not leave a product behind")
        print("GUARD interleaved source refused: %s" % proc.stdout.strip().splitlines()[-1][:150])

    def test_initial_must_be_source_or_cleared(self):
        proc = collapse(LEG_MODEL, LEG_MOTION, tmp_path("bogus-initial.vmd"), "--initial", "rest")
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("--initial must be", proc.stdout)

    def test_a_constraint_graph_built_for_another_model_is_refused(self):
        graph = tmp_path("cross-model.ikgraph")
        self.assertEqual(convert(LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END, graph).returncode, 0)
        proc = collapse(APPEND_MODEL, APPEND_MOTION, tmp_path("cross-model.vmd"), "--bindings", graph)
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("does not match", proc.stdout)
        proc2 = take_over(APPEND_MODEL, graph, "--frame", "1")
        self.assertNotEqual(proc2.returncode, 0, proc2.stdout + proc2.stderr)
        self.assertIn("does not match", proc2.stdout)

    def test_an_unknown_key_in_the_constraint_graph_is_refused(self):
        graph = tmp_path("typo.ikgraph")
        self.assertEqual(convert(LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END, graph).returncode, 0)
        write_text(graph, read_text(graph) + "takeover.frames=0\n")
        proc = collapse(LEG_MODEL, LEG_MOTION, tmp_path("typo.vmd"), "--bindings", graph)
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("unknown key 'takeover.frames'", proc.stdout)

    def test_a_misspelled_required_key_is_refused_instead_of_silently_dropping_a_dirty_mark(self):
        graph = tmp_path("misspelled.ikgraph")
        self.assertEqual(convert(LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END, graph).returncode, 0)
        write_text(graph, read_text(graph).replace("takeover.count=0", "takeover.cout=0"))
        proc = collapse(LEG_MODEL, LEG_MOTION, tmp_path("misspelled.vmd"), "--bindings", graph)
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("missing key 'takeover.count'", proc.stdout)

    def test_a_dropped_dirty_mark_line_is_refused(self):
        graph = tmp_path("dropped-mark.ikgraph")
        self.assertEqual(convert(LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END, graph).returncode, 0)
        self.assertEqual(take_over(LEG_MODEL, graph, "--frame", "12", "--goal", GOAL_MOVED).returncode, 0)
        write_text(graph, read_text(graph).replace("takeover.count=1", "takeover.count=2"))
        proc = collapse(LEG_MODEL, LEG_MOTION, tmp_path("dropped-mark.vmd"), "--bindings", graph)
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("missing key 'takeover.1.frame'", proc.stdout)

    def test_ik_takeover_refuses_a_goal_with_a_multi_frame_list(self):
        graph = tmp_path("multi-goal.ikgraph")
        self.assertEqual(convert(LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END, graph).returncode, 0)
        proc = take_over(LEG_MODEL, graph, "--frames", "1-3", "--goal", GOAL_MOVED)
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("single frame", proc.stdout)

    def test_ik_takeover_refuses_both_frame_forms_and_neither(self):
        graph = tmp_path("frame-forms.ikgraph")
        self.assertEqual(convert(LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END, graph).returncode, 0)
        neither = take_over(LEG_MODEL, graph)
        self.assertNotEqual(neither.returncode, 0, neither.stdout + neither.stderr)
        self.assertIn("exactly one of --frame", neither.stdout)
        both = take_over(LEG_MODEL, graph, "--frame", "1", "--frames", "2")
        self.assertNotEqual(both.returncode, 0, both.stdout + both.stderr)
        self.assertIn("exactly one of --frame", both.stdout)


class DeterminismTest(unittest.TestCase):
    def test_collapse_twice_is_byte_identical(self):
        graph = tmp_path("determinism.ikgraph")
        first = tmp_path("determinism-a.vmd")
        second = tmp_path("determinism-b.vmd")
        self.assertEqual(convert(LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END, graph).returncode, 0)
        self.assertEqual(take_over(LEG_MODEL, graph, "--frame", "12", "--goal", GOAL_MOVED).returncode, 0)
        a = collapse(LEG_MODEL, LEG_MOTION, first, "--bindings", graph)
        b = collapse(LEG_MODEL, LEG_MOTION, second, "--bindings", graph)
        for proc in (a, b):
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        assert_identical_bytes(self, first, second, "collapse twice")
        normalize = lambda text: text.replace(first, "<out>").replace(second, "<out>")
        self.assertEqual(normalize(a.stdout), normalize(b.stdout),
                         "the logs of collapsing the same input twice must be the same too (determinism; normalise the output paths before comparing)")
        print("DETERMINISM collapse twice: %d bytes, sha256=%s" % (os.path.getsize(first), sha256_file(first)))

    def test_the_solver_is_not_reached_when_nothing_is_taken_over(self):
        graph = tmp_path("no-solve.ikgraph")
        output = tmp_path("no-solve.vmd")
        self.assertEqual(convert(LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END, graph).returncode, 0)
        proc = collapse(LEG_MODEL, LEG_MOTION, output, "--bindings", graph)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertNotIn("collapse.solve:", proc.stdout)
        self.assertIn("0 solve(s)", proc.stdout)


class ClearedInitialIsChainScopedTest(unittest.TestCase):
    def test_cleared_clears_only_the_chain_and_the_models_own_ik_keeps_its_animated_pose(self):
        graph = tmp_path("cleared-scope.ikgraph")
        source_out = tmp_path("cleared-scope-source.vmd")
        cleared_out = tmp_path("cleared-scope-cleared.vmd")
        self.assertEqual(convert(LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END, graph,
                                 "--limits", "knee=-180,0,0,-0.5,0,0").returncode, 0)
        self.assertEqual(take_over(LEG_MODEL, graph, "--frames", "10-12").returncode, 0)
        cleared = collapse(LEG_MODEL, LEG_MOTION, cleared_out, "--bindings", graph, "--initial", "cleared")
        self.assertEqual(cleared.returncode, 0, cleared.stdout + cleared.stderr)
        source = collapse(LEG_MODEL, LEG_MOTION, source_out, "--bindings", graph)
        self.assertEqual(source.returncode, 0, source.stdout + source.stderr)
        check = selfcheck(cleared.stdout)
        self.assertLess(check["position"], 1e-4, cleared.stdout)
        self.assertLess(check["rotation"], 1e-4, cleared.stdout)
        self.assertNotIn("collapse.selfcheck.bone", cleared.stdout, cleared.stdout)
        rest = rest_positions()
        source_world = dump_world_matrices(LEG_MODEL, LEG_MOTION, "cleared-scope-src", 10, 12)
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

    def test_the_snapshot_goal_comes_from_the_source_pose_not_from_the_cleared_initial(self):
        bent = folded_leg_motion(tmp_path("folded-leg.vmd"), degrees=40.0)
        graph = tmp_path("folded-leg.ikgraph")
        output = tmp_path("folded-leg-cleared.vmd")
        self.assertEqual(convert(LEG_MODEL, bent, LEG_CHAIN, LEG_END, graph).returncode, 0)
        self.assertEqual(take_over(LEG_MODEL, graph, "--frame", "12").returncode, 0)
        proc = collapse(LEG_MODEL, bent, output, "--bindings", graph, "--initial", "cleared")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        source_end = world_position(dump_world_matrices(LEG_MODEL, bent, "folded-src", 12, 12)[12][ANKLE])
        rest_end = rest_positions()[ANKLE]
        solved_end = world_position(dump_world_matrices(LEG_MODEL, output, "folded-out", 12, 12)[12][ANKLE])
        separation = distance(source_end, rest_end)
        print("FOLDED-LEG end-effector candidate points: source pose=(%.6f,%.6f,%.6f) rest=(%.6f,%.6f,%.6f) distance=%.6f"
              % (*source_end, *rest_end, separation))
        print("FOLDED-LEG --initial cleared end effector=(%.6f,%.6f,%.6f): to the source pose %.9f, to the rest pose %.6f"
              % (*solved_end, distance(solved_end, source_end), distance(solved_end, rest_end)))
        self.assertGreater(separation, 0.1, "the two candidate points are too close, this criterion has no resolving power")
        self.assertLess(distance(solved_end, source_end), 1e-3, proc.stdout)
        self.assertGreater(distance(solved_end, rest_end), 0.1, proc.stdout)


class RefusalLeavesNoProductTest(unittest.TestCase):
    def test_a_refused_selfcheck_leaves_no_product_and_no_partial_file(self):
        graph = tmp_path("append-in-chain.ikgraph")
        output = tmp_path("append-in-chain.vmd")
        for stale in (output, output + ".partial"):
            if os.path.exists(stale):
                os.remove(stale)
        self.assertEqual(convert(APPEND_MODEL, APPEND_MOTION, "parent,rotate_child", APPEND_END, graph).returncode, 0)
        self.assertEqual(take_over(APPEND_MODEL, graph, "--frame", "10", "--goal", "0.35,0.4,0.6").returncode, 0)
        proc = collapse(APPEND_MODEL, APPEND_MOTION, output, "--bindings", graph)
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("collapse.selfcheck_failed", proc.stdout)
        self.assertIn("collapse.selfcheck.bone", proc.stdout, "on refusal it must name which bone and by how much")
        self.assertIn("was removed", proc.stdout)
        self.assertFalse(os.path.exists(output), "the self-check refused yet left the product on disk: %s" % output)
        self.assertFalse(os.path.exists(output + ".partial"), "the self-check refused yet left a .partial on disk")
        worst = max(float(value) for value in re.findall(r"position_error=(\S+)", proc.stdout))
        print("REFUSAL append-chain (the append parent is on the chain): rc=%d worst position difference=%.6f, no product on disk and no .partial"
              % (proc.returncode, worst))

    def test_a_successful_collapse_replaces_an_existing_output_and_leaves_no_partial(self):
        graph = tmp_path("replace.ikgraph")
        output = tmp_path("replace.vmd")
        partial = output + ".partial"
        self.assertEqual(convert(LEG_MODEL, LEG_MOTION, LEG_CHAIN, LEG_END, graph).returncode, 0)
        self.assertEqual(take_over(LEG_MODEL, graph, "--frame", "12", "--goal", GOAL_MOVED).returncode, 0)
        first = collapse(LEG_MODEL, LEG_MOTION, output, "--bindings", graph)
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        first_bytes = read_bytes(output)
        second = collapse(LEG_MODEL, LEG_MOTION, output, "--bindings", graph)
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        self.assertEqual(read_bytes(output), first_bytes, "what is written the second time must be byte for byte identical to the first")
        self.assertFalse(os.path.exists(partial), "a .partial must not be left behind after success")
        print("PRODUCT the same-name output was written twice: both replace cleanly (%d bytes, sha256=%s), no .partial left behind"
              % (len(first_bytes), sha256_file(output)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
