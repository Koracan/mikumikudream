#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 05: 世界成为资源 —— 两把键、命中不走一步、姿态是交出来的单位。

What this judges
----------------
一，世界那把键是两把：写一个物理碰不到的键（先端是那根带刚体的骨的子骨，世界读不到它）之后世界不重建；
   写一根带刚体的骨（棒）之后世界一定重建。读数只有一格：世界一共建过几次（world_diagnostics.rebuilds）。
二，命中时世界一步都不走：同一帧走到第二遍（中间没有编辑）是一次命中，读数带 hit=true 与 substeps=0；
   没算过的那一帧不是命中，substeps>0。
三，同一帧经两条不同的到达路径交出来的姿态字节相同（导出预览的约定）：从 0 直上 30 与 0 -> 10 -> 30 两份
   dump_bones 的 sha256 相同。

This reads only the product's own readings: world_diagnostics 的 rebuilds/hit/substeps/elapsed_ms 与 dump_bones
落盘的字节。位置不是任何一格（票 05 删了 state 的 world_frame 与 world_results_stale），所以这一条不读位置。

判不了什么
----------
- 不判耗时上限（elapsed_ms 只报出来，不设上界：机器不同）。
- 不判世界内部（接触缓存、睡眠）：它是资源的内部账。
- 不判快照环那一条（导出预览的长距离回退由别的判据盯着）。
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root                                          # noqa: E402

_TOOLS = os.path.join(ROOT, "tools")
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)

import hashing  # noqa: E402
from control_port_support import run_code                # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
MOTION = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.vmd")
TMP = tmp_root.tmp_dir("t417-the-world-is-a-resource")
FRAME = 30
HALFWAY = 10
MISS_FRAME = 25
#   两根骨的名字（这一份样机的骨架是 全ての親 / 支点 / 棒 / 先端）：棒上载着刚体，先端是它的子骨、世界读不到。
ROD = u"\u68d2"
TIP = u"\u5148\u7aef"


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def run(port, code):
    return run_code(port.port, "import mmdm\n" + code)


def ran(answer, what):
    if answer.get("status") != "ok":
        raise AssertionError("%s did not run: %s" % (what, fold(json.dumps(answer))))
    return answer["result"]


SCRIPT = '''
import hashlib
import json
import mmdm


def call(operator, **params):
    return mmdm.invoke_operator(operator, **params)


def world():
    return call("world_diagnostics")["data"]


def bones(tag):
    path = __BONES__ % tag
    call("dump_bones", output=path)
    return hashing.sha256_file(path)


call("new_project")
call("add_model", path=__MODEL__)
call("open_motion", path=__MOTION__)
call("switch_physics", on=True)
call("set_preview", name="export")
call("set_frame", frame=__FRAME__)
at_the_frame = world()
call("motion_set_key", bone=__TIP__, frame=__FRAME__, translation="0.05,0,0")
call("set_frame", frame=__FRAME__)
after_the_tip = world()
call("motion_set_key", bone=__ROD__, frame=__FRAME__, translation="0.05,0,0")
call("set_frame", frame=__FRAME__)
after_the_rod = world()
#   命中：走回去再走上来，中间没有编辑（那一帧的答案在缓存里）
call("set_frame", frame=0)
call("set_frame", frame=__FRAME__)
hit = world()
#   没算过的一帧：世界要走过去
call("set_frame", frame=__MISS__)
miss = world()
#   同一帧两条到达路径
call("set_frame", frame=__FRAME__)
straight = bones("straight")
call("set_frame", frame=0)
call("set_frame", frame=__HALFWAY__)
call("set_frame", frame=__FRAME__)
by_the_way = bones("by-the-way")
result = {
    "at_the_frame": at_the_frame,
    "after_the_tip": after_the_tip,
    "after_the_rod": after_the_rod,
    "miss": miss,
    "hit": hit,
    "straight": straight,
    "by_the_way": by_the_way,
    "rod": __ROD__,
    "tip": __TIP__,
}
'''

CODE = (SCRIPT
        .replace("__FRAME__", str(FRAME))
        .replace("__HALFWAY__", str(HALFWAY))
        .replace("__MISS__", str(MISS_FRAME))
        .replace("__MODEL__", repr(MODEL))
        .replace("__MOTION__", repr(MOTION))
        .replace("__ROD__", repr(ROD))
        .replace("__TIP__", repr(TIP))
        .replace("__BONES__", repr(os.path.join(TMP, "bones-%s.jsonl"))))

_ARM = []


def the_arm():
    if _ARM:
        return _ARM[0]
    os.makedirs(TMP, exist_ok=True)
    port = PortOnAHostWithNoWindow(label="t417-the-world-is-a-resource")
    try:
        arm = ran(run(port, CODE), "the one script")
    finally:
        port.close()
    _ARM.append(arm)
    return arm


def rebuild_problems(arm):
    """一：物理碰不到的那根骨写下去世界不重建；带刚体的那根骨写下去一定重建。"""
    problems = []
    before = (arm["at_the_frame"] or {}).get("rebuilds")
    tip = (arm["after_the_tip"] or {}).get("rebuilds")
    rod = (arm["after_the_rod"] or {}).get("rebuilds")
    if before is None or tip is None or rod is None:
        return ["the world diagnostics reading carries no rebuilds cell: %r"
                % ({k: arm[k] for k in ("at_the_frame", "after_the_tip", "after_the_rod")},)]
    if tip != before:
        problems.append("writing a key on %r (a bone no rigid body hangs on: the world never reads it) rebuilt the"
                        " world: rebuilds %r -> %r" % (arm["tip"], before, tip))
    if not rod > tip:
        problems.append("writing a key on %r (a bone a rigid body hangs on) did not rebuild the world: rebuilds"
                        " %r -> %r" % (arm["rod"], tip, rod))
    return problems


