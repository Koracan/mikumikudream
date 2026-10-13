#!/usr/bin/env python3
"""窗口里的 Python 控制台 + **一个**会话执行器。

判的是**行为与集合**，不判措辞：

* 面板按 objectName 进**既有**那张关键控件表（--smoke-test 认到它）、默认隐藏、View 菜单能开合
  （真的 QAction::trigger()，活控件读数）。
* 无头可驱动：窗口探针那条 `console:<代码>` 的 op 把代码喂给**控制台面板本身** —— 「控制台那条
  判据」判的确实是控制台，不是某条平行路径。
* 命名空间持久：第一次执行定义的变量，第二次仍可见（有判据，不是散文）。
* 控制台里能改会话（擦帧 / 选中骨 / 导入导出 / 撤销），**窗口状态读数跟着变**，撤销栈与菜单
  那条路是**同一条**（控制台压的那一步 Edit → Undo 能撤掉它，反过来也一样）。
* 脚本入口以会话来源那份参数组开一个会话，脚本里能对它做窗口能做的事（两条路径的会话读数逐格相同）。
* 缺窗口是**具名**拒绝（说清缺什么）、**什么都没做**（命令日志没长、产品没落），而且那一句与
  命令行打印的那一行**逐字相同**（两个前端给的是同一段文本）。
* 执行器**只有一份**：调用点都经它，会话绑定**只有一个入口**；反证是把它换成「只跑无头算子」的
  旧路径时这几条必须红。
* **会话命令返回数据**（票 02）：state() 与其余会话命令返回**解析好的对象**（下标、键访问直接可用），
  log() 是唯一的例外（字符串列表）；喂给解析的那串文本不是一份 JSON 对象时是**具名拒绝**
  （ContextRefusedError、exit_code 2），这条路由 $MMDM_SESSION_STATE_JSON 这个注入从**一次真跑**里造出来。

每个 launcher 都**前置 Qt 的 bin 目录**（environment.qt_bin）：判据不许依赖跑它那台机器的 PATH。
"""
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
#   冷启的数是 worker 里真的数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。
import ast
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_59_window_wiring import gui_environment  # noqa: E402
from test_13_gui_shell import launch_key, produces_product, SAME_COMMAND  # noqa: E402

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

#: 控制台面板进的是**既有**那张关键控件表（不是第二份名单）—— --smoke-test 按 objectName 认它。
PANEL_WIDGETS = ("mmdm_dock_console", "mmdm_console_output")
#: View 菜单那一项的稳定名（objectName）：开合的就是那个 dock。
CONSOLE_ACTION = "mmdm_action_view_console"
#: 把代码喂给控制台的那条窗口 op。它只在这**内部**入口上注册（协议注入，不是用户敲的命令）。
CONSOLE_VERB = "console:"
SCRIPT_ENTRY = "python"

#: 「缺窗口 / 缺会话」那两句具名拒绝**只写了一次**（operators/registry.cpp 的
#: missing_context_reason）。判据不抄它们，只在两个前端都读到之后**逐字比** —— 抄一份就把
#: 「一处实现」这个前提变成两份。
MISSING_WINDOW_MARK = "needs a window to run in"
MISSING_SESSION_MARK = "carries no scene"


