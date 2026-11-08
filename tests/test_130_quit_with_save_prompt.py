#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""退出与关窗：那一条菜单行落在退出脚本上，三条答案各自把窗口带到哪里，问不到人时那一句拒词。

票 06 改过：退出那条流程不再是界面自己走的那三步，而是菜单行指向的那段内置脚本
（python_scripts/close_window.py）；[QUIT] 那一条读数随那三步一起消失。今天每一条臂读的是产品自己
的那几格 —— 那一步落的脚本名、那一步之后会话的 dirty、盘上那份工程、以及窗口还在不在屏上
（help_usage 那条读数里的 interactive 那一格：它是产品自己那一格"窗口在不在"，与面板亮不亮无关）。

问了几次由答案队列自己判：产品在队列空了时按名拒绝（question ... not armed / exhausted），所以
"这一跑绿"就说明它问的次数不超过队列里的答案数，而"窗口还在"与 dirty 一起判"这一支走到了哪里"。

这一条不再判：存盘那一步与存盘那一行是同一个落点。脚本按下的是那一行的名字（trigger_action），
不是一条抄下来的路径，所以它是结构保证的；旧判据靠 [QUIT] 的 landed 那一格，那一格随 [QUIT] 一起没了。
"""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from door_support import door_script  # noqa: E402
from test_59_window_wiring import run_script_probe, steps, text_of  # noqa: E402

import hashing  # noqa: E402

import tmp_root  # noqa: E402

FIXTURE_MODEL = "assets/fixtures/single-joint-pendulum.pmx"
FIXTURE_MOTION = "assets/fixtures/single-joint-pendulum.vmd"
PIVOT_BONE = 1

QUIT_ROW = "mmdm_action_quit"
EXIT_SCRIPT = "python_scripts/close_window.py"
SAVE, DISCARD, CANCEL = "save", "discard", "cancel"
QUIT_LABEL = "trigger_action action=" + QUIT_ROW
HELP_LABEL = "help_usage"
TMP = tmp_root.tmp_dir("t130-quit-with-save-prompt")

HELP_LINE = re.compile(r"^\[HELP\] window op (?P<index>\d+) kind=\S+ platform=\S+ headless=[01] "
                       r"interactive=(?P<interactive>[01]) ")


def call(name, **params):
    return "mmdm.invoke_operator(%r%s)" % (name, "".join(", %s=%r" % (key, value)
                                                        for key, value in params.items()))


def refused(line):
    return "try:\n    %s\nexcept mmdm.ContextRefusedError:\n    pass" % line


DOOR = door_script(FIXTURE_MODEL, FIXTURE_MOTION).strip().split("\n")
EDIT = [call("select_bone", index=PIVOT_BONE), call("edit_pose", component="pz", value=2)]
QUIT = call("trigger_action", action=QUIT_ROW)
HELLO = call("help_usage")


def work(name):
    os.makedirs(TMP, exist_ok=True)
    absolute_path = os.path.join(TMP, name)
    if os.path.isfile(absolute_path):
        os.remove(absolute_path)
    return TMP + "/" + name


def absolute(path):
    return os.path.join(ROOT, path.replace("/", os.sep))


def sha256_of(path):
    return hashing.sha256_file(absolute(path))


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def a_step(proc, label):
    for step in steps(proc):
        if step["op"] == label:
            return step
    raise AssertionError("the probe printed no [STEP] line for %r:\n%s" % (label, fold(text_of(proc))))


def window_is_open(proc):
    step = a_step(proc, HELP_LABEL)
    for line in proc.stdout.splitlines():
        match = HELP_LINE.match(line.strip())
        if match and match.group("index") == step["index"]:
            return match.group("interactive") == "1"
    raise AssertionError("the probe printed no [HELP] line for op #%s:\n%s" % (step["index"], fold(text_of(proc))))


RUNS = {}


def a_run(key, lines, answers):
    if key in RUNS:
        return RUNS[key]
    env = {} if answers is None else {"MMDM_FILE_DIALOG_ANSWERS": ";".join(answers)}
    RUNS[key] = run_script_probe(*lines, env=env)
    return RUNS[key]


def clean_run():
    #   门（开空工程 + 追加模型 + 装动作）自己就把会话置成未存盘：装载是一步，它改的是值。这一臂问的是
    #   "不脏的时候一次也不问"，所以它开场先存一次盘，让会话真的站在存盘点上。
    return a_run("clean", DOOR + [call("save_project", path=work("clean.project.json")), QUIT, HELLO], None)


def save_run():
    saved = work("saved.project.json")
    proc = a_run("save", DOOR + EDIT + [QUIT, HELLO], [SAVE, saved])
    return proc, saved


def cancel_run():
    return a_run("cancel", DOOR + EDIT + [QUIT, HELLO], [CANCEL])


def discard_run():
    return a_run("discard", DOOR + EDIT + [QUIT, HELLO], [DISCARD])


def no_question_possible_run():
    return a_run("unarmed", DOOR + EDIT + [refused(QUIT), HELLO], None)


def failed_save_run():
    target = TMP + "/no-such-directory-anywhere/half.project.json"
    return a_run("failed-save", DOOR + EDIT + [refused(QUIT), HELLO], [SAVE, target]), target


class TheCleanQuitTest(unittest.TestCase):
    """不脏：一次也不问 —— 答案队列里一个答案都没有而这一跑照旧绿（真问了就会按名拒绝），窗口关掉。"""

    @classmethod
    def setUpClass(cls):
        cls.proc = clean_run()
        cls.blob = text_of(cls.proc)

    def test_the_window_closes_without_asking_anything(self):
        self.assertEqual(self.proc.returncode, 0, fold(self.blob))
        self.assertNotIn("[FAIL]", self.blob)
        step = a_step(self.proc, QUIT_LABEL)
        self.assertEqual(step["command"], EXIT_SCRIPT,
                         "the quit row does not report the script it landed on: %s" % step["raw"])
        self.assertEqual(step["state_fields"]["dirty"], "0", step["raw"])
        self.assertFalse(window_is_open(self.proc),
                         "the window is still on screen after a clean quit:\n%s" % fold(self.blob))


class TheSaveBranchTest(unittest.TestCase):
    """脏了问一句，选"存"就存：那一份工程真的写到盘上，存盘点跟着走，窗口关掉。"""

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.saved = save_run()
        cls.blob = text_of(cls.proc)

    def test_the_project_really_reaches_the_disk_and_the_save_point_follows_it(self):
        self.assertEqual(self.proc.returncode, 0, fold(self.blob))
        self.assertNotIn("[FAIL]", self.blob)
        step = a_step(self.proc, QUIT_LABEL)
        self.assertEqual(step["state_fields"]["dirty"], "0",
                         "the session is still dirty after the save branch: %s" % step["raw"])
        self.assertTrue(os.path.isfile(absolute(self.saved)), self.blob)
        self.assertNotEqual(sha256_of(self.saved), "", self.blob)

    def test_the_window_really_closed(self):
        self.assertTrue(os.path.isfile(absolute(self.saved)), self.blob)
        self.assertFalse(window_is_open(self.proc),
                         "the window is still on screen after the save branch:\n%s" % fold(self.blob))


class TheCancelBranchTest(unittest.TestCase):
    """选"取消"：窗口还在，会话照旧算脏，那一份工程一个字节都没动。"""

    @classmethod
    def setUpClass(cls):
        cls.proc = cancel_run()
        cls.blob = text_of(cls.proc)

    def test_the_window_stays_and_the_session_stays_dirty(self):
        self.assertEqual(self.proc.returncode, 0, fold(self.blob))
        self.assertNotIn("[FAIL]", self.blob)
        step = a_step(self.proc, QUIT_LABEL)
        self.assertEqual(step["state_fields"]["dirty"], "1",
                         "the cancel branch moved the save point: %s" % step["raw"])
        self.assertTrue(window_is_open(self.proc),
                        "the window went away although the person cancelled:\n%s" % fold(self.blob))


class TheDiscardBranchTest(unittest.TestCase):
    """选"不保存"：窗口关掉，会话照旧算脏（什么都没写）。"""

    @classmethod
    def setUpClass(cls):
        cls.proc = discard_run()
        cls.blob = text_of(cls.proc)

    def test_the_window_closes_and_nothing_is_written(self):
        self.assertEqual(self.proc.returncode, 0, fold(self.blob))
        self.assertNotIn("[FAIL]", self.blob)
        step = a_step(self.proc, QUIT_LABEL)
        self.assertEqual(step["state_fields"]["dirty"], "1",
                         "the discard branch moved the save point: %s" % step["raw"])
        self.assertFalse(window_is_open(self.proc),
                         "the window is still on screen after the discard branch:\n%s" % fold(self.blob))


class TheNobodyToAskTest(unittest.TestCase):
    """脏了而没有人能回答：这一行按名拒绝（点名那个问句与那条队列），窗口不动。"""

    @classmethod
    def setUpClass(cls):
        cls.proc = no_question_possible_run()
        cls.blob = text_of(cls.proc)

    def test_the_refusal_names_the_question_and_the_queue_that_would_answer_it(self):
        step = a_step(self.proc, QUIT_LABEL)
        self.assertEqual(step["ok"], "0", "the quit row ran green although nobody could answer: %s" % step["raw"])
        failed = re.findall(r"^\[FAIL\] (?P<name>[^ (]+)", self.blob, re.M)
        self.assertIn("question", failed,
                      "the run did not report the question it could not ask as a failed check (%r): %s"
                      % (failed, fold(self.blob)))
        for needle in ("$MMDM_FILE_DIALOG_ANSWERS", "NOT pretended to have cancelled"):
            self.assertIn(needle, self.blob,
                          "the refusal does not say %r: %s" % (needle, fold(self.blob)))

    def test_the_window_stays_where_it_was(self):
        self.assertTrue(window_is_open(self.proc),
                        "the window went away although nobody was asked:\n%s" % fold(self.blob))


class TheSaveThatFailsKeepsTheWindowOpenTest(unittest.TestCase):
    """存盘那一步失败：这一行按名拒绝并存盘点原样，窗口不动，盘上什么都不多。"""

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.target = failed_save_run()
        cls.blob = text_of(cls.proc)

    def test_the_refusal_names_the_path_it_judged_and_writes_nothing(self):
        step = a_step(self.proc, QUIT_LABEL)
        self.assertEqual(step["ok"], "0", "the save that could not be written ran green: %s" % step["raw"])
        self.assertIn(self.target, self.blob, fold(self.blob))
        self.assertFalse(os.path.exists(absolute(self.target)),
                         "the failed save left a file behind: %s" % self.target)
        self.assertFalse(os.path.isdir(absolute(TMP + "/no-such-directory-anywhere")),
                         "the save step created a directory on the user's behalf")

    def test_the_window_stays_open_and_the_session_stays_dirty(self):
        step = a_step(self.proc, QUIT_LABEL)
        self.assertEqual(step["state_fields"]["dirty"], "1",
                         "the session stopped being dirty although nothing was saved: %s" % step["raw"])
        self.assertTrue(window_is_open(self.proc),
                        "the window went away although the save failed:\n%s" % fold(self.blob))


if __name__ == "__main__":
    unittest.main(verbosity=2)