def hit_problems(arm):
    """二：命中时一步都不走；没算过的那一帧不是命中。"""
    problems = []
    miss = arm["miss"] or {}
    hit = arm["hit"] or {}
    if miss.get("hit") is not False:
        problems.append("the frame that nothing had computed answered as a hit: %r" % (miss,))
    if not (miss.get("substeps") or 0) > 0:
        problems.append("the world took no substep for a frame nothing had computed: %r" % (miss,))
    if hit.get("hit") is not True:
        problems.append("the same frame read a second time with no edit between was not a hit: %r" % (hit,))
    if (hit.get("substeps") or 0) != 0:
        problems.append("the world took %r substep(s) on a hit: a frame the cache answers does not walk the world"
                        % (hit.get("substeps"),))
    return problems


def path_problems(arm):
    """三：同一帧两条到达路径的姿态字节相同。"""
    if not arm["straight"] or not arm["by_the_way"]:
        return ["one of the two arrivals wrote no bone dump at all: %r"
                % ({k: arm[k] for k in ("straight", "by_the_way")},)]
    if arm["straight"] != arm["by_the_way"]:
        return ["the same frame reached straight (%s) and by the way (%s) does not carry the same pose bytes"
                % (arm["straight"][:16], arm["by_the_way"][:16])]
    return []


class TheWorldIsAResourceTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.arm = the_arm()

    def test_a_key_no_physical_bone_carries_does_not_rebuild_the_world(self):
        self.assertEqual(rebuild_problems(self.arm), [], "\n".join(rebuild_problems(self.arm)))
        print("[T417] A: rebuilds tip %r -> %r, rod -> %r"
              % ((self.arm["at_the_frame"] or {}).get("rebuilds"),
                 (self.arm["after_the_tip"] or {}).get("rebuilds"),
                 (self.arm["after_the_rod"] or {}).get("rebuilds")))

    def test_a_hit_takes_no_substep(self):
        self.assertEqual(hit_problems(self.arm), [], "\n".join(hit_problems(self.arm)))
        print("[T417] B: miss substeps=%r hit substeps=%r elapsed_ms=%r"
              % ((self.arm["miss"] or {}).get("substeps"), (self.arm["hit"] or {}).get("substeps"),
                 (self.arm["hit"] or {}).get("elapsed_ms")))

    def test_two_arrivals_carry_the_same_pose_bytes(self):
        self.assertEqual(path_problems(self.arm), [], "\n".join(path_problems(self.arm)))
        print("[T417] C: straight=%s by the way=%s"
              % (str(self.arm["straight"])[:16], str(self.arm["by_the_way"])[:16]))


class TheDoctoredReadingsGoRedTest(unittest.TestCase):
    """反证：只改判据这一侧的读数，每一条都必须红并点名。"""

    def setUp(self):
        self.assertFalse(rebuild_problems(the_arm()) or hit_problems(the_arm()) or path_problems(the_arm()),
                         "the control arm is not green: %r"
                         % (rebuild_problems(the_arm()) + hit_problems(the_arm()) + path_problems(the_arm()),))

    def test_a_tip_key_that_rebuilt_the_world_is_red(self):
        arm = dict(the_arm())
        arm["after_the_tip"] = dict(arm["after_the_tip"])
        arm["after_the_tip"]["rebuilds"] = (arm["at_the_frame"] or {}).get("rebuilds", 0) + 1
        red = rebuild_problems(arm)
        self.assertTrue(red, "a world rebuilt by a key no physical bone carries was accepted as a world kept")
        self.assertIn("rebuilt the world", " | ".join(red))
        print("[T417] D: %s" % red[0][:240])

    def test_a_rod_key_that_did_not_rebuild_the_world_is_red(self):
        arm = dict(the_arm())
        arm["after_the_rod"] = dict(arm["after_the_rod"])
        arm["after_the_rod"]["rebuilds"] = (arm["after_the_tip"] or {}).get("rebuilds", 0)
        red = rebuild_problems(arm)
        self.assertTrue(red, "a world that did not rebuild under a key a rigid body hangs on was accepted")
        self.assertIn("did not rebuild the world", " | ".join(red))
        print("[T417] E: %s" % red[0][:240])

    def test_a_hit_that_took_a_substep_is_red(self):
        arm = dict(the_arm())
        arm["hit"] = dict(arm["hit"])
        arm["hit"]["substeps"] = 2
        red = hit_problems(arm)
        self.assertTrue(red, "a hit that walked the world one substep was accepted as a hit")
        self.assertIn("substep", " | ".join(red))
        print("[T417] F: %s" % red[0][:240])

    def test_two_arrivals_that_differ_are_red(self):
        arm = dict(the_arm())
        arm["by_the_way"] = "0" * 64
        red = path_problems(arm)
        self.assertTrue(red, "two arrivals that carry different pose bytes were accepted as the same frame")
        self.assertIn("same pose bytes", " | ".join(red))
        print("[T417] G: %s" % red[0][:240])


if __name__ == "__main__":
    unittest.main()
