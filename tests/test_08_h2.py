#!/usr/bin/env python3
"""票 08（t08b）的 H2 执行状态测试：**机器可断言的「未执行」**，以及它的负对照。

票面的硬要求原文：当 h2.json 不存在或无数据时，报告必须显示 NOT_EXECUTED / not executed，**绝对不许显示 pass**。
本环境无法采集真实 MMD 数据（MMDBridge 是 MMD 的 D3D9 GUI 插件，只在「渲染到 AVI」期间被调用），
所以默认路径就是「未执行」——这条诚实默认必须能被断言，而且必须**骗不过去**：

  * 没有 h2.json / 空对象 / 坏 JSON / schema 不对 / h2_executed 不是 true / verdict 不是 PASS|FAIL
    —— 全部 NOT_EXECUTED，一律不可能是 PASS；
  * 特别地：一份自称 summary.verdict=PASS、criteria 三条全 PASS，但 h2_executed=false 的文件必须仍是
    NOT_EXECUTED，且报告里不许带出任何判据（未执行不可能被渲染成 pass）；
  * 负对照（票面要求）：手工塞一份**真的能执行**的 h2.json 进去 -> 必须变成 EXECUTED 并显示 PASS/FAIL，
    再把文件拿掉 -> 立刻回到 NOT_EXECUTED（状态是文件的函数，不是进程的）；
  * 用票 09 的比较器**真的产出**两份 h2.json（缺 oracle -> rc=3/NOT_EXECUTED；自比 -> rc=0/PASS），
    报告必须如实显示，并在 provenance.synthetic=true 时给出「这不是真实 MMD 数据」的警告。

产物写在 build/test-tmp/t08-h2 下（绝对路径；运行期环境是空的）。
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
TMP = os.path.join(ROOT, "build", "test-tmp", "t08-h2")
MODEL = os.path.join("assets", "fixtures", "single-body-drop.pmx")
MOTION = os.path.join("assets", "fixtures", "single-body-drop.vmd")
BASELINE = os.path.join(ROOT, "assets", "oracle", "synthetic", "chain-hang.dump_bones.jsonl")
FAKE_ORACLE = os.path.join(ROOT, "scripts", "h2_make_fake_oracle.py")
COMPARE = os.path.join(ROOT, "scripts", "h2_compare.py")


def run_mmdm(*argv, cwd=None, timeout=600):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=cwd or ROOT)


def run_tool(argv, timeout=600):
    return subprocess.run([PYTHON, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=ROOT)


def bake_manifest(out_dir):
    proc = subprocess.run([MMDM, "bake", "--model", MODEL, "--motion", MOTION, "--output-dir", out_dir,
                           "--profile", "stable", "--substeps", "2", "--start", "0", "--end", "30"],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600,
                          cwd=ROOT)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    return out_dir


def report(manifest, *extra, cwd=None):
    proc = run_mmdm("report", "--artifacts", manifest, "--format", "json", *extra, cwd=cwd)
    document = None
    if proc.stdout.strip():
        document = json.loads(proc.stdout.strip().splitlines()[-1])
    return proc, document


class H2Case(unittest.TestCase):
    """共同的脚手架：每个用例一个干净的产物目录（manifest + 烘出的 VMD 复制过去）。"""

    @classmethod
    def setUpClass(cls):
        if os.path.isdir(TMP):
            shutil.rmtree(TMP)
        os.makedirs(TMP)
        cls.base = bake_manifest(os.path.join(TMP, "base"))
        cls.counter = 0

    def fresh_dir(self, name=None):
        """把 manifest + 产物复制到一个新目录；h2.json 由用例自己决定放不放。"""
        cls = type(self)
        cls.counter = getattr(cls, "counter", 0) + 1
        target = os.path.join(TMP, name or ("case-%d" % cls.counter))
        os.makedirs(target, exist_ok=True)
        for file in ("manifest.json", "single-body-drop_baked.vmd"):
            shutil.copy2(os.path.join(self.base, file), os.path.join(target, file))
        # 复制过来的 manifest 记的是「相对仓库根」的输入路径；重写成相对**它自己的新目录**，
        # 这样 report 在任意 cwd 下都能解析（这也正是 t08b1 的 compose 干的事）。
        manifest_path = os.path.join(target, "manifest.json")
        with open(manifest_path, "r", encoding="utf-8") as handle:
            manifest = json.load(handle)
        for entry in manifest["inputs"]:
            entry["path"] = os.path.relpath(os.path.join(ROOT, entry["path"]), target).replace(os.sep, "/")
        with open(manifest_path, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(manifest, handle, ensure_ascii=False, separators=(",", ":"))
            handle.write("\n")
        return target

    def write_h2(self, directory, payload, raw=None):
        path = os.path.join(directory, "h2.json")
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            if raw is not None:
                handle.write(raw)
            else:
                json.dump(payload, handle, ensure_ascii=False, separators=(",", ":"))
                handle.write("\n")
        return path

    def assert_not_executed(self, document):
        h2 = document["h2"]
        self.assertEqual(h2["status"], "NOT_EXECUTED", h2)
        self.assertEqual(h2["verdict"], "NOT_EXECUTED", h2)
        self.assertIs(h2["executed"], False, h2)
        self.assertNotEqual(h2["verdict"], "PASS")
        self.assertEqual(h2["criteria"], [], "未执行时不许带出任何判据")
        self.assertNotEqual(h2["reason"], "", "未执行必须给理由")


class H2NotExecutedTest(H2Case):
    """默认路径：没有可用数据 -> NOT_EXECUTED（而且绝不可能是 pass）。"""

    def test_no_file_at_all(self):
        directory = self.fresh_dir()
        proc, document = report(os.path.join(directory, "manifest.json"))
        self.assertEqual(proc.returncode, 0, "H2 未执行不影响 H1 的结论")
        self.assert_not_executed(document)
        self.assertIn("does not exist", document["h2"]["detail"])

    def test_text_mode_says_not_executed(self):
        directory = self.fresh_dir()
        proc = run_mmdm("report", "--artifacts", os.path.join(directory, "manifest.json"))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("H2: not executed", proc.stdout)
        self.assertIn("NOT_EXECUTED", proc.stdout)
        self.assertNotIn("H2 PASS", proc.stdout)

    def test_empty_object(self):
        directory = self.fresh_dir()
        self.write_h2(directory, {})
        _, document = report(os.path.join(directory, "manifest.json"))
        self.assert_not_executed(document)
        self.assertIn("mmdm.h2/1", document["h2"]["detail"])

    def test_executed_false_with_a_pass_verdict_is_still_not_executed(self):
        """最关键的一条：文件自称 summary.verdict=PASS，但 h2_executed=false —— 不许变成 pass。"""
        directory = self.fresh_dir()
        self.write_h2(directory, {
            "schema": "mmdm.h2/1",
            "h2_executed": False,
            "not_executed_reason": "oracle 未采集",
            "summary": {"verdict": "PASS", "criteria_total": 3, "passed": 3, "failed": 0, "not_executed": 0},
            "criteria": [{"id": "amplitude", "verdict": "PASS", "ratio": 1.0, "thresholds": [0.8, 1.2]},
                         {"id": "decay_tau", "verdict": "PASS", "ratio": 1.0, "thresholds": [0.7, 1.3]},
                         {"id": "dominant_frequency", "verdict": "PASS", "ratio": 1.0, "thresholds": [0.5, 2.0]}],
        })
        _, document = report(os.path.join(directory, "manifest.json"))
        self.assert_not_executed(document)
        self.assertEqual(document["h2"]["summary"]["passed"], 0)
        self.assertIn("h2_executed=false", document["h2"]["detail"])

    def test_executed_true_without_a_verdict(self):
        directory = self.fresh_dir()
        self.write_h2(directory, {"schema": "mmdm.h2/1", "h2_executed": True, "summary": {}})
        _, document = report(os.path.join(directory, "manifest.json"))
        self.assert_not_executed(document)
        self.assertIn("summary.verdict", document["h2"]["detail"])

    def test_executed_true_with_an_empty_verdict(self):
        directory = self.fresh_dir()
        self.write_h2(directory, {"schema": "mmdm.h2/1", "h2_executed": True, "summary": {"verdict": ""}})
        _, document = report(os.path.join(directory, "manifest.json"))
        self.assert_not_executed(document)

    def test_non_boolean_h2_executed(self):
        directory = self.fresh_dir()
        self.write_h2(directory, {"schema": "mmdm.h2/1", "h2_executed": "yes", "summary": {"verdict": "PASS"}})
        _, document = report(os.path.join(directory, "manifest.json"))
        self.assert_not_executed(document)
        self.assertIn("not a boolean", document["h2"]["detail"])

    def test_wrong_schema(self):
        directory = self.fresh_dir()
        self.write_h2(directory, {"schema": "mmdm.other/9", "h2_executed": True, "summary": {"verdict": "PASS"}})
        _, document = report(os.path.join(directory, "manifest.json"))
        self.assert_not_executed(document)
        self.assertIn("mmdm.other/9", document["h2"]["detail"])

    def test_invalid_json(self):
        directory = self.fresh_dir()
        self.write_h2(directory, None, raw="{ this is not json")
        _, document = report(os.path.join(directory, "manifest.json"))
        self.assert_not_executed(document)
        self.assertIn("not a valid JSON object", document["h2"]["reason"])


class H2ExecutedTest(H2Case):
    """负对照：手工/真的塞一份可执行的 h2.json -> 必须变成 EXECUTED。"""

    def run_compare(self, directory, *args):
        out = os.path.join(directory, "h2.json")
        proc = run_tool([COMPARE, "--json", out, "--generated-at", "2026-01-01T00:00:00Z", "--quiet", *args])
        return proc, out

    def test_a_real_comparator_run_without_oracle_is_not_executed(self):
        """票 09 的比较器在缺 oracle 时自己写的 h2.json（rc=3）—— 报告必须如实显示未执行。"""
        directory = self.fresh_dir()
        proc, out = self.run_compare(directory, "--ours", BASELINE)
        self.assertEqual(proc.returncode, 3, proc.stdout + proc.stderr)
        payload = json.load(open(out, encoding="utf-8"))
        self.assertIs(payload["h2_executed"], False)
        _, document = report(os.path.join(directory, "manifest.json"))
        self.assert_not_executed(document)
        self.assertIn("oracle", document["h2"]["reason"])

    def test_a_real_comparator_run_with_data_becomes_executed(self):
        """自比（合成对照）-> rc=0/PASS，报告必须翻成 EXECUTED 并列出判据与允许区间。"""
        directory = self.fresh_dir()
        ours = os.path.join(directory, "ours.jsonl")
        identity = os.path.join(directory, "identity.jsonl")
        model_args = ["--baseline", BASELINE, "--amp", "0.6", "--tau", "1.5", "--freq", "1.0",
                      "--bone", "リンク4", "--axis", "y"]
        for out in (ours, identity):
            proc = run_tool([FAKE_ORACLE, "--out", out, *model_args])
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        # 比较器会读 oracle 旁边的 provenance.json：写一份说明这确实是合成对照（不是真 MMD 数据），
        # 报告必须把这条前提带出来。
        with open(os.path.join(directory, "provenance.json"), "w", encoding="utf-8", newline="\n") as handle:
            json.dump({"schema": "mmdm.oracle.provenance/1", "synthetic": True, "collected": False}, handle)
        proc, out = self.run_compare(directory, "--ours", ours, "--oracle", identity,
                                     "--bone", "リンク4", "--axis", "y")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        _, document = report(os.path.join(directory, "manifest.json"))
        h2 = document["h2"]
        self.assertEqual(h2["status"], "EXECUTED", h2)
        self.assertEqual(h2["verdict"], "PASS", h2)
        self.assertIs(h2["executed"], True)
        self.assertEqual([c["id"] for c in h2["criteria"]], ["amplitude", "decay_tau", "dominant_frequency"])
        for criterion in h2["criteria"]:
            self.assertEqual(criterion["verdict"], "PASS", criterion)
            self.assertAlmostEqual(criterion["ratio"], 1.0, places=9)
            self.assertEqual(len(criterion["thresholds"]), 2, criterion)
        # 合成对照必须带上前提（票 09 的接口说明第 4 条）。
        self.assertIs(h2["synthetic"], True)
        text = run_mmdm("report", "--artifacts", os.path.join(directory, "manifest.json")).stdout
        self.assertIn("H2 PASS", text)
        self.assertIn("synthetic", text)
        # 已执行时文本里不许出现「未执行」的字样：让"报告里有没有未执行"成为机器可判的信号。
        self.assertNotIn("not executed", text)
        self.assertNotIn("NOT_EXECUTED", text)

    def test_a_hand_written_h2_json_flips_the_state(self):
        """手工塞一份「已执行」的 h2.json：必须变成 EXECUTED（这是票面要求的负对照）。"""
        directory = self.fresh_dir()
        manifest = os.path.join(directory, "manifest.json")
        _, before = report(manifest)
        self.assert_not_executed(before)
        self.write_h2(directory, {
            "schema": "mmdm.h2/1",
            "generated_at": "2026-01-01T00:00:00Z",
            "h2_executed": True,
            "not_executed_reason": None,
            "summary": {"verdict": "FAIL", "criteria_total": 1, "passed": 0, "failed": 1, "not_executed": 0},
            "criteria": [{"id": "amplitude", "verdict": "FAIL", "ours": 2.0, "oracle": 1.0, "ratio": 2.0,
                          "thresholds": [0.8, 1.2], "unit": "mmd units", "reason": "too big"}],
        })
        proc, after = report(manifest)
        self.assertEqual(proc.returncode, 0, "H2 的 FAIL 不改 H1 的退出码")
        self.assertEqual(after["h2"]["status"], "EXECUTED")
        self.assertEqual(after["h2"]["verdict"], "FAIL")
        self.assertIs(after["h2"]["executed"], True)
        self.assertEqual(after["h2"]["criteria"][0]["ratio"], 2.0)
        self.assertEqual(after["h2"]["criteria"][0]["thresholds"], [0.8, 1.2])
        # 拿掉文件 -> 立刻回到未执行（状态是文件的函数）。
        os.remove(os.path.join(directory, "h2.json"))
        _, again = report(manifest)
        self.assert_not_executed(again)


class H2ExitCodePolicyTest(H2Case):
    """退出码策略：默认 rc 只由 H1 决定；--require-h2 打开后 H2 的 FAIL/NOT_EXECUTED 也要挡。"""

    @staticmethod
    def _h2(verdict):
        return {"schema": "mmdm.h2/1", "h2_executed": True,
                "summary": {"verdict": verdict, "criteria_total": 1, "passed": 1 if verdict == "PASS" else 0,
                            "failed": 0 if verdict == "PASS" else 1, "not_executed": 0},
                "criteria": [{"id": "amplitude", "verdict": verdict, "ratio": 1.0, "thresholds": [0.8, 1.2]}]}

    def test_h2_fail_without_the_switch_is_still_rc0(self):
        directory = self.fresh_dir()
        self.write_h2(directory, self._h2("FAIL"))
        proc, document = report(os.path.join(directory, "manifest.json"))
        self.assertEqual(proc.returncode, 0, "默认（ADR-0001：H1 硬、H2 松）rc 只由 H1 决定")
        self.assertEqual(document["h2"]["verdict"], "FAIL")
        self.assertEqual(document["h1"]["verdict"], "PASS")
        # 读的人要能分辨「rc=0 是因为没问题」还是「因为没开开关」。
        self.assertIs(document["require_h2"], False)
        self.assertIn("h1 only", document["exit_code_policy"])
        self.assertIs(document["ok"], True)

    def test_h2_fail_with_the_switch_is_rc1(self):
        directory = self.fresh_dir()
        self.write_h2(directory, self._h2("FAIL"))
        proc, document = report(os.path.join(directory, "manifest.json"), "--require-h2", "1")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertEqual(document["h1"]["verdict"], "PASS", "判定本身没变，变的是退出码策略")
        self.assertEqual(document["h2"]["verdict"], "FAIL")
        self.assertIs(document["ok"], False)
        self.assertIs(document["require_h2"], True)
        self.assertIn("--require-h2", document["exit_code_policy"])
        # JSON 模式下 stdout 只有一份 JSON，人读的失败行走 stderr（与 inspect/report 的既有约定一致）。
        self.assertIn("--require-h2 is on and H2 is EXECUTED/FAIL", proc.stderr)
        # 文本模式里这条同样要在 stdout 上看得见。
        text = run_mmdm("report", "--artifacts", os.path.join(directory, "manifest.json"), "--require-h2", "1")
        self.assertEqual(text.returncode, 1)
        self.assertIn("exit code policy: H1 and H2", text.stdout)
        self.assertIn("--require-h2 is on and H2 is EXECUTED/FAIL", text.stdout)

    def test_h2_not_executed_with_the_switch_is_rc1(self):
        directory = self.fresh_dir()   # 故意不写 h2.json -> NOT_EXECUTED
        proc, document = report(os.path.join(directory, "manifest.json"), "--require-h2", "1")
        self.assertEqual(proc.returncode, 1, "「没执行」最容易被误当成「没问题」，所以开关打开时它也要挡")
        self.assertEqual(document["h2"]["status"], "NOT_EXECUTED")
        self.assertEqual(document["h1"]["verdict"], "PASS")
        self.assertIs(document["ok"], False)
        text = run_mmdm("report", "--artifacts", os.path.join(directory, "manifest.json"), "--require-h2", "1").stdout
        self.assertIn("exit code policy: H1 and H2", text)
        self.assertIn("not executed", text)

    def test_h2_pass_with_the_switch_is_rc0(self):
        directory = self.fresh_dir()
        self.write_h2(directory, self._h2("PASS"))
        proc, document = report(os.path.join(directory, "manifest.json"), "--require-h2", "1")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIs(document["require_h2"], True)
        self.assertIs(document["ok"], True)

    def test_explicit_zero_is_the_same_as_the_default(self):
        directory = self.fresh_dir()
        self.write_h2(directory, self._h2("FAIL"))
        proc, document = report(os.path.join(directory, "manifest.json"), "--require-h2", "0")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIs(document["require_h2"], False)

    def test_a_bad_switch_value_is_rejected(self):
        directory = self.fresh_dir()
        proc = run_mmdm("report", "--artifacts", os.path.join(directory, "manifest.json"), "--require-h2", "maybe")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("--require-h2 expects 1 or 0", proc.stderr or proc.stdout)

    def test_h1_fail_still_fails_without_the_switch(self):
        """(b) 不再依赖"某个样机天然会 FAIL"，改成**注入式**：人工把一份样本 JSONL 的一帧平移推超阈值。

        因票 02 的 ①（地面不再被冻住、动作改成整机竖直纯平移 +0.7）这条原来用的 --converge-limit 0.01
        不再判红（末段相对速度 18.8965 -> 7.23282785e-04）。"样机刚好会 FAIL"这种前提本身就是红灯站在
        样机状态上，所以现在直接喂一份被改坏的 --samples：帧 5 的平移 +50 单位 ⇒ displacement_bounded
        （上限 5）与 velocity_bounded（上限 98，50*fps=1500）必然红，与样机当前是什么样子无关。
        """
        directory = self.fresh_dir()
        manifest = os.path.join(directory, "manifest.json")
        raw = os.path.join(directory, "samples.jsonl")
        patched = os.path.join(directory, "samples-over-limit.jsonl")
        proc = run_mmdm("dump_bones", "--model", MODEL, "--motion", MOTION, "--start", "0", "--end", "30",
                        "--output", raw, "--format", "json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        with open(raw, "r", encoding="utf-8") as source, open(patched, "w", encoding="utf-8",
                                                              newline="\n") as target:
            for line in source:
                sample = json.loads(line)
                if sample["frame"] == 5:
                    sample["m"][3] += 50.0     # 平移分量，制造一次 50 单位的瞬移
                target.write(json.dumps(sample, ensure_ascii=False, separators=(",", ":")) + "\n")
        proc, document = report(manifest, "--samples", patched)
        self.assertEqual(proc.returncode, 1, proc.stdout)
        self.assertEqual(document["h1"]["verdict"], "FAIL")
        failed = [c["id"] for c in document["h1"]["criteria"] if c["verdict"] == "FAIL"]
        self.assertIn("displacement_bounded", failed, failed)
        self.assertIn("velocity_bounded", failed, failed)
        self.assertGreater(document["h1"]["stats"]["max_displacement"], 5.0, document["h1"]["stats"])
        self.assertIs(document["require_h2"], False)


class H2PathTest(H2Case):
    """h2.json 从哪来：manifest 目录优先、cwd 兜底、--h2 覆盖。"""

    def test_default_lookup_is_next_to_the_manifest(self):
        directory = self.fresh_dir()
        self.write_h2(directory, {"schema": "mmdm.h2/1", "h2_executed": True, "summary": {"verdict": "PASS"},
                                  "criteria": []})
        _, document = report(os.path.join(directory, "manifest.json"))
        self.assertEqual(document["h2"]["status"], "EXECUTED")

    def test_manifest_directory_wins_over_the_cwd(self):
        directory = self.fresh_dir()
        self.write_h2(directory, {"schema": "mmdm.h2/1", "h2_executed": True, "summary": {"verdict": "FAIL"},
                                  "criteria": []})
        elsewhere = os.path.join(TMP, "cwd-decoy")
        os.makedirs(elsewhere, exist_ok=True)
        self.write_h2(elsewhere, {"schema": "mmdm.h2/1", "h2_executed": True, "summary": {"verdict": "PASS"},
                                  "criteria": []})
        _, document = report(os.path.join(directory, "manifest.json"), cwd=elsewhere)
        self.assertEqual(document["h2"]["verdict"], "FAIL", "必须用 manifest 旁边那一份")

    def test_cwd_is_the_fallback(self):
        directory = self.fresh_dir()
        elsewhere = os.path.join(TMP, "cwd-fallback")
        os.makedirs(elsewhere, exist_ok=True)
        self.write_h2(elsewhere, {"schema": "mmdm.h2/1", "h2_executed": True, "summary": {"verdict": "PASS"},
                                  "criteria": []})
        _, document = report(os.path.join(directory, "manifest.json"), cwd=elsewhere)
        self.assertEqual(document["h2"]["status"], "EXECUTED")

    def test_explicit_h2_path(self):
        directory = self.fresh_dir()
        custom = os.path.join(TMP, "explicit-h2.json")
        with open(custom, "w", encoding="utf-8", newline="\n") as handle:
            json.dump({"schema": "mmdm.h2/1", "h2_executed": True, "summary": {"verdict": "FAIL"}, "criteria": []},
                      handle)
        _, document = report(os.path.join(directory, "manifest.json"), "--h2", custom)
        self.assertEqual(document["h2"]["verdict"], "FAIL")
        self.assertEqual(document["h2"]["path"], custom)


if __name__ == "__main__":
    unittest.main()
