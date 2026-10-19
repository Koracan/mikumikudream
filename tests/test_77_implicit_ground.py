#!/usr/bin/env python3
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import fixture_bytes  # noqa: E402  资产读写的唯一实现：判据只读夹具，改动只在副本上
from test_13_gui_shell import (gui_environment, launch_key, produces_product,  # noqa: E402
                                text_of, SAME_COMMAND)

import tmp_root

from physics_invariants_support import (TMP,
                                        cli_exe,
                                        real_asset_scene)

# 真资产是 policy 模型 miku.pmx + 一次性现场动作 bow.vmd：定位与缺件时的 skip 口径落在 test_76_physics_hang.py 的 require_scene()


# 世界自带的 y=0 静态地面不参与 group/mask 过滤（参考实现 MMDPhysics.cpp:84-98）；去掉豁免实测 p1.y = -6181.411620。
GROUND_SCENE = "collision-demo"
GROUND_SCENES = ("three-modes", "clamp", "extremes", "chain-clean", "pendulum-static", "collision-demo")
GROUND_FRAMES = 240
BALL_REST_HEIGHT = 0.2                   # 球的形状半径 0.2 是场景里写死的那个数，不是物理算出来的。# ε = 0.05 单位 ≈ 4 毫米，是一次 60Hz 自由落体位移（0.0136）的 3.7 倍；实测最坏 +0.2，掉穿是几千单位。
GROUND_EPS = 0.05
GROUND_BAND = 1.0
GROUND_REAL_FRAMES = 300
GROUND_RED_ARM_Y = -1.0
NO_GROUND_ENV = "MMDM_PHYSICS_NO_GROUND"


def ground_probe(tag, scene=None, model=None, frames=GROUND_FRAMES, no_ground=False):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "ground-" + tag + ".json")
    if os.path.isfile(path):
        os.remove(path)
    argv = [cli_exe(), "physics_probe"]
    argv += ["--synthetic", scene] if scene is not None else ["--model", model]
    argv += ["--frames", str(frames), "--bones", "0", "--output", path]
    env = dict(os.environ)
    env.pop(NO_GROUND_ENV, None)
    if no_ground:
        env[NO_GROUND_ENV] = "1"
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT, env=env)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def body_ys(data):
    return [[frame["bodies"][j][1] for frame in data["frames"] if j < len(frame["bodies"])]
            for j in range(len(data["rigid_bodies"]))]


def dynamic_indices(data):
    return [j for j, body in enumerate(data["rigid_bodies"]) if body["mode"] in ("physics", "physics-and-bone")]


def plain_filter_blocks(ground, body, group):
    """判法同 Bullet 的 needsBroadphaseCollision：(组0 & 掩码1) != 0 且 (组1 & 掩码0) != 0；AllFilter 可能是负的短整数。"""
    return bool(ground["collision_group"] & body["collision_mask"]) and \
        bool(group & ground["collision_mask"])


class TheImplicitGroundIsNamedAndCatchesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.runs = {}
        for scene in GROUND_SCENES:
            proc, data = ground_probe(scene, scene=scene)
            if proc.returncode != 0 or data is None:
                raise AssertionError("physics_probe --synthetic %s 失败：\n%s\n%s"
                                     % (scene, text_of(proc), proc.stderr))
            cls.runs[scene] = (proc, data)
        cls.red_proc, cls.red_data = ground_probe("red-arm", scene=GROUND_SCENE, no_ground=True)
        if cls.red_proc.returncode != 0 or cls.red_data is None:
            raise AssertionError("反证开关那一跑（%s=1）失败：\n%s\n%s"
                                 % (NO_GROUND_ENV, text_of(cls.red_proc), cls.red_proc.stderr))

    def test_the_world_s_ground_is_named_on_both_sides(self):
        proc, data = self.runs[GROUND_SCENE]
        ground = data["implicit_ground"]
        self.assertTrue(ground["present"], ground)
        self.assertAlmostEqual(ground["normal"][0], 0.0, delta=1e-12, msg=ground)
        self.assertAlmostEqual(ground["normal"][1], 1.0, delta=1e-12, msg=ground)
        self.assertAlmostEqual(ground["normal"][2], 0.0, delta=1e-12, msg=ground)
        self.assertAlmostEqual(ground["offset"], 0.0, delta=1e-12, msg=ground)
        self.assertTrue(ground["filter_exempt"], ground)
        blob = text_of(proc)
        self.assertIn("implicit ground", blob,
                      "the audit body does not carry the implicit-ground statement:\n%s" % blob[-1500:])
        self.assertIn("1 implicit ground", blob)
        self.assertIn("y=0 plane", blob)
        self.assertEqual(sum(instance["rigid_body_count"] for instance in data["instances"]),
                         len(data["rigid_bodies"]),
                         "rigid_bodies is no longer the sum of the per-instance rigid body counts ⇒ 世界里多了一个不属于任何资产的刚体，"
                         "and it is not named on its own in implicit_ground:%r" % (ground,))
        print("[T77] implicit ground: %r (that audit body line is in stdout;rigid_bodies=%d = 各实例之和）"
              % (ground, len(data["rigid_bodies"])))

    def test_a_body_whose_mask_excludes_the_ground_still_lands_on_it(self):
        _proc, data = self.runs[GROUND_SCENE]
        ground = data["implicit_ground"]
        ys = body_ys(data)
        modes = [body["mode"] for body in data["rigid_bodies"]]
        excluded = [j for j, body in enumerate(data["rigid_bodies"])
                    if not plain_filter_blocks(ground, body, 1 << body["collision_group"])]
        self.assertEqual(sorted(excluded), list(range(len(ys))),
                         "the rigid bodies of this scenario are not all of them the ones whose mask excludes the ground => this criterion cannot see whether the exemption is in place:"
                         "地面组/掩码 %r，各刚体 %r"
                         % ((ground["collision_group"], ground["collision_mask"]),
                            [(body["collision_group"], body["collision_mask"]) for body in data["rigid_bodies"]]))
        for j in range(len(ys)):
            self.assertIn(modes[j], ("physics", "physics-and-bone"), modes[j])
            # 取的是种世界时的初始 y 而不是第一帧：预滚 20+200 步已经把落地做完。
            seeded = data["rigid_bodies"][j]["initial_position"][1]
            self.assertGreater(seeded - min(ys[j]), 0.5,
                               "rigid body #%d never actually fell (this criterion spins on nothing):初始 y=%.6f min=%.6f"
                               % (j, seeded, min(ys[j])))
            self.assertGreaterEqual(min(ys[j]), -GROUND_EPS,
                                    "rigid body #%d fell through the y=0 plane (min y = %.6f, epsilon = %.3f): the ground did not catch it"
                                    % (j, min(ys[j]), GROUND_EPS))
            self.assertAlmostEqual(ys[j][-1], BALL_REST_HEIGHT, delta=GROUND_EPS,
                                   msg="rigid body #%d did not come to rest at the shape radius %.3f (final y = %.6f)"
                                       % (j, BALL_REST_HEIGHT, ys[j][-1]))
            tail = ys[j][-30:]
            self.assertLessEqual(max(tail) - min(tail), 1e-6,
                                 "rigid body #%d is still moving over the last 30 frames (y changes %.9g) => that is not coming to rest"
                                 % (j, max(tail) - min(tail)))
        print("[T77] collision-demo: the masks of %d spheres exclude the ground（地面组/掩码 %r），and it still rests at y=%.6f (radius %.3f)"
              % (len(ys), (ground["collision_group"], ground["collision_mask"]), min(ys[0]), BALL_REST_HEIGHT))

    def test_removing_the_ground_makes_the_same_reading_red(self):
        ground = self.red_data["implicit_ground"]
        self.assertFalse(ground["present"], ground)
        blob = text_of(self.red_proc)
        self.assertIn(NO_GROUND_ENV, blob,
                      "the counter-evidence switch has to name itself (otherwise this run looks normal):\n%s" % blob[-1500:])
        self.assertIn("0 implicit ground", blob)
        source_ys = body_ys(self.runs[GROUND_SCENE][1])
        red_ys = body_ys(self.red_data)
        for j in range(len(red_ys)):
            self.assertLess(min(red_ys[j]), GROUND_RED_ARM_Y,
                            "with no ground at all rigid body #%d still came to rest (min y = %.6f) => this reading does not know about the ground"
                            % (j, min(red_ys[j])))
            self.assertGreater(abs(red_ys[j][-1] - BALL_REST_HEIGHT), GROUND_EPS,
                               "with no ground rigid body #%d still ends at the radius height (%.6f)" % (j, red_ys[j][-1]))
        print("[T77] red arm (%s=1): the same scenario min y %.6f -> %.6f (the criterion upper bound is %.1f)"
              % (NO_GROUND_ENV, min(map(min, source_ys)), min(map(min, red_ys)), GROUND_RED_ARM_Y))

    def test_no_synthetic_scene_drops_a_mode_1_or_2_body_below_the_plane(self):
        worst = (None, None, 0.0)
        grounded = []
        scenes = set()
        for scene, (_proc, data) in sorted(self.runs.items()):
            ys = body_ys(data)
            for j in dynamic_indices(data):
                low = min(ys[j])
                if worst[0] is None or low < worst[2]:
                    worst = (scene, j, low)
                if low <= GROUND_BAND:
                    grounded.append("%s#%d(%.6f)" % (scene, j, low))
                    scenes.add(scene)
            self.assertGreaterEqual(min(min(ys[j]) for j in dynamic_indices(data)), -GROUND_EPS,
                                    "%s: a mode 1/2 rigid body fell below the y=0 plane (epsilon = %.3f)" % (scene, GROUND_EPS))
        self.assertGreaterEqual(len(scenes), 3,
                                "%d scenarios only %d of them have a rigid body that really drops to y<=%.1f => this gate is almost spinning on nothing:%r"
                                % (len(self.runs), len(scenes), GROUND_BAND, grounded))
        print("[T77] synthetic scenario x%d y gate: worst y=%.6f（%s#%s，ε=%.3f）；rigid bodies that drop to y<=%.1f: %d:%s"
              % (len(self.runs), worst[2], worst[0], worst[1], GROUND_EPS, GROUND_BAND, len(grounded),
                 " ".join(grounded[:6])))


