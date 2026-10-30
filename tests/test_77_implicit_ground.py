#!/usr/bin/env python3
"""票 17：删了「六个合成场景里没有一个 mode 1/2 刚体掉到 y=0 以下」那一条（含它的两个防空转门槛）。它判的与 collision-demo 那一条是同一件事（地面接住刚体），只是半径更大、场景更多；重新立的条件：地面豁免按场景不同，或某个场景里刚体的初始高度不再是产品自报的一格读数。"""
import json
import os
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
                                        cli_exe)

# 世界自带的 y=0 静态地面不参与 group/mask 过滤（参考实现 MMDPhysics.cpp:84-98）；去掉豁免实测 p1.y = -6181.411620。
GROUND_SCENE = "collision-demo"
GROUND_FRAMES = 240
BALL_REST_HEIGHT = 0.2                   # 球的形状半径 0.2 是场景里写死的那个数，不是物理算出来的。# ε = 0.05 单位 ≈ 4 毫米，是一次 60Hz 自由落体位移（0.0136）的 3.7 倍；实测最坏 +0.2，掉穿是几千单位。
GROUND_EPS = 0.05
#: 把读数里的球体轨迹整体压下去多少：一个掉穿了 y=0 的球与新地面读数之间的差距由产品自己的读数决定，这个数
#: 只决定它有多难看。
DOCTORED_DROP = 5.0


def ground_probe(tag, scene, frames=GROUND_FRAMES):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "ground-" + tag + ".json")
    if os.path.isfile(path):
        os.remove(path)
    argv = [cli_exe(), "physics_probe", "--synthetic", scene, "--frames", str(frames), "--bones", "0",
            "--output", path]
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT,
                          env=dict(os.environ))
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def body_ys(data):
    return [[frame["bodies"][j][1] for frame in data["frames"] if j < len(frame["bodies"])]
            for j in range(len(data["rigid_bodies"]))]


def plain_filter_blocks(ground, body, group):
    """判法同 Bullet 的 needsBroadphaseCollision：(组0 & 掩码1) != 0 且 (组1 & 掩码0) != 0；AllFilter 可能是负的短整数。"""
    return bool(ground["collision_group"] & body["collision_mask"]) and \
        bool(group & ground["collision_mask"])


def naming_problems(data):
    """一：世界自带的 y=0 地面被点名，且它不多算成一份刚体。"""
    problems = []
    ground = data["implicit_ground"]
    if not ground["present"]:
        problems.append("implicit_ground.present reads %r, expected true: this world's own static plane y=0 is what"
                        " this criterion is about" % (ground["present"],))
        return problems
    for axis, wanted in ((0, 0.0), (1, 1.0), (2, 0.0)):
        if abs(ground["normal"][axis] - wanted) > 1e-12:
            problems.append("implicit_ground.normal[%d] reads %r, expected %r (the plane faces +Y)"
                            % (axis, ground["normal"][axis], wanted))
    if abs(ground["offset"]) > 1e-12:
        problems.append("implicit_ground.offset reads %r, expected 0.0 (the plane sits at y=0)" % (ground["offset"],))
    if not ground["filter_exempt"]:
        problems.append("implicit_ground.filter_exempt reads %r, expected true: the ground is registered as not"
                        " participating in the PMX group/mask filter (a mask that excludes it lets a body fall"
                        " straight through)" % (ground["filter_exempt"],))
    declared = sum(instance["rigid_body_count"] for instance in data["instances"])
    if declared != len(data["rigid_bodies"]):
        problems.append("rigid_bodies carries %d row(s) and the instances declare %d: the world holds a rigid body"
                        " that belongs to no asset, and it is not named on its own in implicit_ground:%r"
                        % (len(data["rigid_bodies"]), declared, ground))
    return problems


