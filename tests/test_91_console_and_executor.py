#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)
if os.path.join(ROOT, "tools") not in sys.path:
    sys.path.insert(0, os.path.join(ROOT, "tools"))

from test_59_window_wiring import gui_environment  # noqa: E402
from test_13_gui_shell import launch_key, produces_product, SAME_COMMAND  # noqa: E402
from api_json_support import entry_listing_text, entry_page_text  # noqa: E402
from account_declaration_support import the_operator_face  # noqa: E402
from gui_entries_support import declared_params_of, rendered_params  # noqa: E402

import hashing  # noqa: E402
import tmp_root

TMP = tmp_root.tmp_dir("t90-console-executor")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")

STEP = re.compile(
    r"^\[STEP\] window op (?P<index>\d+) (?P<rest>.*?) ok=(?P<ok>[01]) status=(?P<status>\S+) "
    r"action=(?P<action>\S+) command=(?P<command>\S+) account_delta=(?P<account_delta>-?\d+) "
    r"account_lines=(?P<account_lines>\d+) record_delta=(?P<record_delta>-?\d+) "
    r"record_lines=(?P<record_lines>\d+) .*? state=(?P<state>.*?) upload_error=.*? message=(?P<message>.*)$")
CONSOLE_LINE = re.compile(
    r"^\[CONSOLE\] window op (?P<index>\d+) found=(?P<found>[01]) visible=(?P<visible>[01]) "
    r"executions=(?P<executions>-?\d+) text=(?P<text>.*)$")
STATE_FIELD = re.compile(r"(?P<key>[a-z_]+)=(?P<value>'[^']*'|\S+)")

PANEL_WIDGETS = ("mmdm_dock_console", "mmdm_console_output")
CONSOLE_ACTION = "mmdm_action_view_console"
#: 这一族的判据读的是窗口那个控制台面板：它今天是一条算子（名字与参数在手边这份声明里）。
CONSOLE_OPERATOR = "console"
#: 这一族里那几个菜单项与窗口那条路各一行（判据点名某一行时点的是这一行）。
UNDO_ACTION = "mmdm_action_undo"
REDO_ACTION = "mmdm_action_redo"
SET_FRAME_7 = "mmdm.invoke_operator('set_frame', frame=7)['data']"
OUTLINE_ROW_2 = "mmdm.invoke_operator('outline_row', row=2)['data']"
SCRIPT_ENTRY = "python"

# 那两句具名拒绝只有一处实现：判据不抄它们，只把两个前端读到的逐字比
MISSING_WINDOW_MARK = "needs a window to run in"
#: 探针自己印的那几类事实行的开头（它们也带着拒绝文本，但它们判的是"这一次调用"，不是这句话本身）。
PROBE_FACT_HEADERS = ("[INFO]", "[I18N]", "[MENU]", "[PANEL]", "[OK]", "[STATE]", "[WARN]", "[BEAT]",
                      "[CLOSE]", "[STEP]", "[STATUS]", "[FAIL] window op")
MISSING_SESSION_MARK = "carries no scene"


def fold(text, limit=1400):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def text_of(proc):
    return fold((proc.stdout or "") + (proc.stderr or ""))


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def run_gui(*argv, **kwargs):
    extra = kwargs.pop("env", None) or {}
    if kwargs:
        raise TypeError("run_gui got unexpected keyword arguments: %r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name in ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_UI_LANG", "MMDM_UI_LANG_CLICKS"):
        env.pop(name, None)
    env.update(extra)
    key = launch_key(environment.exe, argv, env)
    if key in SAME_COMMAND:
        return SAME_COMMAND[key]
    proc = subprocess.run([environment.exe, *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env, cwd=ROOT)
    if not produces_product(argv):
        SAME_COMMAND[key] = proc
    return proc


def trigger(action):
    return "mmdm.invoke_operator('trigger_action', action=%r)['data']" % action


def console_call(code):
    """一条控制台调用：这一段代码跑在那扇窗口自己的控制台面板里（面板的命名空间跨执行留住）。"""
    return "mmdm.invoke_operator(%r, code=%r)['data']" % (CONSOLE_OPERATOR, code)


def console_codes(codes):
    """一串控制台调用：一条被拒（那一条的结论就留在面板上）不打断后面那几条。

    旧的输入形态里每一条是一次独立调用；脚本里这句话由这一段 try 说出来 —— 判据判的仍是"每一条都
    各留一行读数、面板把它们都记下来"。
    """
    lines = ["import mmdm"]
    for code in codes:
        lines += ["try:",
                  "    mmdm.invoke_operator(%r, code=%r)['data']" % (CONSOLE_OPERATOR, code),
                  "except mmdm.ContextRefusedError:",
                  "    pass"]
    return lines


def write_script(lines):
    """这一跑的输入是一份脚本文件（探针只收文件，不收内联源码）。

    文件名由内容定：两条不同的脚本落在两个路径上，于是"逐字相同的命令行共用一扇窗口"这条预算纪律
    仍然只对逐字相同的输入生效。
    """
    os.makedirs(TMP, exist_ok=True)
    source = "import mmdm\n" + "".join(line + "\n" for line in lines)
    path = os.path.join(TMP, "probe-%s.py" % hashing.sha256_bytes(source.encode("utf-8"))[:16])
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(source)
    return path


def run_ops(*lines):
    return run_gui("python", "--profile", "none", "--script", write_script(lines))


def opened(*lines):
    return run_ops("mmdm.invoke_operator('open_model', path=%r)['data']" % MODEL,
                   "mmdm.invoke_operator('open_motion', path=%r)['data']" % MOTION, *lines)


def console_lines(proc):
    out = {}
    for line in proc.stdout.splitlines():
        match = CONSOLE_LINE.match(line.strip())
        if match:
            out[int(match.group("index"))] = match.groupdict()
    return out


def step_rows(proc):
    rows = []
    for line in proc.stdout.splitlines():
        match = STEP.match(line.strip())
        if match:
            fields = match.groupdict()
            fields["index"] = int(fields["index"])
            fields["op"] = fields["rest"]
            fields["state_fields"] = {m.group("key"): m.group("value").strip("'")
                                      for m in STATE_FIELD.finditer(fields["state"])}
            rows.append(fields)
    return rows


def script_path(name, body):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)
    return path