class TheRealAssetNeverDropsBelowThePlaneTest(unittest.TestCase):
    """这个模型的尾巴（しっぽ１１/１２/１３）静置时会垂到 y<0（改动前实测 min y = -1.618061）。"""

    @classmethod
    def setUpClass(cls):
        cls.model, _motion = require_real_scene()
        cls.proc, cls.data = ground_probe("real", model=cls.model, frames=GROUND_REAL_FRAMES)
        cls.red_proc, cls.red_data = ground_probe("real-red", model=cls.model, frames=GROUND_REAL_FRAMES,
                                                  no_ground=True)
        for label, proc, data in (("the real-asset run", cls.proc, cls.data),
                                  ("the counter-evidence run of the real asset", cls.red_proc, cls.red_data)):
            if proc.returncode != 0 or data is None:
                raise AssertionError("%s 失败：\n%s\n%s" % (label, text_of(proc), proc.stderr))

    def test_every_mode_1_or_2_body_stays_above_the_plane(self):
        ys = body_ys(self.data)
        indices = dynamic_indices(self.data)
        self.assertGreater(len(indices), 20,
                           "this model has only %d mode 1/2 rigid bodies: that is not the chain being judged" % len(indices))
        caught = [(min(ys[j]), j) for j in indices if min(ys[j]) <= GROUND_BAND]
        self.assertGreaterEqual(len(caught), 1,
                                "no mode 1/2 rigid body drops to y<=%.1f => this gate is spinning on nothing (did the tail not hang down?)"
                                % GROUND_BAND)
        worst = min(min(ys[j]) for j in indices)
        for j in indices:
            self.assertGreaterEqual(min(ys[j]), -GROUND_EPS,
                                    "刚体 #%d '%s'（%s）sank below the y=0 plane: min y = %.6f (epsilon = %.3f)"
                                    % (j, self.data["rigid_bodies"][j]["name"],
                                       self.data["rigid_bodies"][j]["mode"], min(ys[j]), GROUND_EPS))
        print("[T77] real asset %d frames: %d mode 1/2 bodies in total, worst min y = %.6f, %d of them caught by the ground (deepest %s)"
              % (GROUND_REAL_FRAMES, len(indices), worst, len(caught),
                 self.data["rigid_bodies"][min(caught)[1]]["name"]))

    def test_without_the_ground_the_real_asset_falls_through(self):
        ys = body_ys(self.red_data)
        worst = min(min(ys[j]) for j in dynamic_indices(self.red_data))
        self.assertLess(worst, GROUND_RED_ARM_Y,
                        "with no ground the real asset worst min y = %.6f (it did not sink below %.1f) => the gate above will not go red"
                        % (worst, GROUND_RED_ARM_Y))
        print("[T77] real asset red arm (%s=1): worst min y = %.6f (the criterion upper bound is %.1f)"
              % (NO_GROUND_ENV, worst, GROUND_RED_ARM_Y))


def require_real_scene():
    try:
        return real_asset_scene()
    except unittest.SkipTest as skip:
        raise unittest.SkipTest(
            "本模块还有一族不依赖 .dsh/ 的臂：六个合成场景上的地面 / 掉穿判据（TheImplicitGroundIsNamedAndCatchesTest 与它的反证），所以这条 skip 不会把这一族的判决变静音。"
            "\n%s" % skip)

if __name__ == "__main__":
    unittest.main(verbosity=2)
