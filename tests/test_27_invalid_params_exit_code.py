#!/usr/bin/env python3
import json
import os
import shutil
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


def run_mmdm(*argv, timeout=600, cwd=None):
    os.makedirs(TMP, exist_ok=True)
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=cwd or ROOT)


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
        self.assertEqual(fields["EXIT_CODE"][0], "2", "the exit_code read across processes must be the rc=2 of the CLI")
        self.assertEqual(fields["CLASS_EXIT_CODE"][0], "2",
                         "exit_code must be a class attribute (what the criterion judges is the kind of the exception, not the bookkeeping at raise time)")
        self.assertEqual(fields["RESULT_OK"][0], "False", "a refusal must be ok=false")
        self.assertIn("KeyError", fields["BASES"][0],
                      "the base class must still be KeyError (for the except KeyError of the existing scripts); but the name (the EXC line) must be our refusal type -- the name describes the problem, the base class is only compatibility")
        line = fields["TEXT"][0]
        self.assertTrue(line.startswith("[FAIL] "),
                        "拒绝文本必须是裸文本（KeyError 的默认 __str__ 会带引号）：%r" % line)
        self.assertFalse(line.startswith(("'", '"')),
                         "拒绝文本必须是裸文本（KeyError 的默认 __str__ 会把整句 repr 成带引号的形式）：%r" % line)
        self.assertEqual(fields["LOG"], [line], "result.log must be exactly that line (the same line the CLI prints)")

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
                      "the FlagScopeError of ticket 06 must still be a subclass of RuntimeError with exit_code=2")


HELP_CWD = os.path.join(TMP, "help-empty-cwd")
SENTINEL_FLAG = "zzz_not_a_parameter"

#: 算子的名字是兼容性承诺：这份清单就是注册表里那 21 个（含没有参数的 version）。
#: ★ 它判的是「注册表里有哪些名字」与「每个名字都可被调用」—— 不是「帮助里列了哪些」★：
#: 「内部」入口不进**全局**那份清单（它照样可被调用，--help <它> 照样给完整参数表），
#: 所以哪几个是内部的由注册表自己的报告（--api-json）说，不在这里手抄第二份名单（抄了就会漂）。
OPERATOR_NAMES = (
    "abc_selftest", "bake", "camera_dump", "collapse", "dump_bones", "eval_probe", "export_abc",
    "fk_to_ik", "generate_fixtures", "ik_graph_from_model", "ik_takeover", "ik_takeover_probe",
    "inspect", "internal_ik", "motion_delete_key", "motion_restore_record", "motion_set_key",
    "physics_probe", "physics_selftest", "report", "version",
)

#: 内部入口跑一次要的那些参数（一份自检算子的实参）：判据要能调它 ⇒ 它必须真的跑得起来。
PROBE_MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")
PROBE_MOTION = os.path.join(FIXTURES, "single-leg-ik.vmd")
PROBE_CHAIN = "左足ＩＫ"
PROBE_ON_FRAME = "20"
PROBE_OFF_FRAME = "12"
PROBE_CHECKS = 45


def registry_exit():
    """注册表自己的机器可读报告（它说哪些名字可见、哪些是内部的）。"""
    proc = run_mmdm("--api-json")
    if proc.returncode != 0:
        raise AssertionError("--api-json 跑不起来（rc=%d）：%s" % (proc.returncode, text_of(proc)))
    return json.loads(proc.stdout)


def declared_visibility():
    """(内部的那几个, 可见的那几个) —— 期望值来自注册表自己的报告。"""
    operators = registry_exit()["operators"]
    internal = sorted(entry["name"] for entry in operators if not entry["visible"])
    visible = sorted(entry["name"] for entry in operators if entry["visible"])
    return internal, visible




def global_help_operators(text):
    names, inside = [], False
    for line in text.splitlines():
        if line == "operators:":
            inside = True
            continue
        if inside and line.startswith("  ") and not line.startswith("    ") and line.strip():
            names.append(line.strip())
    return names


def help_param_table(text):
    table, seen = {}, False
    for line in text.splitlines():
        if line.strip() == "params:":
            seen = True
            continue
        if not seen:
            continue
        parts = line.split()
        if len(parts) >= 3 and parts[0].startswith("--") and parts[1] in ("<value>", "(flag)") \
                and parts[2] in ("required", "optional"):
            table[parts[0][2:]] = (parts[2] == "required", parts[1] == "<value>")
    return table


def flags_in(text):
    out, index = set(), 0
    while True:
        index = text.find("--", index)
        if index < 0:
            return out
        end = index + 2
        while end < len(text) and (text[end].isalnum() or text[end] in "-_"):
            end += 1
        out.add(text[index + 2:end])
        index = end


def usage_flags(text):
    for line in text.splitlines():
        if line.strip().startswith("mmdm "):
            return flags_in(line)
    return set()