def catch_problems(data):
    """二：刚体真的落到地面上并停在那里（mask 排除了地面也照样落地）。"""
    problems = []
    ground = data["implicit_ground"]
    ys = body_ys(data)
    modes = [body["mode"] for body in data["rigid_bodies"]]
    excluded = [j for j, body in enumerate(data["rigid_bodies"])
                if not plain_filter_blocks(ground, body, 1 << body["collision_group"])]
    if sorted(excluded) != list(range(len(ys))):
        problems.append("the rigid bodies of this scenario are not all of them the ones whose mask excludes the"
                        " ground => this criterion cannot see whether the exemption is in place:"
                        " ground group/mask %r, bodies %r"
                        % ((ground["collision_group"], ground["collision_mask"]),
                           [(body["collision_group"], body["collision_mask"]) for body in data["rigid_bodies"]]))
        return problems
    for j in range(len(ys)):
        if modes[j] not in ("physics", "physics-and-bone"):
            problems.append("rigid body #%d has mode %r, expected physics or physics-and-bone: a body nothing drives"
                            " never falls, so this criterion would spin on nothing" % (j, modes[j]))
            continue
        # 取的是种世界时的初始 y 而不是第一帧：预滚 20+200 步已经把落地做完。
        seeded = data["rigid_bodies"][j]["initial_position"][1]
        if not seeded - min(ys[j]) > 0.5:
            problems.append("rigid body #%d never actually fell (this criterion spins on nothing): initial y=%.6f"
                            " min=%.6f" % (j, seeded, min(ys[j])))
        if not min(ys[j]) >= -GROUND_EPS:
            problems.append("rigid body #%d fell through the y=0 plane (min y = %.6f, epsilon = %.3f): the ground did"
                            " not catch it" % (j, min(ys[j]), GROUND_EPS))
        if not abs(ys[j][-1] - BALL_REST_HEIGHT) <= GROUND_EPS:
            problems.append("rigid body #%d did not come to rest at the shape radius %.3f (final y = %.6f)"
                            % (j, BALL_REST_HEIGHT, ys[j][-1]))
        tail = ys[j][-30:]
        if not max(tail) - min(tail) <= 1e-6:
            problems.append("rigid body #%d is still moving over the last 30 frames (y changes %.9g) => that is not"
                            " coming to rest" % (j, max(tail) - min(tail)))
    return problems


class TheImplicitGroundIsNamedAndCatchesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        proc, data = ground_probe(GROUND_SCENE, scene=GROUND_SCENE)
        if proc.returncode != 0 or data is None:
            raise AssertionError("physics_probe --synthetic %s 失败：\n%s\n%s"
                                 % (GROUND_SCENE, text_of(proc), proc.stderr))
        cls.runs = {GROUND_SCENE: (proc, data)}

    def test_the_world_s_ground_is_named_on_both_sides(self):
        proc, data = self.runs[GROUND_SCENE]
        ground = data["implicit_ground"]
        problems = naming_problems(data)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T77] implicit ground: %r (that audit body line is in stdout;rigid_bodies=%d = 各实例之和）"
              % (ground, len(data["rigid_bodies"])))

    def test_a_body_whose_mask_excludes_the_ground_still_lands_on_it(self):
        _proc, data = self.runs[GROUND_SCENE]
        ground = data["implicit_ground"]
        problems = catch_problems(data)
        self.assertEqual(problems, [], "\n".join(problems))
        ys = body_ys(data)
        print("[T77] collision-demo: the masks of %d spheres exclude the ground（地面组/掩码 %r），and it still rests at y=%.6f (radius %.3f)"
              % (len(ys), (ground["collision_group"], ground["collision_mask"]), min(ys[0]), BALL_REST_HEIGHT))

    def test_a_reading_without_the_ground_or_with_falling_bodies_is_red(self):
        """反证（判据这一侧把读数改坏）：地面那一格说没有地面，球体的每一帧都被压到 y=0 以下，两条判词必红。"""
        data = json.loads(json.dumps(self.runs[GROUND_SCENE][1]))
        data["implicit_ground"]["present"] = False
        data["implicit_ground"]["filter_exempt"] = False
        for frame in data["frames"]:
            for body in frame["bodies"]:
                body[1] = body[1] - DOCTORED_DROP
        named = naming_problems(data)
        caught = catch_problems(data)
        self.assertTrue(named, "the doctored reading says the world has no ground at all and the first item stayed"
                               " green")
        self.assertTrue(caught, "the doctored reading has every body %.1f units under the ground and the second item"
                                " stayed green" % DOCTORED_DROP)
        joined = "\n".join(named + caught)
        self.assertIn("implicit_ground.present reads False", joined,
                      "the red does not name the cell it is about:\n%s" % joined)
        self.assertIn("fell through the y=0 plane", joined,
                      "the red does not name the falling body:\n%s" % joined)
        self.assertIn("expected", joined, "the red does not name what was expected:\n%s" % joined)
        floor = min(min(ys) for ys in body_ys(data))
        self.assertLess(floor, -DOCTORED_DROP / 2.0,
                        "the doctored reading's lowest y is %.6f: the doctoring did not put the bodies under the"
                        " ground" % floor)
        print("[T77] doctored arm: implicit_ground.present=%r, lowest y %.6f (dropped by %.1f); the red names: %s"
              % (data["implicit_ground"]["present"], floor, DOCTORED_DROP, (named + caught)[0][:200]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
