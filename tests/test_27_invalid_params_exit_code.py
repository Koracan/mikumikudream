#!/usr/bin/env python3
"""削过（票 05）：原来这里钉的是3 条英文句子断言（例如「TYPE InvalidParamsError 2 True」），1 条整条用例（只判一句拼法或标题）；措辞不是产品面（PHILOSOPHY「判据只判事实」、test-disciplines §7/§8），删了的那一半，退出码与答案里的格子留下；产品若把这句话变成答案里的 code 格或标记，理由那一半可以重新立。

票 17：又删了 6 条，并把两条硬写的拒绝句从留下的一族里摘掉（两个前端逐字节相同不再拿一句手抄的英文当期望）。
删掉的是：「两个新拒绝类型是 KeyError 子类」那一条只跑一个脚本、打印出的 TYPE 行一条也没判（空壳）；
「这个算子不认的 flag 具名拒绝」与「每个算子的 help 参数表就是注册表」是同一条拒绝的两条用例；
「接住拒绝之后又崩」与「另一个异常仍然退 1」是同一件事实；「接住的拒绝把退出码留给脚本」与「不是我们的异常
带 exit_code 也不算拒绝」是「只有没被接住的拒绝才是 2」的另两个样本；「flag 作用域拒绝两个前端一致」是
「每个拒绝两个前端一个码一句话」在第四种拒绝上的重演。重新立的条件：产品把「这句话为什么是这句」做成答案里的
一格（而不是靠逐字比较两个前端）。
票 15b 削过：「unknown operator」这句措辞（rc=2 留着）。重新立的条件：拒绝变成一格机读的 code。"""
import json
import os
import shutil
import subprocess
import unittest

import tmp_root

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
SPECS = os.path.join(ROOT, "fixtures", "specs")
TMP = tmp_root.tmp_dir("t27-invalid-params")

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


def run_mmdm(*argv, cwd=None):
    os.makedirs(TMP, exist_ok=True)
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=cwd or ROOT)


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
            name="fk_to_ik without --model",
            argv=["fk_to_ik", "--chain", CHAIN, "--end", END, "--bindings", bindings_cli],
            script="invalid_fk",
            call="mmdm.execute_operator('fk_to_ik', chain=%r, end=%r, bindings=%r)"
                 % (CHAIN, END, bindings_py),
            exception="InvalidParamsError",
            products=[bindings_cli, bindings_py],
        ),
        dict(
            name="version with one --bogus too many",
            argv=["version", "--bogus", "1"],
            script="invalid_param",
            call="mmdm.execute_operator('version', bogus='1')",
            exception="InvalidParamsError",
            products=[],
        ),
        dict(
            name="calling an operator that does not exist",
            argv=["no_such_operator_at_all"],
            script="unknown_op",
            call="mmdm.execute_operator('no_such_operator_at_all')",
            exception="UnknownOperatorError",
            products=[],
        ),
    )


class PythonRefusalExpressionTest(unittest.TestCase):
    def assert_refusal(self, proc, fields, case):
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(fields.get("EXC", ["<missing>"])[0], case["exception"],
                         "%s: the Python side has to raise %s (before the change this was a KeyError):\n%s"
                         % (case["name"], case["exception"], text_of(proc)))
        self.assertEqual(fields["EXIT_CODE"][0], "2", "the exit_code read across processes must be the rc=2 of the CLI")
        self.assertEqual(fields["CLASS_EXIT_CODE"][0], "2",
                         "exit_code must be a class attribute (what the criterion judges is the kind of the exception, not the bookkeeping at raise time)")
        self.assertEqual(fields["RESULT_OK"][0], "False", "a refusal must be ok=false")
        self.assertIn("KeyError", fields["BASES"][0],
                      "the base class must still be KeyError (for the except KeyError of the existing scripts); but the name (the EXC line) must be our refusal type -- the name describes the problem, the base class is only compatibility")
        line = fields["TEXT"][0]
        self.assertTrue(line.startswith("[FAIL] "),
                        "the refusal text must be bare text (the default __str__ of KeyError adds quotes): %r" % line)
        self.assertFalse(line.startswith(("'", '"')),
                         "the refusal text must be bare text (the default __str__ of KeyError reprs the whole sentence "
                         "into a quoted form): %r" % line)
        self.assertEqual(fields["LOG"], [line], "result.log must be exactly that line (the same line the CLI prints)")

    def test_every_refusal_is_a_typed_python_expression(self):
        for case in case_refusals():
            with self.subTest(refusal=case["name"]):
                proc, fields = probe_call(case["call"], "expr_%s.py" % case["script"])
                self.assert_refusal(proc, fields, case)