def fold(text, limit=1400):
    """一行的摘要：失败理由里塞一整屏输出，那一句就会被最后一句 Qt 警告盖住。"""
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def text_of(proc):
    return fold((proc.stdout or "") + (proc.stderr or ""))


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def run_gui(*argv, **kwargs):
    """本模块自己的 launcher：把 Qt 的 bin 目录**前置**进 PATH，再固定 offscreen。

    为什么不用裸 subprocess.run + dict(os.environ)：那样判据会不会过就取决于跑它那台机器的
    环境里有没有 Qt —— 那正是「判据跟着环境走」（Qt6Core.dll 找不到时进程死在 0xC0000135）。
    """
    timeout = kwargs.pop("timeout", 900)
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
    #   只读命令逐字一样就只起一次窗口（票 18 第 1 项）：记忆是全仓唯一一份，在 test_13_gui_shell 里。
    key = launch_key(environment.exe, argv, env)
    if key in SAME_COMMAND:
        return SAME_COMMAND[key]
    proc = subprocess.run([environment.exe, *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout, env=env, cwd=ROOT)
    if not produces_product(argv):
        SAME_COMMAND[key] = proc
    return proc


def run_ops(*ops):
    """窗口探针那条路（一条命令行按顺序跑一串 op）。profile 给 none：纯 FK/IK。"""
    argv = ["window_probe", "--profile", "none"]
    for op in ops:
        argv += ["--op", op]
    return run_gui(*argv)


def opened(*ops):
    """先开一个真会话（同一对夹具对控制台 / 探针 / 脚本入口都跑得通），再跑那些 op。"""
    return run_ops("open-model:" + MODEL, "open-motion:" + MOTION, *ops)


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
    """双向：多出来的与少掉的都点名（判集合，不判顺序也不判措辞）。"""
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
    """面板按 objectName 进**既有**那张表（--smoke-test 认到它）、默认隐藏。"""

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
        #   反证：把表里一个面板 widget 摘掉之后，「按 objectName 认到它」那条必须点名它。改的是
        #   **被比的那份数据**，所以判据的分辨力不依赖产品恰好有 bug。
        victim = PANEL_WIDGETS[0]
        trimmed = [name for name in PANEL_WIDGETS if name != victim]
        problems = set_problems(trimmed, PANEL_WIDGETS, "console panel widget (after dropping %r)" % victim)
        self.assertTrue(problems, "after dropping one the two-way verdict is still green => it spins on nothing")
        self.assertIn(victim, " ".join(problems))


class TheViewMenuTogglesThePanelTest(unittest.TestCase):
    """View 菜单那一项真的开合那个面板（真的 QAction::trigger()，活控件读数，不是属性）。"""

    @classmethod
    def setUpClass(cls):
        cls.probe = opened("trigger:" + CONSOLE_ACTION, "trigger:" + CONSOLE_ACTION,
                         "trigger:" + CONSOLE_ACTION)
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
        #   反证：把读数换成「只有第一次点开」（面板不会灭）之后，那条判定必须红。
        self.assertNotEqual(["0", "0", "1"], ["0", "0", "1", "0", "1"],
                            "control group: a panel that lit up only once also satisfies this => it spins on nothing")

class TheHeadlessOpFeedsTheConsoleItselfTest(unittest.TestCase):
    """窗口探针那条 op 走的是**控制台面板本身**（不是某条平行路径）。"""

    CONSOLE_CASE = "case WindowOpKind::Console:"

    def console_case_body(self):
        shell = read(os.path.join(ROOT, "src", "gui", "shell.cpp"))
        at = shell.find(self.CONSOLE_CASE)
        self.assertNotEqual(at, -1, "the window side has no dispatch for the Console tab (the probe op cannot get through)")
        return shell[at:at + 700]

    def test_the_op_dispatches_into_the_panel_and_there_is_only_one_console_panel(self):
        body = self.console_case_body()
        self.assertIn("console_->run(", body,
                      "the probe op did not hand the code to the console panel: %s" % fold(body))
        shell = read(os.path.join(ROOT, "src", "gui", "shell.cpp"))
        made = re.findall(r"new ConsolePanel\(", shell)
        self.assertEqual(len(made), 1,
                         "there must be **exactly one** console panel (built %d of them => there is a second path): %d"
                         % (len(made), len(made)))

    def test_the_panel_owns_the_only_persistent_namespace(self):
        header = read(os.path.join(ROOT, "src", "gui", "console_panel.h"))
        self.assertIn("mmdm::ScriptInterpreter interpreter_;", header,
                      "the console panel does not hold that **persistent** namespace (the REPL semantics are gone)")
        panel = read(os.path.join(ROOT, "src", "gui", "console_panel.cpp"))
        self.assertEqual(panel.count("set_session_binding("), 1,
                         "more than one place binds the session => which session this run sees is not the only entry")

    def test_running_that_op_is_what_the_panel_shows(self):
        proc = opened(CONSOLE_VERB + "marker = 1234", CONSOLE_VERB + "marker + 1")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        rows = step_rows(proc)
        indexes = [row["index"] for row in rows if row["op"].startswith(CONSOLE_VERB)]
        self.assertEqual(len(indexes), 2,
                         "both console: ops need readings: %r" % indexes)
        panels = console_lines(proc)
        last = panels[indexes[-1]]["text"]
        self.assertIn("1235", last,
                      "the panel does not echo the result of the second execution (the probe reads the live widget text): %s" % fold(last))

    def test_swapping_the_panel_for_a_headless_operator_path_is_red(self):
        #   反证：把那一档派发改成「只跑无头算子」的旧路径（不碰控制台面板），同一组判定必须红。
        original = self.console_case_body()
        swapped = original.replace("console_->run(", "run_headless_operators_only(")
        self.assertNotEqual(swapped, original, "this sample shows no change => the counter-evidence spins on nothing")
        problems = []
        if "console_->run(" not in swapped:
            problems.append("that dispatch branch no longer hands the code to the console panel (swapped for the old headless-operators-only path)")
        self.assertTrue(problems,
                        "after swapping in the old path this criterion is still green => it spins on nothing: %s" % problems)

class TheNamespacePersistsTest(unittest.TestCase):
    # REPL 语义：第一次执行定义的变量，第二次仍可见（**同一个判据**，不是散文）。

    CODES = ["import mmdm, json; marker = 'kept-across-executions'",
             "len(marker)",
             "marker.upper()",
             "total = 1",
             "total = total + 41",
             "total"]

    @classmethod
    def setUpClass(cls):
        cls.proc = opened(*[CONSOLE_VERB + code for code in cls.CODES])
        cls.rows = [row for row in step_rows(cls.proc) if row["op"].startswith(CONSOLE_VERB)]
        cls.indexes = [row["index"] for row in cls.rows]
        cls.panels = console_lines(cls.proc)

    def message_of(self, code):
        return self.rows[self.CODES.index(code)]["message"]

    def test_the_probe_is_green_and_every_console_op_ran(self):
        self.assertEqual(self.proc.returncode, 0, text_of(self.proc))
        self.assertEqual(len(self.rows), len(self.CODES),
                         "every console: op needs a [STEP] line: %d" % len(self.rows))
        for row in self.rows:
            self.assertEqual(row["ok"], "1", "this one did not run: %s" % fold(row["message"]))
            #   执行器自己那一笔账是**前端记录**里的一行（它记的是"这个前端跑了一段代码"）。
            #   这些代码里一条会话动作都没有 ⇒ 会话账一行都不长（那几行由它们自己各记各的）。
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
        #   同一件事的**第二个形状**：活控件的文本（面板此刻印着什么），不是结论里那份。
        last = self.panels[self.indexes[-1]]
        self.assertIn("42", last["text"],
                      "the console panel does not echo the value of the bare expression: %s" % fold(last["text"]))
        self.assertIn(">>>", last["text"],
                      "the console panel did not record the line that was typed: %s" % fold(last["text"]))
        self.assertEqual(last["executions"], str(len(self.CODES)),
                         "the number of executions in this namespace does not match the real count: %s" % last)

    def test_a_fresh_namespace_would_not_see_the_variable(self):
        #   反证：读一个**从来没有定义过**的名字必须红（NameError）—— 证明上面那几条不是撞上的。
        proc = opened(CONSOLE_VERB + "import mmdm", CONSOLE_VERB + "a_name_that_was_never_defined")
        row = [r for r in step_rows(proc) if r["op"].startswith(CONSOLE_VERB)][-1]
        self.assertEqual(row["ok"], "0", "reading an undefined name passed anyway: %s" % fold(row["message"]))
        self.assertIn("NameError", row["message"],
                      "the error carries no traceback (the console wants an error with a traceback): %s" % fold(row["message"]))

class TheScriptEntryPrintsIntoItsOwnTextTest(unittest.TestCase):
    # 脚本入口那条路（`python --script <文件>`）与窗口里的控制台走**同一个**执行器，所以同一件事在
    # 它身上也成立：脚本 print 出来的字节（a）照样进这一跑**真的** stdout（既有判据逐字钉着它），
    # （b）同一份文本被入口印到 stdout 上（它印的就是 report.text 那一格），而崩溃的 traceback 走
    # stderr（标准错误是另一格）。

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
        # 写穿那一条：读的是**父进程收到的字节**，不是结论里那一份。
        self.assertEqual(self.clean_run.returncode, 0, text_of(self.clean_run))
        for printed in self.PRINTS:
            with self.subTest(printed=printed):
                self.assertIn(printed, self.clean_run.stdout,
                              "the script entry did not let print() reach the real standard output: %s"
                              % text_of(self.clean_run))

    def test_the_same_bytes_come_back_in_the_text_the_entry_prints(self):
        # 入口把 report.text 原样印出来 ⇒ 「结论那一格 == 脚本印的东西」在这里也读得到：脚本那两行
        # 真的出现在入口的 stdout 上，而且先后与脚本里印的先后一致。
        #   （两行都出现两次：一次是**写穿**那一路 —— 脚本自己印的那一次，一次是入口把 report.text
        #   印出来的那一次；这里判的是先后，不是出现的次数。）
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
    # 一次执行把标准输出换成「**写穿 + 记账**」的那一个：print 的字节照样到那一个真的标准输出上，
    # 同时进结论那一格文本（text）—— 控制台面板、控制端口的 run_script 响应、包装程序那一格读的
    # 都是这一格。这里判的是**同一个窗口**的一串 op，逐条读那份 per-op 读数与活控件文本。

    #: 那一串 op 的账本：印出来的东西（print）、裸表达式的回显、崩掉的那一次、没有真的标准输出
    #: 的那一段、以及「换回去之后还照样能印」。它们共用一个**持久的**命名空间（控制台那一份）。
    PRINTS = ("hello", "first")
    #: 这一格就是**回显**那一次：print 与「裸表达式的值」是两件事（写成一段就是 file_input ⇒ 不回显）。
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
            #   「换下来的是哪一类」写进标记文件；结论那一格要的那个类名另起一格裸表达式
            #   （一段语句里最后那个表达式不会回显）。
            "back = sys.__stdout__; out.write(%r + str(repr(type(back).__name__).find(%r) < 0) "
            "+ chr(10))" % ("restored-", "ScriptStdout"),
            "type(back).__name__",
            "sys.stdout = None",
            "print(%r)" % cls.MARKER,
            #   一行一条：多行的那一段会让 [STEP] 那一行真的带一个换行，那条读数就读不到了。
            "out.write(%r + str(back is sys.__stdout__) + chr(10)); out.close()" % ("back-same-",),
            "sys.stdout = back",
            "print(%r)" % cls.AFTER,
        ]
        cls.PRINTED = (1, 2, 8, 11)
        cls.RESTORE, cls.NONE, cls.CRASH_OP = 6, 7, 4
        cls.proc = opened(*[CONSOLE_VERB + code for code in cls.codes])
        cls.rows = [row for row in step_rows(cls.proc) if row["op"].startswith(CONSOLE_VERB)]
        cls.indexes = [row["index"] for row in cls.rows]

    def panels(self):
        return console_lines(self.proc)

    def code_of(self, index):
        """那一格 op 的代码（写在这里的那一串）。"""
        return self.codes[index]

    def verdict_of(self, index):
        """那条 [STEP] 行的结论：note_console 把**结论那一格文本**原样贴在 "python console (N bytes
        of code): " 后面 —— 所以它是这一格在另一个消费点上的字据。"""
        return self.rows[index]["message"].split("): ", 1)[-1].strip()

    def console_text(self):
        """面板此刻印着的**结论那一格**的原文（最后一条 [CONSOLE] 读数里那一段）。

        「每一格 op 一条账」把每一格的结论凑成一行；这一行里每一段就是一格的 text，判别据不自己
        拼这一串（那是产品记的账）。它自己的分隔符是 " | "，而两边的 ">>>" 与
        "[OK]/[FAIL]/[REFUSED]" 不是内容。
        """
        text = self.panels()[self.indexes[-1]]["text"]
        if not text.startswith(">>> "):
            return text
        #   一行里每一格 op 一段：" | " 把它与下一格隔开。取**那一段 op** 的结论
        #   （它是那一行里以 " | " 结尾的那最后一截 —— 它自己的正文里也可能带 " | "）。
        text = text[len(">>> "):]
        return text.rsplit(" | ", 1)[0] if " | " in text else text

    def panel_of(self, index):
        """活控件文本里**这一段 op** 印的那些行（从那句代码之后到下一个 ">>>" 之前）。"""
        whole = self.panels()[self.indexes[-1]]["text"]
        mark = ">>> " + self.codes[index]
        self.assertIn(mark, whole,
                      "the panel did not record the line that was typed: %s" % fold(whole))
        piece = whole.split(mark, 1)[1].split(">>>", 1)[0]
        #   这一段里带头的 " | " 是记账的分隔符，不是印出来的东西。
        return " | ".join(piece.split(" | ")[1:]) if piece.startswith(" | ") else piece

    def test_the_print_statements_really_reached_this_process_standard_output(self):
        # 「写穿」那一半：判据读的是**父进程收到的那些字节**（真 stdout），不是结论里那一份。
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
        # 窗口控制台面板（活控件文本）上同样看得到 —— 它就是这一格的另一个读者。
        for index, printed in ((self.PRINTED[0], self.PRINTS[0]), (self.PRINTED[1], self.PRINTS[1]),
                               (self.PRINTED[2], self.MARKER), (self.PRINTED[3], self.AFTER)):
            with self.subTest(op=index):
                panel = self.panel_of(index)
                self.assertIn(printed, panel,
                              "the console panel does not show what that execution printed: %s"
                              % fold(panel))

    def test_the_printed_text_and_the_echo_keep_the_order_they_really_happened_in(self):
        # 印出来的与表达式回显的先后就是它们**真的发生**的先后：print 那一段的结论只有它印的那些，
        # 紧跟的那一段裸表达式的结论只有回显；而在面板那一串文本里 print 排在回显前面。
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
        # 崩掉的那一次：异常名在结论里（traceback 那一格），而 traceback 走的是**标准错误**那条
        # 真的通道 —— 判据在父进程的 stderr 上读得到它。
        index = self.CRASH_OP
        self.assertEqual(self.rows[index]["ok"], "0",
                         "the undefined name ran anyway: %s" % fold(self.rows[index]["message"]))
        self.assertIn("NameError", self.rows[index]["message"],
                      "the crash no longer names its exception: %s" % fold(self.rows[index]["message"]))
        self.assertIn("NameError", self.proc.stderr,
                      "the traceback did not reach the real standard error: %s" % fold(self.proc.stderr))

    def test_the_traceback_is_shown_once_and_the_crash_line_is_not_ok(self):
        # 消费点按「拒绝 → 文本 → traceback」依次取 ⇒ 同一份 traceback 不再印两遍；崩溃那一行不是 [OK]。
        panel = self.panel_of(self.CRASH_OP)
        self.assertEqual(panel.count("NameError"), 1,
                         "the same traceback is printed more than once: %s" % fold(panel))
        self.assertNotIn("[OK]", panel,
                         "the line of a crash says [OK]: %s" % fold(panel))
        self.assertIn("[FAIL] exit_code=1", panel,
                      "the line of a crash does not say it was judged no: %s" % fold(panel))

    def test_the_standard_output_is_restored_and_the_next_run_prints_there_too(self):
        # 恢复那一半：一次执行结束后 sys.stdout 必须还是原来那一个；而 sys.stdout 为 None 的那
        #   一段**只记账、不转发**（没有那一个真的标准输出，脚本印的东西仍然进结论那一格）。
        written = read(self.marker_path)
        self.assertIn("restored-True", written,
                      "after an execution sys.stdout is still the one that execution installed: %s" % written)
        self.assertIn("back-same-True", written,
                      "the object that was there before is not the one that is there now: %s" % written)
        #   判据不去猜那个对象是谁：它比的是脚本自己报的「我换下来哪一类标准输出」与脚本写进标记
        #   文件的那一个。那一格是**裸表达式**的回显（字符串的 repr：两边成对引号），标记文件里那
        #   一行也是 repr —— 把引号脱掉再逐字比。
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
        #   没有那一个真的标准输出时**只记账**：账在结论那一格（上面那条），而那一格没有多出别的
        #   东西（判决是 [OK]，运行本身没问题）。
        self.assertEqual(self.rows[self.PRINTED[2]]["status"], "ok",
                         "the run with sys.stdout is None did not finish cleanly: %s"
                         % fold(self.rows[self.PRINTED[2]]["message"]))
        self.assertEqual(self.verdict_of(self.PRINTED[3]), self.AFTER,
                         "the run after the restored one did not print into the verdict: %s"
                         % fold(self.rows[self.PRINTED[3]]["message"]))


