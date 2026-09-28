#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""`--help` 必须真的把 `OperatorParam::help` 渲染出来（ADR-0007：算子表是唯一的用户可见契约）。

背景：`src/operators/registry.h:28` 早就声明了 `help` 字段、每张参数表也都写了帮助文本，
但**全仓没有任何地方读它** —— 也就是说"写在源码里的契约"用户看不到。本文件把这件事接上电：

  * `mmdm --help`（全局）必须给每个算子列出参数名 + `<value>`/(flag) + required|optional + help 文本；
  * `mmdm <op> --help` / `mmdm --help <op>` / `mmdm help <op>` 三种写法必须给同一条文本；
  * 断言里钉的是**具体字符串**（D2 给 `--start` 写的那句），所以把渲染那几行短路掉就会红；
  * `--help` **只读注册表**：在空目录里跑不许产生任何文件、不许出现算子的运行日志（`[OK]`）。

测试缝照旧只有 CLI（plan §7）：只跑 subprocess。
"""
import os
import re
import shutil
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
TMP = os.path.join(ROOT, "build", "test-tmp", "cli-operator-help")

# ★ 票 03（ADR-0009）之后这两个算子的 --start 帮助文本**不再逐字相同** ★
#   * bake 的 --start 把新的起始帧语义写明：初态取自**这一帧的动画姿态** + 零速度，
#     而且**这一帧内不推进物理**（该帧输出逐位等于 FK 姿态），起始帧记进 manifest.physics.start_frame；
#   * dump_bones 的 --start 还是一句"从这里开始模拟"（它的文件归票 04/11，本票不动）——
#     那句话现在**不完整**（它没说起始帧内不推进物理），但也没有说错。
# 这条差异是**本票有意留下的**（票面要求 bake 的帮助文本补上那一条），要统一得由 tech lead 派票。
BAKE_START_HELP = ("the START FRAME (default 0, ADR-0009): the physics world is REBUILT here from THIS frame's "
                   "animated pose with zero velocities, and physics is NOT advanced within the start frame -- "
                   "that frame's output is bit-equal to its FK pose, so the physics starts on the next frame. "
                   "This means 'start simulating here', NOT 'clip out a range' -- to clip, bake/evaluate 0..end "
                   "and cut afterwards. The start frame is recorded in manifest.json physics.start_frame")
DUMP_BONES_START_HELP = ("first frame to simulate from (default 0); the physics world is REBUILT at this frame "
                         "(velocities start from zero), so this means 'start simulating here', NOT 'clip out a range' "
                         "-- to clip, bake/evaluate 0..end and cut afterwards")


def run_mmdm(*argv, cwd=None, timeout=300):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=cwd or ROOT)


def global_help_blocks(stdout):
    """把 `mmdm --help` 的输出切成 {算子名: 该块的正文}（算子头 = 顶格两空格的 `  <name> ...`）。"""
    blocks, current, inside = {}, None, False
    for line in stdout.splitlines():
        if line == "operators:":
            inside = True
            continue
        if not inside:
            continue
        if line.startswith("  ") and not line.startswith("    ") and line.strip():
            current = line.strip().split()[0]
            blocks[current] = []
        elif current is not None:
            blocks[current].append(line)
    return {name: "\n".join(body) for name, body in blocks.items()}


class OperatorHelpTest(unittest.TestCase):

    def test_global_help_renders_names_types_requiredness_and_help_text(self):
        proc = run_mmdm("--help")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        out = proc.stdout
        self.assertIn("usage", out)
        # 名字 + 类型
        self.assertIn("--start <value>", out)
        self.assertIn("--model <value>", out)
        # 必填 / 可选
        self.assertRegex(out, r"--model <value>\s+required")
        self.assertRegex(out, r"--start <value>\s+optional")
        # ★ help 文本本身（把渲染短路掉 -> 这里红）★ 两个算子各自的 --start 文本都在全局帮助里。
        self.assertIn(BAKE_START_HELP, out)
        self.assertIn(DUMP_BONES_START_HELP, out)

    def test_every_operator_block_carries_a_params_section(self):
        """不许只给一部分算子渲染帮助：全局帮助里每个算子块都要有 params: 与小节里的 help 行。"""
        proc = run_mmdm("--help")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        blocks = global_help_blocks(proc.stdout)
        self.assertIn("bake", blocks)
        self.assertIn("dump_bones", blocks)
        self.assertIn("report", blocks)
        self.assertGreaterEqual(len(blocks), 10, sorted(blocks))
        for name, body in blocks.items():
            self.assertIn("params:", body, "%s 的块里没有 params: 小节" % name)
            if "(none)" in body:
                continue   # 无参数算子（version）显式写 (none)，不是"没渲染"
            param_lines = [line for line in body.splitlines()
                           if re.match(r"^\s+--\S+\s+(<value>|\(flag\))\s+(required|optional)\b", line)]
            self.assertTrue(param_lines, "%s 一个参数行都没渲染出来" % name)
            for line in param_lines:
                # 名字之后必须还有 help 文本（不允许只有名字和 required/optional）
                tail = re.split(r"\s+(?:required|optional)\s+", line, maxsplit=1)[-1].strip()
                self.assertNotEqual(tail, line.strip(), "参数行没有 required/optional 列: %r" % line)

    def test_per_operator_help_shows_the_same_text_three_ways(self):
        for argv in (("--help", "bake"), ("bake", "--help"), ("help", "bake")):
            proc = run_mmdm(*argv)
            self.assertEqual(proc.returncode, 0, "%r -> %s%s" % (argv, proc.stdout, proc.stderr))
            self.assertIn("bake:", proc.stdout)
            self.assertIn("usage:", proc.stdout)
            self.assertIn("params:", proc.stdout)
            self.assertRegex(proc.stdout, r"--model <value>\s+required")
            self.assertIn(BAKE_START_HELP, proc.stdout)
            # 票 03 的正向断言：起始帧语义（零速度 + 起始帧内不推进物理）必须在帮助里写出来。
            self.assertIn("NOT advanced within the start frame", proc.stdout)
            self.assertIn("manifest.json physics.start_frame", proc.stdout)

    def test_dump_bones_help_carries_its_own_start_wording(self):
        # 票 03 之后 bake 的 --start 文本变了（多了 ADR-0009 那一段），dump_bones 的还是老句子；
        # 这条用例钉的是"每个算子都把自己的 --start 帮助渲染出来"，不是"两处逐字相同"。
        proc = run_mmdm("dump_bones", "--help")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn(DUMP_BONES_START_HELP, proc.stdout)
        self.assertRegex(proc.stdout, r"--output <value>\s+required")

    def test_unknown_operator_for_help_is_an_error_not_a_silent_success(self):
        proc = run_mmdm("--help", "no_such_operator")
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("unknown operator", proc.stdout + proc.stderr)

    def test_help_never_executes_an_operator(self):
        """`--help` 只读注册表：空目录里跑不许建文件、不许出现算子的运行日志。"""
        work = os.path.join(TMP, "empty-cwd")
        shutil.rmtree(work, ignore_errors=True)
        os.makedirs(work)
        for argv in (("--help",), ("--help", "bake"), ("bake", "--help")):
            proc = run_mmdm(*argv, cwd=work)
            self.assertEqual(proc.returncode, 0, "%r -> %s%s" % (argv, proc.stdout, proc.stderr))
            self.assertNotIn("[OK]", proc.stdout)
            self.assertNotIn("wrote", proc.stdout)
            self.assertEqual(os.listdir(work), [], "%r 在空目录里产生了文件" % (argv,))


if __name__ == "__main__":
    unittest.main(verbosity=2)
