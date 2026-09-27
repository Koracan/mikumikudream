#!/usr/bin/env python3
"""票 08（t08b）的 H1 稳定性统计测试：从产物重算 + 每条判据都能变红。

只经 subprocess 跑 mmdm（plan §7 的唯一测试缝）。本文件钉：

  * H1 从**产物**重算（PMX + bake 出的 VMD），判定 PASS，且统计量里非有限样本数为 0；
  * 「真的会停」有实测数字：静置姿态（无动作）的落体样机末段速度 1.85e-05 MMD 单位/秒 —— 与
    票 05 自己的结论一致；带动作时整机在动（票 02 返工后是整机向上平移 0.7），判定用「相对根骨」的速度
    （绝对末段峰值 0.701074007 也照样报出来，并且 --absolute-speed 1 会把这一条判成 FAIL ——
    证明这个参考系不是摆设）；
  * 票 02（样机返工）后重新标定的数字：末段**相对**速度 18.8965 -> 7.23282785e-04（旧的
    --converge-limit 0.01 反例是被样机缺陷撑大的）、落地穿透 0.1789 -> 0.0251668841、最长连续穿透 3 -> 2 帧。
    这两条按"改数字但要说清为什么变"处理，并且尽量换成不变量/双向断言（见 H1ThresholdControlsTest）。
  * 穿透是**可独立重算**的：把 bake 出的 VMD 用 dump_bones 重放，按几何手算球心到地面顶面的深度，
    与报告里 Bullet 窄相给出的 max_penetration_depth 对得上（1e-3 内）；
  * 同一份逐帧世界矩阵，从 VMD 重放与从 dump_bones JSONL 读进来，统计量一致；
  * **反例**：六个阈值逐个收紧 -> 每一条判据都能单独变红；再把 JSONL 里一个分量写成 1e39
    （double 合法、但落进引擎的 float32 就是 Inf）-> finite_samples 必须 FAIL 且 rc 非 0。

产物写在 build/test-tmp/t08-h1 下（绝对路径；运行期环境是空的）。
"""
import json
import os
import re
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
        # 静置姿态（无动作）的落体样机：末段速度 1.85326513e-05，绝对口径与相对口径一致（整机没动）。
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
        # 绝对峰值照样报出来，并说明可以用 --absolute-speed 1 切成绝对口径。不写死数字：
        # 文本里的绝对峰值必须与同一份报告 JSON 的 stats 是同一个数（票 02 返工后它是 0.701074007）。
        self.assertIn("Absolute peak in the last 25% of frames = ", proc.stdout)
        self.assertIn("--absolute-speed 1", proc.stdout)
        stats = self.moving["h1"]["stats"]
        printed = re.search(r"Absolute peak in the last 25% of frames = ([0-9.eE+\-]+)", proc.stdout)
        self.assertIsNotNone(printed, proc.stdout)
        self.assertEqual(float(printed.group(1)), stats["final_segment_peak_absolute_speed"])
        # 两个口径必须夹住阈值：相对 7.2e-04 < 0.5 < 绝对 0.701 —— 这正是"参考系在做实事"的支点。
        self.assertLess(stats["final_segment_max_speed"], 0.5, stats)
        self.assertGreater(stats["final_segment_peak_absolute_speed"], 0.5, stats)
        # 切到绝对口径后，文本要如实说清判的是绝对值，而且判定用的数就是报出来那个绝对峰值。
        absolute = run_mmdm("report", "--artifacts", self.moving_manifest, "--absolute-speed", "1")
        self.assertEqual(absolute.returncode, 1, absolute.stdout)   # 这一条会 FAIL（绝对峰值 > 0.5）
        self.assertIn("--absolute-speed 1 is on, so the tail is judged on the ABSOLUTE speed", absolute.stdout)
        _, absolute_document = report(self.moving_manifest, "--absolute-speed", "1")
        criterion = [c for c in absolute_document["h1"]["criteria"] if c["id"] == "final_velocity_converged"][0]
        self.assertEqual(criterion["verdict"], "FAIL")
        self.assertAlmostEqual(criterion["observed"], stats["final_segment_peak_absolute_speed"], places=9)

    def test_the_rig_relative_arithmetic_fact_is_recorded(self):
        """票 02 提出的数学事实要记账（tech lead 裁定）：绝对静止的刚体，其相对速度恰好等于根骨速度。"""
        notes = " ".join(self.moving["h1"]["notes"])
        self.assertIn("ABSOLUTELY static in the world", notes)
        self.assertIn("exactly equal to the root bone", notes)
        self.assertIn("cannot", notes)   # "To verify that something is static in the world you cannot use ..."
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
        """(a) 按票 02 的 ① 重新标定（改数字，但把它换成双向断言）。

        旧反例是被样机缺陷撑大的：票 02 修前末段**相对**速度 18.8965（地面被冻住 + 30° 旋转把整机甩动），
        所以 --converge-limit 0.01 当时能判红；修后相对末段是 7.23282785e-04（低 2.6 万倍），0.01 不再判红 ——
        不是判据坏了，是缺陷没了。仍然"偏大"的量现在是**绝对**末段峰值 0.701074007（整机一起平移的速度），
        所以反例锚在它身上：同一个 limit（0.6，夹在 7.2e-04 与 0.701 之间）下相对口径必须 PASS、绝对口径
        必须 FAIL；再加一个真正低于相对观测值的 limit（1e-04 < 7.23e-04），证明相对口径下这条也仍然会红。
        """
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
        # 最快 8.97344023 > 1（同时把能量上界也压到质量 1 * 1^2 / 2）；票 02 返工前这个数是 12.5562644
        self.check(["--velocity-limit", "1"], "velocity_bounded")

    def test_displacement_limit(self):
        self.check(["--displacement-limit", "0.5"], "displacement_bounded")

    def test_penetration_limit(self):
        # 实测最深 0.0251668841（帧 3，落体落到迎面而来的平台上）；票 02 返工前是 0.178900912（帧 4）
        self.check(["--penetration-limit", "0.01"], "penetration_bounded")

    def test_persistent_penetration(self):
        """(a) 按票 02 的 ① 重新标定，并换成一对照的不变量（不是把上界放松）。

        票 02 修前：落地穿透 0.1789、最长连续穿透 3 帧（而且把样机自身的动作变成整机甩动）；修后平台迎上来、
        相对冲击更软 —— 落地穿透 0.0251668841、最长连续穿透 2 帧。旧反例要求 <= 2 才红，现在 2 <= 2 是绿的。
        判据的**定义**没变，所以这里改成断言容差与计数之间的关系（同一份产物，只动容差）：
          * 默认容差 0.05 > 最深穿透 0.0252 -> 一次都不该算"持续穿透"（计数必须恰好 0）；
          * 容差 0.001 < 最深穿透 -> 必须数得出来（计数 2）；
          * 再要求 <= 1 帧就是反例（观测 2 > 1）。
        """
        stats = self.good["h1"]["stats"]
        self.assertLess(stats["max_penetration_depth"], 0.05, stats)
        self.assertEqual(stats["max_persistent_penetration_frames"], 0, stats)
        document = self.check(["--penetration-tolerance", "0.001", "--persistent-frames", "1"],
                              "penetration_not_persistent")
        persistent = document["h1"]["stats"]["max_persistent_penetration_frames"]
        # 票 02 返工后的实测值（旧值 3）：它必须大于这里注入的限位 1，否则这一条就不是反例了。
        self.assertEqual(persistent, 2, "expected the reworked fixture's 2 frames; if the fixture changed, recalibrate")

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