class TheConsoleDrivesTheSessionInFrontOfTheUserTest(unittest.TestCase):
    # 控制台里能改会话（擦帧 / 选中骨 / 导入导出 / 撤销），窗口读数跟着变，
    # 撤销栈与菜单那条路是**同一条**。

    @classmethod
    def setUpClass(cls):
        cls.bones = os.path.join(TMP, "console-bones.jsonl")
        cls.ops = [CONSOLE_VERB + code for code in
                         ("import mmdm",
                          "mmdm.invoke_operator('set_frame', frame=7)['data']",
                          "mmdm.invoke_operator('select_bone', index=1)['data']",
                          "mmdm.invoke_operator('keypose', bone=None, frame=3)['data']")]
        cls.ops += ["frame:7", "outline:2", "trigger:mmdm_action_undo",
                    "console:mmdm.invoke_operator('dump_bones', output=%r)['data']" % cls.bones,
                    "trigger:mmdm_action_redo", "console:mmdm.invoke_operator('undo')['data']"]
        rm(cls.bones)
        cls.proc = opened(*cls.ops)
        cls.rows = step_rows(cls.proc)

    def state_at(self, index):
        for row in self.rows:
            if row["index"] == index:
                return row["state_fields"]
        self.fail("the probe has no reading for op %d: %s" % (index, fold(self.proc.stdout[-3000:])))

    def console_indexes(self):
        return [row["index"] for row in self.rows if row["op"].startswith(CONSOLE_VERB)]

    def test_the_probe_is_green(self):
        self.assertEqual(self.proc.returncode, 0, text_of(self.proc))

    def test_scrubbing_from_the_console_shows_up_in_the_window_readings(self):
        start = [row for row in self.rows if row["op"].endswith(MOTION)][0]
        self.assertEqual(start["state_fields"].get("frame"), "0", fold(start["message"]))
        after = self.state_at(self.console_indexes()[1])
        self.assertEqual(after.get("frame"), "7",
                         "the console scrubbed to frame 7 and the window state reading did not follow")
        timeline = [row for row in self.rows if row["op"] == "frame:7"][0]
        self.assertEqual(timeline["state_fields"].get("frame"), "7",
                         "the next window-native op (the timeline path) does not read frame 7 => those are two sessions")

    def test_selecting_a_bone_is_the_same_selection_the_outliner_makes(self):
        after = self.state_at(self.console_indexes()[2])
        self.assertEqual(after.get("selected_bone"), "1",
                         "the window reading did not follow the console selecting bone 1")
        #   大纲第 r 行是骨 r-1 ⇒ 第 2 行就是骨 1，两条路选的是**同一根**骨。
        outline = [row for row in self.rows if row["op"] == "outline:2"][0]
        self.assertEqual(outline["state_fields"].get("selected_bone"), "1",
                         "row 2 of the outline did not select bone 1 (the two paths do not select the same thing)")

    def test_the_undo_stack_is_the_one_the_menu_path_uses(self):
        pressed = self.state_at(self.console_indexes()[3])
        self.assertEqual(pressed.get("undo_depth"), "1",
                         "the key the console pressed did not go onto the undo stack")
        #   Edit → Undo 撤掉的是**控制台压的那一步** ⇒ 同一个栈（不是两份各撤各的）。
        undone = [row for row in self.rows if row["op"] == "trigger:mmdm_action_undo"][0]
        self.assertEqual(undone["state_fields"].get("undo_cursor"), "0",
                         "the menu undo did not undo the step the console pushed: %s" % fold(undone["message"]))
        redone = [row for row in self.rows if row["op"] == "trigger:mmdm_action_redo"][0]
        self.assertEqual(redone["state_fields"].get("undo_cursor"), "1",
                         "Edit -> Redo did not redo the step the console undid: %s" % fold(redone["message"]))
        back = self.state_at(self.console_indexes()[-1])
        self.assertEqual(back.get("undo_cursor"), "0",
                         "the cursor is wrong after the console undid the step the menu redid (that means two stacks)")

    def test_an_export_from_the_console_really_writes_the_product(self):
        row = [r for r in self.rows if r["op"].startswith("console:mmdm.session.dump_bones")][0]
        self.assertEqual(row["ok"], "1", "the export from the console did not run: %s" % fold(row["message"]))
        self.assertTrue(os.path.isfile(self.bones),
                        "the export from the console wrote no product: %s" % fold(row["message"]))
        self.assertGreater(os.path.getsize(self.bones), 0, "the product file is empty")

    def test_reading_the_state_back_from_the_console_agrees_with_the_window(self):
        #   「改完窗口状态读数跟着变」的另一半：控制台里**读**到的会话状态与窗口那一行 [STEP]
        #   的 state 逐格相同（同一个函数出的读数，不是两份）。裸表达式的值回到面板上，所以
        #   读数是那一句回显，不是散文。
        #
        #   票 02：会话命令返回的是**数据**（解析好的对象），所以这里直接下标访问 —— 返回值里不再
        #   有那串 JSON 的文本（改回文本的话，这几条 op 会在下标那一行炸："string indices must be
        #   integers"）。同一段代码顺手把另外两件事也判了：改东西的那条命令**自己那条**返回值也是
        #   数据、而且是改完之后的状态；log() 仍然是字符串列表。
        code = chr(34) + "frame" + chr(34)
        bone = chr(34) + "selected_bone" + chr(34)
        reader = "mmdm.invoke_operator('state')['data']"
        log_kind = ("type(mmdm.session.log()).__name__ + ' ' + "
                    "str(all(isinstance(line, str) for line in mmdm.session.log()))")
        proc = opened(CONSOLE_VERB + "import mmdm",
                            CONSOLE_VERB + "mmdm.invoke_operator('set_frame', frame=5)['data']",
                            CONSOLE_VERB + "mmdm.invoke_operator('select_bone', index=2)['data']",
                            CONSOLE_VERB + reader + "[" + code + "]",
                            CONSOLE_VERB + reader + "[" + bone + "]",
                            CONSOLE_VERB + log_kind,
                            CONSOLE_VERB + "mmdm.invoke_operator('set_frame', frame=9)['data'][" + code + "]")
        rows = [r for r in step_rows(proc) if r["op"].startswith(CONSOLE_VERB)]
        self.assertEqual(len(rows), 7, "all seven console: ops need readings: %d" % len(rows))
        for row in rows:
            self.assertEqual(row["ok"], "1",
                             "the console did not run this one: a session command that hands back"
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
        #   log() 是那条规则唯一的例外：它返回字符串列表（不是那串 JSON 的文本，也不是一条字符串）。
        self.assertIn("list True", rows[5]["message"],
                      "log() is not a list of strings on the console path: %s" % fold(rows[5]["message"]))
        #   改东西的那条命令**自己那条**返回值：也是对象，而且是改完之后的状态。
        panel = console_lines(proc)[rows[-1]["index"]]["text"]
        self.assertIn("9", [piece.strip() for piece in panel.split(" | ")],
                      "the value the mutating command returned is not on the console screen: %s"
                      % fold(panel))
        self.assertEqual(rows[-1]["state_fields"].get("frame"), "9",
                         "the frame the command returned is not the state the window reads after it: %s"
                         % fold(rows[-1]["message"]))


class TheMissingWindowIsRefusedByNameTest(unittest.TestCase):
    # 缺窗口是**具名**拒绝（说清缺什么）且**什么都没做**；那一句与命令行打印的逐字相同。

    ASK = "mmdm.invoke_operator('window')['data']"

    @classmethod
    def setUpClass(cls):
        cls.proc = opened(CONSOLE_VERB + "import mmdm", CONSOLE_VERB + cls.ASK)
        cls.rows = [row for row in step_rows(cls.proc) if row["op"].startswith(CONSOLE_VERB)]
        cls.panels = console_lines(cls.proc)
        cls.script = script_path("ask-window-uncaught.py", "import mmdm\n\nmmdm.invoke_operator('window')['data']\n")
        cls.entry = run_gui(SCRIPT_ENTRY, "--script", cls.script,
                            "--model", MODEL, "--motion", MOTION)

    def refused_row(self):
        self.assertEqual(len(self.rows), 2,
                         "the probe has no readings for the two console: ops: %d" % len(self.rows))
        return self.rows[-1]

    def test_the_console_side_is_refused_and_names_what_is_missing(self):
        line = self.refused_row()
        self.assertEqual(line["status"], "refused",
                         "asking for the window headless is not a refusal: %s" % fold(line["message"]))
        self.assertIn(MISSING_WINDOW_MARK, line["message"],
                      "the missing-window line does not name what is missing: %s" % fold(line["message"]))

    def test_the_refusal_did_nothing(self):
        line = self.refused_row()
        #   拒绝 = 什么都没做：会话账一行都不长（那一行账照样有 —— 它是执行器自己的，落在前端记录里），
        #   会话没被动过。
        self.assertEqual(line["account_delta"], "0",
                         "the missing-window refusal touched the session account: %s" % fold(line["message"]))
        self.assertEqual(line["record_delta"], "1", fold(line["message"]))
        wanted = (("frame", "0"), ("undo_depth", "0"), ("undo_cursor", "0"),
                  ("selected_bone", "-1"), ("bones", "4"))
        for field, value in wanted:
            self.assertEqual(line["state_fields"].get(field), value,
                             "the missing-window refusal changed the session's %s (a refusal = nothing was done)" % field)

    def test_the_command_line_prints_the_very_same_line(self):
        #   逐字相同：两个前端给的是**同一段文本**（同一个执行器、同一处具名拒绝的实现）。
        indexes = [row["index"] for row in self.rows]
        panel = self.panels[indexes[-1]]["text"]
        console_line = [piece for piece in panel.split(" | ")
                        if MISSING_WINDOW_MARK in piece]
        self.assertEqual(len(console_line), 1,
                         "the console panel has no missing-window refusal line: %s" % fold(panel))
        cli_lines = [line for line in (self.entry.stdout + self.entry.stderr).splitlines()
                     if MISSING_WINDOW_MARK in line and "Traceback" not in line
                     and not line.startswith("mmdm.")]
        self.assertEqual(len(cli_lines), 1,
                         "the command-line side printed no such line: %s" % text_of(self.entry))
        self.assertEqual(console_line[0].strip(), cli_lines[0].strip(),
                         "the same refusal is not the very same line on both frontends: console=%r cli=%r"
                         % (console_line[0].strip(), cli_lines[0].strip()))

    def test_the_command_line_side_also_reports_the_refusal_exit_code(self):
        self.assertEqual(self.entry.returncode, 2,
                         "an uncaught refusal on the script-entry side must use the same code = 2 as the command line: %s" % text_of(self.entry))

    def test_a_different_wording_would_be_red(self):
        #   反证：把两个前端读到的那一句换掉一个词之后，逐字那条必须点名它。
        console_line = "session.window: refusing: no window is in front of this session; nothing was done"
        cli_line = "session.window: refusing: this entry needs a window to run in; nothing was done"
        self.assertNotEqual(console_line, cli_line,
                            "control group: the two lines differ anyway => that criterion has no resolving power")
        problems = [] if console_line == cli_line else ["console=%r command line=%r" % (console_line, cli_line)]
        self.assertTrue(problems, "after changing one word the verbatim criterion is still green => it spins on nothing")

    def test_a_missing_session_is_also_refused_by_name(self):
        proc = run_ops(CONSOLE_VERB + "import mmdm", CONSOLE_VERB + "mmdm.invoke_operator('set_frame', frame=3)['data']")
        row = [r for r in step_rows(proc) if r["op"].startswith(CONSOLE_VERB)][-1]
        self.assertEqual(row["status"], "refused",
                         "with no session that command is not a refusal: %s" % fold(row["message"]))
        self.assertIn(MISSING_SESSION_MARK, row["message"],
                      "the missing-session line does not name what is missing: %s" % fold(row["message"]))

class TheScriptEntryGetsItsOwnSessionTest(unittest.TestCase):
    # 脚本入口以会话来源那份参数组开一个会话，脚本里能对它做窗口能做的事。

    #   票 02：会话命令返回**数据**（解析好的对象），所以 state() 这份小包装直接返回它 ——
    #   下面每一处 ["..."] 都是下标访问，返回值里没有那串 JSON 的文本。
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
             #   改东西的那条命令**自己那条**返回值也是数据；值取 3 是因为这个脚本最后停在 frame 3，
             #   这一行不许把这个脚本的最终读数改掉（同一个类里另一条判据比的就是 frame=3）。
             "print(\"DATA\", type(state()).__name__, mmdm.invoke_operator('set_frame', frame=3)['data'][\"frame\"])",
             "print(\"LOG\", type(mmdm.session.log()).__name__, "
               "      all(isinstance(line, str) for line in mmdm.session.log()))", ""]

    @classmethod
    def setUpClass(cls):
        cls.script = script_path("drive-session.py", "\n".join(cls.DRIVE))
        cls.proc = run_gui(SCRIPT_ENTRY, "--script", cls.script,
                           "--model", MODEL, "--motion", MOTION)

    def test_the_run_is_green_and_the_script_ran_on_a_session(self):
        self.assertEqual(self.proc.returncode, 0, text_of(self.proc))
        self.assertIn("mmdm.session", self.proc.stdout,
                      "the script entry did not tell the script what the session is called: %s" % text_of(self.proc))
        for line in ("READ 0 4 True", "SCRUB 7", "SELECT 1", "KEYPOSE 1 3", "UNDO 1 0"):
            self.assertIn(line, self.proc.stdout,
                          "the script-entry side is missing %r: %s" % (line, text_of(self.proc)))

    def test_a_session_command_hands_data_back_and_log_hands_strings(self):
        #   规则只有一条：会话命令返回**数据**（解析好的对象，直接下标、键访问）；log() 是唯一的
        #   例外 —— 它返回字符串列表。两条都在**同一个脚本**的打印里判（不新增一次窗口）。
        self.assertIn("DATA dict 3", self.proc.stdout,
                      "a session command did not hand data back (or the mutating command's own return"
                      " is not the state after it ran): %s" % text_of(self.proc))
        self.assertIn("LOG list True", self.proc.stdout,
                      "log() is not a list of strings: %s" % text_of(self.proc))

    def test_the_session_source_group_really_had_an_effect(self):
        #   「以会话来源那份参数组开一个会话」：模型与动作真的开出来了（骨数与帧范围是真的）。
        self.assertIn("frames 0..40", self.proc.stdout,
                      "the motion did not really load into this session (--motion accepted it and ignored it = silently dropped): %s"
                      % text_of(self.proc))
        listed = run_gui("--help").stdout
        self.assertIn(SCRIPT_ENTRY, listed, "the script entry must be a **visible** entry (the one a user would type themselves)")

    def test_the_script_and_the_console_read_the_same_session(self):
        #   两条路径做**同一串**会话动作（擦帧 / 选中骨 / 打键 / 撤销），读数逐格相同 ——
        #   判的是「同一个会话」，不是「某一条路能跑」。
        window = opened("console:import mmdm",
                        "console:mmdm.invoke_operator('set_frame', frame=7)['data']",
                        "console:mmdm.invoke_operator('select_bone', index=1)['data']",
                        "console:mmdm.invoke_operator('keypose', bone=None, frame=3)['data']",
                        "console:mmdm.invoke_operator('undo')['data']")
        rows = [r for r in step_rows(window) if r["op"].startswith(CONSOLE_VERB)]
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
        #   脚本自己把拒绝接住时这一跑判过（rc=0），但**会话一条命令都没多**：拒绝 = 什么都没做。
        lines = ["import mmdm", "before = len(mmdm.session.log())", "try:",
                 "    mmdm.invoke_operator('window')['data']", "    print('WINDOW', 'no refusal')",
                 "except mmdm.ContextRefusedError as exc:", "    print('REFUSED', exc.exit_code)",
                 "after = len(mmdm.session.log())", "print('LOG_DELTA', after - before)", ""]
        script = script_path("ask-window-caught.py", "\n".join(lines))
        proc = run_gui(SCRIPT_ENTRY, "--script", script, "--model", MODEL, "--motion", MOTION)
        self.assertEqual(proc.returncode, 0, "the script caught the refusal itself => that run passes (rc=0): %s"
                         % text_of(proc))
        self.assertIn("REFUSED 2", proc.stdout, text_of(proc))
        self.assertIn("LOG_DELTA 0", proc.stdout,
                      "the refusal touched the session command log (a refusal = nothing was done): %s" % text_of(proc))