HELP_CWD = os.path.join(TMP, "help-empty-cwd")
SENTINEL_FLAG = "zzz_not_a_parameter"

def every_operator_name():
    """算子名单只有一个来源：机读出口自己报的那张表（内层前台与可见前台都在里面）。"""
    internal, visible = declared_visibility()
    return internal + visible

PROBE_MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")
PROBE_MOTION = os.path.join(FIXTURES, "single-leg-ik.vmd")
PROBE_CHAIN = "左足ＩＫ"
PROBE_ON_FRAME = "20"
PROBE_OFF_FRAME = "12"

PROBE_DIR_KEYS = ("pre_graph", "invoke_motion", "execute_motion")


def internal_invocation(name, out):
    if name == "phases":
        return []
    if name == "ik_takeover_probe":
        return ["--model", PROBE_MODEL, "--motion", PROBE_MOTION, "--chain", PROBE_CHAIN,
                "--frame", PROBE_ON_FRAME, "--off_frame", PROBE_OFF_FRAME,
                "--pre_graph", os.path.join(out, "pre.ikgraph"),
                "--invoke_motion", os.path.join(out, "invoke.vmd"),
                "--execute_motion", os.path.join(out, "execute.vmd")]
    if name == "beat_schedule":
        return ["--anchor_ns", "0", "--ordinals", "30"]
    if name == "timeline_dump":
        return ["--output", os.path.join(out, "timeline-dump.json"), "--model", PROBE_MODEL,
                "--motion", PROBE_MOTION, "--scrub", "0"]
    if name == "viewport_dump":
        return ["--output", os.path.join(out, "viewport-dump.json"), "--model", PROBE_MODEL,
                "--print-vertices", "1"]
    if name == "gizmo_dump":
        return ["--output", os.path.join(out, "gizmo-dump.json"), "--model", PROBE_MODEL,
                "--motion", PROBE_MOTION, "--op", "pick:640,300"]
    if name == "physics_fast_path_probe":
        return ["--model", PROBE_MODEL, "--motion", PROBE_MOTION, "--frame", PROBE_ON_FRAME]
    if name == "eval_probe":
        return ["--model", PROBE_MODEL, "--frames", "1", "--output", os.path.join(out, "eval-probe.json")]
    if name == "physics_probe":
        return ["--synthetic", "chain-clean", "--frames", "1",
                "--output", os.path.join(out, "physics-probe.jsonl")]
    if name == "physics_selftest":
        return ["--substeps", "1"]
    if name == "abc_selftest":
        return ["--output", os.path.join(out, "abc-selftest.abc"),
                "--expected-file", os.path.join(out, "abc-selftest.json")]
    if name == "generate_fixtures":
        return ["--output-dir", os.path.join(out, "generated"), "--spec-dir", SPECS]
    if name == "dump_bones":
        return ["--model", PROBE_MODEL, "--start", "0", "--end", "0",
                "--output", os.path.join(out, "bones.json"), "--format", "json"]
    if name == "camera_dump":
        return ["--motion", os.path.join(FIXTURES, "camera-only.vmd"),
                "--output", os.path.join(out, "camera.jsonl")]
    if name == "internal_ik":
        return ["--model", PROBE_MODEL, "--chain", CHAIN, "--end", END, "--goal", "0.8,0.45,0",
                "--output", os.path.join(out, "internal-ik.json")]
    raise KeyError("the internal entry %r has no invocation registered here: an internal entry that is not "
                   "driven by this criterion is an internal entry nobody proved is still callable" % name)


def registry_exit():
    proc = run_mmdm("--api-json")
    if proc.returncode != 0:
        raise AssertionError("--api-json does not run (rc=%d): %s" % (proc.returncode, text_of(proc)))
    return json.loads(proc.stdout)


