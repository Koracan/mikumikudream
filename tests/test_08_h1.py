#!/usr/bin/env python3
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
TMP = os.path.join(ROOT, "build", "test-tmp", "t08-h1")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join("assets", "fixtures", "single-body-drop.pmx")
MOTION = os.path.join("assets", "fixtures", "single-body-drop.vmd")
START, END = 0, 30
CRITERIA = ["finite_samples", "displacement_bounded", "velocity_bounded", "energy_bounded",
            "final_velocity_converged", "penetration_bounded", "penetration_not_persistent"]


def run_mmdm(*argv, cwd=None, timeout=600):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=cwd or ROOT)


def bake(out_dir, motion=MOTION, end=END, ground_truth=None):
    # 重锚（默认预滚打开）：这一族的每一个数都量的是"球在可见范围里落下、落地、穿透"这件事 ——
    # 判据本身（H1 的七条）与 H1 的阈值控制用例（把阈值压低/抬高必须让某一条判红）都靠它。
    # 预滚开着时世界在起始帧之前就沉下来了（混合 20 + 保持 200 步），球在第 0 帧之前已经落地：
    # 实测这一跑 max_speed 0.84013179、max_penetration_depth 2.235e-08、最长连续穿透 0 帧，
    # 于是 --velocity-limit 1（0.84 <= 1 ⇒ PASS）与 --penetration-limit 0.01（2.2e-08 <= 0.01 ⇒ PASS）
    # 都不再判红，控制用例失去了被控的对象。所以这里显式 0 + 0：球从起始帧姿态、零速度起跑，
    # 落下与穿透就发生在可见范围里 —— 那是关闭预滚的世界种子，也是这些数的定义域。
    os.makedirs(out_dir, exist_ok=True)
    argv = [MMDM, "bake", "--model", MODEL, "--output-dir", out_dir, "--profile", "stable",
            "--substeps", "2", "--preroll", "0,0", "--start", str(START), "--end", str(end)]
    if motion:
        argv += ["--motion", motion]
    if ground_truth:
        argv += ["--ground-truth", ground_truth]
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=600, cwd=ROOT)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    return os.path.join(out_dir, "manifest.json"), os.path.join(out_dir, "single-body-drop_baked.vmd")


def report(manifest, *extra, cwd=None):
    proc = run_mmdm("report", "--artifacts", manifest, "--format", "json", *extra, cwd=cwd)
    document = None
    if proc.stdout.strip():
        try:
            document = json.loads(proc.stdout.strip().splitlines()[-1])
        except ValueError:
            document = None
    return proc, document


