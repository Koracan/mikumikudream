#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起一扇真显示窗口（一台连续走拍的控制端口）与一台无窗口宿主，所以它在
#   tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""一拍是一次调用：窗口那一侧走一拍的算子（beat_viewport）与钟是同一处。

射程：产品自报的读数（相位账、视口账本、活控件那一份、世界诊断、set_preview 自己那一行账），以及
dump_bones 落盘的字节。它不读 src/ 下的任何文本、不取时间、也不看这台机器当时有多忙：等的是产品自己
数出来的拍数，等不到由 runner 的停滞检测收走。

四件事：

一、连续几拍里，钟自己数的拍数长 N，而世界前进、交接、重画、控件刷新四格也各长 N —— 一拍一次调用、
   一格前进、一次重画、一次刷新。多一格就叫红：多出来的那一格说的是"一拍付了两次钱"。
二、反证：把刷新那一格翻一倍（一拍叫醒控件两次）或把前进那一格翻一倍（一拍走两步）喂进同一个判定，
   必须红并点名那一格。
三、切到导出预览再切回来，世界接着当前状态走：切回来那一刻世界没有重建（世界诊断的 rebuilds 不变）、
   那一行账自己说 world_rebuilt=0 / rebuild_requests=0 / replayed=none / stepper_steps 不变；切回来之后
   一拍照常把世界往前带一格；导出预览里同一帧两条到达路径的 pose 字节相同（票 05 那一条的同一形状），
   而且走过实时预览那一圈之后仍然是那一条字节。
四、无窗口的宿主上没有人订阅，也就没有拍：beat_viewport 具名拒绝（它要一扇窗口），那一跑里拍子那几格
   一格都不涨。