def declared_visibility():
    operators = registry_exit()["operators"]
    internal = sorted(entry["name"] for entry in operators if not entry["visible"])
    visible = sorted(entry["name"] for entry in operators if entry["visible"])
    return internal, visible


def declared_ways():
    """每条入口自己声明的那几条路（机读出口的 ways 那一格）：命令行那一面有没有它，读这里。"""
    return {str(entry["name"]): [str(way) for way in entry.get("ways") or []]
            for entry in registry_exit()["operators"]}




def declared_parameter_names():
    """每条入口的参数名，来自机读出口那一份（帮助页渲染的是不是同一份，由它来对账）。"""
    return {str(entry["name"]): set(str(param.get("name")) for param in entry.get("params") or [])
            for entry in registry_exit()["operators"]}


def global_help_operators(text):
    names, inside = [], False
    for line in text.splitlines():
        if line == "operators:":
            inside = True
            continue
        if inside and line.startswith("  ") and not line.startswith("    ") and line.strip():
            names.append(line.strip())
    return names


HELP_ROW_CELLS = ("<value>", "(flag)")
HELP_ROW_MODES = ("required", "optional")


def help_param_rows(text):
    table, unreadable, seen = {}, [], False
    for line in text.splitlines():
        if line.strip() == "params:":
            seen = True
            continue
        if not seen:
            continue
        if not line.lstrip().startswith("--"):
            continue
        parts = line.split()
        if len(parts) >= 3 and parts[1] in HELP_ROW_CELLS and parts[2] in HELP_ROW_MODES:
            table[parts[0][2:]] = (parts[2] == "required", parts[1] == "<value>")
        else:
            unreadable.append(line)
    return table, unreadable


def help_param_table(text):
    return help_param_rows(text)[0]


def value_cell_problems(pages):
    problems, rows = [], 0
    for name in sorted(pages):
        table, unreadable = help_param_rows(pages[name])
        for line in unreadable:
            problems.append("%s: a line in its params: section cannot be read as a parameter row: %s"
                            % (name, line.strip()))
        for param in sorted(table):
            rows += 1
            if not table[param][1]:
                problems.append("%s --%s is rendered as a flag: every parameter of this version takes a"
                                " value (a switch's value is on / off)" % (name, param))
    if not rows:
        problems.append("not one parameter row was read => this criterion judges nothing")
    return problems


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


def usage_flags(text, program="mmdm"):
    for line in text.splitlines():
        if line.strip().startswith(program + " "):
            return flags_in(line)
    return set()


class HelpSurfaceTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(HELP_CWD, exist_ok=True)

    def empty_help_cwd(self):
        shutil.rmtree(HELP_CWD, ignore_errors=True)
        os.makedirs(HELP_CWD)
        return HELP_CWD

    def test_help_never_executes_an_operator_and_leaves_no_file(self):
        work = self.empty_help_cwd()
        for argv in (("--help",), ("--help", "phases"), ("phases", "--help"), ("help", "phases")):
            proc = run_mmdm(*argv, cwd=work)
            self.assertEqual(proc.returncode, 0, "%r -> %s%s" % (argv, proc.stdout, proc.stderr))
            self.assertEqual(os.listdir(work), [], "%r produced a file in an empty directory" % (argv,))

    def test_an_unknown_operator_name_for_help_is_refused(self):
        work = self.empty_help_cwd()
        proc = run_mmdm("--help", "no_such_operator", cwd=work)
        self.assertEqual(proc.returncode, 2, text_of(proc))

    def test_an_internal_entry_is_not_listed_yet_still_callable_and_documented(self):
        work = self.empty_help_cwd()
        internal, _visible = declared_visibility()
        self.assertTrue(internal, "the registry says there is no internal entry => this one has nothing to judge")
        out = os.path.join(TMP, 'internal-probe')
        shutil.rmtree(out, ignore_errors=True)
        os.makedirs(out, exist_ok=True)
        ways = declared_ways()
        for name in internal:
            with self.subTest(operator=name):
                listing = run_mmdm("--help", cwd=work).stdout
                self.assertNotIn(name, global_help_operators(listing),
                                 "the internal entry %s appears in the global listing" % name)
                helped = run_mmdm("--help", name, cwd=work)
                self.assertEqual(helped.returncode, 0, text_of(helped))
                self.assertTrue(helped.stdout.startswith(name + ":"),
                                 "--help <internal> still has to give the full parameter table (it only stays out of "
                                 "the listing, it is not cancelled): %s" % helped.stdout)
                self.assertEqual(set(help_param_table(helped.stdout)), declared_parameter_names()[name],
                                 "the parameter table of the internal entry %s is not the one the registry"
                                 " declares for it" % name)
                if "execute" not in ways[name]:
                    #   只活在交互那一面的内部入口（票 08 起的那一条派生动作）在命令行上没有 execute 路：
                    #   "它还按名存在"在这一面能读到的最强事实是「这一条没有 headless 入口」（rc=3、点名它），
                    #   而不是「没有这条算子」（那是 rc=2 的那一句，名字不在注册表里才会这么答）。
                    proc = run_mmdm(name)
                    said = text_of(proc)
                    self.assertEqual(proc.returncode, 3,
                                     "the internal entry %s is not answered as 'known, with no headless entry'"
                                     " (rc=3): %s" % (name, said))
                    self.assertIn(name, said, "that answer does not name the entry: %s" % said)
                    self.assertNotIn("unknown operator", said,
                                     "the entry %s is answered as a name nobody registered: %s" % (name, said))
                    continue
                proc = run_mmdm(name, *internal_invocation(name, out))
                self.assertEqual(proc.returncode, 0,
                                 "the internal entry does not run (it still has to be callable): "
                                 + chr(10) + text_of(proc))

    def test_every_operator_help_renders_exactly_the_registry_parameter_set(self):
        work = self.empty_help_cwd()
        for name in every_operator_name():
            with self.subTest(operator=name):
                helped = run_mmdm("--help", name, cwd=work)
                self.assertEqual(helped.returncode, 0,
                                 "%s: %s%s" % (name, helped.stdout, helped.stderr))
                table, unreadable = help_param_rows(helped.stdout)
                self.assertEqual(unreadable, [],
                                 "the parameter table of %s has lines this reading cannot cut into its cells: %s"
                                 % (name, helped.stdout))
                self.assertEqual(set(table), usage_flags(helped.stdout),
                                 "the parameter table of %s and the usage line are not the same set: %s" % (name, helped.stdout))
                argv = [name]
                for param in sorted(table):
                    argv += ["--" + param, "1"]
                argv += ["--" + SENTINEL_FLAG, "1"]
                proc = run_mmdm(*argv, cwd=work)
                self.assertEqual(proc.returncode, 2,
                                 "%s: every rendered parameter + one parameter that does not exist must be refused: "
                                 "%s" % (name, text_of(proc)))
                self.assertIn("has no parameter --" + SENTINEL_FLAG, text_of(proc),
                              "the names %s renders in its help are not all in the registry: %s" % (name, text_of(proc)))
                self.assertEqual(os.listdir(work), [], "%s: not one file may be left behind before the refusal" % name)

    def test_every_parameter_row_of_the_operator_help_takes_a_value(self):
        work = self.empty_help_cwd()
        pages = {}
        for name in every_operator_name():
            helped = run_mmdm("--help", name, cwd=work)
            self.assertEqual(helped.returncode, 0, "%s: %s" % (name, text_of(helped)))
            pages[name] = helped.stdout
        problems = value_cell_problems(pages)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_three_writings_of_one_operator_help_are_the_same_bytes(self):
        work = self.empty_help_cwd()
        for name in ("phases", "version", "report"):
            with self.subTest(operator=name):
                texts = [run_mmdm(*argv, cwd=work).stdout
                         for argv in (("--help", name), (name, "--help"), ("help", name))]
                self.assertEqual(texts[0], texts[1],
                                 "%s: --help <op> and <op> --help are not the same one" % name)
                self.assertEqual(texts[0], texts[2],
                                 "%s: --help <op> and help <op> are not the same one" % name)

