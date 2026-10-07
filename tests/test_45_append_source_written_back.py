#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The append parent that is itself written back: the product has to reproduce the truth.

The shape (assets/fixtures/append-physics-host.pmx / .vmd, made by the fixture generator, that is
'mmdm generate_fixtures' -- no hand-written bytes anywhere): a bone driven by a **mode-2** rigid body
(physics + bone position alignment) that is **also** the append parent of two children -- a move-append
child (0x0200, ratio 1.0) and a rotation-append child (0x0100, ratio 0.6) -- and neither child carries
one key of its own in the source motion.

Why this is the shape that can go wrong: the truth pass computes an append amount from its parent's
**animation channel** (src/eval/skeleton_evaluator.cpp, apply_append reads anim_*), while a consumer
computes it from the **key it holds**. The two agree unless the append source itself is written back --
which is exactly what a mode-2 rigid body host does to the bone's rotation.

What this module judges: that product fed back into our own reader/replayer (dump_bones, no --profile
=> pure FK, no physics, the same exit the real-asset arm of tests/test_06_bake.py uses), compared frame
by frame and bone by bone against the ground truth written by the **same** bake. It judges external
behaviour only (world matrices of the product), never an implementation detail.

The tolerance and the deviation helpers are imported from tests/test_06_bake.py: this repository has
exactly one tolerance recipe for "the product against the truth", and this module deliberately does not
carry a second copy of it -- change that one and this criterion changes with it.

