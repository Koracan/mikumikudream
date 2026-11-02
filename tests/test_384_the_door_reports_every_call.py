#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""每一次算子调用都被口说给监听者：调用次数、嵌套深度、判词、作用域收尾，一条不少。

判的只有产品自报的读数（一支器械 exe 在口的监听者列表上挂临时监听者，行形见
tests/instrument_self_report.py 的 DOOR 行）：这个监听者收到几次调用、最深到第几层、其中几次跑成、
几次被拒绝、几次是未知算子，作用域收尾说了几次与那一段里有几次调用、那一段里有没有人写过会话，
以及注册表里那几条探针算式自己的实现真的跑过几次。不读源码文本，不取任何钟，不睡。

读数从哪儿来
------------
tests/test_384_every_call_reaches_the_door.cpp 往注册表里装四条探针算子（一条只读、一条在它自己的实现里
再调一条、一条改会话、一条被监听者点名），并按场景挂监听者：一次普通调用、一次嵌套调用、一次参数不对的
调用、一次不存在的算子、两个监听者同时在场、一次会写会话的调用、一个抛异常的监听者、一个在回调里再进
口的监听者。每个监听者每个场景自报一行。

判什么
------
一，普通调用：监听者收到 1 次事件，深度 1，判词是 Ran，实现真的跑过 1 次。
二，嵌套调用：最外层实现里再调两次，监听者收到 3 次事件，最深 2 层，实现跑过 3 次 —— 每一次调用都被
   观察到了，一条也没漏。
三，被拒绝的调用（参数不对）与未知算子：各自让监听者收到一次事件，带深度与判词（事件里那份拒绝与调用者
   拿到的那一份逐字相同），实现一次也没跑。
四，作用域收尾：最外层那一次收尾说 1 次（嵌套那两次不收），它报的调用次数就是这一段里的事件数；那一段里
   有人写过会话的那一格随答案来。
五，两个监听者同时在场，两人收到的是同一件事。
六，监听者抛异常：调用把异常放出来，口里那一格回到 0，下一个调用照常被观察（深度 1、实现跑过）。
七，在监听者里再进口：那一次是被点名的拒绝（点的是它叫的那条算子的名），那条实现一次也没跑。
八，一段脚本（两条调用开在同一个最外层作用域里）：那一段只收尾一次，里面那两条各报一次调用；写着会话的那一条
   开了它自己那一层撤销手势、只读的那一条不开，而这一段收尾时会话被告知一次（由会话自己决定怎么重算派生格）。

为什么它仍然绿（产品换一种同样正确的写法）
------------------------------------------
一、二、三、五、六、七只判"报了几次、第几层、哪一格判词"，不判事件怎么传（虚函数、函数表、一份列表都行），
也不判口的内部形状。四只判收尾报了几次与它自己数的调用数。
事件里那两个世代号只判"是会话那一份"（器械那份会话报 7），不判它记在哪一格。

判不了什么
----------
- 监听者注册与注销的线程：同线程、不加锁这一条没有任何一格读数，它由调用点保证。
- 实现私有、只有口能执行：这一条由编译器保证（私有成员 + friend），按判据决定不写判据。
- 事件里耗时的真实性：那一格不进判据（判据不读负载，也不取钟）。
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import instrument_self_report as instrument  # noqa: E402

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
UNIT = os.path.join(BUILD, "the_door_reports_every_call_test.exe")
UNIT_HINT = ("build first (or set MMDM_BUILD): the target is the_door_reports_every_call_test, declared in"
             " src/operators/CMakeLists.txt")

#  器械那份会话报的世代号：事件里那两个数必须是它，不是口自己数出来的。
GENERATION = 7

