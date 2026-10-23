#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程（每一次都是 python 入口的一次启动），所以它在
#   tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""探针收一份脚本（票 07）：唯一那条输入。

判四件事，读的都是产品自报的读数（探针自己的事实行与退出码），不读 src/ 下的文本、不取时间：

一、只收文件：一个不存在的路径、一个目录，各是具名拒绝（rc=2），stdout 里一个 [STEP] 都没有。
二、脚本里的异常不让探针半途无声地停：traceback 在 stderr、结论非零，收尾行照旧印出来。
三、脚本里一条被拒的调用，探针点名那条算子，而它后面那几条照旧各印一行。
四、入口的帮助由声明渲染：--script 在里面，退役的动词输入不在（它是具名拒绝）。

两臂对照（冻结的旧二进制 vs 这一棵）是一次性验收，读过就记在票面与 ADR 里，不进测试：
拿旧二进制当裁判，以后任何一次产品改动都要先通过一个已经不属于这棵树的形状。
"""
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_13_gui_shell import gui_environment  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t186-the-probe-takes-a-script")

MODEL = "assets/fixtures/single-joint-pendulum.pmx"
MOTION = "assets/fixtures/single-joint-pendulum.vmd"

ENTRY = "python"
#: 冻结的那一份只认这个入口名（它比今天这一棵早一个票）：对照臂只能按那个名字问它。
FROZEN_ENTRY = "window_probe"
PROFILE = "none"

#: 同一串操作的两份写法：(--op 那一份动词串, 脚本里那一行)。期望值来自这张表，不是被测实现自己报的。
#: 每一对说的是同一件事：同一条算子、同一份参数。动作 / 命令那两格因此也相等（脚本那一行交出的是算子名）。
THE_SAME_STRING = (
    ("open-model:" + MODEL, "mmdm.invoke_operator('open_model', path=%r)" % MODEL),
    ("open-motion:" + MOTION, "mmdm.invoke_operator('open_motion', path=%r)" % MOTION),
    ("frame:5", "mmdm.invoke_operator('set_frame', frame=5)"),
    ("select:1", "mmdm.invoke_operator('select_bone', index=1)"),
    ("display:grid=off", "mmdm.invoke_operator('render_display', grid='off')"),
)

#: 比的那些行：一步的 [STEP]，加上那七族各自的 print_*_evidence 行（大纲 / 属性 / 帮助 / 控制台 / 视口 /
#: 时间轴 / 像素），再加探针另外几条事实行。多比一条不是放宽，是收紧。
FACT_TAGS = frozenset((
    "STEP", "PROGRESS", "STATUS", "CONSOLE", "HELP", "HELP-PAYLOAD", "PHYSICS", "PROPS", "OUTLINE",
    "GIZMO", "VIEWPORT", "TIMELINE", "TIMELINE-LIVE", "PIXELS", "NAV", "PIXEL-OF",
))

FACT_LINE = re.compile(r"^\[(?P<tag>[A-Z-]+)\] ")

#: 归一化（一）：产品自己声明为读数的时长。op_ms 是这一次调用的耗时，ticks 是同一只秒表另一把尺子
#: （1 ms 定时器点了几下），first_event_ms / last_event_ms 是导出进度事件的时间戳。它们量的是"这一次
#: 跑了多久"，不是"做了什么"；判据不读钟，所以这几格不参与比对（其余格照旧逐字节比）。
THE_STOPWATCH = re.compile(r"\b(?:op_ms|ticks|first_event_ms|last_event_ms)=-?\d+")

#: 归一化（二）：[STEP] 里标签那一格。它说的是"这一次输入是怎么写的"——一边是被退役的动词串
#: （open-model:<path> / frame:5），一边是算子名加参数（open_model path=... / set_frame frame=5）。
#: 它后面的每一格（ok / status / action / command / account_* / record_* / upload* / viewport / state /
#: message）说的是"做了什么"，一个字节都不许动。归一化不是空过场：下面有一条判据要求两边的标签真的不同。
THE_LABEL = re.compile(r"^(\[STEP\] window op \d+ ).*?( ok=.*)$")


def the_script_source():
    return "import mmdm\n" + "".join(line + "\n" for _op, line in THE_SAME_STRING)


def write_script(name, source):
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    path = os.path.join(TMP, name)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(source)
    return path


def arm_environment(exe):
    """两个臂拿同一份语言目录：于是"这一段文本是哪一格"不会掺进比对（基线那一份自己旁边没有目录）。"""
    environment = gui_environment()
    environ = dict(os.environ)
    environ["PATH"] = environment.qt_bin + os.pathsep + environ.get("PATH", "")
    environ["QT_QPA_PLATFORM"] = "offscreen"
    for name in ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_UI_LANG", "MMDM_UI_LANG_CLICKS", "MMDM_WINDOW_SYNC_HALF",
                 "MMDM_OPERATOR_NO_ACCOUNTING", "MMDM_OPERATOR_READING_ARM"):
        environ.pop(name, None)
    catalog = os.path.join(os.path.dirname(environment.exe), "i18n", "catalog.tsv")
    if os.path.isfile(catalog):
        environ["MMDM_I18N_CATALOG"] = catalog
    return environ


def run_probe(*argv):
    environment = gui_environment()
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=arm_environment(environment.exe))


#   冻结的旧二进制只认 --op 与它自己那个入口名：那一串走它，今天这一棵走 --script。两边比的是"做了什么"。
def run_the_frozen_op_arm(exe):
    argv = [FROZEN_ENTRY, "--profile", PROFILE]
    for op, _line in THE_SAME_STRING:
        argv += ["--op", op]
    return subprocess.run([exe, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=arm_environment(exe))


_SCRIPT_RUN = {}


def run_the_script_arm():
    if "run" not in _SCRIPT_RUN:
        _SCRIPT_RUN["run"] = run_probe(ENTRY, "--profile", PROFILE, "--script",
                                       write_script("the-same-string.py", the_script_source()))
    return _SCRIPT_RUN["run"]


def text_of(proc):
    return (proc.stdout or "") + (proc.stderr or "")


def fact_lines(proc):
    """这一次跑印出来的事实行，原样。"""
    out = []
    for line in (proc.stdout or "").splitlines():
        match = FACT_LINE.match(line)
        if match and match.group("tag") in FACT_TAGS:
            out.append(line)
    return out


def normalized(line):
    line = THE_STOPWATCH.sub(lambda match: match.group(0).split("=")[0] + "=<the stopwatch>", line)
    match = THE_LABEL.match(line)
    if match:
        line = match.group(1) + "<the label: how the input was written>" + match.group(2)
    return line


def first_difference(left, right):
    """逐行比两份事实行；空串 = 一致，否则点名第一处不同（行号 + 两边的值）。"""
    for index in range(max(len(left), len(right))):
        here = left[index] if index < len(left) else "<no line>"
        there = right[index] if index < len(right) else "<no line>"
        if here != there:
            return ("the two inputs part at fact line %d (1-based %d):\n  --op     : %r\n  --script : %r"
                    % (index, index + 1, here, there))
    return ""


def the_step_line(lines):
    for index, line in enumerate(lines):
        if line.startswith("[STEP] "):
            return index
    raise AssertionError("no [STEP] line in these fact lines: %r" % (lines[:3],))


class TheScriptMustBeAFileTest(unittest.TestCase):
    """只收文件：读不到的路径是具名拒绝，而且什么都没有跑。"""

    def check_a_named_refusal(self, path, why):
        proc = run_probe(ENTRY, "--script", path)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, "a script path that is %s was not refused by the entry (rc=%d): %s"
                         % (why, proc.returncode, blob[-3000:]))
        self.assertIn("nothing was done", blob, blob[-3000:])
        self.assertIn(path, blob, "the refusal does not name the path that did not work out (%r): %s"
                      % (path, blob[-3000:]))
        self.assertIn("no inline source", blob.lower(),
                      "the refusal does not say that this entry takes a file and no inline source")
        self.assertNotIn("[STEP]", (proc.stdout or ""),
                         "a refused --script printed a [STEP] line: something ran after all:\n%s" % blob[-3000:])

    def test_a_path_that_is_not_there_is_refused_by_name(self):
        self.check_a_named_refusal(os.path.join(TMP, "no-such-script.py"), "not there")

    def test_a_directory_is_not_a_script(self):
        directory = os.path.join(TMP, "a-directory")
        if not os.path.isdir(directory):
            os.makedirs(directory)
        self.check_a_named_refusal(directory, "a directory")


class TheScriptConclusionIsNotHiddenTest(unittest.TestCase):
    """脚本里的异常：traceback 印出来、计入结论，探针后面的收尾行照旧印。"""

    @classmethod
    def setUpClass(cls):
        source = ("import mmdm\n"
                  "mmdm.invoke_operator('open_model', path=%r)\n"
                  "raise RuntimeError('t186: this line must reach stderr')\n" % MODEL)
        cls.path = write_script("raises.py", source)
        cls.proc = run_probe(ENTRY, "--profile", PROFILE, "--script", cls.path)

    def test_the_traceback_is_printed(self):
        self.assertIn("Traceback (most recent call last)", self.proc.stderr,
                      "the escaping exception left no traceback in stderr: %s" % text_of(self.proc)[-3000:])
        self.assertIn("t186: this line must reach stderr", self.proc.stderr,
                      "the traceback does not name the exception the script raised: %s"
                      % text_of(self.proc)[-3000:])

    def test_the_run_is_not_green_and_the_calls_before_it_are_still_reported(self):
        self.assertNotEqual(self.proc.returncode, 0,
                            "a script that raised still concluded green (rc=0): %s" % text_of(self.proc)[-3000:])
        steps = [line for line in fact_lines(self.proc) if line.startswith("[STEP] ")]
        self.assertEqual(len(steps), 1,
                         "the one call the script made before it raised is not reported as one [STEP] line"
                         " (got %d): %s" % (len(steps), text_of(self.proc)[-3000:]))
        self.assertIn("ok=1", steps[0], steps[0])

    def test_the_probe_still_prints_its_closing_lines(self):
        stdout = self.proc.stdout or ""
        self.assertIn("[STATE] window app-session ", stdout,
                      "the probe stopped silently: it printed no [STATE] line after the script raised:\n%s"
                      % stdout[-3000:])
        self.assertIn("[MENU] window menu after-ops rows=", stdout,
                      "the probe stopped silently: it printed no after-ops [MENU] line after the script"
                      " raised:\n%s" % stdout[-3000:])
        self.assertIn("[FAIL] gui window probe: one of the ones named above did not hold", self.proc.stderr,
                      "the run is not green but the closing verdict does not say so: %s"
                      % text_of(self.proc)[-3000:])


class ARefusedCallIsNamedTest(unittest.TestCase):
    """脚本里一条被拒的调用：探针如实报出来并点名那条算子。"""

    @classmethod
    def setUpClass(cls):
        cls.path = write_script("refused-call.py",
                                "import mmdm\nmmdm.invoke_operator('select_bone', index=9999)\n")
        cls.proc = run_probe(ENTRY, "--profile", PROFILE, "--script", cls.path)

    def test_the_step_line_says_the_call_did_not_run(self):
        steps = [line for line in fact_lines(self.proc) if line.startswith("[STEP] ")]
        self.assertEqual(len(steps), 1,
                         "the refused call is not printed as exactly one [STEP] line (got %d): %s"
                         % (len(steps), text_of(self.proc)[-3000:]))
        self.assertIn(" ok=0 ", steps[0], "the refused call is reported as ok: %s" % steps[0])
        self.assertIn("status=refused", steps[0], "the refused call is reported with another status: %s" % steps[0])

    def test_the_probe_names_the_operator_that_was_refused(self):
        blob = self.proc.stderr
        self.assertIn("select_bone", blob,
                      "the probe does not name the operator whose call was refused: %s" % text_of(self.proc)[-3000:])
        self.assertIn("did not run", blob,
                      "the probe does not say that this call did not run: %s" % text_of(self.proc)[-3000:])
        self.assertNotEqual(self.proc.returncode, 0,
                            "a refused call still concluded green: %s" % text_of(self.proc)[-3000:])


class TheEntryHelpFollowsTheInputTest(unittest.TestCase):
    """帮助由入口声明渲染：--script 在里面，--op 不在；旧输入被具名拒绝时点出它收的是 --script。"""

    @classmethod
    def setUpClass(cls):
        cls.helped = run_probe("--help", ENTRY)

    def test_the_help_declares_the_one_input(self):
        self.assertEqual(self.helped.returncode, 0, text_of(self.helped)[-3000:])
        page = self.helped.stdout or ""
        self.assertIn("--script <value>", page,
                      "the entry's own help does not declare '--script <value>':\n%s" % page)
        self.assertNotIn("--op", page,
                         "the entry's own help still declares the retired input:\n%s" % page)
        self.assertIn("no inline source", page,
                      "the help does not say that --script takes a file and no inline source:\n%s" % page)

    def test_the_one_input_is_refused_by_name(self):
        proc = run_probe(ENTRY)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, "python with no input was not refused (rc=%d): %s"
                         % (proc.returncode, blob[-3000:]))
        self.assertIn("--script", blob, "the refusal does not name the input this entry takes: %s" % blob[-3000:])
        self.assertNotIn("--op", blob, "the refusal still speaks of the retired input: %s" % blob[-3000:])
        self.assertNotIn("[STEP]", (proc.stdout or ""),
                         "a run with no input printed a [STEP] line: something ran after all:\n%s" % blob[-3000:])

    def test_the_retired_input_is_refused_by_name(self):
        proc = run_probe(ENTRY, "--op", "open-model:" + MODEL)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2,
                         "the retired --op input was not refused (rc=%d): %s" % (proc.returncode, blob[-3000:]))
        self.assertIn("--op", blob, "the refusal does not name the input it was given: %s" % blob[-3000:])
        self.assertIn("--script", blob, "the refusal does not name the input this entry takes: %s" % blob[-3000:])
        self.assertIn("the old verb dialect is gone", blob, blob[-3000:])
        self.assertNotIn("[STEP]", (proc.stdout or ""),
                         "the refusal printed a [STEP] line: something ran after all:\n%s" % blob[-3000:])


if __name__ == "__main__":
    unittest.main(verbosity=2)
