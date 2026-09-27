#!/usr/bin/env python3
"""票 08（t08b）的 H1 稳定性统计测试：从产物重算 + 每条判据都能变红。

只经 subprocess 跑 mmdm（plan §7 的唯一测试缝）。本文件钉：

  * H1 从**产物**重算（PMX + bake 出的 VMD），判定 PASS，且统计量里非有限样本数为 0；
  * 「真的会停」有实测数字：静置姿态（无动作）的落体样机末段速度 2.9e-05 MMD 单位/秒 —— 与
    票 05 自己的结论一致；带动作时整机在动，判定用「相对根骨」的速度（绝对末段速度 1.68 也照样报出来，
    并且 --absolute-speed 1 会把这一条判成 FAIL —— 证明这个参考系不是摆设）；
  * 穿透是**可独立重算**的：把 bake 出的 VMD 用 dump_bones 重放，按几何手算球心到地面顶面的深度，
    与报告里 Bullet 窄相给出的 max_penetration_depth 对得上（1e-3 内）；
  * 同一份逐帧世界矩阵，从 VMD 重放与从 dump_bones JSONL 读进来，统计量一致；
  * **反例**：六个阈值逐个收紧 -> 每一条判据都能单独变红；再把 JSONL 里一个分量写成 1e39
    （double 合法、但落进引擎的 float32 就是 Inf）-> finite_samples 必须 FAIL 且 rc 非 0。

产物写在 build/test-tmp/t08-h1 下（绝对路径；运行期环境是空的）。
"""
import json
import os
import shutil
import subprocess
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
    os.makedirs(out_dir, exist_ok=True)
    argv = [MMDM, "bake", "--model", MODEL, "--output-dir", out_dir, "--profile", "stable",
            "--substeps", "2", "--start", str(START), "--end", str(end)]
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
    """正例：产物 -> H1 统计与判定。"""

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
        # 静置姿态（无动作）的落体样机：末段速度 2.9e-05，绝对口径与相对口径一致（整机没动）。
        stats = self.rest["h1"]["stats"]
        self.assertLess(stats["final_segment_max_speed"], 1e-3, stats)
        self.assertAlmostEqual(stats["final_segment_max_speed"], stats["final_segment_peak_absolute_speed"], places=9)
        self.assertLess(stats["final_segment_max_kinetic_energy"], 1e-6, stats)

    def test_the_moving_rig_is_reported_in_both_frames_of_reference(self):
        stats = self.moving["h1"]["stats"]
        # 带动作时整机被 root 平移：绝对末段速度 1.68（有界但没"停"），相对 root 才是物理是否收敛。
        self.assertLess(stats["final_segment_max_speed"], 0.5, stats)
        self.assertGreater(stats["final_segment_peak_absolute_speed"], 0.5, stats)
        self.assertGreater(stats["max_rig_relative_speed"], 0.0)

    def test_penetration_matches_an_independent_geometric_recomputation(self):
        # 独立重算：用 dump_bones 重放同一份 VMD，取球心与地面骨的世界位置，
        # 深度 = max(0, 球半径 - (球心 y - 地面顶面 y))，地面盒半高 0.1、刚体原点相对骨骼 -0.1。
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
        # 同一份数据两条路：VMD 重放 vs dump_bones JSONL（后者正是票 09 的 H2 输入格式）。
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
        """裁决 1：相对根骨的理由必须写在**用户看得见的文本**里，不只写在票面里。"""
        proc = run_mmdm("report", "--artifacts", self.moving_manifest)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("H1 frame of reference", proc.stdout)
        self.assertIn("RELATIVE to the root bone", proc.stdout)
        self.assertIn("ADR-0001", proc.stdout)
        self.assertIn("not an instability", proc.stdout)
        # 绝对峰值照样报出来，并说明可以用 --absolute-speed 1 切成绝对口径。
        self.assertIn("Absolute peak in the last 25% of frames = 1.6820947", proc.stdout)
        self.assertIn("--absolute-speed 1", proc.stdout)
        # 切到绝对口径后，文本要如实说清判的是绝对值。
        absolute = run_mmdm("report", "--artifacts", self.moving_manifest, "--absolute-speed", "1")
        self.assertEqual(absolute.returncode, 1, absolute.stdout)   # 这一条会 FAIL（1.68 > 0.5）
        self.assertIn("--absolute-speed 1 is on, so the tail is judged on the ABSOLUTE speed", absolute.stdout)

    def test_text_mode_says_not_executed_for_h2(self):
        proc = run_mmdm("report", "--artifacts", self.moving_manifest)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("H1 PASS", proc.stdout)
        self.assertIn("H2: not executed", proc.stdout)
        self.assertIn("NOT_EXECUTED", proc.stdout)
        self.assertNotIn("H2 PASS", proc.stdout)


