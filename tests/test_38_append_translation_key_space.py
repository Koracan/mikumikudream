#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 38（平移半）：GUI 交给写回缝的**平移**必须是键空间的值。

与票 19 的 ②（旋转）**同一形状**：keypose（gizmo_session.cpp:1211）与拖拽种子（:714）共用
key_space_translation(pose) = pose.anim_translate。修之前两处交出去的「pose.translate - 静止局部平移」
在付与**平移**不为 0 时**多带一份付与量**，消费方会**再付与一次**（双重付与）。
命中了哪一类骨：append-keys 的 移動付与子（自有键 (0,0,0.25)）与 append-translate 的 移動付与子1
（那份动作里它**一条键都没有** ⇒ 期望 (0,0,0)）—— 两份都是**tracked** 装置。

判据：期望值 = **装置自己的字节**；装置内负控 = 対照 / 付与親（没有付与标记 ⇒ 修复前后同一个数）；
反证 = 把两处换回旧值（含付与）⇒ 判别锚那两条必须红。

★ rest_local_translation 的定义、语义与**用法**（keypose 的日志行）都没动。
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_19_ik_grab_key_space import key_at, run_cli, run_gui, same_f32, vmd_bone_keys  # noqa: E402

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
KEYS_MODEL = os.path.join(FIXTURES, "append-keys.pmx")
KEYS_MOTION = os.path.join(FIXTURES, "append-keys.vmd")
TRANS_MODEL = os.path.join(FIXTURES, "append-translate.pmx")
TRANS_MOTION = os.path.join(FIXTURES, "append-translate.vmd")
TMP = os.path.join(ROOT, "build", "test-tmp", "t38-translation")
FRAME = 20
TRANSLATION_CHILD = "移動付与子"
SECOND_CHILD = "移動付与子1"
CONTROLS = ("対照", "付与親")


def require_fixture(paths):
    for path in paths:
        if not os.path.isfile(path):
            raise AssertionError("缺 tracked 装置 %s（assets/fixtures/manifest.json 记账）" % path)