#  每个场景里每个监听者该读到的那几格。键是场景名，值是 (第几个监听者, 那一行的格)。
SCENES = {
    "plain": [(1, dict(calls=1, deepest=1, ran=1, refused=0, unknown=0, scope_closed=1, scope_calls=1,
                       scope_wrote=0, implementations=1, status="Ran", refusal_agrees=1, depth_after=0,
                       recovered=0, reentry_refused=0, generation_before=GENERATION,
                       generation_after=GENERATION))],
    "nested": [(1, dict(calls=3, deepest=2, ran=3, refused=0, unknown=0, scope_closed=1, scope_calls=3,
                        scope_wrote=0, implementations=3, status="Ran", refusal_agrees=1, depth_after=0,
                        recovered=0, reentry_refused=0, generation_before=GENERATION,
                        generation_after=GENERATION))],
    "rejected": [(1, dict(calls=1, deepest=1, ran=0, refused=1, unknown=0, scope_closed=1, scope_calls=1,
                          scope_wrote=0, implementations=0, status="InvalidParams", refusal_agrees=1,
                          depth_after=0, recovered=0, reentry_refused=0, generation_before=GENERATION,
                          generation_after=GENERATION))],
    "unknown": [(1, dict(calls=1, deepest=1, ran=0, refused=0, unknown=1, scope_closed=1, scope_calls=1,
                         scope_wrote=0, implementations=0, status="UnknownOperator", refusal_agrees=1,
                         depth_after=0, recovered=0, reentry_refused=0, generation_before=GENERATION,
                         generation_after=GENERATION))],
    "two": [(1, dict(calls=1, deepest=1, ran=1, refused=0, unknown=0, scope_closed=1, scope_calls=1,
                     scope_wrote=0, implementations=1, status="Ran", refusal_agrees=1, depth_after=0,
                     recovered=0, reentry_refused=0, generation_before=GENERATION,
                     generation_after=GENERATION)),
            (2, dict(calls=1, deepest=1, ran=1, refused=0, unknown=0, scope_closed=1, scope_calls=1,
                     scope_wrote=0, implementations=1, status="Ran", refusal_agrees=1, depth_after=0,
                     recovered=0, reentry_refused=0, generation_before=GENERATION,
                     generation_after=GENERATION))],
    "written": [(1, dict(calls=1, deepest=1, ran=1, refused=0, unknown=0, scope_closed=1, scope_calls=1,
                         scope_wrote=1, implementations=1, status="Ran", refusal_agrees=1, depth_after=0,
                         recovered=0, reentry_refused=0, generation_before=GENERATION,
                         generation_after=GENERATION))],
    #  一段脚本：两条调用开在同一个最外层作用域里。那一段只收尾一次，里面那两条都不算新的一段；写着会话的
    #  那一条开了它自己那一层撤销手势，只读的那一条不开，而这一段收尾时会话被告知一次。
    "script": [(1, dict(calls=2, deepest=2, ran=2, refused=0, unknown=0, scope_closed=1, scope_calls=2,
                        scope_wrote=1, scope_one_call=0, scope_writing_half=1, implementations=2, status="Ran",
                        refusal_agrees=1, depth_after=0, recovered=0, reentry_refused=0,
                        generation_before=GENERATION, generation_after=GENERATION, gestures=1,
                        scopes_told=1))],
    #  一个监听者抛了异常（它那一行只数到抛出之前那一次），之后换一个监听者：口已经复原，下一个调用照常。
    "throwing": [(1, dict(calls=1, deepest=1, ran=1, refused=0, unknown=0, scope_closed=0, scope_calls=0,
                          scope_wrote=0, implementations=2, status="Ran", refusal_agrees=1, depth_after=0,
                          recovered=1, reentry_refused=0, generation_before=GENERATION,
                          generation_after=GENERATION)),
                 (2, dict(calls=1, deepest=1, ran=1, refused=0, unknown=0, scope_closed=1, scope_calls=1,
                          scope_wrote=0, implementations=2, status="Ran", refusal_agrees=1, depth_after=0,
                          recovered=1, reentry_refused=0, generation_before=GENERATION,
                          generation_after=GENERATION))],
    "reentering": [(1, dict(calls=1, deepest=1, ran=1, refused=0, unknown=0, scope_closed=1, scope_calls=1,
                            scope_wrote=0, implementations=1, status="Ran", refusal_agrees=1, depth_after=0,
                            recovered=0, reentry_refused=1, generation_before=GENERATION,
                            generation_after=GENERATION))],
    #  一段脚本：两条调用开在同一个最外层作用域里。那一段只收尾一次，里面那两条都不算新的一段；写着会话的那一条
    #  开了它自己那一层撤销手势（只读的那一条不开），而这一段收尾时会话被告知一次。
    "script": [(1, dict(calls=2, deepest=2, ran=2, refused=0, unknown=0, scope_closed=1, scope_calls=2,
                        scope_wrote=1, scope_one_call=0, scope_writing_half=1, implementations=2, status="Ran",
                        refusal_agrees=1, depth_after=0, recovered=0, reentry_refused=0,
                        generation_before=GENERATION, generation_after=GENERATION, gestures=1,
                        scopes_told=1))],
}


def rows_by_scene(rows):
    out = {}
    for row in rows:
        out.setdefault(row["scene"], []).append(row)
    return out


