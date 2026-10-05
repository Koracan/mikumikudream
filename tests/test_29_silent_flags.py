#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
#   冷启的数是 worker 里真的数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。
import json
import os
import re
import shutil
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
TMP = os.path.join(ROOT, "build", "test-tmp", "t29-silent-flags")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
PROFILE = os.path.join(ROOT, "profiles", "stable.json")
DROP = os.path.join(FIXTURES, "single-body-drop.pmx")
DROP_MOTION = os.path.join(FIXTURES, "single-body-drop.vmd")
PENDULUM = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
PENDULUM_MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
CHAIN = os.path.join(FIXTURES, "chain-hang.pmx")
CHAIN_MOTION = os.path.join(FIXTURES, "chain-hang.vmd")


def run_mmdm(*argv, timeout=600):
    os.makedirs(TMP, exist_ok=True)
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=ROOT)


def text_of(proc):
    return proc.stdout + proc.stderr


def out_path(name):
    os.makedirs(TMP, exist_ok=True)
    return os.path.join(TMP, name)


def read_bytes(path):
    with open(path, "rb") as fh:
        return fh.read()


class BakeDestinationConflictTest(unittest.TestCase):
    def test_both_destinations_are_refused_and_both_flags_are_named(self):
        one = out_path("dst-a")
        two = out_path("dst-b")
        for path in (one, two):
            shutil.rmtree(path, ignore_errors=True)
        proc = run_mmdm("bake", "--model", DROP, "--output", one, "--output-dir", two,
                        "--profile", PROFILE, "--end", "5")
        text = text_of(proc)
        self.assertEqual(proc.returncode, 2, text)
        self.assertIn("--output and --output-dir", text, "the error message must name both destinations")
        self.assertIn("no effect", text)
        self.assertNotIn("[OK]", proc.stdout, "it must not report an error and leave a green line at the same time")
        self.assertFalse(os.path.exists(one), "the --output directory was created")
        self.assertFalse(os.path.exists(two), "the --output-dir directory was created")

    def test_each_destination_alone_still_works(self):
        for flag, name in (("--output-dir", "dst-dir-only"), ("--output", "dst-out-only")):
            target = out_path(name)
            shutil.rmtree(target, ignore_errors=True)
            proc = run_mmdm("bake", "--model", DROP, flag, target, "--profile", PROFILE, "--end", "5")
            self.assertEqual(proc.returncode, 0, text_of(proc))
            self.assertIn("[OK] bake", proc.stdout)
            self.assertTrue(os.path.isfile(os.path.join(target, "manifest.json")), flag)
            self.assertTrue(os.path.isfile(os.path.join(target, "single-body-drop_baked.vmd")), flag)


class BakeSubstepsWithPhysicsOffTest(unittest.TestCase):
    def test_substeps_with_physics_off_is_refused(self):
        target = out_path("phys-off")
        shutil.rmtree(target, ignore_errors=True)
        proc = run_mmdm("bake", "--model", DROP, "--output-dir", target, "--profile", PROFILE,
                        "--substeps", "4", "--physics", "off", "--end", "5")
        text = text_of(proc)
        self.assertEqual(proc.returncode, 2, text)
        self.assertIn("--substeps", text)
        self.assertIn("--physics", text)
        self.assertIn("no effect", text)
        self.assertFalse(os.path.exists(target), "a run refused at the entry point must not leave a product directory behind")

    def test_physics_off_alone_still_works(self):
        target = out_path("phys-off-alone")
        shutil.rmtree(target, ignore_errors=True)
        proc = run_mmdm("bake", "--model", PENDULUM, "--motion", PENDULUM_MOTION, "--output-dir", target,
                        "--profile", PROFILE, "--physics", "off", "--end", "10")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertIn("physics off", proc.stdout)

    def test_substeps_really_change_the_result_when_physics_is_on(self):
        ground_truth = {}
        for substeps in ("2", "4"):
            target = out_path("on-%s" % substeps)
            shutil.rmtree(target, ignore_errors=True)
            gt = os.path.join(target, "gt.jsonl")
            proc = run_mmdm("bake", "--model", PENDULUM, "--motion", PENDULUM_MOTION, "--output-dir", target,
                            "--profile", PROFILE, "--substeps", substeps, "--end", "10",
                            "--ground-truth", gt)
            self.assertEqual(proc.returncode, 0, text_of(proc))
            self.assertIn("physics on", proc.stdout)
            ground_truth[substeps] = read_bytes(gt)
        self.assertNotEqual(ground_truth["2"], ground_truth["4"],
                            "the per-frame world matrices of --substeps 2 and 4 must differ (otherwise they were silently ignored)")
        manifests = []
        for substeps in ("2", "4"):
            with open(os.path.join(out_path("on-%s" % substeps), "manifest.json"), encoding="utf-8") as fh:
                manifests.append(json.load(fh)["physics"]["substeps"])
        self.assertEqual(manifests, [2, 4])


