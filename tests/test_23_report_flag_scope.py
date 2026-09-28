#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 23：操作子**无法履行**的 flag 不许静默忽略（rc=2 + 一行点名信息）。

实测事故（tech lead 在最终验收时把自己骗了一次，本文件把它钉死）：

    mmdm report --verify <manifest> --h1-mode replay
      -> 改前 rc=0，而且输出里**根本没有 H1 段**（--h1-mode 只有在真的会算 H1 的入口下才有意义，
         也就是 --artifacts / --samples）。rc=0 只是"清单摘要校验通过"，却被读成
         "H1 stability PASS"（真实情况：stability 那条是 rc=1 FAIL、replay 才是 rc=0 PASS）。

本文件钉三态：

  ① 越界 flag ⇒ rc=2，stderr/stdout 同时点名那个 flag 与 --artifacts（它需要什么才能生效）；
  ② 正对照：--artifacts <m> --h1-mode replay ⇒ 输出里**确实有 H1 段**，且 rc = **真实判定**
     （同一份数据 stability rc=1 / replay rc=0；rc 不是"跑完了"）；
  ③ 纯 --verify <m> 与纯 --artifacts <m> 照旧（既有合法组合零变化）。

反证（票面记录）：把 src/cli/main.cpp + src/report/report_operator.cpp 里的守卫短路 ->
① 当场变红（回到 rc=0 且无 H1 段）。本文件里没有"临时开关"，反证是手工做一次并记在票面。