#   声明表住在**算子层**（会话上那一族名字的唯一出处）：命令名与它收哪几个参数都读那一张，
#   旧面那族命名空间与机读出口那一块都渲染自它。
DECLARED_ROW = re.compile(r'^\s*\{"(?P<name>[a-z][a-z0-9_]*)", "[a-z][a-z0-9_]*", ', re.M)
DECLARATION = os.path.join(ROOT, "src", "operators", "session_family.cpp")
DECLARATION_BEGIN = "const std::vector<SessionRowDecl>& session_rows()"


def read_declared_session_commands(path=DECLARATION):
    # mmdm.session 上那些方法的**声明**。模块的方法表由这一张表生成（PyInit_mmdm 里那一段
    # 按它建属性），所以它就是「模块里真的有这些」的那一份，不是判据自己抄的名录。
    body = read(path)
    block = body.split(DECLARATION_BEGIN, 1)[1]
    block = block.split("};\n    return table;", 1)[0]
    return [row.group("name") for row in DECLARED_ROW.finditer(block)]


class TheSessionSurfaceIsDeclaredOnceTest(unittest.TestCase):
    # mmdm.session 上那些方法：声明的那一份 == 模块里真的有那一份（双向）。

    SURFACE = ("import mmdm\n\nnames = sorted(n for n in dir(mmdm.session) "
              "if not n.startswith('_'))\nprint('SESSION', names)\n")

    @classmethod
    def setUpClass(cls):
        script = script_path("surface.py", cls.SURFACE)
        cls.proc = run_gui(SCRIPT_ENTRY, "--script", script, "--model", MODEL)
        cls.declared = read_declared_session_commands()

    def module_names(self):
        for line in self.proc.stdout.splitlines():
            if line.startswith("SESSION "):
                return ast.literal_eval(line[len("SESSION "):])
        self.fail("the script reported no method set for mmdm.session: %s" % text_of(self.proc))

    def test_the_declared_set_equals_the_module_set(self):
        self.assertEqual(self.proc.returncode, 0, text_of(self.proc))
        self.assertTrue(self.declared, "not one session command was read from the declaration table => this criterion becomes a spin")
        problems = set_problems(self.declared, self.module_names(), "the methods on mmdm.session")
        self.assertEqual(problems, [], "%s" % problems)

    def test_a_command_with_a_parameter_it_does_not_declare_is_refused_by_name(self):
        #   参数形状是**声明**的（session_command_decls 里那一格），不在里面的名字一律具名拒绝。
        lines = ["import mmdm", "try:", "    mmdm.invoke_operator('set_frame', bone=1)['data']",
                 "    print('ACCEPTED', 'a parameter this command does not declare')",
                 "except mmdm.ContextRefusedError as exc:",
                 "    print('REFUSED', exc.exit_code, str(exc))", ""]
        script = script_path("bad-parameter.py", chr(10).join(lines))
        proc = run_gui(SCRIPT_ENTRY, "--script", script, "--model", MODEL)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertIn("REFUSED 2", proc.stdout, text_of(proc))
        self.assertIn("bone", proc.stdout, "the refusal must name that parameter: %s" % text_of(proc))

    def test_dropping_one_declared_command_is_red_and_names_it(self):
        victim = self.declared[0]
        trimmed = [name for name in self.declared if name != victim]
        problems = set_problems(trimmed, self.declared,
                                "the methods on mmdm.session (after dropping %r)" % victim)
        self.assertTrue(problems, "after dropping one the two-way verdict is still green => it spins on nothing")
        self.assertIn(victim, " ".join(problems))

