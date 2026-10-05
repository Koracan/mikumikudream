#!/usr/bin/env python3
import json
import math
import os
import re
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import ground_truth as gt  # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
TMP = os.path.join(ROOT, "build", "test-tmp", "t41-fold")

EDIT_FRAME = 100
FLOOR_FRAMES = (25, 50, 75, 100)
EDIT_DELTA_Y = 0.4
FLOOR_LINE = 1.0e-4

LEG_IK, TOE_IK = "左足ＩＫ", "左つま先ＩＫ"
LEG_LINKS = ("左足", "左ひざ", "左足首")
LEG_END, LEG_EFFECTOR = "左つま先", "左足首"
TAIL_IK, TAIL_END = "しっぽＩＫ", "しっぽ１３"
APPEND_MODEL = os.path.join(FIXTURES, "append-chain.pmx")
APPEND_MOTION = os.path.join(FIXTURES, "append-chain.vmd")
APPEND_CHAIN = "parent,rotate_child"
APPEND_END = "move_child"


def ensure_tmp():
    os.makedirs(TMP, exist_ok=True)


def tmp_path(name):
    ensure_tmp()
    return os.path.join(TMP, name)


def run_mmdm(tag, *args, timeout=1800):
    ensure_tmp()
    env = dict(os.environ)
    qt_bin = os.path.join(ROOT, ".dsh", "qt", "6.11.2", "msvc2022_64", "bin")
    if os.path.isdir(qt_bin):
        env["PATH"] = qt_bin + os.pathsep + env.get("PATH", "")
    proc = subprocess.run([MMDM] + list(args), cwd=ROOT, env=env, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)
    with open(tmp_path(tag + ".log"), "w", encoding="utf-8", newline="") as handle:
        handle.write(" ".join([MMDM] + list(args)) + "\n" + proc.stdout + proc.stderr)
    return proc


def required_motion():
    path = os.path.join(FIXTURES, "miku-leg-ik-near-reach.vmd")
    if not os.path.isfile(path):
        raise AssertionError("the in-repo motion is missing (this tree is incomplete): %s" % path)
    return path


# 一份没变过的模型被反复问同一件事：起一次进程就够，键里带上它的 mtime/大小。
# 缓存的是**输出文本**而非解析结果：每次都重新解析，调用方拿到的仍然是各不相干的一份。
INSPECTED = {}


def inspect_text(model):
    state = (os.path.getmtime(model), os.path.getsize(model))
    cached = INSPECTED.get(model)
    if cached is None or cached[0] != state:
        proc = run_mmdm("inspect", "inspect", "--model", model, "--format", "json")
        if proc.returncode != 0:
            raise AssertionError("inspect failed: %s%s" % (proc.stdout, proc.stderr))
        cached = (state, proc.stdout)
        INSPECTED[model] = cached
    return cached[1]


def inspect_bones(model):
    text = inspect_text(model)
    return json.loads(text[text.index("{"):])["models"][0]["bones"]


VMD_BONE_STRIDE = 111


def vmd_bone_tracks(path):
    with open(path, "rb") as handle:
        data = handle.read()
    offset = 50
    count = struct.unpack_from("<I", data, offset)[0]
    offset += 4
    tracks = {}
    for _ in range(count):
        name = data[offset:offset + 15].split(bytes([0]))[0].decode("cp932", "replace")
        frame = struct.unpack_from("<I", data, offset + 15)[0]
        translate = struct.unpack_from("<3f", data, offset + 19)
        rotation = struct.unpack_from("<4f", data, offset + 31)
        tracks.setdefault(name, []).append((frame, translate, rotation))
        offset += VMD_BONE_STRIDE
    return {name: sorted(entries) for name, entries in tracks.items()}


def sampled_key(tracks, name, frame):
    entries = tracks.get(name) or []
    if not entries:
        return None
    earlier = [entry for entry in entries if entry[0] <= frame]
    return earlier[-1] if earlier else entries[0]


def qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz)