测试缝照旧只有 CLI（plan §7）：只跑 subprocess，断言 rc 与 stdout/stderr。
产物写在 build/test-tmp/t23-flag-scope 下（绝对路径；运行期环境是空的）。
"""
import json
import os
import re
import shutil
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
TMP = os.path.join(ROOT, "build", "test-tmp", "t23-flag-scope")
MODEL = os.path.join("assets", "fixtures", "single-body-drop.pmx")
MOTION = os.path.join("assets", "fixtures", "single-body-drop.vmd")
START, END = 0, 30


def run_mmdm(*argv, cwd=None, timeout=600):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=cwd or ROOT)


def bake(out_dir):
    os.makedirs(out_dir, exist_ok=True)
    proc = run_mmdm("bake", "--model", MODEL, "--motion", MOTION, "--output-dir", out_dir,
                    "--profile", "stable", "--substeps", "2", "--start", str(START), "--end", str(END))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    return os.path.join(out_dir, "manifest.json"), os.path.join(out_dir, "single-body-drop_baked.vmd")


def report_json(manifest, *extra):
    """--artifacts + --format json；返回 (proc, document)。"""
    proc = run_mmdm("report", "--artifacts", manifest, "--format", "json", *extra)
    document = None
    if proc.stdout.strip():
        try:
            document = json.loads(proc.stdout.strip().splitlines()[-1])
        except ValueError:
            document = None
    return proc, document


_PRODUCTS = {}


def products():
    """跑一次 bake + dump_bones，之后复用（多个用例类共用）。"""
    if _PRODUCTS:
        return _PRODUCTS
    if os.path.isdir(TMP):
        shutil.rmtree(TMP)
    os.makedirs(TMP)
    manifest, baked_vmd = bake(os.path.join(TMP, "drop"))
    bones = os.path.join(TMP, "bones.jsonl")
    proc = run_mmdm("dump_bones", "--model", MODEL, "--motion", baked_vmd, "--start", str(START),
                    "--end", str(END), "--output", bones, "--format", "json")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    # 「这条动作永远不会停」：逐帧把 落下物 往上平移 0.05 -> 末段速度超阈值。
    # 手法与 tests/test_08_h1.py 的 mode-never-stops 相同：同一份 manifest，stability FAIL / replay PASS。
    never_stops = os.path.join(TMP, "never-stops.jsonl")
    with open(bones, "r", encoding="utf-8") as source, open(never_stops, "w", encoding="utf-8",
                                                           newline="\n") as target:
        for line in source:
            sample = json.loads(line)
            if sample["bone"] == "落下物":
                sample["m"][7] += 0.05 * sample["frame"]
            target.write(json.dumps(sample, ensure_ascii=False, separators=(",", ":")) + "\n")
    _PRODUCTS.update({"manifest": manifest, "bones": bones, "never_stops": never_stops})
    return _PRODUCTS


class OutOfScopeFlagGuardTest(unittest.TestCase):
    """① 越界 flag 一律 rc=2 + 点名；合法的纯 --verify 零变化。"""

    @classmethod
    def setUpClass(cls):
        cls.manifest = products()["manifest"]

    def test_h1_mode_with_verify_is_rejected_and_names_flag_and_requirement(self):
        proc = run_mmdm("report", "--verify", self.manifest, "--h1-mode", "replay")
        text = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 2, text)
        self.assertIn("--h1-mode", text)
        self.assertIn("--artifacts", text, "报错必须说清它需要什么才能生效")
        self.assertIn("no effect", text)
        self.assertNotIn("[OK]", proc.stdout, "不许一边报错一边留一行绿色")

    def test_every_h1_only_flag_is_rejected_with_verify(self):
        for flag, value in (("--velocity-limit", "1"), ("--converge-limit", "0.5"),
                            ("--displacement-limit", "10"), ("--penetration-limit", "1"),
                            ("--penetration-tolerance", "0.05"), ("--persistent-frames", "10"),
                            ("--absolute-speed", "1"), ("--model", MODEL), ("--samples", self.manifest)):
            proc = run_mmdm("report", "--verify", self.manifest, flag, value)
            text = proc.stdout + proc.stderr
            self.assertEqual(proc.returncode, 2, "%s: %s" % (flag, text))
            self.assertIn(flag, text, text)
            self.assertIn("--artifacts", text, text)

    def test_flags_of_other_modes_are_rejected_too(self):
        # 守卫不是 H1 专用：--output 只有 --artifacts 会写，--manifest 模式下给它就是空转。
        proc = run_mmdm("report", "--manifest", self.manifest, "--output", os.path.join(TMP, "out.json"))
        text = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 2, text)
        self.assertIn("--output", text)
        self.assertIn("--artifacts", text)
        # 反过来也一样：--compose 的 --from 在 --verify 下没有意义。
        proc = run_mmdm("report", "--verify", self.manifest, "--from", self.manifest)
        text = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 2, text)
        self.assertIn("--from", text)
        self.assertIn("--compose", text)

    def test_an_empty_value_is_not_silently_dropped(self):
        # shell 里展开一个未定义的变量：--h1-mode "" —— 空值会被算子当成"没给"，同样拒绝。
        proc = run_mmdm("report", "--verify", self.manifest, "--h1-mode", "")
        text = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 2, text)
        self.assertIn("--h1-mode", text)
        self.assertIn("empty value", text)

    def test_plain_verify_is_unchanged(self):
        proc = run_mmdm("report", "--verify", self.manifest)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("[OK] report --verify", proc.stdout)

    def test_plain_artifacts_is_unchanged(self):
        proc, document = report_json(self.manifest)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("h1", document)
        self.assertEqual(document["h1"]["mode"], "stability")


class ExitCodeIsTheVerdictTest(unittest.TestCase):
    """② 正对照：--artifacts + --h1-mode 真的算 H1；rc = 真实判定，不是"跑了就算过"。"""

    @classmethod
    def setUpClass(cls):
        cls.manifest = products()["manifest"]
        cls.never_stops = products()["never_stops"]

    def test_the_h1_section_is_really_there_in_text_mode(self):
        # 改前那条 rc=0 的调用输出里没有这一段；现在同样的入口（--artifacts）必须算 H1。
        proc = run_mmdm("report", "--artifacts", self.manifest, "--samples", self.never_stops,
                        "--h1-mode", "replay")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("[INFO] H1 PASS", proc.stdout)
        self.assertIn("H1 mode: replay", proc.stdout)
        self.assertIn("H1 criterion", proc.stdout)

    def test_the_exit_code_follows_the_verdict_not_the_run(self):
        # 同一份 manifest、同一份逐帧世界矩阵：stability 判 FAIL（rc=1），replay 判 PASS（rc=0）。
        stability_proc, stability = report_json(self.manifest, "--samples", self.never_stops)
        self.assertEqual(stability_proc.returncode, 1, stability_proc.stdout + stability_proc.stderr)
        self.assertEqual(stability["h1"]["verdict"], "FAIL")
        self.assertEqual(stability["h1"]["mode"], "stability")

        replay_proc, replay = report_json(self.manifest, "--samples", self.never_stops, "--h1-mode", "replay")
        self.assertEqual(replay_proc.returncode, 0, replay_proc.stdout + replay_proc.stderr)
        self.assertEqual(replay["h1"]["verdict"], "PASS")
        # replay 不是"跑了就绿"：收紧阈值后同一模式立刻变红（rc 仍然来自判定）。
        tight_proc, tight = report_json(self.manifest, "--samples", self.never_stops, "--h1-mode", "replay",
                                        "--velocity-limit", "1")
        self.assertEqual(tight_proc.returncode, 1, tight_proc.stdout + tight_proc.stderr)
        self.assertEqual(tight["h1"]["verdict"], "FAIL")
        self.assertIn("velocity_bounded", [c["id"] for c in tight["h1"]["criteria"] if c["verdict"] == "FAIL"])


class HelpStatesTheConstraintTest(unittest.TestCase):
    """④ 票 E1 的 help 不能滞后：'某个 flag 需要另一个 flag' 必须写在 help 里（否则就是新的谎言）。"""

    def test_help_names_the_entry_point_a_scoped_flag_needs(self):
        for argv in (("--help", "report"), ("report", "--help"), ("help", "report")):
            proc = run_mmdm(*argv)
            self.assertEqual(proc.returncode, 0, "%r -> %s%s" % (argv, proc.stdout, proc.stderr))
            self.assertIn("only honored by --artifacts <manifest.json>", proc.stdout)
        proc = run_mmdm("report", "--help")
        # 只看参数行（usage 行里也出现同样的名字，那不是"约束"的说明书）
        lines = [line for line in proc.stdout.splitlines() if re.match(r"^\s+--h1-mode\b", line)]
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("--artifacts", lines[0])
        lines = [line for line in proc.stdout.splitlines() if re.match(r"^\s+--velocity-limit\b", line)]
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("--artifacts", lines[0])

    def test_extra_arguments_after_help_are_rejected_not_dropped(self):
        # 同一纪律落在 CLI 前端本身：多出来的参数过去被静默丢弃（rc=0）。
        proc = run_mmdm("--help", "report", "junk")
        text = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 2, text)
        self.assertIn("junk", text)
        # 合法写法零变化。
        proc = run_mmdm("--help", "report")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("only honored by --artifacts", proc.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
