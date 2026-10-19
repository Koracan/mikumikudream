#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json
import os
import shutil
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for extra in (HERE, os.path.join(ROOT, "tools")):
    if extra not in sys.path:
        sys.path.insert(0, extra)

import ground_truth as gt  # noqa: E402
import hashing  # noqa: E402
import pmx_limits  # noqa: E402

import tmp_root

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")

PROFILE = os.path.join(ROOT, "profiles", "stable.json")
SUBSTEPS = 2
END = 120
FIXTURE = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum")
FIXTURE_END = 12

PREROLL = "20,200"
PREROLL_STEPS = 220

# 刚体模式字节：0 = follow-bone，1 = physics，2 = physics-and-bone。
PHYSICS_MODES = (1, 2)

TMP = tmp_root.tmp_dir("t75-preroll")


def run_mmdm(*argv, cwd=None):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=cwd or ROOT)


def workdir(name):
    path = os.path.join(TMP, name)
    if os.path.isdir(path):
        shutil.rmtree(path)
    os.makedirs(path)
    return path


def bake(tag, model, motion=None, physics=True, preroll=None, end=END, ground_truth=True, profile=None):
    directory = workdir(tag)
    truth = os.path.join(directory, "gt.jsonl")
    argv = ["bake", "--model", model, "--output-dir", directory, "--start", "0", "--end", str(end),
            "--physics", "on" if physics else "off", "--profile", profile or PROFILE]
    if ground_truth:
        argv += ["--ground-truth", truth]
    if physics:
        argv += ["--substeps", str(SUBSTEPS)]
    if preroll is not None:
        argv += ["--preroll", preroll]
    if motion:
        argv += ["--motion", motion]
    proc = run_mmdm(*argv)
    if proc.returncode != 0:
        raise AssertionError("bake %s failed (rc=%d):\n%s\n%s"
                             % (tag, proc.returncode, proc.stdout, proc.stderr))
    manifest_path = os.path.join(directory, "manifest.json")
    with open(manifest_path, encoding="utf-8") as handle:
        manifest = json.load(handle)
    rows = {}
    if ground_truth:
        with open(truth, encoding="utf-8") as handle:
            for line in handle:
                line = line.rstrip("\n")
                if not line:
                    continue
                record = json.loads(line)
                rows.setdefault(int(record["frame"]), {})[int(record["idx"])] = line
    vmd = os.path.join(directory, os.path.splitext(os.path.basename(model))[0] + "_baked.vmd")
    return {"tag": tag, "dir": directory, "proc": proc, "manifest": manifest, "rows": rows, "vmd": vmd,
            "stdout": proc.stdout}


def sha256_of(path):
    # sha256 只有一份实现（tools/hashing.py），这里不自带一份。
    return hashing.sha256_file(path)


def ok_line(stdout):
    for line in stdout.splitlines():
        if line.startswith("[OK] bake "):
            return line
    return None


def physics_touched_bones(model):
    parent = [bone["parent"] for bone in model["bones"]]
    hosts = set()
    for body in model["rigid_bodies"]:
        if body["mode"] not in PHYSICS_MODES:
            continue
        if body["bone"] is not None and int(body["bone"]) >= 0:
            hosts.add(int(body["bone"]))
    touched = set(hosts)
    changed = True
    while changed:   # 子树：物理写回会沿骨层级传下去。
        changed = False
        for index, ancestor in enumerate(parent):
            if index in touched or ancestor is None:
                continue
            if int(ancestor) in touched:
                touched.add(index)
                changed = True
    for index, bone in enumerate(model["bones"]):
        if bone.get("deform_after_physics"):
            touched.add(index)
    return touched


class ControlBonesAreUntouchedTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.model_path = gt.require_miku()
        cls.motion = gt.require_lamb()
        cls.model = pmx_limits.read(cls.model_path)
        cls.on = bake("control-on", cls.model_path, cls.motion, preroll=PREROLL)
        cls.off = bake("control-fk", cls.model_path, cls.motion, physics=False)
        cls.touched = physics_touched_bones(cls.model)

    def test_the_two_sets_are_both_non_empty(self):
        total = len(self.model["bones"])
        self.assertGreater(len(self.touched), 0, "not one bone was touched by the physics: this one has no resolving power")
        self.assertLess(len(self.touched), total, "every bone is counted as reachable by the physics: the control-bone batch is empty")
        print("[T75] asset %s: %d of %d bones are reachable by the physics (mode 1/2 hosts + subtrees + deform_after_physics), "
              "%d control bones" % (os.path.basename(self.model_path), total, len(self.touched),
                              total - len(self.touched)))

    def test_the_control_bones_are_bit_identical_to_the_pure_fk_run(self):
        control = [index for index in range(len(self.model["bones"])) if index not in self.touched]
        frames = sorted(set(self.on["rows"]) & set(self.off["rows"]))
        self.assertEqual(frames, list(range(END + 1)), "the frame sets of the two runs are incomplete")
        compared = 0
        mismatched = []
        for frame in frames:
            for index in control:
                left = self.on["rows"][frame].get(index)
                right = self.off["rows"][frame].get(index)
                self.assertIsNotNone(left, "the physics-on run is missing frame %d bone #%d" % (frame, index))
                self.assertIsNotNone(right, "the pure-FK run is missing frame %d bone #%d" % (frame, index))
                compared += 1
                if left != right:
                    mismatched.append((frame, index))
        print("[T75] control bones bit-for-bit: %d frames x %d bones = %d samples, %d of them differ"
              % (len(frames), len(control), compared, len(mismatched)))
        if mismatched:
            frame, index = mismatched[0]
            self.fail("a control bone was touched by the physics (%d samples differ, the first one: frame %d bone %r):\n  physics on %s\n  pure FK %s"
                      % (len(mismatched), frame, self.model["bones"][index]["name"],
                         self.on["rows"][frame][index], self.off["rows"][frame][index]))

    def test_the_physics_bones_do_move_between_the_two_runs(self):
        moved = 0
        for frame in sorted(self.on["rows"]):
            for index in sorted(self.touched):
                left = self.on["rows"][frame].get(index)
                right = self.off["rows"][frame].get(index)
                if left is not None and right is not None and left != right:
                    moved += 1
        self.assertGreater(moved, 0, "physics on and off differ by not one byte across the two runs: the physics did not enter the product")


class ManifestAccountingTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.model_path = gt.require_miku()
        cls.motion = gt.require_lamb()
        cls.model = pmx_limits.read(cls.model_path)
        cls.on = bake("accounting-on", cls.model_path, cls.motion, preroll=PREROLL)
        cls.off = bake("accounting-off", cls.model_path, cls.motion, preroll="0,0")

    def test_the_effective_input_set_is_complete_and_itemised(self):
        physics = self.on["manifest"]["physics"]
        inputs = self.on["manifest"]["physics_inputs"]
        self.assertEqual(sorted(inputs.keys()),
                         sorted(["profile_name", "profile_version", "profile_sha256", "profile_origin",
                                 "profile_source", "substeps", "substeps_source", "gravity", "gravity_source",
                                 "start_frame", "start_frame_source", "preroll_blend_steps",
                                 "preroll_hold_steps", "preroll_source"]))
        self.assertEqual(inputs["profile_name"], physics["profile_name"])
        self.assertEqual(inputs["profile_version"], physics["profile_version"])
        self.assertEqual(inputs["profile_sha256"], physics["profile_sha256"])
        self.assertEqual(inputs["profile_sha256"], sha256_of(PROFILE),
                         "the source digest of the profile is not the sha256 of that file's bytes")
        self.assertEqual(inputs["profile_source"], "file")
        self.assertNotEqual(inputs["profile_origin"], "")
        self.assertEqual(inputs["substeps"], SUBSTEPS)
        self.assertEqual(inputs["substeps_source"], "override", "--substeps was given explicitly")
        self.assertEqual(inputs["gravity"], [0, -98, 0])
        self.assertEqual(inputs["gravity_source"], "profile")
        self.assertEqual(inputs["start_frame"], 0)
        self.assertEqual(inputs["start_frame_source"], "invocation")
        self.assertEqual([inputs["preroll_blend_steps"], inputs["preroll_hold_steps"]], [20, 200])
        self.assertEqual(inputs["preroll_source"], "override")
        self.assertEqual(physics["profile_name"], "stable", "an override must not change the profile name")
        other = self.off["manifest"]["physics_inputs"]
        self.assertNotEqual([other["preroll_blend_steps"], other["preroll_hold_steps"]], [20, 200])
        self.assertEqual(other["preroll_source"], "override")

    def test_the_settling_diagnostic_carries_velocity_and_displacement(self):
        settling = self.on["manifest"]["settling"]
        self.assertEqual(sorted(settling.keys()),
                         sorted(["blend_steps", "hold_steps", "steps", "dynamic_bodies",
                                 "max_linear_velocity", "max_angular_velocity", "max_step_displacement"]))
        self.assertEqual(settling["blend_steps"], 20)
        self.assertEqual(settling["hold_steps"], 200)
        self.assertEqual(settling["steps"], PREROLL_STEPS,
                         "the steps the preroll records must be exactly the two segments given (never lengthened automatically)")
        self.assertGreater(settling["dynamic_bodies"], 0)
        self.assertGreater(settling["max_linear_velocity"], 0.0, "the velocity diagnostic was not measured")
        self.assertGreater(settling["max_angular_velocity"], 0.0, "the angular velocity diagnostic was not measured")
        self.assertGreater(settling["max_step_displacement"], 0.0, "the displacement diagnostic was not measured")
        print("[T75] convergence diagnostic (preroll 20 + 200 steps, %d dynamic bodies): max |v| = %.6g, max |w| = %.6g, "
              "max per-frame displacement = %.6g"
              % (settling["dynamic_bodies"], settling["max_linear_velocity"], settling["max_angular_velocity"],
                 settling["max_step_displacement"]))
        off = self.off["manifest"]["settling"]
        self.assertEqual(off["steps"], 0)
        self.assertEqual(off["blend_steps"], 0)
        self.assertEqual(off["hold_steps"], 0)
        self.assertEqual(off["max_linear_velocity"], 0.0)
        self.assertEqual(off["max_angular_velocity"], 0.0)
        self.assertEqual(off["max_step_displacement"], 0.0)
        self.assertGreater(off["dynamic_bodies"], 0, "under the off value the dynamic rigid body count must not be 0 (it simply did not run)")

    def test_the_two_feasibility_snapshots_are_itemised_and_scoped_by_the_asset(self):
        feasibility = self.on["manifest"]["start_pose_feasibility"]
        self.assertEqual(sorted(feasibility.keys()), ["preroll_end", "start_frame", "tolerance"])
        self.assertEqual(feasibility["tolerance"], 0, "the zero tolerance has to be written out")
        for label, snapshot in (("preroll_end", feasibility["preroll_end"]),
                                ("start_frame", feasibility["start_frame"])):
            self.assertEqual(sorted(snapshot.keys()), ["angular", "frame", "translation"])
            self.assertEqual(snapshot["frame"], 0, "both snapshots are taken at the seed frame (not one visible frame number moves)")
            for family in ("translation", "angular"):
                self.assertEqual(sorted(snapshot[family].keys()),
                                 ["judged", "violating", "worst_axis", "worst_excess", "worst_joint"])
                self.assertGreater(snapshot[family]["judged"], 0, "%s.%s did not judge a single joint" % (label, family))
                self.assertLessEqual(snapshot[family]["violating"], snapshot[family]["judged"])
        bodies = self.model["rigid_bodies"]
        translation_expected = 0
        angular_expected = 0
        for joint in self.model["joints"]:
            index_a, index_b = joint["rigid_body_a"], joint["rigid_body_b"]
            if index_a < 0 or index_b < 0 or index_a >= len(bodies) or index_b >= len(bodies):
                continue
            modes = (bodies[index_a]["mode"], bodies[index_b]["mode"])
            if 2 in modes:
                angular_expected += 1
            elif all(mode in (0, 1) for mode in modes):
                translation_expected += 1
        for label, snapshot in (("preroll_end", feasibility["preroll_end"]),
                                ("start_frame", feasibility["start_frame"])):
            self.assertEqual(snapshot["translation"]["judged"], translation_expected,
                             "%s: the joint count judged by the translation box differs from what the assets give" % label)
            self.assertEqual(snapshot["angular"]["judged"], angular_expected,
                             "%s: the joint count judged by the angle box differs from what the assets give" % label)
        angular = feasibility["start_frame"]["angular"]
        print("[T75] snapshot (zero tolerance): angle box %d/%d out of bounds at the visible start frame, worst %.3f deg @ %s; the preroll-off run %d/%d, "
              "worst %.3f deg @ %s"
              % (angular["violating"], angular["judged"], angular["worst_excess"] * 180.0 / 3.141592653589793,
                 angular["worst_joint"],
                 self.off["manifest"]["start_pose_feasibility"]["start_frame"]["angular"]["violating"],
                 self.off["manifest"]["start_pose_feasibility"]["start_frame"]["angular"]["judged"],
                 self.off["manifest"]["start_pose_feasibility"]["start_frame"]["angular"]["worst_excess"]
                 * 180.0 / 3.141592653589793,
                 self.off["manifest"]["start_pose_feasibility"]["start_frame"]["angular"]["worst_joint"]))
        self.assertGreater(
            self.off["manifest"]["start_pose_feasibility"]["preroll_end"]["angular"]["worst_excess"],
            angular["worst_excess"],
            "at the frame the author wrote down with the preroll off, the angular out-of-range is no bigger than after the preroll: the snapshot has no resolving power")

    def test_an_infeasible_start_pose_is_a_warning_never_a_failure(self):
        text = self.off["stdout"]
        self.assertIn("[WARN] bake.start_pose_infeasible", text)
        self.assertNotIn("[FAIL]", text)
        self.assertTrue(os.path.isfile(self.off["vmd"]), "the warning swallowed the product anyway")


class ConsistencyTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.model_path = os.path.join(ROOT, "assets", "fixtures", "single-body-drop.pmx")
        cls.motion = os.path.join(ROOT, "assets", "fixtures", "single-body-drop.vmd")
        cls.a = bake("consistency-a", cls.model_path, cls.motion, preroll="0,0", end=30)
        cls.b = bake("consistency-b", cls.model_path, cls.motion, preroll="20,200", end=30)

    def compose(self, sources, name):
        target = os.path.join(TMP, name + ".json")
        if os.path.isfile(target):
            os.remove(target)
        proc = run_mmdm("report", "--compose", target, "--from", ",".join(sources))
        return proc, target

    def test_two_products_differing_only_in_the_preroll_length_are_inconsistent(self):
        left = os.path.join(self.a["dir"], "manifest.json")
        right = os.path.join(self.b["dir"], "manifest.json")
        self.assertEqual(self.a["manifest"]["physics"], self.b["manifest"]["physics"],
                         "the two differ in inputs other than the preroll, so the counter-evidence is not 'different only in the preroll length'")
        proc, target = self.compose([left, right], "consistency-different-preroll")
        text = (proc.stdout or "") + (proc.stderr or "")
        self.assertEqual(proc.returncode, 1, "two artifacts that differ only in the preroll length were accepted as identical:\n%s" % text)
        self.assertIn("physics_inputs.preroll_", text, text)
        self.assertFalse(os.path.isfile(target), "on failure it must not leave a half-written manifest behind")

    def test_the_same_manifest_composes_cleanly(self):
        left = os.path.join(self.a["dir"], "manifest.json")
        # 副本必须留在同一个目录：manifest 里的产物路径是相对它所在目录的。
        copy = os.path.join(self.a["dir"], "manifest-copy.json")
        shutil.copyfile(left, copy)
        proc, target = self.compose([left, copy], "consistency-same")
        text = (proc.stdout or "") + (proc.stderr or "")
        self.assertEqual(proc.returncode, 0, text)
        self.assertTrue(os.path.isfile(target))

    def test_a_different_start_frame_is_compared_too(self):
        left = os.path.join(self.a["dir"], "manifest.json")
        with open(left, encoding="utf-8") as handle:
            document = json.load(handle)
        document["physics"]["start_frame"] = 3
        tampered = os.path.join(self.a["dir"], "manifest-start-frame.json")
        with open(tampered, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(document, handle, ensure_ascii=False, separators=(",", ":"))
            handle.write("\n")
        proc, target = self.compose([left, tampered], "consistency-start-frame-out")
        text = (proc.stdout or "") + (proc.stderr or "")
        self.assertEqual(proc.returncode, 1, "two artifacts with different start frames were accepted as identical:\n%s" % text)
        self.assertIn("physics.start_frame", text, text)
        self.assertFalse(os.path.isfile(target))


def zero_preroll_profile():
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "zero-preroll-profile.json")
    with open(PROFILE, encoding="utf-8") as handle:
        document = json.load(handle)
    document["preroll"] = {"blend_steps": 0, "hold_steps": 0}
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(document, handle, ensure_ascii=False, indent=2)
    return path


class ZeroZeroLeavesTheProductsAloneTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.model_path = os.path.join(ROOT, "assets", "fixtures", "chain-pinned.pmx")
        cls.motion = os.path.join(ROOT, "assets", "fixtures", "chain-pinned.vmd")
        zero = zero_preroll_profile()
        cls.plain = bake("zero-plain", cls.model_path, cls.motion, end=20, profile=zero)
        cls.explicit = bake("zero-explicit", cls.model_path, cls.motion, preroll="0,0", end=20,
                            profile=zero)

    def test_the_baked_bytes_and_the_summary_line_do_not_move(self):
        self.assertEqual(sha256_of(self.plain["vmd"]), sha256_of(self.explicit["vmd"]),
                         "the same off value took two paths, yet the product bytes differ")
        self.assertIsNotNone(ok_line(self.plain["stdout"]))
        self.assertEqual(ok_line(self.plain["stdout"]), ok_line(self.explicit["stdout"]),
                         "the self-check digest line moved")
        print("[T75] 0 + 0: artifact %s (identical both times), self-check line %r"
              % (sha256_of(self.plain["vmd"])[:16], ok_line(self.plain["stdout"])))

    def test_only_the_accounting_moves(self):
        before = self.plain["manifest"]
        after = self.explicit["manifest"]
        for section in ("schema", "tool", "bullet", "conventions", "timeline", "physics", "settling",
                        "start_pose_feasibility", "inputs", "outputs"):
            self.assertEqual(before[section], after[section], "the %s section of 0 + 0 moved" % section)
        self.assertEqual(before["physics_inputs"]["preroll_source"], "profile")
        self.assertEqual(after["physics_inputs"]["preroll_source"], "override",
                         "the fact that an override happened has to be visible")
        self.assertEqual({k: v for k, v in before["physics_inputs"].items() if k != "preroll_source"},
                         {k: v for k, v in after["physics_inputs"].items() if k != "preroll_source"})
        self.assertNotIn("preroll", before["operators"][0]["params"])
        self.assertEqual(after["operators"][0]["params"]["preroll"], "0,0")


class DeterminismTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.model_path = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
        cls.motion = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.vmd")
        cls.profile = os.path.join(TMP, "preroll-profile.json")
        os.makedirs(TMP, exist_ok=True)
        with open(PROFILE, encoding="utf-8") as handle:
            document = json.load(handle)
        document["preroll"] = {"blend_steps": 20, "hold_steps": 200}
        with open(cls.profile, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(document, handle, ensure_ascii=False, indent=2)
        cls.first = bake("determinism-a", cls.model_path, cls.motion, preroll=PREROLL, end=FIXTURE_END)
        cls.second = bake("determinism-b", cls.model_path, cls.motion, preroll=PREROLL, end=FIXTURE_END)

    def test_two_runs_write_the_same_bytes_and_the_same_manifest(self):
        self.assertEqual(sha256_of(self.first["vmd"]), sha256_of(self.second["vmd"]))
        left = os.path.join(self.first["dir"], "manifest.json")
        right = os.path.join(self.second["dir"], "manifest.json")
        with open(left, "rb") as a, open(right, "rb") as b:
            self.assertEqual(a.read(), b.read(), "the manifests of the same input are not bit for bit identical")

    def probe(self, *extra):
        out = os.path.join(TMP, "eval-probe.json")
        proc = run_mmdm("eval_probe", "--model", self.model_path, "--motion", self.motion,
                        "--profile", self.profile, "--frames", str(FIXTURE_END + 1), "--start", "0",
                        "--output", out, *extra)
        return proc, (proc.stdout or "") + (proc.stderr or "")

    def test_a_rewind_replays_the_preroll_bit_for_bit(self):
        proc, text = self.probe()
        self.assertEqual(proc.returncode, 0, text)
        line = [item for item in text.splitlines() if "same stepper, bit-identical after rewind" in item]
        self.assertTrue(line, "eval_probe did not report the 'same stepper, bit-identical after rewind' line:\n%s" % text)
        self.assertTrue(line[0].startswith("[OK]"), line[0])
        self.assertIn("differing=0", line[0], line[0])
        self.assertIn("rewound=yes", line[0], "re-running the same span of frames did not trigger a world rebuild, so this one is vacuous: %s" % line[0])
        print("[T75] rewind rebuild: %s" % line[0])

    def test_the_rewind_comparison_is_not_vacuous(self):
        proc, text = self.probe("--shift_compare", "1")
        self.assertNotEqual(proc.returncode, 0, "the comparison shifted by one frame was green anyway:\n%s" % text)
        self.assertIn("differing=", text)


class PrerollOverrideTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.model_path = os.path.join(ROOT, "assets", "fixtures", "chain-pinned.pmx")
        cls.motion = os.path.join(ROOT, "assets", "fixtures", "chain-pinned.vmd")

    def bake_with(self, preroll, tag):
        directory = workdir(tag)
        return run_mmdm("bake", "--model", self.model_path, "--motion", self.motion, "--output-dir", directory,
                        "--start", "0", "--end", "10", "--physics", "on", "--profile", PROFILE,
                        "--substeps", str(SUBSTEPS), "--preroll", preroll)

    SHAPE_BAD = ("20,", ",20", "a,b", "1 2,3")
    MEANING_BAD = ("20", "1,2,3", "-1,3")

    def test_values_of_the_wrong_shape_are_refused_by_the_declaration(self):
        for bad in self.SHAPE_BAD:
            with self.subTest(preroll=bad):
                proc = self.bake_with(bad, "shape-" + bad.replace(",", "_").replace(" ", "_"))
                text = (proc.stdout or "") + (proc.stderr or "")
                self.assertEqual(proc.returncode, 2, "--preroll %r was accepted anyway:\n%s" % (bad, text))
                self.assertIn("--preroll", text, text)
                self.assertIn("integers separated by commas", text, text)

    def test_values_whose_shape_is_right_are_still_refused_by_name(self):
        for bad in self.MEANING_BAD:
            with self.subTest(preroll=bad):
                proc = self.bake_with(bad, "bad-" + bad.replace(",", "_").replace("-", "m"))
                text = (proc.stdout or "") + (proc.stderr or "")
                self.assertEqual(proc.returncode, 1, "--preroll %r was accepted anyway:\n%s" % (bad, text))
                self.assertIn("--preroll expects <blend_steps>,<hold_steps>", text, text)

    def test_it_needs_physics_on(self):
        directory = workdir("refused-off")
        proc = run_mmdm("bake", "--model", self.model_path, "--motion", self.motion, "--output-dir", directory,
                        "--start", "0", "--end", "10", "--physics", "off", "--profile", PROFILE,
                        "--preroll", PREROLL)
        text = (proc.stdout or "") + (proc.stderr or "")
        self.assertEqual(proc.returncode, 2, text)
        self.assertIn("--preroll", text)
        self.assertIn("no effect", text)

    # 实用上限是两段之和（kMaxPracticalPrerollSteps）：实测约 0.25 ms/步，十万步约 25 秒，已记录用法不超过 250 步。
    PREROLL_PRACTICAL_LIMIT = 100000

    def test_an_impractically_long_preroll_is_refused_by_name(self):
        limit = self.PREROLL_PRACTICAL_LIMIT
        over = self.bake_with("%d,%d" % (limit + 1, 0), "over-limit")
        over_text = (over.stdout or "") + (over.stderr or "")
        self.assertEqual(1, over.returncode, "a --preroll over the limit was accepted anyway:\n%s" % over_text)
        self.assertIn("--preroll %d,0 asks for %d physics steps" % (limit + 1, limit + 1), over_text, over_text)
        self.assertIn("beyond the practical limit of %d" % limit, over_text, over_text)
        self.assertIn("no recorded use here exceeds 250", over_text, over_text)
        self.assertFalse(os.path.isfile(os.path.join(TMP, "over-limit", "manifest.json")),
                         "the call over the limit was refused, yet it still built a world / wrote a manifest")
        print("[T75] preroll limit: %s" % [line for line in over_text.splitlines() if "[FAIL]" in line][0][:200])

        at_limit = self.bake_with("%d,%d" % (limit - 1, 1), "at-limit")
        at_text = (at_limit.stdout or "") + (at_limit.stderr or "")
        self.assertEqual(0, at_limit.returncode, "a --preroll exactly at the limit was refused:\n%s" % at_text)
        with open(os.path.join(TMP, "at-limit", "manifest.json"), encoding="utf-8") as handle:
            manifest = json.load(handle)
        self.assertEqual(manifest["settling"]["steps"], limit,
                         "the call that is exactly at the limit did not really run the whole way (the limit criterion and the bookkeeping disagree)")

        one_below = self.bake_with("%d,%d" % (limit, 0), "one-below")
        self.assertEqual(0, one_below.returncode, (one_below.stdout or "") + (one_below.stderr or ""))

    def test_the_override_really_reaches_the_world(self):
        zero = self.bake_with("0,0", "reach-zero")
        full = self.bake_with(PREROLL, "reach-full")
        self.assertEqual(zero.returncode, 0, zero.stdout + zero.stderr)
        self.assertEqual(full.returncode, 0, full.stdout + full.stderr)
        zero_sha = sha256_of(os.path.join(TMP, "reach-zero", "chain-pinned_baked.vmd"))
        full_sha = sha256_of(os.path.join(TMP, "reach-full", "chain-pinned_baked.vmd"))
        self.assertNotEqual(zero_sha, full_sha, "the products with the preroll on and off are bit for bit identical => the override never entered the world")
        with open(os.path.join(TMP, "reach-full", "manifest.json"), encoding="utf-8") as handle:
            manifest = json.load(handle)
        self.assertEqual(manifest["settling"]["steps"], PREROLL_STEPS)


if __name__ == "__main__":
    unittest.main(verbosity=2)
