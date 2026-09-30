#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 09 的测试：oracle 采集脚本（无 MMD 必须明确失败）+ H2 比较器三态 + 合成对照六组。

测试缝照旧只有 subprocess（plan §7）：跑 scripts/mmd_oracle_collect.py、
scripts/h2_compare.py、scripts/h2_make_fake_oracle.py，断言退出码、stdout/stderr 与产物。

真 oracle 在本环境拿不到（MMDBridge 是 MMD 的 GUI 插件，需要人工在真实 MMD 里跑，
见 assets/oracle/README.md 的未执行项），所以这里：
  * 用 tests/fake_mmdbridge_for_tests/ 的**测试替身**把采集脚本的代码路径真的跑一遍；
  * 用 assets/oracle/synthetic/ 里的结构基准 + scripts/h2_make_fake_oracle.py 造出
    参数已知的假 oracle，逐条验证三条判据的 PASS/FAIL 两支。
"""
import json
import os
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402 —— 唯一的 sha256 实现（只算字节；见 ADR-0016）

SCRIPTS = os.path.join(ROOT, "scripts")
ASSETS = os.path.join(ROOT, "assets", "oracle")
SYNTHETIC = os.path.join(ASSETS, "synthetic")
BASELINE = os.path.join(SYNTHETIC, "chain-hang.dump_bones.jsonl")
# ★ 该基线在**两次**求值语义修正后各重新生成过一次 ★（三代 sha256 都记在这里，别再只记一代）
#   第一代 54cf2608b6b65b26d3c3e631c43e063824ced7d871dd65966fdbd1fe546213
#     —— t04 分支 393bb53015035dcbb2a45880f91029e30460a43a，是票 10（VMD 插值块四通道）
#        与票 11（rest/pose 分离）落地**之前**的求值器产物。
#   第二代 285eed8b802d0647d2301d32870dbf5d29faea37be44002fe28fd5531c3a16f4
#     —— 票 10 的布局修正 + 票 11 的 rest/pose 分离都进集成后（impl/cli-bake-pipeline @ 5c28264）。
#        （票 10 改变了非默认曲线上的求值结果，chain-hang 帧间差异上界 0.0363191。）
#   第三代（当前）—— **票 18**：插值曲线的归属从「左端点键」改成「右端点（目标键）」。
#        这条动的是**求值结果本身**，所以这份结构基准必须再生成一次（票 18 的票面把这件事列为
#        "三个理由"里的第三个；前两个是票 10 与票 11）。
# 每次都用 assets/oracle/README.md 里那条复现命令（一字未变）重新生成。
BASELINE_SHA256 = "c927da2fc9cde42dccf7666cbeb97a0790feb08a477767e0c3487922d9bbd695"
FAKE_DIR = os.path.join(HERE, "fake_mmdbridge_for_tests")
FAKE_MMD = os.path.join(FAKE_DIR, "run_fake_export.py")
if FAKE_DIR not in sys.path:
    sys.path.insert(0, FAKE_DIR)
import fake_mmd_scene as fake_scene  # noqa: E402  —— 搭"假 MMD 现场"（采集器副本 + 模型/动作）
COLLECTOR = os.path.join(SCRIPTS, "mmd_oracle_collect.py")
COMPARE = os.path.join(SCRIPTS, "h2_compare.py")
FAKE_ORACLE = os.path.join(SCRIPTS, "h2_make_fake_oracle.py")

PYTHON = os.environ.get("MMDM_PYTHON") or sys.executable
TMP = os.path.join(ROOT, "build", "test-tmp", "t09")

# 合成对照的解析模型参数（与 assets/oracle/README.md 里贴的命令一致）。
MODEL_ARGS = ["--amp", "0.6", "--tau", "1.5", "--freq", "1.0", "--bone", "リンク4", "--axis", "y"]
COMPARE_ARGS = ["--bone", "リンク4", "--axis", "y"]

# 六组对照：(名字, 造 oracle 的额外参数, 三条判据的期望, 期望 rc)
CONTROL_GROUPS = [
    ("identity", [], {"amplitude": "PASS", "decay_tau": "PASS", "dominant_frequency": "PASS"}, 0),
    ("amp-10pct", ["--amp-scale", "1.1"],
     {"amplitude": "PASS", "decay_tau": "PASS", "dominant_frequency": "PASS"}, 0),
    ("amp-50pct", ["--amp-scale", "1.5"],
     {"amplitude": "FAIL", "decay_tau": "PASS", "dominant_frequency": "PASS"}, 1),
    ("tau-x1.2", ["--tau-scale", "1.2"],
     {"amplitude": "PASS", "decay_tau": "PASS", "dominant_frequency": "PASS"}, 0),
    ("tau-x2.0", ["--tau-scale", "2.0"],
     {"amplitude": "PASS", "decay_tau": "FAIL", "dominant_frequency": "PASS"}, 1),
    ("freq-x5", ["--freq-scale", "5.0"],
     {"amplitude": "PASS", "decay_tau": "PASS", "dominant_frequency": "FAIL"}, 1),
]


def run(script, *args, env=None, cwd=None, timeout=300):
    full_env = dict(os.environ)
    if env:
        full_env.update(env)
    return subprocess.run([PYTHON, script, *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout,
                          cwd=cwd or ROOT, env=full_env)


def read_json(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def read_jsonl(path):
    rows = []
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


class OracleCollectorTest(unittest.TestCase):
    """采集脚本：没有 MMDBridge/MMD 时必须**明确失败**，不能看起来像跑过了。"""

    def test_help_and_noargs_outside_mmd_fail_loudly(self):
        clean = os.path.join(TMP, "clean-cwd")
        shutil.rmtree(clean, ignore_errors=True)
        os.makedirs(clean, exist_ok=True)
        for args in (["--help"], [], ["--out", "whatever"]):
            proc = run(COLLECTOR, *args, cwd=clean)
            self.assertNotEqual(proc.returncode, 0,
                                "--help 在没有 MMD 时也必须失败（rc!=0）")
            self.assertEqual(proc.returncode, 3, "缺 MMD 环境的 rc 必须是 3")
            blob = proc.stdout + proc.stderr
            self.assertIn("此脚本必须在 MMDBridge 环境内的 MMD 中运行", blob)
            self.assertIn("没有检测到 MMDBridge 的 mmdbridge 模块", blob)
        self.assertEqual(os.listdir(clean), [],
                         "没有 MMD 时采集脚本不许创建任何文件")

    def test_fake_export_writes_isomorphic_jsonl(self):
        work = os.path.join(TMP, "fake-export")
        shutil.rmtree(work, ignore_errors=True)
        base = os.path.join(work, "mmd")
        out = os.path.join(work, "out")
        os.makedirs(os.path.join(base, "mmdbridge_scripts"), exist_ok=True)
        os.makedirs(out, exist_ok=True)
        model = os.path.join(base, "model.pmx")
        shutil.copyfile(os.path.join(ROOT, "assets", "fixtures", "chain-hang.pmx"), model)
        motion = os.path.join(ROOT, "assets", "fixtures", "chain-hang.vmd")
        # ★ 票 01：采集器**自己算自己**的 sha256 ⇒ 现场必须像真流程那样装着它那份副本
        # （docs/mmd-oracle-refresh.md §1：复制到 <MMD>/mmdbridge_scripts/mmd_oracle_collect.py）。
        collector_copy = fake_scene.install_collector(base)
        config = os.path.join(work, "config.json")
        with open(config, "w", encoding="utf-8") as handle:
            json.dump({"output_dir": out, "objects": [0], "bones": "all",
                       "sample": "fake-chain-hang", "operator": "tests/test_09_oracle.py",
                       "motion_path": motion, "mmdbridge_version": "test-double",
                       "mmd_version": "not-a-real-mmd"}, handle, ensure_ascii=False)

        proc = run(FAKE_MMD, COLLECTOR, base, "0", "4", "30",
                   env={"MMDM_ORACLE_CONFIG": config, "FAKE_MMD_MODEL": model})
        self.assertEqual(proc.returncode, 0, "stdout=%r stderr=%r" % (proc.stdout, proc.stderr))

        jsonl = os.path.join(out, "oracle.jsonl")
        provenance_path = os.path.join(out, "provenance.json")
        self.assertTrue(os.path.isfile(jsonl), "采集脚本必须写出 oracle.jsonl")
        self.assertTrue(os.path.isfile(provenance_path), "同目录必须有 provenance.json")

        rows = read_jsonl(jsonl)
        self.assertEqual(len(rows), 15, "5 帧 x 3 骨 = 15 个采样")
        self.assertEqual(sorted({row["frame"] for row in rows}), [0, 1, 2, 3, 4])
        for row in rows:
            self.assertEqual(set(row.keys()), {"frame", "bone", "idx", "m"})
            self.assertEqual(len(row["m"]), 16)
            self.assertIsInstance(row["bone"], str)
        # 与 dump_bones 同构，且**已转置**：平移在 3/7/11（替身给的是 D3D 的 12/13/14）。
        by_frame = {(row["frame"], row["idx"]): row["m"] for row in rows}
        for frame in range(5):
            root = by_frame[(frame, 0)]
            self.assertAlmostEqual(root[3], 0.1 * frame, places=6, msg="平移 x 在 m[3]")
            self.assertAlmostEqual(root[7], 0.0, places=6, msg="平移 y 在 m[7]")
            self.assertAlmostEqual(root[11], -0.05 * frame, places=6, msg="平移 z 在 m[11]")
            self.assertAlmostEqual(root[12], 0.0, places=6)
            self.assertAlmostEqual(root[15], 1.0, places=6)
            link1 = by_frame[(frame, 2)]
            # 替身给的是绕 Z 90 度的 **D3D 行向量**矩阵 [0,1,0; -1,0,0; 0,0,1]，
            # 转置后我们必须看到 [0,-1,0; 1,0,0; 0,0,1]。
            self.assertAlmostEqual(link1[0], 0.0, places=6)
            self.assertAlmostEqual(link1[1], -1.0, places=6)
            self.assertAlmostEqual(link1[4], 1.0, places=6)

        provenance = read_json(provenance_path)
        # ★ 形状演进（票 27）★ 采集器现在写 "/2"：多了两个**机器可读**块
        #   switches{physics_enabled, morph_weights, ik_tracks} 与 vertex_stream{lags_bone_stream_by_frames=1,
        #   first_sample_is_garbage, first_sample_frame}。**只有这一条版本轴**；
        #   12 份已入库的历史记账仍是 "/1"，读侧同时接受两代（tests/oracle_common.py 的
        #   provenance_switches：/1 ⇒ 一律 UNKNOWN，**不是** None）。
        self.assertEqual(provenance["schema"], "mmdm.oracle.provenance/2")
        self.assertIs(provenance["manual_step"], True, "人工步骤必须留痕")
        self.assertIs(provenance["collected"], True)
        self.assertEqual(provenance["frames"], {"start": 0, "end": 4})
        self.assertEqual(provenance["export_fps"], 30.0)
        self.assertEqual(provenance["objects"], [0])
        self.assertEqual(provenance["bones"], {"0": [0, 1, 2]})
        self.assertIn("转置", provenance["matrix_layout"])
        self.assertIn("sha256", provenance["model"]["0"])
        self.assertEqual(len(provenance["model"]["0"]["sha256"]), 64)
        self.assertEqual(len(provenance["motion"]["sha256"]), 64)
        self.assertIsNotNone(provenance["written_at"])
        # ★ 票 01：采集器自己算自己的 sha256（算的是**在跑的那份副本**），且 physics_reset 是布尔 ★
        with open(collector_copy, "rb") as handle:
            self.assertEqual(provenance["collector_sha256"], hashing.sha256_bytes(handle.read()),
                             "collector_sha256 必须是现场那份副本的 sha256（自己算自己）")
        self.assertEqual(provenance["collector_path"], collector_copy)
        self.assertIsInstance(provenance["physics_reset"], bool,
                              "physics_reset 永远是布尔（null 不许冒充「没做过」）")

        # 采出来的文件必须能被比较器直接吃（同构 -> 对齐成功、三条判据都算得出来）。
        # 替身造的是线性斜坡，所以 τ 不可测（FAIL）是**正确**的判定；这里要证的是"同构、能对齐"。
        h2 = os.path.join(work, "h2.json")
        proc = run(COMPARE, "--ours", jsonl, "--oracle", jsonl, "--json", h2,
                   "--bone", "ルート", "--axis", "x")
        self.assertEqual(proc.returncode, 1, "stdout=%r stderr=%r" % (proc.stdout, proc.stderr))
        payload = read_json(h2)
        self.assertIs(payload["h2_executed"], True)
        self.assertEqual(payload["alignment"]["matched_frames"], 5)
        self.assertEqual(payload["alignment"]["selector"], "ルート")
        self.assertEqual([c["id"] for c in payload["criteria"]],
                         ["amplitude", "decay_tau", "dominant_frequency"])
        # 两侧是同一个文件，前两条判据的比值必须是 1；τ 因为斜坡不可测而 FAIL 是可解释的。
        by_id = {c["id"]: c for c in payload["criteria"]}
        self.assertAlmostEqual(by_id["amplitude"]["ratio"], 1.0, places=9)
        self.assertAlmostEqual(by_id["dominant_frequency"]["ratio"], 1.0, places=9)
        self.assertEqual(by_id["decay_tau"]["verdict"], "FAIL")
        self.assertIn("not_measurable", by_id["decay_tau"]["reason"])

    def test_wrong_export_fps_refuses_to_write(self):
        work = os.path.join(TMP, "bad-fps")
        shutil.rmtree(work, ignore_errors=True)
        base = os.path.join(work, "mmd")
        out = os.path.join(work, "out")
        os.makedirs(base, exist_ok=True)
        os.makedirs(out, exist_ok=True)
        config = os.path.join(work, "config.json")
        with open(config, "w", encoding="utf-8") as handle:
            json.dump({"output_dir": out}, handle)
        proc = run(FAKE_MMD, COLLECTOR, base, "0", "2", "60", env={"MMDM_ORACLE_CONFIG": config})
        self.assertEqual(proc.returncode, 0)
        self.assertIn("ExportFPS=60.0 != 30", proc.stdout + proc.stderr)
        self.assertEqual(os.listdir(out), [], "ExportFPS 不是 30 时不许写出任何数据")


class H2CompareTest(unittest.TestCase):
    """H2 比较器的三态：PASS(rc=0) / FAIL(rc=1) / 缺数据(rc=3)。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.work = os.path.join(TMP, "compare")
        shutil.rmtree(cls.work, ignore_errors=True)
        os.makedirs(cls.work, exist_ok=True)
        cls.ours = os.path.join(cls.work, "ours.jsonl")
        cls.identity = os.path.join(cls.work, "identity.jsonl")
        proc = run(FAKE_ORACLE, "--baseline", BASELINE, "--out", cls.ours, *MODEL_ARGS)
        assert proc.returncode == 0, proc.stderr
        proc = run(FAKE_ORACLE, "--baseline", BASELINE, "--out", cls.identity, *MODEL_ARGS)
        assert proc.returncode == 0, proc.stderr

    def compare(self, oracle, *extra):
        out = os.path.join(self.work, "h2-%d.json" % len(os.listdir(self.work)))
        proc = run(COMPARE, "--ours", self.ours, "--oracle", oracle, "--json", out,
                   "--generated-at", "2026-01-01T00:00:00Z", *COMPARE_ARGS, *extra)
        return proc, read_json(out) if os.path.isfile(out) else None

    def test_missing_oracle_is_rc3_and_never_pass(self):
        missing = os.path.join(self.work, "does-not-exist.jsonl")
        out = os.path.join(self.work, "h2-missing.json")
        proc = run(COMPARE, "--ours", self.ours, "--oracle", missing, "--json", out,
                   "--generated-at", "2026-01-01T00:00:00Z", *COMPARE_ARGS)
        self.assertEqual(proc.returncode, 3, "缺 oracle 必须是独立的 rc=3")
        payload = read_json(out)
        self.assertIs(payload["h2_executed"], False)
        self.assertEqual(payload["summary"]["verdict"], "NOT_EXECUTED")
        self.assertEqual(payload["criteria"], [])
        self.assertIn("未采集", proc.stdout + proc.stderr)
        self.assertIn("未采集", payload["not_executed_reason"])
        # 最要紧的一条：缺数据绝不能被算成 PASS。
        self.assertNotEqual(payload["summary"]["verdict"], "PASS")
        self.assertNotIn("[OK] H2", proc.stdout)
        blob = json.dumps(payload, ensure_ascii=False)
        self.assertNotIn('"verdict": "PASS"', blob)

    def test_default_oracle_path_also_rc3(self):
        # 不传 --oracle 时默认 <repo>/assets/oracle/oracle.jsonl，本环境**没有**采集过，
        # 所以默认路径也必须 rc=3（这是"未执行"的机器可见证据）。
        out = os.path.join(self.work, "h2-default.json")
        proc = run(COMPARE, "--ours", self.ours, "--json", out,
                   "--generated-at", "2026-01-01T00:00:00Z", *COMPARE_ARGS)
        self.assertEqual(proc.returncode, 3, "stdout=%r" % proc.stdout)
        payload = read_json(out)
        self.assertIs(payload["h2_executed"], False)
        self.assertEqual(payload["summary"]["verdict"], "NOT_EXECUTED")
        self.assertFalse(os.path.isfile(os.path.join(ASSETS, "oracle.jsonl")),
                         "assets/oracle/oracle.jsonl 不该存在——真 oracle 没采集过")

    def test_empty_oracle_is_rc3(self):
        empty = os.path.join(self.work, "empty.jsonl")
        with open(empty, "w", encoding="utf-8"):
            pass
        out = os.path.join(self.work, "h2-empty.json")
        proc = run(COMPARE, "--ours", self.ours, "--oracle", empty, "--json", out,
                   "--generated-at", "2026-01-01T00:00:00Z", *COMPARE_ARGS)
        self.assertEqual(proc.returncode, 3)
        self.assertEqual(read_json(out)["summary"]["verdict"], "NOT_EXECUTED")

    def test_identity_is_rc0_all_pass(self):
        proc, payload = self.compare(self.identity)
        self.assertEqual(proc.returncode, 0, "stdout=%r stderr=%r" % (proc.stdout, proc.stderr))
        self.assertIs(payload["h2_executed"], True)
        self.assertEqual(payload["summary"]["verdict"], "PASS")
        self.assertEqual(payload["summary"]["passed"], 3)
        self.assertEqual(payload["summary"]["failed"], 0)
        for criterion in payload["criteria"]:
            self.assertEqual(criterion["verdict"], "PASS", criterion["id"])
            self.assertAlmostEqual(criterion["ratio"], 1.0, places=9)

    def test_amplitude_failure_is_rc1(self):
        fake = os.path.join(self.work, "amp-50pct.jsonl")
        proc = run(FAKE_ORACLE, "--baseline", BASELINE, "--out", fake,
                   "--amp-scale", "1.5", *MODEL_ARGS)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        proc, payload = self.compare(fake)
        self.assertEqual(proc.returncode, 1, "有 FAIL 时 rc 必须是 1")
        self.assertEqual(payload["summary"]["verdict"], "FAIL")
        verdicts = {item["id"]: item["verdict"] for item in payload["criteria"]}
        self.assertEqual(verdicts["amplitude"], "FAIL")
        amplitude = [item for item in payload["criteria"] if item["id"] == "amplitude"][0]
        self.assertAlmostEqual(amplitude["ratio"], 1.5, places=3)
        self.assertIn("[FAIL]", proc.stdout)

    def test_h2_json_fields(self):
        proc, payload = self.compare(self.identity)
        self.assertEqual(payload["schema"], "mmdm.h2/1")
        self.assertEqual(payload["generated_at"], "2026-01-01T00:00:00Z")
        self.assertEqual(payload["tool"], "scripts/h2_compare.py")
        # 输入指纹
        self.assertEqual(len(payload["inputs"]["ours"]["sha256"]), 64)
        self.assertEqual(len(payload["inputs"]["oracle"]["sha256"]), 64)
        ours_sha = payload["inputs"]["ours"]["sha256"]
        with open(self.ours, "rb") as handle:
            self.assertEqual(hashing.sha256_bytes(handle.read()), ours_sha)
        # 对齐与信号
        self.assertEqual(payload["alignment"]["key"], "bone")
        self.assertEqual(payload["alignment"]["shift"], 0)
        self.assertEqual(payload["alignment"]["matched_frames"], 61)
        self.assertEqual(payload["alignment"]["first_frame"], 0)
        self.assertEqual(payload["alignment"]["last_frame"], 60)
        self.assertEqual(payload["alignment"]["selector"], "リンク4")
        self.assertEqual(payload["signal"]["mode"], "pos")
        self.assertEqual(payload["signal"]["axis"], "y")
        self.assertEqual(payload["signal"]["fps"], 30.0)
        # ★ 票 03（H2 稳态窗）★ 判定的信号序列是**窗口之后**的那一段：61 帧的对齐区间默认丢掉
        #   tau 包络的第一段（61 // 6 = 10 帧），所以判定用 51 帧、从帧 10 起。
        #   alignment 记的是**对齐**事实（0..60 / 61 帧），两者分开记。
        self.assertEqual(len(payload["signal"]["ours_series"]), 51)
        self.assertEqual(payload["window"]["frames_aligned"], 61, payload["window"])
        self.assertEqual(payload["window"]["frames_dropped"], 10, payload["window"])
        self.assertEqual(payload["window"]["frames_analyzed"], 51, payload["window"])
        self.assertEqual(payload["window"]["first_analyzed_frame"], 10, payload["window"])
        self.assertIs(payload["window"]["frame_zero_absolute_not_comparable"], True, payload["window"])
        self.assertIn("帧 0 的绝对量不可比", payload["window"]["note"], payload["window"])
        # 每条判据都要有：定义、阈值、实测值、比值、判定
        self.assertEqual([item["id"] for item in payload["criteria"]],
                         ["amplitude", "decay_tau", "dominant_frequency"])
        for criterion in payload["criteria"]:
            for field in ("definition", "quantity", "rule", "thresholds", "ours", "oracle",
                          "ratio", "verdict"):
                self.assertIn(field, criterion, "%s 缺 %s" % (criterion["id"], field))
            self.assertIsNotNone(criterion["ours"])
            self.assertIsNotNone(criterion["oracle"])
        ranges = {item["id"]: item["thresholds"] for item in payload["criteria"]}
        self.assertAlmostEqual(ranges["amplitude"][0], 0.8, places=9)
        self.assertAlmostEqual(ranges["amplitude"][1], 1.2, places=9)
        self.assertAlmostEqual(ranges["decay_tau"][0], 0.7, places=9)
        self.assertAlmostEqual(ranges["decay_tau"][1], 1.3, places=9)
        self.assertAlmostEqual(ranges["dominant_frequency"][0], 0.5, places=9)
        self.assertAlmostEqual(ranges["dominant_frequency"][1], 2.0, places=9)

    def test_six_control_groups(self):
        """六组合成对照。

        ★ 措辞警告（别读错）★ 这六组的 **ours 侧也是合成的**（control-ours.jsonl 由同一个
        生成器、同一组参数产出），也就是「生成器 vs 它自己」；那一份真实 dump
        （chain-hang.dump_bones.jsonl）在这里只当**结构模板**（帧数/骨名/其余骨骼）。
        所以这张表证明的是**比较器的机制**，**不是**"我们的物理通过了 H2"。
        真数据当 ours 的那组见 test_real_dump_as_ours_fails_until_physics_lands。
        """
        measured = {}
        for name, extra, expected, expected_rc in CONTROL_GROUPS:
            fake = os.path.join(self.work, "ctl-%s.jsonl" % name)
            proc = run(FAKE_ORACLE, "--baseline", BASELINE, "--out", fake, *MODEL_ARGS, *extra)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            proc, payload = self.compare(fake)
            self.assertEqual(proc.returncode, expected_rc,
                             "%s: rc=%d stdout=%r stderr=%r" % (name, proc.returncode,
                                                                proc.stdout, proc.stderr))
            verdicts = {item["id"]: item["verdict"] for item in payload["criteria"]}
            self.assertEqual(verdicts, expected, "%s 的三条判据判定不符" % name)
            self.assertEqual(payload["summary"]["verdict"], "PASS" if expected_rc == 0 else "FAIL")
            measured[name] = {item["id"]: item["ratio"] for item in payload["criteria"]}
        # ★ 重锚（票 03 / ADR-0009：H2 只在稳态窗上判定）★
        #   上面这一轮跑的是**默认稳态窗**（61 帧的对齐区间丢掉前 10 帧）。窗口是按**共同的帧栅格**丢的，
        #   而 tau / 主频两组的 oracle 侧做过时间重标定，于是它们丢掉的**自身时间**与 ours 侧不同 ⇒
        #   这两个比值不再精确等于注入的乘数（实测：tau ×1.2 -> 1.2554948、tau ×2.0 -> 2.5761032、
        #   主频 ×5 -> 5.3125）。判定一个字没改（见上面的 CONTROL_GROUPS 断言，rc 与三条 verdict 全同）。
        #   振幅两组仍然**精确**等于注入的乘数 —— (max - min)/2 是线性的，任何窗口都成比例。
        self.assertAlmostEqual(measured["identity"]["amplitude"], 1.0, places=6)
        self.assertAlmostEqual(measured["amp-10pct"]["amplitude"], 1.1, places=3)
        self.assertAlmostEqual(measured["amp-50pct"]["amplitude"], 1.5, places=3)
        self.assertAlmostEqual(measured["tau-x1.2"]["decay_tau"], 1.2554948, places=5)
        self.assertAlmostEqual(measured["tau-x2.0"]["decay_tau"], 2.5761032, places=5)
        self.assertAlmostEqual(measured["freq-x5"]["dominant_frequency"], 5.3125, places=6)

        # 「比值必须等于注入的乘数」这条**性质本身**不能因为窗口而丢掉：--window 0（不丢暂态）下
        # 六组逐一精确成立（下面这一轮就是它的锚）。
        exact = {}
        for name, extra, _expected, _rc in CONTROL_GROUPS:
            fake = os.path.join(self.work, "ctl-nw-%s.jsonl" % name)
            proc = run(FAKE_ORACLE, "--baseline", BASELINE, "--out", fake, *MODEL_ARGS, *extra)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            proc, payload = self.compare(fake, "--window", "0")
            self.assertEqual(payload["window"]["frames_dropped"], 0, payload["window"])
            exact[name] = {item["id"]: item["ratio"] for item in payload["criteria"]}
        self.assertAlmostEqual(exact["identity"]["amplitude"], 1.0, places=6)
        self.assertAlmostEqual(exact["identity"]["decay_tau"], 1.0, places=6)
        self.assertAlmostEqual(exact["identity"]["dominant_frequency"], 1.0, places=6)
        self.assertAlmostEqual(exact["amp-10pct"]["amplitude"], 1.1, places=3)
        self.assertAlmostEqual(exact["amp-50pct"]["amplitude"], 1.5, places=3)
        self.assertAlmostEqual(exact["tau-x1.2"]["decay_tau"], 1.2, delta=0.05)
        self.assertAlmostEqual(exact["tau-x2.0"]["decay_tau"], 2.0, delta=0.1)
        self.assertAlmostEqual(exact["freq-x5"]["dominant_frequency"], 5.0, places=2)
        # 生成器自洽那一组的 ours 侧确实**不是**真实 dump —— 防止以后被当成"真数据 PASS"。
        with open(self.ours, "rb") as handle:
            synthetic_ours = hashing.sha256_bytes(handle.read())
        with open(BASELINE, "rb") as handle:
            real_ours = hashing.sha256_bytes(handle.read())
        self.assertNotEqual(synthetic_ours, real_ours,
                            "合成 ours 与真实 dump 必须是两个不同的文件（同构但不同源）")

    def test_real_dump_as_ours_fails_until_physics_lands(self):
        """★ 诚实状态锁：拿**真实数据**当 ours 侧时，现在的 H2 **必须 FAIL** ★

        这一组的 ours 是**货真价实**的 `assets/oracle/synthetic/chain-hang.dump_bones.jsonl`
        （票 04 的 `mmdm dump_bones` 产物），oracle 是上面那个合成衰减信号。实测：

          * `decay_tau`：ours 侧 not_measurable（包络不衰减，拟合斜率 b ≈ +0.0917 > 0）→ FAIL；
            ★ 重锚（票 18）★ 这条斜率随基线一起变了：票 18 之前是 +0.8918（同一份输入、同一份口径）。
            b > 0 这个**判定**没变（仍然 not_measurable → FAIL），变的只是斜率的大小 ——
            它由 FK 轨迹的中间帧决定，而票 18 改的正是中间帧的求值结果。
          * `dominant_frequency`：ours 0.469 Hz vs oracle 0.996 Hz，比值 ≈ 2.125 → FAIL；
          * `amplitude`：比值 ≈ 1.079 → PASS（这一条只是巧合地在容差内）。
            这三条的**实测值在票 18 前后逐位相同**：振幅 = (首帧 - 末帧)/2，而帧 0/60 是关键帧，
            票 18 不动关键帧的值；主频落在同一个 FFT bin 上。所以断言一个数都不用改。
            ★ 再重锚（票 03，ADR-0009）★ H2 改成只在**稳态窗**上判定之后，这一组的数**全都变了**：
            默认窗丢掉前 10 帧（61//6）⇒ tau 从"不可测"变成可测的 10.9203 s（比值 0.1889，仍 FAIL）、
            主频从 2.125 变成 1.6（**翻成 PASS**），失效条数 2 -> 1。**总体结论一个字没变**：
            拿 FK 轨迹当 ours 时 H2 必须 FAIL（下面逐条钉着）。同一个输入加 `--window 0`（不丢暂态）
            就把上一代那套数（tau 不可测、主频 2.125、2 条失效）逐位带回来 —— 那既是向前兼容的锚，
            也是"窗口真的被用上、且结论随之变化"的反证（票面要求的那条反证）。

        原因不是 bug：这份 dump 是 `dump_bones` 产出的 **FK 轨迹**
        （日志里有 `eval.physics_not_advanced`；`dump_bones` 不带 `--profile` 就推进不了物理），
        包络单调上升、也没有物理振荡。结论就是一句大白话：
        **只有 FK 轨迹时，H2 不可能 PASS，而且不该 PASS。**

        这个断言的作用是防止以后有人（包括我自己）拿 `synthetic/` 里的合成对照
        当成"我们的物理通过了 H2"。要谈物理像不像 MMD，得拿**物理轨迹**
        （`bake --ground-truth`，票 05 的物理已在集成里）对真 oracle（真数据落在
        `.dsh/ground/oracle/`，第三方模型资产只能放仓库外）：那时若仍然 FAIL，
        才说明我们的物理真的与真实 MMD 差着量级，届时再来改这个断言（并在这里记一笔）。

        基线自身的 sha256 也钉在下面（`BASELINE_SHA256`）：**该基线在两次求值语义修正后各重新生成过一次**
        —— 第二代是票 10（插值块四通道布局）+ 票 11（rest/pose 分离），**第三代是票 18**
        （插值曲线归属改取右端点：这一条动的是求值结果本身）。以后再动会先在这里红。
        """
        out = os.path.join(self.work, "h2-real-ours.json")
        proc = run(COMPARE, "--ours", BASELINE, "--oracle", self.ours, "--json", out,
                   "--generated-at", "2026-01-01T00:00:00Z", *COMPARE_ARGS)
        self.assertEqual(proc.returncode, 1,
                         "真实数据当 ours 时现在必须 FAIL；stdout=%r stderr=%r"
                         % (proc.stdout, proc.stderr))
        payload = read_json(out)
        self.assertIs(payload["h2_executed"], True, "这组是真的做了判定，不是 NOT_EXECUTED")
        self.assertEqual(payload["summary"]["verdict"], "FAIL")
        # ★ 重锚（票 03 / ADR-0009：H2 只在稳态窗上判定）★ 失效的判据集合变了，**总体结论没变**：
        #   不丢暂态（--window 0）时 tau 不可测（包络不衰减）⇒ FAIL、主频比值 2.125 ⇒ FAIL，
        #   即 1 PASS / **2 FAIL**（票 03 之前就是这个数）；
        #   默认窗（丢前 10 帧）把暂态排除之后，tau 变成**可测**的 10.9203 s（比值 0.1889 ⇒ 仍然 FAIL）、
        #   主频比值 1.6 ⇒ **PASS**，即 2 PASS / **1 FAIL**。
        #   "拿 FK 轨迹做 ours 必须 FAIL"这条锁仍然成立（下面还逐条断言了 tau 的名字与结论）。
        self.assertEqual(payload["summary"]["failed"], 1)
        self.assertEqual(payload["window"]["frames_dropped"], 10, payload["window"])
        with open(BASELINE, "rb") as handle:
            self.assertEqual(payload["inputs"]["ours"]["sha256"],
                             hashing.sha256_bytes(handle.read()),
                             "ours 侧必须真的是那份真实 dump")
        # ★ 该基线在两次求值语义修正后各重新生成过一次 ★
        #   54cf2608...（票 10/11 之前）-> 285eed8b...（票 10 布局 + 票 11 rest/pose）
        #   -> c927da2f...（**票 18**：插值曲线归属改取右端点）。
        # 基线是"我们这一侧的读数"的锚点：动它就必须连同 assets/oracle/README.md 的记账表
        # （三代历史）与 control-* 合成对照一起动。
        with open(BASELINE, "rb") as handle:
            self.assertEqual(hashing.sha256_bytes(handle.read()), BASELINE_SHA256,
                             "chain-hang.dump_bones.jsonl 变了：该基线在两次求值语义修正后各重新生成过一次"
                             "（票 10/11、票 18），请同步 assets/oracle/README.md 的记账表与 control-* 合成对照")
        by_id = {item["id"]: item for item in payload["criteria"]}
        # ★ 重锚（票 03 / ADR-0009）★ 默认窗（丢掉前 10 帧的暂态）下的实测值：
        #   amplitude 1.10976 PASS、tau **可测** 10.9203 s（比值 0.1889）FAIL、主频 1.6 PASS。
        #   同一个输入在 --window 0 下的那一组（tau 不可测、主频 2.125）见下面的反证部分。
        self.assertEqual(by_id["amplitude"]["verdict"], "PASS")
        self.assertAlmostEqual(by_id["amplitude"]["ratio"], 1.10976, places=4)
        self.assertEqual(by_id["decay_tau"]["verdict"], "FAIL")
        self.assertAlmostEqual(by_id["decay_tau"]["ours"], 10.9203, places=3)
        self.assertAlmostEqual(by_id["decay_tau"]["ratio"], 0.188904, places=5)
        self.assertAlmostEqual(by_id["dominant_frequency"]["ours"], 0.585938, places=6)
        self.assertAlmostEqual(by_id["dominant_frequency"]["oracle"], 0.9375, places=6)
        self.assertAlmostEqual(by_id["dominant_frequency"]["ratio"], 1.6, places=6)
        self.assertEqual(by_id["dominant_frequency"]["verdict"], "PASS")
        # 反证（票 03 的票面要求「覆盖后结论随之变化」）：--window 0 = 把暂态也算进来 ——
        # 那时 tau 又变回"不可测"（包络不衰减），主频比值 2.125 又落到容差外 ⇒ 失效条数 1 -> 2。
        zero_out = os.path.join(self.work, "h2-real-ours-window0.json")
        proc = run(COMPARE, "--ours", BASELINE, "--oracle", self.ours, "--json", zero_out, "--window", "0",
                   "--generated-at", "2026-01-01T00:00:00Z", *COMPARE_ARGS)
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        zero = read_json(zero_out)
        self.assertEqual(zero["window"]["frames_dropped"], 0, zero["window"])
        self.assertEqual(zero["summary"]["failed"], 2, zero["summary"])
        zero_by_id = {item["id"]: item for item in zero["criteria"]}
        self.assertEqual(zero_by_id["decay_tau"]["verdict"], "FAIL")
        self.assertIsNone(zero_by_id["decay_tau"]["ratio"])
        self.assertIn("not_measurable", zero_by_id["decay_tau"]["reason"])
        self.assertIn("不衰减", zero_by_id["decay_tau"]["reason"])
        self.assertEqual(zero_by_id["dominant_frequency"]["verdict"], "FAIL")
        self.assertAlmostEqual(zero_by_id["dominant_frequency"]["ratio"], 2.125, places=3)
        self.assertAlmostEqual(zero_by_id["dominant_frequency"]["ours"], 0.46875, places=6)

    def test_key_idx_and_shift(self):
        # 骨名对不上（真实 MMD 与 PMX 原名的常见差异）时用 --key idx。
        renamed = os.path.join(self.work, "renamed.jsonl")
        with open(renamed, "w", encoding="utf-8", newline="\n") as handle:
            for row in read_jsonl(self.identity):
                row["bone"] = "MMD:" + row["bone"]
                handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
        out = os.path.join(self.work, "h2-renamed.json")
        proc = run(COMPARE, "--ours", self.ours, "--oracle", renamed, "--json", out,
                   "--key", "idx", "--bone-index", "6", "--axis", "y",
                   "--generated-at", "2026-01-01T00:00:00Z")
        self.assertEqual(proc.returncode, 0, "stdout=%r stderr=%r" % (proc.stdout, proc.stderr))
        self.assertEqual(read_json(out)["summary"]["verdict"], "PASS")
        # 骨名对不上时用 --key bone 就该明确失败（rc=2，而不是悄悄算 PASS）。
        proc = run(COMPARE, "--ours", self.ours, "--oracle", renamed, "--json", out,
                   "--bone", "リンク4", "--axis", "y")
        self.assertEqual(proc.returncode, 2, "对齐不上必须是数据错误 rc=2，不是 PASS")

        # --shift：oracle 的帧号整体 +1，用 --shift -1 对齐回来（与 plan §10 的约定同向）。
        shifted = os.path.join(self.work, "shifted.jsonl")
        with open(shifted, "w", encoding="utf-8", newline="\n") as handle:
            for row in read_jsonl(self.identity):
                row["frame"] = row["frame"] + 1
                handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
        out2 = os.path.join(self.work, "h2-shifted.json")
        proc = run(COMPARE, "--ours", self.ours, "--oracle", shifted, "--json", out2,
                   "--shift", "-1", "--generated-at", "2026-01-01T00:00:00Z", *COMPARE_ARGS)
        self.assertEqual(proc.returncode, 0, "stdout=%r stderr=%r" % (proc.stdout, proc.stderr))
        payload = read_json(out2)
        self.assertEqual(payload["alignment"]["shift"], -1)
        self.assertEqual(payload["alignment"]["matched_frames"], 61)
        self.assertEqual(payload["summary"]["verdict"], "PASS")

    def test_degenerate_signal_is_not_pass(self):
        # 两侧都完全不动（振幅 0）时，比值不可定义 —— 必须判 FAIL，绝不能算 PASS。
        flat = os.path.join(self.work, "flat.jsonl")
        with open(flat, "w", encoding="utf-8", newline="\n") as handle:
            for row in read_jsonl(self.identity):
                row["m"] = list(row["m"])
                for index in (3, 7, 11):
                    row["m"][index] = 0.0
                handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
        proc, payload = self.compare(flat)
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(payload["summary"]["verdict"], "FAIL")
        amplitude = [item for item in payload["criteria"] if item["id"] == "amplitude"][0]
        self.assertEqual(amplitude["verdict"], "FAIL")
        self.assertIsNone(amplitude["ratio"])
        self.assertIn("不可定义", amplitude["reason"])

    def test_definitions_exit_zero(self):
        proc = run(COMPARE, "--definitions")
        self.assertEqual(proc.returncode, 0)
        for token in ("amplitude", "decay_tau", "dominant_frequency",
                      "±20", "±30", "同量级"):
            self.assertIn(token, proc.stdout + proc.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
