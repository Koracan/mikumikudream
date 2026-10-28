#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""退出与关窗：一条 [QUIT] / [CLOSE] 读数、被答过的问句、以及走到的那一支。

这里删掉过一族读 src/ 文本的 helper（判据不读源码）：它剥掉注释后读 src/gui/session_executor.cpp 与
src/gui/file_dialogs.cpp，判 platformName() 的比较只在 has_a_real_window() 那一处、判那个模态问题在「有没有
真窗口」那道守卫之后才建、判那道守卫的 else 支是一句具名拒绝。判不了：那是源码里的拼法，而它本来也只判得出
「这个词写在那里」。
今天由本模块最后一个类判：离屏跑一次脏会话上的退出，产品自己报出 [FAIL] question (Save before quitting?)
那句具名拒绝，并且队列里一个答案都没被取走 —— 守卫挡住了模态，这件事由产品自报说，不由读文本说。
「platformName() 只写一处」那一半从此没人守。
削过（票 09）：27 条 -> 16 条。删掉的两族都只做反证（TheCounterProofTest 三条：把问句那一格抹掉、
让存档点永远干净 / 永远脏；QuitReadingCanGoRedTest 五条：把 asked 那一格合掉、把走到的那一支换掉、
落到另一个入口上、存档点读错），它们的正控在 TheMenuPathTest / TheClosePathTest 里；正控的反证今天由
注入的坏法给（票面那张表：把这一支改坏，读数当场红），不再养一份"只对着判定函数弄坏读数"的用例。
另外两条"the_run_is_green"是别条用例自己的材料，并进了相邻那一条。

