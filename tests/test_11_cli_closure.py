#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 11（CLI 与算子闭环）的测试：三个 FK/IK 算子在**两条前端**上都能用，示例脚本真的把四步串起来。

缝只有 CLI（subprocess 跑 mmdm）：Python API 那一路也走**进程**入口
（'mmdm -b --python driver.py' 到 'mmdm.execute_operator'），于是两条路可比的东西是
**退出码 + 产物字节**，而不是"某段代码返回了一个字典"。

类与票面三条验收的对应：
  * OperatorDualPathTest          [验收 1] 三个算子两条路都能走，同一份参数下产物**逐字节相同**
  * FailureCodeParityTest         [验收 1/3] 同一个坏输入在两条路上的失败码与文本（票 06 的等价表达）
  * DisclosedInvalidParamsAsymmetryTest  ★ 票 11 的边界披露；票 27 已把两条路对齐（同码 + 同文本）★
                                         见它的 docstring（改前的"先红"原始输出在票 27 的报告里）
  * ExampleScriptTest             [验收 2] 示例脚本端到端真跑：四步都点名、PMX sha256 不变、产物 sha256 打出
  * ExampleScriptFailureTest      [验收 3] 三条**会失败**的路径：rc != 0、rc == 步号、点名第几步与原因
  * ScriptUsesBothFrontsTest      ★ 反证 ★ 把示例脚本改成只调 CLI（一份改动过的副本）⇒ 同一条守卫必须红