def qconj(q):
    return (-q[0], -q[1], -q[2], q[3])


def qnorm(q):
    length = math.sqrt(sum(value * value for value in q))
    return tuple(value / length for value in q) if length else (0.0, 0.0, 0.0, 1.0)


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
    return qnorm(q)


def dump_world(model, motion, start, end, tag):
    output = tmp_path(tag + ".jsonl")
    proc = run_mmdm("dump_" + tag, "dump_bones", "--model", model, "--motion", motion, "--start", str(start),
                    "--end", str(end), "--output", output, "--format", "json")
    if proc.returncode != 0:
        raise AssertionError("dump_bones failed: %s%s" % (proc.stdout, proc.stderr))
    rows = {}
    with open(output, encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            row = json.loads(line)
            rows[(row["frame"], row["idx"])] = (row["bone"], row["m"])
    return rows


def position(matrix):
    return (matrix[3], matrix[7], matrix[11])


def distance(a, b):
    return math.dist(a, b)


def worst_delta(left, right, frames):
    worst = -1.0
    where = None
    missing = 0
    for (frame, index), (bone, matrix) in left.items():
        if frame not in frames:
            continue
        other = right.get((frame, index))
        if other is None:
            missing += 1
            continue
        delta = distance(position(matrix), position(other[1]))
        if delta > worst:
            worst, where = delta, "frame=%d bone=%s" % (frame, bone)
    return worst, where, missing


def worst_delta_of_bones(left, right, frame, bones):
    worst = -1.0
    where = None
    for index in bones:
        left_row = left.get((frame, index))
        right_row = right.get((frame, index))
        if left_row is None or right_row is None:
            continue
        delta = distance(position(left_row[1]), position(right_row[1]))
        if delta > worst:
            worst, where = delta, "frame=%d bone=%s" % (frame, left_row[0])
    return worst, where


class Asset(object):
    def __init__(self, tag, model, motion, chain, end, goal_bone, ik_bone, effector, delta_y):
        self.tag = tag
        self.model = model
        self.motion = motion
        self.chain = list(chain)
        self.end = end
        self.goal_bone = goal_bone
        self.ik_bone = ik_bone
        self.effector = effector
        self.delta_y = delta_y


def index_of(bones, name):
    for bone in bones:
        if bone["name"] == name:
            return bone["index"]
    raise AssertionError("the PMX has no such bone: %s" % name)


def miku_assets():
    model = gt.require_miku()
    motion = required_motion()
    bones = inspect_bones(model)
    by_name = {bone["name"]: bone for bone in bones}
    leg_ik = by_name[LEG_IK]["ik"]
    toe_ik = by_name[TOE_IK]["ik"]
    leg_joints = sorted(bones[joint["bone"]]["name"] for joint in leg_ik["joints"])
    toe_joints = sorted(bones[joint["bone"]]["name"] for joint in toe_ik["joints"])
    if leg_joints != sorted([LEG_LINKS[0], LEG_LINKS[1]]) or toe_joints != [LEG_LINKS[2]]:
        raise AssertionError("the leg IK joint set of the PMX changed: %s / %s "
                             "(this sample's criteria have to be updated along with it)"
                             % (leg_joints, toe_joints))
    tail_ik = by_name[TAIL_IK]["ik"]
    tail_chain = [bones[joint["bone"]]["name"] for joint in reversed(tail_ik["joints"])]
    tail_end = bones[tail_ik["target"]]["name"]
    if tail_end != TAIL_END or len(tail_chain) != 12:
        raise AssertionError("the tail chain of the PMX changed: end=%s links=%d"
                             % (tail_end, len(tail_chain)))
    return [
        Asset("leg", model, motion, LEG_LINKS, LEG_END, LEG_IK, LEG_IK, LEG_EFFECTOR, EDIT_DELTA_Y),
        Asset("tail", model, motion, tail_chain, tail_end, TAIL_IK, TAIL_IK, tail_end, EDIT_DELTA_Y),
    ]


def bones_of(asset):
    return inspect_bones(asset.model)


def link_subtree(asset):
    bones = bones_of(asset)
    links = {index_of(bones, name) for name in asset.chain}
    children = {}
    for bone in bones:
        children.setdefault(bone["parent"], []).append(bone["index"])
    seen = set()
    stack = list(links)
    while stack:
        current = stack.pop()
        if current in seen or current < 0:
            continue
        seen.add(current)
        stack.extend(children.get(current, []))
    return sorted(seen)


def append_closure(asset):
    bones = bones_of(asset)
    links = {index_of(bones, name) for name in asset.chain}
    children = {}
    for bone in bones:
        children.setdefault(bone["parent"], []).append(bone["index"])
    roots = []
    for bone in bones:
        append = bone.get("append") or {}
        if append.get("external") or append.get("parent", -1) < 0:
            continue
        if not (append.get("orientation") or append.get("translation")):
            continue
        if append["parent"] in links:
            roots.append(bone["index"])
    seen = set()
    stack = list(roots)
    while stack:
        current = stack.pop()
        if current in seen or current < 0:
            continue
        seen.add(current)
        stack.extend(children.get(current, []))
    return sorted(seen)


def fk_to_ik(asset, tag, chain, end, goal_bone):
    graph = tmp_path(tag + ".ikgraph")
    proc = run_mmdm("fk_" + tag, "fk_to_ik", "--model", asset.model, "--motion", asset.motion,
                    "--chain", ",".join(chain), "--end", end, "--goal_bone", goal_bone,
                    "--bindings", graph)
    if proc.returncode != 0:
        raise AssertionError("fk_to_ik failed: %s%s" % (proc.stdout, proc.stderr))
    return graph


def take_over(tag, model, graph, *extra):
    proc = run_mmdm(tag, "ik_takeover", "--model", model, "--bindings", graph, *extra)
    return proc


def collapse(tag, model, motion, graph):
    output = tmp_path(tag + ".vmd")
    for stale in (output, output + ".partial"):
        if os.path.exists(stale):
            os.remove(stale)
    proc = run_mmdm(tag, "collapse", "--model", model, "--motion", motion, "--bindings", graph,
                    "--output", output)
    return proc, (output if os.path.exists(output) else None)


def edit_key(tag, model, motion, bone, frame, delta_y):
    tracks = vmd_bone_tracks(motion)
    sampled = sampled_key(tracks, bone, frame)
    base = sampled[1] if sampled is not None else (0.0, 0.0, 0.0)
    target = (base[0], base[1] + delta_y, base[2])
    output = tmp_path(tag + ".vmd")
    proc = run_mmdm(tag, "motion_set_key", "--model", model, "--motion", motion, "--output", output,
                    "--bone", bone, "--frame", str(frame), "--translation",
                    "%.9g,%.9g,%.9g" % target)
    if proc.returncode != 0:
        raise AssertionError("motion_set_key failed: %s%s" % (proc.stdout, proc.stderr))
    return output, base, target


def solve_lines(text):
    return [line for line in text.splitlines() if "collapse.solve:" in line]


def selfcheck_line(text):
    for line in text.splitlines():
        if "collapse.selfcheck:" in line:
            return line
    raise AssertionError("no collapse.selfcheck line: %s" % text)


_PIPELINES = {}


def pipeline(asset):
    if asset.tag in _PIPELINES:
        return _PIPELINES[asset.tag]
    graph = fk_to_ik(asset, asset.tag + "-fold", asset.chain, asset.end, asset.goal_bone)
    marked = take_over("t41-%s-takeover" % asset.tag, asset.model, graph, "--frame", str(EDIT_FRAME))
    if marked.returncode != 0:
        raise AssertionError("ik_takeover failed: %s%s" % (marked.stdout, marked.stderr))
    control_proc, control_product = collapse("t41-%s-control" % asset.tag, asset.model, asset.motion, graph)
    edited, base, target = edit_key("t41-%s-motion" % asset.tag, asset.model, asset.motion,
                                    asset.ik_bone, EDIT_FRAME, asset.delta_y)
    edited_proc, edited_product = collapse("t41-%s-edited" % asset.tag, asset.model, edited, graph)

    start, end = min(FLOOR_FRAMES), max(FLOOR_FRAMES)
    session_control = dump_world(asset.model, asset.motion, start, end, "t41-%s-session-control" % asset.tag)
    session_edited = dump_world(asset.model, edited, EDIT_FRAME, EDIT_FRAME,
                               "t41-%s-session-edited" % asset.tag)
    product_control = (dump_world(asset.model, control_product, start, end,
                                  "t41-%s-product-control" % asset.tag)
                       if control_product else {})
    product_edited = (dump_world(asset.model, edited_product, EDIT_FRAME, EDIT_FRAME,
                                 "t41-%s-product-edited" % asset.tag)
                      if edited_product else {})

    links = link_subtree(asset)
    closure = append_closure(asset)
    ik_index = index_of(bones_of(asset), asset.ik_bone)
    effector_index = index_of(bones_of(asset), asset.effector)

    def row(rows, frame, index):
        found = rows.get((frame, index))
        if found is None:
            raise AssertionError("the dump carries no (frame=%d, bone=%d): "
                                 "that product/session was never handed over" % (frame, index))
        return found

    floors = {}
    if product_control:
        for frame in FLOOR_FRAMES:
            floors[frame] = worst_delta(product_control, session_control, {frame})[0]
    floor = max(floors.values()) if floors else float("nan")
    bound = max(floor, FLOOR_LINE) if floors else float("nan")

    numbers = {
        "floor": floor, "floors": floors, "bound": bound,
        "floor_line": FLOOR_LINE,
        "control_selfcheck": selfcheck_line(control_proc.stdout + control_proc.stderr)
                             if control_proc.returncode in (0, 1) else "",
        "edited_selfcheck": selfcheck_line(edited_proc.stdout + edited_proc.stderr)
                            if edited_proc.returncode in (0, 1) else "",
        "scope_size": len(links),
        "closure": closure,
        "closure_names": [bones_of(asset)[index]["name"] for index in closure],
    }
    if product_edited:
        numbers["edited_delta"], numbers["edited_delta_at"] = worst_delta(
            product_edited, session_edited, {EDIT_FRAME})[:2]
        numbers["closure_delta"], numbers["closure_delta_at"] = worst_delta_of_bones(
            product_edited, session_edited, EDIT_FRAME, closure)
        numbers["edit_moved"], numbers["edit_moved_at"] = worst_delta(
            session_edited, session_control, {EDIT_FRAME})[:2]
        numbers["closure_moved"], numbers["closure_moved_at"] = worst_delta_of_bones(
            session_edited, session_control, EDIT_FRAME, closure)
        numbers["link_moved"], numbers["link_moved_at"] = worst_delta_of_bones(
            session_edited, session_control, EDIT_FRAME, links)
        product_arrival = distance(position(row(product_edited, EDIT_FRAME, effector_index)[1]),
                                   position(row(product_edited, EDIT_FRAME, ik_index)[1]))
        session_arrival = distance(position(row(session_edited, EDIT_FRAME, effector_index)[1]),
                                  position(row(session_edited, EDIT_FRAME, ik_index)[1]))
        numbers["product_arrival"] = product_arrival
        numbers["session_arrival"] = session_arrival
        numbers["arrival_gap"] = abs(product_arrival - session_arrival)
    _PIPELINES[asset.tag] = {
        "asset": asset, "graph": graph, "control_proc": control_proc, "control_product": control_product,
        "edited": edited, "edited_proc": edited_proc, "edited_product": edited_product,
        "base": base, "target": target, "session_control": session_control,
        "session_edited": session_edited, "product_control": product_control,
        "product_edited": product_edited, "numbers": numbers, "links": links, "closure": closure,
        "ik_index": ik_index, "effector_index": effector_index,
    }
    return _PIPELINES[asset.tag]


class MmdmTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.path.exists(MMDM):
            raise unittest.SkipTest("mmdm.exe is not there: %s (get it back with: mise run build)" % MMDM)
        ensure_tmp()
        cls.cases = {}
        for asset in miku_assets():
            cls.cases[asset.tag] = pipeline(asset)

    def report(self, tag, case):
        numbers = case["numbers"]
        print("T41[%s] control rc=%d product=%s | edited rc=%d product=%s | solves=%s/%s"
              % (tag, case["control_proc"].returncode,
                 "YES" if case["control_product"] else "NO",
                 case["edited_proc"].returncode, "YES" if case["edited_product"] else "NO",
                 len(solve_lines(case["control_proc"].stdout)),
                 len(solve_lines(case["edited_proc"].stdout))))
        print("T41[%s] floor over %s = %s | bound = %.6g | edited delta = %s"
              % (tag, FLOOR_FRAMES,
                 ", ".join("%d:%.6g" % (frame, numbers["floors"].get(frame, float("nan"))) for frame in FLOOR_FRAMES),
                 numbers["bound"], numbers.get("edited_delta")))
        if "product_arrival" in numbers:
            print("T41[%s] goal arrival |%s - %s|: product=%.9g session=%.9g gap=%.9g"
                  % (tag, case["asset"].effector, case["asset"].ik_bone, numbers["product_arrival"],
                     numbers["session_arrival"], numbers["arrival_gap"]))
        if "closure_delta" in numbers:
            print("T41[%s] append closure %s: session moved %.6g (%s) | product delta %.6g (%s) | links moved %.6g"
                  % (tag, numbers["closure_names"], numbers["closure_moved"], numbers["closure_moved_at"],
                     numbers["closure_delta"], numbers["closure_delta_at"], numbers["link_moved"]))
        print("T41[%s] %s" % (tag, numbers["control_selfcheck"][:230]))


class FoldHandsOutAProductTest(MmdmTestCase):
    def test_both_the_control_and_the_edit_hand_out_a_product(self):
        for tag, case in sorted(self.cases.items()):
            self.report(tag, case)
            with self.subTest(asset=tag):
                self.assertEqual(case["control_proc"].returncode, 0,
                                 "the control group (the same graph, the **unedited** motion) was refused: %s"
                                 % case["control_proc"].stdout[-2000:])
                self.assertIsNotNone(case["control_product"], "the control group has rc=0 but no product")
                self.assertEqual(case["edited_proc"].returncode, 0,
                                 "the edited group was refused: %s" % case["edited_proc"].stdout[-2000:])
                self.assertIsNotNone(case["edited_product"], "the edited group has rc=0 but no product")
                for proc in (case["control_proc"], case["edited_proc"]):
                    self.assertNotIn("collapse.selfcheck_failed", proc.stdout)
                self.assertFalse(os.path.exists(case["edited_product"] + ".partial"))


class FoldAgreesWithTheSessionTest(MmdmTestCase):
    def test_the_floor_is_measured_on_the_unedited_control_and_is_tight(self):
        for tag, case in sorted(self.cases.items()):
            self.report(tag, case)
            numbers = case["numbers"]
            with self.subTest(asset=tag):
                self.assertEqual(len(numbers["floors"]), len(FLOOR_FRAMES),
                                 "the floor was not measured 4 times: %s" % numbers["floors"])
                for frame, value in sorted(numbers["floors"].items()):
                    print("T41[%s] floor@%d = %.9g" % (tag, frame, value))
                self.assertLessEqual(numbers["floor"], FLOOR_LINE,
                                     "%s: on the same graph the **unedited** control group differs from the session "
                                     "by %.9g > %g => the fold cannot even do 'not moving'"
                                     % (tag, numbers["floor"], FLOOR_LINE))

    def test_the_edited_product_is_no_worse_than_the_control_floor(self):
        for tag, case in sorted(self.cases.items()):
            numbers = case["numbers"]
            with self.subTest(asset=tag):
                self.assertIn("edited_delta", numbers, "%s: the edited group has no product => nothing to compare" % tag)
                print("T41[%s] edited delta = %.9g at %s (bound=%.6g, floor=%.6g)"
                      % (tag, numbers["edited_delta"], numbers["edited_delta_at"], numbers["bound"], numbers["floor"]))
                self.assertLessEqual(numbers["edited_delta"], numbers["bound"],
                                     "%s: at the edited frame the product differs from the session the user sees by "
                                     "%.9g (bound=%.9g)"
                                     % (tag, numbers["edited_delta"], numbers["bound"]))


class GoalArrivalIsComparedBothWaysTest(MmdmTestCase):
    def test_the_products_goal_arrival_equals_the_sessions(self):
        for tag, case in sorted(self.cases.items()):
            numbers = case["numbers"]
            with self.subTest(asset=tag):
                self.assertIn("product_arrival", numbers, "%s: no product => nothing to compare" % tag)
                print("T41[%s] arrival product=%.9g session=%.9g gap=%.9g "
                      "(the session side has to be big enough to have discriminating power)"
                      % (tag, numbers["product_arrival"], numbers["session_arrival"], numbers["arrival_gap"]))
                self.assertGreater(max(numbers["product_arrival"], numbers["session_arrival"]), 1e-3,
                                   "%s: the goal arrival of both sides is near 0 "
                                   "=> this criterion cannot tell the candidates apart" % tag)
                self.assertLessEqual(numbers["arrival_gap"], numbers["bound"],
                                     "%s: |product arrival - session arrival| = %.9g > bound=%.9g"
                                     % (tag, numbers["arrival_gap"], numbers["bound"]))
                self.assertGreater(numbers["edit_moved"], 0.1,
                                   "%s: the session barely moved at the edited frame (%.9g) "
                                   "=> the criterion has no discriminating power"
                                   % (tag, numbers["edit_moved"]))


class FoldDoesNotSolveTest(MmdmTestCase):
    def test_a_snapshot_takeover_never_reaches_a_solver(self):
        for tag, case in sorted(self.cases.items()):
            for label in ("control", "edited"):
                proc = case[label + "_proc"]
                text = proc.stdout + proc.stderr
                with self.subTest(asset=tag, run=label):
                    print("T41[%s/%s] solves=%d | collapse.solve: lines: %d | "
                          "collapse.takeover line: %s"
                          % (tag, label, len(solve_lines(text)), len(solve_lines(text)),
                             [line for line in text.splitlines() if "collapse.takeover:" in line][:1]))
                    self.assertEqual(solve_lines(text), [],
                                     "a snapshot frame (no --goal) reached the solver: %s" % solve_lines(text)[:2])
                    takeover_lines = [line for line in text.splitlines() if "collapse.takeover:" in line]
                    self.assertTrue(takeover_lines, "there is no collapse.takeover line")
                    self.assertIn("solves=0", takeover_lines[0],
                                  "solves is not 0 in the snapshot takeover run: %s" % takeover_lines[0])


class SelfCheckScopeTest(MmdmTestCase):
    def test_the_selfcheck_names_the_folded_set_and_its_size_matches_the_model(self):
        for tag, case in sorted(self.cases.items()):
            line = case["numbers"]["control_selfcheck"]
            subtree = link_subtree(case["asset"])
            with self.subTest(asset=tag):
                print("T41[%s] scope expects %d bones (the link subtree of the PMX %s): %s"
                      % (tag, len(subtree), [bones_of(case["asset"])[i]["name"] for i in subtree], line[-220:]))
                self.assertIn("SCOPE=ik_constraint_affected_bones", line,
                              "the self check did not name the reconciliation scope: %s" % line)
                self.assertIn("the %d bone(s)" % len(subtree), line,
                              "the reconciliation scope of the self check does not match the link subtree "
                              "derived from the PMX (%d bones): %s" % (len(subtree), line))


class AppendClosureFollowsTest(MmdmTestCase):
    def test_the_append_closure_moves_with_the_edit_and_the_product_follows_it(self):
        for tag, case in sorted(self.cases.items()):
            numbers = case["numbers"]
            with self.subTest(asset=tag):
                if not case["edited_product"]:
                    self.fail("%s: the edited group has no product (rc=%d) "
                              "=> the object of this criterion does not exist"
                              % (tag, case["edited_proc"].returncode))
                print("T41[%s] append closure = %s"
                      % (tag, numbers["closure_names"] or "(this asset has no append bone)"))
                self.assertGreater(numbers["link_moved"], 0.1,
                                   "%s: the links barely moved at the edited frame "
                                   "=> the append-closure criterion has no discriminating power" % tag)
                if not case["closure"]:
                    print("T41[%s] this asset has no append bone "
                          "=> the append-closure criterion is only measured on the leg chain" % tag)
                    continue
                self.assertGreater(numbers["closure_moved"], 0.1,
                                   "%s: the append child barely moved at the edited frame (%.9g) "
                                   "=> the criterion has no discriminating power"
                                   % (tag, numbers["closure_moved"]))
                self.assertLessEqual(numbers["closure_delta"], numbers["bound"],
                                     "%s: on the append closure the product differs from the session by %.9g "
                                     "(bound=%.9g) -- is the append child frozen?"
                                     % (tag, numbers["closure_delta"], numbers["bound"]))


class ExplicitGoalDomainTest(MmdmTestCase):
    def test_an_explicit_goal_still_solves_and_its_out_of_scope_drift_is_named(self):
        case = self.cases["leg"]
        asset = case["asset"]
        session = case["session_edited"]
        goal = position(session[(EDIT_FRAME, case["ik_index"])][1])
        graph = tmp_path("t41-leg-goal.ikgraph")
        with open(case["graph"], "r", encoding="utf-8") as source, \
                open(graph, "w", encoding="utf-8", newline="") as target:
            target.write(source.read())
        marked = take_over("t41-leg-goal-takeover", asset.model, graph, "--frame", str(EDIT_FRAME),
                           "--goal", "%.9g,%.9g,%.9g" % goal)
        self.assertEqual(marked.returncode, 0, marked.stdout + marked.stderr)
        proc, product = collapse("t41-leg-goal", asset.model, asset.motion, graph)
        text = proc.stdout + proc.stderr
        solves = solve_lines(text)
        out_of_scope = [line for line in text.splitlines() if "collapse.selfcheck.out_of_scope:" in line]
        out_of_scope_bone = [line for line in text.splitlines() if "collapse.selfcheck.bone:" in line]
        print("T41[leg/goal] rc=%d product=%s solves=%d out_of_scope=%d in_scope_bone=%d"
              % (proc.returncode, "YES" if product else "NO", len(solves), len(out_of_scope),
                 len(out_of_scope_bone)))
        for line in solves[:1] + out_of_scope[:1]:
            print("T41[leg/goal] " + line[:240])
        self.assertEqual(len(solves), 1,
                         "the explicit --goal path did not go through CCD "
                         "(the decision of (a) was changed): %s" % text[-2000:])
        self.assertEqual(proc.returncode, 0,
                         "after the reconciliation scope was narrowed this run must not be refused: %s"
                         % text[-2000:])
        self.assertIsNotNone(product)
        self.assertTrue(out_of_scope, "the deviation on the append child was silenced: "
                                  "there is no collapse.selfcheck.out_of_scope line")
        line = out_of_scope[0]
        for name in ("左足D", "左ひざD", "左足首D"):
            self.assertIn(name, line, "the bones it names are not all there (missing %s): %s" % (name, line))
        match = re.search(r"position_error=(\S+)", line)
        self.assertIsNotNone(match, "the out_of_scope line carries no number: %s" % line)
        drift = float(match.group(1))
        print("T41[leg/goal] deviation out of the self-check scope = %.9g "
              "(the reading in the same cell of the design round is removed by policy)" % drift)
        self.assertGreater(drift, 1e-3,
                           "the out-of-scope deviation of this run is only %.9g "
                           "=> this is not the 'append child is frozen' path" % drift)


def rotation_angle_degrees(quaternion):
    vector = math.sqrt(sum(component * component for component in quaternion[:3]))
    return math.degrees(2.0 * math.atan2(vector, abs(quaternion[3])))


class AppendLinkWriteBackTest(unittest.TestCase):
    def test_a_link_that_appends_its_parent_carries_its_append_in_the_written_key(self):
        if not os.path.exists(MMDM):
            raise unittest.SkipTest("mmdm.exe is not there: %s (get it back with: mise run build)" % MMDM)
        ensure_tmp()
        tracks = vmd_bone_tracks(APPEND_MOTION)
        parent_keys = tracks.get("親") or []
        self.assertTrue(parent_keys, "there are no 親 keys in append-chain.vmd "
                                "=> this asset cannot measure append")
        frames = [entry[0] for entry in parent_keys]
        turning = max(frames, key=lambda frame: rotation_angle_degrees(sampled_key(tracks, "親", frame)[2]))
        angle = rotation_angle_degrees(sampled_key(tracks, "親", turning)[2])
        print("T41[append] keys of 親 = %s; the one that turns most is %d (%.3f degrees); "
              "append rate 0.6 => the append of 回転付与子 is ~%.3f degrees"
              % (frames, turning, angle, angle * 0.6))
        self.assertGreater(angle, 5.0, "the parent bone barely turns => this criterion has no discriminating power")
        session = dump_world(APPEND_MODEL, APPEND_MOTION, turning, turning, "t41-append-session")
        tip = position(session[(turning, 3)][1])
        graph = tmp_path("t41-append-goal.ikgraph")
        proc = run_mmdm("t41-append-goal-graph", "fk_to_ik", "--model", APPEND_MODEL,
                        "--motion", APPEND_MOTION, "--chain", "回転付与子", "--end", "移動付与子",
                        "--bindings", graph)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        marked = run_mmdm("t41-append-goal-takeover", "ik_takeover", "--model", APPEND_MODEL,
                          "--bindings", graph, "--frame", str(turning),
                          "--goal", "%.9g,%.9g,%.9g" % tip)
        self.assertEqual(marked.returncode, 0, marked.stdout + marked.stderr)
        collapsed, product = collapse("t41-append-goal", APPEND_MODEL, APPEND_MOTION, graph)
        text = collapsed.stdout + collapsed.stderr
        print("T41[append] 回転付与子 (the append child, append rate 0.6) was written back by an "
              "explicit goal at frame %d: rc=%d product=%s"
              % (turning, collapsed.returncode, "YES" if product else "NO"))
        for line in text.splitlines():
            if "collapse.selfcheck:" in line or "collapse.solve:" in line:
                print("T41[append] " + line[:220])
        self.assertIn("moved=false", text,
                      "this run was supposed to be 'the tool is already on the goal' "
                      "(moved=false): %s" % text[-800:])
        self.assertEqual(collapsed.returncode, 0, "the self check refused this run: %s" % text[-1500:])
        self.assertIsNotNone(product)
        self.assertNotIn("collapse.selfcheck.bone:", text, "the self check named a bone: %s" % text[-1500:])
        folded = dump_world(APPEND_MODEL, product, turning, turning, "t41-append-product")
        delta, where, _ = worst_delta(folded, session, {turning})
        print("T41[append] product vs session (CCD did not move on this frame) = %.9g @%s"
              % (delta, where))
        self.assertLessEqual(delta, max(1e-6, FLOOR_LINE),
                             "the write-back of the append-child link did not account for the append: "
                             "the product differs from the session by %.9g @%s" % (delta, where))


if __name__ == "__main__":
    unittest.main(verbosity=2)