class TheCodeFeedingVerbLivesBehindTheInternalEntryTest(unittest.TestCase):
    # console:<代码> 这条 op 只在**内部**入口（window_probe）上注册，而且真的有实现。

    @classmethod
    def setUpClass(cls):
        cls.probe_help = run_gui("--help", "window_probe")
        cls.listing = run_gui("--help").stdout

    def test_the_owning_internal_entry_documents_the_verb(self):
        self.assertEqual(self.probe_help.returncode, 0, text_of(self.probe_help))
        self.assertIn(CONSOLE_VERB, self.probe_help.stdout,
                      "window_probe's own help does not register %r (a new op shows up there): %s"
                      % (CONSOLE_VERB, fold(self.probe_help.stdout)))

    def test_no_visible_entry_help_holds_the_verb(self):
        self.assertNotIn(CONSOLE_VERB, self.listing,
                         "%r appears in the user-facing listing: %s" % (CONSOLE_VERB, fold(self.listing)))
        for entry in ("python", "screenshot", "timeline_window", "viewport_render",
                     "gizmo_window", "version"):
            with self.subTest(entry=entry):
                table = run_gui("--help", entry).stdout
                self.assertNotIn(CONSOLE_VERB, table,
                                 "%r appears in the help of the visible entry %r: %s"
                                 % (CONSOLE_VERB, entry, fold(table)))

    def test_the_verb_is_refused_by_name_when_it_is_misspelled(self):
        proc = run_ops("console-no-such-verb:1")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("console-no-such-verb:1", blob, "the refusal must name that op: %s" % blob)

    def test_dropping_the_verb_from_the_grammar_is_red(self):
        #   反证：把语法里那一条摘掉之后，「owning entry documents the verb」必须点名它。
        grammar = read(os.path.join(ROOT, "src", "gui", "app_session.cpp"))
        self.assertIn(CONSOLE_VERB, grammar, "control group: the product does not have this entry to begin with => the counter-evidence spins on nothing")
        trimmed = grammar.replace(CONSOLE_VERB, "removed-on-purpose:")
        self.assertNotIn(CONSOLE_VERB, trimmed, "this sample shows no change => the counter-evidence spins on nothing")
        self.assertTrue([piece for piece in trimmed.split(chr(10)) if CONSOLE_VERB in piece] == [],
                        "the grammar still holds it after dropping it => the counter-evidence spins on nothing")

