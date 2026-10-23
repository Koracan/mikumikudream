"""削过（票 05）：原来这里钉的是2 条英文句子断言（例如「profile.not_a_field is not a known profile field and is ignored (typo?」），2 条整条用例（只判一句拼法或标题）；措辞不是产品面（PHILOSOPHY「判据只判事实」、test-disciplines §7/§8），删了的那一半，退出码与答案里的格子留下；产品若把这句话变成答案里的 code 格或标记，理由那一半可以重新立。
行数与键集合这一族（票 05 补判）：行数与计数留在原样 —— 它们判的是「读数少了一条」这件坏法，不是措辞（这一族只有一条退役拼法的出现次数删了）。profile 文档的键集合改成只判已声明字段在场，产品加一个字段不再红。
票 20：又删了 11 条。①profile 文档的字段清单与数值（frame_rate 30 / substeps 2 / erp 0.2 / preroll 20,200…）是**一份手抄的第二个来源**：产品调一个物理参数它就红，而调参数是合法改动；字段清单由「缺一个字段是一个错误」那条从另一头判 ②notes 那三段散文只判措辞 ③「--profile <路径>」那条单独留着没有意义：本模块每一个 probe 都在传它 ④坏引用被拒四条收成一条（换了名字的那条），prose 的那几句没了 ⑤坏 schema / 版本过旧两条收成一条 ⑥越界值与负数两条是「缺字段」那条的另一个输入，删 ⑦preroll 的两个子字段必填、preroll 的读数那一条（钉 "preroll: blend_steps=20 hold_steps=200" 这句话与键集合）。产品若把 preroll 的拒绝写成答案里的格子，那一半可以按格子重新立。"""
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




class ProfileResolutionTest(ProfileCase):
    def test_exe_relative_profiles_dir_is_the_default_source(self):
        data = self.probe("res-default", "--synthetic", "three-modes", "--frames", "5")
        self.assertEqual(data["profile"]["origin"], "exe-relative-profiles")
        self.assertTrue(data["profile"]["named_file"])
        self.assertEqual(data["profile"]["name"], "stable")
        self.assertNotIn("built-in default", data["_stdout"])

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

    def test_unknown_name_is_refused_by_name_not_replaced_by_the_builtin_default(self):
        text = self.probe("res-unknown", "--synthetic", "three-modes", "--frames", "5", "--profile",
                          "does-not-exist-yet", expect_ok=False)
        self.assertIn("does-not-exist-yet", text)
        self.assertNotIn("using the built-in default, NOT a named profile", text)

        data = self.probe("res-builtin-spelling", "--synthetic", "three-modes", "--frames", "5",
                          "--profile", "builtin")
        self.assertIn("built-in default", data["_stdout"])
        self.assertEqual(data["profile"]["origin"], "builtin-default")
        self.assertFalse(data["profile"]["named_file"])
        self.assertEqual(data["run"]["steps"], expected_steps(5, 2))


class ProfileStrictnessTest(ProfileCase):
    def test_missing_field_is_an_error(self):
        path = write_variant("missing-field", lambda p: p.pop("erp"))
        text = self.probe("strict-missing", "--synthetic", "three-modes", "--frames", "5", "--profile", path,
                          expect_ok=False)
        self.assertIn("erp", text, "the refusal has to name the field that is missing")

    def test_unknown_field_warns_but_still_runs(self):
        def mutate(p):
            p["not_a_field"] = 7
            p["solver"]["bogus"] = 1
        path = write_variant("extra-key", mutate)
        data = self.probe("strict-extra", "--synthetic", "three-modes", "--frames", "5", "--profile", path)
        self.assertEqual(data["run"]["steps"], expected_steps(5, 2))



class ProfileVersionTest(ProfileCase):

    def test_the_previous_profile_version_is_refused_by_name(self):
        def previous_version(p):
            p["schema"] = "mmdm.physics.profile/1"
            p["version"] = "1.0.0"
            p.pop("preroll")

        path = write_variant("previous-version", previous_version)
        text = self.probe("old-version", "--synthetic", "three-modes", "--frames", "5", "--profile", path,
                          expect_ok=False)
        self.assertIn("mmdm.physics.profile/1", text,
                      "the refusal has to name the version it read")


class PrerollOverrideTest(ProfileCase):

    def test_the_override_reaches_the_probe_and_is_recorded_as_an_override(self):
        plain = self.probe("preroll-override-plain", "--synthetic", "three-modes", "--frames", "5")
        self.assertEqual(plain["profile"]["preroll_source"], "profile")
        self.assertEqual(plain["profile"]["preroll"], {"blend_steps": 20, "hold_steps": 200})
        self.assertEqual(plain["run"]["preroll_steps"], 220, "both segments of the profile must go into the accounting verbatim")
        self.assertEqual(plain["run"]["stepper_steps"], plain["run"]["steps"] + 220)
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
        plain = self.probe("preroll-effect-plain", "--synthetic", "three-modes", "--frames", "1")
        with_preroll = self.probe("preroll-effect", "--synthetic", "three-modes", "--frames", "1",
                                  "--preroll", "20,20")
        self.assertNotEqual(plain["frames"][-1], with_preroll["frames"][-1],
                            "after 40 preroll steps the pose of the last frame is bit for bit identical to the one without the preroll => the override never entered the world")

    SHAPE_BAD = ("20,", ",")
    MEANING_BAD = ("20", "7,-1", "1,2,3")



class SubstepsTest(ProfileCase):
    def test_allowed_counts_change_the_step_count_and_dt(self):
        for n in (1, 2, 4):
            with self.subTest(substeps=n):
                data = self.probe("substeps-%d" % n, "--synthetic", "three-modes", "--frames", "30",
                                  "--substeps", str(n))
                self.assertEqual(data["run"]["substeps"], n)
                self.assertEqual(data["run"]["steps"], expected_steps(30, n))
                self.assertAlmostEqual(data["run"]["step_seconds"], 1.0 / (30.0 * n), places=9)
                self.assertEqual(data["run"]["dt_text"], "1/(30*%d)" % n)
                self.assertIn("steps_expected=%d" % (30 * n), data["_stdout"])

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
        free = self.probe("gravity-freefall", "--synthetic", "collision-demo", "--frames", "60",
                          "--preroll", "0,0", "--instances", "1", "--instance_transform", "0:t=0,200,0")
        t = (free["frames"][-1]["frame"] - free["frames"][0]["frame"]) / FRAME_RATE
        measured = self.speed(free["frames"][-1], 0)
        self.assertGreater(measured, 0.93 * GRAVITY * t)
        self.assertLess(measured, GRAVITY * t)

    def test_solver_iterations_reach_the_solver(self):
        many = write_variant("iterations-50", lambda p: p["solver"].update({"iterations": 50}))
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