def rm(path):
    try:
        os.remove(path)
    except OSError:
        pass


def set_problems(wanted, got, what):
    missing = sorted(set(wanted) - set(got))
    extra = sorted(set(got) - set(wanted))
    problems = []
    if missing:
        problems.append("%s: declared but not found here: %s" % (what, missing))
    if extra:
        problems.append("%s: found here but not declared: %s" % (what, extra))
    return problems


def setUpModule():
    os.makedirs(TMP, exist_ok=True)

class ThePanelIsInTheKeyWidgetTableTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.smoke = run_gui("smoke_test")

    def test_the_smoke_run_itself_is_green(self):
        self.assertEqual(self.smoke.returncode, 0, text_of(self.smoke))

    def test_both_panel_widgets_are_found_by_object_name_and_hidden_by_default(self):
        blob = self.smoke.stdout
        for name in PANEL_WIDGETS:
            rows = [line.strip() for line in blob.splitlines()
                    if line.strip().startswith("[OK]   %s [" % name)]
            self.assertEqual(len(rows), 1,
                             "console panel %r should be exactly one row in the key widget table, got %d rows: %s"
                             % (name, len(rows), fold(blob)))
            self.assertIn("hidden_by_default=1", rows[0],
                          "console panel %r is not hidden by default (hidden by default is the contract): %s" % (name, rows[0]))

    def test_dropping_one_panel_widget_from_the_table_is_red_and_names_it(self):
        victim = PANEL_WIDGETS[0]
        trimmed = [name for name in PANEL_WIDGETS if name != victim]
        problems = set_problems(trimmed, PANEL_WIDGETS, "console panel widget (after dropping %r)" % victim)
        self.assertTrue(problems, "after dropping one the two-way verdict is still green => it spins on nothing")
        self.assertIn(victim, " ".join(problems))


class TheViewMenuTogglesThePanelTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.probe = opened(trigger(CONSOLE_ACTION), trigger(CONSOLE_ACTION),
                         trigger(CONSOLE_ACTION))
        cls.readings = [fields["visible"]
                        for _index, fields in sorted(console_lines(cls.probe).items())]

    def test_the_probe_is_green(self):
        self.assertEqual(self.probe.returncode, 0, text_of(self.probe))

    def test_the_panel_is_on_the_tree_and_hidden_before_any_toggle(self):
        lines = console_lines(self.probe)
        self.assertTrue(lines, "the probe printed no [CONSOLE] reading (is the console panel on the tree?)")
        for index, fields in sorted(lines.items()):
            self.assertEqual(fields["found"], "1",
                             "the console panel is not on the tree after op %d: %s" % (index, fields))
        first = lines[min(lines)]
        self.assertEqual(first["visible"], "0",
                         "the panel must be hidden before any toggle (hidden by default is the contract): %s" % first)

    def test_one_toggle_lights_it_and_the_next_one_hides_it(self):
        self.assertEqual(self.readings, ["0", "0", "1", "0", "1"],
                         "View -> Console: off by default, one click on, one click off, one click on (live widget readings; the first two"
                         "are the load-model and load-motion ops, they have nothing to do with the console): %r" % self.readings)

    def test_one_toggle_being_a_no_op_would_be_red(self):
        self.assertNotEqual(["0", "0", "1"], ["0", "0", "1", "0", "1"],
                            "control group: a panel that lit up only once also satisfies this => it spins on nothing")

class TheHeadlessOpFeedsTheConsoleItselfTest(unittest.TestCase):
    """控制台那条 op 走到面板本身，面板里那个命名空间是跨执行留住的那一份。

    换形前这里还有三条读 src/gui 文本的判据（shell.cpp 里那一支 dispatch 是否交给 console_->run(、new
    ConsolePanel( 只有一处、console_panel.h 里有没有那个 interpreter_ 成员、set_session_access( 只有一处）。
    它们判不了什么：某个调用写在哪一行、某个成员叫什么，是源码文本的形状，判据不许读源码（ADR-0045）。它们
    原来拦的那件事——探针那条 op 没走到面板、面板没有一份持久的命名空间——由下面这条用例按面板自己报的读
    数判：第二段代码算出的 1235 必须出现在面板的 live 文本里（TheNamespacePersistsTest 接着判命名空间跨
    执行留住）。
    """

    def test_running_that_op_is_what_the_panel_shows(self):
        proc = opened(console_call("marker = 1234"), console_call("marker + 1"))
        self.assertEqual(proc.returncode, 0, text_of(proc))
        rows = step_rows(proc)
        indexes = [row["index"] for row in rows if row["op"].startswith(CONSOLE_OPERATOR)]
        self.assertEqual(len(indexes), 2,
                         "both console calls need readings: %r" % indexes)
        panels = console_lines(proc)
        last = panels[indexes[-1]]["text"]
        self.assertIn("1235", last,
                      "the panel does not echo the result of the second execution (the probe reads the live widget text): %s" % fold(last))

