#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from test_59_window_wiring import (  # noqa: E402
    menu_rows, run_probe, steps, text_of,
)

import hashing  # noqa: E402

import tmp_root  # noqa: E402

FIXTURE_MODEL = "assets/fixtures/single-joint-pendulum.pmx"
FIXTURE_MOTION = "assets/fixtures/single-joint-pendulum.vmd"
PIVOT_BONE = 1
EDIT_OPS = ("select:%d" % PIVOT_BONE, "pose:pz:2")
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
    proc = run_probe(
            "open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
            "trigger:" + QUIT_ROW,
            *EDIT_OPS,
            "trigger:" + QUIT_ROW,
            "trigger:" + QUIT_ROW,
            "pose:pz:3",
            "trigger:" + QUIT_ROW,
            "trigger:" + QUIT_ROW,
            "trigger:" + SAVE_ROW,
            "trigger:" + QUIT_ROW,
            "open-motion:",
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

    def test_the_run_is_green(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)
        self.assertNotIn("[FAIL]", self.blob)

    def test_the_menu_row_names_the_entry_the_save_branch_lands_on(self):
        self.assertIn(SAVE_ROW, self.menu, self.blob)
        target = self.menu[SAVE_ROW]["target"]
        self.assertTrue(target, self.menu[SAVE_ROW])
        problems = landed_problems("the save branch of the quit flow", self.quits.get(5), target)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_nothing_unsaved_is_never_asked_about_and_the_three_branches_go_where_they_belong(self):
        problems = []
        problems += quit_problems("the clean quit (#2)", self.quits.get(2),
                                  state_of(self.proc, 2)["state_fields"],
                                  {"dirty": "0", "asked": "0", "branch": CLEAN, "closes": "1"})
        problems += quit_problems("the quit with unsaved changes (#5)", self.quits.get(5),
                                  state_of(self.proc, 5)["state_fields"],
                                  {"dirty": "1", "asked": "1", "branch": SAVE, "closes": "1",
                                   "after_dirty": "0"})
        problems += quit_problems("the quit right after that save (#6)", self.quits.get(6),
                                  state_of(self.proc, 6)["state_fields"],
                                  {"dirty": "0", "asked": "0", "branch": CLEAN, "closes": "1"})
        problems += quit_problems("the discard branch (#8)", self.quits.get(8),
                                  state_of(self.proc, 8)["state_fields"],
                                  {"dirty": "1", "asked": "1", "branch": DISCARD, "closes": "1"})
        problems += quit_problems("the cancel branch (#9)", self.quits.get(9),
                                  state_of(self.proc, 9)["state_fields"],
                                  {"dirty": "1", "asked": "1", "branch": CANCEL, "closes": "0"})
        problems += quit_problems("the clean quit (#11)", self.quits.get(11),
                                  state_of(self.proc, 11)["state_fields"],
                                  {"dirty": "0", "asked": "0", "branch": CLEAN, "closes": "1"})
        problems += choice_problems("the menu path", self.taken, self.quits)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_answers_taken_are_exactly_the_planned_ones(self):
        plan = [(2, 0, "there is nothing unsaved: nothing may be asked about"),
                (5, 2, "one question (the three branches) plus the one path the save branch asks for while"
                       " the session has no landing place yet"),
                (6, 0, "the save just moved the save point forward: nothing is unsaved any more"),
                (8, 1, "one question, and the discard branch asks for no path"),
                (9, 1, "one question, and the cancel branch asks for no path"),
                (10, 0, "the menu row of that same script asks for no path either: the session has one by now"),
                (11, 0, "nothing unsaved again: nothing may be asked about"),
                (12, 1, "the closing op takes the last answer of the queue")]
        problems = question_plan_problems("the menu path", self.taken, plan, self.reading["answers"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_save_script_asks_for_a_path_only_while_the_session_has_none(self):
        asked = [entry for entry in paths_asked(self.proc) if entry["kind"] == "save-project"]
        self.assertEqual([entry["op"] for entry in asked], [5],
                         "the save step asked for a path %d time(s) (%r); it has to ask on the first save"
                         " (the session has no landing place yet) and never again after that: %s"
                         % (len(asked), [entry["op"] for entry in asked], self.blob))
        self.assertEqual(asked[0]["kind"], "save-project", asked[0])
        self.assertEqual(asked[0]["source"], "queue", asked[0])
        self.assertEqual(asked[0]["path"], self.SAVED, asked[0])
        self.assertTrue(os.path.isfile(absolute(self.SAVED)), self.blob)
        self.assertNotEqual(self.saved_sha256, "", self.blob)
        for index in (5, 6, 10, 11):
            self.assertEqual(state_of(self.proc, index)["state_fields"]["project"], self.SAVED,
                             state_of(self.proc, index)["raw"])

    def test_the_discard_and_cancel_branches_touch_neither_the_file_nor_the_session(self):
        self.assertEqual(sha256_of(self.SAVED), self.saved_sha256, self.blob)

    def test_the_save_point_moves_where_it_should_and_nowhere_else(self):
        readings = [
            ("the state right after the model and motion load (#1)",
             state_of(self.proc, 1)["state_fields"]["dirty"], "0",
             "装载之后不算脏：存盘点就记在装载完成那一刻"),
            ("the state right after the save branch (#5)", state_of(self.proc, 5)["state_fields"]["dirty"],
             "0", "存盘成功之后不算脏：存盘点跟着那次成功的存盘走"),
            ("the state right after the edit (#4)", state_of(self.proc, 4)["state_fields"]["dirty"],
             "1", "改动之后算脏：编辑数据比存盘点更靠后了"),
            ("the state right after the menu row saved again (#10)",
             state_of(self.proc, 10)["state_fields"]["dirty"], "0",
             "那一条脚本存回原处之后同样不算脏（存盘点只有一处记号）"),
            ("the state right after the cancel branch (#9)", state_of(self.proc, 9)["state_fields"]["dirty"],
             "1", "取消什么都没做：会话照旧算脏"),
        ]
        problems = save_point_problems("the menu path", readings)
        self.assertEqual(problems, [], "\n".join(problems))


class TheClosePathTest(unittest.TestCase):

    ANSWERS = (CANCEL, DISCARD)

    @classmethod
    def setUpClass(cls):
        cls.proc = run_probe(
            "open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
            *EDIT_OPS,
            "close-window",
            "close-window",
            env={"MMDM_FILE_DIALOG_ANSWERS": ";".join(cls.ANSWERS)})
        cls.blob = text_of(cls.proc)
        cls.quits = quit_readings(cls.proc)
        cls.closes = close_readings(cls.proc)
        cls.taken = answers_taken(cls.proc)

    def test_the_run_is_green(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)
        self.assertNotIn("[FAIL]", self.blob)

    def test_the_close_route_asks_once_and_the_cancelled_close_leaves_the_window_open(self):
        problems = quit_problems("the cancelled close (#4)", self.quits.get(4),
                                 state_of(self.proc, 4)["state_fields"],
                                 {"dirty": "1", "asked": "1", "branch": CANCEL, "closes": "0"})
        self.assertEqual(problems, [], "\n".join(problems))
        reading = self.closes.get(4)
        self.assertIsNotNone(reading, "the close route left no live widget reading:\n%s" % self.blob)
        self.assertEqual((reading["outcome_closes"], reading["window_visible"]), ("0", "1"),
                         "the flow decided to stay and the live widget has to say the window is still open:"
                         " %r" % (reading,))

    def test_the_discard_branch_really_closes_the_window(self):
        problems = quit_problems("the discarded close (#5)", self.quits.get(5),
                                 state_of(self.proc, 5)["state_fields"],
                                 {"dirty": "1", "asked": "1", "branch": DISCARD, "closes": "1"})
        self.assertEqual(problems, [], "\n".join(problems))
        reading = self.closes.get(5)
        self.assertIsNotNone(reading, self.blob)
        self.assertEqual((reading["outcome_closes"], reading["window_visible"]), ("1", "0"),
                         "the flow decided to close and the live widget reading has to agree (the window is"
                         " really hidden): %r" % (reading,))

    def test_each_close_asked_exactly_once_and_asked_for_no_path(self):
        plan = [(4, 1, "one question for that close, and the cancel branch asks for no path"),
                (5, 1, "one question for that close, and the discard branch asks for no path")]
        problems = question_plan_problems("the close route", self.taken, plan, len(self.ANSWERS))
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(paths_asked(self.proc), [], self.blob)


class TheCleanCloseIsNeverAskedAboutTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = run_probe("open-model:" + FIXTURE_MODEL, "close-window")
        cls.blob = text_of(cls.proc)

    def test_the_run_is_green_with_an_unarmed_answer_queue(self):
        self.assertEqual(self.proc.returncode, 0,
                         "closing a window that has nothing unsaved must not ask anything (with no answer"
                         " queue armed, asking is a named refusal):\n%s" % self.blob)
        self.assertNotIn("[FAIL]", self.blob)

    def test_the_reading_says_it_was_not_asked_and_the_window_really_closed(self):
        reading = quit_readings(self.proc).get(1)
        problems = quit_problems("the clean close (#1)", reading, state_of(self.proc, 1)["state_fields"],
                                 {"dirty": "0", "asked": "0", "branch": CLEAN, "closes": "1"})
        self.assertEqual(problems, [], "\n".join(problems))
        close = close_readings(self.proc).get(1)
        self.assertIsNotNone(close, self.blob)
        self.assertEqual((close["outcome_closes"], close["window_visible"]), ("1", "0"), close)


class TheSaveThatFailsKeepsTheWindowOpenTest(unittest.TestCase):

    MISSING_DIR = TMP + "/no-such-directory-anywhere"
    TARGET = MISSING_DIR + "/half.project.json"

    @classmethod
    def setUpClass(cls):
        cls.proc = run_probe(
            "open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
            *EDIT_OPS,
            "trigger:" + QUIT_ROW,
            env={"MMDM_FILE_DIALOG_ANSWERS": SAVE + ";" + cls.TARGET})
        cls.blob = text_of(cls.proc)

    def test_the_run_is_a_named_refusal_and_names_the_path_it_judged(self):
        self.assertNotEqual(self.proc.returncode, 0, self.blob)
        self.assertIn(self.TARGET, self.blob, self.blob)

    def test_the_window_does_not_close_and_nothing_is_written(self):
        reading = quit_readings(self.proc).get(4)
        problems = quit_problems("the save that failed (#4)", reading, state_of(self.proc, 4)["state_fields"],
                                 {"dirty": "1", "asked": "1", "branch": SAVE, "closes": "0"})
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertFalse(os.path.exists(absolute(self.TARGET)),
                         "the failed save left a file behind: %s" % self.TARGET)
        self.assertFalse(os.path.isdir(absolute(self.MISSING_DIR)),
                         "the save path created a directory on the user's behalf")
        self.assertEqual(state_of(self.proc, 4)["state_fields"]["dirty"], "1",
                         "the session has to stay dirty: nothing was saved")


class TheCounterProofTest(unittest.TestCase):

    def menu_target(self, proc):
        return menu_rows(proc)[SAVE_ROW]["target"]

    def test_dropping_the_question_turns_that_criterion_red_and_names_the_cell(self):
        proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION, *EDIT_OPS,
                         "trigger:" + QUIT_ROW, env={"MMDM_QUIT_PROMPT": "off"})
        blob = text_of(proc)
        print("[T130] $MMDM_QUIT_PROMPT=off -> %s" % fold(blob, 700))
        reading = quit_readings(proc).get(4)
        self.assertIsNotNone(reading, blob)
        self.assertEqual(reading["dirty"], "1", blob)
        problems = quit_problems("the quit with unsaved changes ($MMDM_QUIT_PROMPT=off)", reading,
                                 state_of(proc, 4)["state_fields"],
                                 {"dirty": "1", "asked": "1", "branch": SAVE, "closes": "1"})
        self.assertTrue(problems, "the question was dropped on purpose and the criterion is still green"
                                  " => it cannot tell 'it asks once' from 'it never asks'")
        joined = "\n".join(problems)
        self.assertIn("asked", joined, "when it goes red it has to name the cell that moved: %s" % joined)

    def test_a_save_point_that_is_always_clean_turns_both_criteria_red_and_names_the_cell(self):
        proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION, *EDIT_OPS,
                         "trigger:" + QUIT_ROW, env={"MMDM_SESSION_DIRTY": "off"})
        blob = text_of(proc)
        print("[T130] $MMDM_SESSION_DIRTY=off -> %s" % fold(blob, 700))
        after_edit = state_of(proc, 3)["state_fields"]
        problems = save_point_problems("the save point ($MMDM_SESSION_DIRTY=off)",
                                       [("the state right after an edit", after_edit["dirty"], "1",
                                         "改动之后算脏：编辑数据比存盘点更靠后了")])
        self.assertTrue(problems, "the save point was folded to 'always clean' and the criterion is still green"
                                  " => the three rules of this ticket are not judged")
        self.assertIn("dirty", "\n".join(problems))
        reading = quit_readings(proc).get(4)
        self.assertIsNotNone(reading, blob)
        self.assertEqual(reading["asked"], "0",
                         "with that cell folded to 'always clean' the quit has to stop asking (that is the"
                         " dangerous direction this counter-proof stands for): %r" % (reading,))
        asked_problems = quit_problems("the quit ($MMDM_SESSION_DIRTY=off)", reading, after_edit,
                                       {"dirty": "1", "asked": "1", "branch": SAVE, "closes": "1"})
        self.assertTrue(asked_problems, blob)
        self.assertIn("asked", "\n".join(asked_problems))

    def test_a_save_point_that_is_always_dirty_turns_the_load_rule_red(self):
        proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                         "trigger:" + QUIT_ROW,
                         env={"MMDM_SESSION_DIRTY": "on", "MMDM_FILE_DIALOG_ANSWERS": DISCARD})
        blob = text_of(proc)
        print("[T130] $MMDM_SESSION_DIRTY=on -> %s" % fold(blob, 700))
        after_load = state_of(proc, 1)["state_fields"]
        problems = save_point_problems("the save point ($MMDM_SESSION_DIRTY=on)",
                                       [("the state right after the load", after_load["dirty"], "0",
                                         "装载之后不算脏：存盘点就记在装载完成那一刻")])
        self.assertTrue(problems, "the save point was folded to 'always dirty' and the criterion is still green")
        self.assertIn("dirty", "\n".join(problems))
        reading = quit_readings(proc).get(2)
        self.assertIsNotNone(reading, blob)
        self.assertEqual(reading["asked"], "1", reading)


class QuitReadingCanGoRedTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.reading = the_menu_path_run()
        cls.proc = cls.reading["proc"]
        cls.quits = cls.reading["quits"]
        cls.menu_target = cls.reading["menu"][SAVE_ROW]["target"]

    def doctored(self, reading, **changes):
        out = dict(reading)
        out.update(changes)
        return out

    def test_the_control_arm_is_silent(self):
        reading = self.quits[9]
        self.assertEqual(quit_problems("the control arm (#9)", reading,
                                       state_of(self.proc, 9)["state_fields"],
                                       {"dirty": "1", "asked": "1", "branch": CANCEL, "closes": "0"}), [])
        self.assertEqual(landed_problems("the control arm (#5)", self.quits[5], self.menu_target), [])

    def test_folding_the_asked_cell_away_turns_it_red_and_names_it(self):
        problems = quit_problems("a quit that never asked", self.doctored(self.quits[8], asked="0"),
                                 state_of(self.proc, 8)["state_fields"],
                                 {"dirty": "1", "asked": "1", "branch": DISCARD, "closes": "1"})
        self.assertTrue(problems, "a quit that silently stopped asking stayed green")
        self.assertIn("asked", "\n".join(problems))

    def test_swapping_the_branch_turns_it_red_and_names_it(self):
        problems = quit_problems("a quit whose branch moved", self.doctored(self.quits[8], branch=CANCEL),
                                 state_of(self.proc, 8)["state_fields"],
                                 {"dirty": "1", "asked": "1", "branch": DISCARD, "closes": "1"})
        self.assertTrue(problems, "the branch cell was swapped and the criterion stayed green")
        self.assertIn("branch", "\n".join(problems))

    def test_a_landing_on_another_entry_turns_it_red_and_names_both_entries(self):
        problems = landed_problems("a landing on a second script",
                                   self.doctored(self.quits[5], landed="script:save_the_project"),
                                   self.menu_target)
        self.assertTrue(problems, "the second entrance was not caught by the criterion")
        joined = "\n".join(problems)
        self.assertIn("save_the_project", joined)
        self.assertIn(self.menu_target, joined)

    def test_a_save_point_read_wrong_turns_that_criterion_red_and_names_it(self):
        problems = save_point_problems("a save point read wrong",
                                       [("the state right after an edit",
                                         state_of(self.proc, 4)["state_fields"]["dirty"], "0",
                                         "改动之后算脏")])
        self.assertTrue(problems, "a save point read the other way round stayed green")
        self.assertIn("dirty", "\n".join(problems))