class HelpSurfaceTest(unittest.TestCase):
    """CLI 侧的两类帮助判据：无副作用、参数名集合（措辞不判）。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(HELP_CWD, exist_ok=True)

    def empty_help_cwd(self):
        shutil.rmtree(HELP_CWD, ignore_errors=True)
        os.makedirs(HELP_CWD)
        return HELP_CWD

    def test_help_never_executes_an_operator_and_leaves_no_file(self):
        work = self.empty_help_cwd()
        for argv in (("--help",), ("--help", "bake"), ("bake", "--help"), ("help", "bake")):
            proc = run_mmdm(*argv, cwd=work)
            self.assertEqual(proc.returncode, 0, "%r -> %s%s" % (argv, proc.stdout, proc.stderr))
            self.assertNotIn("[OK]", proc.stdout, "%r：帮助里出现了算子的成功输出" % (argv,))
            self.assertEqual(os.listdir(work), [], "%r 在空目录里产生了文件" % (argv,))

    def test_an_unknown_operator_name_for_help_is_refused_by_name(self):
        work = self.empty_help_cwd()
        proc = run_mmdm("--help", "no_such_operator", cwd=work)
        self.assertEqual(proc.returncode, 2, text_of(proc))
        self.assertIn("unknown operator", text_of(proc))

    def test_the_global_help_lists_every_visible_operator_and_no_internal_one(self):
        """全局清单 == 注册表声明的**可见**集合（两向）；内部的那些一条都不许出现在里面。"""
        work = self.empty_help_cwd()
        proc = run_mmdm("--help", cwd=work)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        internal, visible = declared_visibility()
        listed = global_help_operators(proc.stdout)
        self.assertEqual(sorted(listed), visible,
                         "全局清单应当恰好是可见的那一份（两向）：列了 %r，注册表说可见的是 %r" % (sorted(listed), visible))
        for name in internal:
            self.assertNotIn(name, listed,
                             "内部入口 %s 不许出现在全局清单里：%s" % (name, proc.stdout))
        self.assertEqual(sorted(listed + internal), sorted(OPERATOR_NAMES),
                         "可见 + 内部 必须恰好是那 21 个（两向）：%r" % sorted(listed + internal))
        self.assertNotIn("params:", proc.stdout, "全局帮助里又出现了参数表小节：%s" % proc.stdout)
        self.assertEqual(help_param_table(proc.stdout), {},
                         "全局帮助里出现了逐参数行：%s" % proc.stdout)

    def test_an_internal_entry_is_not_listed_yet_still_callable_and_documented(self):
        """「内部」的唯一语义：不进全局清单，仅此而已 —— --help <它> 照样给完整参数表，它也照样跑得起来。"""
        work = self.empty_help_cwd()
        internal, _visible = declared_visibility()
        self.assertTrue(internal, "the registry says there is no internal entry => this one has nothing to judge")
        out = os.path.join(TMP, 'internal-probe')
        shutil.rmtree(out, ignore_errors=True)
        os.makedirs(out, exist_ok=True)
        for name in internal:
            with self.subTest(operator=name):
                listing = run_mmdm("--help", cwd=work).stdout
                self.assertNotIn(name, global_help_operators(listing),
                                 "内部入口 %s 出现在全局清单里" % name)
                helped = run_mmdm("--help", name, cwd=work)
                self.assertEqual(helped.returncode, 0, text_of(helped))
                self.assertTrue(helped.stdout.startswith(name + ":"),
                                 "--help <内部> 仍然要给完整参数表（它只是不进清单，不是取消了）：%s" % helped.stdout)
                self.assertTrue(help_param_table(helped.stdout),
                                 "内部入口 %s 的参数表是空的" % name)
                proc = run_mmdm(name, "--model", PROBE_MODEL,
                                 "--motion", PROBE_MOTION, "--chain", PROBE_CHAIN,
                                 "--frame", PROBE_ON_FRAME, "--off_frame", PROBE_OFF_FRAME,
                                 "--pre_graph", os.path.join(out, 'pre.ikgraph'),
                                 "--invoke_graph", os.path.join(out, 'invoke.ikgraph'),
                                 "--execute_graph", os.path.join(out, 'execute.ikgraph'))
                text = text_of(proc)
                self.assertEqual(proc.returncode, 0, '内部入口跑不起来（它必须照样可被调用）：' + chr(10) + text)
                self.assertIn("%d/%d checks passed" % (PROBE_CHECKS, PROBE_CHECKS), text,
                                 "自检那条没全过：%s" % text)

    def test_every_operator_help_renders_exactly_the_registry_parameter_set(self):
        work = self.empty_help_cwd()
        for name in OPERATOR_NAMES:
            with self.subTest(operator=name):
                helped = run_mmdm("--help", name, cwd=work)
                self.assertEqual(helped.returncode, 0,
                                 "%s: %s%s" % (name, helped.stdout, helped.stderr))
                table = help_param_table(helped.stdout)
                self.assertEqual(set(table), usage_flags(helped.stdout),
                                 "%s 的参数表与 usage 行不是同一份集合：%s" % (name, helped.stdout))
                argv = [name]
                for param in sorted(table):
                    argv += ["--" + param, "1"]
                argv += ["--" + SENTINEL_FLAG, "1"]
                proc = run_mmdm(*argv, cwd=work)
                self.assertEqual(proc.returncode, 2,
                                 "%s：渲染出的每个参数 + 一个不存在的参数必须被拒绝："
                                 "%s" % (name, text_of(proc)))
                self.assertIn("has no parameter --" + SENTINEL_FLAG, text_of(proc),
                              "%s 帮助里渲染出的名字不全在注册表里：%s" % (name, text_of(proc)))
                self.assertEqual(os.listdir(work), [], "%s：拒绝之前不许留下任何文件" % name)

    def test_a_flag_this_operator_does_not_declare_is_refused_by_name(self):
        work = self.empty_help_cwd()
        cases = (("version", "model"), ("ik_graph_from_model", "motion"),
                 ("ik_graph_from_model", "output"), ("motion_delete_key", "translation"),
                 ("dump_bones", "h1-mode"), ("physics_selftest", "gravity"))
        for name, flag in cases:
            with self.subTest(operator=name, flag=flag):
                helped = run_mmdm("--help", name, cwd=work)
                self.assertNotIn(flag, help_param_table(helped.stdout),
                                 "%s 的帮助里出现了它不该有的 --%s：%s" % (name, flag, helped.stdout))
                proc = run_mmdm(name, "--" + flag, "1", cwd=work)
                self.assertEqual(proc.returncode, 2, "%s --%s:\n%s" % (name, flag, text_of(proc)))
                self.assertIn("has no parameter --" + flag, text_of(proc),
                              "%s 必须点名拒绝 --%s：%s" % (name, flag, text_of(proc)))

    def test_the_three_writings_of_one_operator_help_are_the_same_bytes(self):
        work = self.empty_help_cwd()
        for name in ("bake", "version", "report"):
            with self.subTest(operator=name):
                texts = [run_mmdm(*argv, cwd=work).stdout
                         for argv in (("--help", name), (name, "--help"), ("help", name))]
                self.assertEqual(texts[0], texts[1],
                                 "%s：--help <op> 与 <op> --help 不是同一份" % name)
                self.assertEqual(texts[0], texts[2],
                                 "%s：--help <op> 与 help <op> 不是同一份" % name)

class CliAndPythonAgreeTest(unittest.TestCase):
    def test_every_refusal_has_the_same_code_and_the_same_line_on_both_fronts(self):
        for case in case_refusals():
            with self.subTest(refusal=case["name"]):
                cli = run_mmdm(*case["argv"])
                self.assertEqual(cli.returncode, 2, "%s（CLI）:\n%s" % (case["name"], text_of(cli)))
                self.assertEqual(cli.stdout, "", "on refusal stdout must not carry half a line of green output")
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
        self.assertEqual(fields["EXIT_CODE"], ["<none>"], "success is not a refusal, it must not carry an exit_code")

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
        self.assertFalse(os.path.exists(out), "a refused run must not leave half a product behind")


class StructureTest(unittest.TestCase):
    def read(self, relative):
        with open(os.path.join(ROOT, relative), encoding="utf-8") as handle:
            return handle.read()

    def test_the_unknown_operator_text_is_built_once_in_the_entry(self):
        entry = self.read("src/operators/registry.cpp")
        cli = self.read("src/cli/main.cpp")
        self.assertIn('"unknown operator: " + name', entry,
                      "the naming text of an unknown operator must be assembled by the single entry point (ticket 27: before the change the two front ends each assembled one)")
        self.assertNotIn('"unknown operator: " + name', cli,
                         "the CLI front end must not assemble that text itself any more (translating it into the rc and the output is enough)")

    def test_every_refusal_of_the_python_front_end_is_the_same_expression(self):
        text = self.read("src/cli/embedded_python.cpp")
        refusals = ("raise_refusal(g_unknown_operator_error, name, result);",
                    "raise_refusal(g_invalid_params_error, name, result);",
                    "raise_refusal(g_flag_scope_error, name, result);",
                    "raise_refusal(g_context_refused_error, name, result);")
        for needle in refusals:
            self.assertIn(needle, text, "每一种拒绝都必须是同一条表达：%s" % needle)
        for name in ("class FlagScopeError(RuntimeError):", "class InvalidParamsError(KeyError):",
                     "class UnknownOperatorError(KeyError):", "class ContextRefusedError(RuntimeError):"):
            self.assertIn(name, text, "拒绝类的定义必须在嵌入 Python 前端里：%s" % name)
        # 四种拒绝 = 四条类定义 = 四个 rc=2（多一种拒绝而少一个类，或反过来，都红）。
        self.assertEqual(text.count("exit_code = 2"), len(refusals),
                         "the code of every kind of refusal must be the same number (rc=2)")


if __name__ == "__main__":
    unittest.main(verbosity=2)