判不了什么：不判一拍的时长（毫秒只进读数），不判世界内部（接触缓存、睡眠是它的内部账），也不判"钟该
多准"—— 那一半由钟自己的判据（test_122）盯着。
"""
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root                                              # noqa: E402

_TOOLS = os.path.join(ROOT, "tools")
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)

import hashing  # noqa: E402

from control_port_support import Port, run_code               # noqa: E402
from door_support import door_script                          # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow    # noqa: E402

TMP = tmp_root.tmp_dir("t418-the-beat-is-one-call")

MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
MOTION = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.vmd")

WORLD = "real_time_world_advance"
ASSEMBLY = "viewport_assembly"
SKIPPED = "viewport_beat_skipped"
HAND_OVER = "viewport_beat_hand_over"
DRAWN = "viewport_beat_upload_and_draw"
BEAT_CELLS = (WORLD, ASSEMBLY, SKIPPED, HAND_OVER, DRAWN)

#: 这一段里至少要走这么多拍，"一拍一次"才判得住。
MIN_BEATS = 6

#: 同一帧两条到达路径：直上 FRAME，与 0 -> HALFWAY -> FRAME。
FRAME = 30
HALFWAY = 10

#: 切回来之后那一拍要等世界真的走了一格：等的是相位账里那一格，不是钟。
ONE_BEAT = 1

SWITCH_CELLS = ("world_rebuilt", "rebuild_requests", "replayed", "stepper_steps", "world_start")


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def run(window, code):
    return run_code(window.port, "import mmdm\n" + code)


def ran(window, code, what):
    answer = run(window, code)
    if answer.get("status") != "ok":
        raise AssertionError("%s did not run: %s" % (what, fold(json.dumps(answer))))
    return answer


def data(window, operator, what):
    answer = ran(window, "result = mmdm.invoke_operator(%r)['data']\n" % operator, what)
    block = answer.get("result")
    return block if isinstance(block, dict) else {}


def calls_of(table, name):
    cell = (table or {}).get(name) if isinstance(table, dict) else None
    value = cell.get("calls") if isinstance(cell, dict) else None
    if isinstance(value, bool) or not isinstance(value, int):
        return -1
    return value


def number_of(block, name):
    value = (block or {}).get(name) if isinstance(block, dict) else None
    if isinstance(value, bool) or not isinstance(value, int):
        return -1
    return value


def the_clock_of(ledger):
    clock = (ledger or {}).get("beat_clock") if isinstance(ledger, dict) else None
    return clock if isinstance(clock, dict) else {}


ONE_READING = '''
result = {'ledger': mmdm.invoke_operator('viewport_ledger')['data'],
          'phases': mmdm.invoke_operator('phases')['data'],
          'widgets': mmdm.invoke_operator('widgets')['data']}
'''


def one_beat_reading(window):
    """一拍的价格那几格，取自同一条调用：钟自己数的拍数、视口账本那一侧交了几次、相位账里那几格、
    控件被刷了几次。三份读数在同一条脚本里取，钟在它里面响不了，于是三份说的是同一个时刻。"""
    block = ran(window, ONE_READING, "the three readings at one instant").get("result") or {}
    ledger = block.get("ledger") or {}
    widgets = block.get("widgets") or {}
    return {"beats": number_of(the_clock_of(ledger), "beat_count"),
            "handed_over": number_of(ledger, "beat_handovers"),
            "phases": block.get("phases") or {},
            "refreshes": number_of(widgets, "refreshes"),
            "widgets": widgets}


def delta_of(before, after):
    return {"beats": after["beats"] - before["beats"],
            "handed_over": after["handed_over"] - before["handed_over"],
            "refreshes": after["refreshes"] - before["refreshes"],
            "cells": dict((name, calls_of(after["phases"], name) - calls_of(before["phases"], name))
                          for name in BEAT_CELLS)}


def one_beat_problems(label, walked):
    """一拍一次：钟走几拍，世界、交接、刷新的格就各长几格；重画那一格一拍至多记一次。"""
    problems = []
    if walked.get("beats", -1) < MIN_BEATS:
        problems.append("%s: the clock walked %d beat(s): this criterion judges 'one call per beat', so it needs"
                        " at least %d beats to judge anything" % (label, walked.get("beats", -1), MIN_BEATS))
        return problems
    cells = walked.get("cells") or {}
    broken = sorted(name for name in (WORLD, ASSEMBLY, SKIPPED, HAND_OVER) if cells.get(name, -1) < 0)
    if broken:
        problems.append("%s: the phase table carries no %s cell: the reading is not there" % (label, broken))
        return problems
    if cells[WORLD] != walked["beats"]:
        problems.append("%s: the live preview advanced %d time(s) (%s) while the clock walked %d beat(s): one beat is"
                        " exactly one advance, and a tick that pays for the world twice is what that cell"
                        " counts" % (label, cells[WORLD], WORLD, walked["beats"]))
    if cells[ASSEMBLY] != walked["beats"] or cells[HAND_OVER] != walked["beats"] or cells[SKIPPED] != 0:
        problems.append("%s: assembly %d, hand-over %d, skipped %d against %d beat(s): one beat assembles once and"
                        " hands that one batch over" % (label, cells[ASSEMBLY], cells[HAND_OVER], cells[SKIPPED],
                                                        walked["beats"]))
    if walked["handed_over"] != walked["beats"]:
        problems.append("%s: the window was handed the picture %d time(s) while the clock walked %d beat(s): a beat"
                        " that assembled is a beat that handed it over" % (label, walked["handed_over"],
                                                                          walked["beats"]))
    if walked["refreshes"] != walked["beats"]:
        problems.append("%s: the widgets were written %d time(s) while the clock walked %d beat(s): one beat wakes"
                        " refresh_widgets exactly once - twice is a beat that pays for the widgets on its own"
                        " account as well" % (label, walked["refreshes"], walked["beats"]))
    #   这一格记在这一拍之后的那次画里，而"读落在哪一刻"会把它推到相邻的那一段去：所以它只判两头 ——
    #   一个像素都没画是"没装交接"，画的次数只报不判（与票 05 那一格同形）。
    if cells.get(DRAWN, -1) < 1:
        problems.append("%s: the upload-and-draw cell recorded not one call over %d beat(s): this window really"
                        " drew, so a beat that reached the screen is what that cell counts"
                        % (label, walked["beats"]))
    return problems


def switch_cells(log):
    cells = {}
    for line in log or []:
        for piece in str(line).replace("\n", " ").split():
            if "=" not in piece:
                continue
            name, _, value = piece.partition("=")
            cells[name] = value
    return dict((name, cells.get(name)) for name in SWITCH_CELLS)


def carried_on_problems(label, before, after, switch, one_more_beat):
    """切回来是接着走：世界不重建、那一行账说它没重来、之后一拍照常走。"""
    problems = []
    if before < 0 or after < 0:
        return ["%s: the world diagnostics reading carries no rebuilds cell (%r -> %r)" % (label, before, after)]
    if after != before:
        problems.append("%s: the world was rebuilt %d time(s) over the switch back (%d -> %d): the real-time"
                        " preview carries the world it stands on, it does not build another one"
                        % (label, after - before, before, after))
    if switch.get("world_rebuilt") != "0" or switch.get("rebuild_requests") != "0":
        problems.append("%s: the switch's own line says world_rebuilt=%r rebuild_requests=%r: this way must keep"
                        " the world it has" % (label, switch.get("world_rebuilt"), switch.get("rebuild_requests")))
    if switch.get("replayed") != "none":
        problems.append("%s: the switch back replayed %r: the real-time preview replays nothing"
                        % (label, switch.get("replayed")))
    steps = str(switch.get("stepper_steps") or "")
    if "->" not in steps:
        problems.append("%s: the switch's own line carries no stepper_steps pair (%r)" % (label, steps))
    else:
        was, now = steps.split("->", 1)
        if was != now:
            problems.append("%s: the world's step ledger moved over the switch (%s -> %s): it was re-seeded instead"
                            " of carried on" % (label, was, now))
    if one_more_beat < 1:
        problems.append("%s: not one beat after the switch back advanced the live preview (%d): the world the switch"
                        " left in hand is not the one the beat walks" % (label, one_more_beat))
    return problems


def paths_problems(arm):
    """导出预览里那一帧的两条到达路径，与走过实时预览那一圈之后的那一条：三条是同一份字节。"""
    straight = arm.get("straight")
    by_the_way = arm.get("by_the_way")
    again = arm.get("again")
    if not straight or not by_the_way or not again:
        return ["one of the three arrivals wrote no bone dump at all (%r / %r / %r)"
                % (straight, by_the_way, again)]
    problems = []
    if straight != by_the_way:
        problems.append("the same frame reached straight (%s) and by the way (%s) does not carry the same pose bytes"
                        % (straight[:16], by_the_way[:16]))
    if again != straight:
        problems.append("the same frame reached after the live preview walked and the previews were switched back"
                        " and forth (%s) does not carry the bytes of the first arrival (%s): the export path depends"
                        " on what the live preview did" % (again[:16], straight[:16]))
    return problems


_WALK = {}


def the_walk():
    if "walk" in _WALK:
        return _WALK["walk"]
    os.makedirs(TMP, exist_ok=True)
    window = Port(label="t418-the-beat", env={"QT_QPA_PLATFORM": "windows"})
    if window.port is None:
        raise AssertionError("the window opened no control port at all: %s"
                             % fold("\n".join(window.lines[-20:])))
    seen = {}
    try:
        for what, code in (("the door", door_script(MODEL, MOTION)),
                           ("physics on", "mmdm.invoke_operator('switch_physics', on='on')['data']"),
                           ("real time", "mmdm.invoke_operator('set_preview', name='real-time')['data']"),
                           ("the appearance", "mmdm.invoke_operator('appearance')['data']")):
            ran(window, code, what)
        #   先走一拍预热：这一扇窗口刚打开时世界可能还停在别处，那一拍要先把世界带到游标上（那一步不进
        #   "把世界推一格"那一格）。预热的这一拍不在判读的那一段里。
        warmed = one_beat_reading(window)
        for _ in range(200000):
            if one_beat_reading(window)["beats"] - warmed["beats"] >= 1:
                break
        before = one_beat_reading(window)
        for _ in range(200000):
            now = one_beat_reading(window)
            if now["beats"] - before["beats"] >= MIN_BEATS:
                break
        after = one_beat_reading(window)
        print("[T420] one beat over %d beat(s): the phase table %s, hand-overs %d, refreshes %d"
              % (after["beats"] - before["beats"],
                 dict((name, calls_of(after["phases"], name) - calls_of(before["phases"], name))
                      for name in BEAT_CELLS),
                 after["handed_over"] - before["handed_over"], after["refreshes"] - before["refreshes"]))
        seen["one_beat"] = delta_of(before, after)
        seen["widgets"] = after["widgets"]

        #   切到导出预览再切回来：世界接着当前状态走。这一圈不动游标 —— 世界就站在游标上，于是"切回来一步都没
        #   走"是可以判的（游标被挪开时世界要先追上它，那是另一件事）。
        seen["rebuilds_before_the_switch"] = number_of(data(window, "world_diagnostics", "world"), "rebuilds")
        ran(window, "result = mmdm.invoke_operator('set_preview', name='export')['data']\n", "to export")
        seen["rebuilds_in_export"] = number_of(data(window, "world_diagnostics", "world"), "rebuilds")
        answer = ran(window, "result = {'log': mmdm.invoke_operator('set_preview', name='real-time')"
                             ".get('log') or []}\n", "back to the live preview")
        seen["switch"] = switch_cells((answer.get("result") or {}).get("log"))
        seen["rebuilds_after_the_switch"] = number_of(data(window, "world_diagnostics", "world"), "rebuilds")
        walked = calls_of(data(window, "phases", "phases"), WORLD)
        for _ in range(200000):
            if calls_of(data(window, "phases", "phases"), WORLD) - walked >= ONE_BEAT:
                break
        seen["one_more_beat"] = calls_of(data(window, "phases", "phases"), WORLD) - walked
        #   两条到达路径：导出预览里直上第 FRAME 帧，与 0 -> HALFWAY -> FRAME。
        ran(window, "result = mmdm.invoke_operator('set_preview', name='export')['data']\n", "to export again")
        ran(window, "mmdm.invoke_operator('set_frame', frame=%d)\n" % FRAME, "frame %d" % FRAME)
        seen["straight"] = the_bones(window, "straight")
        ran(window, "mmdm.invoke_operator('set_frame', frame=0)\n", "frame 0")
        ran(window, "mmdm.invoke_operator('set_frame', frame=%d)\n" % HALFWAY, "frame %d" % HALFWAY)
        ran(window, "mmdm.invoke_operator('set_frame', frame=%d)\n" % FRAME, "frame %d" % FRAME)
        seen["by_the_way"] = the_bones(window, "by-the-way")
        #   回到实时预览、让它走几拍，再回导出：那一帧的字节仍然是第一次那一条。
        ran(window, "result = mmdm.invoke_operator('set_preview', name='real-time')['data']\n", "real time")
        walked = calls_of(data(window, "phases", "phases"), WORLD)
        for _ in range(200000):
            if calls_of(data(window, "phases", "phases"), WORLD) - walked >= MIN_BEATS:
                break
        ran(window, "result = mmdm.invoke_operator('set_preview', name='export')['data']\n", "export again")
        ran(window, "mmdm.invoke_operator('set_frame', frame=%d)\n" % FRAME, "frame %d" % FRAME)
        seen["again"] = the_bones(window, "again")
        print("[T420] the switch back: %s; rebuilds %d (live) -> %d (export) -> %d (back); one beat after it"
              " advanced %d time(s)"
              % (dict((name, seen["switch"].get(name)) for name in SWITCH_CELLS),
                 seen["rebuilds_before_the_switch"], seen["rebuilds_in_export"],
                 seen["rebuilds_after_the_switch"], seen["one_more_beat"]))
        print("[T420] the same frame three ways: straight %s / by the way %s / after the round trip %s"
              % (str(seen.get("straight"))[:16], str(seen.get("by_the_way"))[:16], str(seen.get("again"))[:16]))
    finally:
        window.close()
    _WALK["walk"] = seen
    return seen


def the_bones(window, tag):
    path = os.path.join(TMP, "bones-%s.jsonl" % tag)
    if os.path.isfile(path):
        os.remove(path)
    ran(window, "mmdm.invoke_operator('dump_bones', output=%r)\n" % path, "dump_bones %s" % tag)
    return hashing.sha256_file(path)


WINDOWLESS_SCRIPT = '''
import mmdm

session = {
    "door": mmdm.invoke_operator('new_project'),
    "model": mmdm.invoke_operator('add_model', path=__MODEL__),
    "motion": mmdm.invoke_operator('open_motion', path=__MOTION__),
    "physics": mmdm.invoke_operator('switch_physics', on=True),
    "preview": mmdm.invoke_operator('set_preview', name='real-time'),
}
before = mmdm.invoke_operator('phases')['data']
beats = []
for _ in range(5):
    try:
        beats.append({"status": "ran", "log": "the operator answered at all"})
        mmdm.invoke_operator('beat_viewport')
    except Exception as _exc:
        beats[-1] = {"status": type(_exc).__name__, "log": str(_exc)[:400]}
after = mmdm.invoke_operator('phases')['data']
result = {
    "session": dict((name, bool(answer.get("ok"))) for name, answer in session.items()),
    "beats": beats,
    "before": before,
    "after": after,
}
'''.replace("__MODEL__", repr(MODEL)).replace("__MOTION__", repr(MOTION))

_WINDOWLESS = {}


def the_windowless_run():
    if "run" in _WINDOWLESS:
        return _WINDOWLESS["run"]
    host = PortOnAHostWithNoWindow(label="t418-no-window")
    try:
        answer = run_code(host.port, WINDOWLESS_SCRIPT)
    finally:
        host.close()
    if answer.get("status") != "ok":
        raise AssertionError("the windowless script did not run: %s" % fold(json.dumps(answer)))
    block = answer.get("result")
    if not isinstance(block, dict):
        raise AssertionError("the windowless script answered no reading: %s" % fold(json.dumps(answer)))
    _WINDOWLESS["run"] = block
    return block


def no_window_beat_problems(block):
    """无窗口的宿主上没有拍：每一条 beat_viewport 都具名拒绝，拍子那几格一格都不涨。"""
    problems = []
    for name, opened in sorted((block.get("session") or {}).items()):
        if opened is not True:
            raise AssertionError("the windowless host could not even open its session: %s reports %r"
                                 % (name, opened))
    beats = block.get("beats") or []
    if len(beats) != 5:
        problems.append("the windowless run answered %d beat(s) instead of 5" % len(beats))
    for at, one in enumerate(beats):
        #   拍那条算子住在界面层：这一台宿主不链接那一层，于是那个名字在它这里根本不存在（链接期的事实，
        #   不是运行期的判空）。
        if one.get("status") != "UnknownOperatorError":
            problems.append("beat #%d on a host with no window answered %r: the beat lives in the interface layer"
                            " and that host does not link it, so the name is not there at all"
                            % (at + 1, one.get("status")))
            continue
        if "beat_viewport" not in str(one.get("log") or ""):
            problems.append("beat #%d was refused without naming the operator that is not there: %r"
                            % (at + 1, one.get("log")))
    before = block.get("before") or {}
    after = block.get("after") or {}
    for name in BEAT_CELLS:
        past = calls_of(before, name)
        now = calls_of(after, name)
        if past < 0 or now < 0:
            problems.append("the phase table carries no %s cell in that run: the reading is not there" % name)
        elif now != past:
            problems.append("%s grew by %+d on a host that has no window: nobody subscribes there, so no beat is"
                            " paid for at all" % (name, now - past))
    return problems


class TheBeatIsOneCallTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.seen = the_walk()

    def test_one_beat_is_one_call_one_advance_one_drawing_and_one_refresh(self):
        problems = one_beat_problems("the live preview", self.seen["one_beat"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_beat_that_wakes_the_widgets_twice_turns_that_criterion_red(self):
        control = one_beat_problems("the live preview", self.seen["one_beat"])
        self.assertEqual(control, [], "the arm this counter-proof doctors is red to begin with: %s"
                         % "\n".join(control))
        doctored = json.loads(json.dumps(self.seen["one_beat"]))
        doctored["refreshes"] = 2 * doctored["beats"]
        problems = one_beat_problems("a beat that also refreshed the widgets", doctored)
        self.assertTrue(problems, "a beat that woke refresh_widgets twice went green")
        named = "\n".join(problems)
        self.assertIn("refresh", named, "the red has to name the refresh it judged: %s" % named[:900])
        print("[T420] counter-proof arm (a beat that refreshes the widgets itself): red as it must be -- %s"
              % named[:900])
        doctored = json.loads(json.dumps(self.seen["one_beat"]))
        doctored["cells"][WORLD] = 2 * doctored["beats"]
        problems = one_beat_problems("a beat that walked the world twice", doctored)
        self.assertTrue(problems, "a tick that paid for the world twice went green")
        named = "\n".join(problems)
        self.assertIn(WORLD, named, "the red has to name the advance cell: %s" % named[:900])
        print("[T420] counter-proof arm (a tick that advances twice): red as it must be -- %s" % named[:900])

    def test_the_switch_back_carries_the_world_it_has_on(self):
        problems = carried_on_problems("the switch back to the live preview",
                                       self.seen["rebuilds_in_export"],
                                       self.seen["rebuilds_after_the_switch"], self.seen["switch"],
                                       self.seen["one_more_beat"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_switch_back_that_rebuilds_the_world_turns_that_criterion_red(self):
        control = carried_on_problems("the switch back to the live preview",
                                      self.seen["rebuilds_in_export"],
                                      self.seen["rebuilds_after_the_switch"], self.seen["switch"],
                                      self.seen["one_more_beat"])
        self.assertEqual(control, [], "the arm this counter-proof doctors is red to begin with: %s"
                         % "\n".join(control))
        problems = carried_on_problems("a switch back that rebuilt the world",
                                       self.seen["rebuilds_in_export"],
                                       self.seen["rebuilds_in_export"] + 1, self.seen["switch"],
                                       self.seen["one_more_beat"])
        self.assertTrue(problems, "a switch back that rebuilt the world went green")
        self.assertIn("rebuilt", "\n".join(problems))
        switch = dict(self.seen["switch"])
        switch["stepper_steps"] = "7->9"
        problems = carried_on_problems("a switch back that re-seeded the world",
                                       self.seen["rebuilds_in_export"],
                                       self.seen["rebuilds_after_the_switch"], switch,
                                       self.seen["one_more_beat"])
        self.assertTrue(problems, "a switch back that re-seeded the world went green")
        self.assertIn("step ledger moved", "\n".join(problems))
        print("[T420] counter-proof arms (a switch back that rebuilt / re-seeded): red as it must be -- %s"
              % "\n".join(problems)[:900])

    def test_the_same_frame_is_the_same_bytes_however_it_was_reached(self):
        problems = paths_problems(self.seen)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_an_arrival_that_carries_other_bytes_turns_that_criterion_red(self):
        control = paths_problems(self.seen)
        self.assertEqual(control, [], "the arm this counter-proof doctors is red to begin with: %s"
                         % "\n".join(control))
        doctored = dict(self.seen)
        doctored["by_the_way"] = "0" * 64
        problems = paths_problems(doctored)
        self.assertTrue(problems, "two arrivals that carry different pose bytes went green")
        self.assertIn("same pose bytes", "\n".join(problems))
        doctored = dict(self.seen)
        doctored["again"] = "1" * 64
        problems = paths_problems(doctored)
        self.assertTrue(problems, "an arrival that depends on the live preview went green")
        self.assertIn("depends on what the live preview did", "\n".join(problems))
        print("[T420] counter-proof arms (two different arrivals): red as it must be -- %s"
              % "\n".join(problems)[:900])


class AHostWithNoWindowHasNoBeatTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.block = the_windowless_run()

    def test_nobody_subscribes_so_no_beat_is_paid_for(self):
        problems = no_window_beat_problems(self.block)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T420] the windowless host: %d refused beat(s); the phase table %s"
              % (len(self.block.get("beats") or []),
                 dict((name, calls_of(self.block.get("after"), name)) for name in BEAT_CELLS)))

    def test_a_windowless_run_that_walked_a_beat_turns_that_criterion_red(self):
        control = no_window_beat_problems(self.block)
        self.assertEqual(control, [], "the arm this counter-proof doctors is red to begin with: %s"
                         % "\n".join(control))
        doctored = json.loads(json.dumps(self.block))
        after = dict(doctored["after"])
        cell = dict(after.get(WORLD) or {})
        cell["calls"] = calls_of(doctored["before"], WORLD) + 1
        after[WORLD] = cell
        doctored["after"] = after
        problems = no_window_beat_problems(doctored)
        self.assertTrue(problems, "a host with no window that paid for a beat went green")
        self.assertIn(WORLD, "\n".join(problems))
        doctored = json.loads(json.dumps(self.block))
        doctored["beats"][0] = dict(doctored["beats"][0], status="refused")
        problems = no_window_beat_problems(doctored)
        self.assertTrue(problems, "a beat that answered on a host with no window went green")
        self.assertIn("not there at all", "\n".join(problems))
        print("[T420] counter-proof arms (a windowless beat that ran): red as it must be -- %s"
              % "\n".join(problems)[:900])


if __name__ == "__main__":
    unittest.main(verbosity=2)
