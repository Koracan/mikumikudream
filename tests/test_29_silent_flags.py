#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
#   冷启的数是 worker 里真的数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。
import json
import os
import re
import shutil
import subprocess
import unittest

import tmp_root

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
TMP = tmp_root.tmp_dir("t29-silent-flags")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
PROFILE = os.path.join(ROOT, "profiles", "stable.json")
DROP = os.path.join(FIXTURES, "single-body-drop.pmx")
DROP_MOTION = os.path.join(FIXTURES, "single-body-drop.vmd")
PENDULUM = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
PENDULUM_MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
CHAIN = os.path.join(FIXTURES, "chain-hang.pmx")
CHAIN_MOTION = os.path.join(FIXTURES, "chain-hang.vmd")


def run_mmdm(*argv):
    os.makedirs(TMP, exist_ok=True)
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT)


def text_of(proc):
    return proc.stdout + proc.stderr


def out_path(name):
    os.makedirs(TMP, exist_ok=True)
    return os.path.join(TMP, name)


def read_bytes(path):
    with open(path, "rb") as fh:
        return fh.read()


# ------------------------------------------------------------------ 越权 N：所有入口同一个结论

#: 参数组合 × 入口 -> 期望结论。裁决是 **(a) 统一拒绝**。
#:
#: 症状：bake 原来只发一条 WARN 就往下跑（rc=0），而 dump_bones / physics_probe / eval_probe /
#: export_abc / GUI 时间轴一律拒绝 —— 同一个非法组合在两个入口是两个结论，于是「入口之间可以互相
#: 替代」这个假设还站得住。manifest 记了覆写不等于允许造一个「与任何记录过的东西都不可比」的产品
#: （profiles/stable.json 的 notes 自己写着换了 N 就不要指望逐帧一致），而拒绝是唯一能让人当场知道的形状。
#:
#: 矩阵只摆**有 profile 在场上**的那些格（profile 的允许集合就是那个 N 的判据）：没有 --profile 时
#: 各入口的语义本来就不同（bake 用内置默认 profile 真的推进物理，dump_bones/export_abc/GUI 是空步进器），
#: 那不是同一条不变量。
ILLEGAL_SUBSTEPS = ("3", "1024")     # 在 [1, 1024] 里、不在 stable 的允许集合 [1, 2, 4] 里
ALLOWED_SUBSTEPS = ("2", "4")
NOT_A_COUNT = ("0", "abc")           # 连正整数都不是
REFUSAL_HEAD = ("--substeps %s is not allowed by the profile 'stable' (allowed [1, 2, 4]): the substep count "
                "is the physical discretisation, so a value outside the profile would make the result "
                "incomparable with anything recorded")
#: 那五个 CLI 入口必须逐字同一条判词（GUI 那条是中文，按「点名 flag + profile + 允许集合」判）。
REFUSAL_ENTRIES = ("dump_bones", "bake", "export_abc", "physics_probe", "eval_probe")

try:
    from test_13_gui_shell import gui_environment  # noqa: E402
    GUI_ENV = gui_environment()
    GUI_SKIP = ""
except unittest.SkipTest as exc:   # 显式指空是红（AssertionError），不是 skip —— 那个不许被吞掉
    GUI_ENV = None
    GUI_SKIP = str(exc)


def matrix_physics_probe(substeps):
    out = out_path("matrix-probe-%s.json" % substeps)
    if os.path.exists(out):
        os.remove(out)
    return run_mmdm("physics_probe", "--model", PENDULUM, "--frames", "3",
                    "--profile", "stable", "--substeps", substeps, "--output", out), out


def matrix_eval_probe(substeps):
    out = out_path("matrix-eval-%s.json" % substeps)
    if os.path.exists(out):
        os.remove(out)
    return run_mmdm("eval_probe", "--model", PENDULUM, "--motion", PENDULUM_MOTION, "--frames", "3",
                    "--profile", "stable", "--substeps", substeps, "--output", out), out


