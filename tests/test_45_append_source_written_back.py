#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json
import math
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import test_06_bake as bake_module  # noqa: E402

import tmp_root

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
WORK = tmp_root.tmp_dir("t45-append-source")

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
    relative = quat_mul(a, (-b[0], -b[1], -b[2], b[3]))
    w = min(1.0, abs(relative[3] / max(1e-30, math.sqrt(sum(v * v for v in relative)))))
    return math.degrees(2.0 * math.acos(w))


class TheShapeTest(unittest.TestCase):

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
        # 模式 2 只写回旋转，位置留在骨链上，所以付与的平移只有模式 1 的宿主骨写回得动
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
            # 写回那一半至少差 30 度是量出来的（3 倍余量），只挡形状悄悄退化
            self.assertGreater(worst_angle[1], 30.0,
                               "%s: the product's key equals its animation channel (worst %.3f degrees), so the "
                               "append source was NOT written back and this fixture no longer exercises the shape "
                               "the criterion exists for" % (host, worst_angle[1]))
            if host == MODE1_HOST:
                self.assertGreater(worst_shift[1], 0.5,
                                   "%s: a mode-1 body did not move the bone's translation (worst %.6f units), so "
                                   "the translation branch of the append is not exercised" % (host, worst_shift[1]))


class ReplayFidelityTest(unittest.TestCase):

    def test_the_product_replays_into_the_same_world_matrices(self):
        name = "selfcheck-" + FIXTURE
        out = case_dir(name)
        truth_path = os.path.join(out, "gt.jsonl")
        product = os.path.join(out, vmd_name(MODEL))

        bake(name, "--physics", "on", "--ground-truth", truth_path)

        replay_path = os.path.join(out, "replay.jsonl")
        replay = run_mmdm("dump_bones", "--model", MODEL, "--motion", product, "--output", replay_path,
                          "--start", str(START), "--end", str(END))
        self.assertEqual(replay.returncode, 0, "dump_bones failed:\n%s" % combined(replay))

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
        print("[T45] frames %d..%d, %d bones, %d samples compared, worst world-matrix deviation %.6e at %s "
              "(tol %.6e)"
              % (START, END, len(bones), common, worst, key, tolerance))
        print("[T45-PER-BONE] " + "; ".join(
            "%s worst %.3e, moved %.3f" % (bone, per_bone[bone], moving[bone]) for bone in bones))
        print("[T45-DIST] %d samples ascending: worst %.6e, p99 %.6e, median %.6e; %d sample(s) > 1e-6, "
              "%d sample(s) > 1e-5 (tol %.6e, i.e. %.2f x worst)"
              % (len(deviations), deviations[-1], at(0.99), at(0.50),
                 sum(1 for d in deviations if d > 1e-6), sum(1 for d in deviations if d > 1e-5),
                 tolerance, tolerance / worst if worst else float("inf")))
        for child in (MOVE_CHILD, ROTATE_CHILD, MODE1_MOVE_CHILD, MODE1_ROTATE_CHILD):
            self.assertGreater(moving[child], 1e-3,
                               "%s does not move between frame %d and frame %d (%.3e): the append propagated "
                               "nothing, so this criterion would be vacuous" % (child, START, END, moving[child]))
        self.assertLess(worst, tolerance,
                        "%s: max world-matrix deviation %.3e at %s over %d samples (tol %.1e)"
                        % (FIXTURE, worst, key, common, tolerance))


if __name__ == "__main__":
    unittest.main()