This is a synthetic fixture, so this module cannot skip itself: nothing here reads a file from .dsh/.
"""
import json
import math
import os
import subprocess
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

# The one tolerance recipe, the deviation helpers and the VMD parser: imported, never re-implemented.
import test_06_bake as bake_module  # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
WORK = os.path.join(os.path.dirname(os.path.abspath(MMDM)), "test-tmp", "t45-append-source")

FIXTURE = "append-physics-host"
MODEL = os.path.join(FIXTURES, FIXTURE + ".pmx")
MOTION = os.path.join(FIXTURES, FIXTURE + ".vmd")
HOST = "host"
MOVE_CHILD = "move_child"
ROTATE_CHILD = "rotate_child"
MODE1_HOST = "mode1_host"
MODE1_MOVE_CHILD = "mode1_move"
MODE1_ROTATE_CHILD = "mode1_rotate"
START, END = 0, 30

load_world_matrices = bake_module.load_world_matrices
world_max_deviation = bake_module.world_max_deviation
world_sample_deviations = bake_module.world_sample_deviations
world_matrix_tolerance = bake_module.world_matrix_tolerance
parse_vmd = bake_module.parse_vmd
track = bake_module.track
vmd_name = bake_module.vmd_name


def run_mmdm(*args):
    return subprocess.run([MMDM, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=WORK,
                          encoding="utf-8", errors="replace")


def combined(process):
    return (process.stdout or "") + (process.stderr or "")


def case_dir(name):
    path = os.path.join(WORK, name)
    os.makedirs(path, exist_ok=True)
    return path


def bake(name, *extra):
    out = case_dir(name)
    args = ["bake", "--model", MODEL, "--motion", MOTION, "--output-dir", out,
            "--start", str(START), "--end", str(END)]
    args += list(extra)
    process = run_mmdm(*args)
    if process.returncode != 0:
        raise AssertionError("bake failed (rc=%d):\n%s" % (process.returncode, combined(process)))
    return out, process


def inspect_model(model):
    process = run_mmdm("inspect", "--model", model, "--format", "json")
    if process.returncode != 0:
        raise AssertionError("inspect failed:\n%s" % combined(process))
    return json.loads(process.stdout)["models"][0]


def keys_by_frame(parsed, bone):
    return {key["frame"]: key for key in track(parsed).get(bone, [])}


def quat_mul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz)


def rotation_angle_between(a, b):
    """The angle (degrees) between two rotations given as quaternions (x, y, z, w)."""
    relative = quat_mul(a, (-b[0], -b[1], -b[2], b[3]))
    w = min(1.0, abs(relative[3] / max(1e-30, math.sqrt(sum(v * v for v in relative)))))
    return math.degrees(2.0 * math.acos(w))


class TheShapeTest(unittest.TestCase):
    """前置：这份夹具真的是那个形状（不然下面那条判据是在判别的东西）。"""

    def test_the_host_is_a_mode_2_rigid_body_host_and_the_append_parent(self):
        model = inspect_model(MODEL)
        bones = {bone["name_en"]: bone for bone in model["bones"]}
        self.assertIn(HOST, bones, "the fixture has no bone named %r" % HOST)
        host = bones[HOST]
        hosts = [body for body in model["rigid_bodies"] if body["bone"] == host["index"]]
        self.assertEqual(1, len(hosts), "the host bone drives %d rigid bodies, expected exactly one" % len(hosts))
        self.assertEqual(2, hosts[0]["mode_byte"],
                         "the host bone's rigid body is not mode 2 (physics + bone position alignment): %r"
                         % hosts[0]["mode"])
        self.assertEqual("physics-and-bone", hosts[0]["mode"], "the mode byte and its name disagree")
        # 第二根宿主骨是模式 1（物理演算）：模式 2 只写回**旋转**（位置留在骨链上），
        # 所以付与的**平移**那一支只有模式 1 的宿主骨才写回得动。
        self.assertIn(MODE1_HOST, bones, "the fixture has no bone named %r" % MODE1_HOST)
        plain = bones[MODE1_HOST]
        plain_bodies = [body for body in model["rigid_bodies"] if body["bone"] == plain["index"]]
        self.assertEqual([1], [body["mode_byte"] for body in plain_bodies],
                         "the second host bone is not driven by exactly one mode-1 rigid body: %r"
                         % [body["mode"] for body in plain_bodies])
        for child, flag in ((MOVE_CHILD, "translation"), (ROTATE_CHILD, "orientation")):
            self.assertIn(child, bones, "the fixture has no bone named %r" % child)
            append = bones[child]["append"]
            self.assertEqual(host["index"], append["parent"],
                             "%s is not an append child of the host bone: %r" % (child, append))
            self.assertTrue(append[flag], "%s does not carry the %s append flag: %r" % (child, flag, append))
            self.assertNotEqual(0.0, append["ratio"], "%s has an append ratio of 0: %r" % (child, append))
        for child, flag in ((MODE1_MOVE_CHILD, "translation"), (MODE1_ROTATE_CHILD, "orientation")):
            self.assertIn(child, bones, "the fixture has no bone named %r" % child)
            append = bones[child]["append"]
            self.assertEqual(plain["index"], append["parent"],
                             "%s is not an append child of the second host bone: %r" % (child, append))
            self.assertTrue(append[flag], "%s does not carry the %s append flag: %r" % (child, flag, append))
            self.assertNotEqual(0.0, append["ratio"], "%s has an append ratio of 0: %r" % (child, append))
        self.assertEqual([], [bone["name"] for bone in model["bones"] if bone["ik"]["enabled"]],
                         "the fixture declares an IK bone; the shape is about the append, keep IK out of it")
        for child in (MOVE_CHILD, ROTATE_CHILD, MODE1_MOVE_CHILD, MODE1_ROTATE_CHILD):
            self.assertNotIn(child, track(parse_vmd(MOTION)),
                             "%s carries a key of its own in the source motion, so the append amount is no "
                             "longer the only input that moves it" % child)


class TheWrittenBackSourceTest(unittest.TestCase):
    """前置：付与源自己真的被写回了 —— 它在产物里的键不是它自己的动画通道。"""

    def test_every_append_source_is_written_back(self):
        out, _ = bake("host-key", "--physics", "on")
        product = parse_vmd(os.path.join(out, vmd_name(MODEL)))
        source = parse_vmd(MOTION)
        for host in (HOST, MODE1_HOST):
            written = keys_by_frame(product, host)
            animated = keys_by_frame(source, host)
            frames = sorted(set(written) & set(animated))
            self.assertEqual(list(range(START, END + 1)), frames,
                             "%s is not written once per frame: %r" % (host, frames[:8],))
            angles = [(frame, rotation_angle_between(written[frame]["rotation"], animated[frame]["rotation"]))
                      for frame in frames]
            shifts = [(frame, max(abs(written[frame]["position"][axis] - animated[frame]["position"][axis])
                                  for axis in range(3))) for frame in frames]
            worst_angle = max(angles, key=lambda item: item[1])
            worst_shift = max(shifts, key=lambda item: item[1])
            print("[T45-PREMISE] %s: the product's key and the animation channel differ by up to %.3f degrees "
                  "(frame %d) and %.6f units (frame %d) over %d frames; the mode-2 body writes the rotation "
                  "back only, so only the mode-1 host moves the translation"
                  % (host, worst_angle[1], worst_angle[0], worst_shift[1], worst_shift[0], len(frames)))
            # 阈值是这个形状自己的读数（见上面那行）：写回的那一半至少差 30 度 —— 30 度留了 3 倍余量，
            # 只用来挡住"这个形状悄悄退化"（源骨的键又等于它的动画通道了）。
            self.assertGreater(worst_angle[1], 30.0,
                               "%s: the product's key equals its animation channel (worst %.3f degrees), so the "
                               "append source was NOT written back and this fixture no longer exercises the shape "
                               "the criterion exists for" % (host, worst_angle[1]))
            if host == MODE1_HOST:
                # 模式 1 把**位置**也写回：这是判付与平移那一支的前提。
                self.assertGreater(worst_shift[1], 0.5,
                                   "%s: a mode-1 body did not move the bone's translation (worst %.6f units), so "
                                   "the translation branch of the append is not exercised" % (host, worst_shift[1]))


class ReplayFidelityTest(unittest.TestCase):
    """判据：产物喂回重放，逐帧逐骨与**同一次**烘焙的真值比世界矩阵。"""

    def test_the_product_replays_into_the_same_world_matrices(self):
        name = "selfcheck-" + FIXTURE
        out = case_dir(name)
        truth_path = os.path.join(out, "gt.jsonl")
        product = os.path.join(out, vmd_name(MODEL))

        started = time.perf_counter()
        bake(name, "--physics", "on", "--ground-truth", truth_path)
        baked_seconds = time.perf_counter() - started

        replay_path = os.path.join(out, "replay.jsonl")
        started = time.perf_counter()
        replay = run_mmdm("dump_bones", "--model", MODEL, "--motion", product, "--output", replay_path,
                          "--start", str(START), "--end", str(END))
        self.assertEqual(replay.returncode, 0, "dump_bones failed:\n%s" % combined(replay))
        replayed_seconds = time.perf_counter() - started

        truth = load_world_matrices(truth_path)
        played = load_world_matrices(replay_path)
        (worst, key), common = world_max_deviation(truth, played)
        self.assertEqual(common, len(truth),
                         "the replay covers %d of the %d truth samples: the product is missing frames or bones"
                         % (common, len(truth)))
        self.assertGreater(len(truth), 0, "the ground truth of this bake is empty")
        tolerance = world_matrix_tolerance(truth)
        deviations = world_sample_deviations(truth, played)

        def at(fraction):
            return deviations[min(len(deviations) - 1, int(fraction * len(deviations)))]

        bones = sorted({bone for _frame, bone in truth})
        per_bone = {}
        for (frame, bone) in sorted(set(truth) & set(played)):
            deviation = max(abs(x - y) for x, y in zip(truth[(frame, bone)], played[(frame, bone)]))
            per_bone[bone] = max(per_bone.get(bone, -1.0), deviation)
        moving = {bone: max(abs(truth[(END, bone)][axis] - truth[(START, bone)][axis]) for axis in range(16))
                  for bone in bones}
        # 诊断（不决定任何判据）：这一跑里哪根骨扛着最坏值 —— 付与源那一侧写回的是**旋转**，
        # 所以"移动付与子"与"回転付与子"两臂的读数不是一回事，报告里必须能分开读。
        print("[T45] frames %d..%d, %d bones, %d samples compared, worst world-matrix deviation %.6e at %s "
              "(tol %.6e); bake %.2fs + replay %.2fs"
              % (START, END, len(bones), common, worst, key, tolerance, baked_seconds, replayed_seconds))
        print("[T45-PER-BONE] " + "; ".join(
            "%s worst %.3e, moved %.3f" % (bone, per_bone[bone], moving[bone]) for bone in bones))
        print("[T45-DIST] %d samples ascending: worst %.6e, p99 %.6e, median %.6e; %d sample(s) > 1e-6, "
              "%d sample(s) > 1e-5 (tol %.6e, i.e. %.2f x worst)"
              % (len(deviations), deviations[-1], at(0.99), at(0.50),
                 sum(1 for d in deviations if d > 1e-6), sum(1 for d in deviations if d > 1e-5),
                 tolerance, tolerance / worst if worst else float("inf")))
        # 非真空：两根付与子的世界**真的在动**（不然"复现真值"是拿一个静止的东西比出来的）。
        for child in (MOVE_CHILD, ROTATE_CHILD, MODE1_MOVE_CHILD, MODE1_ROTATE_CHILD):
            self.assertGreater(moving[child], 1e-3,
                               "%s does not move between frame %d and frame %d (%.3e): the append propagated "
                               "nothing, so this criterion would be vacuous" % (child, START, END, moving[child]))
        self.assertLess(worst, tolerance,
                        "%s: max world-matrix deviation %.3e at %s over %d samples (tol %.1e)"
                        % (FIXTURE, worst, key, common, tolerance))


if __name__ == "__main__":
    unittest.main()
