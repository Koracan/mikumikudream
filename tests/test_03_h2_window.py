# -*- coding: utf-8 -*-
"""票 03（H2 只在稳态窗上判定）的验收测试 —— 缝仍然是 CLI + 两个脚本（plan §7）。

被测事实（票 03 + ADR-0009）：
  * `scripts/h2_compare.py` 有一个**显式**的稳态窗：丢掉最前面的暂态段再判定，默认值有依据
    （丢掉 tau 包络的第一段 = len(frames)//segments），可被 `--window N` 覆盖（`--window 0` = 不丢暂态）；
  * h2.json 里有一个稳定的 window 段 + 「帧 0 的绝对量不可比」这句话；
  * 报告的 JSON 与文本里**都**必须出现这句话（默认路径是"未执行"，所以那句话在未执行那一路也必须在场）；
  * 覆盖窗口之后**结论随之变化**（这就是反证：窗口不是装饰）。

实测（本机、票 03 的构建，chain-hang 基线的 61 帧）：默认窗丢掉前 10 帧（61//6），判定用 10..60；
真数据当 ours 的那一组（表 B）在默认窗下 dominant_frequency 从 FAIL 翻成 PASS、tau 从"不可测"变成可测
（τ=10.9203 s）—— 也就是"暂态把包络和主频都带偏了，稳态窗把它们拉回来"。
"""
import json
import os
import shutil
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
PYTHON = sys.executable
COMPARE = os.path.join(ROOT, "scripts", "h2_compare.py")
SYNTHETIC = os.path.join(ROOT, "assets", "oracle", "synthetic")
BASELINE = os.path.join(SYNTHETIC, "chain-hang.dump_bones.jsonl")
CONTROL_OURS = os.path.join(SYNTHETIC, "control-ours.jsonl")
TMP = os.path.join(ROOT, "build", "test-tmp", "t03-h2-window")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
# 「帧 0 的绝对量不可比」这句话必须原样出现在报告与 h2.json 里（机器可断言的稳定串）。
FRAME_ZERO_SENTENCE = "帧 0 的绝对量不可比"


def run_tool(argv, timeout=600):
    return subprocess.run([PYTHON, *argv], stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=ROOT,
                          encoding="utf-8", errors="replace", timeout=timeout)


def run_mmdm(*argv, timeout=600):
    return subprocess.run([MMDM, *argv], stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=ROOT,
                          encoding="utf-8", errors="replace", timeout=timeout)