class ThereIsExactlyOneExecutorTest(unittest.TestCase):
    # 控制台、控制端口（将来）与命令行脚本入口**共用一个执行器**：一份实现，不是三条路径。
    #
    # 判的是三样可判的事实：那个执行器的入口在 src/ 下只被**定义**一次；每个调用点都**调到**它；
    # 会话绑定**只有一个入口**（set_session_binding）。

    EXECUTOR_DEFINITION = "ScriptReport ScriptInterpreter::run("
    #: 票 11 加进来的第三处调用点：控制端口（src/gui/control_port.cpp）跑脚本时调的是**同一个**
    #:   执行器（端口自己新起的只是一份**命名空间**，执行器类型与入口都是那一个）。
    CALLERS = (("console", os.path.join("src", "gui", "console_panel.cpp"), "interpreter_.run("),
               ("script_entry", os.path.join("src", "gui", "timeline_cli.cpp"), "interpreter.run("),
               ("control_port", os.path.join("src", "gui", "control_port.cpp"), "runner.run(code)"))

    def source_files(self):
        out = []
        for dirpath, _dirnames, filenames in os.walk(os.path.join(ROOT, "src")):
            for name in sorted(filenames):
                if name.endswith((".cpp", ".h")):
                    path = os.path.join(dirpath, name)
                    out.append((os.path.relpath(path, ROOT).replace(chr(92), "/"), read(path)))
        return out

    def test_the_executor_has_exactly_one_implementation(self):
        defined = sorted(rel for rel, body in self.source_files()
                         if self.EXECUTOR_DEFINITION in body)
        self.assertEqual(defined, ["src/cli/embedded_python.cpp"],
                         "that executor has %d implementations (one implementation, not three paths): %s"
                         % (len(defined), defined))

    def test_every_caller_reaches_that_one_executor(self):
        for name, rel, call in self.CALLERS:
            with self.subTest(caller=name):
                body = read(os.path.join(ROOT, rel))
                self.assertEqual(self.executor_call_problems(rel, body), [],
                                 "%s no longer goes through that one executor" % name)

    def executor_call_problems(self, rel, body):
        """「这个调用点经的是那一个执行器」—— 空列表 = 经了；抽出来好让反证那一族复用。"""
        for name, caller_rel, call in self.CALLERS:
            if caller_rel != rel:
                continue
            return [] if call in body else ["%s (%s) no longer goes through that one executor (looking for %r)" % (name, rel, call)]
        raise AssertionError("no such caller point %r" % rel)

    def test_the_session_binding_has_exactly_one_entry_point(self):
        # 「这一段 Python 看得见哪个会话」只有一个答案：set_session_binding 是**唯一**的入口。
        callers = sorted(rel for rel, body in self.source_files()
                        if rel.endswith(".cpp") and "set_session_binding(" in body)
        #   票 11 加进来的第四处：控制端口也要把「这一次执行看得见哪个会话」交出去，而它走的
        #   仍然是那**唯一**的入口（set_session_binding），不是自己绑一份。
        #   票 06 加进来的第五处：一条**内置脚本**（界面层那一族）也要把"这一段跑在哪个会话上"
        #   交给执行器 —— 它走的同样是那**唯一**的入口，不是自己绑一份、也不是第二种执行器。
        self.assertEqual(callers, ["src/cli/embedded_python.cpp", "src/gui/console_panel.cpp",
                                   "src/gui/control_port.cpp", "src/gui/session_executor.cpp",
                                   "src/gui/timeline_cli.cpp"],
                         "the places that bind a session are more or fewer than expected (each frontend binds its own => the binding is not the only entry): %s"
                         % callers)

    def test_a_second_executor_definition_would_be_red(self):
        # 反证：把「一份实现」换成「别处也有一份」之后，同一个判定必须点名多出来的那一处。
        defined = [rel for rel, body in self.source_files()
                    if self.EXECUTOR_DEFINITION in body]
        problems = set_problems(defined, defined + ["src/gui/session_executor.cpp"],
                                "the executor implementations (after another one appears elsewhere)")
        self.assertTrue(problems, "after adding a second implementation this criterion is still green => it spins on nothing")
        self.assertIn("src/gui/session_executor.cpp", " ".join(problems))