def door_problems(rows):
    """这一份读数里，口说出去的与注册表真的跑过的对不上之处。"""
    problems = []
    seen = rows_by_scene(rows)
    for scene in sorted(SCENES):
        wanted = SCENES[scene]
        got = sorted(seen.get(scene) or [], key=lambda row: row["listener"])
        if len(got) != len(wanted):
            problems.append("%r: %d listener line(s) came back and %d listener(s) were registered: a listener that"
                            " was told nothing and a listener that was never asked look the same here"
                            % (scene, len(got), len(wanted)))
            continue
        for (listener, cells), row in zip(wanted, got):
            if row["listener"] != listener:
                problems.append("%r: this line is listener %d and the criterion asked about listener %d"
                                % (scene, row["listener"], listener))
                continue
            for cell in sorted(cells):
                if row[cell] != cells[cell]:
                    problems.append("%s (listener %d): %s reads %r and this criterion expects %r"
                                    % (scene, listener, cell, row[cell], cells[cell]))
    for scene in sorted(seen):
        if scene not in SCENES:
            problems.append("the instrument reported the scene %r, which this criterion never asked for: %r"
                            % (scene, [row["line"] for row in seen[scene]]))
    #  两边对得上：每一条真的跑过一次的实现，都该有它那一次事件。抛异常那一段单算（实现跑过两次，
    #  第一个监听者只数到抛出之前那一次）。
    for row in rows:
        if row["scene"] == "throwing":
            continue
        if row["implementations"] != row["ran"]:
            problems.append("%s (listener %d): the registry's implementation ran %d time(s) and this listener was"
                            " told about %d call(s) that ran: a call happened and nobody heard it"
                            % (row["scene"], row["listener"], row["implementations"], row["ran"]))
    return problems


def doctor(rows, scene, listener, cell, value):
    """把读数里的一格改掉：改了那一格，判决必须红（这一条判据不是空的）。"""
    out = []
    for row in rows:
        copy = dict(row)
        if copy["scene"] == scene and copy["listener"] == listener:
            copy[cell] = value
        out.append(copy)
    return out


def without(rows, scene, listener):
    """把某个监听者那一行整行拿掉：它没说的话，判决必须红。"""
    return [row for row in rows if not (row["scene"] == scene and row["listener"] == listener)]


class TheDoorReportsEveryCallTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.reading = instrument.read(UNIT, cwd=ROOT, hint=UNIT_HINT)
        cls.rows = cls.reading.doors()

    def test_the_instrument_ran_and_said_what_it_saw(self):
        self.assertEqual(self.reading.returncode, 0, self.reading.stderr)
        self.assertEqual(self.reading.problems, [], "\n".join(self.reading.problems))
        self.assertTrue(self.rows, "the instrument printed no DOOR line at all: there is nothing to judge")
        print("[t384] scenes=%r" % (sorted(SCENES),))

    def test_every_listener_was_told_about_every_call(self):
        problems = door_problems(self.rows)
        self.assertEqual(problems, [], "\n".join(problems))
        nested = [row for row in self.rows if row["scene"] == "nested"][0]
        plain = [row for row in self.rows if row["scene"] == "plain"][0]
        print("[t384] plain: calls=%d deepest=%d implementations=%d; nested: calls=%d deepest=%d"
              " implementations=%d scope_closed=%d"
              % (plain["calls"], plain["deepest"], plain["implementations"], nested["calls"], nested["deepest"],
                 nested["implementations"], nested["scope_closed"]))

    #  反证：每一格读数都是"把那一格改坏，判决就得红"。

    def test_a_reading_that_lost_a_nested_call_is_red(self):
        rows = doctor(self.rows, "nested", 1, "calls", 2)
        problems = door_problems(rows)
        self.assertTrue(problems, "a reading that reports two of three calls is still judged as fine => this"
                                  " criterion spins on nothing")
        self.assertIn("calls reads 2", " ".join(problems))

    def test_a_reading_that_put_the_nested_call_at_its_parents_depth_is_red(self):
        rows = doctor(self.rows, "nested", 1, "deepest", 1)
        problems = door_problems(rows)
        self.assertTrue(problems, "a reading whose nested call is reported at depth 1 is still judged as fine")
        self.assertIn("deepest reads 1", " ".join(problems))

    def test_a_reading_whose_implementation_ran_more_than_it_reported_is_red(self):
        rows = doctor(self.rows, "nested", 1, "implementations", 2)
        problems = door_problems(rows)
        self.assertTrue(problems, "a reading where an implementation ran without an event is still judged as fine")
        self.assertIn("a call happened and nobody heard it", " ".join(problems))

    def test_a_reading_that_did_not_report_the_refused_call_is_red(self):
        rows = doctor(self.rows, "rejected", 1, "refused", 0)
        problems = door_problems(rows)
        self.assertTrue(problems, "a reading that never reports the refused call is still judged as fine")
        self.assertIn("refused reads 0", " ".join(problems))

    def test_a_reading_that_did_not_report_the_unknown_operator_is_red(self):
        rows = doctor(self.rows, "unknown", 1, "unknown", 0)
        problems = door_problems(rows)
        self.assertTrue(problems, "a reading that never reports the unknown operator is still judged as fine")
        self.assertIn("unknown reads 0", " ".join(problems))

    def test_a_reading_that_carried_another_verdict_is_red(self):
        rows = doctor(self.rows, "rejected", 1, "status", "Ran")
        problems = door_problems(rows)
        self.assertTrue(problems, "a reading whose refused call carries the verdict Ran is still judged as fine")
        self.assertIn("status reads 'Ran'", " ".join(problems))

    def test_a_reading_that_lost_one_of_two_listeners_is_red(self):
        rows = without(self.rows, "two", 2)
        problems = door_problems(rows)
        self.assertTrue(problems, "a reading where the second listener was told nothing is still judged as fine")
        self.assertIn("1 listener line(s) came back", " ".join(problems))

    def test_a_reading_whose_inner_scope_closed_too_is_red(self):
        rows = doctor(self.rows, "nested", 1, "scope_closed", 3)
        problems = door_problems(rows)
        self.assertTrue(problems, "a reading where every nested call closes a scope is still judged as fine")
        self.assertIn("scope_closed reads 3", " ".join(problems))

    def test_a_reading_whose_scope_forgot_the_session_was_written_is_red(self):
        rows = doctor(self.rows, "written", 1, "scope_wrote", 0)
        problems = door_problems(rows)
        self.assertTrue(problems, "a reading whose scope says nobody wrote the session is still judged as fine")
        self.assertIn("scope_wrote reads 0", " ".join(problems))

    def test_a_segment_that_closed_one_scope_per_call_is_red(self):
        #  反证：一段脚本里那两条调用各收尾一次（真正的最外层是那一段，不是里面那两条）→ 红。
        rows = doctor(self.rows, "script", 1, "scope_closed", 3)
        problems = door_problems(rows)
        self.assertTrue(problems, "a reading where every call inside one script segment closed a scope is judged fine")
        self.assertIn("scope_closed reads 3", " ".join(problems))

    def test_a_segment_where_the_writing_call_opened_no_gesture_is_red(self):
        #  反证：写着会话的那一条没有开撤销手势（"一次调用就是一次撤销"没落下去）→ 红。
        rows = doctor(self.rows, "script", 1, "gestures", 0)
        problems = door_problems(rows)
        self.assertTrue(problems, "a reading where a writing call opened no undo gesture is judged fine")
        self.assertIn("gestures reads 0", " ".join(problems))

    def test_a_segment_that_never_told_the_session_is_red(self):
        #  反证：这一段写过会话，收尾时却没有告诉会话（派生格重算没有落点）→ 红。
        rows = doctor(self.rows, "script", 1, "scopes_told", 0)
        problems = door_problems(rows)
        self.assertTrue(problems, "a reading where a scope that wrote was never told to the session is judged fine")
        self.assertIn("scopes_told reads 0", " ".join(problems))

    def test_a_reading_that_stayed_stuck_after_a_throwing_listener_is_red(self):
        rows = doctor(self.rows, "throwing", 2, "recovered", 0)
        problems = door_problems(rows)
        self.assertTrue(problems, "a reading where the door stayed stuck after a listener threw is still judged as"
                                  " fine")
        self.assertIn("recovered reads 0", " ".join(problems))

    def test_a_reading_where_the_reentrant_call_was_not_refused_is_red(self):
        rows = doctor(self.rows, "reentering", 1, "reentry_refused", 0)
        problems = door_problems(rows)
        self.assertTrue(problems, "a reading where a listener called an operator and nothing refused it is still"
                                  " judged as fine")
        self.assertIn("reentry_refused reads 0", " ".join(problems))

    def test_a_reading_whose_generation_is_not_the_sessions_is_red(self):
        rows = doctor(self.rows, "plain", 1, "generation_before", 0)
        problems = door_problems(rows)
        self.assertTrue(problems, "a reading whose event carries a generation the session never had is still judged"
                                  " as fine")
        self.assertIn("generation_before reads 0", " ".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
