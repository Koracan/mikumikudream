#!/usr/bin/env python3
import json
import math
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


# physics_selftest 是另一个世界：配方编译在二进制里（30 帧、重力 (0,-98,0)、N=2），不读 profile。
SELFTEST_WORLD_MARK = "its own independent world"
SELFTEST_RECIPE_TEXT = ("frame_rate=30", "gravity=(0, -98, 0)", "default N=2")


def selftest_run(*argv):
    proc = subprocess.run([cli_exe(), "physics_selftest", *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", cwd=ROOT)
    return proc, text_of(proc)


def other_world_profile(tag="other-world"):
    os.makedirs(TMP, exist_ok=True)
    with open(os.path.join(ROOT, "profiles", "stable.json"), encoding="utf-8") as handle:
        document = json.load(handle)
    document["frame_rate"] = 60
    document["gravity"] = [0, -50, 0]
    document["substeps"] = {"default": 4, "allowed": [1, 2, 4]}
    path = os.path.join(TMP, tag + ".json")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(document, handle, ensure_ascii=False, indent=2)
    return path


class TheThirdWorldIsNamedAndRefusesTest(unittest.TestCase):

    def test_the_operator_names_its_own_world(self):
        proc, text = selftest_run()
        self.assertEqual(proc.returncode, 0, text)
        self.assertIn(SELFTEST_WORLD_MARK, text,
                      "physics_selftest 没有点名它是另一个独立世界：读的人只能靠读源码才知道"
                      "他看到的数不是 bake / 物理探针那个世界里的数：\n" + text[:600])
        for token in SELFTEST_RECIPE_TEXT:
            self.assertIn(token, text, "点名里缺了配方常量 %r" % token)
        self.assertIn("N=2", text)
        self.assertIn("steps=180", text)
        self.assertNotIn("[WARN]", text, "没给 --profile 时不该有警告（既有判据）：\n" + text[:600])

    def test_a_profile_that_agrees_is_a_named_warning_not_a_refusal(self):
        proc, text = selftest_run("--profile", "stable")
        self.assertEqual(proc.returncode, 0, text)
        self.assertIn("--profile 'stable'", text)
        self.assertIn("NO effect", text)

    def test_a_profile_that_would_change_the_world_is_refused_by_name(self):
        path = other_world_profile()
        proc, text = selftest_run("--profile", path)
        self.assertNotEqual(proc.returncode, 0,
                            "一个会给出另一个世界的 profile 被接受了（rc=0）：这正是「接受并忽略」\n"
                            + text[:800])
        self.assertIn("[FAIL]", text)
        self.assertIn(path, text, "the refusing run did not name which profile it refused")
        for token in ("frame_rate=60", "gravity=(0, -50, 0)", "default N=4"):
            self.assertIn(token, text, "拒绝的理由里没有点名不一致的那一项 %r" % token)
        self.assertNotIn("[OK] bullet 2.76 linked", text,
                         "the refusing run ran the recipe anyway: the refusal has to happen before the world is built")
        print("[T77] 判据 C：另一个世界（帧率/重力/默认 N 都不一致）被点名拒绝（rc=%d）" % proc.returncode)

    def test_an_explicit_n_only_removes_the_n_conflict(self):
        path = other_world_profile()
        proc, text = selftest_run("--profile", path, "--substeps", "4")
        self.assertNotEqual(proc.returncode, 0,
                            "--substeps 抵掉 N 那一项之后，帧率与重力两项仍然必须拒绝：\n" + text[:800])
        self.assertIn("frame_rate=60", text)
        self.assertIn("gravity=(0, -50, 0)", text)
        self.assertNotIn("default N=4", text,
                         "--substeps 给了 N 之后不该再拿 profile 的默认 N 说事（那一项已经被覆写）：\n"
                         + text[:800])


if __name__ == "__main__":
    unittest.main(verbosity=2)
