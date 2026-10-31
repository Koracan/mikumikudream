#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 18 的算子那一半：同一次会话里连问两次行模型，第二问一份都不拼；键是这几份模型自己的编辑版本。

这一支跑在没有窗口的宿主上（mmdm.exe --session start，不链 Qt）：行模型与会话自己那一格都是会话事实，
删掉窗口也成立。读数只有一格：相位账里 row_model 那一格的 calls（拼了几份行模型），外加 product 自己
交出的那一份文档。

判四件事：
一、同一条会话里连问两次：第一问拼一份，第二问一份都不拼（calls 长 0）。
二、换当前模型不是换版本：站到第二份模型上，一份都不拼，交回的文档逐字相同（这一版是会话的"这几份模型"，
   不是"选中站着的那一份"）。
三、任意一份模型自己的编辑版本动了，这一整版就作废：改完再问拼一份，文档真的变了；之后再问一次一份都不拼，
   交回的还是那一份字节（正控：键真的跟着这几份模型自己走）。
四、反证（改答案里的值）：把这一格的读数改成"拼了一份"，判定函数必红并点名判什么 / 期望什么 / 实际拿到什么。

判不了什么：
- 不判窗口里两块视图各问了几次（那要 GUI 侧的真控件读数）：这一支只判会话那一格。
- 不判拼一份行模型要多久（时长只进 bench）。
- 不判"以后新加的读者也走这一格"：键是人工列举的，漏一格不会有判据叫。
"""
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from door_support import door  # noqa: E402
from test_253_the_current_model_is_a_cell_that_already_exists import with_second_model  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402
from control_port_support import run_code  # noqa: E402

import tmp_root  # noqa: E402


def run_operator(port, name, params=None):
    named = "".join(", %s=%r" % (key, str(value)) for key, value in sorted((params or {}).items()))
    answer = run_code(port.port, "import mmdm\n"
                            "try:\n"
                            "    result['answer'] = mmdm.invoke_operator(%r%s)\n"
                            "except Exception as exc:\n"
                            "    code = getattr(exc, 'exit_code', 1)\n"
                            "    lines = list((getattr(exc, 'result', None) or {}).get('log') or [])\n"
                            "    result.update(ok=False, exit_code=code, refused=code == 2, log=lines, text=str(exc),\n"
                            "                  refusal=str(exc), exception=type(exc).__name__)\n" % (name, named))
    seen = answer.get("result") or {}
    if "answer" in seen:
        ran = dict(seen["answer"])
        ran["text"] = "\n".join(ran.get("log") or [])
        ran["exit_code"] = 0
        ran["refused"] = False
        return ran
    seen.setdefault("exit_code", 1)
    seen.setdefault("refused", False)
    if seen.get("log"):
        seen["text"] = "\n".join(seen["log"])
    seen.setdefault("text", answer.get("message") or "")
    return seen


TMP = tmp_root.tmp_dir("t355-one-row-model")
CLI = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
MODEL = "assets/fixtures/structure-groups.pmx"
MOTION = "assets/fixtures/structure-groups.vmd"
PAIR = "assets/fixtures/collision-pair.pmx"
PAIR_MOTION = "assets/fixtures/collision-pair.vmd"
PAIR_FRAME = 10
#: 相位账里那一格：一份行模型拼一次就长一格。
PHASE = "row_model"
CALLS = "calls"
#: 改第二份模型的那一笔：写一个它自己的键（平移）。
EDIT_COMPONENT = "py"
EDIT_VALUE = 1.25


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def work(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def run_cli(*argv):
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("the command line program %s is missing; add it with: mise run build" % CLI)
    env = dict(os.environ)
    for name in ("MMDM_ROW_MODEL_KEY_IS_THE_MERGED_VERSION", "MMDM_ROW_MODEL_EVERY_ASK_BUILDS"):
        env.pop(name, None)
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)


def a_two_model_project():
    """两模型工程：产品自己的 timeline_dump 存一份，再把第二段模型并进去（拼接只有一个实现）。"""
    one = work("one-model.project.json")
    two = work("two-model.project.json")
    proc = run_cli("timeline_dump", "--model", PAIR, "--motion", PAIR_MOTION, "--profile", "none",
                   "--scrub", str(PAIR_FRAME), "--output", work("one-model.json"), "--project-save", one)
    if proc.returncode != 0 or not os.path.isfile(one):
        raise AssertionError("the one-model project this module's setup needs cannot be built (%d): %s"
                             % (proc.returncode, fold(proc.stdout + proc.stderr)))
    with_second_model(one, two)
    return two


def ask(port, operator, **params):
    return run_operator(port, operator, params)


def builds(port):
    """相位账里"一共拼了几份行模型"：读一次相位，取那一格。"""
    answer = run_code(port.port, "import mmdm\nresult['answer'] = mmdm.execute_operator('phases')\n")
    block = ((answer.get("result") or {}).get("answer") or {}).get("data") or {}
    cell = block.get(PHASE) if isinstance(block, dict) else None
    if not isinstance(cell, dict) or not isinstance(cell.get(CALLS), int):
        raise AssertionError("the phase account carries no %r cell (%r): this criterion reads how many row models"
                             " one version assembled, and that count is that cell" % (PHASE, block))
    return int(cell[CALLS])


def the_rows(answer):
    data = answer.get("data")
    return data if isinstance(data, dict) else {}


def build_delta_problems(label, delta, expected, where):
    """一处读数的判定：这一格里拼了几份行模型。红里点名判什么 / 期望什么 / 实际拿到什么。"""
    if delta == expected:
        return []
    return ["%s: the row model was assembled %d time(s) across %s; %s (expected %d, got %d)"
            % (label, delta, where, BUILD_MEANING, expected, delta)]


BUILD_MEANING = ("one version of the session's models is assembled once, so a bracket that asks for the row"
                 " model while no model's own edit version moved assembles nothing")


class TheTwoAsksOfOneVersionBuildOnce(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.port = PortOnAHostWithNoWindow(label="t355-two-asks")
        if cls.port.port is None:
            raise AssertionError("the host with no window opened no control port at all")
        cls.opened = [ask(cls.port, name, **params) for name, params in door(MODEL, MOTION)]
        cls.before = builds(cls.port)
        cls.first = ask(cls.port, "row_model")
        cls.after_first = builds(cls.port)
        cls.second = ask(cls.port, "row_model")
        cls.after_second = builds(cls.port)

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    def test_the_premise_is_a_session_that_holds_one_model(self):
        for answer in self.opened:
            self.assertEqual(answer.get("exit_code"), 0,
                             "opening the fixtures on the host with no window did not run: %r"
                             % (answer.get("refusal"),))
        rows = the_rows(self.first).get("rows") or []
        self.assertGreaterEqual(len(rows), 2,
                                "the row model this bracket reads carries %d row(s): a session that holds a model"
                                " has its rows, and this criterion is about assembling them" % len(rows))

    def test_the_first_ask_assembles_one_and_the_second_none(self):
        first_delta = self.after_first - self.before
        second_delta = self.after_second - self.after_first
        print("[T355] A: one version: first ask assembled %d, second ask assembled %d" % (first_delta, second_delta))
        self.assertEqual(first_delta, 1,
                         "the first ask of this version assembled the row model %d time(s); a version the session"
                         " has not answered yet is one assembly" % first_delta)
        self.assertEqual(build_delta_problems("the second ask", second_delta, 0, "one version"), [])

    def test_the_second_ask_hands_over_the_same_document(self):
        first, second = the_rows(self.first), the_rows(self.second)
        self.assertTrue(first.get("rows"), "the first ask handed over no row at all: %r" % (first,))
        self.assertEqual(first, second,
                         "two asks of one version handed over two different documents: the second ask answered the"
                         " one this version already assembled, so it is the same bytes")

    def test_the_doctored_cell_is_red(self):
        """反证：把这一格换成"拼了一份"，判定函数必红并点名判什么 / 期望什么 / 实际拿到什么。"""
        problems = build_delta_problems("the doctored reading", 1, 0, "one version")
        self.assertTrue(problems, "a reading that says one version assembled the row model a second time was judged"
                                  " green: this criterion cannot tell a hit from an assembly")
        self.assertIn("expected 0, got 1", problems[0], problems[0])
        self.assertIn("assembled 1 time(s)", problems[0], problems[0])


class TheKeyIsTheSessionsModels(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.project = a_two_model_project()
        cls.port = PortOnAHostWithNoWindow(label="t355-the-key")
        if cls.port.port is None:
            raise AssertionError("the host with no window opened no control port at all")
        opened = ask(cls.port, "open_project", path=cls.project)
        if opened.get("exit_code") != 0:
            raise AssertionError("the two-model project this module's setup wrote did not open: %r"
                                 % (opened.get("refusal"),))
        cls.start = builds(cls.port)
        cls.first = ask(cls.port, "row_model")
        cls.after_the_first = builds(cls.port)
        cls.second_ask = ask(cls.port, "row_model")
        cls.after_the_second_ask = builds(cls.port)
        cls.onto_the_second = ask(cls.port, "select_bone", index=1, model="#2")
        cls.on_the_second = ask(cls.port, "row_model")
        cls.after_the_second = builds(cls.port)
        cls.edit = ask(cls.port, "edit_pose", component=EDIT_COMPONENT, value=EDIT_VALUE)
        cls.after_the_edit = ask(cls.port, "row_model")
        cls.after_the_edit_builds = builds(cls.port)
        cls.back_on_the_first = ask(cls.port, "select_bone", index=1, model="#1")
        cls.on_the_first_again = ask(cls.port, "row_model")
        cls.after_the_first_again = builds(cls.port)

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    def test_the_premise_is_a_session_that_holds_two_models(self):
        state = the_rows(ask(self.port, "state"))
        data = the_rows(self.first)
        print("[T355] B: %r model(s), model_order %r; the reading's top-level rows are %r"
              % (state.get("instances"), state.get("model_order"), data.get("roots")))
        self.assertEqual(state.get("instances"), 2,
                         "this session holds %r model(s): the two arms of the key need two" % (state.get("instances"),))
        self.assertEqual(data.get("roots"), ["camera:0", "model:0", "model:1"],
                         "the row model's top-level rows are %r, not the camera lane beside both models"
                         % (data.get("roots"),))
        self.assertIs(self.edit.get("ok"), True, "writing one key on the second model did not run: %r"
                                                 % (self.edit.get("refusal"),))

    def test_one_version_of_the_session_is_one_assembly(self):
        first = self.after_the_first - self.start
        second = self.after_the_second_ask - self.after_the_first
        print("[T355] C: assembled: the first ask %d, the second ask %d" % (first, second))
        self.assertEqual(first, 1, "the first ask of this version assembled the row model %d time(s), not 1" % first)
        self.assertEqual(build_delta_problems("the second ask", second, 0, "one version"), [])

    def test_moving_the_current_model_assembles_nothing_and_moves_no_row(self):
        moved = self.after_the_second - self.after_the_second_ask
        print("[T355] D: moving to model 1 assembled %d row model(s); the document is the same one %s"
              % (moved, the_rows(self.on_the_second) == the_rows(self.first)))
        self.assertEqual(build_delta_problems("moving to model 1", moved, 0, "a current-model switch"), [])
        self.assertEqual(the_rows(self.on_the_second), the_rows(self.first),
                         "the row model changed when the current model moved: it is the session's table of every"
                         " model, so the model the selection stands on is not its key")

    def test_an_edit_on_either_model_is_the_sessions_own_version(self):
        after_the_edit = self.after_the_edit_builds - self.after_the_second
        back = self.after_the_first_again - self.after_the_edit_builds
        print("[T355] E: after the edit on model 1 assembled %d; asked back on model 0 assembled %d; the edited"
              " document moved %s" % (after_the_edit, back,
                                      the_rows(self.after_the_edit) != the_rows(self.on_the_second)))
        self.assertEqual(after_the_edit, 1,
                         "an edit on model 1 assembled the session's row model %d time(s), not 1: that model's own"
                         " edit version moved, so the version of 'these models' moved" % after_the_edit)
        self.assertEqual(build_delta_problems("the same version asked again on model 0", back, 0,
                                              "one version after an edit"), [])
        self.assertNotEqual(the_rows(self.after_the_edit), the_rows(self.on_the_second),
                            "the edit on model 1 left the row model byte for byte what it was: then 'the session's"
                            " own version is what the key reads' would be judged on a value that never moved")

    def test_a_hit_hands_over_the_bytes_of_the_assembly(self):
        before = the_rows(self.first)
        after = the_rows(self.on_the_first_again)
        edited = the_rows(self.after_the_edit)
        print("[T355] F: rows %d, the document asked back on model 0 is the edited one %s"
              % (len(before.get("rows") or []), after == edited))
        self.assertTrue(before.get("rows"), "the row model carries no row at all: %r" % (before,))
        self.assertEqual(after, edited,
                         "the row model this version already assembled came back as a different document when it was"
                         " asked again: the hit has to be the same bytes")


if __name__ == "__main__":
    unittest.main(verbosity=2)
