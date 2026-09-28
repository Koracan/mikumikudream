#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 27（.scratch/gui-motion-editing/issues/27-invalid-params-exit-code.md）：
参数表校验（validate_params）与**未知算子**的失败码 —— Python 那条路要跟 CLI **同码 + 同文本**。

改前的洞（基线二进制上实测，原始输出在票 27 的报告里）：
    CLI     fk_to_ik 不给 --model  -> rc=2，stderr 一行 [FAIL] operator 'fk_to_ik' requires --model
    Python  同一个调用（未捕获）    -> 进程 rc=1（KeyError，既没有 exit_code 也没有映射）
    文本同一句，**码**不是 —— "参数写错了"与"脚本自己崩了"被混成一类。
（flag 越界那条路票 06 已经修好：FlagScopeError + 未捕获时进程同码，见
 tests/test_flag_scope_sinks_into_operators.py。本票把**同一个机制**做给另外两种拒绝。）

改后：三种拒绝共用一条机制 —— 判定与文本来自唯一入口 src/operators/registry.cpp，
码来自 src/cli/embedded_python.cpp 里的拒绝类（exit_code = CLI 的 rc）：
    mmdm.FlagScopeError          (RuntimeError)  rc=2  票 06
    mmdm.InvalidParamsError   (KeyError)      rc=2  票 27
    mmdm.UnknownOperatorError (KeyError)      rc=2  票 27

本文件钉五件事：
  ① Python 侧的表达：三种拒绝都带 exit_code（**类属性**）、str(exc) 是裸文本（没有 KeyError 的
     引号）、result 是同一个 ok=false 形状；两个新类型的**名字**就是公共 API
     （mmdm.InvalidParamsError / mmdm.UnknownOperatorError —— 用户脚本的 traceback 里出现的是它），
     **基类仍是 KeyError**（兼容既有脚本的 except KeyError）：名字描述问题，不描述基类；
  ② **双前端**：CLI 的 rc 与 Python 的 exit_code 是同一个数，CLI 的 [FAIL] 行与 str(exc) 逐字节相同；
  ③ **未捕获 ⇒ 进程同码**（= CLI 的 rc，不是 Python 通用的 1）；捕获住之后进程码由脚本决定；
     catch 住拒绝再崩在别处 / 无关的 ValueError 仍然是 1 —— 反向的混淆同样不许；
  ④ 正对照：正确参数照旧成功、没有 exit_code；被拒绝的运行**什么都没做**（不留半个产物）；
  ⑤ 结构钉：未知算子的点名文本只在唯一入口拼一份（CLI 前端不再自己拼），三种拒绝在 Python 侧
     走同一条 raise_refusal（不是各写一遍）。

反证（手工做一次、原始输出记在票 27 的报告里；本文件本身不含"临时开关"）：
  A 删掉「未捕获 ⇒ 那个码」的映射（run_python_script 里 rc = refusal > 0 ? refusal : 1）
    ⇒ ③ 的进程码用例红（AssertionError: 1 != 2）；
  B 把拒绝类的 exit_code 改错（1）⇒ ①②③ 一起红（期望 2）；
  C 把 mmdm 里那三个类改回普通异常（没有 exit_code / 用 KeyError 的 repr）⇒ ① 红。

测试缝只有 CLI 子进程 + 嵌入 CPython（'import mmdm' 只存在于 mmdm 自己的解释器里，ADR-0007）。
产物写在 build/test-tmp/t27 下。
"""
import os
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
TMP = os.path.join(ROOT, "build", "test-tmp", "t27")

CHAIN = "hip,knee"
END = "ankle"

# 探针脚本：把"调用算子的结果 / 异常"打成可断言的字段行（与票 06 的探针同一形状，多了类属性 exit_code
# —— 票 27 的判据是**异常的种类的 exit_code**，不是 raise 时挂在实例上的标记）。
PY_PROBE = """import mmdm

try:
    RESULT = CALL_EXPR