class BakeGravityWithPhysicsOffTest(unittest.TestCase):
    """T07：--gravity 与 --physics off 同时给 ⇒ 拒绝（重力改不了没有世界的那一跑的任何一帧）。

    与 --substeps / --preroll 同一个形状：没有 stepper 时它只会进记账，改不了结果 —— 那种"给了却什么
    都没发生"的 flag 一律点名拒绝，不许静默收下。
    """

    def test_gravity_with_physics_off_is_refused(self):
        target = out_path("gravity-phys-off")
        shutil.rmtree(target, ignore_errors=True)
        proc = run_mmdm("bake", "--model", DROP, "--output-dir", target, "--profile", PROFILE,
                        "--gravity", "0,-50,0", "--physics", "off", "--end", "5")
        text = text_of(proc)
        self.assertEqual(proc.returncode, 2, text)
        self.assertIn("--gravity", text)
        self.assertIn("--physics", text)
        self.assertIn("no effect", text)
        self.assertFalse(os.path.exists(target), "a run refused at the entry point must not leave a product directory behind")

    def test_a_non_finite_gravity_is_refused_before_any_physics(self):
        """profile 是 JSON（写不出 nan/inf），命令行这一条通道能 —— 非有限的重力会一路变成 NaN 姿态。"""
        target = out_path("gravity-nan")
        shutil.rmtree(target, ignore_errors=True)
        proc = run_mmdm("bake", "--model", DROP, "--output-dir", target, "--profile", PROFILE,
                        "--gravity", "nan,0,0", "--end", "5")
        text = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, text)
        self.assertIn("--gravity", text)
        self.assertIn("finite", text)
        self.assertFalse(os.path.exists(target), "a run refused at the entry point must not leave a product directory behind")

    def test_gravity_with_physics_on_really_changes_the_result(self):
        ground_truth = {}
        for gravity in ("0,-98,0", "0,-50,0"):
            target = out_path("gravity-on-%s" % gravity.replace(",", "_").replace("-", "m"))
            shutil.rmtree(target, ignore_errors=True)
            gt = os.path.join(target, "gt.jsonl")
            proc = run_mmdm("bake", "--model", PENDULUM, "--motion", PENDULUM_MOTION, "--output-dir", target,
                            "--profile", PROFILE, "--gravity", gravity, "--end", "10", "--ground-truth", gt)
            self.assertEqual(proc.returncode, 0, text_of(proc))
            ground_truth[gravity] = read_bytes(gt)
        self.assertNotEqual(ground_truth["0,-98,0"], ground_truth["0,-50,0"],
                            "the per-frame world matrices of the two --gravity values must differ (otherwise they were silently ignored)")