def compare(tag, ours, oracle, *extra):
    out = os.path.join(TMP, "h2-%s.json" % tag)
    proc = run_tool([COMPARE, "--ours", ours, "--oracle", oracle, "--json", out,
                     "--generated-at", "2026-01-01T00:00:00Z", "--bone", "リンク4", "--axis", "y", *extra])
    payload = None
    if os.path.isfile(out):
        with open(out, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
    return proc, payload


class WindowTest(unittest.TestCase):
    """稳态窗本身：默认值、覆盖、字段、以及"覆盖后结论变化"的反证。"""

    @classmethod
    def setUpClass(cls):
        shutil.rmtree(TMP, ignore_errors=True)
        os.makedirs(TMP)
        cls.default_proc, cls.default = compare("default", BASELINE, CONTROL_OURS)
        cls.zero_proc, cls.zero = compare("zero", BASELINE, CONTROL_OURS, "--window", "0")
        cls.auto_proc, cls.auto = compare("auto", BASELINE, CONTROL_OURS)

    def verdicts(self, payload):
        return {c["id"]: c["verdict"] for c in payload["criteria"]}

    def test_the_default_window_is_a_whole_envelope_segment(self):
        """默认窗 = 丢掉 tau 包络的第一段（61 // 6 = 10）：默认值有依据，不是拍脑袋。"""
        self.assertIn("window", self.default, "h2.json 必须带 window 段（票 03 的可选扩展）")
        window = self.default["window"]
        self.assertEqual(window["frames_aligned"], 61, window)
        self.assertEqual(window["frames_dropped"], 61 // 6, window)
        self.assertEqual(window["frames_analyzed"], 61 - 61 // 6, window)
        self.assertEqual(window["first_analyzed_frame"], 61 // 6, window)
        self.assertFalse(window["explicit"], window)
        self.assertIn("segments", window, window)
        # alignment 记的是**对齐**的事实（不动），window 记的是**判定**用了哪一段。
        self.assertEqual(self.default["alignment"]["matched_frames"], 61, self.default["alignment"])
        self.assertEqual(self.default["alignment"]["first_frame"], 0, self.default["alignment"])
        self.assertEqual(self.default["alignment"]["last_frame"], 60, self.default["alignment"])
        # 判定用的信号序列就是窗口之后的那一段（长度 = analyzed）。
        self.assertEqual(len(self.default["signal"]["ours_series"]), window["frames_analyzed"])

    def test_the_default_window_is_the_same_as_the_auto_rule(self):
        """同样参数跑两次必须逐字段相同（确定性），而且 auto 与默认是同一件事。"""
        self.assertEqual(self.default["window"], self.auto["window"])
        self.assertEqual(self.default["criteria"], self.auto["criteria"])

    def test_window_zero_keeps_the_transient(self):
        """--window 0 = 不丢暂态：frames_dropped == 0、判定用的就是对齐区间的全部帧。"""
        window = self.zero["window"]
        self.assertEqual(window["frames_dropped"], 0, window)
        self.assertEqual(window["frames_analyzed"], 61, window)
        self.assertEqual(window["first_analyzed_frame"], 0, window)
        self.assertTrue(window["explicit"], window)
        self.assertEqual(self.zero["alignment"]["window_frames_dropped"], 0, self.zero["alignment"])

    def test_the_window_changes_the_conclusion(self):
        """★ 反证 ★ 覆盖窗口之后判定**真的变了**（否则窗口只是个装饰）。

        在 chain-hang 基线（FK 轨迹当 ours）这一组上实测：
          * 默认窗（丢 10 帧）：tau 变成**可测**的 10.9203 s（比值 0.188904 -> FAIL），
            dominant_frequency 比值 1.6 -> **PASS**；
          * --window 0（不丢暂态）：tau 不可测（包络不衰减，斜率 b = 0.0916976 >= 0）-> FAIL，
            dominant_frequency 比值 2.125 -> **FAIL**。
        两侧的失效条数因此不同（1 条 vs 2 条），至少一条判据的判定翻转。
        """
        default_window = self.default["window"]["frames_dropped"]
        zero_window = self.zero["window"]["frames_dropped"]
        self.assertNotEqual(default_window, zero_window)
        self.assertNotEqual(self.default["criteria"], self.zero["criteria"],
                            "同一个输入、只差窗口，判据的实测值必须不同")
        flipped = [ident for ident in self.verdicts(self.default)
                   if self.verdicts(self.default)[ident] != self.verdicts(self.zero)[ident]]
        self.assertTrue(flipped, "至少有一条判据的判定应当随窗口翻转：%r vs %r"
                        % (self.verdicts(self.default), self.verdicts(self.zero)))
        # 实测：dominant_frequency 由 FAIL 翻成 PASS（帧 0 附近的暂态把 FFT 的谱峰带到了别的 bin）。
        self.assertEqual(self.verdicts(self.zero)["dominant_frequency"], "FAIL")
        self.assertEqual(self.verdicts(self.default)["dominant_frequency"], "PASS")
        # 总体结论仍然 FAIL（这份 ours 是 FK 轨迹，本来就该 FAIL）—— 窗口没有把诚实状态洗白。
        self.assertEqual(self.default["summary"]["verdict"], "FAIL")
        self.assertEqual(self.zero["summary"]["verdict"], "FAIL")
        self.assertEqual(self.default["summary"]["failed"], 1, self.default["summary"])
        self.assertEqual(self.zero["summary"]["failed"], 2, self.zero["summary"])

    def test_an_explicit_smaller_window_changes_the_numbers_too(self):
        """窗口的另一个取值（--window 30）也必须改变数字：证明 --window 真的被用上了。"""
        proc, payload = compare("win30", BASELINE, CONTROL_OURS, "--window", "30")
        self.assertEqual(payload["window"]["frames_dropped"], 30, payload["window"])
        self.assertEqual(payload["window"]["frames_analyzed"], 31, payload["window"])
        self.assertNotEqual(payload["criteria"], self.default["criteria"])

    def test_negative_window_is_a_usage_error(self):
        """--window 不许是负数：rc=2（用法错误），而且不许写出结果文件。"""
        out = os.path.join(TMP, "h2-negative.json")
        if os.path.exists(out):
            os.remove(out)
        proc = run_tool([COMPARE, "--ours", BASELINE, "--oracle", CONTROL_OURS, "--json", out,
                         "--bone", "リンク4", "--axis", "y", "--window", "-1"])
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertFalse(os.path.isfile(out), "用法错误时不许写 h2.json")

    def test_h2_json_and_stdout_carry_the_frame_zero_sentence(self):
        """「帧 0 的绝对量不可比」这句话必须在 h2.json 与人类可读输出里都在场。"""
        window = self.default["window"]
        self.assertIs(window["frame_zero_absolute_not_comparable"], True, window)
        self.assertIn(FRAME_ZERO_SENTENCE, window["note"], window)
        self.assertIn(FRAME_ZERO_SENTENCE, self.default_proc.stdout, self.default_proc.stdout)
        self.assertIn(FRAME_ZERO_SENTENCE, "\n".join(self.default["notes"]), self.default["notes"])


class ReportWindowTest(unittest.TestCase):
    """报告侧：h2.json 有没有 window 段，报告里都要出现那句话，而且要把窗口如实说出来。"""

    @classmethod
    def setUpClass(cls):
        cls.base = os.path.join(TMP, "report-base")
        shutil.rmtree(cls.base, ignore_errors=True)
        os.makedirs(cls.base)
        proc = run_mmdm("bake", "--model", os.path.join(FIXTURES, "single-body-drop.pmx"),
                        "--motion", os.path.join(FIXTURES, "single-body-drop.vmd"),
                        "--output-dir", cls.base, "--profile", "stable", "--substeps", "2",
                        "--start", "0", "--end", "30")
        assert proc.returncode == 0, proc.stdout + proc.stderr
        cls.manifest = os.path.join(cls.base, "manifest.json")

    def report(self, *extra):
        proc = run_mmdm("report", "--artifacts", self.manifest, *extra)
        return proc

    def report_json(self):
        proc = self.report("--format", "json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        return json.loads(proc.stdout.strip().splitlines()[-1])

    def test_the_sentence_is_there_even_when_h2_is_not_executed(self):
        """默认路径（没有 h2.json = 未执行）里那句话也必须在场 —— 否则它永远不会被人看见。"""
        directory = os.path.join(TMP, "no-h2")
        shutil.rmtree(directory, ignore_errors=True)
        shutil.copytree(self.base, directory)
        manifest = os.path.join(directory, "manifest.json")
        proc = run_mmdm("report", "--artifacts", manifest)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("H2: not executed", proc.stdout)
        self.assertIn(FRAME_ZERO_SENTENCE, proc.stdout, proc.stdout)
        proc = run_mmdm("report", "--artifacts", manifest, "--format", "json")
        document = json.loads(proc.stdout.strip().splitlines()[-1])
        self.assertEqual(document["h2"]["status"], "NOT_EXECUTED", document["h2"])
        self.assertIsNone(document["h2"]["window"], document["h2"])
        self.assertIn(FRAME_ZERO_SENTENCE, document["h2"]["frame_zero_note"], document["h2"]["frame_zero_note"])

    def test_an_executed_h2_report_carries_the_window(self):
        """执行过的那一路：报告必须把 window 段与那句话一起带出来（数字也照抄自 h2.json）。"""
        directory = os.path.join(TMP, "with-h2")
        shutil.rmtree(directory, ignore_errors=True)
        shutil.copytree(self.base, directory)
        out = os.path.join(directory, "h2.json")
        proc = run_tool([COMPARE, "--ours", BASELINE, "--oracle", CONTROL_OURS, "--json", out,
                         "--generated-at", "2026-01-01T00:00:00Z", "--bone", "リンク4", "--axis", "y"])
        self.assertIn(proc.returncode, (0, 1), proc.stdout + proc.stderr)
        manifest = os.path.join(directory, "manifest.json")
        proc = run_mmdm("report", "--artifacts", manifest)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn(FRAME_ZERO_SENTENCE, proc.stdout, proc.stdout)
        self.assertIn("H2 window:", proc.stdout, proc.stdout)
        proc = run_mmdm("report", "--artifacts", manifest, "--format", "json")
        document = json.loads(proc.stdout.strip().splitlines()[-1])
        h2 = document["h2"]
        self.assertEqual(h2["status"], "EXECUTED", h2)
        self.assertTrue(h2["window"]["explicit"] is False, h2["window"])
        self.assertEqual(h2["window"]["frames_dropped"], 61 // 6, h2["window"])
        self.assertEqual(h2["window"]["frames_analyzed"], 61 - 61 // 6, h2["window"])
        self.assertIn(FRAME_ZERO_SENTENCE, h2["frame_zero_note"], h2["frame_zero_note"])

    def test_an_old_h2_json_without_a_window_still_works(self):
        """向前兼容：老 h2.json 没有 window 段 -> window = null，但判据照常显示、那句话照常在。"""
        payload = {"schema": "mmdm.h2/1", "h2_executed": True,
                   "summary": {"verdict": "PASS", "criteria_total": 3, "passed": 3, "failed": 0,
                               "not_executed": 0},
                   "criteria": [{"id": "amplitude", "verdict": "PASS", "ratio": 1.0, "thresholds": [0.8, 1.2]}]}
        directory = os.path.join(TMP, "old-h2")
        shutil.rmtree(directory, ignore_errors=True)
        shutil.copytree(self.base, directory)
        with open(os.path.join(directory, "h2.json"), "w", encoding="utf-8", newline="\n") as handle:
            json.dump(payload, handle, ensure_ascii=False, separators=(",", ":"))
        proc = run_mmdm("report", "--artifacts", os.path.join(directory, "manifest.json"), "--format", "json")
        document = json.loads(proc.stdout.strip().splitlines()[-1])
        h2 = document["h2"]
        self.assertEqual(h2["status"], "EXECUTED", h2)
        self.assertEqual(h2["verdict"], "PASS", h2)
        self.assertIsNone(h2["window"], h2)
        self.assertIn(FRAME_ZERO_SENTENCE, h2["frame_zero_note"], h2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