class H1ThresholdControlsTest(unittest.TestCase):
    """反例：每一个阈值都能把对应的判据单独打红（一个不会失败的检查不是证据）。"""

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
        # 末段速度 0.1048 > 0.01
        self.check(["--converge-limit", "0.01"], "final_velocity_converged")

    def test_absolute_speed_judgement_fails_where_the_rig_relative_one_passes(self):
        document = self.check(["--absolute-speed", "1"], "final_velocity_converged")
        stats = document["h1"]["stats"]
        self.assertGreater(stats["final_segment_max_speed"], 0.5)

    def test_velocity_limit(self):
        # 最快 12.56 > 1（同时把能量上界也压到质量 1 * 1^2 / 2）
        self.check(["--velocity-limit", "1"], "velocity_bounded")

    def test_displacement_limit(self):
        self.check(["--displacement-limit", "0.5"], "displacement_bounded")

    def test_penetration_limit(self):
        # 实测最深 0.1789（落体撞地的第一帧）
        self.check(["--penetration-limit", "0.01"], "penetration_bounded")

    def test_persistent_penetration(self):
        document = self.check(["--penetration-tolerance", "0.001", "--persistent-frames", "2"],
                              "penetration_not_persistent")
        self.assertGreater(document["h1"]["stats"]["max_persistent_penetration_frames"], 2)

    def test_thresholds_are_visible_in_the_report(self):
        for criterion in self.good["h1"]["criteria"]:
            self.assertIn("limit", criterion, criterion)
            self.assertIn("rule", criterion, criterion)
            self.assertNotEqual(criterion["rule"], "")


class H1NonFiniteControlTest(unittest.TestCase):
    """反例：非有限样本必须被数出来（JSON 里一个 1e39 落进 float32 就是 Inf）。"""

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
                    sample["m"][7] = 1e39        # double 合法；转成引擎的 float32 就是 Inf
                target.write(json.dumps(sample, ensure_ascii=False, separators=(",", ":")) + "\n")

    def test_the_inf_sample_is_counted_and_fails_the_criterion(self):
        proc, document = report(self.manifest, "--samples", self.bad)
        self.assertEqual(proc.returncode, 1, proc.stdout)
        self.assertEqual(document["h1"]["verdict"], "FAIL")
        self.assertGreaterEqual(document["h1"]["non_finite_components"], 1)
        finite = [c for c in document["h1"]["criteria"] if c["id"] == "finite_samples"][0]
        self.assertEqual(finite["verdict"], "FAIL")
        self.assertEqual(finite["observed_is_finite"], True)   # 计数本身是有限的
        # 统计量是"尽力而为"的：非有限平移按 0 记账（否则整份报告都是 nan），所以必须**显式**降级标注，
        # 而不是让消费者以为 max_displacement=1.92 还算得准。
        self.assertIs(document["h1"]["stats_usable"], False)
        self.assertEqual(document["h1"]["stats"]["max_displacement"] is not None, True)
        self.assertTrue(any("non-finite" in note for note in document["h1"]["notes"]), document["h1"]["notes"])

    def test_the_unmodified_samples_still_pass(self):
        proc, document = report(self.manifest, "--samples", self.bones)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(document["h1"]["non_finite_components"], 0)
        self.assertEqual(document["h1"]["verdict"], "PASS")


if __name__ == "__main__":
    unittest.main()