class H1FromProductsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.path.isdir(TMP):
            shutil.rmtree(TMP)
        os.makedirs(TMP)
        cls.moving_dir = os.path.join(TMP, "moving")
        cls.moving_manifest, cls.moving_vmd = bake(cls.moving_dir)
        cls.rest_dir = os.path.join(TMP, "rest")
        cls.rest_manifest, cls.rest_vmd = bake(cls.rest_dir, motion=None, end=40)
        _, cls.moving = report(cls.moving_manifest)
        _, cls.rest = report(cls.rest_manifest)

    def test_pipeline_case_passes_with_seven_criteria(self):
        self.assertEqual(self.moving["h1"]["verdict"], "PASS", self.moving["h1"])
        self.assertEqual(self.moving["h1"]["schema"], "mmdm.h1/1")
        self.assertEqual([c["id"] for c in self.moving["h1"]["criteria"]], CRITERIA)
        self.assertTrue(all(c["verdict"] == "PASS" for c in self.moving["h1"]["criteria"]))
        self.assertEqual(self.moving["h1"]["source"], "fk_replay_of_baked_vmd")

    def test_no_non_finite_samples(self):
        self.assertEqual(self.moving["h1"]["non_finite_components"], 0)
        self.assertEqual(self.moving["h1"]["stats"]["max_speed"] > 0, True)

    def test_the_dropping_prototype_really_stops(self):
        stats = self.rest["h1"]["stats"]
        self.assertLess(stats["final_segment_max_speed"], 1e-3, stats)
        self.assertAlmostEqual(stats["final_segment_max_speed"], stats["final_segment_peak_absolute_speed"], places=9)
        self.assertLess(stats["final_segment_max_kinetic_energy"], 1e-6, stats)

    def test_the_moving_rig_is_reported_in_both_frames_of_reference(self):
        stats = self.moving["h1"]["stats"]
        self.assertLess(stats["final_segment_max_speed"], 0.5, stats)
        self.assertGreater(stats["final_segment_peak_absolute_speed"], 0.5, stats)
        self.assertGreater(stats["max_rig_relative_speed"], 0.0)

    def test_penetration_matches_an_independent_geometric_recomputation(self):
        bones = os.path.join(TMP, "bones.jsonl")
        proc = run_mmdm("dump_bones", "--model", MODEL, "--motion", self.moving_vmd,
                        "--start", str(START), "--end", str(END), "--output", bones, "--format", "json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        by_frame = {}
        with open(bones, "r", encoding="utf-8") as handle:
            for line in handle:
                sample = json.loads(line)
                by_frame.setdefault(sample["frame"], {})[sample["bone"]] = sample["m"]
        worst = 0.0
        for frame, bones_in_frame in by_frame.items():
            ball = bones_in_frame["落下物"]
            ground = bones_in_frame["地面"]
            depth = (ball[7] - ground[7]) - 0.2
            if depth < 0:
                worst = max(worst, -depth)
        measured = self.moving["h1"]["stats"]["max_penetration_depth"]
        self.assertAlmostEqual(measured, worst, delta=1e-3, msg="report=%.6f geometry=%.6f" % (measured, worst))

    def test_the_two_sources_of_world_matrices_agree(self):
        bones = os.path.join(TMP, "bones.jsonl")
        run_mmdm("dump_bones", "--model", MODEL, "--motion", self.moving_vmd, "--start", str(START),
                 "--end", str(END), "--output", bones, "--format", "json")
        proc, document = report(self.moving_manifest, "--samples", bones)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(document["h1"]["source"], "samples_jsonl")
        for key in ("max_speed", "max_displacement", "max_penetration_depth", "final_segment_max_speed"):
            self.assertAlmostEqual(document["h1"]["stats"][key], self.moving["h1"]["stats"][key], places=5,
                                   msg=key)

    def test_report_written_to_a_file_matches_stdout(self):
        out = os.path.join(TMP, "report.json")
        proc, document = report(self.moving_manifest, "--output", out)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        with open(out, "r", encoding="utf-8") as handle:
            written = json.load(handle)
        self.assertEqual(written, document)

    def test_text_mode_explains_the_frame_of_reference(self):
        proc = run_mmdm("report", "--artifacts", self.moving_manifest)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("H1 frame of reference", proc.stdout)
        self.assertIn("RELATIVE to the root bone", proc.stdout)
        self.assertIn("ADR-0001", proc.stdout)
        self.assertIn("not an instability", proc.stdout)
        self.assertIn("Absolute peak in the last 25% of frames = ", proc.stdout)
        self.assertIn("--absolute-speed 1", proc.stdout)
        stats = self.moving["h1"]["stats"]
        printed = re.search(r"Absolute peak in the last 25% of frames = ([0-9.eE+\-]+)", proc.stdout)
        self.assertIsNotNone(printed, proc.stdout)
        self.assertEqual(float(printed.group(1)), stats["final_segment_peak_absolute_speed"])
        self.assertLess(stats["final_segment_max_speed"], 0.5, stats)
        self.assertGreater(stats["final_segment_peak_absolute_speed"], 0.5, stats)
        absolute = run_mmdm("report", "--artifacts", self.moving_manifest, "--absolute-speed", "1")
        self.assertEqual(absolute.returncode, 1, absolute.stdout)
        self.assertIn("--absolute-speed 1 is on, so the tail is judged on the ABSOLUTE speed", absolute.stdout)
        _, absolute_document = report(self.moving_manifest, "--absolute-speed", "1")
        criterion = [c for c in absolute_document["h1"]["criteria"] if c["id"] == "final_velocity_converged"][0]
        self.assertEqual(criterion["verdict"], "FAIL")
        self.assertAlmostEqual(criterion["observed"], stats["final_segment_peak_absolute_speed"], places=9)

    def test_the_rig_relative_arithmetic_fact_is_recorded(self):
        notes = " ".join(self.moving["h1"]["notes"])
        self.assertIn("ABSOLUTELY static in the world", notes)
        self.assertIn("exactly equal to the root bone", notes)
        self.assertIn("cannot", notes)
        proc = run_mmdm("report", "--artifacts", self.moving_manifest)
        self.assertIn("ABSOLUTELY static in the world", proc.stdout)

    def test_text_mode_says_not_executed_for_h2(self):
        proc = run_mmdm("report", "--artifacts", self.moving_manifest)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("H1 PASS", proc.stdout)
        self.assertIn("H2: not executed", proc.stdout)
        self.assertIn("NOT_EXECUTED", proc.stdout)
        self.assertNotIn("H2 PASS", proc.stdout)


class H1ThresholdControlsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.dir = os.path.join(TMP, "moving")
        cls.manifest = os.path.join(cls.dir, "manifest.json")
        if not os.path.isfile(cls.manifest):
            bake(cls.dir)
        _, cls.good = report(cls.manifest)

    def check(self, args, criterion):
        proc, document = report(self.manifest, *args)
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertEqual(document["h1"]["verdict"], "FAIL")
        failed = [c["id"] for c in document["h1"]["criteria"] if c["verdict"] == "FAIL"]
        self.assertIn(criterion, failed, failed)
        return document

    def test_converge_limit(self):
        good = report(self.manifest, "--converge-limit", "0.6")[1]
        stats = good["h1"]["stats"]
        self.assertLess(stats["final_segment_max_speed"], 0.6, stats)
        self.assertGreater(stats["final_segment_peak_absolute_speed"], 0.6, stats)
        criterion = [c for c in good["h1"]["criteria"] if c["id"] == "final_velocity_converged"][0]
        self.assertEqual(criterion["verdict"], "PASS", criterion)
        self.check(["--converge-limit", "0.6", "--absolute-speed", "1"], "final_velocity_converged")
        self.check(["--converge-limit", "0.0001"], "final_velocity_converged")

    def test_absolute_speed_judgement_fails_where_the_rig_relative_one_passes(self):
        document = self.check(["--absolute-speed", "1"], "final_velocity_converged")
        stats = document["h1"]["stats"]
        self.assertGreater(stats["final_segment_max_speed"], 0.5)

    def test_velocity_limit(self):
        self.check(["--velocity-limit", "1"], "velocity_bounded")

    def test_displacement_limit(self):
        self.check(["--displacement-limit", "0.5"], "displacement_bounded")

    def test_penetration_limit(self):
        self.check(["--penetration-limit", "0.01"], "penetration_bounded")

    def test_persistent_penetration(self):
        stats = self.good["h1"]["stats"]
        self.assertLess(stats["max_penetration_depth"], 0.05, stats)
        self.assertEqual(stats["max_persistent_penetration_frames"], 0, stats)
        document = self.check(["--penetration-tolerance", "0.001", "--persistent-frames", "1"],
                              "penetration_not_persistent")
        persistent = document["h1"]["stats"]["max_persistent_penetration_frames"]
        # 重锚（新契约：每一个可见帧都推进 N 个子步，起始帧也是）：帧 0 是它自己那 N 个子步之后的输出，
        # 所以第一个采样帧上球已经在下落、落地比旧语义早一帧，超过容差的接触窗因此从 3 帧缩到 2 帧。
        # 实测（改后）：max_penetration_depth=%g、最长连续穿透（默认口径）=0 帧。若物理或样机变了就重标定。
        self.assertEqual(persistent, 2,
                         "expected 2 frames once the start frame advances its own substeps: the ball is already "
                         "falling when frame 0 is sampled, so it reaches the ground one frame earlier and the "
                         "above-tolerance contact window shrinks from the 3 frames measured while the start frame "
                         "advanced nothing (measured max_penetration_depth=%g); if the physics or the fixture "
                         "changed, recalibrate" % stats["max_penetration_depth"])

    def test_thresholds_are_visible_in_the_report(self):
        for criterion in self.good["h1"]["criteria"]:
            self.assertIn("limit", criterion, criterion)
            self.assertIn("rule", criterion, criterion)
            self.assertNotEqual(criterion["rule"], "")


class H1NonFiniteControlTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.dir = os.path.join(TMP, "moving")
        cls.manifest = os.path.join(cls.dir, "manifest.json")
        if not os.path.isfile(cls.manifest):
            bake(cls.dir)
        cls.bones = os.path.join(TMP, "bones.jsonl")
        run_mmdm("dump_bones", "--model", MODEL, "--motion", os.path.join(cls.dir, "single-body-drop_baked.vmd"),
                 "--start", str(START), "--end", str(END), "--output", cls.bones, "--format", "json")
        cls.bad = os.path.join(TMP, "bones-inf.jsonl")
        with open(cls.bones, "r", encoding="utf-8") as source, open(cls.bad, "w", encoding="utf-8",
                                                                   newline="\n") as target:
            for index, line in enumerate(source):
                sample = json.loads(line)
                if index == 0:
                    sample["m"][7] = 1e39
                target.write(json.dumps(sample, ensure_ascii=False, separators=(",", ":")) + "\n")

    def test_the_inf_sample_is_counted_and_fails_the_criterion(self):
        proc, document = report(self.manifest, "--samples", self.bad)
        self.assertEqual(proc.returncode, 1, proc.stdout)
        self.assertEqual(document["h1"]["verdict"], "FAIL")
        self.assertGreaterEqual(document["h1"]["non_finite_components"], 1)
        finite = [c for c in document["h1"]["criteria"] if c["id"] == "finite_samples"][0]
        self.assertEqual(finite["verdict"], "FAIL")
        self.assertEqual(finite["observed_is_finite"], True)
        self.assertIs(document["h1"]["stats_usable"], False)
        self.assertEqual(document["h1"]["stats"]["max_displacement"] is not None, True)
        self.assertTrue(any("non-finite" in note for note in document["h1"]["notes"]), document["h1"]["notes"])

    def test_the_unmodified_samples_still_pass(self):
        proc, document = report(self.manifest, "--samples", self.bones)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(document["h1"]["non_finite_components"], 0)
        self.assertEqual(document["h1"]["verdict"], "PASS")


class H1ModeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.dir = os.path.join(TMP, "moving")
        cls.manifest = os.path.join(cls.dir, "manifest.json")
        if not os.path.isfile(cls.manifest):
            bake(cls.dir)
        cls.bones = os.path.join(TMP, "mode-samples.jsonl")
        run_mmdm("dump_bones", "--model", MODEL, "--motion", os.path.join(cls.dir, "single-body-drop_baked.vmd"),
                 "--start", str(START), "--end", str(END), "--output", cls.bones, "--format", "json")
        cls.never_stops = os.path.join(TMP, "mode-never-stops.jsonl")
        with open(cls.bones, "r", encoding="utf-8") as source, open(cls.never_stops, "w", encoding="utf-8",
                                                                  newline="\n") as target:
            for line in source:
                sample = json.loads(line)
                if sample["bone"] == "落下物":
                    sample["m"][7] += 0.05 * sample["frame"]
                target.write(json.dumps(sample, ensure_ascii=False, separators=(",", ":")) + "\n")
        cls.over_limit = os.path.join(TMP, "mode-over-limit.jsonl")
        with open(cls.bones, "r", encoding="utf-8") as source, open(cls.over_limit, "w", encoding="utf-8",
                                                                   newline="\n") as target:
            for line in source:
                sample = json.loads(line)
                if sample["frame"] == 5:
                    sample["m"][3] += 50.0
                target.write(json.dumps(sample, ensure_ascii=False, separators=(",", ":")) + "\n")

    def test_stability_is_the_default_and_judges_all_seven(self):
        _, by_default = report(self.manifest, "--samples", self.never_stops)
        _, explicit = report(self.manifest, "--samples", self.never_stops, "--h1-mode", "stability")
        self.assertEqual(explicit, by_default, "the default has to be stability (the already accepted numbers must not move)")
        self.assertEqual(by_default["h1"]["mode"], "stability")
        self.assertEqual(by_default["h1"]["verdict"], "FAIL")
        self.assertEqual(len(by_default["h1"]["criteria"]), 7)
        self.assertTrue(all(c["applicable"] for c in by_default["h1"]["criteria"]))
        self.assertEqual([c["id"] for c in by_default["h1"]["criteria"] if c["verdict"] == "FAIL"],
                         ["final_velocity_converged"])
        self.assertGreater(by_default["h1"]["stats"]["final_segment_max_speed"], 0.5)

    def test_replay_excludes_only_the_two_stability_criteria(self):
        stability_proc, stability = report(self.manifest, "--samples", self.never_stops)
        self.assertEqual(stability_proc.returncode, 1)
        proc, replay = report(self.manifest, "--samples", self.never_stops, "--h1-mode", "replay")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(replay["h1"]["mode"], "replay")
        self.assertEqual(replay["h1"]["verdict"], "PASS")
        by_id = {c["id"]: c for c in replay["h1"]["criteria"]}
        for criterion_id in ("final_velocity_converged", "penetration_not_persistent"):
            criterion = by_id[criterion_id]
            self.assertEqual(criterion["verdict"], "NOT_APPLICABLE", criterion)
            self.assertIs(criterion["applicable"], False, criterion)
            self.assertNotEqual(criterion["excluded_reason"], "", criterion)
            self.assertIn("stability", criterion["excluded_reason"])
            self.assertIn("No threshold was widened", criterion["excluded_reason"])
            self.assertEqual(criterion["observed"],
                             [c for c in stability["h1"]["criteria"] if c["id"] == criterion_id][0]["observed"])
        for criterion_id in ("finite_samples", "displacement_bounded", "velocity_bounded", "energy_bounded",
                             "penetration_bounded"):
            self.assertEqual(by_id[criterion_id]["verdict"], "PASS", by_id[criterion_id])
            self.assertIs(by_id[criterion_id]["applicable"], True)
            self.assertEqual(by_id[criterion_id]["limit"],
                             [c for c in stability["h1"]["criteria"] if c["id"] == criterion_id][0]["limit"])

    def test_replay_does_not_let_the_other_five_through(self):
        proc, document = report(self.manifest, "--samples", self.over_limit, "--h1-mode", "replay")
        self.assertEqual(proc.returncode, 1, proc.stdout)
        self.assertEqual(document["h1"]["verdict"], "FAIL")
        failed = [c["id"] for c in document["h1"]["criteria"] if c["verdict"] == "FAIL"]
        self.assertIn("displacement_bounded", failed, failed)
        self.assertIn("velocity_bounded", failed, failed)
        proc, document = report(self.manifest, "--h1-mode", "replay", "--velocity-limit", "1")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("velocity_bounded", [c["id"] for c in document["h1"]["criteria"] if c["verdict"] == "FAIL"])

    def test_text_mode_marks_the_excluded_criteria(self):
        proc = run_mmdm("report", "--artifacts", self.manifest, "--samples", self.never_stops, "--h1-mode", "replay")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("H1 mode: replay", proc.stdout)
        self.assertIn("[----] H1 criterion final_velocity_converged: NOT_APPLICABLE", proc.stdout)
        self.assertIn("[----] H1 criterion penetration_not_persistent: NOT_APPLICABLE", proc.stdout)
        self.assertIn("not judged in this mode", proc.stdout)
        self.assertIn("2 not judged in mode ", proc.stdout)
        for criterion_id in ("final_velocity_converged", "penetration_not_persistent"):
            self.assertNotIn("H1 criterion %s: PASS" % criterion_id, proc.stdout)
            self.assertNotIn("H1 criterion %s: FAIL" % criterion_id, proc.stdout)

    def test_a_bad_mode_is_rejected(self):
        proc = run_mmdm("report", "--artifacts", self.manifest, "--h1-mode", "sideways")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("--h1-mode expects", proc.stderr or proc.stdout)

    def test_degenerate_shapes_are_counted_and_named(self):
        _, document = report(self.manifest)
        self.assertEqual(document["h1"]["stats"]["degenerate_body_count"], 0)
        self.assertEqual(document["h1"]["degenerate_shapes"], [])
        self.assertEqual(document["h1"]["stats"]["max_persistent_penetration_frames_non_degenerate"],
                         document["h1"]["stats"]["max_persistent_penetration_frames"])


REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if os.path.dirname(os.path.abspath(__file__)) not in sys.path:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fixture_bytes as fb  # noqa: E402


DEGENERATE_MODEL = os.path.join(FIXTURES, "degenerate-clamp.pmx")
DEGENERATE_MOTION = os.path.join(FIXTURES, "degenerate-clamp.vmd")
DEGENERATE_PLATE = "薄板"
DEGENERATE_SPHERE = "貫通球"
DEGENERATE_TMP = os.path.join(ROOT, "build", "test-tmp", "t55-degenerate")


def bake_sample(out_dir, model, motion, end=END):
    os.makedirs(out_dir, exist_ok=True)
    argv = [MMDM, "bake", "--model", model, "--output-dir", out_dir, "--profile", "stable",
            "--substeps", "2", "--start", str(START), "--end", str(end)]
    if motion:
        argv += ["--motion", motion]
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=600, cwd=ROOT)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    stem = os.path.splitext(os.path.basename(model))[0]
    return os.path.join(out_dir, "manifest.json"), os.path.join(out_dir, stem + "_baked.vmd")