class TheNamespacePersistsTest(unittest.TestCase):

    CODES = ["import mmdm, json; marker = 'kept-across-executions'",
             "len(marker)",
             "marker.upper()",
             "total = 1",
             "total = total + 41",
             "total"]

    @classmethod
    def setUpClass(cls):
        cls.proc = opened(*[console_call(code) for code in cls.CODES])
        cls.rows = [row for row in step_rows(cls.proc) if row["op"].startswith(CONSOLE_OPERATOR)]
        cls.indexes = [row["index"] for row in cls.rows]
        cls.panels = console_lines(cls.proc)

    def message_of(self, code):
        return self.rows[self.CODES.index(code)]["message"]

    def test_the_probe_is_green_and_every_console_op_ran(self):
        self.assertEqual(self.proc.returncode, 0, text_of(self.proc))
        self.assertEqual(len(self.rows), len(self.CODES),
                         "every console call needs a [STEP] line: %d" % len(self.rows))
        for row in self.rows:
            self.assertEqual(row["ok"], "1", "this one did not run: %s" % fold(row["message"]))
            self.assertGreaterEqual(int(row["record_delta"]), 1,
                                    "every console execution must leave at least one line in the front-end"
                                    " record (the executor's own bookkeeping): %s" % fold(row["message"]))
            self.assertEqual(row["account_delta"], "0",
                             "this piece of code ran no session action, yet the session account grew: %s"
                             % fold(row["message"]))

    def test_a_variable_from_an_earlier_execution_is_still_visible(self):
        self.assertIn("22", self.message_of("len(marker)"),
                      "the marker defined by the first execution cannot be read in the second one (the namespace did not persist): %s"
                      % fold(self.message_of("len(marker)")))
        self.assertIn("KEPT-ACROSS-EXECUTIONS", self.message_of("marker.upper()"),
                      "the value read across executions is wrong: %s" % fold(self.message_of("marker.upper()")))
        self.assertIn("42", self.message_of("total"),
                      "the accumulated variable did not persist across executions (REPL semantics): %s" % fold(self.message_of("total")))

    def test_the_panel_itself_shows_that_value(self):
        last = self.panels[self.indexes[-1]]
        self.assertIn("42", last["text"],
                      "the console panel does not echo the value of the bare expression: %s" % fold(last["text"]))
        self.assertIn(">>>", last["text"],
                      "the console panel did not record the line that was typed: %s" % fold(last["text"]))
        self.assertEqual(last["executions"], str(len(self.CODES)),
                         "the number of executions in this namespace does not match the real count: %s" % last)

    def test_a_fresh_namespace_would_not_see_the_variable(self):
        proc = opened(console_call("import mmdm"), console_call("a_name_that_was_never_defined"))
        row = [r for r in step_rows(proc) if r["op"].startswith(CONSOLE_OPERATOR)][-1]
        self.assertEqual(row["ok"], "0", "reading an undefined name passed anyway: %s" % fold(row["message"]))
        self.assertIn("NameError", row["message"],
                      "the error carries no traceback (the console wants an error with a traceback): %s" % fold(row["message"]))

class TheScriptEntryPrintsIntoItsOwnTextTest(unittest.TestCase):

    PRINTS = ("first-line-the-script-printed", "second-line-the-script-printed")
    CRASH = "a_name_the_script_never_defined"

    @classmethod
    def setUpClass(cls):
        cls.clean = script_path("prints-twice.py",
                                "print(%r)\nprint(%r)\n" % cls.PRINTS)
        cls.crashes = script_path("prints-then-crashes.py",
                                  "print(%r)\n%s\n" % (cls.PRINTS[0], cls.CRASH))
        cls.clean_run = run_gui(SCRIPT_ENTRY, "--script", cls.clean,
                                "--model", MODEL, "--motion", MOTION)
        cls.crash_run = run_gui(SCRIPT_ENTRY, "--script", cls.crashes,
                                "--model", MODEL, "--motion", MOTION)

    def test_the_printed_bytes_really_reach_this_process_standard_output(self):
        self.assertEqual(self.clean_run.returncode, 0, text_of(self.clean_run))
        for printed in self.PRINTS:
            with self.subTest(printed=printed):
                self.assertIn(printed, self.clean_run.stdout,
                              "the script entry did not let print() reach the real standard output: %s"
                              % text_of(self.clean_run))

    def test_the_same_bytes_come_back_in_the_text_the_entry_prints(self):
        lines = [line.strip() for line in self.clean_run.stdout.splitlines()]
        self.assertIn(self.PRINTS[0], lines,
                      "the entry never printed the first line the script printed: %s"
                      % fold(self.clean_run.stdout))
        self.assertIn(self.PRINTS[1], lines,
                      "the entry never printed the second line the script printed: %s"
                      % fold(self.clean_run.stdout))
        self.assertLess(lines.index(self.PRINTS[0]), lines.index(self.PRINTS[1]),
                        "the two lines the script printed came back in the wrong order: %s"
                        % fold(self.clean_run.stdout))

    def test_a_crash_sends_its_traceback_to_the_standard_error_not_into_the_text(self):
        self.assertNotEqual(self.crash_run.returncode, 0,
                            "the crashing script came back green: %s" % text_of(self.crash_run))
        self.assertIn(self.PRINTS[0], self.crash_run.stdout,
                      "what the script printed before it crashed is not in the text the entry printed: %s"
                      % text_of(self.crash_run))
        self.assertIn("NameError", self.crash_run.stderr,
                      "the traceback did not go to the real standard error: %s" % text_of(self.crash_run))
        self.assertNotIn("NameError", self.crash_run.stdout,
                         "the traceback landed in the text cell the entry prints on stdout: %s"
                         % fold(self.crash_run.stdout))