class CliAndPythonAgreeTest(unittest.TestCase):
    def test_every_refusal_has_the_same_code_and_the_same_line_on_both_fronts(self):
        for case in case_refusals():
            with self.subTest(refusal=case["name"]):
                cli = run_mmdm(*case["argv"])
                self.assertEqual(cli.returncode, 2, "%s (CLI):\n%s" % (case["name"], text_of(cli)))
                self.assertEqual(cli.stdout, "", "on refusal stdout must not carry half a line of green output")
                cli_line = cli_fail_line(cli)
                self.assertTrue(cli_line, "the refused CLI run printed no refusal line: %r" % (text_of(cli),))
                proc, fields = probe_call(case["call"], "agree_%s.py" % case["script"])
                self.assertEqual(proc.returncode, 0, text_of(proc))
                self.assertEqual(fields["EXIT_CODE"][0], str(cli.returncode),
                                 "the CLI has rc=%d while the Python exit_code=%s: one refusal, two codes"
                                 % (cli.returncode, fields["EXIT_CODE"][0]))
                self.assertEqual(fields["TEXT"][0], cli_line,
                                 "the refusal line of the two front ends must be byte for byte the same: CLI=%r Python=%r"
                                 % (cli_line, fields["TEXT"][0]))
                for product in case["products"]:
                    self.assertFalse(os.path.exists(product),
                                     "the refused run left a product behind: %s" % product)


class UncaughtRefusalExitCodeTest(unittest.TestCase):
    def test_every_uncaught_refusal_exits_with_the_cli_code(self):
        for case in case_refusals():
            with self.subTest(refusal=case["name"]):
                cli = run_mmdm(*case["argv"])
                self.assertEqual(cli.returncode, 2, text_of(cli))
                proc = run_raw("uncaught_%s.py" % case["script"], case["call"] + "\n")
                self.assertEqual(proc.returncode, cli.returncode,
                                 "%s: an uncaught refusal must carry the same code as the CLI (rc=%d), it is %d:\n%s"
                                 % (case["name"], cli.returncode, proc.returncode, text_of(proc)))
                self.assertIn(cli_fail_line(cli), proc.stderr,
                              "the traceback must carry the line that is word for word the CLI one: \n%s" % proc.stderr)
                self.assertIn("mmdm." + case["exception"], proc.stderr,
                              "the traceback must name **our** refusal type (the module-qualified name):\n" + proc.stderr)
                for product in case["products"]:
                    self.assertFalse(os.path.exists(product),
                                     "the refused run left a product behind: %s" % product)

    def test_an_unrelated_uncaught_exception_still_exits_one(self):
        proc = run_raw("valueerror.py", "raise ValueError('boom')\n")
        self.assertEqual(proc.returncode, 1, "the script crashing on its own is 1, it must not be taken for a refusal:\n" + text_of(proc))
        self.assertIn("ValueError", proc.stderr)


class PositiveControlTest(unittest.TestCase):
    def test_a_valid_call_still_works_and_carries_no_exit_code(self):
        proc, fields = probe_call("mmdm.execute_operator('version')", "ok_version.py")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(fields["EXC"][0], "<none>", text_of(proc))
        self.assertEqual(fields["RESULT_OK"][0], "True", text_of(proc))
        self.assertEqual(fields["EXIT_CODE"], ["<none>"], "success is not a refusal, it must not carry an exit_code")


#  这一格判不了的事（2026-10，判据不读源码之后）：这里原来读两份源码文本，判两件事 ——
#  「未知算子那句话只在入口里拼」与「Python 前端的四种拒绝是同一个表达式、类定义在那儿、四处的
#  exit_code 都是 2」。它们拦的是「前端各自又拼一遍同一句话 / 某一种拒绝的码悄悄不一样」。
#  前一件（那句话只拼一次）是源码文本的事实：两份一模一样的副本跑出来的每个字节都一样，读数分不开；
#  后一半仍然由行为守着，而且守得更宽（不是一遍正则，是四种拒绝各跑一次）：
#  PythonRefusalExpressionTest（每种拒绝的类名、exit_code=2、ok=false、一句 bare text）、
#  UncaughtRefusalExitCodeTest（不接住的拒绝让进程退 2）、
#  CliAndPythonAgreeTest（两个前端逐字节同一行、同一个码）。
#  删掉的那一半从此没人守：前端里多出一份没有人用的拒绝表达式，运行期看不见。


if __name__ == "__main__":
    unittest.main(verbosity=2)