class DumpBonesSubstepsWithoutProfileTest(unittest.TestCase):
    def test_substeps_without_profile_is_refused(self):
        target = out_path("db-noprofile.jsonl")
        if os.path.exists(target):
            os.remove(target)
        proc = run_mmdm("dump_bones", "--model", CHAIN, "--motion", CHAIN_MOTION, "--start", "0", "--end", "20",
                        "--output", target, "--substeps", "4")
        text = text_of(proc)
        self.assertEqual(proc.returncode, 2, text)
        self.assertIn("--substeps", text)
        self.assertIn("--profile", text, "the error message must say what it needs in order to take effect")
        self.assertIn("no effect", text)
        self.assertFalse(os.path.exists(target), "a run refused at the entry point must not produce half a file")

    def test_with_a_profile_substeps_really_change_the_dump(self):
        dumps = {}
        for substeps in ("2", "4"):
            target = out_path("db-sub%s.jsonl" % substeps)
            if os.path.exists(target):
                os.remove(target)
            proc = run_mmdm("dump_bones", "--model", CHAIN, "--motion", CHAIN_MOTION, "--start", "0", "--end", "20",
                            "--output", target, "--profile", "stable", "--substeps", substeps)
            self.assertEqual(proc.returncode, 0, text_of(proc))
            self.assertIn("physics: profile 'stable'", proc.stdout)
            dumps[substeps] = read_bytes(target)
        self.assertNotEqual(dumps["2"], dumps["4"])


class PhysicsSelftestProfileTest(unittest.TestCase):
    def test_known_profile_value_now_warns_and_names_the_flag(self):
        proc = run_mmdm("physics_selftest", "--profile", "stable")
        text = text_of(proc)
        self.assertEqual(proc.returncode, 0, text)
        self.assertIn("[WARN]", text)
        self.assertIn("--profile 'stable'", text)
        self.assertIn("NO effect", text)

    def test_unknown_profile_keeps_the_old_wording_and_still_exits_zero(self):
        proc = run_mmdm("physics_selftest", "--profile", "does-not-exist-yet")
        text = text_of(proc)
        self.assertEqual(proc.returncode, 0, text)
        self.assertIn("--profile 'does-not-exist-yet'", text)
        self.assertIn("unknown profile 'does-not-exist-yet'", text)
        self.assertIn("falling back to the builtin default", text)

    def test_builtin_alias_still_exits_zero(self):
        proc = run_mmdm("physics_selftest", "--profile", "builtin")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertIn("--profile 'builtin'", proc.stdout)

    def test_without_profile_the_selftest_is_unchanged_and_has_no_warning(self):
        proc = run_mmdm("physics_selftest")
        text = text_of(proc)
        self.assertEqual(proc.returncode, 0, text)
        self.assertNotIn("[WARN]", text)
        self.assertNotIn("[FAIL]", text)
        self.assertGreaterEqual(text.count("[OK]"), 5)
        self.assertIn("N=2", text)
        self.assertIn("steps=180", text)