削过（票 05）：原来这里钉的是1 条英文句子断言（例如「did not run」），1 条整条用例（只判一句拼法或标题）；措辞不是产品面（PHILOSOPHY「判据只判事实」、test-disciplines §7/§8），删了的那一半，退出码与答案里的格子留下；产品若把这句话变成答案里的 code 格或标记，理由那一半可以重新立。
票 15a 改过：那条具名拒绝不再按整句判，改成从 [FAIL] 行里取检查名、只要求它是 question。"""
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
from test_59_window_wiring import (  # noqa: E402
    menu_rows, run_script_probe, steps, text_of,
)

import hashing  # noqa: E402

import tmp_root  # noqa: E402

FIXTURE_MODEL = "assets/fixtures/single-joint-pendulum.pmx"
FIXTURE_MOTION = "assets/fixtures/single-joint-pendulum.vmd"
PIVOT_BONE = 1


def call(name, **params):
    """脚本里的一行 = 一次算子调用（[STEP] 的标签就是"算子名 + 参数"）。"""
    return "mmdm.invoke_operator(%r%s)" % (name, "".join(", %s=%r" % (key, value)
                                                        for key, value in params.items()))


def refused(line):
    """一次被拒的调用会抛出来：接住它，下一条调用照旧跑（旧动词串那条路从不为一次拒绝停下）。

    探针仍把这一次记成红的：拒绝在 [STEP] 那一行上留 ok=0，跑完的结论照旧非零。
    """
    return "try:\n    %s\nexcept mmdm.ContextRefusedError:\n    pass" % line


EDIT_OPS = (call("select_bone", index=PIVOT_BONE), call("edit_pose", component="pz", value=2))
SAVE_ROW = "mmdm_action_save_project"
QUIT_ROW = "mmdm_action_quit"
TMP = tmp_root.tmp_dir("t130-quit-with-save-prompt")

QUIT_LINE = re.compile(
    r"^\[QUIT\] quit dirty=(?P<dirty>[01]) asked=(?P<asked>[01]) branch=(?P<branch>\S+) "
    r"landed=(?P<landed>\S+) closes=(?P<closes>[01])$")
CLOSE_LINE = re.compile(
    r"^\[CLOSE\] window close-event outcome_closes=(?P<outcome_closes>[01]) "
    r"window_visible=(?P<window_visible>[01])$")
ANSWER_LINE = re.compile(
    r"^\[INFO\] (?P<label>[^:]+):(?P<what>.*) -> '(?P<answer>[^']*)' "
    r"\(answer (?P<index>\d+)/(?P<total>\d+) of \$MMDM_FILE_DIALOG_ANSWERS\)$")
DIALOG_LINE = re.compile(r"^\[DIALOG\] kind=(?P<kind>\S+) .* source=(?P<source>\S+) path=(?P<path>.*)$")
#   产品报"这一次问了一个路径"有两条写法：对话框自己那条 [DIALOG] 注记，与注入队列那条 [INFO] 记账。
#   注记印在哪一步由那条路决定（它是懒的：落在下一次调用的那一段里，末尾那次调用之后就没人印了），
#   记账总是跟着那一次调用。两条读的是同一个事件，读谁都算；同一个路径只算一次。
INJECTION_LINE = re.compile(r"^\[INFO\] file dialog injection:(?P<what>.+?) -> '(?P<path>[^']*)'")
# 注入队列那条 [INFO] 记的是 kind 名（会话层不再带一句英文 what：文案在语言目录里）。
DIALOG_KINDS = {"save-project", "open-motion", "open-model"}
STEP_LINE = re.compile(r"^\[STEP\] window op (?P<index>\d+) ")

CLEAN = "clean"
SAVE, DISCARD, CANCEL = "save", "discard", "cancel"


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


def notes_of(proc):
    out = {}
    pending = []
    for line in (proc.stdout or "").splitlines():
        stripped = line.strip()
        match = STEP_LINE.match(stripped)
        if match:
            out[int(match.group("index"))] = list(pending)
            pending = []
            continue
        if stripped.startswith(("[QUIT]", "[CLOSE]", "[INFO]", "[DIALOG]")):
            pending.append(stripped)
    return out


def one_of(pattern, lines):
    for line in lines:
        match = pattern.match(line)
        if match:
            return match.groupdict()
    return None


def quit_readings(proc):
    out = {}
    for index, lines in notes_of(proc).items():
        found = one_of(QUIT_LINE, lines)
        if found is not None:
            out[index] = found
    return out


def close_readings(proc):
    out = {}
    for index, lines in notes_of(proc).items():
        found = one_of(CLOSE_LINE, lines)
        if found is not None:
            out[index] = found
    return out


def answers_taken(proc):
    out = []
    found = notes_of(proc)
    for index in sorted(found):
        for line in found[index]:
            match = ANSWER_LINE.match(line)
            if match:
                fields = match.groupdict()
                fields["op"] = index
                out.append(fields)
    return out


def paths_asked(proc):
    out = []
    found = notes_of(proc)
    for index in sorted(found):
        for line in found[index]:
            match = DIALOG_LINE.match(line)
            if match:
                fields = match.groupdict()
                fields["path"] = fields["path"].strip("'")
                fields["op"] = index
                out.append(fields)
    seen = {(entry["kind"], entry["path"]) for entry in out}
    for index in sorted(found):
        for line in found[index]:
            match = INJECTION_LINE.match(line)
            if not match:
                continue
            what = match.group("what").strip()
            entry = {"kind": what if what in DIALOG_KINDS else "-", "what": what, "source": "queue",
                     "path": match.group("path"), "op": index}
            if (entry["kind"], entry["path"]) in seen:
                continue
            seen.add((entry["kind"], entry["path"]))
            out.append(entry)
    return out


def state_of(proc, index):
    for step in steps(proc):
        if int(step["index"]) == index:
            return step
    raise AssertionError("the probe printed no [STEP] line for op #%d:\n%s" % (index, fold(text_of(proc))))



def quit_problems(label, reading, state, want):
    if reading is None:
        return ["%s: the quit flow left no [QUIT] reading at all - 'it asked once' cannot be read"
                " (that is the shape this window had before this ticket)" % label]
    problems = []
    for key in ("dirty", "asked", "branch", "closes"):
        if key not in want:
            raise AssertionError("this criterion wants no %r cell: %r" % (key, want))
        if reading[key] == want[key]:
            continue
        what = {
            "dirty": "the save point cell the flow read",
            "asked": "whether the person was asked exactly once",
            "branch": "which branch was taken",
            "closes": "whether the window closes with this click",
        }[key]
        extra = ""
        if key == "asked" and want["asked"] == "1":
            extra = (" (there ARE unsaved changes: they must be asked about exactly once - and with an empty"
                     " answer queue this run would have been a named refusal instead)")
        if key == "asked" and want["asked"] == "0":
            extra = (" (there is nothing unsaved for that click: it must NOT be asked about - an answer taken"
                     " here shows up as one more answer index below)")
        problems.append("%s: %s reads %r, expected %r%s" % (label, what, reading[key], want[key], extra))
    wanted_after = want.get("after_dirty", want["dirty"])
    got_after = state.get("dirty") if state is not None else None
    if got_after is not None and got_after != wanted_after:
        problems.append("%s: the state line right after this command says dirty=%s, expected %s (the flow"
                        " itself read %s before it ran) - those two are one and the same cell"
                        % (label, got_after, wanted_after, reading["dirty"]))
    if reading["branch"] not in (CLEAN, "-", SAVE, DISCARD, CANCEL):
        problems.append("%s: the branch reads %r, which is neither one of the three answers this question"
                        " takes (%s / %s / %s) nor %r (there was nothing to ask about) nor %r (nobody was"
                        " asked although something was unsaved)"
                        % (label, reading["branch"], SAVE, DISCARD, CANCEL, CLEAN, "-"))
    return problems


def save_point_problems(label, readings):
    problems = []
    for what, got, want, why in readings:
        if got != want:
            problems.append("%s: %s reads dirty=%r, expected %r - %s" % (label, what, got, want, why))
    return problems


def landed_problems(label, reading, save_target):
    if reading is None:
        return ["%s: the quit flow left no [QUIT] reading, so the landing of its save branch cannot be read"
                % label]
    landed = reading["landed"]
    if landed == "-":
        return ["%s: the save branch landed on NOTHING (landed=-) - the saving has to land on the entry the"
                " menu row %s names (%r)" % (label, SAVE_ROW, save_target)]
    problems = []
    kind, _, name = landed.partition(":")
    if kind != "script":
        problems.append("%s: the save branch landed on a %s (%r) - the menu row %s names the built-in script %r:"
                        " the two entrances have to be the SAME entry, otherwise renaming it or changing what"
                        " it does means changing two places"
                        % (label, kind, landed, SAVE_ROW, save_target))
    if name != save_target:
        problems.append("%s: the save branch landed on %r and the menu row %s names %r - two entrances, two"
                        " entries (%r vs %r)" % (label, name, SAVE_ROW, save_target,
                                                 "script:" + name, "script:" + save_target))
    return problems


def question_plan_problems(label, taken, plan, total):
    problems = []
    counts = {}
    for entry in taken:
        counts[entry["op"]] = counts.get(entry["op"], 0) + 1
    expected = dict((index, count) for index, count, _why in plan)
    for index, count, why in plan:
        got = counts.get(index, 0)
        if got != count:
            problems.append("%s: op #%d took %d answer(s), expected %d - %s" % (label, index, got, count, why))
    for index in sorted(counts):
        if index not in expected:
            problems.append("%s: op #%d took %d answer(s) and this plan expects it to take none (did"
                            " something ask without anything being unsaved?)"
                            % (label, index, counts[index]))
    indices = sorted(int(entry["index"]) for entry in taken)
    if indices != list(range(1, len(indices) + 1)):
        problems.append("%s: the answers taken are not the first %d of the queue (taken %r, %d were fed) -"
                        " something took an answer nobody planned for, or took one of them twice"
                        % (label, len(indices), indices, total))
    return problems


def choice_problems(label, taken, quits, options=(SAVE, DISCARD, CANCEL)):
    problems = []
    by_op = {}
    for entry in taken:
        by_op.setdefault(int(entry["op"]), []).append(entry)
    for index, reading in sorted(quits.items()):
        chosen = [entry for entry in by_op.get(index, []) if entry["answer"] in options]
        if reading["asked"] == "1":
            if len(chosen) != 1:
                problems.append("%s: op #%d says it asked once (%r) and took %d answer(s) out of the three it"
                                " takes (%r) - the answer the person gave and the branch it reports have to be"
                                " the same one" % (label, index, reading["branch"], len(chosen),
                                                   [entry["answer"] for entry in by_op.get(index, [])]))
            elif chosen[0]["answer"] != reading["branch"]:
                problems.append("%s: op #%d reports the branch %r and the answer it really took is %r"
                                % (label, index, reading["branch"], chosen[0]["answer"]))
        elif chosen:
            problems.append("%s: op #%d says nobody was asked (%r) and it took the answer %r"
                            % (label, index, reading["branch"], chosen[0]["answer"]))
    return problems


# 菜单那条路只起一次窗口、两个类共用：类的执行顺序不该决定谁能读到读数
_MENU_PATH_RUN = {}


def the_menu_path_run():
    if _MENU_PATH_RUN:
        return _MENU_PATH_RUN
    saved = work("menu-path-saved.project.json")
    answers = (SAVE, saved, DISCARD, CANCEL, FIXTURE_MOTION)
    proc = run_script_probe(
            *door_script(FIXTURE_MODEL, FIXTURE_MOTION).splitlines(),
            refused(call("trigger_action", action=QUIT_ROW)),
            *EDIT_OPS,
            refused(call("trigger_action", action=QUIT_ROW)),
            refused(call("trigger_action", action=QUIT_ROW)),
            call("edit_pose", component="pz", value=3),
            refused(call("trigger_action", action=QUIT_ROW)),
            refused(call("trigger_action", action=QUIT_ROW)),
            refused(call("trigger_action", action=SAVE_ROW)),
            refused(call("trigger_action", action=QUIT_ROW)),
            call("open_motion", path=""),
            env={"MMDM_FILE_DIALOG_ANSWERS": ";".join(answers)})
    _MENU_PATH_RUN.update({
        "proc": proc,
        "blob": text_of(proc),
        "quits": quit_readings(proc),
        "taken": answers_taken(proc),
        "menu": menu_rows(proc),
        "saved": saved,
        "answers": len(answers),
        "saved_sha256": sha256_of(saved) if os.path.isfile(absolute(saved)) else "",
    })
    return _MENU_PATH_RUN


class TheMenuPathTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        # 不许把夹具挂在 cls.run 上：TestCase.run 是 runner 自己调的方法，占掉它就会 dict object is not callable
        cls.reading = the_menu_path_run()
        cls.proc = cls.reading["proc"]
        cls.blob = cls.reading["blob"]
        cls.quits = cls.reading["quits"]
        cls.taken = cls.reading["taken"]
        cls.menu = cls.reading["menu"]
        cls.SAVED = cls.reading["saved"]
        cls.saved_sha256 = cls.reading["saved_sha256"]

    def test_the_menu_row_names_the_entry_the_save_branch_lands_on(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)
        self.assertNotIn("[FAIL]", self.blob)
        self.assertIn(SAVE_ROW, self.menu, self.blob)
        target = self.menu[SAVE_ROW]["target"]
        self.assertTrue(target, self.menu[SAVE_ROW])
        problems = landed_problems("the save branch of the quit flow", self.quits.get(6), target)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_nothing_unsaved_is_never_asked_about_and_the_three_branches_go_where_they_belong(self):
        problems = []
        problems += quit_problems("the clean quit (#3)", self.quits.get(3),
                                  state_of(self.proc, 3)["state_fields"],
                                  {"dirty": "0", "asked": "0", "branch": CLEAN, "closes": "1"})
        problems += quit_problems("the quit with unsaved changes (#6)", self.quits.get(6),
                                  state_of(self.proc, 6)["state_fields"],
                                  {"dirty": "1", "asked": "1", "branch": SAVE, "closes": "1",
                                   "after_dirty": "0"})
        problems += quit_problems("the quit right after that save (#7)", self.quits.get(7),
                                  state_of(self.proc, 7)["state_fields"],
                                  {"dirty": "0", "asked": "0", "branch": CLEAN, "closes": "1"})
        problems += quit_problems("the discard branch (#9)", self.quits.get(9),
                                  state_of(self.proc, 9)["state_fields"],
                                  {"dirty": "1", "asked": "1", "branch": DISCARD, "closes": "1"})
        problems += quit_problems("the cancel branch (#10)", self.quits.get(10),
                                  state_of(self.proc, 10)["state_fields"],
                                  {"dirty": "1", "asked": "1", "branch": CANCEL, "closes": "0"})
        problems += quit_problems("the clean quit (#12)", self.quits.get(12),
                                  state_of(self.proc, 12)["state_fields"],
                                  {"dirty": "0", "asked": "0", "branch": CLEAN, "closes": "1"})
        problems += choice_problems("the menu path", self.taken, self.quits)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_answers_taken_are_exactly_the_planned_ones(self):
        plan = [(3, 0, "there is nothing unsaved: nothing may be asked about"),
                (6, 2, "one question (the three branches) plus the one path the save branch asks for while"
                       " the session has no landing place yet"),
                (7, 0, "the save just moved the save point forward: nothing is unsaved any more"),
                (9, 1, "one question, and the discard branch asks for no path"),
                (10, 1, "one question, and the cancel branch asks for no path"),
                (11, 0, "the menu row of that same script asks for no path either: the session has one by now"),
                (12, 0, "nothing unsaved again: nothing may be asked about"),
                (13, 1, "the closing op takes the last answer of the queue")]
        problems = question_plan_problems("the menu path", self.taken, plan, self.reading["answers"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_save_script_asks_for_a_path_only_while_the_session_has_none(self):
        asked = [entry for entry in paths_asked(self.proc) if entry["kind"] == "save-project"]
        self.assertEqual([entry["op"] for entry in asked], [6],
                         "the save step asked for a path %d time(s) (%r); it has to ask on the first save"
                         " (the session has no landing place yet) and never again after that: %s"
                         % (len(asked), [entry["op"] for entry in asked], self.blob))
        self.assertEqual(asked[0]["kind"], "save-project", asked[0])
        self.assertEqual(asked[0]["source"], "queue", asked[0])
        self.assertEqual(asked[0]["path"], self.SAVED, asked[0])
        self.assertTrue(os.path.isfile(absolute(self.SAVED)), self.blob)
        self.assertNotEqual(self.saved_sha256, "", self.blob)
        for index in (6, 7, 11, 12):
            self.assertEqual(state_of(self.proc, index)["state_fields"]["project"], self.SAVED,
                             state_of(self.proc, index)["raw"])

    def test_the_discard_and_cancel_branches_touch_neither_the_file_nor_the_session(self):
        self.assertEqual(sha256_of(self.SAVED), self.saved_sha256, self.blob)

    def test_the_save_point_moves_where_it_should_and_nowhere_else(self):
        readings = [
            ("the state right after the model and motion load (#2)",
             state_of(self.proc, 2)["state_fields"]["dirty"], "0",
             "装载之后不算脏：存盘点就记在装载完成那一刻"),
            ("the state right after the save branch (#6)", state_of(self.proc, 6)["state_fields"]["dirty"],
             "0", "存盘成功之后不算脏：存盘点跟着那次成功的存盘走"),
            ("the state right after the edit (#5)", state_of(self.proc, 5)["state_fields"]["dirty"],
             "1", "改动之后算脏：编辑数据比存盘点更靠后了"),
            ("the state right after the menu row saved again (#11)",
             state_of(self.proc, 11)["state_fields"]["dirty"], "0",
             "那一条脚本存回原处之后同样不算脏（存盘点只有一处记号）"),
            ("the state right after the cancel branch (#10)", state_of(self.proc, 10)["state_fields"]["dirty"],
             "1", "取消什么都没做：会话照旧算脏"),
        ]
        problems = save_point_problems("the menu path", readings)
        self.assertEqual(problems, [], "\n".join(problems))


class TheClosePathTest(unittest.TestCase):

    ANSWERS = (CANCEL, DISCARD)

    @classmethod
    def setUpClass(cls):
        cls.proc = run_script_probe(
            *door_script(FIXTURE_MODEL, FIXTURE_MOTION).splitlines(),
            *EDIT_OPS,
            refused(call("close_window")),
            refused(call("close_window")),
            env={"MMDM_FILE_DIALOG_ANSWERS": ";".join(cls.ANSWERS)})
        cls.blob = text_of(cls.proc)
        cls.quits = quit_readings(cls.proc)
        cls.closes = close_readings(cls.proc)
        cls.taken = answers_taken(cls.proc)

    def test_the_close_route_asks_once_and_the_cancelled_close_leaves_the_window_open(self):
        problems = quit_problems("the cancelled close (#5)", self.quits.get(5),
                                 state_of(self.proc, 5)["state_fields"],
                                 {"dirty": "1", "asked": "1", "branch": CANCEL, "closes": "0"})
        self.assertEqual(problems, [], "\n".join(problems))
        reading = self.closes.get(5)
        self.assertIsNotNone(reading, "the close route left no live widget reading:\n%s" % self.blob)
        self.assertEqual((reading["outcome_closes"], reading["window_visible"]), ("0", "1"),
                         "the flow decided to stay and the live widget has to say the window is still open:"
                         " %r" % (reading,))

    def test_the_discard_branch_really_closes_the_window(self):
        problems = quit_problems("the discarded close (#6)", self.quits.get(6),
                                 state_of(self.proc, 6)["state_fields"],
                                 {"dirty": "1", "asked": "1", "branch": DISCARD, "closes": "1"})
        self.assertEqual(problems, [], "\n".join(problems))
        reading = self.closes.get(6)
        self.assertIsNotNone(reading, self.blob)
        self.assertEqual((reading["outcome_closes"], reading["window_visible"]), ("1", "0"),
                         "the flow decided to close and the live widget reading has to agree (the window is"
                         " really hidden): %r" % (reading,))

    def test_each_close_asked_exactly_once_and_asked_for_no_path(self):
        plan = [(5, 1, "one question for that close, and the cancel branch asks for no path"),
                (6, 1, "one question for that close, and the discard branch asks for no path")]
        problems = question_plan_problems("the close route", self.taken, plan, len(self.ANSWERS))
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(paths_asked(self.proc), [], self.blob)


class TheCleanCloseIsNeverAskedAboutTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = run_script_probe(*door_script(FIXTURE_MODEL).splitlines(),
                                    call("save_project", path=work("clean-close.project.json")),
                                    refused(call("close_window")))
        cls.blob = text_of(cls.proc)

    def test_the_reading_says_it_was_not_asked_and_the_window_really_closed(self):
        reading = quit_readings(self.proc).get(3)
        problems = quit_problems("the clean close (#3)", reading, state_of(self.proc, 3)["state_fields"],
                                 {"dirty": "0", "asked": "0", "branch": CLEAN, "closes": "1"})
        self.assertEqual(problems, [], "\n".join(problems))
        close = close_readings(self.proc).get(3)
        self.assertIsNotNone(close, self.blob)
        self.assertEqual((close["outcome_closes"], close["window_visible"]), ("1", "0"), close)


class TheSaveThatFailsKeepsTheWindowOpenTest(unittest.TestCase):

    MISSING_DIR = TMP + "/no-such-directory-anywhere"
    TARGET = MISSING_DIR + "/half.project.json"

    @classmethod
    def setUpClass(cls):
        cls.proc = run_script_probe(
            *door_script(FIXTURE_MODEL, FIXTURE_MOTION).splitlines(),
            *EDIT_OPS,
            refused(call("trigger_action", action=QUIT_ROW)),
            env={"MMDM_FILE_DIALOG_ANSWERS": SAVE + ";" + cls.TARGET})
        cls.blob = text_of(cls.proc)

    def test_the_run_is_a_named_refusal_and_names_the_path_it_judged(self):
        #   同上：脚本接住了这条拒绝，于是整跑的退出码报的是脚本自己的结论；判的是那句话点名了什么。
        self.assertEqual(self.proc.returncode, 0, self.blob)
        self.assertIn(self.TARGET, self.blob, self.blob)

    def test_the_window_does_not_close_and_nothing_is_written(self):
        reading = quit_readings(self.proc).get(5)
        problems = quit_problems("the save that failed (#5)", reading, state_of(self.proc, 5)["state_fields"],
                                 {"dirty": "1", "asked": "1", "branch": SAVE, "closes": "0"})
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertFalse(os.path.exists(absolute(self.TARGET)),
                         "the failed save left a file behind: %s" % self.TARGET)
        self.assertFalse(os.path.isdir(absolute(self.MISSING_DIR)),
                         "the save path created a directory on the user's behalf")
        self.assertEqual(state_of(self.proc, 5)["state_fields"]["dirty"], "1",
                         "the session has to stay dirty: nothing was saved")


_HEADLESS_REFUSAL_RUN = {}


def the_headless_refusal_run():
    if _HEADLESS_REFUSAL_RUN:
        return _HEADLESS_REFUSAL_RUN
    proc = run_script_probe(*door_script(FIXTURE_MODEL, FIXTURE_MOTION).splitlines(),
                            *EDIT_OPS,
                            refused(call("trigger_action", action=QUIT_ROW)),
                            call("edit_pose", component="pz", value=4))
    _HEADLESS_REFUSAL_RUN.update({
        "proc": proc,
        "blob": text_of(proc),
        "quits": quit_readings(proc),
        "taken": answers_taken(proc),
    })
    return _HEADLESS_REFUSAL_RUN


class TheHeadlessQuestionIsANamedRefusalTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.reading = the_headless_refusal_run()
        cls.proc = cls.reading["proc"]
        cls.blob = cls.reading["blob"]

    def test_the_run_names_the_one_it_did_not_hold(self):
        #   票 13 之后这一次跑跑的就是那个"报脚本自己得出的结论"的入口：脚本把这条拒绝接住了，所以它自己的
        #   结论是绿的（rc=0），而那一行还是把"这条调用没有跑成"及其理由点名印出来。
        self.assertEqual(self.proc.returncode, 0, self.blob)
        self.assertIn("[FAIL] window op 5 trigger_action action=%s" % QUIT_ROW, self.blob)

    def test_the_refusal_says_which_queue_is_missing_and_both_ways_to_drive_it(self):
        said = self.blob
        failed = re.findall(r"^\[FAIL\] (?P<name>[^ (]+)", said, re.M)
        self.assertIn("question", failed,
                      "the run did not report the question it could not ask as a failed check (%r): %s"
                      % (failed, fold(said)))
        for needle in ("$MMDM_FILE_DIALOG_ANSWERS", "not armed", "HEADLESS",
                       "QT_QPA_PLATFORM=windows", "NOT pretended to have cancelled"):
            self.assertIn(needle, said,
                          "the refusal does not say %r: a refusal has to name what is missing and how to"
                          " drive this path\n%s" % (needle, fold(said)))

    def test_the_reading_says_it_was_not_asked_and_the_window_stayed(self):
        problems = quit_problems("the quit with unsaved changes and nobody to ask (#5)",
                                 self.reading["quits"].get(5), state_of(self.proc, 5)["state_fields"],
                                 {"dirty": "1", "asked": "0", "branch": "-", "closes": "0"})
        self.assertEqual(problems, [], "\n".join(problems))
        after = state_of(self.proc, 6)
        self.assertEqual(after["ok"], "1",
                         "the op right after the refused quit did not run (%s): the window is gone or something"
                         " blocked this run (a modal exec() under a headless platform never returns)" % after)
        self.assertEqual(after["state_fields"]["has_session"], "1", after)

if __name__ == "__main__":
    unittest.main(verbosity=2)
