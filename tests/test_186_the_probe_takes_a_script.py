#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程（每一次都是 python 入口的一次启动），所以它在
#   tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""探针收一份脚本（票 07）：唯一那条输入，与冻结的旧二进制对同一批事实行。

判五件事。五件读的都是产品自报的读数（探针自己的事实行与退出码），不读 src/ 下的任何文本、不取时间、
也不看这台机器当时有多忙：

一、对照臂：方言删掉之后，"同一串操作印出同一批事实行"这个性质只剩一个活口 —— 对着冻结的旧二进制
    （.dsh/tmp 下 01-02 那一份，或 $MMDM_GUI_BASELINE）。旧二进制只会说 --op，所以那一串走它；今天
    这一棵走 --script。两边的事实行（[STEP] 与七族各自的 print_*_evidence 行）逐行比相等。只有两处
    归一化，都写在 THE_STOPWATCH 与 THE_LABEL 那里，并说明为什么它是"输入怎么写的 / 产品自己声明为
    读数的时长"，不是"做了什么"。没有那份二进制就没有这一条：它 skip，并把找过的路径写进判词。
二、反证：把这一条比对拿到的任一条行为格改掉一个字符，它必须红，且点名第一处不同的行号与两边的值。
    这一条不需要基线（材料取自今天这一跑自己），所以它永远在场。
三、只收文件：一个不存在的路径、一个目录，各是具名拒绝（rc=2），stdout 里一个 [STEP] 都没有 ——
    "什么都没有跑"那句要能自己证明。
四、脚本里的异常不让探针半途无声地停：traceback 在 stderr、结论非零，而探针后面的收尾行（[MENU] 与
    [STATE]）照旧印出来。
五、脚本里一条被拒的调用，探针点名那条算子。

另有一条形状：入口的帮助由入口声明渲染，--script 出现在里面，--op 不在（它已是具名拒绝的退役输入）。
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
from test_184_the_window_takes_input_and_acts import the_baseline_exe, skip_without_baseline  # noqa: E402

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


class TheScriptSaysTheSameAsTheFrozenOpArmTest(unittest.TestCase):
    """对照臂：同一串操作，冻结的旧二进制（--op）与今天这一棵（--script）的事实行逐字节相同。"""

    @classmethod
    def setUpClass(cls):
        cls.baseline = the_baseline_exe()
        if cls.baseline is None:
            raise skip_without_baseline()
        cls.op = run_the_frozen_op_arm(cls.baseline)
        cls.script = run_the_script_arm()
        cls.op_raw = fact_lines(cls.op)
        cls.script_raw = fact_lines(cls.script)
        cls.op_facts = [normalized(line) for line in cls.op_raw]
        cls.script_facts = [normalized(line) for line in cls.script_raw]

    def test_both_arms_conclude_the_same_way(self):
        for label, proc in ((self.baseline, self.op), ("--script", self.script)):
            self.assertEqual(proc.returncode, 0, "%s did not conclude green (rc=%d): %s"
                             % (label, proc.returncode, text_of(proc)[-3000:]))
        for label, lines in (("the frozen --op", self.op_raw), ("--script", self.script_raw)):
            steps = len([line for line in lines if line.startswith("[STEP] ")])
            self.assertEqual(steps, len(THE_SAME_STRING),
                             "the %s arm printed %d [STEP] line(s) for %d operation(s)"
                             % (label, steps, len(THE_SAME_STRING)))

    def test_the_facts_are_the_same_line_by_line(self):
        named = first_difference(self.op_facts, self.script_facts)
        self.assertEqual(named, "", named)
        self.assertTrue(self.op_facts, "the probe printed not one fact line: this comparison spins on nothing")
        self.assertEqual(len(self.op_facts), len(self.script_facts),
                         "the two arms printed %d and %d fact line(s)"
                         % (len(self.op_facts), len(self.script_facts)))

    def test_the_label_really_is_different_so_normalizing_it_says_something(self):
        index = the_step_line(self.op_raw)
        self.assertNotEqual(self.op_raw[index], self.script_raw[index],
                            "the two arms' [STEP] labels are the same text, so normalizing them would hide"
                            " nothing: %r" % self.op_raw[index])
        self.assertIn(THE_SAME_STRING[0][0], self.op_raw[index],
                      "the frozen arm's label is not the old verb string: %r" % self.op_raw[index])
        self.assertNotIn(THE_SAME_STRING[0][0], self.script_raw[index],
                         "the script arm's label still speaks the old verb: %r" % self.script_raw[index])


class TheComparisonHasTeethTest(unittest.TestCase):
    """反证：这一条比对拿到的任一条行为格改掉一个字符，它必须红并点名第一处不同。

    材料取自今天这一跑自己，所以它不需要基线、永远在场。
    """

    @classmethod
    def setUpClass(cls):
        cls.script = run_the_script_arm()
        cls.script_raw = fact_lines(cls.script)
        cls.script_facts = [normalized(line) for line in cls.script_raw]

    def test_the_probe_reports_every_call(self):
        steps = len([line for line in self.script_raw if line.startswith("[STEP] ")])
        self.assertEqual(steps, len(THE_SAME_STRING),
                         "the --script arm printed %d [STEP] line(s) for %d call(s): the probe does not observe"
                         " every outermost call at the one call point" % (steps, len(THE_SAME_STRING)))

    def test_a_changed_behaviour_cell_turns_the_comparison_red_and_names_it(self):
        index = the_step_line(self.script_facts)
        body = self.script_facts[index].replace(" ok=1 ", " ok=0 ", 1)
        self.assertNotEqual(body, self.script_facts[index], "the [STEP] line has no ' ok=1 ' cell to break")
        broken = list(self.script_facts)
        broken[index] = body
        named = first_difference(self.script_facts, broken)
        self.assertTrue(named, "a changed behaviour cell in [STEP] went green: the comparison has no teeth")
        self.assertIn("fact line %d" % index, named, named)
        self.assertIn("ok=0", named, named)

    def test_a_changed_seven_family_cell_turns_the_comparison_red_and_names_it(self):
        index = None
        for position, line in enumerate(self.script_facts):
            if line.startswith("[OUTLINE] ") and " matched=1" in line:
                index = position
                break
        self.assertIsNotNone(index, "the probe printed no [OUTLINE] line with matched=1: the seven-family"
                                    " half of the comparison spins on nothing")
        body = self.script_facts[index].replace(" matched=1", " matched=0", 1)
        broken = list(self.script_facts)
        broken[index] = body
        named = first_difference(self.script_facts, broken)
        self.assertTrue(named, "a changed matched= cell in [OUTLINE] went green: the seven-family comparison has"
                               " no teeth")
        self.assertIn("fact line %d" % index, named, named)
        self.assertIn("matched=0", named, named)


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