# 有真窗口那一条离屏下走不到，所以模态可达性只能判结构

FILES_OF_THIS_CLAIM = ("src/gui/session_executor.cpp", "src/gui/file_dialogs.cpp")
PLATFORM_COMPARISON = re.compile(r"platformName\(\)\s*(==|!=)")
SOURCE_OF_TRUTH = "src/gui/session_executor.cpp"
PREDICATE_SIGNATURE = "bool has_a_real_window()"
QUESTION_ROUTE = "src/gui/file_dialogs.cpp"
QUESTION_SIGNATURE = "ChoiceAnswer ask_a_question(const std::string &question,"
QUESTION_GUARD = "if (!has_a_real_window()) {"
GUI_SUFFIXES = (".cpp", ".h")


def without_comments(text):
    from test_82_i18n_catalog import strip_comments
    return strip_comments(text)


def function_body(text, signature):
    start = text.find(signature)
    if start < 0:
        return None
    end = text.find("\n}", start)
    if end < 0:
        return None
    return text.count("\n", 0, start) + 1, text[start:end]


def gui_source_files(root):
    found = []
    for base, _dirs, names in os.walk(os.path.join(root, "src", "gui")):
        for name in sorted(names):
            if name.endswith(GUI_SUFFIXES):
                found.append(os.path.relpath(os.path.join(base, name), root).replace(os.sep, "/"))
    return sorted(found)