class PhysicsProbeFlagScopeTest(unittest.TestCase):
    def probe(self, *argv):
        return run_mmdm("physics_probe", *argv, "--output", out_path("probe.json"))

    def test_synthetic_with_model_is_refused(self):
        proc = self.probe("--synthetic", "three-modes", "--model", CHAIN, "--frames", "3")
        text = text_of(proc)
        self.assertEqual(proc.returncode, 2, text)
        self.assertIn("--model", text)
        self.assertIn("--synthetic", text)
        self.assertIn("no effect", text)

    def test_synthetic_with_the_second_model_and_offset_is_refused(self):
        for extra in (("--model2", CHAIN), ("--model2_offset", "1,0,0")):
            with self.subTest(extra=extra):
                proc = self.probe("--synthetic", "three-modes", *extra, "--frames", "3")
                text = text_of(proc)
                self.assertEqual(proc.returncode, 2, text)
                self.assertIn(extra[0], text)
                self.assertIn("--synthetic", text)

    def test_instances_without_synthetic_is_refused(self):
        proc = self.probe("--model", CHAIN, "--instances", "1", "--frames", "3")
        text = text_of(proc)
        self.assertEqual(proc.returncode, 2, text)
        self.assertIn("--instances", text)
        self.assertIn("--synthetic", text, "the error message must say what it needs in order to take effect")
        self.assertIn("no effect", text)

    def test_synthetic_scenes_still_work_with_and_without_instances(self):
        two = self.probe("--synthetic", "collision-demo", "--frames", "3")
        self.assertEqual(two.returncode, 0, text_of(two))
        with open(out_path("probe.json"), encoding="utf-8") as fh:
            self.assertEqual(len(json.load(fh)["instances"]), 2)
        one = self.probe("--synthetic", "collision-demo", "--frames", "3", "--instances", "1")
        self.assertEqual(one.returncode, 0, text_of(one))
        with open(out_path("probe.json"), encoding="utf-8") as fh:
            self.assertEqual(len(json.load(fh)["instances"]), 1)

    def test_instance_transform_is_honored_on_synthetic_scenes_too(self):
        proc = self.probe("--synthetic", "collision-demo", "--instance_transform", "0:t=5,0,0", "--frames", "3")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        with open(out_path("probe.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(data["instances"][0]["transform"]["translation"], [5.0, 0.0, 0.0],
                         data["instances"])
        first = [b for b in data["rigid_bodies"] if b["model"] == 0][0]
        self.assertAlmostEqual(first["initial_position"][0], 5.0, places=5, msg=first)

    def test_pmx_path_still_works_with_and_without_model2(self):
        single = self.probe("--model", CHAIN, "--frames", "3")
        self.assertEqual(single.returncode, 0, text_of(single))
        pair = self.probe("--model", CHAIN, "--model2", CHAIN, "--model2_offset", "1,0,0", "--frames", "3")
        self.assertEqual(pair.returncode, 0, text_of(pair))
        with open(out_path("probe.json"), encoding="utf-8") as fh:
            self.assertEqual(len(json.load(fh)["instances"]), 2)


class ExportAbcSubstepsKeptTest(unittest.TestCase):
    def test_no_profile_substeps_is_a_named_warning_recording_the_value(self):
        abc = out_path("chain.abc")
        manifest = out_path("chain.manifest.json")
        for path in (abc, manifest):
            if os.path.exists(path):
                os.remove(path)
        proc = run_mmdm("export_abc", "--model", CHAIN, "--motion", CHAIN_MOTION, "--start", "0", "--end", "5",
                        "--substeps", "2", "--output", abc, "--manifest", manifest)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertIn("[WARN]", proc.stdout)
        self.assertIn("--substeps 2 is recorded but has NO effect", proc.stdout)
        self.assertIn("--profile", proc.stdout, "the WARN must name --profile as what is missing")
        with open(manifest, encoding="utf-8") as fh:
            physics = json.load(fh)["physics"]
        self.assertEqual(physics["profile_name"], "none")
        self.assertEqual(physics["substeps"], 2)

    def test_with_a_profile_substeps_is_honored_and_not_warned_about(self):
        abc = out_path("chain-phys.abc")
        manifest = out_path("chain-phys.manifest.json")
        proc = run_mmdm("export_abc", "--model", CHAIN, "--motion", CHAIN_MOTION, "--start", "0", "--end", "5",
                        "--profile", PROFILE, "--substeps", "2", "--output", abc, "--manifest", manifest)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertNotIn("has NO effect", proc.stdout)
        with open(manifest, encoding="utf-8") as fh:
            physics = json.load(fh)["physics"]
        self.assertEqual(physics["substeps"], 2)
        self.assertNotEqual(physics["profile_name"], "none")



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
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=600, env=env, cwd=ROOT)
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
    """★ 矩阵判据 ★：参数组合 × 入口 -> 期望结论（越权 N 在所有入口同一个结论）。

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