所有真值都来自**仓库内的资产**（assets/fixtures/**）与本票的票面，没有一个来自被测实现自己造的期望：
源 PMX 的 sha256 来自 fixture 自己的字节；闭环产物那两个常量来自票 10 验收 3 已经核对过的数
（上游证据，见它 Answer 里的原始输出）。
"""
import os
import re
import shutil
import subprocess
import unittest
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402 —— 唯一的 sha256 实现（只算字节；见 ADR-0016）

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
LEG_PMX = os.path.join(FIXTURES, "single-leg-ik.pmx")
LEG_VMD = os.path.join(FIXTURES, "single-leg-ik.vmd")
OTHER_PMX = os.path.join(FIXTURES, "append-chain.pmx")
SCRIPT = os.path.join(ROOT, "tools", "fk_ik_edit_pipeline.py")
SCRIPT_BAT = os.path.join(ROOT, "tools", "fk_ik_edit_pipeline.bat")
DOC = os.path.join(ROOT, "docs", "build", "fk-ik-edit-pipeline.md")
TMP = os.path.join(ROOT, "build", "test-tmp", "t11")

CHAIN = "hip,knee"
END = "ankle"
GOAL = "0.8,0.45,0"
GOAL_FRAME = "12"

# 样机自己的字节（资产事实，不是被测实现算出来的）。
LEG_PMX_SHA256 = "8d9bb787ab67fc7c0654169ae0d8c34ec1492c58689e47172613b7d60785cc9d"
# 票 10 验收 3 的整段闭环产物：同一个四步序列在同一个样机上跑出来的 sha256 与字节数。
# 拿它当票 11 示例脚本的期望值 = 两票对同一件事独立给出同一个数；示例脚本改了语义就一定会红。
# ★ 票 41（tech lead 裁决 A，2026-09-29）引起的更新 ★：链节那两轨键的**写回**从「内部 CCD 的答案」换成
#   「该帧**求值姿态**」（接管帧与未接管帧走同一段折叠；ADR-0011 的补记）。同一个输入、同样 64 个键、
#   同样 7451 字节，**8 个键**的旋转差最多 **0.0277 度** —— 那 0.0277 度正是旧形状里内部 CCD 与会话的差
#   （原始输出见票 11 的票面，适用域结论同那里）。旧值（票 10 验收 3 时钉的）：3ac492bd…206b7。
CLOSURE_VMD_SHA256 = "3af5b276eccbe94b459832ea0b6b200a5260d2d56121d8aae40b1c09fffb8bbd"
CLOSURE_VMD_BYTES = 7451

# 示例脚本每一步的横幅：'[step N/4] front=<cli|python|local> <做什么>'。
FRONT_BANNER = re.compile(r"^\[step (\d+)/(\d+)\] front=(\w+)", re.M)


# --------------------------------------------------------------------- 跑进程的小工具

def ensure_tmp(*parts):
    path = os.path.join(TMP, *parts)
    os.makedirs(path, exist_ok=True)
    return path


def write_text(path, body):
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)
    return path


def run_mmdm(*argv, timeout=900, env=None):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=ROOT, env=env)


def run_python_front(name, expression):
    """跑一次 Python 前端（mmdm.execute_operator），返回 CompletedProcess。

    这一路只能这样跑：'import mmdm' 只在 mmdm 自己的嵌入解释器里存在（ADR-0007 的 Python 前端是
    编译进去的模块，仓库里没有同名的 pip 包）。所以"Python API 能调这个算子"的可观测证据是
    **这个进程的退出码与输出** —— 与 CLI 那一路可比。

    驱动脚本要求算子返回 ok=True 并打一行 '[driver] ...'：没有这一行就说明它根本没调那个算子，
    而不是"调用成功了"（避免一条什么都不做却退出 0 的驱动脚本把用例骗绿）。
    """
    script = os.path.join(ensure_tmp(), name + ".py")
    write_text(script, "import mmdm\n\n"
               "result = " + expression + "\n"
               'assert result["ok"] is True, result\n'
               'print("[driver] operator=%s ok=%s log_lines=%d"'
               ' % (result["operator"], result["ok"], len(result["log"])))\n')
    return run_mmdm("-b", "--python", script)


def run_python_front_raw(name, body):
    """跑一段**原样**的驱动脚本（用在"未捕获的异常"这种要量进程退出码的场景）。"""
    script = os.path.join(ensure_tmp(), name + ".py")
    write_text(script, "import mmdm\n" + body)
    return run_mmdm("-b", "--python", script)


sha256_file = hashing.sha256_file   # 唯一实现在 tools/hashing.py（只算字节；ADR-0016）


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def first_line_with(text, prefix):
    for line in text.splitlines():
        if line.startswith(prefix):
            return line
    return ""


def text_after(text, marker):
    """marker 之后到行尾的那一段（找不到就返回空串）。"""
    line = first_line_with(text, marker)
    return line[len(marker):].strip() if line else ""


# --------------------------------------------------------------------- 「两个前端都走过」守卫

def step_banners(text):
    """(步号, 总步数, 前端, 整行) 的列表。"""
    return [(int(match.group(1)), int(match.group(2)), match.group(3), match.group(0))
            for match in FRONT_BANNER.finditer(text)]


def assert_dual_front(case, text):
    """★ 「四步都点名 + CLI 与 Python 前端都真的走过」这条守卫的唯一实现 ★

    正控（真脚本）与反证（改成只调 CLI 的副本）**都调它**：反证那边包在 assertRaises 里，
    所以"这条守卫会红"本身就是被机器跑过的事实，而不是报告里的一句承诺。
    """
    banners = step_banners(text)
    case.assertTrue(banners,
                    "一行 [step N/4] front=... 横幅都没有：示例脚本没有点名任何一步\n" + text[-4000:])
    case.assertEqual({banner[1] for banner in banners}, {4}, "步骤总数不是 4：%r" % (banners,))
    case.assertEqual(sorted({banner[0] for banner in banners}), [1, 2, 3, 4],
                     "四步没有全部点名：%r" % (sorted({banner[0] for banner in banners}),))
    fronts = {banner[2] for banner in banners}
    for required in ("cli", "python"):
        case.assertIn(required, fronts,
                      "示例脚本没有走 %s 前端：看到的前端只有 %r（票 11 要求 CLI 与 Python API "
                      "两条路都真的用过）" % (required, sorted(fronts)))
    return sorted({banner[0] for banner in banners}), fronts


# --------------------------------------------------------------------- [验收 1] 两条路都能走

class OperatorDualPathTest(unittest.TestCase):
    """三个算子**两条前端都能走**，而且同一份参数下产物**逐字节相同**。

    为什么"产物相同"就是"同一个算子"的证据：两条路（src/cli/main.cpp 与 src/cli/embedded_python.cpp）
    调的都是唯一入口 mmdm::run_operator（ADR-0007；参数表校验、flag 适用域、execute 都只有一份实现）。
    产物一旦不同，说明某条路上换了实现 —— 那正是这张票要排除的东西。
    """

    def test_fk_to_ik_builds_the_same_constraint_graph_on_both_fronts(self):
        work = ensure_tmp("dual")
        cli_graph = os.path.join(work, "fk_cli.ikgraph")
        py_graph = os.path.join(work, "fk_py.ikgraph")
        cli = run_mmdm("fk_to_ik", "--model", LEG_PMX, "--motion", LEG_VMD, "--chain", CHAIN,
                       "--end", END, "--bindings", cli_graph)
        self.assertEqual(cli.returncode, 0, cli.stdout + cli.stderr)
        py = run_python_front("fk_front", (
            "mmdm.execute_operator('fk_to_ik', model=%r, motion=%r, chain=%r, end=%r, bindings=%r)"
            % (LEG_PMX, LEG_VMD, CHAIN, END, py_graph)))
        self.assertEqual(py.returncode, 0, py.stdout + py.stderr)
        self.assertIn("[driver] operator=fk_to_ik ok=True", py.stdout,
                      "Python 那一路没有真的跑 fk_to_ik（驱动脚本的横幅没出现）：" + py.stdout)
        self.assertEqual(sha256_file(cli_graph), sha256_file(py_graph),
                         "两条路的约束图不是同一份字节：ADR-0007 要求它们是同一个算子")

    def test_ik_takeover_writes_the_same_graph_and_the_same_goal_on_both_fronts(self):
        work = ensure_tmp("dual")
        seed_graph = os.path.join(work, "take_seed.ikgraph")
        seed = run_mmdm("fk_to_ik", "--model", LEG_PMX, "--motion", LEG_VMD, "--chain", CHAIN,
                        "--end", END, "--bindings", seed_graph)
        self.assertEqual(seed.returncode, 0, seed.stdout + seed.stderr)
        cli_graph = os.path.join(work, "take_cli.ikgraph")
        py_graph = os.path.join(work, "take_py.ikgraph")
        shutil.copyfile(seed_graph, cli_graph)
        shutil.copyfile(seed_graph, py_graph)

        cli_all = run_mmdm("ik_takeover", "--model", LEG_PMX, "--bindings", cli_graph,
                           "--frames", "all", "--motion", LEG_VMD)
        self.assertEqual(cli_all.returncode, 0, cli_all.stdout + cli_all.stderr)
        py_all = run_python_front("take_front", (
            "mmdm.execute_operator('ik_takeover', model=%r, bindings=%r, frames='all', motion=%r)"
            % (LEG_PMX, py_graph, LEG_VMD)))
        self.assertEqual(py_all.returncode, 0, py_all.stdout + py_all.stderr)
        self.assertIn("[driver] operator=ik_takeover ok=True", py_all.stdout)
        self.assertEqual(read_bytes(cli_graph), read_bytes(py_graph),
                         "--frames all 之后两条路的约束图不是同一份字节")

        cli_goal = run_mmdm("ik_takeover", "--model", LEG_PMX, "--bindings", cli_graph,
                            "--frame", GOAL_FRAME, "--goal", GOAL)
        self.assertEqual(cli_goal.returncode, 0, cli_goal.stdout + cli_goal.stderr)
        py_goal = run_python_front("goal_front", (
            "mmdm.execute_operator('ik_takeover', model=%r, bindings=%r, frame=%r, goal=%r)"
            % (LEG_PMX, py_graph, GOAL_FRAME, GOAL)))
        self.assertEqual(py_goal.returncode, 0, py_goal.stdout + py_goal.stderr)
        self.assertNotEqual(read_bytes(cli_graph), read_bytes(seed_graph),
                            "第 %s 帧的目标一个字节都没写进去：下面这次比对没有承重" % GOAL_FRAME)
        self.assertEqual(read_bytes(cli_graph), read_bytes(py_graph),
                         "改第 %s 帧目标之后两条路的约束图不是同一份字节" % GOAL_FRAME)

    def test_collapse_writes_the_same_vmd_on_both_fronts(self):
        work = ensure_tmp("dual")
        graph = os.path.join(work, "bake.ikgraph")
        seed = run_mmdm("fk_to_ik", "--model", LEG_PMX, "--motion", LEG_VMD, "--chain", CHAIN,
                        "--end", END, "--bindings", graph)
        self.assertEqual(seed.returncode, 0, seed.stdout + seed.stderr)
        take = run_mmdm("ik_takeover", "--model", LEG_PMX, "--bindings", graph, "--frames", "all",
                        "--motion", LEG_VMD)
        self.assertEqual(take.returncode, 0, take.stdout + take.stderr)
        cli_vmd = os.path.join(work, "bake_cli.vmd")
        py_vmd = os.path.join(work, "bake_py.vmd")
        cli = run_mmdm("collapse", "--model", LEG_PMX, "--motion", LEG_VMD, "--bindings", graph,
                       "--output", cli_vmd)
        self.assertEqual(cli.returncode, 0, cli.stdout + cli.stderr)
        py = run_python_front("bake_front", (
            "mmdm.execute_operator('collapse', model=%r, motion=%r, bindings=%r, output=%r)"
            % (LEG_PMX, LEG_VMD, graph, py_vmd)))
        self.assertEqual(py.returncode, 0, py.stdout + py.stderr)
        self.assertIn("[driver] operator=collapse ok=True", py.stdout)
        self.assertEqual(read_bytes(cli_vmd), read_bytes(py_vmd),
                         "两条路的烘焙 VMD 不是同一份字节")

    def test_the_three_operators_are_all_in_the_cli_registry(self):
        """ADR-0007：「算子表就是契约」，而 --help 是它唯一的用户可见渲染（只读注册表，没有副作用）。"""
        helped = run_mmdm("--help")
        self.assertEqual(helped.returncode, 0, helped.stdout + helped.stderr)
        for name in ("fk_to_ik", "ik_takeover", "collapse"):
            self.assertIn(name, helped.stdout, "--help 的算子表里没有 %s" % name)


# --------------------------------------------------------------------- [验收 1/3] 失败码一致

class FailureCodeParityTest(unittest.TestCase):
    """同一个坏输入在两条路上的**失败码**。

    CLI 的 rc 语义（src/cli/main.cpp）：2 = 拒绝（参数表校验 / flag 适用域）、3 = 没有无头 execute、
    0/1 = execute 真的跑过了、rc 跟着判定走。Python 侧的等价表达（src/cli/embedded_python.cpp）：
    FlagScopeError 带 exit_code，未捕获时进程与 CLI 同码；算子自己判失败则抛 RuntimeError。
    """

    def test_flag_scope_refusal_is_code_2_with_the_same_text_on_both_fronts(self):
        out = os.path.join(ensure_tmp(), "dump_bones.jsonl")
        if os.path.exists(out):
            os.remove(out)
        # dump_bones 给了 --substeps 却不给 --profile：算子**声明**这个 flag 在这里没有效果
        # （票 06 的表 + 票 29 的证据），于是唯一入口在 execute **之前**拦下 —— 拒绝 = 什么都没做，rc=2。
        cli = run_mmdm("dump_bones", "--model", LEG_PMX, "--substeps", "2", "--output", out)
        self.assertEqual(cli.returncode, 2, cli.stdout + cli.stderr)
        cli_line = first_line_with(cli.stderr + cli.stdout, "[FAIL] dump_bones:")
        self.assertTrue(cli_line, "CLI 的拒绝没有点名那个 flag：" + cli.stderr + cli.stdout)
        self.assertFalse(os.path.exists(out), "被拒绝的运行留下了产物：%s" % out)

        caught = run_python_front_raw("flagscope_caught",
            "try:\n"
            "    mmdm.execute_operator('dump_bones', model=%r, substeps='2', output=%r)\n" % (LEG_PMX, out)
            + "except mmdm.FlagScopeError as exc:\n"
            "    print('[driver] exit_code=%d' % exc.exit_code)\n"
            "    print('[driver] str=%s' % exc)\n"
            "else:\n"
            "    raise SystemExit('expected mmdm.FlagScopeError')\n")
        self.assertEqual(caught.returncode, 0, caught.stdout + caught.stderr)
        self.assertEqual(text_after(caught.stdout, "[driver] exit_code="), "2",
                         "FlagScopeError.exit_code 与 CLI 的 rc 不同码")
        self.assertEqual(text_after(caught.stdout, "[driver] str="), cli_line,
                         "FlagScopeError 的文本与 CLI 那行 [FAIL] 不是逐字相同")

        uncaught = run_python_front_raw("flagscope_uncaught",
            "mmdm.execute_operator('dump_bones', model=%r, substeps='2', output=%r)\n" % (LEG_PMX, out))
        self.assertEqual(uncaught.returncode, cli.returncode,
                         "未捕获的 FlagScopeError 没有让进程与 CLI 同码（拒绝不是'脚本自己崩了'）")
        self.assertFalse(os.path.exists(out), "被拒绝的运行留下了产物：%s" % out)

    def test_operator_level_failure_is_code_1_with_the_same_reason_on_both_fronts(self):
        """三个算子各一条**真的会失败**的输入：execute 跑过了、判定是失败 -> rc=1。"""
        work = ensure_tmp("parity")
        never_graph = os.path.join(work, "never.ikgraph")
        never_vmd = os.path.join(work, "never.vmd")
        missing_pmx = os.path.join(FIXTURES, "no-such-model.pmx")
        cases = (
            ("fk_to_ik",
             ["fk_to_ik", "--model", missing_pmx, "--chain", CHAIN, "--end", END, "--bindings", never_graph],
             "mmdm.execute_operator('fk_to_ik', model=%r, chain=%r, end=%r, bindings=%r)"
             % (missing_pmx, CHAIN, END, never_graph),
             "cannot read model"),
            ("ik_takeover",
             ["ik_takeover", "--model", LEG_PMX, "--bindings", never_graph, "--frame", "1", "--frames", "1-2"],
             "mmdm.execute_operator('ik_takeover', model=%r, bindings=%r, frame='1', frames='1-2')"
             % (LEG_PMX, never_graph),
             "give exactly one of --frame"),
            ("collapse",
             ["collapse", "--model", LEG_PMX, "--motion", LEG_VMD, "--output", never_vmd,
              "--initial", "bogus"],
             "mmdm.execute_operator('collapse', model=%r, motion=%r, output=%r, initial='bogus')"
             % (LEG_PMX, LEG_VMD, never_vmd),
             "--initial must be"),
        )
        for name, argv, call, reason in cases:
            with self.subTest(operator=name):
                cli = run_mmdm(*argv)
                self.assertEqual(cli.returncode, 1, "%s: " % name + cli.stdout + cli.stderr)
                self.assertIn(reason, cli.stdout + cli.stderr, "%s：CLI 没点名原因" % name)
                uncaught = run_python_front_raw("op_fail_" + name, call + "\n")
                self.assertEqual(uncaught.returncode, cli.returncode,
                                 "%s：算子判失败时两条路的进程码不同" % name)
                caught = run_python_front_raw("op_caught_" + name,
                    "try:\n"
                    "    " + call + "\n"
                    "except RuntimeError as exc:\n"
                    "    print('[driver] log=%s' % exc.result['log'][-1])\n"
                    "else:\n"
                    "    raise SystemExit('expected RuntimeError')\n")
                self.assertEqual(caught.returncode, 0, caught.stdout + caught.stderr)
                self.assertIn(reason, caught.stdout,
                              "%s：Python 那一路的 RuntimeError 里没有算子自己那行点名" % name)
        for path in (never_graph, never_vmd):
            self.assertFalse(os.path.exists(path), "被拒绝的运行留下了产物：%s" % path)


class DisclosedInvalidParamsAsymmetryTest(unittest.TestCase):
    """★ 票 11 的边界披露，票 27 已关闭 ★ 参数表校验没过时，两条路现在**同码 + 同文本**。

    改前（票 11 基线上实测）：同一个输入（fk_to_ik 不给 --model）CLI 是 rc=2（main.cpp 的
    InvalidParams -> return 2），而 'mmdm -b --python' 里**未捕获**的 KeyError 让进程以 1 结束 ——
    embedded_python.cpp 把 InvalidParams 映射成 KeyError，而票 06 只给 FlagScopeError 定义了
    exit_code（KeyError 上既没有那个属性，也没有"与 CLI 同码"的机制）。**文本是同一句**，码不是。
    票 11 当时的边界是"一个字节都不许改 src/**"，所以把现状钉住，并写明"哪天有人把两边对齐，
    这条用例会红"。票 27 就是那次对齐：参数表校验与未知算子各自有了带 exit_code 的异常类型
    （mmdm.InvalidParamsError / mmdm.UnknownOperatorError，基类仍是 KeyError 只是为了兼容既有
    except KeyError，名字才是契约；exit_code = 2 = CLI 的 rc），未捕获时进程退出码就是那个码，
    str(exc) 与 CLI 的 [FAIL] 行逐字节相同
    （见 src/cli/embedded_python.cpp；细则用例在 tests/test_27_invalid_params_exit_code.py）。

    这条用例改完之前的"先红"原始输出留在票 27 的报告里（AssertionError: 2 != 1）——
    那正是"这个守卫真的会红"的证据。
    """

    def test_invalid_params_is_the_same_code_and_text_on_both_fronts(self):
        bindings = os.path.join(ensure_tmp("parity"), "invalid.ikgraph")
        cli = run_mmdm("fk_to_ik", "--chain", CHAIN, "--end", END, "--bindings", bindings)
        self.assertEqual(cli.returncode, 2, cli.stdout + cli.stderr)
        cli_line = "[FAIL] operator 'fk_to_ik' requires --model"
        self.assertIn(cli_line, cli.stderr + cli.stdout, "CLI 的拒绝文本变了")

        caught = run_python_front_raw("invalid_params_caught",
            "try:\n"
            "    mmdm.execute_operator('fk_to_ik', chain=%r, end=%r, bindings=%r)\n" % (CHAIN, END, bindings)
            + "except mmdm.InvalidParamsError as exc:\n"
            "    print('[driver] exit_code=%d' % exc.exit_code)\n"
            "    print('[driver] str=%s' % exc)\n"
            "else:\n"
            "    raise SystemExit('expected mmdm.InvalidParamsError')\n")
        self.assertEqual(caught.returncode, 0, caught.stdout + caught.stderr)
        self.assertEqual(text_after(caught.stdout, "[driver] exit_code="), str(cli.returncode),
                         "Python 的 exit_code 必须与 CLI 的 rc 是同一个数（票 27 对齐的就是这一条）")
        self.assertEqual(text_after(caught.stdout, "[driver] str="), cli_line,
                         "两条路的拒绝文本必须逐字节相同")

        py = run_python_front_raw("invalid_params",
            "mmdm.execute_operator('fk_to_ik', chain=%r, end=%r, bindings=%r)\n" % (CHAIN, END, bindings))
        self.assertEqual(py.returncode, cli.returncode,
                         "未捕获的拒绝必须让进程与 CLI 同码（不是 Python 通用的 1），实际 %d：%s"
                         % (py.returncode, py.stdout + py.stderr))
        self.assertIn(cli_line, py.stderr, "traceback 里必须有与 CLI 逐字相同的那一行：" + py.stderr)
        self.assertFalse(os.path.exists(bindings), "被拒绝的运行留下了产物：%s" % bindings)


# --------------------------------------------------------------------- [验收 2] 示例脚本端到端

class ExampleScriptTest(unittest.TestCase):
    """示例脚本自己（tools/fk_ik_edit_pipeline.py）：四步串起来，并且**自证**导出面。

    正控 = 默认参数下的整跑；它的反证是 ExampleScriptFailureTest 的三条坏输入，
    以及 ScriptUsesBothFrontsTest 里那份"只调 CLI"的副本。
    """

    def test_script_runs_end_to_end_and_names_every_step(self):
        work = ensure_tmp("script-ok")
        root_before = sorted(os.listdir(ROOT))
        pmx_before = sha256_file(LEG_PMX)
        # 刻意把 MMDM_EXE 摘掉：CLI 那几步的二进制只能靠"本进程自己的映像"推出来
        # （不许靠环境变量，更不许靠写死的绝对路径）。
        env = {key: value for key, value in os.environ.items() if key != "MMDM_EXE"}
        proc = run_mmdm("-b", "--python", SCRIPT, "--", "--out-dir", work, env=env)
        text = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, text)

        steps, fronts = assert_dual_front(self, text)
        self.assertEqual(steps, [1, 2, 3, 4])
        self.assertEqual(fronts, {"cli", "python", "local"},
                         "三个前端不是各就各位：%r" % sorted(fronts))
        self.assertIn("this process's own image (GetModuleFileNameW)", text,
                      "CLI 那几步没有用'本进程自己的映像'定位 mmdm.exe（$MMDM_EXE 已经被摘掉了）")
        # 默认输入 = 仓库内的样机（票面：默认用 assets/fixtures/single-leg-ik.*）
        self.assertIn("model=" + LEG_PMX, text, "默认模型不是样机：" + text[:1200])
        self.assertIn("motion=" + LEG_VMD, text)

        # ---- 第 3 步的产物：与票 10 验收 3 逐字节相同 ----
        baked = os.path.join(work, "single-leg-ik-baked.vmd")
        self.assertTrue(os.path.isfile(baked), "第 3 步的产物不在 %s" % baked)
        self.assertEqual(os.path.getsize(baked), CLOSURE_VMD_BYTES)
        self.assertEqual(sha256_file(baked), CLOSURE_VMD_SHA256,
                         "闭环产物与票 10 验收 3 不是同一份字节")
        printed_vmd = first_line_with(text, "[INFO] export.vmd:")
        self.assertTrue(printed_vmd, "脚本没有打印产物的 sha256：" + text[-2000:])
        self.assertIn("sha256=" + CLOSURE_VMD_SHA256, printed_vmd,
                      "脚本打印的产物 sha256 与盘上的不一致：%r" % printed_vmd)
        self.assertIn("bytes=%d" % CLOSURE_VMD_BYTES, printed_vmd)

        # ---- 第 4 步的自证：PMX 的 sha256 前后不变（脚本自己比过一次，测试再独立算一次）----
        printed_pmx = first_line_with(text, "[INFO] export.pmx:")
        self.assertTrue(printed_pmx, "脚本没有打印 PMX 的 sha256：" + text[-2000:])
        self.assertIn("sha256_before=" + LEG_PMX_SHA256, printed_pmx)
        self.assertIn("sha256_after=" + LEG_PMX_SHA256, printed_pmx)
        self.assertIn("unchanged=true", printed_pmx)
        self.assertEqual(pmx_before, LEG_PMX_SHA256, "样机的 sha256 变了（资产被改过？）")
        self.assertEqual(sha256_file(LEG_PMX), pmx_before, "整条流水线改动了源 PMX")
        exported = os.path.join(work, os.path.basename(LEG_PMX))
        self.assertTrue(os.path.isfile(exported), "第 4 步没有导出 PMX 拷贝：%s" % exported)
        self.assertEqual(read_bytes(exported), read_bytes(LEG_PMX),
                         "导出的 PMX 不是源 PMX 的同一份字节")
        self.assertIn("[OK] export: PMX sha256", text, "脚本没有把'PMX 没变'当成一步的判定")

        # ---- 不许在仓库根和调用者目录里留东西 ----
        self.assertEqual(sorted(os.listdir(ROOT)), root_before,
                         "示例脚本在仓库根留下了文件：%r" % (sorted(os.listdir(ROOT)),))

    def test_the_batch_wrapper_runs_the_same_script(self):
        work = ensure_tmp("script-bat")
        comspec = os.environ.get("COMSPEC") or "cmd.exe"
        proc = subprocess.run([comspec, "/c", SCRIPT_BAT, "--out-dir", work], capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=900, cwd=ROOT)
        text = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, text)
        assert_dual_front(self, text)
        self.assertEqual(sha256_file(os.path.join(work, "single-leg-ik-baked.vmd")), CLOSURE_VMD_SHA256,
                         "走 .bat 与直接跑脚本不是同一份产物")

    def test_the_batch_wrapper_is_cmd_safe(self):
        """cmd.exe 的两条硬要求：ASCII + CRLF。第三条是票 10 量到过的坑：rem 行里的重定向符
        也会被 cmd **真的执行**（tools/blender_motion_check.bat 的一个箭头吞掉了一行输出，
        并在调用者目录里造出一个叫 deformation 的文件）。"""
        raw = read_bytes(SCRIPT_BAT)
        try:
            text = raw.decode("ascii")
        except UnicodeDecodeError as exc:
            self.fail("bat 里有非 ASCII 字节（cmd.exe 需要 ASCII + CRLF）：%s" % exc)
        self.assertTrue(text.startswith("@echo off"), "bat 不是以 @echo off 开头")
        self.assertNotIn("\n", text.replace("\r\n", ""), "bat 里有裸 LF 行尾（cmd、goto 都会读错）")
        offending = [line for line in text.split("\r\n")
                     if any(char in line.replace("1>&2", "") for char in "<>|&")]
        self.assertEqual(offending, [], "bat 行里有 cmd 元字符（连 rem 行都会被当成重定向执行）：%r" % offending)

    def test_the_script_hardcodes_no_host_absolute_path(self):
        """票面要求：接受输入路径参数、默认用仓库内的样机，**不许把本机绝对路径写死**。

        反证：在脚本里写一行 'D:' 开头（或 UNC '//' 开头）的路径字面量，这条就红。
        默认值靠 find_repo_root() 向上找 assets/fixtures/single-leg-ik.pmx 推出来 —— 与
        tests/ground_truth.py 同一个口径（找资产，不靠工作树深度，也不靠机器）。
        """
        source = open(SCRIPT, encoding="utf-8").read()
        pattern = re.compile("[A-Za-z]:[\\/]")
        offenders = [line.strip() for line in source.splitlines() if pattern.search(line)]
        unc = [line.strip() for line in source.splitlines() if line.strip().startswith("//")]
        self.assertEqual(offenders, [], "示例脚本里写死了本机绝对路径：%r" % offenders)
        self.assertEqual(unc, [], "示例脚本里出现了 UNC 路径：%r" % unc)
        self.assertIn("find_repo_root", source, "示例脚本没有'向上找资产'这一步，那它只能靠写死路径")

    def test_the_script_and_its_recipe_are_where_the_ticket_says(self):
        self.assertTrue(os.path.isfile(SCRIPT), "示例脚本不在 tools/ 下：%s" % SCRIPT)
        self.assertEqual(os.path.dirname(SCRIPT), os.path.join(ROOT, "tools"))
        self.assertTrue(os.path.isfile(DOC), "没有写怎么跑这个脚本：%s" % DOC)
        doc = open(DOC, encoding="utf-8").read()
        self.assertIn("fk_ik_edit_pipeline.py", doc)
        self.assertIn("fk_ik_edit_pipeline.bat", doc)
        self.assertIn("--out-dir", doc)
        self.assertIn("mmdm -b --python", doc, "文档里没有那条真正的命令串")


# --------------------------------------------------------------------- [验收 3] 失败点名哪一步

class ExampleScriptFailureTest(unittest.TestCase):
    """[验收 3] 每一步的失败都用**非零退出码**表达，并点名是**哪一步**。

    三条会失败的路径（正控 = ExampleScriptTest 里那次 rc=0 的整跑）：
      * 模型路径指向不存在          -> 第 1 步（fk_to_ik 读不到模型）
      * --chain 指到模型没有的骨    -> 第 1 步（fk_to_ik 解析骨名失败，并列出模型有哪些骨）
      * --bindings 是另一个模型的图 -> 第 2 步（ik_takeover 拒绝：骨索引会指到别的骨上）

    「点名」是两条判据同时成立：**退出码 == 步号**，以及输出里有 '[FAIL] [step N/4] <原因>'。
    """

    def check_step_failure(self, label, argv, step, reason, next_banner, absent=()):
        proc = run_mmdm("-b", "--python", SCRIPT, "--", *argv)
        text = proc.stdout + proc.stderr
        with self.subTest(case=label):
            self.assertNotEqual(proc.returncode, 0, "坏输入居然绿了（%s）：\n%s" % (label, text))
            self.assertEqual(proc.returncode, step,
                             "%s：退出码没有点名步号（期望 %d，实际 %d）\n%s"
                             % (label, step, proc.returncode, text))
            self.assertIn("[step %d/4]" % step, text, "%s：输出里没有第 %d 步的横幅" % (label, step))
            self.assertIn("[FAIL] [step %d/4]" % step, text, "%s：失败没有点名第 %d 步" % (label, step))
            self.assertIn(reason, text, "%s：失败没有点名原因 %r" % (label, reason))
            self.assertIn("停在第 %d/4 步" % step, text, "%s：没有说清停在哪一步" % label)
            self.assertNotIn(next_banner, text, "%s：停是停了，可后面的步骤还是跑了" % label)
            self.assertNotIn("[OK] export", text, "%s：导出那一步跑了" % label)
            for path in absent:
                self.assertFalse(os.path.exists(path), "%s：被拒绝的运行留下了产物 %s" % (label, path))

    def test_a_model_path_that_does_not_exist_names_step_1(self):
        work = ensure_tmp("fail-a")
        missing = os.path.join(FIXTURES, "no-such-model.pmx")
        self.check_step_failure("模型不存在", ["--model", missing, "--out-dir", work], 1,
                                "cannot read model '%s'" % missing, "[step 2/4]",
                                absent=(os.path.join(work, "edit.ikgraph"),
                                        os.path.join(work, "single-leg-ik-baked.vmd")))

    def test_a_chain_bone_that_the_model_does_not_have_names_step_1(self):
        work = ensure_tmp("fail-b")
        self.check_step_failure("链名不存在", ["--chain", "hip,nosuchbone", "--out-dir", work], 1,
                                "no bone named 'nosuchbone'", "[step 2/4]",
                                absent=(os.path.join(work, "edit.ikgraph"),
                                        os.path.join(work, "single-leg-ik-baked.vmd")))

    def test_a_constraint_graph_from_another_model_names_step_2(self):
        work = ensure_tmp("fail-c")
        graph = os.path.join(work, "leg.ikgraph")
        seed = run_mmdm("fk_to_ik", "--model", LEG_PMX, "--motion", LEG_VMD, "--chain", CHAIN,
                        "--end", END, "--bindings", graph)
        self.assertEqual(seed.returncode, 0, seed.stdout + seed.stderr)
        before = sha256_file(graph)
        self.check_step_failure("图与模型不匹配",
                                ["--reuse", "--bindings", graph, "--model", OTHER_PMX, "--out-dir", work],
                                2, "bone indices would point at different bones", "[step 3/4]",
                                absent=(os.path.join(work, "single-leg-ik-baked.vmd"),))
        proc = run_mmdm("-b", "--python", SCRIPT, "--", "--reuse", "--bindings", graph,
                        "--model", OTHER_PMX, "--out-dir", work)
        self.assertIn("does not match", proc.stdout + proc.stderr,
                      "图与模型不匹配的拒绝没有点名'does not match'")
        self.assertEqual(sha256_file(graph), before, "被拒绝的运行改动了约束图（拒绝 = 什么都没做）")


# --------------------------------------------------------------------- ★ 反证：只调 CLI 会红 ★

class ScriptUsesBothFrontsTest(unittest.TestCase):
    """★ 反证：把示例脚本改成**只调 CLI**，同一条守卫必须红 ★

    改动是机械的、只落在调用点上：'front=API' 换成 'front=CLI'（示例脚本把"这一步走 Python 前端"
    这个决定收敛成了这一个令牌，所以反证只需要替换它，不用碰别的逻辑）。
    被改过的副本**照样 rc=0 跑完、产物逐字节相同** —— 于是红的原因只可能是"Python 前端没被用过"，
    不是"脚本崩了"，也不是"结果变了"。
    """

    def test_the_real_script_uses_both_fronts(self):
        work = ensure_tmp("fronts-real")
        proc = run_mmdm("-b", "--python", SCRIPT, "--", "--out-dir", work)
        text = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, text)
        assert_dual_front(self, text)
        self.assertEqual(sorted({banner[2] for banner in step_banners(text)}), ["cli", "local", "python"],
                         "三个前端不是各就各位")

    def test_a_cli_only_copy_makes_the_same_check_go_red(self):
        work = ensure_tmp("fronts-cli-only")
        source = open(SCRIPT, encoding="utf-8").read()
        mutated = source.replace("front=API", "front=CLI")
        self.assertNotEqual(mutated, source,
                            "示例脚本里没有 'front=API' 这个令牌，反证无从下手（脚本改过？）")
        # ★ 副本必须能 import 到唯一的 sha256 实现（它是**兄弟模块**）★ 否则死因是 ImportError，
        # 不是"只调 CLI"，这条反证就变成空转（与 tests/test_02_vendor_verify.py 的拷贝链同一条教训）。
        shutil.copyfile(os.path.join(ROOT, "tools", "hashing.py"),
                        os.path.join(work, "hashing.py"))
        copy = write_text(os.path.join(work, "cli_only.py"), mutated)
        proc = run_mmdm("-b", "--python", copy, "--", "--out-dir", work)
        text = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0,
                         "反证副本自己先崩了（那就成了'跑不起来'，不是'只调 CLI'）：\n" + text[-2000:])
        with self.assertRaises(AssertionError) as caught:
            assert_dual_front(self, text)
        self.assertIn("没有走 python 前端", str(caught.exception))
        self.assertEqual(sorted({banner[2] for banner in step_banners(text)}), ["cli", "local"],
                         "副本居然还有别的前端？")
        self.assertEqual(sha256_file(os.path.join(work, "single-leg-ik-baked.vmd")), CLOSURE_VMD_SHA256,
                         "副本是'同一个算子的另一条前端'，产物必须与真脚本逐字节相同")


if __name__ == "__main__":
    unittest.main(verbosity=2)
