import json
import math
import os
import subprocess
import unittest

import tmp_root

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(REPO_ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(REPO_ROOT, "assets", "fixtures")
PROFILE = os.path.join(REPO_ROOT, "profiles", "stable.json")
TMP = tmp_root.tmp_dir("t05-profile")
VARIANT_DIR = os.path.join(TMP, "prof")

GRAVITY = 98.0
FRAME_RATE = 30.0


def expected_steps(frames, substeps):
    # 每一个可见帧都推进 N 个子步（起始帧也是），所以跑过的步数就是 frames x N。
    return frames * substeps


def run_mmdm(*args, env=None):
    full = dict(os.environ)
    if env:
        full.update(env)
    return subprocess.run([MMDM, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=TMP,
                          encoding="utf-8", errors="replace", env=full)


def write_variant(name, mutate):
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
    @classmethod
    def setUpClass(cls):
        with open(PROFILE, "r", encoding="utf-8") as fh:
            cls.raw = json.load(fh)

    def test_schema_has_every_field_explicitly(self):
        # 字段集就是契约：多一个键、少一个键都红。预滚把格式升到 /2 并加了 preroll（两段必填的步数），
        # 所以这里「恰好相等」的那一套跟着换 —— 判据的作用不变（钉字段集），钉的对象是新的字段集。
        raw = self.raw
        self.assertEqual(raw["schema"], "mmdm.physics.profile/2")
        self.assertEqual(raw["name"], "stable")
        self.assertTrue(raw["version"])
        self.assertEqual(sorted(raw.keys()),
                         sorted(["schema", "name", "version", "notes", "frame_rate", "substeps", "gravity",
                                 "solver", "erp", "erp2", "sleeping", "additional_damping", "joints", "preroll"]))
        self.assertEqual(sorted(raw["substeps"].keys()), ["allowed", "default"])
        self.assertEqual(sorted(raw["solver"].keys()),
                         ["iterations", "split_impulse", "split_impulse_penetration_threshold"])
        self.assertEqual(sorted(raw["sleeping"].keys()),
                         ["angular_threshold_deg", "disable_deactivation", "linear_threshold"])
        self.assertEqual(sorted(raw["additional_damping"].keys()),
                         ["angular_threshold_sqr", "enabled", "factor", "linear_threshold_sqr"])
        self.assertEqual(sorted(raw["joints"].keys()), ["disable_collisions_between_linked_bodies"])
        self.assertEqual(sorted(raw["preroll"].keys()), ["blend_steps", "hold_steps"])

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
        # 重锚（预滚默认落地）：这里原来钉的是 0 + 0，那是"格式升版这一票不动任何产物字节"的前提。
        # 现在仓库这份 profile 带的就是交付默认值 —— 混合 20 步 + 保持 200 步（两个数都是**物理步**），
        # 于是"含姿态通道 + 物理开"的产物一律从**已经沉下来的**世界开始。20 + 200 不是随手挑的：
        # 真资产 + 长动作上保持 20 步仍留下 9 个越界样本（最坏 46.460 度，余量 15 度），保持 200 步是
        # 0 个（最坏 7.491 度）—— 实测表在 tests/test_73_mode2_angular_guard.py 的文件头。
        # 0 + 0 仍然是合法的关闭值（它的行为由 test_75_preroll.py 的 ZeroZero 那一族与本模块的覆写
        # 用例看着），只是不再是"仓库那份"。
        self.assertEqual(raw["preroll"], {"blend_steps": 20, "hold_steps": 200})

    def test_notes_explain_the_non_composability_of_additional_damping(self):
        notes = self.raw["notes"]
        self.assertIn("不可复合", notes)
        self.assertIn("applyDamping", notes)
        self.assertIn("pow(1-d,dt1)", notes)
        self.assertIn("substeps", notes)


class ProfileResolutionTest(ProfileCase):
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
        self.assertEqual(data["run"]["substeps"], 4)
        self.assertEqual(data["run"]["dt_text"], "1/(30*4)")
        self.assertEqual(data["run"]["steps"], expected_steps(5, 4))
        self.assertNotIn("start_frame_substeps_skipped", data["run"],
                         "the starting frame no longer has a skip column: the accounting is frames x N")

    def test_env_profiles_dir_without_the_file_is_refused_by_name(self):
        """重锚（T05）：环境目录里没有这一份 ⇒ 那条环境警告照旧，然后是**点名拒绝**。

        原来这一条判的是"警告之后退回内置默认"。T05 之后"名字查不到"一律拒绝：静默退回内置默认会让
        「名字打错」看起来像「跑成功了」，而且产物里会记着一个从来没被读过的 profile 名。
        判的东西没有变窄：环境那一层的警告（找过哪里）仍然逐字要求。
        """
        text = self.probe("res-env-missing", "--synthetic", "three-modes", "--frames", "5", "--profile", "testenv",
                          env={"MMDM_PROFILES_DIR": os.path.join(VARIANT_DIR, "no-such-dir")}, expect_ok=False)
        self.assertIn("MMDM_PROFILES_DIR is set to", text)
        self.assertIn("does not exist", text)
        self.assertIn("[FAIL]", text)
        self.assertIn("testenv", text)
        self.assertIn("built-in default", text)

    def test_unknown_name_is_refused_by_name_not_replaced_by_the_builtin_default(self):
        """重锚（T05）：查不到的名字 ⇒ 拒绝并点名（不许静默退回内置默认）。

        另一半是正控：文档化的拼写 builtin 仍然允许**显式**用内置等价物（"除非显式说'用内置'"那条
        豁免）—— 那条 [WARN] 与 origin=builtin-default 都还在。
        """
        text = self.probe("res-unknown", "--synthetic", "three-modes", "--frames", "5", "--profile",
                          "does-not-exist-yet", expect_ok=False)
        self.assertIn("[FAIL]", text)
        self.assertIn("does-not-exist-yet", text)
        self.assertIn("profiles", text)
        self.assertNotIn("using the built-in default, NOT a named profile", text)

        data = self.probe("res-builtin-spelling", "--synthetic", "three-modes", "--frames", "5",
                          "--profile", "builtin")
        self.assertIn("built-in default", data["_stdout"])
        self.assertEqual(data["profile"]["origin"], "builtin-default")
        self.assertFalse(data["profile"]["named_file"])
        self.assertEqual(data["run"]["steps"], expected_steps(5, 2))

    def test_missing_path_is_an_error_and_never_a_silent_fallback(self):
        text = self.probe("res-badpath", "--synthetic", "three-modes", "--frames", "5", "--profile",
                          "some/where/missing.json", expect_ok=False)
        self.assertIn("[FAIL]", text)
        self.assertIn("physics profile path does not exist", text)
        self.assertIn("must not silently fall back", text)


class ProfileStrictnessTest(ProfileCase):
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
        self.assertEqual(data["run"]["steps"], expected_steps(5, 2))

    def test_bad_schema_is_an_error(self):
        path = write_variant("bad-schema", lambda p: p.update({"schema": "nope/2"}))
        text = self.probe("strict-schema", "--synthetic", "three-modes", "--frames", "5", "--profile", path,
                          expect_ok=False)
        self.assertIn('schema must be "mmdm.physics.profile/2", got "nope/2"', text)

    def test_out_of_range_value_is_an_error(self):
        path = write_variant("out-of-range", lambda p: p.update({"erp": 5.0}))
        text = self.probe("strict-range", "--synthetic", "three-modes", "--frames", "5", "--profile", path,
                          expect_ok=False)
        self.assertIn("erp must be in (0, 1]", text)


class ProfileVersionTest(ProfileCase):
    """格式升版是一次**声明的 breaking change**：旧版文件被点名拒绝，载荷只走相等比较，没有迁移逻辑。"""

    def test_the_previous_profile_version_is_refused_by_name(self):
        # 旧版文件 = 旧 schema/version + 没有 preroll（那正是这次升版之前仓库里那份）。
        # 拒绝必须**点名版本**：只报「缺 preroll」不够 —— 缺字段是后果，不是死因；
        # 调用方要能一眼看出「我的文件是旧版、这个构建要新版」，而不是去猜自己漏写了哪个字段。
        def previous_version(p):
            p["schema"] = "mmdm.physics.profile/1"
            p["version"] = "1.0.0"
            p.pop("preroll")

        path = write_variant("previous-version", previous_version)
        text = self.probe("old-version", "--synthetic", "three-modes", "--frames", "5", "--profile", path,
                          expect_ok=False)
        self.assertIn('schema must be "mmdm.physics.profile/2", got "mmdm.physics.profile/1"', text)
        self.assertIn("old profile version", text)
        self.assertIn("this build wants the new one", text)
        self.assertIn("refused by name", text)

    def test_the_preroll_object_and_both_of_its_fields_are_required(self):
        # 预滚与子步/重力同类：缺一整个对象、或只缺其中一段，都必须报错（不许静默吃默认值）。
        no_object = write_variant("no-preroll", lambda p: p.pop("preroll"))
        text = self.probe("strict-no-preroll", "--synthetic", "three-modes", "--frames", "5", "--profile", no_object,
                          expect_ok=False)
        self.assertIn("profile.preroll is missing", text)

        half = write_variant("preroll-half", lambda p: p["preroll"].pop("hold_steps"))
        text = self.probe("strict-preroll-half", "--synthetic", "three-modes", "--frames", "5", "--profile", half,
                          expect_ok=False)
        self.assertIn("profile.preroll.hold_steps is missing", text)

    def test_negative_preroll_steps_are_refused(self):
        # 两段长度是**物理步数**：负值没有意义（0 合法，表示那一段不跑）。
        path = write_variant("preroll-negative", lambda p: p["preroll"].update({"blend_steps": -1}))
        text = self.probe("strict-preroll-negative", "--synthetic", "three-modes", "--frames", "5", "--profile", path,
                          expect_ok=False)
        self.assertIn("preroll.blend_steps must be >= 0", text)

    def test_the_probe_reads_the_preroll_out_with_the_other_parameters(self):
        # 探针有**两条**通道，新字段必须在两条里都与其余参数并列可读：
        #   人读的参数块（[INFO] 行）与机读的 --output profile 块（其余参数都在那里）。
        # 正控：仓库里那份读出来就是它带着的那两个数（交付默认 = 混合 20 + 保持 200）。
        data = self.probe("preroll-readout", "--synthetic", "three-modes", "--frames", "5")
        self.assertIn("preroll: blend_steps=20 hold_steps=200", data["_stdout"])
        for key in ("name", "schema", "version", "origin", "named_file", "frame_rate", "substeps_default",
                    "substeps_allowed", "gravity", "preroll"):
            self.assertIn(key, data["profile"], "the profile block is missing the entry that must sit beside the other parameters: %s" % key)
        self.assertEqual(data["profile"]["preroll"], {"blend_steps": 20, "hold_steps": 200})
        # 反证：换一份 profile（这里用关闭值 0 + 0，重锚前它就是仓库那份），两条通道里的数都必须跟着变
        # —— 这条判据不是空转，而且"两条通道都能读出 0 + 0"这件事本身也是关闭值仍然可达的证据。
        # （命令行覆写那条开关落在同一个字段上；开关的接线与覆写来源的记账是另一票的事。）
        path = write_variant("preroll-zero", lambda p: p["preroll"].update({"blend_steps": 0, "hold_steps": 0}))
        other = self.probe("preroll-readout-zero", "--synthetic", "three-modes", "--frames", "5", "--profile", path)
        self.assertIn("preroll: blend_steps=0 hold_steps=0", other["_stdout"])
        self.assertNotIn("preroll: blend_steps=20 hold_steps=200", other["_stdout"])
        self.assertEqual(other["profile"]["preroll"], {"blend_steps": 0, "hold_steps": 0})


class PrerollOverrideTest(ProfileCase):
    """命令行那一个开关：--preroll <blend_steps>,<hold_steps>。

    解析器是格式升版那一票留下来的（parse_preroll_override）：收两个非负十进制整数，失败时 error 里是
    整句理由。这里判探针那条通道 —— 值、来源、以及它真的跑了多少步都必须在两条通道里读得出来。
    """

    def test_the_override_reaches_the_probe_and_is_recorded_as_an_override(self):
        # 正控：不给开关时来源是 profile 本身，跑的就是 profile 带着的那两段。
        # 重锚（预滚默认落地）：这里原来是 0 + 0 —— 那时仓库那份 profile 就是关闭值，所以"不覆写"与
        # "跑 0 步"是同一件事。现在不覆写跑的是 profile 的 20 + 200 = 220 步，而**覆写与不覆写仍然要
        # 分得开**：来源那一栏是 profile 还是 override，跑过的步数也要对得上各自的长度。判据的作用没变
        # （两条通道里的值、来源、步数记账都要与有效值一致），钉的对象从"关闭"变成"profile 自己的值"。
        plain = self.probe("preroll-override-plain", "--synthetic", "three-modes", "--frames", "5")
        self.assertEqual(plain["profile"]["preroll_source"], "profile")
        self.assertEqual(plain["profile"]["preroll"], {"blend_steps": 20, "hold_steps": 200})
        self.assertEqual(plain["run"]["preroll_steps"], 220, "both segments of the profile must go into the accounting verbatim")
        self.assertEqual(plain["run"]["stepper_steps"], plain["run"]["steps"] + 220)
        # 反证：同一个 profile、只加一个开关，两段长度与"跑过的步数"都必须跟着动。
        data = self.probe("preroll-override", "--synthetic", "three-modes", "--frames", "5", "--preroll", "7,3")
        self.assertEqual(data["profile"]["preroll"], {"blend_steps": 7, "hold_steps": 3})
        self.assertEqual(data["profile"]["preroll_source"], "override")
        self.assertIn("preroll: blend_steps=7 hold_steps=3", data["_stdout"])
        self.assertIn("source=override", data["_stdout"])
        self.assertEqual(data["run"]["preroll_steps"], 10, "the step counts of both preroll segments must go into the accounting verbatim")
        self.assertEqual(data["run"]["stepper_steps"], data["run"]["steps"] + 10,
                         "the preroll physics steps and the physics steps of the visible frames are recorded separately, but both count towards the steps the stepper walked")
        self.assertEqual(data["profile"]["name"], plain["profile"]["name"],
                         "an override must not change the profile name (the source is recorded separately)")

    def test_the_override_value_really_moves_the_bodies(self):
        """反证：同一个场景，跑预滚与不跑预滚必须得到不同的刚体状态。"""
        plain = self.probe("preroll-effect-plain", "--synthetic", "three-modes", "--frames", "1")
        with_preroll = self.probe("preroll-effect", "--synthetic", "three-modes", "--frames", "1",
                                  "--preroll", "20,20")
        self.assertNotEqual(plain["frames"][-1], with_preroll["frames"][-1],
                            "after 40 preroll steps the pose of the last frame is bit for bit identical to the one without the preroll => the override never entered the world")

    #: 两族写错法各自的判处（与 test_75_preroll.py 同一个矩阵，这里判的是探针那条通道）：
    #:   * **形状**那一族（不是"逗号分隔的整数"）由**参数表**在分路之前拒绝 —— 拒绝 = 什么都没做 ⇒ rc=2；
    #:   * **意思**那一族（形状对了，但不是两段非负整数）由算子自己拒绝 ⇒ rc=1。
    SHAPE_BAD = ("20,", ",")
    MEANING_BAD = ("20", "7,-1", "1,2,3")

    def test_bad_override_is_refused_by_name(self):
        for bad in self.SHAPE_BAD:
            with self.subTest(preroll=bad):
                text = self.probe("preroll-shape-bad", "--synthetic", "three-modes", "--frames", "5",
                                  "--preroll", bad, expect_ok=False)
                self.assertIn("--preroll", text)
                self.assertIn("integers separated by commas", text)
        for bad in self.MEANING_BAD:
            with self.subTest(preroll=bad):
                text = self.probe("preroll-bad", "--synthetic", "three-modes", "--frames", "5",
                                  "--preroll", bad, expect_ok=False)
                self.assertIn("--preroll expects <blend_steps>,<hold_steps>", text)


class SubstepsTest(ProfileCase):
    def test_allowed_counts_change_the_step_count_and_dt(self):
        for n in (1, 2, 4):
            with self.subTest(substeps=n):
                data = self.probe("substeps-%d" % n, "--synthetic", "three-modes", "--frames", "30",
                                  "--substeps", str(n))
                self.assertEqual(data["run"]["substeps"], n)
                self.assertEqual(data["run"]["steps"], expected_steps(30, n))
                self.assertNotIn("start_frame_substeps_skipped", data["run"],
                                 "the starting frame no longer has a 'skipped' column: the accounting is frames x N (measured %r)" % (data["run"],))
                self.assertAlmostEqual(data["run"]["step_seconds"], 1.0 / (30.0 * n), places=9)
                self.assertEqual(data["run"]["dt_text"], "1/(30*%d)" % n)
                self.assertIn("steps_expected=%d" % (30 * n), data["_stdout"])

    def test_not_allowed_count_is_refused_with_a_reason(self):
        text = self.probe("substeps-3", "--synthetic", "three-modes", "--frames", "30", "--substeps", "3",
                          expect_ok=False)
        self.assertIn("[FAIL]", text)
        self.assertIn("--substeps 3 is not allowed by the profile 'stable' (allowed [1, 2, 4])", text)

    def test_substeps_really_change_the_result(self):
        droop = {}
        for n in (1, 2, 4):
            data = self.probe("substeps-chain-%d" % n, "--model", os.path.join(FIXTURES, "chain-hang.pmx"),
                              "--frames", "120", "--substeps", str(n))
            last = data["frames"][-1]
            links = data["rigid_bodies"][1:]
            for body in links:
                value = body["initial_position"][1] - self.position(last, body["index"])[1]
                self.assertLess(value, 0.8, "N=%d %s fell instead of hanging: %r" % (n, body["name"], value))
            droop[n] = links[-1]["initial_position"][1] - self.position(last, links[-1]["index"])[1]
        self.assertGreater(abs(droop[1] - droop[2]), 1e-6, droop)
        self.assertGreater(abs(droop[2] - droop[4]), 1e-6, droop)
        self.assertGreater(droop[1], droop[2], droop)
        self.assertGreater(droop[2], droop[4], droop)
        self.assertGreater((droop[1] - droop[4]) / droop[1], 0.5, droop)


class ProfileFieldEffectTest(ProfileCase):
    """profile 字段真的进到引擎里 —— 判法都是"从起始帧的姿态起，那颗球因为重力/ERP/休眠而离开它"。

    这一族每一条都把预滚显式写成 0 + 0。重锚（预滚默认落地）：那个"离开作者起点"的观测量要求世界从
    **起始帧的姿态、零速度**起跑，而默认的预滚把世界种子放在起始帧之前（从建模静置态缓动过来、再保持
    200 步）。开着预滚时，单刚体下落的那 220 步在可见范围开始**之前**就走完了：实测
    gravity-98 那一跑第 9 帧 y=0.200000003（已经落在地上），gravity-9.8 那一跑也是 0.200000003
    —— 于是"重力的差别"和"ERP 的差别"在这几帧上都是 3e-08，量到的不是字段，是"已经停了"。
    0 + 0 不是放宽任何一条容差：两个模型的数、帧号与断言一个字都没动，只是把前提写出来
    （关闭预滚 = 从起始帧姿态起跑，这是它现在唯一的入口）。
    """

    DROP = "--model"

    def drop(self, name, frames, profile=None):
        args = ["--model", os.path.join(FIXTURES, "single-body-drop.pmx"), "--frames", str(frames),
                "--preroll", "0,0"]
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
        self.assertLess(y_fast, 0.21, y_fast)
        self.assertGreater(y_slow, 0.40, y_slow)
        self.assertAlmostEqual(slow["profile"]["gravity"][1], -9.8, places=5)
        # 0 + 0：同一件事的自由落体读数（球从起始帧姿态、零速度落下）——见这个类开头那段理由。
        # 重锚（隐式地面）：世界现在每个都有 y=0 的静态平面，球从 y=1 起落、0.13 秒就落地
        # （实测末帧速率 3.57627869e-07 ⇒ 量到的不是重力，是「已经停了」）。把实例抬到 +200 单位
        # （61 帧最多落 202.6 单位，末帧仍在空中：y = 6.0455、速率 192.060699）—— 判据与两个界没改。
        free = self.probe("gravity-freefall", "--synthetic", "collision-demo", "--frames", "60",
                          "--preroll", "0,0", "--instances", "1", "--instance_transform", "0:t=0,200,0")
        t = (free["frames"][-1]["frame"] - free["frames"][0]["frame"]) / FRAME_RATE
        measured = self.speed(free["frames"][-1], 0)
        self.assertGreater(measured, 0.93 * GRAVITY * t)
        self.assertLess(measured, GRAVITY * t)

    def test_solver_iterations_reach_the_solver(self):
        many = write_variant("iterations-50", lambda p: p["solver"].update({"iterations": 50}))
        # 0 + 0：同一个理由（见这个类开头）——判的是"这条链从起始帧姿态起怎么垂下来"，
        # 预滚开着时它在可见范围之前就垂完了。
        base = self.probe("iter-10", "--model", os.path.join(FIXTURES, "chain-hang.pmx"), "--frames", "240",
                          "--preroll", "0,0")
        more = self.probe("iter-50", "--model", os.path.join(FIXTURES, "chain-hang.pmx"), "--frames", "240",
                          "--preroll", "0,0", "--profile", many)
        self.assertEqual(more["solver"]["iterations"], 50)
        y_base = self.position(base["frames"][-1], 5)[1]
        y_more = self.position(more["frames"][-1], 5)[1]
        self.assertGreater(abs(y_more - y_base), 0.02, (y_base, y_more))
        self.assertGreater(y_more, y_base, (y_base, y_more))

    def test_erp_reaches_the_solver(self):
        stiff = write_variant("erp-0_8", lambda p: p.update({"erp": 0.8}))
        soft = self.drop("erp-0_2", 20)
        hard = self.drop("erp-0_8", 20, stiff)
        index = 1
        y_soft = self.position(soft["frames"][5], index)[1]
        y_hard = self.position(hard["frames"][5], index)[1]
        self.assertGreater(abs(y_hard - y_soft), 0.1, (y_soft, y_hard))
        self.assertGreater(y_hard, y_soft, (y_soft, y_hard))

    def test_additional_damping_reaches_apply_damping(self):
        # 重锚（隐式地面）：这个样机自己的地面盒顶面正好也在 y=0，球于是坐在**两张重合的面**上，末 30
        # 帧残差不再由这一格主导（实测 on = 2.65156393e-04、off = 1.06431162e-04 —— 方向反了）。
        # 这条判据要的是「additional_damping 真的进到 apply_damping 里、把静止残差压下去」，那要求一个
        # **单一面**的接触。所以这一跑把实例抬 +0.5（球落在样机自己的盒上，隐式地面在 0.5 单位之外、
        # 超出接触距离），判据与阈值一个数都没改：实测 on = 2.86617101e-05、off = 1.28799604e-04
        # （< off*0.5，与加地面之前逐位相同）。停住的位置跟着抬 0.5。
        off = write_variant("additional-damping-off", lambda p: p["additional_damping"].update({"enabled": False}))
        lift = ["--instance_transform", "0:t=0,0.5,0"]
        drop_model = os.path.join(FIXTURES, "single-body-drop.pmx")
        on = self.probe("add-damping-on", "--model", drop_model, "--frames", "150", "--preroll", "0,0", *lift)
        disabled = self.probe("add-damping-off", "--model", drop_model, "--frames", "150", "--preroll", "0,0",
                              "--profile", off, *lift)
        index = 1
        on_residual = max(self.speed(f, index) for f in on["frames"][-30:])
        off_residual = max(self.speed(f, index) for f in disabled["frames"][-30:])
        self.assertLess(abs(self.position(on["frames"][-1], index)[1] - 0.7), 1e-3)
        self.assertLess(abs(self.position(disabled["frames"][-1], index)[1] - 0.7), 1e-3)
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
        self.assertTrue(all(f["bodies"][index][13] for f in awake["frames"]))
        first_asleep = next((f["frame"] for f in asleep["frames"] if not f["bodies"][index][13]), None)
        self.assertIsNotNone(first_asleep, "the resting body never went to sleep")
        self.assertGreater(first_asleep, 60)
        self.assertTrue(all(not f["bodies"][index][13] for f in asleep["frames"][-10:]))
        self.assertLess(max(self.speed(f, index) for f in asleep["frames"][-30:]), 1e-9)
        first_early = next((f["frame"] for f in early["frames"] if not f["bodies"][index][13]), None)
        self.assertIsNotNone(first_early)
        self.assertLess(first_early, first_asleep, (first_early, first_asleep))


if __name__ == "__main__":
    unittest.main(verbosity=2)