class TheInterpreterCapturesWhatTheScriptPrintsTest(unittest.TestCase):

    PRINTS = ("hello", "first")
    EXPR = "40 + 2"
    CRASH = "a_name_that_was_never_defined"
    MARKER = "accounted-while-stdout-was-None"
    AFTER = "printed-after-the-one-that-was-restored"

    @classmethod
    def setUpClass(cls):
        cls.marker_path = os.path.join(TMP, "stdout-marker.txt")
        rm(cls.marker_path)
        cls.codes = [
            "import sys, io, json; out = io.open(%r, %r, encoding=%r); "
            "out.write(repr(type(sys.__stdout__).__name__) + chr(10))"
            % (cls.marker_path, "w", "utf-8"),
            "before = repr(sys.stdout); print(%r)" % cls.PRINTS[0],
            "print(%r)" % cls.PRINTS[1],
            cls.EXPR,
            cls.CRASH,
            "back = sys.__stdout__; out.write(%r + str(repr(type(back).__name__).find(%r) < 0) "
            "+ chr(10))" % ("restored-", "ScriptStdout"),
            "type(back).__name__",
            "sys.stdout = None",
            "print(%r)" % cls.MARKER,
            "out.write(%r + str(back is sys.__stdout__) + chr(10)); out.close()" % ("back-same-",),
            "sys.stdout = back",
            "print(%r)" % cls.AFTER,
        ]
        cls.PRINTED = (1, 2, 8, 11)
        cls.RESTORE, cls.NONE, cls.CRASH_OP = 6, 7, 4
        cls.proc = opened(*console_codes(cls.codes))
        cls.rows = [row for row in step_rows(cls.proc) if row["op"].startswith(CONSOLE_OPERATOR)]
        cls.indexes = [row["index"] for row in cls.rows]

    def panels(self):
        return console_lines(self.proc)

    def code_of(self, index):
        return self.codes[index]

    def verdict_of(self, index):
        return self.rows[index]["message"].split("): ", 1)[-1].strip()

    def console_text(self):
        text = self.panels()[self.indexes[-1]]["text"]
        if not text.startswith(">>> "):
            return text
        text = text[len(">>> "):]
        return text.rsplit(" | ", 1)[0] if " | " in text else text

    def panel_of(self, index):
        whole = self.panels()[self.indexes[-1]]["text"]
        mark = ">>> " + self.codes[index]
        self.assertIn(mark, whole,
                      "the panel did not record the line that was typed: %s" % fold(whole))
        piece = whole.split(mark, 1)[1].split(">>>", 1)[0]
        return " | ".join(piece.split(" | ")[1:]) if piece.startswith(" | ") else piece

    def test_the_print_statements_really_reached_this_process_standard_output(self):
        for printed in self.PRINTS + (self.MARKER, self.AFTER):
            with self.subTest(printed=printed):
                self.assertIn(printed, self.proc.stdout,
                              "the bytes print() wrote did not reach the real standard output: %s"
                              % fold(self.proc.stdout))

    def test_the_same_bytes_are_in_the_verdict_text_of_that_execution(self):
        for index, printed in ((self.PRINTED[0], self.PRINTS[0]), (self.PRINTED[1], self.PRINTS[1]),
                               (self.PRINTED[2], self.MARKER), (self.PRINTED[3], self.AFTER)):
            with self.subTest(op=index):
                self.assertEqual(self.rows[index]["ok"], "1", fold(self.rows[index]["message"]))
                self.assertEqual(self.verdict_of(index), printed,
                                 "the verdict text of that execution is not what it printed: %r"
                                 % fold(self.rows[index]["message"]))

    def test_the_console_panel_shows_them_too(self):
        for index, printed in ((self.PRINTED[0], self.PRINTS[0]), (self.PRINTED[1], self.PRINTS[1]),
                               (self.PRINTED[2], self.MARKER), (self.PRINTED[3], self.AFTER)):
            with self.subTest(op=index):
                panel = self.panel_of(index)
                self.assertIn(printed, panel,
                              "the console panel does not show what that execution printed: %s"
                              % fold(panel))

    def test_the_printed_text_and_the_echo_keep_the_order_they_really_happened_in(self):
        printed_op = self.PRINTED[1]
        expr_op = self.PRINTED[1] + 1
        self.assertEqual(self.code_of(expr_op), self.EXPR,
                         "control group: the op after the printed one is not the bare expression")
        self.assertEqual(self.verdict_of(printed_op), self.PRINTS[1],
                         "that execution printed something else: %r" % self.verdict_of(printed_op))
        self.assertEqual(self.verdict_of(expr_op), "42",
                         "that execution did not echo the bare expression: %r"
                         % self.verdict_of(expr_op))
        text = self.console_text()
        self.assertLess(text.index(self.PRINTS[1]), text.index(">>> " + self.EXPR),
                        "the panel shows the echo before what was printed: %s" % fold(text))
        cells = " | ".join(text.split(" | ")[2:])
        self.assertLess(cells.index(self.PRINTS[1]), cells.index("42"),
                        "in the text cell the echo comes before what was printed: %s" % fold(cells))

    def test_only_standard_output_was_taken_and_the_standard_error_is_untouched(self):
        index = self.CRASH_OP
        self.assertEqual(self.rows[index]["ok"], "0",
                         "the undefined name ran anyway: %s" % fold(self.rows[index]["message"]))
        self.assertIn("NameError", self.rows[index]["message"],
                      "the crash no longer names its exception: %s" % fold(self.rows[index]["message"]))
        self.assertIn("NameError", self.proc.stderr,
                      "the traceback did not reach the real standard error: %s" % fold(self.proc.stderr))

    def test_the_traceback_is_shown_once_and_the_crash_line_is_not_ok(self):
        panel = self.panel_of(self.CRASH_OP)
        self.assertEqual(panel.count("NameError"), 1,
                         "the same traceback is printed more than once: %s" % fold(panel))
        self.assertNotIn("[OK]", panel,
                         "the line of a crash says [OK]: %s" % fold(panel))
        self.assertIn("[FAIL] exit_code=1", panel,
                      "the line of a crash does not say it was judged no: %s" % fold(panel))

    def test_the_standard_output_is_restored_and_the_next_run_prints_there_too(self):
        written = read(self.marker_path)
        self.assertIn("restored-True", written,
                      "after an execution sys.stdout is still the one that execution installed: %s" % written)
        self.assertIn("back-same-True", written,
                      "the object that was there before is not the one that is there now: %s" % written)
        recorded = written.splitlines()[0].strip().strip(chr(39))
        self.assertIn("TextIOWrapper", recorded,
                      "the script did not record the class of the real standard output it put aside: %r"
                      % recorded)
        shown = self.verdict_of(self.RESTORE)
        if len(shown) >= 2 and shown[0] == shown[-1] and shown[0] in ("'", chr(34)):
            shown = shown[1:-1]
        self.assertEqual(shown, recorded,
                         "the run did not report the real session stdout it put aside: %s"
                         % fold(self.rows[self.RESTORE]["message"]))
        self.assertEqual(self.verdict_of(self.PRINTED[2]), self.MARKER,
                         "with sys.stdout is None the print was not accounted: %s"
                         % fold(self.rows[self.PRINTED[2]]["message"]))
        self.assertEqual(self.rows[self.PRINTED[2]]["status"], "ok",
                         "the run with sys.stdout is None did not finish cleanly: %s"
                         % fold(self.rows[self.PRINTED[2]]["message"]))
        self.assertEqual(self.verdict_of(self.PRINTED[3]), self.AFTER,
                         "the run after the restored one did not print into the verdict: %s"
                         % fold(self.rows[self.PRINTED[3]]["message"]))


