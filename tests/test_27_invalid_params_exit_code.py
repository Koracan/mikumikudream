#!/usr/bin/env python3
import os
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
TMP = os.path.join(ROOT, "build", "test-tmp", "t27")

CHAIN = "hip,knee"
END = "ankle"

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
    script = write_text(os.path.join(TMP, script_name), "import mmdm\n" + body)
    return run_mmdm("-b", "--python", script)


def cli_fail_line(proc):
    for line in text_of(proc).splitlines():
        if line.startswith("[FAIL] ") and "python script failed" not in line:
            return line
    return ""


def case_refusals():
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


class PythonRefusalExpressionTest(unittest.TestCase):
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


class CliAndPythonAgreeTest(unittest.TestCase):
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
                self.assertEqual(fields["EXIT_CODE"][0], str(cli.returncode),
                                 "CLI rc=%d 而 Python exit_code=%s：同一个拒绝两种码"
                                 % (cli.returncode, fields["EXIT_CODE"][0]))
                self.assertEqual(fields["TEXT"][0], cli_line,
                                 "两条前端同一行拒绝文本必须逐字节相同：CLI=%r Python=%r"
                                 % (cli_line, fields["TEXT"][0]))
                for product in case["products"]:
                    self.assertFalse(os.path.exists(product),
                                     "被拒绝的运行留下了产物：%s" % product)


class UncaughtRefusalExitCodeTest(unittest.TestCase):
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
        proc = run_raw("foreign.py", (
            "class LooksLikeARefusal(Exception):\n"
            "    exit_code = 7\n"
            "\n"
            "raise LooksLikeARefusal('not ours')\n"))
        self.assertEqual(proc.returncode, 1,
                         "自己造的、恰好带 exit_code 的异常不算拒绝（否则'脚本崩了'能伪装成拒绝）：\n"
                         + text_of(proc))


class PositiveControlTest(unittest.TestCase):
    def test_a_valid_call_still_works_and_carries_no_exit_code(self):
        proc, fields = probe_call("mmdm.execute_operator('version')", "ok_version.py")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(fields["EXC"][0], "<none>", text_of(proc))
        self.assertEqual(fields["RESULT_OK"][0], "True", text_of(proc))
        self.assertEqual(fields["EXIT_CODE"], ["<none>"], "成功不是拒绝，不该有 exit_code")

    def test_the_flag_scope_refusal_keeps_the_same_code_and_text(self):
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


class StructureTest(unittest.TestCase):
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
        for name in ("class FlagScopeError(RuntimeError):", "class InvalidParamsError(KeyError):",
                     "class UnknownOperatorError(KeyError):"):
            self.assertIn(name, text, "拒绝类的定义必须在嵌入 Python 前端里：%s" % name)
        self.assertEqual(text.count("exit_code = 2"), 3, "三种拒绝的码必须是同一个数（rc=2）")


if __name__ == "__main__":
    unittest.main(verbosity=2)