def matrix_bake(substeps):
    target = out_path("matrix-bake-%s" % substeps)
    shutil.rmtree(target, ignore_errors=True)
    proc = run_mmdm("bake", "--model", PENDULUM, "--motion", PENDULUM_MOTION, "--output-dir", target,
                    "--start", "0", "--end", "3", "--profile", "stable", "--substeps", substeps)
    return proc, os.path.join(target, "manifest.json")


def matrix_export_abc(substeps):
    manifest = out_path("matrix-abc-%s.manifest.json" % substeps)
    if os.path.exists(manifest):
        os.remove(manifest)
    proc = run_mmdm("export_abc", "--model", PENDULUM, "--motion", PENDULUM_MOTION, "--start", "0", "--end", "3",
                    "--profile", "stable", "--substeps", substeps,
                    "--output", out_path("matrix-abc-%s.abc" % substeps), "--manifest", manifest)
    return proc, manifest


def matrix_gui_timeline(substeps):
    """GUI 时间轴那一格：同一个会话（timeline_dump）走 mmdm_gui.exe。"""
    env = dict(os.environ)
    env["PATH"] = GUI_ENV.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    path = out_path("matrix-gui-%s.json" % substeps)
    if os.path.isfile(path):
        os.remove(path)
    proc = subprocess.run([GUI_ENV.exe, "timeline_dump", "--output", path, "--model", PENDULUM,
                           "--motion", PENDULUM_MOTION, "--scrub", "0,1", "--profile", "stable",
                           "--substeps", substeps],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=ROOT)
    return proc, path


#: 入口 -> (跑一次, 那一次记下来的产物)。产物里那格 N 是**正控**要读的东西：rc=0 而偷偷用别的 N
#: （那正是同一个默认值分岔的另一张脸）不算「接受」。
MATRIX_ENTRIES = {
    "dump_bones": lambda s: (run_mmdm("dump_bones", "--model", PENDULUM, "--motion", PENDULUM_MOTION,
                                      "--start", "0", "--end", "3", "--profile", "stable", "--substeps", s,
                                      "--output", out_path("matrix-dump-%s.jsonl" % s)),
                             out_path("matrix-dump-%s.jsonl" % s)),
    "bake": matrix_bake,
    "export_abc": matrix_export_abc,
    "physics_probe": matrix_physics_probe,
    "eval_probe": matrix_eval_probe,
}
if GUI_ENV is not None:
    MATRIX_ENTRIES["gui-timeline"] = matrix_gui_timeline


def recorded_substeps(entry, substeps, proc, artifact):
    """读回「这一次运行真的用了几个子步」：各入口自己写下来的那一格（没有就返回 None）。"""
    text = text_of(proc)
    if entry == "dump_bones":
        match = re.search(r"(\d+) substep\(s\)", text)
        return int(match.group(1)) if match else None
    if entry == "gui-timeline":
        if not os.path.isfile(artifact):
            return None
        with open(artifact, encoding="utf-8") as handle:
            return json.load(handle).get("substeps")
    if entry in ("bake", "export_abc"):
        if not os.path.isfile(artifact):
            return None
        with open(artifact, encoding="utf-8") as handle:
            return json.load(handle)["physics"]["substeps"]
    if os.path.isfile(artifact):
        with open(artifact, encoding="utf-8") as handle:
            return json.load(handle)["run"]["substeps"]
    return None


