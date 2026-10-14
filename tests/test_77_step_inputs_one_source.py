#!/usr/bin/env python3
"""step 的输入各自只有一个来源（T77 拆出的一族）。

  * dt：只许由 resolve_physics_inputs() 算出来 —— 哪个入口再自己写一遍 1/(frame_rate*N) 就红；
  * N：同一份具名 profile 在**六个**入口（dump_bones / bake / export_abc / physics_probe /
    eval_probe / GUI 时间轴）必须给出同一个数（不给 --substeps 时 = profile 自己的默认）。
"""
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
#   冷启的数是 worker 里真的数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。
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

from physics_invariants_support import (MODEL,
                                        MOTION,
                                        TMP,
                                        cli_exe,
                                        lex_lines,
                                        load_pairs,
                                        patch_pairs,
                                        probe_cli,
                                        run_gui,
                                        timeline_dump)

# ------------------------------------------------------------------ 判据：dt 只有一个来源

#: 「这一次模拟的 dt」只许由 resolve_physics_inputs()（src/physics/physics_inputs.h）算出来：
#: 谁再自己写一遍 1/(frame_rate*N) 或 1/(30*N)，frame_rate != 30 的 profile 就会在两条路上给出两个时间。
#: 唯一的例外是那两处**定义**（physics_profile.cpp 的 step_seconds、physics_inputs.h 自己）。
DT_ENTRY_FILES = ("src/eval/skeleton_evaluator.cpp", "src/eval/dump_bones_operator.cpp",
                  "src/eval/eval_probe_operator.cpp", "src/export/export_abc_operator.cpp",
                  "src/bake/bake_operator.cpp",
                  #   时间轴那一族拆开之后，这一族里的文本住在这几份文件里 —— 判的还是同一批文本
                  #   （谁再手写一遍 1/(frame_rate*N) 就点名 文件:行）。
                  "src/session/timeline.cpp", "src/session/timeline_world.cpp",
                  "src/session/timeline_edit.cpp", "src/session/timeline_digest.cpp",
                  "src/session/timeline_run.cpp", "src/session/timeline_internal.h",
                  "src/physics/physics_driver.h", "src/physics/physics_probe_operator.cpp")
DT_DIVISION = re.compile(r"1\.0?\s*/")


def hand_rolled_dt_offenders(pairs):
    offenders = []
    for rel, text in pairs:
        _no_comments, code_only = lex_lines(text)
        for index, line in enumerate(code_only):
            if "frame_rate" not in line and "substep" not in line:
                continue   # dt 的形状是 1/(frame_rate*N)：帧号->时刻那一类除法没有 N，不是它
            if DT_DIVISION.search(line):
                offenders.append("%s:%d computed dt itself again (dt may only be computed by resolve_physics_inputs()): %s"
                                 % (rel, index + 1, line.strip()))
    return offenders


class OneSourceForTheStepSecondsTest(unittest.TestCase):
    """一次模拟恰有一个 dt 来源（世界输入值对象）。形状判据 + 内存副本上的反证。"""

    def test_no_entry_point_computes_its_own_dt(self):
        pairs = load_pairs(ROOT, DT_ENTRY_FILES)
        self.assertEqual(len(pairs), len(DT_ENTRY_FILES), [rel for rel, _text in pairs])
        offenders = hand_rolled_dt_offenders(pairs)
        self.assertEqual(offenders, [],
                         "the entry point grew a second authority on time (a profile with another frame_rate diverges from the profile):\n"
                         + "\n".join(offenders))

    def test_putting_a_hand_rolled_dt_back_is_red_and_names_the_line(self):
        pairs = load_pairs(ROOT, DT_ENTRY_FILES)
        self.assertEqual(hand_rolled_dt_offenders(pairs), [],
                         "the control group (the untouched file) is already red: this criterion has no discriminating power")
        patched = patch_pairs(pairs, "src/physics/physics_driver.h",
                              "    result.step_seconds = config.inputs.step_seconds;",
                              "    result.step_seconds = 1.0 / (static_cast<double>(config.frame_rate) * "
                              "static_cast<double>(config.substeps));")
        offenders = hand_rolled_dt_offenders(patched)
        self.assertTrue(any(o.startswith("src/physics/physics_driver.h:") for o in offenders),
                        "computing dt back in itself did not go red: %r" % (offenders,))


# ------------------------------------------------------------------ 判据：同一个 profile 在四个入口给出同一个 N