def gizmo_dump(model, motion, frame, ops, name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    argv = ["--gizmo-dump", path, "--model", model, "--motion", motion, "--frame", str(frame)]
    for op in ops:
        argv += ["--gizmo-op", op]
    proc = run_gui(*argv)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def seen_translate(text):
    """会话日志里的「看见的姿态 translate=(...)」—— 那是**解算空间**的数（修复前交出去的就是它）。"""
    marker = "看见的姿态 translate=("
    for line in text.split(chr(10)):
        if marker in line:
            start = line.index(marker) + len(marker)
            body = line[start:line.index(chr(41), start)]
            return tuple(float(value) for value in body.split(","))
    return None


def bone_row(model, name):
    proc = run_cli("inspect", "--model", model)
    for row in (proc.stdout + proc.stderr).split(chr(10)):
        if "bone[" in row and ("'" + name + "'") in row:
            return row
    raise AssertionError("inspect 里没有 %s" % name)


def bone_index(model, name):
    return int(bone_row(model, name).split("bone[", 1)[1].split("]", 1)[0])


class TranslationKeySpaceTest(unittest.TestCase):
    """入口 1 keypose：交出去的平移必须是这根骨**自己的**动画平移。"""

    @classmethod
    def setUpClass(cls):
        require_fixture((KEYS_MODEL, KEYS_MOTION, TRANS_MODEL, TRANS_MOTION))
        cls.proc, cls.dump = gizmo_dump(KEYS_MODEL, KEYS_MOTION, FRAME,
                                        ["keypose:%s:%d" % (TRANSLATION_CHILD, FRAME),
                                         "keypose:%s:%d" % (CONTROLS[0], FRAME),
                                         "keypose:%s:%d" % (CONTROLS[1], FRAME)], "keys.json")
        cls.text = cls.proc.stdout + cls.proc.stderr
        cls.proc2, cls.dump2 = gizmo_dump(TRANS_MODEL, TRANS_MOTION, FRAME,
                                          ["keypose:%s:%d" % (SECOND_CHILD, FRAME)], "trans.json")
        cls.text2 = cls.proc2.stdout + cls.proc2.stderr

    def test_keypose_hands_the_bones_own_animation_translation(self):
        self.assertIsNotNone(self.dump, self.text)
        result = self.dump["results"][0]
        self.assertTrue(result["ok"], self.text)
        expected = key_at(KEYS_MOTION, TRANSLATION_CHILD, FRAME)[1]
        self.assertTrue(same_f32(result["transform"]["translate"], expected),
                        "交出去的平移不是这根骨自己的键 | 交出去 = %s | 期望 = %s | %s"
                        % (result["transform"]["translate"], list(expected), self.text))
        self.assertTrue(same_f32(result["edit_request"]["transform"]["translate"], expected), self.text)
        seen = seen_translate(self.text)
        self.assertIsNotNone(seen, self.text)
        gap = max(abs(a - b) for a, b in zip(seen, expected))
        self.assertGreater(gap, 1e-3, "解算空间的数与键空间的数几乎一样（差 %.9g）⇒ 这条锚没有判别力" % gap)

    def test_the_child_without_its_own_key_gets_zero(self):
        """append-translate 的 移動付与子1 在这份动作里**一条键都没有** ⇒ 键空间的数必须是 0。"""
        self.assertIsNotNone(self.dump2, self.text2)
        result = self.dump2["results"][0]
        self.assertTrue(result["ok"], self.text2)
        self.assertNotIn(SECOND_CHILD, vmd_bone_keys(TRANS_MOTION))
        self.assertTrue(same_f32(result["transform"]["translate"], (0.0, 0.0, 0.0)),
                        "交出去的应当是 0（它没有自己的键）| 交出去 = %s | %s"
                        % (result["transform"]["translate"], self.text2))

    def test_the_control_bones_are_unchanged_by_this_fix(self):
        """装置内负控（没有付与标记）：这条**修复前后都绿**，它界定「改了多少」。"""
        self.assertIsNotNone(self.dump, self.text)
        for index, bone in enumerate(CONTROLS, start=1):
            result = self.dump["results"][index]
            self.assertTrue(result["ok"], self.text)
            expected = key_at(KEYS_MOTION, bone, FRAME)[1]
            self.assertTrue(same_f32(result["transform"]["translate"], expected),
                            "%s 被动了 | 交出去 = %s | 期望 = %s" % (bone, result["transform"]["translate"], list(expected)))


class DragSeedTest(unittest.TestCase):
    """入口 2：拖拽种子（与 keypose 共用同一个定义）。"""

    @classmethod
    def setUpClass(cls):
        require_fixture((KEYS_MODEL, KEYS_MOTION))
        os.makedirs(TMP, exist_ok=True)
        index = bone_index(KEYS_MODEL, TRANSLATION_CHILD)
        probe, probe_dump = gizmo_dump(KEYS_MODEL, KEYS_MOTION, FRAME,
                                       ["select:%d" % index, "hit:translate:640,400"], "drag-probe.json")
        if probe.returncode != 0 or probe_dump is None:
            raise AssertionError(probe.stdout + probe.stderr)
        pivot = probe_dump["results"][-1]["handle_hit"]["pivot_screen"]
        px, py = int(round(pivot[0])), int(round(pivot[1]))
        ops = ["select:%d" % index,
               "grab:translate:world:axis:0:%d,%d:%d,%d" % (px, py, px + 100, py)]
        cls.proc, cls.dump = gizmo_dump(KEYS_MODEL, KEYS_MOTION, FRAME, ops, "drag.json")
        cls.text = cls.proc.stdout + cls.proc.stderr

    def test_the_drag_seed_is_the_own_animation_translation(self):
        self.assertIsNotNone(self.dump, self.text)
        result = self.dump["results"][-1]
        self.assertTrue(result["ok"], self.text)
        expected = key_at(KEYS_MOTION, TRANSLATION_CHILD, FRAME)[1]
        self.assertTrue(same_f32(result["drag"]["start"]["translate"], expected),
                        "拖拽种子不是键空间的数 | 种子 = %s | 期望 = %s | %s"
                        % (result["drag"]["start"]["translate"], list(expected), self.text))


if __name__ == "__main__":
    unittest.main()