def reachability_problems(root, texts=None):
    def text_of(rel):
        if texts is not None and rel in texts:
            return texts[rel]
        with open(os.path.join(root, rel.replace("/", os.sep)), encoding="utf-8", errors="replace") as handle:
            return handle.read()

    problems = []
    sources = {rel: without_comments(text_of(rel)) for rel in gui_source_files(root)}
    sources[SOURCE_OF_TRUTH] = without_comments(text_of(SOURCE_OF_TRUTH))
    sources[QUESTION_ROUTE] = without_comments(text_of(QUESTION_ROUTE))
    predicate = function_body(sources[SOURCE_OF_TRUTH], PREDICATE_SIGNATURE)
    if predicate is None:
        return ["%s: the one source of truth %r is gone: nothing says what a real window is"
                % (SOURCE_OF_TRUTH, PREDICATE_SIGNATURE)]
    predicate_line, predicate_body = predicate
    hits = []
    for rel in FILES_OF_THIS_CLAIM:
        for number, line in enumerate(sources[rel].splitlines(), 1):
            if PLATFORM_COMPARISON.search(line):
                hits.append((rel, number))
    inside = [(rel, number) for rel, number in hits
              if rel == SOURCE_OF_TRUTH
              and predicate_line <= number <= predicate_line + predicate_body.count("\n")]
    if not inside:
        problems.append("nothing in the files of this claim compares the platform name any more (hits: %r): %s"
                        " has stopped"
                        " saying what it means, so 'there is a real window' can be true where nobody can click"
                        % (hits, PREDICATE_SIGNATURE))
    for rel, number in hits:
        if (rel, number) not in inside:
            problems.append("%s:%d compares the platform name outside %s: 'is there a real window' would then be"
                            " spelled twice" % (rel, number, PREDICATE_SIGNATURE))
    if "offscreen" not in predicate_body:
        problems.append("%s: %s no longer names the headless platform" % (SOURCE_OF_TRUTH, PREDICATE_SIGNATURE))

    route = function_body(sources[QUESTION_ROUTE], QUESTION_SIGNATURE)
    if route is None:
        return problems + ["%s: the question route %r is gone" % (QUESTION_ROUTE, QUESTION_SIGNATURE)]
    _route_line, route_body = route
    guard_at = route_body.find(QUESTION_GUARD)
    reads = route_body.count("has_a_real_window()")
    if reads != 1:
        problems.append("%s: the question route reads has_a_real_window() %d time(s), expected exactly one guard"
                        % (QUESTION_ROUTE, reads))
    if guard_at < 0:
        problems.append("%s: the question route no longer guards the modal branch with %r - a modal question"
                        " could then be opened where nobody can click it" % (QUESTION_ROUTE, QUESTION_GUARD))
        return problems
    question_at = route_body.find("QMessageBox")
    if question_at < 0:
        problems.append("%s: the question route never builds a QMessageBox (the real window's own question is"
                        " gone)" % QUESTION_ROUTE)
    elif question_at < guard_at:
        problems.append("%s: the modal question is built BEFORE the %s guard, so it also runs where nobody can"
                        " click it" % (QUESTION_ROUTE, QUESTION_GUARD))
    else_at = route_body.find("} else {", guard_at)
    headless = route_body[guard_at:else_at if else_at > guard_at else len(route_body)]
    if "[FAIL]" not in headless:
        problems.append("%s: the no-real-window branch of the question route is not a NAMED refusal"
                        % QUESTION_ROUTE)
    return problems