class IllegalSubstepsIsRefusedAtEveryEntryTest(unittest.TestCase):
    """矩阵判据 ：参数组合 × 入口 -> 期望结论（越权 N 在所有入口同一个结论）。

    矩阵的每一格都记 (rc, 判词, 产物里那一格 N)：
      * allowed（2 / 4）      -> 接受（rc=0），而且产物里记的就是那个 N（正控：拒绝不是无差别的）；
      * illegal（3 / 1024）   -> 拒绝（rc≠0），而且点名 --substeps、profile 'stable' 与允许集合 [1, 2, 4]；
      * 连正整数都不是（0 / abc）-> 拒绝（rc≠0）。
    """

    @classmethod
    def setUpClass(cls):
        cls.table = {}
        for substeps in ALLOWED_SUBSTEPS + ILLEGAL_SUBSTEPS + NOT_A_COUNT:
            row = {}
            for entry, run in sorted(MATRIX_ENTRIES.items()):
                proc, artifact = run(substeps)
                row[entry] = (proc, text_of(proc), recorded_substeps(entry, substeps, proc, artifact))
            cls.table[substeps] = row
        if GUI_ENV is None:
            print("[SKIP] the gui-timeline cell of the matrix was not judged (Qt / mmdm_gui.exe is missing): %s"
                  % GUI_SKIP.splitlines()[0])
        judged = sorted(cls.table["2"])
        print("[T29] over-privileged N matrix: entries %s; allowed %s -> accepted; illegal %s -> refused; not a number %s -> refused"
              % (judged, list(ALLOWED_SUBSTEPS), list(ILLEGAL_SUBSTEPS), list(NOT_A_COUNT)))
        for substeps in ILLEGAL_SUBSTEPS + NOT_A_COUNT:
            print("[T29]   --substeps %-4s -> %s" % (substeps, {e: cls.table[substeps][e][0].returncode
                                                                for e in judged}))

    def test_the_matrix_judged_every_entry_it_can(self):
        for entry in REFUSAL_ENTRIES:
            self.assertIn(entry, self.table["2"],
                          "the matrix is missing the CLI entry %s (then this criterion is speaking on its behalf): %s"
                          % (entry, sorted(self.table["2"])))

    def test_an_allowed_substeps_is_accepted_everywhere_and_really_used(self):
        for substeps in ALLOWED_SUBSTEPS:
            for entry, (proc, text, recorded) in sorted(self.table[substeps].items()):
                with self.subTest(substeps=substeps, entry=entry):
                    self.assertEqual(proc.returncode, 0, "%s --substeps %s has to be accepted:\n%s"
                                     % (entry, substeps, text))
                    self.assertEqual(recorded, int(substeps),
                                     "%s took --substeps %s but the product records %r (that means it was silently ignored)"
                                     % (entry, substeps, recorded))

    def test_an_illegal_substeps_is_refused_at_every_entry(self):
        for substeps in ILLEGAL_SUBSTEPS:
            for entry, (proc, text, _recorded) in sorted(self.table[substeps].items()):
                with self.subTest(substeps=substeps, entry=entry):
                    self.assertNotEqual(proc.returncode, 0,
                                        "%s took the over-privileged --substeps %s (rc=0) -- the same illegal combination gets "
                                        "two conclusions at different entries:\n%s" % (entry, substeps, text))
                    self.assertIn("--substeps", text, "the refusal of %s does not name the flag:\n%s" % (entry, text))
                    self.assertIn("'stable'", text, "the refusal of %s does not name the profile:\n%s" % (entry, text))
                    self.assertIn("[1, 2, 4]", text, "the refusal of %s does not name the allowed set:\n%s" % (entry, text))

    def test_the_cli_entries_refuse_with_the_same_sentence(self):
        """「同一个结论」不只是「都非零」：这五个入口必须逐字同一条判词（换一个入口就要重读一遍才算数）。"""
        for substeps in ILLEGAL_SUBSTEPS:
            for entry in REFUSAL_ENTRIES:
                proc, text, _recorded = self.table[substeps][entry]
                with self.subTest(substeps=substeps, entry=entry):
                    self.assertNotEqual(proc.returncode, 0, text)
                    self.assertIn(REFUSAL_HEAD % substeps, text,
                                  "the refusal of %s is not the same sentence as the one at another entry:\n%s" % (entry, text))

    def test_a_value_that_is_not_a_count_is_refused_everywhere(self):
        for substeps in NOT_A_COUNT:
            for entry, (proc, text, _recorded) in sorted(self.table[substeps].items()):
                with self.subTest(substeps=substeps, entry=entry):
                    self.assertNotEqual(proc.returncode, 0, "%s took --substeps %r:\n%s"
                                        % (entry, substeps, text))
                    self.assertIn("--substeps", text, text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