class H1DegenerateClampSampleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = os.path.join(DEGENERATE_TMP, "sample")
        cls.manifest, cls.vmd = bake_sample(cls.dir, DEGENERATE_MODEL, DEGENERATE_MOTION)
        _, cls.report = report(cls.manifest)

    def assert_the_longest_run_is_the_degenerate_pair(self, document):
        h1 = document["h1"]
        pairs = h1["penetration_pairs"]
        self.assertTrue(pairs, "not a single penetration was counted on this sample: the bookkeeping of H1 never ran")
        longest = max(pairs, key=lambda pair: pair["max_run"])
        runs = [pair["max_run"] for pair in pairs]
        self.assertEqual({DEGENERATE_PLATE, DEGENERATE_SPHERE}, {longest["a"], longest["b"]},
                         "the longest persistent penetration pair is not the zero-thickness box <-> sphere: %r"
                         % (longest,))
        self.assertGreaterEqual(longest["max_run"], 20, longest)
        self.assertIs(longest["degenerate"], True,
                      "the longest pair was not flagged as a degenerate shape: %r" % (longest,))
        self.assertTrue(any("zero thickness" in reason for reason in longest["degenerate_reasons"]),
                        longest)
        self.assertEqual(1, runs.count(longest["max_run"]),
                         "the longest penetration run is tied: the named pair is not well defined %r" % (runs,))
        self.assertEqual(longest["max_run"], h1["stats"]["max_persistent_penetration_frames"])
        self.assertLessEqual(h1["stats"]["max_persistent_penetration_frames_non_degenerate"],
                             longest["max_run"])

    def test_the_zero_thickness_box_is_named_as_a_degenerate_shape(self):
        h1 = self.report["h1"]
        self.assertEqual(1, h1["stats"]["degenerate_body_count"], h1["degenerate_shapes"])
        shapes = h1["degenerate_shapes"]
        self.assertEqual([(DEGENERATE_PLATE, "box")], [(s["body"], s["shape"]) for s in shapes], shapes)
        self.assertIn("zero thickness", shapes[0]["reason"])

    def test_the_longest_persistent_pair_is_named_and_is_the_degenerate_one(self):
        self.assert_the_longest_run_is_the_degenerate_pair(self.report)

    def test_the_persistence_criterion_really_bites_on_this_sample(self):
        h1 = self.report["h1"]
        criteria = {c["id"]: c for c in h1["criteria"]}
        self.assertEqual("FAIL", criteria["penetration_not_persistent"]["verdict"],
                         criteria["penetration_not_persistent"])
        self.assertGreater(criteria["penetration_not_persistent"]["observed"], 10)
        self.assertEqual("FAIL", h1["verdict"])
        self.assertEqual(0, h1["stats"]["max_persistent_penetration_frames_non_degenerate"], h1["stats"])

    def test_the_text_report_names_it_too(self):
        proc = run_mmdm("report", "--artifacts", self.manifest)
        self.assertEqual(proc.returncode, 1, proc.stdout)
        self.assertIn("degenerate collision shapes", proc.stdout)
        self.assertIn(DEGENERATE_PLATE, proc.stdout)
        self.assertIn("H1 penetration run: " + DEGENERATE_PLATE + " <-> " + DEGENERATE_SPHERE,
                      proc.stdout)

    def test_reverse_proof_non_degenerate_box_the_judgement_goes_red(self):
        with open(DEGENERATE_MODEL, "rb") as handle:
            original = handle.read()
        with tempfile.TemporaryDirectory() as tmp:
            mutated_bytes = fb.patched_body_floats(original, [(DEGENERATE_PLATE, "size[2]", 0.05)])
            self.assertNotEqual(mutated_bytes, original, "the copy was not modified -- this counter-evidence tested nothing")
            mutated = os.path.join(tmp, "degenerate-clamp-not-degenerate.pmx")
            with open(mutated, "wb") as handle:
                handle.write(mutated_bytes)
            manifest, _vmd = bake_sample(os.path.join(DEGENERATE_TMP, "not-degenerate"), mutated,
                                         DEGENERATE_MOTION)
            _proc, document = report(manifest)
            print("[t08] counter-proof (薄板 z half-extent 0.0 -> 0.05): degenerate_shapes = %r"
                  % (document["h1"]["degenerate_shapes"],))
            self.assertEqual([], document["h1"]["degenerate_shapes"],
                             "the box was made thicker and it is still flagged as a degenerate shape")
            with self.assertRaises(AssertionError):
                self.assert_the_longest_run_is_the_degenerate_pair(document)


if __name__ == "__main__":
    unittest.main()