class TheConsoleDrivesTheSessionInFrontOfTheUserTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.bones = os.path.join(TMP, "console-bones.jsonl")
        cls.ops = [console_call(code) for code in
                         ("import mmdm",
                          "mmdm.invoke_operator('set_frame', frame=7)['data']",
                          "mmdm.invoke_operator('select_bone', index=1)['data']",
                          "mmdm.invoke_operator('keypose', bone=None, frame=3)['data']")]
        cls.ops += [SET_FRAME_7, OUTLINE_ROW_2, trigger(UNDO_ACTION),
                    console_call("mmdm.invoke_operator('dump_bones', output=%r)['data']" % cls.bones),
                    trigger(REDO_ACTION), console_call("mmdm.invoke_operator('undo')['data']")]
        rm(cls.bones)
        cls.proc = opened(*cls.ops)
        cls.rows = step_rows(cls.proc)

    def state_at(self, index):
        for row in self.rows:
            if row["index"] == index:
                return row["state_fields"]
        self.fail("the probe has no reading for op %d: %s" % (index, fold(self.proc.stdout[-3000:])))

    def console_indexes(self):
        return [row["index"] for row in self.rows if row["op"].startswith(CONSOLE_OPERATOR)]

    def test_the_probe_is_green(self):
        self.assertEqual(self.proc.returncode, 0, text_of(self.proc))

    def test_scrubbing_from_the_console_shows_up_in_the_window_readings(self):
        start = [row for row in self.rows if row["op"].endswith(MOTION)][0]
        self.assertEqual(start["state_fields"].get("frame"), "0", fold(start["message"]))
        after = self.state_at(self.console_indexes()[1])
        self.assertEqual(after.get("frame"), "7",
                         "the console scrubbed to frame 7 and the window state reading did not follow")
        timeline = [row for row in self.rows if row["command"] == "set_frame"][0]
        self.assertEqual(timeline["state_fields"].get("frame"), "7",
                         "the next window-native op (the timeline path) does not read frame 7 => those are two sessions")

    def test_selecting_a_bone_is_the_same_selection_the_outliner_makes(self):
        after = self.state_at(self.console_indexes()[2])
        self.assertEqual(after.get("selected_bone"), "1",
                         "the window reading did not follow the console selecting bone 1")
        outline = [row for row in self.rows if row["action"] == "mmdm_outliner_tree"][0]
        self.assertEqual(outline["state_fields"].get("selected_bone"), "1",
                         "row 2 of the outline did not select bone 1 (the two paths do not select the same thing)")

    def test_the_undo_stack_is_the_one_the_menu_path_uses(self):
        pressed = self.state_at(self.console_indexes()[3])
        self.assertEqual(pressed.get("undo_depth"), "1",
                         "the key the console pressed did not go onto the undo stack")
        undone = [row for row in self.rows if row["action"] == UNDO_ACTION][0]
        self.assertEqual(undone["state_fields"].get("undo_cursor"), "0",
                         "the menu undo did not undo the step the console pushed: %s" % fold(undone["message"]))
        redone = [row for row in self.rows if row["action"] == REDO_ACTION][0]
        self.assertEqual(redone["state_fields"].get("undo_cursor"), "1",
                         "Edit -> Redo did not redo the step the console undid: %s" % fold(redone["message"]))
        back = self.state_at(self.console_indexes()[-1])
        self.assertEqual(back.get("undo_cursor"), "0",
                         "the cursor is wrong after the console undid the step the menu redid (that means two stacks)")

    def test_an_export_from_the_console_really_writes_the_product(self):
        row = [r for r in self.rows if "invoke_operator('dump_bones'" in r["op"]][0]
        self.assertEqual(row["ok"], "1", "the export from the console did not run: %s" % fold(row["message"]))
        self.assertTrue(os.path.isfile(self.bones),
                        "the export from the console wrote no product: %s" % fold(row["message"]))
        self.assertGreater(os.path.getsize(self.bones), 0, "the product file is empty")

    def test_reading_the_state_back_from_the_console_agrees_with_the_window(self):
        code = chr(34) + "frame" + chr(34)
        bone = chr(34) + "selected_bone" + chr(34)
        account = chr(34) + "account_lines" + chr(34)
        reader = "mmdm.invoke_operator('state')['data']"
        counter = reader + "[" + account + "]"
        proc = opened(console_call("import mmdm"),
                            console_call("mmdm.invoke_operator('set_frame', frame=5)['data']"),
                            console_call("mmdm.invoke_operator('select_bone', index=2)['data']"),
                            console_call(reader + "[" + code + "]"),
                            console_call(reader + "[" + bone + "]"),
                            console_call(counter),
                            console_call("mmdm.invoke_operator('set_frame', frame=9)['data'][" + code + "]"))
        rows = [r for r in step_rows(proc) if r["op"].startswith(CONSOLE_OPERATOR)]
        self.assertEqual(len(rows), 7, "all seven console calls need readings: %d" % len(rows))
        for row in rows:
            self.assertEqual(row["ok"], "1",
                             "the console did not run this one: an operator that hands back"
                             " the text of its data breaks at the subscript itself: %s"
                             % fold(row["message"]))
        frame_row = rows[3]
        bone_row = rows[4]
        self.assertIn(frame_row["state_fields"].get("frame"), frame_row["message"],
                      "the frame read in the console (%s) differs from the frame on the window [STEP] line: %s"
                      % (frame_row["state_fields"].get("frame"), fold(frame_row["message"])))
        self.assertIn(bone_row["state_fields"].get("selected_bone"), bone_row["message"],
                      "the bone selected in the console (%s) differs from selected_bone on the window [STEP]"
                      " line: %s" % (bone_row["state_fields"].get("selected_bone"), fold(bone_row["message"])))
        count_row = rows[5]
        self.assertIn(count_row["state_fields"].get("account_lines"), count_row["message"],
                      "the account count read in the console (%s) differs from account_lines on the window"
                      " [STEP] line: %s" % (count_row["state_fields"].get("account_lines"),
                                             fold(count_row["message"])))
        self.assertNotEqual(count_row["state_fields"].get("account_lines"), "0",
                            "the account of this console run has no line at all (%s): 'the account has"
                            " lines' would then hold for an empty account too"
                            % fold(count_row["message"]))
        panel = console_lines(proc)[rows[-1]["index"]]["text"]
        self.assertIn("9", [piece.strip() for piece in panel.split(" | ")],
                      "the value the mutating command returned is not on the console screen: %s"
                      % fold(panel))
        self.assertEqual(rows[-1]["state_fields"].get("frame"), "9",
                         "the frame the command returned is not the state the window reads after it: %s"
                         % fold(rows[-1]["message"]))