class H1ModeTest(unittest.TestCase):
    """适用域（A1）：stability = 七条全判；replay = 那两条物理稳定性判据不判，但**绝不显示成 PASS**。

    "真实动作按定义不会停"这件事在本机用一份**注入的**样本复现（不依赖任何外部数据）：
    把落体样机烘出的 VMD 用 dump_bones 倒出来，再给「落下物」这根骨每帧加 0.05*f 的竖直漂移 ——
    相对根骨的速度在末段有 ~1.5 单位/秒（阈值 0.5），这就是"动画不会停"的最小复现。
    """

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
        # ① 永不停止的动画：落下物这根骨持续漂移（相对根骨的速度 ~1.5 单位/秒）。
        cls.never_stops = os.path.join(TMP, "mode-never-stops.jsonl")
        with open(cls.bones, "r", encoding="utf-8") as source, open(cls.never_stops, "w", encoding="utf-8",
                                                                  newline="\n") as target:
            for line in source:
                sample = json.loads(line)
                if sample["bone"] == "落下物":
                    sample["m"][7] += 0.05 * sample["frame"]
                target.write(json.dumps(sample, ensure_ascii=False, separators=(",", ":")) + "\n")
        # ② 注入式超阈值：帧 5 平移 +50（用来证明 replay 没有把其余五条一起放过）。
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
        self.assertEqual(explicit, by_default, "默认必须就是 stability（既有已验收数字不许动）")
        self.assertEqual(by_default["h1"]["mode"], "stability")
        self.assertEqual(by_default["h1"]["verdict"], "FAIL")
        self.assertEqual(len(by_default["h1"]["criteria"]), 7)
        self.assertTrue(all(c["applicable"] for c in by_default["h1"]["criteria"]))
        self.assertEqual([c["id"] for c in by_default["h1"]["criteria"] if c["verdict"] == "FAIL"],
                         ["final_velocity_converged"])
        # 这一条不适合动画重放：末段速度就是动作本身的速度。
        self.assertGreater(by_default["h1"]["stats"]["final_segment_max_speed"], 0.5)

    def test_replay_excludes_only_the_two_stability_criteria(self):
        stability_proc, stability = report(self.manifest, "--samples", self.never_stops)
        self.assertEqual(stability_proc.returncode, 1)
        proc, replay = report(self.manifest, "--samples", self.never_stops, "--h1-mode", "replay")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)   # 同一份数据：stability 红、replay 不红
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
            # 观测值照样如实列出（不许藏起来），而且与 stability 模式下**同一个数**。
            self.assertEqual(criterion["observed"],
                             [c for c in stability["h1"]["criteria"] if c["id"] == criterion_id][0]["observed"])
        # 其余五条在 replay 下**照旧判定**，阈值与观测值都不变。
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
        # 阈值照样会咬人（不是"replay 就全放过"）。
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
        # 不判的两条**绝不**以 PASS/FAIL 出现。
        for criterion_id in ("final_velocity_converged", "penetration_not_persistent"):
            self.assertNotIn("H1 criterion %s: PASS" % criterion_id, proc.stdout)
            self.assertNotIn("H1 criterion %s: FAIL" % criterion_id, proc.stdout)

    def test_a_bad_mode_is_rejected(self):
        proc = run_mmdm("report", "--artifacts", self.manifest, "--h1-mode", "sideways")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("--h1-mode expects", proc.stderr or proc.stdout)

    def test_degenerate_shapes_are_counted_and_named(self):
        # 落体样机没有零厚度形状：计数必须是 0，判据口径不受影响。
        _, document = report(self.manifest)
        self.assertEqual(document["h1"]["stats"]["degenerate_body_count"], 0)
        self.assertEqual(document["h1"]["degenerate_shapes"], [])
        self.assertEqual(document["h1"]["stats"]["max_persistent_penetration_frames_non_degenerate"],
                         document["h1"]["stats"]["max_persistent_penetration_frames"])


REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def find_sample_asset():
    """真实资产（hutao.pmx）不在仓库里：找不到就跳过，不假装有证据（沿用票 06 的找法：worktree 在
    <repo>/.dsh/wt/<ticket>/ 下，所以要往上层找 .dsh/ground/）。"""
    candidates = [os.environ.get("MMDM_HUTAO")]
    directory = REPO_ROOT
    for _ in range(4):
        candidates.append(os.path.join(directory, "ground", "hutao", "hutao.pmx"))
        candidates.append(os.path.join(directory, ".dsh", "ground", "hutao", "hutao.pmx"))
        directory = os.path.dirname(directory)
    for path in candidates:
        if path and os.path.exists(path):
            return os.path.abspath(path)
    return None


HUTAO = find_sample_asset()
TOK = os.path.join(os.path.dirname(os.path.dirname(HUTAO)), "tok.vmd") if HUTAO else None
if not (HUTAO and TOK and os.path.isfile(TOK)):
    HUTAO = None
    TOK = None


@unittest.skipUnless(HUTAO and TOK,
                     "真实 MMD 数据不在版本库里（.dsh/ground 是本机 ground 缓存）；本轮实测数字记在票面")
class H1RealMotionModeTest(unittest.TestCase):
    """真实舞蹈动作（hutao + tok.vmd，0..20）：stability 红、replay 不红，且 21 帧穿透要查清是谁。"""

    @classmethod
    def setUpClass(cls):
        cls.dir = os.path.join(TMP, "flagship")
        cls.manifest = os.path.join(cls.dir, "manifest.json")
        if not os.path.isfile(cls.manifest):
            proc = subprocess.run([MMDM, "bake", "--model", HUTAO, "--motion", TOK, "--output-dir", cls.dir,
                                   "--profile", "stable", "--substeps", "2", "--start", "0", "--end", "20"],
                                  capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900,
                                  cwd=ROOT)
            assert proc.returncode == 0, proc.stdout + proc.stderr
        _, cls.stability = report(cls.manifest)
        _, cls.replay = report(cls.manifest, "--h1-mode", "replay")

    def test_the_real_motion_fails_stability_and_passes_replay(self):
        self.assertEqual(self.stability["h1"]["verdict"], "FAIL")
        by_id = {c["id"]: c for c in self.stability["h1"]["criteria"]}
        self.assertEqual(by_id["final_velocity_converged"]["verdict"], "FAIL")
        self.assertEqual(by_id["penetration_not_persistent"]["verdict"], "FAIL")
        self.assertGreater(by_id["final_velocity_converged"]["observed"], 0.5)
        self.assertGreater(by_id["penetration_not_persistent"]["observed"], 10)
        # 同一份数据在 replay 下不再红，但那两条是 NOT_APPLICABLE（不是 PASS）。
        self.assertEqual(self.replay["h1"]["verdict"], "PASS")
        replay_by_id = {c["id"]: c for c in self.replay["h1"]["criteria"]}
        self.assertEqual(replay_by_id["final_velocity_converged"]["verdict"], "NOT_APPLICABLE")
        self.assertEqual(replay_by_id["penetration_not_persistent"]["verdict"], "NOT_APPLICABLE")
        self.assertEqual([c["id"] for c in self.replay["h1"]["criteria"] if c["verdict"] == "FAIL"], [])

    def test_the_21_frame_run_is_named_and_is_not_a_degenerate_shape(self):
        """A2 的答案：21 帧那一对是谁、涉及退化形状的是哪些 —— 机器可断言。"""
        stats = self.stability["h1"]["stats"]
        self.assertEqual(stats["degenerate_body_count"], 7)
        for shape in self.stability["h1"]["degenerate_shapes"]:
            self.assertIn("R_sway_", shape["body"])
            self.assertEqual(shape["shape"], "box")
            self.assertIn("zero thickness", shape["reason"])
        pairs = self.stability["h1"]["penetration_pairs"]
        longest = max(pairs, key=lambda p: p["max_run"])
        # ★ 重锚（票 18，2026-09-28）★ 21 帧那一对是 `带避 <-> L_belt_1_1`。
        # 票 18 把 VMD 插值曲线的归属改成右端点（目标键）⇒ 重放轨迹变了：
        #   旧（票 08 t08d 的 A2 表）：`下半身 <-> L_belt_0_1` 21 帧、`带避 <-> L_belt_1_1` 21 帧
        #     —— **并列**，当时的 `max()` 取到的是前者，名字并不唯一；
        #   新：`带避 <-> L_belt_1_1` 21 帧、`下半身 <-> L_belt_0_1` 15 帧 ⇒ 并列消失。
        # 语义没变：仍然是"身体 <-> 腰带"这类真实模型里的重叠，不是零厚度方块造成的。
        # 明说一句：这不是放宽阈值 —— 21 帧这个数一条没动，变的只是**被点名的那一对**。
        self.assertEqual(longest["a"], "带避")
        self.assertEqual(longest["b"], "L_belt_1_1")
        self.assertEqual(longest["max_run"], 21)
        # 名字必须有定义：并列第一时 `max()` 只是"随手挑一条"，所以并列必须红，
        # 而不是静默换一个名字继续绿（票 18 之前这就是个潜伏的假绿）。
        self.assertEqual([p["max_run"] for p in pairs].count(longest["max_run"]), 1,
                         "最长穿透帧数并列：被点名的这一对不再是良定义的")
        self.assertEqual(len(longest["frames_over_tolerance"]), 21)
        self.assertEqual(longest["frames_over_tolerance"][0], 0)
        self.assertEqual(longest["frames_over_tolerance"][-1], 20)
        self.assertEqual((longest["run_first_frame"], longest["run_last_frame"]), (0, 20))
        self.assertIs(longest["degenerate"], False)
        self.assertLess(longest["max_depth"], 1.0)
        # 涉及退化形状的对：存在、被点名、但都远短于 21 帧（所以 21 帧不是它们造成的）。
        degenerate_pairs = [p for p in pairs if p["degenerate"]]
        self.assertGreater(len(degenerate_pairs), 0, "7 根零厚度方块至少该在 data 里留下痕迹")
        self.assertLess(max(p["max_run"] for p in degenerate_pairs), longest["max_run"])
        # 判据口径没有被放宽：非退化口径与全口径是同一个数（21 帧来自非退化的一对）。
        self.assertEqual(stats["max_persistent_penetration_frames_non_degenerate"],
                         stats["max_persistent_penetration_frames"])


if __name__ == "__main__":
    unittest.main()
