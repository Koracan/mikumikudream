#!/usr/bin/env python3
#    票 05 起本模块**不起窗口进程**：它那几跑读的是 mmdm.exe 的算子面（gizmo_dump 住会话那个不链 Qt 的库），
#   所以它不在 WINDOW_COLD_START_BUDGETS 里、也不在 WINDOW_HOST_REASONS 里（连 WINDOW-MODULE 那句声明一起删）。
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_19_ik_grab_key_space import key_at, run_cli, same_f32, vmd_bone_keys  # noqa: E402

import tmp_root

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
KEYS_MODEL = os.path.join(FIXTURES, "append-keys.pmx")
KEYS_MOTION = os.path.join(FIXTURES, "append-keys.vmd")
TRANS_MODEL = os.path.join(FIXTURES, "append-translate.pmx")
TRANS_MOTION = os.path.join(FIXTURES, "append-translate.vmd")
TMP = tmp_root.tmp_dir("t38-translation")
FRAME = 20
TRANSLATION_CHILD = "移動付与子"
SECOND_CHILD = "移動付与子1"
CONTROLS = ("対照", "付与親")


def require_fixture(paths):
    for path in paths:
        if not os.path.isfile(path):
            raise AssertionError("the tracked fixture %s is missing (it is on the books in assets/fixtures/manifest.json)" % path)


def gizmo_dump(model, motion, frame, ops, name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    argv = ["gizmo_dump", "--output", path, "--model", model, "--motion", motion,
            "--frame", str(frame)]
    for op in ops:
        argv += ["--op", op]
    proc = run_cli(*argv)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def seen_translate(text):
    marker = "seen pose translate=("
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
    raise AssertionError("inspect does not have %s" % name)


def bone_index(model, name):
    return int(bone_row(model, name).split("bone[", 1)[1].split("]", 1)[0])


class TranslationKeySpaceTest(unittest.TestCase):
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
                        "the handed-out translation is not this bone's own key | handed out = %s | expected = %s | %s"
                        % (result["transform"]["translate"], list(expected), self.text))
        self.assertTrue(same_f32(result["edit_request"]["transform"]["translate"], expected), self.text)
        seen = seen_translate(self.text)
        self.assertIsNotNone(seen, self.text)
        gap = max(abs(a - b) for a, b in zip(seen, expected))
        self.assertGreater(gap, 1e-3, "the number from the solve space is nearly the same as the one from the key space (difference %.9g) => this anchor has no discriminating power" % gap)

    def test_the_child_without_its_own_key_gets_zero(self):
        self.assertIsNotNone(self.dump2, self.text2)
        result = self.dump2["results"][0]
        self.assertTrue(result["ok"], self.text2)
        self.assertNotIn(SECOND_CHILD, vmd_bone_keys(TRANS_MOTION))
        self.assertTrue(same_f32(result["transform"]["translate"], (0.0, 0.0, 0.0)),
                        "what is handed out must be 0 (it has no key of its own) | handed out = %s | %s"
                        % (result["transform"]["translate"], self.text2))

    def test_the_control_bones_are_unchanged_by_this_fix(self):
        self.assertIsNotNone(self.dump, self.text)
        for index, bone in enumerate(CONTROLS, start=1):
            result = self.dump["results"][index]
            self.assertTrue(result["ok"], self.text)
            expected = key_at(KEYS_MOTION, bone, FRAME)[1]
            self.assertTrue(same_f32(result["transform"]["translate"], expected),
                            "%s was moved | handed out = %s | expected = %s" % (bone, result["transform"]["translate"], list(expected)))


class DragSeedTest(unittest.TestCase):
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
                        "the drag seed is not a number from the key space | seed = %s | expected = %s | %s"
                        % (result["drag"]["start"]["translate"], list(expected), self.text))


if __name__ == "__main__":
    unittest.main()
