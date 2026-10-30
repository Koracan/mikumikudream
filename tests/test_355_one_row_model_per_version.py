#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 18 的算子那一半：同一次会话里连问两次行模型，第二问一份都不拼；键是那一份模型自己的编辑版本。

这一支跑在没有窗口的宿主上（mmdm.exe --session start，不链 Qt）：行模型与会话自己那一格都是会话事实，
删掉窗口也成立。读数只有一格：相位账里 row_model 那一格的 calls（拼了几份行模型），外加 product 自己
交出的那一份文档。

判四件事：
一、同一条会话里连问两次：第一问拼一份，第二问一份都不拼（calls 长 0）。
二、键是那一份模型自己的编辑版本：站到第二份模型上改它，回来看第一份，一份都不拼；而改完之后站着
   那一份自己问，是要拼的（正控：键真的跟着那一份模型自己走）。
三、命中交回的文档与拼出来那一份逐字相同；被改的那一份文档真的变了（第二条的正控在这里）。
四、反证（改答案里的值）：把这一格的读数改成"拼了一份"，判定函数必红并点名判什么 / 期望什么 / 实际拿到什么。

判不了什么：
- 两个产品级注入（$MMDM_ROW_MODEL_KEY_IS_THE_MERGED_VERSION / $MMDM_ROW_MODEL_EVERY_ASK_BUILDS）的红在
  tests/test_356_the_two_views_share_one_row_model.py 上跑：无窗口的宿主把会话跑在一个分离的进程里，
  它的 stderr 没有人读（那一行 [WARN] ... TEST INJECTION ... 要在窗口进程的 stderr 上读），所以注入那两臂
  只能落在有窗口的宿主上。行为上的红与这一支的判定函数是同一条。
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

import tmp_root  # noqa: E402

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
    return port.ask_json({"op": "run_operator", "operator": operator, "context": "invoke", "params": params})


def builds(port):
    """相位账里"一共拼了几份行模型"：读一次相位，取那一格。"""
    block = port.ask_json({"op": "phases"}).get("phases") or {}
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


BUILD_MEANING = ("one version of one model is assembled once, so a bracket that asks for the row model of a"
                 " model whose own edit version did not move assembles nothing")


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


class TheKeyIsTheModelSOwnEditVersion(unittest.TestCase):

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
        cls.standing_on_the_first = ask(cls.port, "row_model")
        cls.after_the_first = builds(cls.port)
        cls.onto_the_second = ask(cls.port, "select_bone", index=1, model="#2")
        cls.on_the_second = ask(cls.port, "row_model")
        cls.after_the_second = builds(cls.port)
        cls.edit = ask(cls.port, "edit_pose", component=EDIT_COMPONENT, value=EDIT_VALUE)
        cls.on_the_second_after_the_edit = ask(cls.port, "row_model")
        cls.after_the_second_again = builds(cls.port)
        cls.back_on_the_first = ask(cls.port, "select_bone", index=1, model="#1")
        cls.standing_on_the_first_again = ask(cls.port, "row_model")
        cls.after_the_first_again = builds(cls.port)

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    def test_the_premise_is_a_session_that_holds_two_models(self):
        state = the_rows(ask(self.port, "state"))
        print("[T355] B: %r model(s), model_order %r; the two asks stand on model %r and %r"
              % (state.get("instances"), state.get("model_order"), the_rows(self.standing_on_the_first).get("model"),
                 the_rows(self.on_the_second).get("model")))
        self.assertEqual(state.get("instances"), 2,
                         "this session holds %r model(s): the two arms of the key need two" % (state.get("instances"),))
        self.assertEqual(the_rows(self.standing_on_the_first).get("model"), 0,
                         "the row model the first ask handed over renders model %r"
                         % (the_rows(self.standing_on_the_first).get("model"),))
        self.assertEqual(the_rows(self.on_the_second).get("model"), 1,
                         "the row model asked on the second model renders model %r (the select_bone call named it): %r"
                         % (the_rows(self.on_the_second).get("model"), self.onto_the_second.get("refusal")))
        self.assertIs(self.edit.get("ok"), True, "writing one key on the second model did not run: %r"
                                                 % (self.edit.get("refusal"),))

    def test_each_model_s_own_version_is_what_the_key_reads(self):
        first = self.after_the_first - self.start
        second = self.after_the_second - self.after_the_first
        again = self.after_the_second_again - self.after_the_second
        back = self.after_the_first_again - self.after_the_second_again
        print("[T355] C: assembled: model 0 %d, model 1 %d, model 1 after the edit %d, model 0 again %d"
              % (first, second, again, back))
        self.assertEqual(first, 1, "the first ask on model 0 assembled %d row model(s), not 1" % first)
        self.assertEqual(second, 1,
                         "moving to model 1 assembled its row model %d time(s): it had not been assembled in this"
                         " version" % second)
        self.assertEqual(again, 1,
                         "after an edit that named model 1, asking for its row model assembled it %d time(s): that"
                         " model's own edit version moved, so the row model it stands on did (%r)"
                         % (again, the_rows(self.on_the_second_after_the_edit).get("model")))
        self.assertEqual(build_delta_problems("model 0 after an edit that named model 1", back, 0, "another model's"
                                              " edit"), [])

    def test_a_hit_hands_over_the_bytes_of_the_assembly_and_the_edit_really_moved_one(self):
        before = the_rows(self.standing_on_the_first)
        after = the_rows(self.standing_on_the_first_again)
        edited_before = the_rows(self.on_the_second)
        edited_after = the_rows(self.on_the_second_after_the_edit)
        print("[T355] D: model 0 rows %d, the hit is the same document %s; model 1's document moved %s"
              % (len(after.get("rows") or []), after == before, edited_after != edited_before))
        self.assertTrue(before.get("rows"), "model 0's row model carries no row at all: %r" % (before,))
        self.assertEqual(before, after,
                         "the row model this version already assembled for model 0 came back as a different"
                         " document after an edit that named model 1: the hit has to be the same bytes")
        self.assertNotEqual(edited_before, edited_after,
                            "the edit that named model 1 left its row model byte for byte what it was: then 'model 1's"
                            " own version is what the key reads' would be judged on a value that never moved")


if __name__ == "__main__":
    unittest.main(verbosity=2)
