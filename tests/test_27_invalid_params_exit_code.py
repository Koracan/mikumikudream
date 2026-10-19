#!/usr/bin/env python3
import json
import os
import shutil
import subprocess
import unittest

import tmp_root

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
TMP = tmp_root.tmp_dir("t27")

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
            cli_line="[FAIL] operator 'fk_to_ik' requires --model",
            exception="InvalidParamsError",
            products=[bindings_cli, bindings_py],
        ),
        dict(
            name="version with one --bogus too many",
            argv=["version", "--bogus", "1"],
            script="invalid_param",
            call="mmdm.execute_operator('version', bogus='1')",
            cli_line="[FAIL] operator 'version' has no parameter --bogus",
            exception="InvalidParamsError",
            products=[],
        ),
        dict(
            name="calling an operator that does not exist",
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

OPERATOR_NAMES = (
    "abc_selftest", "appearance", "bake", "beat_schedule", "camera_dump", "collapse", "content_digest", "digest",
    "dump_bones", "edit_pose", "eval_probe", "evidence", "export_abc", "export_baked_vmd",
    "fk_to_ik", "generate_fixtures", "gizmo_dump", "ik_graph_from_model", "ik_takeover",
    "ik_takeover_probe",
    "inspect", "internal_ik", "keypose", "motion_delete_key", "motion_restore_record",
    "motion_set_key", "move_camera", "new_project", "open_model", "open_motion", "open_project",
    "physics_probe", "physics_selftest", "pick", "redo", "render_display", "render_frame", "report",
    "reset_physics",
    "save_project", "select_bone", "select_model", "set_frame",
    "set_preview", "set_render_device", "state", "timeline_dump", "toggle_panel", "toggle_physics",
    "undo", "version",
    "viewport_dump",
)

PROBE_MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")
PROBE_MOTION = os.path.join(FIXTURES, "single-leg-ik.vmd")
PROBE_CHAIN = "左足ＩＫ"
PROBE_ON_FRAME = "20"
PROBE_OFF_FRAME = "12"
PROBE_CHECKS = 45

PROBE_DIR_KEYS = ("pre_graph", "invoke_graph", "execute_graph")


def internal_invocation(name, out):
    if name == "ik_takeover_probe":
        argv = ["--model", PROBE_MODEL, "--motion", PROBE_MOTION, "--chain", PROBE_CHAIN,
                "--frame", PROBE_ON_FRAME, "--off_frame", PROBE_OFF_FRAME,
                "--pre_graph", os.path.join(out, "pre.ikgraph"),
                "--invoke_graph", os.path.join(out, "invoke.ikgraph"),
                "--execute_graph", os.path.join(out, "execute.ikgraph")]
        return argv, "%d/%d checks passed" % (PROBE_CHECKS, PROBE_CHECKS)
    if name == "beat_schedule":
        return ["--anchor_ns", "0", "--ordinals", "30"], "[OK] beat schedule:"
    if name == "timeline_dump":
        return (["--output", os.path.join(out, "timeline-dump.json"), "--model", PROBE_MODEL,
                 "--motion", PROBE_MOTION, "--scrub", "0"],
                "[OK] timeline dump: wrote")
    if name == "viewport_dump":
        return (["--output", os.path.join(out, "viewport-dump.json"), "--model", PROBE_MODEL,
                 "--print-vertices", "1"],
                "[OK] viewport dump: wrote")
    if name == "gizmo_dump":
        return (["--output", os.path.join(out, "gizmo-dump.json"), "--model", PROBE_MODEL,
                 "--motion", PROBE_MOTION, "--op", "pick:640,300"],
                "[OK] gizmo dump: wrote")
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
        for argv in (("--help",), ("--help", "bake"), ("bake", "--help"), ("help", "bake")):
            proc = run_mmdm(*argv, cwd=work)
            self.assertEqual(proc.returncode, 0, "%r -> %s%s" % (argv, proc.stdout, proc.stderr))
            self.assertNotIn("[OK]", proc.stdout, "%r: the help shows the success output of the operator" % (argv,))
            self.assertEqual(os.listdir(work), [], "%r produced a file in an empty directory" % (argv,))

    def test_an_unknown_operator_name_for_help_is_refused_by_name(self):
        work = self.empty_help_cwd()
        proc = run_mmdm("--help", "no_such_operator", cwd=work)
        self.assertEqual(proc.returncode, 2, text_of(proc))
        self.assertIn("unknown operator", text_of(proc))

    def test_the_global_help_lists_every_visible_operator_and_no_internal_one(self):
        work = self.empty_help_cwd()
        proc = run_mmdm("--help", cwd=work)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        internal, visible = declared_visibility()
        listed = global_help_operators(proc.stdout)
        self.assertEqual(sorted(listed), visible,
                         "the global listing has to be exactly the visible one (both directions): it lists %r, "
                         "the registry says the visible ones are %r" % (sorted(listed), visible))
        for name in internal:
            self.assertNotIn(name, listed,
                             "the internal entry %s must not appear in the global listing: %s" % (name, proc.stdout))
        self.assertEqual(sorted(listed + internal), sorted(OPERATOR_NAMES),
                         "visible + internal has to be exactly those %d (both directions): %r"
                         % (len(OPERATOR_NAMES), sorted(listed + internal)))
        self.assertNotIn("params:", proc.stdout, "the global help has the parameter-table section again: %s" % proc.stdout)
        self.assertEqual(help_param_table(proc.stdout), {},
                         "the global help has per-parameter lines: %s" % proc.stdout)

    def test_an_internal_entry_is_not_listed_yet_still_callable_and_documented(self):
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
                                 "the internal entry %s appears in the global listing" % name)
                helped = run_mmdm("--help", name, cwd=work)
                self.assertEqual(helped.returncode, 0, text_of(helped))
                self.assertTrue(helped.stdout.startswith(name + ":"),
                                 "--help <internal> still has to give the full parameter table (it only stays out of "
                                 "the listing, it is not cancelled): %s" % helped.stdout)
                self.assertTrue(help_param_table(helped.stdout),
                                 "the parameter table of the internal entry %s is empty" % name)
                argv, expected = internal_invocation(name, out)
                proc = run_mmdm(name, *argv)
                text = text_of(proc)
                self.assertEqual(proc.returncode, 0, 'the internal entry does not run (it still has to be callable): ' + chr(10) + text)
                self.assertIn(expected, text,
                                 "the entry's own closing line is missing from the run of %s: %s" % (name, text))

    def test_every_operator_help_renders_exactly_the_registry_parameter_set(self):
        work = self.empty_help_cwd()
        for name in OPERATOR_NAMES:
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

    def test_a_flag_this_operator_does_not_declare_is_refused_by_name(self):
        work = self.empty_help_cwd()
        cases = (("version", "model"), ("ik_graph_from_model", "motion"),
                 ("ik_graph_from_model", "output"), ("motion_delete_key", "translation"),
                 ("dump_bones", "h1-mode"), ("physics_selftest", "gravity"))
        for name, flag in cases:
            with self.subTest(operator=name, flag=flag):
                helped = run_mmdm("--help", name, cwd=work)
                self.assertNotIn(flag, help_param_table(helped.stdout),
                                 "the help of %s has a --%s it must not have: %s" % (name, flag, helped.stdout))
                proc = run_mmdm(name, "--" + flag, "1", cwd=work)
                self.assertEqual(proc.returncode, 2, "%s --%s:\n%s" % (name, flag, text_of(proc)))
                self.assertIn("has no parameter --" + flag, text_of(proc),
                              "%s has to refuse --%s by name: %s" % (name, flag, text_of(proc)))

    def test_every_parameter_row_of_the_operator_help_takes_a_value(self):
        work = self.empty_help_cwd()
        pages = {}
        for name in OPERATOR_NAMES:
            helped = run_mmdm("--help", name, cwd=work)
            self.assertEqual(helped.returncode, 0, "%s: %s" % (name, text_of(helped)))
            pages[name] = helped.stdout
        problems = value_cell_problems(pages)
        self.assertEqual(problems, [], "\n".join(problems))
        name = sorted(pages)[0]
        table, unreadable = help_param_rows(pages[name])
        self.assertEqual(unreadable, [], "the page of %s has unreadable rows: %r" % (name, unreadable))
        param = sorted(table)[0]
        lines = pages[name].splitlines(True)
        for index, line in enumerate(lines):
            parts = line.split()
            if parts[:2] == ["--" + param, "<value>"]:
                lines[index] = line.replace("<value>", "(flag)", 1)
                break
        else:
            self.fail("no row for --%s in the page of %s: %r" % (param, name, pages[name][:300]))
        doctored = dict(pages)
        doctored[name] = "".join(lines)
        problems = value_cell_problems(doctored)
        self.assertTrue(problems, "a row rendered as a flag stayed green")
        self.assertIn(param, " ".join(problems))
        self.assertTrue(value_cell_problems({}), "an empty set of pages stayed green => no range at all")

    def test_the_three_writings_of_one_operator_help_are_the_same_bytes(self):
        work = self.empty_help_cwd()
        for name in ("bake", "version", "report"):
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
                self.assertEqual(cli_line, case["cli_line"],
                                 "the refusal text of the CLI changed: %r" % (text_of(cli),))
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
                self.assertIn(case["cli_line"], proc.stderr,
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

    def test_catching_the_refusal_then_crashing_still_exits_one(self):
        case = case_refusals()[0]
        proc = run_raw("catch_then_crash.py",
                       "try:\n    " + case["call"] + "\n"
                       "except mmdm.InvalidParamsError:\n    pass\n"
                       "raise ValueError('a different failure after catching the refusal')\n")
        self.assertEqual(proc.returncode, 1,
                         "crashing somewhere else after catching the refusal must still be 1 (the reverse confusion is "
                         "not allowed either):\n" + text_of(proc))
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
                         "an exception of your own that happens to carry exit_code is not a refusal (otherwise "
                         "'the script crashed' could masquerade as a refusal):\n"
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
        text = self.read("src/cli/embedded_python_module.cpp")
        refusals = ("raise_refusal(g_unknown_operator_error, name, result);",
                    "raise_refusal(g_invalid_params_error, name, result);",
                    "raise_refusal(g_flag_scope_error, name, result);",
                    "raise_refusal(g_context_refused_error, name, result);")
        for needle in refusals:
            self.assertIn(needle, text, "every kind of refusal has to be the same expression: %s" % needle)
        for name in ("class FlagScopeError(RuntimeError):", "class InvalidParamsError(KeyError):",
                     "class UnknownOperatorError(KeyError):", "class ContextRefusedError(RuntimeError):"):
            self.assertIn(name, text, "the definitions of the refusal classes have to be in the embedded Python front end: %s" % name)
        self.assertEqual(text.count("exit_code = 2"), len(refusals),
                         "the code of every kind of refusal must be the same number (rc=2)")


if __name__ == "__main__":
    unittest.main(verbosity=2)