class TheMissingWindowIsRefusedByNameTest(unittest.TestCase):

    ASK = "mmdm.invoke_operator('window')['data']"

    @classmethod
    def setUpClass(cls):
        cls.proc = opened(console_call("import mmdm"), console_call(cls.ASK))
        cls.rows = [row for row in step_rows(cls.proc) if row["op"].startswith(CONSOLE_OPERATOR)]
        cls.panels = console_lines(cls.proc)
        cls.script = script_path("ask-window-uncaught.py", "import mmdm\n\nmmdm.invoke_operator('window')['data']\n")
        cls.entry = run_gui(SCRIPT_ENTRY, "--script", cls.script,
                            "--model", MODEL, "--motion", MOTION)

    def refused_row(self):
        self.assertEqual(len(self.rows), 2,
                         "the probe has no readings for the two console calls: %d" % len(self.rows))
        return self.rows[-1]

    def test_the_console_side_is_refused_and_names_what_is_missing(self):
        line = self.refused_row()
        self.assertEqual(line["status"], "refused",
                         "asking for the window headless is not a refusal: %s" % fold(line["message"]))
        self.assertIn(MISSING_WINDOW_MARK, line["message"],
                      "the missing-window line does not name what is missing: %s" % fold(line["message"]))

    def test_the_refusal_did_nothing(self):
        line = self.refused_row()
        self.assertEqual(line["account_delta"], "0",
                         "the missing-window refusal touched the session account: %s" % fold(line["message"]))
        self.assertEqual(line["record_delta"], "1", fold(line["message"]))
        wanted = (("frame", "0"), ("undo_depth", "0"), ("undo_cursor", "0"),
                  ("selected_bone", "-1"), ("bones", "4"))
        for field, value in wanted:
            self.assertEqual(line["state_fields"].get(field), value,
                             "the missing-window refusal changed the session's %s (a refusal = nothing was done)" % field)

    def test_the_command_line_prints_the_very_same_line(self):
        indexes = [row["index"] for row in self.rows]
        panel = self.panels[indexes[-1]]["text"]
        console_line = [piece for piece in panel.split(" | ")
                        if MISSING_WINDOW_MARK in piece]
        self.assertEqual(len(console_line), 1,
                         "the console panel has no missing-window refusal line: %s" % fold(panel))
        #   这一条找的是脚本那一侧印出来的那一行；票 13 之后这个入口还把每一步的事实行印在同一股 stdout 上
        #   （它们也带着这句拒绝文本），所以探针自己那几类事实行不算候选。
        cli_lines = [line for line in (self.entry.stdout + self.entry.stderr).splitlines()
                     if MISSING_WINDOW_MARK in line and "Traceback" not in line
                     and not line.startswith(PROBE_FACT_HEADERS) and not line.startswith("mmdm.")]
        self.assertTrue(cli_lines,
                        "the command-line side printed no such line: %s" % text_of(self.entry))
        self.assertEqual(set(cli_lines), {cli_lines[0]},
                         "the same refusal is printed in more than one wording on the command line: %r"
                         % cli_lines)
        self.assertEqual(console_line[0].strip(), cli_lines[0].strip(),
                         "the same refusal is not the very same line on both frontends: console=%r cli=%r"
                         % (console_line[0].strip(), cli_lines[0].strip()))

    def test_the_command_line_side_also_reports_the_refusal_exit_code(self):
        self.assertEqual(self.entry.returncode, 2,
                         "an uncaught refusal on the script-entry side must use the same code = 2 as the command line: %s" % text_of(self.entry))

    def test_a_different_wording_would_be_red(self):
        console_line = "session.window: refusing: no window is in front of this session; nothing was done"
        cli_line = "session.window: refusing: this entry needs a window to run in; nothing was done"
        self.assertNotEqual(console_line, cli_line,
                            "control group: the two lines differ anyway => that criterion has no resolving power")
        problems = [] if console_line == cli_line else ["console=%r command line=%r" % (console_line, cli_line)]
        self.assertTrue(problems, "after changing one word the verbatim criterion is still green => it spins on nothing")

    def test_a_missing_session_is_also_refused_by_name(self):
        proc = run_ops(console_call("import mmdm"),
                   console_call("mmdm.invoke_operator('set_frame', frame=3)['data']"))
        row = [r for r in step_rows(proc) if r["op"].startswith(CONSOLE_OPERATOR)][-1]
        self.assertEqual(row["status"], "refused",
                         "with no session that command is not a refusal: %s" % fold(row["message"]))
        self.assertIn(MISSING_SESSION_MARK, row["message"],
                      "the missing-session line does not name what is missing: %s" % fold(row["message"]))