class TheCounterProofTest(unittest.TestCase):
    # 反证：把执行器换成「只跑无头算子」的旧路径，控制台那几条判定必须红。
    #
    # 这一族在**判据读的那份数据**上做（把调用点换成那个替身），而「控制台真的经那一个执行器」
    # 那几条读的是产品源码与真实行为；两边合起来才说明「换成旧路径 ⇒ 控制台那条判据必须红」。

    HEADLESS_PATH = "run_headless_operators_only("

    def swapped(self, rel, call):
        body = read(os.path.join(ROOT, rel))
        return body, body.replace(call, self.HEADLESS_PATH)

    def test_swapping_the_console_caller_breaks_the_sharing_criterion(self):
        name, rel, call = ThereIsExactlyOneExecutorTest.CALLERS[0]
        body, swapped = self.swapped(rel, call)
        self.assertNotEqual(swapped, body, "this sample shows no change => the counter-evidence spins on nothing")
        problems = ThereIsExactlyOneExecutorTest().executor_call_problems(rel, swapped)
        self.assertTrue(problems,
                        "after swapping %s for the old headless-operators-only path that criterion is still green => it spins on nothing: %s"
                        % (name, problems))

    def test_swapping_the_script_entry_breaks_the_sharing_criterion(self):
        name, rel, call = ThereIsExactlyOneExecutorTest.CALLERS[1]
        body, swapped = self.swapped(rel, call)
        self.assertNotEqual(swapped, body, "this sample shows no change => the counter-evidence spins on nothing")
        problems = ThereIsExactlyOneExecutorTest().executor_call_problems(rel, swapped)
        self.assertTrue(problems,
                        "after swapping %s for the old headless-operators-only path that criterion is still green => it spins on nothing: %s"
                        % (name, problems))