except BaseException as exc:
    print("EXC", type(exc).__name__)
    print("EXIT_CODE", getattr(exc, "exit_code", "<none>"))
    print("CLASS_EXIT_CODE", getattr(type(exc), "exit_code", "<none>"))
    print("BASES", ",".join(base.__name__ for base in type(exc).__mro__))
    print("TEXT", exc)
    payload = getattr(exc, "result", None)
    print("RESULT_OK", payload["ok"] if payload else "<none>")
    for line in (payload["log"] if payload else []):
        print("LOG", line)
else:
    print("EXC", "<none>")
    print("EXIT_CODE", "<none>")
    print("CLASS_EXIT_CODE", "<none>")
    print("TEXT", "<none>")
    print("RESULT_OK", RESULT["ok"])
    for line in RESULT["log"]:
        print("LOG", line)
"""

PROBE_KEYS = ("EXC", "EXIT_CODE", "CLASS_EXIT_CODE", "BASES", "TEXT", "RESULT_OK", "LOG")


def run_mmdm(*argv, timeout=600):
    os.makedirs(TMP, exist_ok=True)
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=ROOT)


def write_text(path, body):
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)
    return path


def text_of(proc):
    return proc.stdout + proc.stderr


def parse_probe(proc):
    fields = {}
    for line in proc.stdout.splitlines():
        key, sep, value = line.partition(" ")
        if not sep or key not in PROBE_KEYS:
            continue
        fields.setdefault(key, []).append(value)
    return fields


def probe_call(expr, script_name):
    script = write_text(os.path.join(TMP, script_name), PY_PROBE.replace("CALL_EXPR", expr))
    proc = run_mmdm("-b", "--python", script)
    return proc, parse_probe(proc)


def run_raw(script_name, body):
    """原样跑一段脚本（量"未捕获时进程退出码"的场景）。"""
    script = write_text(os.path.join(TMP, script_name), "import mmdm\n" + body)
    return run_mmdm("-b", "--python", script)


def cli_fail_line(proc):
    for line in text_of(proc).splitlines():
        if line.startswith("[FAIL] ") and "python script failed" not in line:
            return line
    return ""


def case_refusals():
    """三种拒绝的**双前端**描述：同一个输入在 CLI 与 Python 上各给什么。

    cli_line 是期望值，来自唯一入口那行文本（票面 + 票 06 的既有文本），不是被测实现自己产生的。
    """
    work = os.path.join(TMP, "cases")
    os.makedirs(work, exist_ok=True)
    bindings_cli = os.path.join(work, "invalid_cli.ikgraph")
    bindings_py = os.path.join(work, "invalid_py.ikgraph")
    return (
        dict(
            name="fk_to_ik 不给 --model",
            argv=["fk_to_ik", "--chain", CHAIN, "--end", END, "--bindings", bindings_cli],
            script="invalid_fk",
            call="mmdm.execute_operator('fk_to_ik', chain=%r, end=%r, bindings=%r)"
                 % (CHAIN, END, bindings_py),
            cli_line="[FAIL] operator 'fk_to_ik' requires --model",
            exception="InvalidParamsError",
            products=[bindings_cli, bindings_py],
        ),
        dict(
            name="version 多给一个 --bogus",
            argv=["version", "--bogus", "1"],
            script="invalid_param",
            call="mmdm.execute_operator('version', bogus='1')",
            cli_line="[FAIL] operator 'version' has no parameter --bogus",
            exception="InvalidParamsError",
            products=[],
        ),
        dict(
            name="调用不存在的算子",
            argv=["no_such_operator_at_all"],
            script="unknown_op",
            call="mmdm.execute_operator('no_such_operator_at_all')",
            cli_line="[FAIL] unknown operator: no_such_operator_at_all",
            exception="UnknownOperatorError",
            products=[],
        ),
    )


# --------------------------------------------------------------------- ① Python 侧的表达

class PythonRefusalExpressionTest(unittest.TestCase):
    """① 三种拒绝在 Python 侧的**可断言表达**：类型名、exit_code、裸文本、result 形状。"""

    def assert_refusal(self, proc, fields, case):
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(fields.get("EXC", ["<missing>"])[0], case["exception"],
                         "%s：Python 侧必须抛 %s（改前这里是 KeyError）：\n%s"
                         % (case["name"], case["exception"], text_of(proc)))
        self.assertEqual(fields["EXIT_CODE"][0], "2", "跨进程读到的 exit_code 必须是 CLI 的 rc=2")
        self.assertEqual(fields["CLASS_EXIT_CODE"][0], "2",
                         "exit_code 必须是**类属性**（判据是异常的种类，不是 raise 时的记账）")
        self.assertEqual(fields["RESULT_OK"][0], "False", "拒绝必须是 ok=false")
        self.assertIn("KeyError", fields["BASES"][0],
                      "基类必须仍是 KeyError（兼容既有脚本的 except KeyError）；但名字（EXC 那行）"
                      "必须是我们的拒绝类型 —— 名字描述问题，基类只是兼容")
        line = fields["TEXT"][0]
        self.assertTrue(line.startswith("[FAIL] "),
                        "拒绝文本必须是裸文本（KeyError 的默认 __str__ 会带引号）：%r" % line)
        self.assertFalse(line.startswith(("'", '"')),
                         "拒绝文本必须是裸文本（KeyError 的默认 __str__ 会把整句 repr 成带引号的形式）：%r" % line)
        self.assertEqual(fields["LOG"], [line], "result.log 必须就是那一行（与 CLI 打印的同一行）")

    def test_every_refusal_is_a_typed_python_expression(self):
        for case in case_refusals():
            with self.subTest(refusal=case["name"]):
                proc, fields = probe_call(case["call"], "expr_%s.py" % case["script"])
                self.assert_refusal(proc, fields, case)

    def test_the_two_new_types_are_keyerror_subclasses_with_the_cli_code(self):
        """类型层面的结构：两个新类型的基类与 exit_code（不靠调用算子，只读模块）。"""
        script = write_text(os.path.join(TMP, "refusal_types.py"), (
            "import mmdm\n"
            "for name in ('InvalidParamsError', 'UnknownOperatorError'):\n"
            "    cls = getattr(mmdm, name)\n"
            "    print('TYPE', name, cls.exit_code, 'KeyError' in [b.__name__ for b in cls.__mro__])\n"
            "print('TYPE FlagScopeError', mmdm.FlagScopeError.exit_code,\n"
            "      'RuntimeError' in [b.__name__ for b in mmdm.FlagScopeError.__mro__])\n"))
        proc = run_mmdm("-b", "--python", script)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertIn("TYPE InvalidParamsError 2 True", proc.stdout, text_of(proc))
        self.assertIn("TYPE UnknownOperatorError 2 True", proc.stdout, text_of(proc))
        self.assertIn("TYPE FlagScopeError 2 True", proc.stdout,
                      "票 06 的 FlagScopeError 必须仍是 RuntimeError 子类 + exit_code=2")


# --------------------------------------------------------------------- ② 双前端同码同文本

class CliAndPythonAgreeTest(unittest.TestCase):
    """② 同一个拒绝：CLI 的 rc == Python 的 exit_code，CLI 的 [FAIL] 行 == str(exc)（逐字节）。"""

    def test_every_refusal_has_the_same_code_and_the_same_line_on_both_fronts(self):
        for case in case_refusals():
            with self.subTest(refusal=case["name"]):
                cli = run_mmdm(*case["argv"])
                self.assertEqual(cli.returncode, 2, "%s（CLI）:\n%s" % (case["name"], text_of(cli)))
                self.assertEqual(cli.stdout, "", "拒绝时 stdout 不许有半行绿色输出")
                cli_line = cli_fail_line(cli)
                self.assertEqual(cli_line, case["cli_line"],
                                 "CLI 的拒绝文本变了：%r" % (text_of(cli),))
                proc, fields = probe_call(case["call"], "agree_%s.py" % case["script"])
                self.assertEqual(proc.returncode, 0, text_of(proc))
                # 期望值取自**CLI 那一次的真实 rc**（不是硬编码 2）：两边是同一个判定，就该是同一个数。
                self.assertEqual(fields["EXIT_CODE"][0], str(cli.returncode),
                                 "CLI rc=%d 而 Python exit_code=%s：同一个拒绝两种码"
                                 % (cli.returncode, fields["EXIT_CODE"][0]))
                self.assertEqual(fields["TEXT"][0], cli_line,
                                 "两条前端同一行拒绝文本必须逐字节相同：CLI=%r Python=%r"
                                 % (cli_line, fields["TEXT"][0]))
                for product in case["products"]:
                    self.assertFalse(os.path.exists(product),
                                     "被拒绝的运行留下了产物：%s" % product)


# --------------------------------------------------------------------- ③ 未捕获 ⇒ 进程同码

class UncaughtRefusalExitCodeTest(unittest.TestCase):
    """③ 未捕获的拒绝必须让**进程**以 CLI 的码结束（不是 Python 通用的 1）；反向的混淆不许。"""

    def test_every_uncaught_refusal_exits_with_the_cli_code(self):
        for case in case_refusals():
            with self.subTest(refusal=case["name"]):
                cli = run_mmdm(*case["argv"])
                self.assertEqual(cli.returncode, 2, text_of(cli))
                proc = run_raw("uncaught_%s.py" % case["script"], case["call"] + "\n")
                self.assertEqual(proc.returncode, cli.returncode,
                                 "%s：未捕获的拒绝必须与 CLI 同码（rc=%d），实际 %d：\n%s"
                                 % (case["name"], cli.returncode, proc.returncode, text_of(proc)))
                self.assertIn(case["cli_line"], proc.stderr,
                              "traceback 里必须有与 CLI 逐字相同的那一行：\n%s" % proc.stderr)
                self.assertIn("mmdm." + case["exception"], proc.stderr,
                              "traceback 里必须点出**我们的**拒绝类型（模块限定的名字）：\n" + proc.stderr)
                for product in case["products"]:
                    self.assertFalse(os.path.exists(product),
                                     "被拒绝的运行留下了产物：%s" % product)

    def test_an_unrelated_uncaught_exception_still_exits_one(self):
        proc = run_raw("valueerror.py", "raise ValueError('boom')\n")
        self.assertEqual(proc.returncode, 1, "脚本自己崩了是 1，不许被当成拒绝：\n" + text_of(proc))
        self.assertIn("ValueError", proc.stderr)

    def test_catching_the_refusal_then_crashing_still_exits_one(self):
        case = case_refusals()[0]
        proc = run_raw("catch_then_crash.py",
                       "try:\n    " + case["call"] + "\n"
                       "except mmdm.InvalidParamsError:\n    pass\n"
                       "raise ValueError('a different failure after catching the refusal')\n")
        self.assertEqual(proc.returncode, 1,
                         "catch 住拒绝之后再崩在别处必须还是 1（反向的混淆同样不许）：\n" + text_of(proc))
        self.assertIn("ValueError", proc.stderr)

    def test_a_caught_refusal_leaves_the_exit_code_to_the_script(self):
        case = case_refusals()[0]
        proc = run_raw("caught.py",
                       "try:\n    " + case["call"] + "\n"
                       "except mmdm.InvalidParamsError as exc:\n"
                       "    print('[probe] caught exit_code=%s' % exc.exit_code)\n")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertIn("[probe] caught exit_code=2", proc.stdout)

    def test_a_foreign_exception_with_an_exit_code_attribute_is_not_a_refusal(self):
        """反向保护：只有**那三个类型**才算拒绝 —— 别的异常带个同名属性不作数。"""
        proc = run_raw("foreign.py", (
            "class LooksLikeARefusal(Exception):\n"
            "    exit_code = 7\n"
            "\n"
            "raise LooksLikeARefusal('not ours')\n"))
        self.assertEqual(proc.returncode, 1,
                         "自己造的、恰好带 exit_code 的异常不算拒绝（否则'脚本崩了'能伪装成拒绝）：\n"
                         + text_of(proc))


# --------------------------------------------------------------------- ④ 正对照

class PositiveControlTest(unittest.TestCase):
    """④ 正确用法照旧成功（没有 exit_code），并且与 flag 越界那条路（票 06）确实同一个机制。"""

    def test_a_valid_call_still_works_and_carries_no_exit_code(self):
        proc, fields = probe_call("mmdm.execute_operator('version')", "ok_version.py")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(fields["EXC"][0], "<none>", text_of(proc))
        self.assertEqual(fields["RESULT_OK"][0], "True", text_of(proc))
        self.assertEqual(fields["EXIT_CODE"], ["<none>"], "成功不是拒绝，不该有 exit_code")

    def test_the_flag_scope_refusal_keeps_the_same_code_and_text(self):
        """票 06 那条路不许被票 27 的改动碰坏：同一个机制，第三种拒绝。"""
        out = os.path.join(TMP, "scope.jsonl")
        if os.path.exists(out):
            os.remove(out)
        model = os.path.join(FIXTURES, "chain-hang.pmx")
        motion = os.path.join(FIXTURES, "chain-hang.vmd")
        cli = run_mmdm("dump_bones", "--model", model, "--motion", motion, "--start", "0",
                       "--end", "10", "--output", out, "--substeps", "2")
        self.assertEqual(cli.returncode, 2, text_of(cli))
        cli_line = cli_fail_line(cli)
        self.assertTrue(cli_line.startswith("[FAIL] dump_bones:"), text_of(cli))
        expr = ("mmdm.execute_operator('dump_bones', model=%r, motion=%r, start='0', end='10', "
                "output=%r, substeps='2')" % (model, motion, out))
        proc, fields = probe_call(expr, "scope_agree.py")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(fields["EXC"][0], "FlagScopeError", text_of(proc))
        self.assertEqual(fields["EXIT_CODE"][0], str(cli.returncode), text_of(proc))
        self.assertEqual(fields["TEXT"][0], cli_line, text_of(proc))
        self.assertFalse(os.path.exists(out), "被拒绝的运行不许留下半个产物")


# --------------------------------------------------------------------- ⑤ 结构钉

class StructureTest(unittest.TestCase):
    """⑤ 文本与码各只有一份：入口拼文本、拒绝类给码、Python 侧三种拒绝走同一条表达。"""

    def read(self, relative):
        with open(os.path.join(ROOT, relative), encoding="utf-8") as handle:
            return handle.read()

    def test_the_unknown_operator_text_is_built_once_in_the_entry(self):
        entry = self.read("src/operators/registry.cpp")
        cli = self.read("src/cli/main.cpp")
        self.assertIn('"unknown operator: " + name', entry,
                      "未知算子的点名文本必须由唯一入口拼（票 27：改前两条前端各拼一份）")
        self.assertNotIn('"unknown operator: " + name', cli,
                         "CLI 前端不许再自己拼那份文本（翻译成 rc 与输出即可）")

    def test_the_three_refusals_share_one_expression_in_the_python_front_end(self):
        text = self.read("src/cli/embedded_python.cpp")
        for needle in ("raise_refusal(g_unknown_operator_error, name, result);",
                       "raise_refusal(g_invalid_params_error, name, result);",
                       "raise_refusal(g_flag_scope_error, name, result);"):
            self.assertIn(needle, text, "三种拒绝必须是同一条表达：%s" % needle)
        # 基类 KeyError 是**兼容**（老行为就是 KeyError），名字才是契约（见票 27 的裁决）。
        for name in ("class FlagScopeError(RuntimeError):", "class InvalidParamsError(KeyError):",
                     "class UnknownOperatorError(KeyError):"):
            self.assertIn(name, text, "拒绝类的定义必须在嵌入 Python 前端里：%s" % name)
        self.assertEqual(text.count("exit_code = 2"), 3, "三种拒绝的码必须是同一个数（rc=2）")


if __name__ == "__main__":
    unittest.main(verbosity=2)