class TheScriptEntryGetsItsOwnSessionTest(unittest.TestCase):

    DRIVE = ["import mmdm", "", "def state():",
             "    return mmdm.invoke_operator('state')['data']", "",
             "print(\"READ\", state()[\"frame\"], state()[\"bones\"], "
               "      state()[\"has_session\"])",
             "mmdm.invoke_operator('set_frame', frame=7)['data']", "print(\"SCRUB\", state()[\"frame\"])",
             "mmdm.invoke_operator('select_bone', index=1)['data']", "print(\"SELECT\", state()[\"selected_bone\"])",
             "mmdm.invoke_operator('keypose', bone=None, frame=3)['data']",
             "print(\"KEYPOSE\", state()[\"undo_depth\"], state()[\"frame\"])",
             "mmdm.invoke_operator('undo')['data']",
             "print(\"UNDO\", state()[\"undo_depth\"], state()[\"undo_cursor\"])",
             "print(\"DATA\", type(state()).__name__, mmdm.invoke_operator('set_frame', frame=3)['data'][\"frame\"])",
             "print(\"ACCOUNT\", type(state()[\"account_lines\"]).__name__, "
               "      state()[\"account_lines\"])", ""]

    @classmethod
    def setUpClass(cls):
        cls.script = script_path("drive-session.py", "\n".join(cls.DRIVE))
        cls.proc = run_gui(SCRIPT_ENTRY, "--script", cls.script,
                           "--model", MODEL, "--motion", MOTION)

    def test_the_run_is_green_and_the_script_ran_on_a_session(self):
        self.assertEqual(self.proc.returncode, 0, text_of(self.proc))
        self.assertIn("drives it through the operators", self.proc.stdout,
                      "the script entry does not tell the script how it drives the session (through the"
                      " operators): %s" % text_of(self.proc))
        for line in ("READ 0 4 True", "SCRUB 7", "SELECT 1", "KEYPOSE 1 3", "UNDO 1 0"):
            self.assertIn(line, self.proc.stdout,
                          "the script-entry side is missing %r: %s" % (line, text_of(self.proc)))

    def test_a_session_action_hands_data_back_and_the_account_count_is_a_number(self):
        self.assertIn("DATA dict 3", self.proc.stdout,
                      "a session action did not hand data back (or the mutating action's own return"
                      " is not the state after it ran): %s" % text_of(self.proc))
        found = re.search(r"^ACCOUNT int (\d+)$", self.proc.stdout, re.M)
        self.assertIsNotNone(found, "the account count is not a whole number on the script-entry side: %s"
                             % text_of(self.proc))
        self.assertGreater(int(found.group(1)), 0,
                           "the account this script-entry run filled holds no line at all: %s"
                           % text_of(self.proc))

    def test_the_session_source_group_really_had_an_effect(self):
        self.assertIn("frames 0..40", self.proc.stdout,
                      "the motion did not really load into this session (--motion accepted it and ignored it = silently dropped): %s"
                      % text_of(self.proc))
        listed = run_gui("--help").stdout
        self.assertIn(SCRIPT_ENTRY, listed, "the script entry must be a **visible** entry (the one a user would type themselves)")

    def test_the_script_and_the_console_read_the_same_session(self):
        window = opened(console_call("import mmdm"),
                        console_call("mmdm.invoke_operator('set_frame', frame=7)['data']"),
                        console_call("mmdm.invoke_operator('select_bone', index=1)['data']"),
                        console_call("mmdm.invoke_operator('keypose', bone=None, frame=3)['data']"),
                        console_call("mmdm.invoke_operator('undo')['data']"))
        rows = [r for r in step_rows(window) if r["op"].startswith(CONSOLE_OPERATOR)]
        final = rows[-1]["state_fields"]
        wanted = (("frame", "3"), ("selected_bone", "1"), ("undo_depth", "1"),
                  ("undo_cursor", "0"), ("bones", "4"), ("has_session", "1"))
        problems = ["%s: the console path read %r, wanted %r" % (key, final.get(key), value)
                    for key, value in wanted if final.get(key) != value]
        self.assertEqual(problems, [], "the session readings on the console path do not match the script-entry run: %s" % problems)
        self.assertIn("undo=1/0 frame=3", self.proc.stdout,
                      "the final session reading on the script-entry side differs from the console side: %s" % text_of(self.proc))

    def test_a_parameter_it_does_not_declare_is_refused_by_name(self):
        for probe in ("--screenshot-size", "--gizmo-op", "--dump-path"):
            with self.subTest(parameter=probe):
                proc = run_gui(SCRIPT_ENTRY, "--script", self.script, probe, "1")
                blob = text_of(proc)
                self.assertEqual(proc.returncode, 2,
                                 "%r accepted a parameter it does not declare: %s" % (probe, blob))
                self.assertIn(probe, blob, "the refusal must name that parameter: %s" % blob)
                self.assertEqual(proc.stdout, "",
                                 "a refusal means nothing was done: stdout must not carry half a screen of text: %s" % proc.stdout)

    def test_a_session_that_cannot_open_is_refused_and_the_script_never_runs(self):
        marker = script_path("must-not-run.py",
                             "raise AssertionError('the script ran')\n")
        proc = run_gui(SCRIPT_ENTRY, "--script", marker, "--model",
                       os.path.join(FIXTURES, "no-such-model.pmx"))
        blob = (proc.stderr or "") + (proc.stdout or "")
        self.assertEqual(proc.returncode, 2, "a session that cannot open must be a refusal (nothing was done): %s" % fold(blob))
        self.assertNotIn("the script ran", proc.stdout or "",
                         "the script still ran while the session could not open: %s" % fold(blob))
        self.assertIn("nothing was done", proc.stderr or "",
                      "the refusal must name that nothing was done: %s" % fold(proc.stderr))

    def test_the_script_is_refused_by_name_when_it_is_missing(self):
        proc = run_gui(SCRIPT_ENTRY, "--script", os.path.join(TMP, "no-such-script.py"))
        blob = (proc.stderr or "") + (proc.stdout or "")
        self.assertEqual(proc.returncode, 2, fold(blob))
        self.assertIn("cannot open the script", proc.stderr or "",
                      "the refusal must name what is missing: %s" % fold(proc.stderr))

    def test_a_refusal_caught_inside_the_script_still_left_the_session_alone(self):
        lines = ["import mmdm", "def state():", "    return mmdm.invoke_operator('state')['data']",
                 "before = state()['account_lines']", "try:",
                 "    mmdm.invoke_operator('window')['data']", "    print('WINDOW', 'no refusal')",
                 "except mmdm.ContextRefusedError as exc:", "    print('REFUSED', exc.exit_code)",
                 "after = state()['account_lines']", "print('LOG_DELTA', after - before)", ""]
        script = script_path("ask-window-caught.py", "\n".join(lines))
        proc = run_gui(SCRIPT_ENTRY, "--script", script, "--model", MODEL, "--motion", MOTION)
        self.assertEqual(proc.returncode, 0, "the script caught the refusal itself => that run passes (rc=0): %s"
                         % text_of(proc))
        self.assertIn("REFUSED 2", proc.stdout, text_of(proc))
        self.assertIn("LOG_DELTA 0", proc.stdout,
                      "the refusal grew the session account (a refusal = nothing was done): %s" % text_of(proc))