def patched(text, old, new):
    assert old in text, "the counter-proof anchor is not in the file any more: %r" % old
    return text.replace(old, new, 1)


def read_source(rel):
    with open(os.path.join(ROOT, rel.replace("/", os.sep)), encoding="utf-8", errors="replace") as handle:
        return handle.read()


_HEADLESS_REFUSAL_RUN = {}


def the_headless_refusal_run():
    if _HEADLESS_REFUSAL_RUN:
        return _HEADLESS_REFUSAL_RUN
    proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                     *EDIT_OPS,
                     "trigger:" + QUIT_ROW,
                     "pose:pz:4")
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
        self.assertEqual(self.proc.returncode, 1, self.blob)
        self.assertIn("[FAIL] window op 4 trigger:%s" % QUIT_ROW, self.blob)
        self.assertIn("named a refusal", self.blob)

    def test_the_refusal_says_which_queue_is_missing_and_both_ways_to_drive_it(self):
        said = self.blob
        self.assertIn("[FAIL] question (Save before quitting?)", said)
        for needle in ("$MMDM_FILE_DIALOG_ANSWERS", "not armed", "HEADLESS",
                       "QT_QPA_PLATFORM=windows", "NOT pretended to have cancelled"):
            self.assertIn(needle, said,
                          "the refusal does not say %r: a refusal has to name what is missing and how to"
                          " drive this path\n%s" % (needle, fold(said)))

    def test_the_reading_says_it_was_not_asked_and_the_window_stayed(self):
        problems = quit_problems("the quit with unsaved changes and nobody to ask (#4)",
                                 self.reading["quits"].get(4), state_of(self.proc, 4)["state_fields"],
                                 {"dirty": "1", "asked": "0", "branch": "-", "closes": "0"})
        self.assertEqual(problems, [], "\n".join(problems))
        after = state_of(self.proc, 5)
        self.assertEqual(after["ok"], "1",
                         "the op right after the refused quit did not run (%s): the window is gone or something"
                         " blocked this run (a modal exec() under a headless platform never returns)" % after)
        self.assertEqual(after["state_fields"]["has_session"], "1", after)

    def test_the_queue_was_never_touched(self):
        self.assertEqual(self.reading["taken"], [],
                         "the question took an answer out of an unarmed queue: %r" % (self.reading["taken"],))
        self.assertNotIn("[DIALOG]", self.blob)
        self.assertNotIn("[INFO] answer injection", self.blob)

    def test_pretending_the_person_cancelled_turns_that_criterion_red_and_names_it(self):
        reading = dict(self.reading["quits"][4])
        reading["branch"] = CANCEL
        problems = quit_problems("the same run, pretending the person cancelled", reading,
                                 state_of(self.proc, 5)["state_fields"],
                                 {"dirty": "1", "asked": "0", "branch": "-", "closes": "0"})
        self.assertTrue(problems, "the refusal read as 'the person cancelled' stayed green")
        self.assertIn("branch", "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