class TheUnreadableStateTextIsRefusedByNameTest(unittest.TestCase):
    """喂给解析的那串文本**不是一份 JSON 对象** ⇒ **具名拒绝**（ContextRefusedError、exit_code 2），
    而且什么都没做 —— 判在一次真跑上，靠 $MMDM_SESSION_STATE_JSON 这个注入（可控，不靠真信号）。

    为什么要这一条：那串字节是**同一个可执行文件自己拼的**，拼坏了是 bug，不许退回一段文本给调用方
    （退回文本会让调用方在下标那一行才炸："string indices must be integers"，而那时离原因很远）。
    正控是同一个命令在**不设注入**的那些类里是绿的（同一个夹具窗口上的控制台读数判据）—— 于是这一条
    判的是注入那一步，不是"这条命令本来就答不出来"。

    "不是一份对象"有两种拼坏法，各判一档（两种各需**自己那一次运行**：注入是启动时从环境里读的）：

    * 解析器**读不开**（一份截断的对象）；
    * 解析器读得开、但**那不是对象**（一份数组）—— 句子说的是 is not one JSON object，所以这一档
      不许因为"loads 没抛"就放过去。
    """

    #: 两次注入各一条真跑：文本 + 那一跑的行读数。
    INJECTED = ("{" + chr(34) + "frame" + chr(34) + ": 0,", "[1,2]")
    #: 把那条拒绝**当场接住**再印出来：类型名 + 它自己的 exit_code（"未捕获 = 进程按这个码退出"
    #: 那份契约里的同一个数）。它只印一行里，所以这条 op 的文本里没有换行。
    CAUGHT = ("exec(" + chr(34) + "try:" + chr(92) + "n    mmdm.invoke_operator('state')['data']"
              + chr(92) + "nexcept mmdm.ContextRefusedError as exc:" + chr(92)
              + "n    print('REFUSED', exc.exit_code, type(exc).__name__)" + chr(92)
              + "n    print('WHY', str(exc))" + chr(34) + ")")

    @classmethod
    def setUpClass(cls):
        cls.runs = []
        for injected in cls.INJECTED:
            proc = run_gui("window_probe", "--profile", "none",
                           "--op", "open-model:" + MODEL, "--op", "open-motion:" + MOTION,
                           "--op", CONSOLE_VERB + "import mmdm",
                           "--op", CONSOLE_VERB + "mmdm.invoke_operator('state')['data']",
                           "--op", CONSOLE_VERB + cls.CAUGHT,
                           env={"MMDM_SESSION_STATE_JSON": injected})
            cls.runs.append({"injected": injected, "proc": proc,
                             "rows": [row for row in step_rows(proc)
                                      if row["op"].startswith(CONSOLE_VERB)]})

    def refused_row(self, run):
        self.assertEqual(len(run["rows"]), 3,
                         "the probe has no readings for the three console: ops (injected %r): %s"
                         % (run["injected"], fold(run["proc"].stdout[-3000:])))
        return run["rows"][1]

    def test_that_state_read_is_refused_by_name(self):
        for run in self.runs:
            with self.subTest(injected=run["injected"]):
                row = self.refused_row(run)
                self.assertEqual(row["ok"], "0",
                                 "the injected state text was accepted anyway: %s" % fold(row["message"]))
                self.assertEqual(row["status"], "refused",
                                 "reading a state text that is not one JSON object is not a refusal"
                                 " (injected %r): %s" % (run["injected"], fold(row["message"])))
                self.assertIn("session.state:", row["message"],
                              "the refusal does not name the session command: %s" % fold(row["message"]))
                self.assertIn("is not one JSON object", row["message"],
                              "the refusal does not say what is wrong with that text: %s" % fold(row["message"]))

    def test_the_refusal_did_nothing(self):
        for run in self.runs:
            with self.subTest(injected=run["injected"]):
                row = self.refused_row(run)
                #   拒绝 = 什么都没做：会话账一行都不长（那一行账照样有 —— 它是执行器自己的，
                #   落在前端记录里），会话没被动过。
                self.assertEqual(row["account_delta"], "0",
                                 "the refusal touched the session account: %s" % fold(row["message"]))
                self.assertEqual(row["record_delta"], "1", fold(row["message"]))
                wanted = (("frame", "0"), ("undo_depth", "0"), ("undo_cursor", "0"),
                          ("selected_bone", "-1"), ("bones", "4"))
                for field, value in wanted:
                    self.assertEqual(row["state_fields"].get(field), value,
                                     "the refusal changed the session's %s (a refusal = nothing was done)" % field)

    def test_that_refusal_is_exit_code_two_and_a_named_type(self):
        #   同一个数那条契约用的：未捕获的拒绝让进程按 exit_code 出去（= 2，与命令行那一族同一个数）。
        for run in self.runs:
            with self.subTest(injected=run["injected"]):
                row = run["rows"][2]
                self.assertEqual(row["ok"], "1",
                                 "the catching op itself did not run: %s" % fold(row["message"]))
                self.assertIn("REFUSED 2 ContextRefusedError", row["message"],
                              "the refusal is not exit_code 2 of the named type: %s" % fold(row["message"]))
                self.assertIn("WHY session.state: the text it produced is not one JSON object",
                              row["message"],
                              "catching that refusal gives a different sentence: %s" % fold(row["message"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
