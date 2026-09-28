# -*- coding: utf-8 -*-
"""票 05：命名物理 profile（profiles/stable.json）+ 定步长推进（--substeps）的验收测试。

两条要求分别对应两组断言：

1. profile 的**每个字段都显式给出**，并且覆盖后**真的生效**（不是只读进结构体）：
   每个字段一条行为断言——重力改了落体轨迹、erp 改了穿地深度、solver.iterations 改了悬挂链、
   additional_damping 改了静止残余速度、sleeping 改了休眠时刻、--substeps 改了步数并改了结果。
   反向自证写在每条测试里：如果字段被忽略，两条对照会逐位相同，断言立刻失败。
2. 解析顺序与错误处理：值本身是存在的路径 -> $MMDM_PROFILES_DIR/<name>.json -> 可执行文件
   ../profiles/<name>.json -> 内置默认（必须 [WARN]，且要说清"不是具名 profile"）。
   缺字段是**错误**（不许悄悄吃引擎默认值），未知字段是 [WARN]，带路径分隔符但不存在是**错误**。
"""

import json
import math
import os
import subprocess
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(REPO_ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(REPO_ROOT, "assets", "fixtures")
PROFILE = os.path.join(REPO_ROOT, "profiles", "stable.json")
TMP = os.path.join(os.path.dirname(os.path.abspath(MMDM)), "test-tmp")
VARIANT_DIR = os.path.join(TMP, "prof")

GRAVITY = 98.0
FRAME_RATE = 30.0


def steps_after_the_start_frame(frames, substeps):
    """ADR-0009（票 03）：**起始帧内不推进物理** ⇒ 跑过的子步 = (frames - 1) * N。

    起始帧上跳过的那个 N 由 physics_probe 的 run.start_frame_substeps_skipped 如实报出来；
    「跑过的 + 跳过的」才等于 frames * N（profile 的 N 与 dt 并没有被改）。这一条是本票的
    行为变更，所以下面每一处步数断言都改成这个口径，而不是把阈值放松。
    """
    return (frames - 1) * substeps


def run_mmdm(*args, env=None):
    full = dict(os.environ)
    if env:
        full.update(env)
    return subprocess.run([MMDM, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=TMP,
                          encoding="utf-8", errors="replace", env=full)


def write_variant(name, mutate):
    """把 stable.json 复制一份、按 mutate 改几个字段，返回文件路径。"""
    os.makedirs(VARIANT_DIR, exist_ok=True)
    with open(PROFILE, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    mutate(data)
    path = os.path.join(VARIANT_DIR, name + ".json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
    return path


class ProfileCase(unittest.TestCase):
    maxDiff = None

    def probe(self, name, *args, env=None, expect_ok=True):
        os.makedirs(TMP, exist_ok=True)
        out = os.path.join(TMP, name + ".json")
        p = run_mmdm("physics_probe", *args, "--output", out, env=env)
        text = (p.stdout or "") + (p.stderr or "")
        if expect_ok:
            self.assertEqual(p.returncode, 0, text)
            self.assertNotIn("[FAIL]", text)
            with open(out, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            data["_stdout"] = text
            return data
        self.assertNotEqual(p.returncode, 0, text)
        return text

    def position(self, frame, index):
        return frame["bodies"][index][0:3]

    def speed(self, frame, index):
        v = frame["bodies"][index][7:10]
        return math.sqrt(sum(x * x for x in v))


class ProfileFileTest(ProfileCase):
    """profiles/stable.json 自身：字段齐全、有 name/version（plan §6.1 的 manifest 要记它们）。"""

    @classmethod
    def setUpClass(cls):
        with open(PROFILE, "r", encoding="utf-8") as fh:
            cls.raw = json.load(fh)

    def test_schema_has_every_field_explicitly(self):
        raw = self.raw
        self.assertEqual(raw["schema"], "mmdm.physics.profile/1")
        self.assertEqual(raw["name"], "stable")
        self.assertTrue(raw["version"])
        self.assertEqual(sorted(raw.keys()),
                         sorted(["schema", "name", "version", "notes", "frame_rate", "substeps", "gravity",
                                 "solver", "erp", "erp2", "sleeping", "additional_damping", "joints"]))
        self.assertEqual(sorted(raw["substeps"].keys()), ["allowed", "default"])
        self.assertEqual(sorted(raw["solver"].keys()),
                         ["iterations", "split_impulse", "split_impulse_penetration_threshold"])
        self.assertEqual(sorted(raw["sleeping"].keys()),
                         ["angular_threshold_deg", "disable_deactivation", "linear_threshold"])
        self.assertEqual(sorted(raw["additional_damping"].keys()),
                         ["angular_threshold_sqr", "enabled", "factor", "linear_threshold_sqr"])
        self.assertEqual(sorted(raw["joints"].keys()), ["disable_collisions_between_linked_bodies"])

    def test_values_are_the_documented_ones(self):
        raw = self.raw
        self.assertEqual(raw["frame_rate"], 30)
        self.assertEqual(raw["substeps"]["default"], 2)
        self.assertEqual(raw["substeps"]["allowed"], [1, 2, 4])
        self.assertEqual(raw["gravity"], [0, -98, 0])
        self.assertEqual(raw["solver"]["iterations"], 10)
        self.assertFalse(raw["solver"]["split_impulse"])
        self.assertEqual(raw["erp"], 0.2)
        self.assertEqual(raw["erp2"], 0.1)
        self.assertTrue(raw["sleeping"]["disable_deactivation"])
        self.assertTrue(raw["additional_damping"]["enabled"])
        self.assertTrue(raw["joints"]["disable_collisions_between_linked_bodies"])

    def test_notes_explain_the_non_composability_of_additional_damping(self):
        notes = self.raw["notes"]
        # 换 --substeps 之后逐帧结果会变：原因写在 notes 里（低速死区是每步乘一次，不是 pow(factor, dt)）。
        self.assertIn("不可复合", notes)
        self.assertIn("applyDamping", notes)
        self.assertIn("pow(1-d,dt1)", notes)
        self.assertIn("substeps", notes)


class ProfileResolutionTest(ProfileCase):
    """解析顺序与回退：每一步都要能说清"值是从哪来的"。"""

    def test_exe_relative_profiles_dir_is_the_default_source(self):
        data = self.probe("res-default", "--synthetic", "three-modes", "--frames", "5")
        self.assertEqual(data["profile"]["origin"], "exe-relative-profiles")
        self.assertTrue(data["profile"]["named_file"])
        self.assertEqual(data["profile"]["name"], "stable")
        self.assertNotIn("built-in default", data["_stdout"])

    def test_explicit_path_wins(self):
        data = self.probe("res-path", "--synthetic", "three-modes", "--frames", "5", "--profile", PROFILE)
        self.assertEqual(data["profile"]["origin"], "file-path")
        self.assertTrue(data["profile"]["named_file"])

    def test_env_profiles_dir_is_checked_before_the_executable_directory(self):
        def mutate(p):
            p["name"] = "testenv"
            p["substeps"]["default"] = 4
        variant = write_variant("env-default", mutate)
        os.makedirs(os.path.join(VARIANT_DIR, "dir"), exist_ok=True)
        target = os.path.join(VARIANT_DIR, "dir", "testenv.json")
        with open(variant, "r", encoding="utf-8") as src, open(target, "w", encoding="utf-8") as dst:
            dst.write(src.read())
        data = self.probe("res-env", "--synthetic", "three-modes", "--frames", "5", "--profile", "testenv",
                          env={"MMDM_PROFILES_DIR": os.path.join(VARIANT_DIR, "dir")})
        self.assertEqual(data["profile"]["origin"], "MMDM_PROFILES_DIR")
        self.assertEqual(data["profile"]["name"], "testenv")
        # 文件里的 substeps.default = 4 必须真的生效（N=4 与 dt 都是它的）。
        self.assertEqual(data["run"]["substeps"], 4)
        self.assertEqual(data["run"]["dt_text"], "1/(30*4)")
        # 步数按 ADR-0009 算：起始帧不推进（跳过 4 个），剩下 4 帧 × 4。
        self.assertEqual(data["run"]["steps"], steps_after_the_start_frame(5, 4))
        self.assertEqual(data["run"]["start_frame_substeps_skipped"], 4, data["run"])

    def test_env_profiles_dir_without_the_file_warns_then_falls_back(self):
        data = self.probe("res-env-missing", "--synthetic", "three-modes", "--frames", "5", "--profile", "testenv",
                          env={"MMDM_PROFILES_DIR": os.path.join(VARIANT_DIR, "no-such-dir")})
        self.assertIn("MMDM_PROFILES_DIR is set to", data["_stdout"])
        self.assertIn("does not exist", data["_stdout"])
        self.assertEqual(data["profile"]["origin"], "builtin-default")
        self.assertFalse(data["profile"]["named_file"])

    def test_unknown_name_warns_and_uses_the_builtin_default(self):
        data = self.probe("res-unknown", "--synthetic", "three-modes", "--frames", "5", "--profile",
                          "does-not-exist-yet")
        text = data["_stdout"]
        self.assertIn("[WARN]", text)
        self.assertIn("unknown physics profile 'does-not-exist-yet'", text)
        self.assertIn("using the built-in default, NOT a named profile", text)
        self.assertEqual(data["profile"]["origin"], "builtin-default")
        self.assertFalse(data["profile"]["named_file"])
        # 回退之后照样跑：N=2 按内置默认；步数按 ADR-0009 算（起始帧不推进）。
        self.assertEqual(data["run"]["substeps"], 2)
        self.assertEqual(data["run"]["steps"], steps_after_the_start_frame(5, 2))

    def test_missing_path_is_an_error_and_never_a_silent_fallback(self):
        text = self.probe("res-badpath", "--synthetic", "three-modes", "--frames", "5", "--profile",
                          "some/where/missing.json", expect_ok=False)
        self.assertIn("[FAIL]", text)
        self.assertIn("physics profile path does not exist", text)
        self.assertIn("must not silently fall back", text)


class ProfileStrictnessTest(ProfileCase):
    """缺字段 = 错误；未知字段 = [WARN]；越界 = 错误。"""

    def test_missing_field_is_an_error(self):
        path = write_variant("missing-field", lambda p: p.pop("erp"))
        text = self.probe("strict-missing", "--synthetic", "three-modes", "--frames", "5", "--profile", path,
                          expect_ok=False)
        self.assertIn("profile.erp is missing", text)
        self.assertIn("does not fall back to Bullet's engine defaults", text)

    def test_unknown_field_warns_but_still_runs(self):
        def mutate(p):
            p["not_a_field"] = 7
            p["solver"]["bogus"] = 1
        path = write_variant("extra-key", mutate)
        data = self.probe("strict-extra", "--synthetic", "three-modes", "--frames", "5", "--profile", path)
        self.assertIn("profile.not_a_field is not a known profile field and is ignored (typo?)", data["_stdout"])
        self.assertIn("profile.solver.bogus is not a known profile field and is ignored (typo?)", data["_stdout"])
        # 未知字段只警告，不改步数口径：起始帧照样不推进（ADR-0009）。
        self.assertEqual(data["run"]["steps"], steps_after_the_start_frame(5, 2))

    def test_bad_schema_is_an_error(self):
        path = write_variant("bad-schema", lambda p: p.update({"schema": "nope/2"}))
        text = self.probe("strict-schema", "--synthetic", "three-modes", "--frames", "5", "--profile", path,
                          expect_ok=False)
        self.assertIn('schema must be "mmdm.physics.profile/1"', text)

    def test_out_of_range_value_is_an_error(self):
        path = write_variant("out-of-range", lambda p: p.update({"erp": 5.0}))
        text = self.probe("strict-range", "--synthetic", "three-modes", "--frames", "5", "--profile", path,
                          expect_ok=False)
        self.assertIn("erp must be in (0, 1]", text)


class SubstepsTest(ProfileCase):
    """--substeps：dt = 1/(30*N)、步数按 ADR-0009 的口径（起始帧不推进），并且**真的**用在物理上。"""

    def test_allowed_counts_change_the_step_count_and_dt(self):
        for n in (1, 2, 4):
            with self.subTest(substeps=n):
                data = self.probe("substeps-%d" % n, "--synthetic", "three-modes", "--frames", "30",
                                  "--substeps", str(n))
                self.assertEqual(data["run"]["substeps"], n)
                # ADR-0009（票 03）：起始帧内不推进物理 ⇒ 跑过的 = 29 * n、跳过的 = n（合计仍是 30 * n）。
                self.assertEqual(data["run"]["steps"], steps_after_the_start_frame(30, n))
                self.assertEqual(data["run"]["start_frame_substeps_skipped"], n, data["run"])
                self.assertAlmostEqual(data["run"]["step_seconds"], 1.0 / (30.0 * n), places=9)
                self.assertEqual(data["run"]["dt_text"], "1/(30*%d)" % n)
                self.assertIn("steps_expected=%d" % (30 * n), data["_stdout"])

    def test_not_allowed_count_is_refused_with_a_reason(self):
        text = self.probe("substeps-3", "--synthetic", "three-modes", "--frames", "30", "--substeps", "3",
                          expect_ok=False)
        self.assertIn("[FAIL]", text)
        self.assertIn("--substeps 3 is not allowed by the profile 'stable' (allowed [1, 2, 4])", text)

    def test_substeps_really_change_the_result(self):
        # 票 02 返工 ④ 修好 chain-hang 之后下垂小了一个量级，所以不再用「下垂 > 0.1」这种数量级阈值，
        # 换成三件事：① 三次运行的结果两两不同（逐位/相对差）；② 子步越细越硬（下垂单调变浅，方向是物理）；
        # ③ 效果相对下垂量本身显著（相对差 > 0.5）。
        # 反向自证：如果 --substeps 只是改计数器，三次运行会逐位相同 —— ①②都会红。
        droop = {}
        for n in (1, 2, 4):
            data = self.probe("substeps-chain-%d" % n, "--model", os.path.join(FIXTURES, "chain-hang.pmx"),
                              "--frames", "120", "--substeps", str(n))
            last = data["frames"][-1]
            links = data["rigid_bodies"][1:]
            # 三种 N 下链条都仍然挂着（下垂 < 0.8；自由落体 4 秒会掉 784）。
            for body in links:
                value = body["initial_position"][1] - self.position(last, body["index"])[1]
                self.assertLess(value, 0.8, "N=%d %s fell instead of hanging: %r" % (n, body["name"], value))
            droop[n] = links[-1]["initial_position"][1] - self.position(last, links[-1]["index"])[1]
        self.assertGreater(abs(droop[1] - droop[2]), 1e-6, droop)
        self.assertGreater(abs(droop[2] - droop[4]), 1e-6, droop)
        # 实测下垂量：N=1 0.5614、N=2 0.2534、N=4 0.0021（120 帧）—— 子步越细，弹簧越"硬"。
        self.assertGreater(droop[1], droop[2], droop)
        self.assertGreater(droop[2], droop[4], droop)
        self.assertGreater((droop[1] - droop[4]) / droop[1], 0.5, droop)


class ProfileFieldEffectTest(ProfileCase):
    """每个字段一条行为断言：改了 profile 之后物理结果必须跟着变。"""

    DROP = "--model"

    def drop(self, name, frames, profile=None):
        args = ["--model", os.path.join(FIXTURES, "single-body-drop.pmx"), "--frames", str(frames)]
        if profile:
            args += ["--profile", profile]
        return self.probe(name, *args)

    def test_gravity_reaches_the_world(self):
        low = write_variant("gravity-low", lambda p: p.update({"gravity": [0, -9.8, 0]}))
        fast = self.drop("gravity-98", 30)
        slow = self.drop("gravity-9_8", 30, low)
        index = 1
        y_fast = self.position(fast["frames"][9], index)[1]
        y_slow = self.position(slow["frames"][9], index)[1]
        # 10 帧 = 1/3 秒：98 单位/s^2 已经快落地了（实测 0.1877），9.8 还差得远（实测 0.4297）。
        self.assertLess(y_fast, 0.21, y_fast)
        self.assertGreater(y_slow, 0.40, y_slow)
        # JSON 里是 float32 往返，所以要按数值比。
        self.assertAlmostEqual(slow["profile"]["gravity"][1], -9.8, places=5)
        # 数值上就是 MMD 的 98 单位/s^2：自由落体 2 秒后速度 ≈ 196（实测 192.06）。
        free = self.probe("gravity-freefall", "--synthetic", "collision-demo", "--frames", "60",
                          "--instances", "1")
        t = (free["frames"][-1]["frame"] - free["frames"][0]["frame"]) / FRAME_RATE
        measured = self.speed(free["frames"][-1], 0)
        self.assertGreater(measured, 0.93 * GRAVITY * t)
        self.assertLess(measured, GRAVITY * t)

    def test_solver_iterations_reach_the_solver(self):
        many = write_variant("iterations-50", lambda p: p["solver"].update({"iterations": 50}))
        base = self.probe("iter-10", "--model", os.path.join(FIXTURES, "chain-hang.pmx"), "--frames", "240")
        more = self.probe("iter-50", "--model", os.path.join(FIXTURES, "chain-hang.pmx"), "--frames", "240",
                          "--profile", many)
        self.assertEqual(more["solver"]["iterations"], 50)
        y_base = self.position(base["frames"][-1], 5)[1]
        y_more = self.position(more["frames"][-1], 5)[1]
        # 实测：10 次迭代 0.4858，50 次 0.6031（迭代越多、约束越硬，垂得越少）。
        self.assertGreater(abs(y_more - y_base), 0.02, (y_base, y_more))
        self.assertGreater(y_more, y_base, (y_base, y_more))

    def test_erp_reaches_the_solver(self):
        stiff = write_variant("erp-0_8", lambda p: p.update({"erp": 0.8}))
        soft = self.drop("erp-0_2", 20)
        hard = self.drop("erp-0_8", 20, stiff)
        index = 1
        y_soft = self.position(soft["frames"][5], index)[1]
        y_hard = self.position(hard["frames"][5], index)[1]
        # 实测第 6 帧：erp=0.2 -> 0.1531（已经穿进地面被顶回来），erp=0.8 -> 0.4711（还没落到底）。
        self.assertGreater(abs(y_hard - y_soft), 0.1, (y_soft, y_hard))
        self.assertGreater(y_hard, y_soft, (y_soft, y_hard))

    def test_additional_damping_reaches_apply_damping(self):
        off = write_variant("additional-damping-off", lambda p: p["additional_damping"].update({"enabled": False}))
        on = self.drop("add-damping-on", 150)
        disabled = self.drop("add-damping-off", 150, off)
        index = 1
        on_residual = max(self.speed(f, index) for f in on["frames"][-30:])
        off_residual = max(self.speed(f, index) for f in disabled["frames"][-30:])
        # 两边的位置都一样（都停在地面），差的是静止残余速度：附加阻尼把它压掉（实测 2.4e-5 对 1.1e-4）。
        self.assertLess(abs(self.position(on["frames"][-1], index)[1] - 0.2), 1e-3)
        self.assertLess(abs(self.position(disabled["frames"][-1], index)[1] - 0.2), 1e-3)
        # 反向自证：字段被忽略的话两边会逐位相同，这条就失败。
        self.assertLess(on_residual, off_residual * 0.5, (on_residual, off_residual))

    def test_sleeping_fields_reach_the_body(self):
        sleeping = write_variant("deactivation-allowed", lambda p: p["sleeping"].update(
            {"disable_deactivation": False}))
        threshold = write_variant("sleeping-threshold-1", lambda p: p["sleeping"].update(
            {"disable_deactivation": False, "linear_threshold": 1.0}))
        awake = self.drop("sleep-awake", 120)
        asleep = self.drop("sleep-asleep", 120, sleeping)
        early = self.drop("sleep-early", 120, threshold)
        index = 1
        # 默认 profile 关掉自动休眠：全程 active。
        self.assertTrue(all(f["bodies"][index][13] for f in awake["frames"]))
        # 允许休眠之后，停在地面的球会被 Bullet 判为休眠（实测第 77 帧起），速度被清零。
        first_asleep = next((f["frame"] for f in asleep["frames"] if not f["bodies"][index][13]), None)
        self.assertIsNotNone(first_asleep, "the resting body never went to sleep")
        self.assertGreater(first_asleep, 60)
        self.assertTrue(all(not f["bodies"][index][13] for f in asleep["frames"][-10:]))
        self.assertLess(max(self.speed(f, index) for f in asleep["frames"][-30:]), 1e-9)
        # 休眠阈值也是真的传下去了：阈值放宽到 1.0 之后更早休眠（实测第 66 帧对第 77 帧）。
        first_early = next((f["frame"] for f in early["frames"] if not f["bodies"][index][13]), None)
        self.assertIsNotNone(first_early)
        self.assertLess(first_early, first_asleep, (first_early, first_asleep))


if __name__ == "__main__":
    unittest.main(verbosity=2)
