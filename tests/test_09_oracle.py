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
SCRIPTS = os.path.join(ROOT, "scripts")
ASSETS = os.path.join(ROOT, "assets", "oracle")
SYNTHETIC = os.path.join(ASSETS, "synthetic")
BASELINE = os.path.join(SYNTHETIC, "chain-hang.dump_bones.jsonl")
FAKE_MMD = os.path.join(HERE, "fake_mmdbridge_for_tests", "run_fake_export.py")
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
        self.assertEqual(provenance["schema"], "mmdm.oracle.provenance/1")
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
        import hashlib
        with open(self.ours, "rb") as handle:
            self.assertEqual(hashlib.sha256(handle.read()).hexdigest(), ours_sha)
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
        self.assertEqual(len(payload["signal"]["ours_series"]), 61)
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
        # 比值必须**等于**我们注入的乘数（对照才有意义），不是"碰巧判对了"。
        self.assertAlmostEqual(measured["identity"]["amplitude"], 1.0, places=6)
        self.assertAlmostEqual(measured["amp-10pct"]["amplitude"], 1.1, places=3)
        self.assertAlmostEqual(measured["amp-50pct"]["amplitude"], 1.5, places=3)
        self.assertAlmostEqual(measured["tau-x1.2"]["decay_tau"], 1.2, delta=0.05)
        self.assertAlmostEqual(measured["tau-x2.0"]["decay_tau"], 2.0, delta=0.1)
        self.assertAlmostEqual(measured["freq-x5"]["dominant_frequency"], 5.0, places=2)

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