#: 「同一个具名 profile ⇒ 同一个离散化」：不给 --substeps 时，N 必须是**profile 自己的默认**
#: （profiles/stable.json 的 notes 自己写着「换了 --substeps 就不要指望与 stable 的逐帧结果一致」，
#: 所以 N 是 profile 的一部分，不是各入口自己的常量）。
#:
#: 拿 stock stable（默认 2）判不出这条：谁写死 2，看起来都是对的 —— GUI 就写死过 2，而
#: dump_bones 写死的是 1。所以这条判据的探针 profile **默认值刻意不等于 2**（default=4，
#: allowed 仍是 [1, 2, 4]）：任何入口自己写一个常量都会当场分岔。正控是同一份 profile 加
#: --substeps 2 —— 显式给的值必须仍然赢（否则这条判据读的就不是这一次运行的 N，而是别的东西）。
SUBSTEPS_PROBE_DEFAULT = 4
SUBSTEPS_PROBE_EXPLICIT = 2
SUBSTEPS_PROBE_FRAMES = 5
SUBSTEPS_PROBE_DIR = os.path.join(TMP, "substeps-probe")
SUBSTEPS_PROBE_PROFILE = os.path.join(SUBSTEPS_PROBE_DIR, "profiles", "sub4.json")


def substeps_probe_profile():
    """把 profiles/stable.json 拷一份、**只**把 substeps.default 改成 4：allowed 与别的字段一个都不动。"""
    os.makedirs(os.path.dirname(SUBSTEPS_PROBE_PROFILE), exist_ok=True)
    with open(os.path.join(ROOT, "profiles", "stable.json"), encoding="utf-8") as handle:
        document = json.load(handle)
    document["substeps"]["default"] = SUBSTEPS_PROBE_DEFAULT
    with open(SUBSTEPS_PROBE_PROFILE, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(document, handle, ensure_ascii=False, indent=2)
    return SUBSTEPS_PROBE_PROFILE


def substeps_probe_cli(name, *argv):
    """跑一次 CLI 入口（这一节自己的一份：模块里已有的 probe_cli 是 physics_probe 专用的形状）。"""
    return subprocess.run([cli_exe(), name, *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=900, cwd=ROOT)


def probe_gui_dump(name, *argv):
    path = os.path.join(SUBSTEPS_PROBE_DIR, name + ".json")
    if os.path.isfile(path):
        os.remove(path)
    proc = run_gui("timeline_dump", "--output", path, "--model", MODEL, "--motion", MOTION,
                   "--scrub", "0,1", *argv)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def entry_substeps(profile, substeps=None, tag="probe"):
    """跑一遍**每一个**入口，把各入口自己写下来的那格 N 读回来：{入口: N}。

    读的都是机读字段（不是我们从日志里猜的）：
      * dump_bones    -> the "N substep(s)"
      * bake          -> <output-dir>/manifest.json 的 physics.substeps
      * export_abc    -> --manifest physics.substeps
      * physics_probe -> --output JSON 的 run.substeps
      * eval_probe    -> --output JSON 的 run.substeps
      * GUI 时间轴    -> timeline_dump JSON 的 substeps
    """
    os.makedirs(SUBSTEPS_PROBE_DIR, exist_ok=True)
    extra = ["--substeps", str(substeps)] if substeps is not None else []
    frames = str(SUBSTEPS_PROBE_FRAMES - 1)
    got, failures = {}, []

    def record(entry, proc, value, where):
        if proc.returncode != 0:
            failures.append("%s（%s) rc=%d:\n%s" % (entry, where, proc.returncode, text_of(proc)[-800:]))
            return
        if value is None:
            failures.append("%s（%s) does not write N into %s" % (entry, where, where))
            return
        got[entry] = value

    proc = substeps_probe_cli("dump_bones", "--model", MODEL, "--motion", MOTION, "--start", "0", "--end", frames,
                     "--profile", profile, "--output", os.path.join(SUBSTEPS_PROBE_DIR, tag + "-dump.jsonl"),
                     *extra)
    match = re.search(r"(\d+) substep\(s\)", text_of(proc))
    record("dump_bones", proc, int(match.group(1)) if match else None, "the 'N substep(s)'")

    bake_dir = os.path.join(SUBSTEPS_PROBE_DIR, tag + "-bake")
    proc = substeps_probe_cli("bake", "--model", MODEL, "--motion", MOTION, "--start", "0", "--end", frames,
                     "--output-dir", bake_dir, "--profile", profile, *extra)
    manifest = os.path.join(bake_dir, "manifest.json")
    record("bake", proc, read_json(manifest)["physics"]["substeps"] if os.path.isfile(manifest) else None,
           "manifest.json 的 physics.substeps")

    abc_manifest = os.path.join(SUBSTEPS_PROBE_DIR, tag + "-abc.manifest.json")
    proc = substeps_probe_cli("export_abc", "--model", MODEL, "--motion", MOTION, "--start", "0", "--end", frames,
                     "--profile", profile, "--output", os.path.join(SUBSTEPS_PROBE_DIR, tag + "-abc.abc"),
                     "--manifest", abc_manifest, *extra)
    record("export_abc", proc, read_json(abc_manifest)["physics"]["substeps"] if os.path.isfile(abc_manifest) else None,
           "--manifest 的 physics.substeps")

    probe_json = os.path.join(SUBSTEPS_PROBE_DIR, tag + "-physics-probe.json")
    proc = substeps_probe_cli("physics_probe", "--synthetic", "chain-clean", "--frames", str(SUBSTEPS_PROBE_FRAMES),
                     "--profile", profile, "--output", probe_json, *extra)
    record("physics_probe", proc, read_json(probe_json)["run"]["substeps"] if os.path.isfile(probe_json) else None,
           "--output 的 run.substeps")

    eval_json = os.path.join(SUBSTEPS_PROBE_DIR, tag + "-eval-probe.json")
    proc = substeps_probe_cli("eval_probe", "--model", MODEL, "--motion", MOTION, "--frames", str(SUBSTEPS_PROBE_FRAMES),
                     "--profile", profile, "--output", eval_json, *extra)
    record("eval_probe", proc, read_json(eval_json)["run"]["substeps"] if os.path.isfile(eval_json) else None,
           "--output 的 run.substeps")

    proc, data = probe_gui_dump(tag + "-timeline", "--profile", profile, *extra)
    record("gui-timeline", proc, data.get("substeps") if data else None, "timeline_dump 的 substeps")

    if failures:
        raise AssertionError("these entry points give no N (so one profile and one discretisation cannot be judged):\n  "
                             + "\n  ".join(failures))
    return got


class OneProfileOneSubstepCountAtEveryEntryTest(unittest.TestCase):
    """判据 ：同一个具名 profile 在所有入口给出同一个 N（不给 --substeps 时 = profile 的默认）。

    症状：dump_bones 把默认写成 1 而 bake/GUI 用 2/4 —— 同一份 profile 走两个入口是两个物理
    离散化，于是「用 dump_bones 当烘焙的真值来对账」这条工作方式今天就是错的。
    """

    @classmethod
    def setUpClass(cls):
        cls.profile = substeps_probe_profile()
        cls.default_runs = entry_substeps(cls.profile, None, "default")
        cls.explicit_runs = entry_substeps(cls.profile, SUBSTEPS_PROBE_EXPLICIT, "explicit")
        print("[T77] 子步默认值探针（profile 默认 %d，allowed [1, 2, 4]）：不给 --substeps %s；"
              "--substeps %d %s"
              % (SUBSTEPS_PROBE_DEFAULT, sorted(cls.default_runs.items()),
                 SUBSTEPS_PROBE_EXPLICIT, sorted(cls.explicit_runs.items())))

    def test_no_entry_has_its_own_substep_default(self):
        wrong = {entry: value for entry, value in self.default_runs.items()
                 if value != SUBSTEPS_PROBE_DEFAULT}
        self.assertEqual(wrong, {},
                         "这些入口没有采纳 profile 自己的默认 N=%d，而是用了自己的常量 %s："
                         "同一份 profile 于是在入口之间是两个离散化（profiles/stable.json 的 notes "
                         "自己写着换了 N 就不要指望逐帧一致）"
                         % (SUBSTEPS_PROBE_DEFAULT, wrong))

    def test_every_entry_agrees_on_the_same_n(self):
        values = sorted(set(self.default_runs.values()))
        self.assertEqual(values, [SUBSTEPS_PROBE_DEFAULT],
                         "the N differs across entry points: %s" % sorted(self.default_runs.items()))

    def test_an_explicit_substeps_still_wins_at_every_entry(self):
        """正控：显式给的值必须仍然赢 —— 否则上面那条判的就不是「这一次运行的 N」。"""
        wrong = {entry: value for entry, value in self.explicit_runs.items()
                 if value != SUBSTEPS_PROBE_EXPLICIT}
        self.assertEqual(wrong, {},
                         "the explicit --substeps %d does not take effect on these entry points (what was read is not this run N): %s"
                         % (SUBSTEPS_PROBE_EXPLICIT, wrong))


if __name__ == "__main__":
    unittest.main(verbosity=2)