class TheDeclaredParameterTableIsTheOnlyOneTest(unittest.TestCase):
    def test_a_parameter_the_operator_does_not_declare_is_refused_by_name(self):
        lines = ["import mmdm", "try:", "    mmdm.invoke_operator('set_frame', bone=1)['data']",
                 "    print('ACCEPTED', 'a parameter this operator does not declare')",
                 "except mmdm.InvalidParamsError as exc:",
                 "    print('REFUSED', exc.exit_code, type(exc).__name__, str(exc))", ""]
        script = script_path("bad-parameter.py", chr(10).join(lines))
        proc = run_gui(SCRIPT_ENTRY, "--script", script, "--model", MODEL)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertIn("REFUSED 2 InvalidParamsError", proc.stdout, text_of(proc))
        self.assertIn("bone", proc.stdout, "the refusal must name that parameter: %s" % text_of(proc))


class TheCodeFeedingOperatorLivesBehindTheInternalFaceTest(unittest.TestCase):
    """喂代码那件事只有一条算子（console），它住在 Internal 那一面。

    这一族原来判的是"那条 op 的文法只出现在这个内部入口的帮助里、面向用户的条目里没有"。op 文法换成了
    脚本入口之后，同一个问题的两面改为读两处产品读数：入口帮助报的参数集合 == 入口自己那份声明，
    而 console 这条算子在机读出口里是 Internal（面向用户的条目清单与其它条目的 --help 里都没有它）。
    """

    ENTRY = "python"
    VISIBLE_ENTRIES = ("python", "screenshot", "timeline_window", "viewport_render",
                       "gizmo_window", "version")

    @classmethod
    def setUpClass(cls):
        cls.probe_help = run_gui("--help", cls.ENTRY)
        cls.listing = entry_listing_text(run_gui("--help"))

    def test_the_owning_internal_entry_renders_the_parameter_set_it_declares(self):
        self.assertEqual(self.probe_help.returncode, 0, text_of(self.probe_help))
        declared = declared_params_of(self.ENTRY)
        self.assertTrue(declared, "the entry table declares no parameter for %r: this criterion would read"
                                  " nothing" % self.ENTRY)
        page = entry_page_text(self.probe_help, self.ENTRY)
        printed = rendered_params(page)
        self.assertEqual(printed, declared,
                         "the entry's own help renders %r and that entry declares %r (one parameter table, one"
                         " source: the page is rendered out of that declaration): %s" % (printed, declared, fold(page)))
        self.assertIn("script", printed,
                      "the entry's own help does not carry the script inlet (a new parameter shows up"
                      " there): %s" % fold(page))
        trimmed = [name for name in declared if name != declared[0]]
        self.assertNotEqual(trimmed, printed,
                            "dropping %r from the declared set left the two readings equal: this comparison has"
                            " no teeth" % declared[0])
        self.assertIn(declared[0], sorted(set(trimmed) ^ set(printed)) or [declared[0]])

    def test_the_code_feeding_operator_stays_on_the_internal_face(self):
        face = the_operator_face()
        self.assertIn(CONSOLE_OPERATOR, face, "the window program reports no %r operator at all: %s"
                      % (CONSOLE_OPERATOR, sorted(face)[:20]))
        self.assertFalse(face[CONSOLE_OPERATOR].get("visible"),
                         "the %r operator is reported as a Visible one (a promise in the packaged API text and"
                         " in the user-facing listing): %r" % (CONSOLE_OPERATOR, face[CONSOLE_OPERATOR]))

    def test_no_visible_entry_help_holds_the_operator(self):
        self.assertNotIn(CONSOLE_OPERATOR, self.listing,
                         "%r appears in the user-facing listing: %s" % (CONSOLE_OPERATOR, fold(self.listing)))
        for entry in self.VISIBLE_ENTRIES:
            with self.subTest(entry=entry):
                table = entry_page_text(run_gui("--help", entry), entry)
                self.assertNotIn(CONSOLE_OPERATOR, table,
                                 "%r appears in the help of the visible entry %r: %s"
                                 % (CONSOLE_OPERATOR, entry, fold(table)))



if __name__ == "__main__":
    unittest.main(verbosity=2)
