#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 06：命中之后世界停在别处，读数说得出来；缓存答不了的那一帧才让世界跑过去。

判的是产品自报的读数：会话状态那一份机读答案里的 frame / world_frame / world_results_stale，点名装配交出来的
upload_frame 与 upload_batch_sha256，以及相位账里 evaluation_replay 那一段的调用数差。不读任何源码文本，不取钟。

三条判据：

一、第一次读到那一帧：世界真的跑到了它上面（world_frame 是它，移动帧那一趟的重放次数涨了），装配交出来的
   是那一帧，状态里那一格 world_results_stale 说的是"世界那一份结果不旧"。
二、退回到算过的帧：游标站在那一帧、装配交出来的是那一帧的字节（与第一次那一份一字不差），而世界停在它自己
   那一帧 —— 它没有为了这一帧再跑一遍，world_frame 那一格说的就是它站在哪儿（"世界已到位"没有说谎）。
三、缓存答不了的下一帧（谁也没算过）：世界跑过去（重放次数在移动帧那一趟涨），装配交出来的仍是那一帧。

判不了什么

- 不判"世界结果陈旧时缓存不作答"那一关：今天在导出预览里它没有可走到的现场 —— 让世界结果变旧的那两条路
  （重算区间、挪模型位置）要么把缓存一起丢掉、要么只属于实时预览（那里缓存本来不作答），而换当前模型只有
  在模型记下的末尾帧已经过期时才把它置真。这一格（world_results_stale）在这一趟里读得到、说的是假；能判
  它的那一天，是它第一次被一条正常路径置真的那天。
- 不判"世界在别处"那一次交出来的字节与连续跑是否逐位相同：那一条由 test_297 的逐位比对判，这一条判的是账。
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from control_port_support import run_code                     # noqa: E402
from door_support import door_script                         # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow   # noqa: E402

MODEL = os.path.join("assets", "fixtures", "single-joint-pendulum.pmx")
MOTION = os.path.join("assets", "fixtures", "single-joint-pendulum.vmd")

REPLAY_PHASE = "evaluation_replay"
CALLS_KEY = "calls"
CURSOR_CELL = "frame"

READ_PHASES = "import mmdm" + chr(10) + "result = mmdm.invoke_operator('phases')['data']" + chr(10)
READ_STATE = "import mmdm" + chr(10) + "result = mmdm.invoke_operator('state')['data']" + chr(10)
#   世界那一格只剩诊断读数：这一次读是不是命中、世界走了几拍。位置不是任何读者说得出的格（票 05）。
READ_DIAGNOSTICS = ("import mmdm" + chr(10)
                    + "result = mmdm.invoke_operator('world_diagnostics')['data']" + chr(10))
#   装配由门里那条装配的读数点名（视口批次摘要）；appearance 只答手里那一张，它自己不装。
READ_APPEARANCE = ("import mmdm" + chr(10)
                   + "mmdm.invoke_operator('digest', scope='viewport_batch', frame=None, start_frame=None,"
                     " preview=None)['data']" + chr(10)
                   + "result = mmdm.invoke_operator('appearance')['data']" + chr(10))

FRAME = 5
FAR_FRAME = 20
NEXT_FRAME = 21

INJECTIONS = ("MMDM_TIMELINE_TIME_BASE",)


def fold(text, limit=1400):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def neutral(**overrides):
    """这一次跑的注入一个都不留（空串 = 产品读成"没给"）。"""
    env = {}
    for name in INJECTIONS:
        env[name] = ""
    for name, value in overrides.items():
        env[name] = value
    return env


class Host(object):
    """一份无窗口的会话宿主：一次进程，一串算子调用。"""

    def __init__(self, label, **overrides):
        self.port = PortOnAHostWithNoWindow(label=label, env=neutral(**overrides))
        if getattr(self.port, "port", None) is None:
            raise AssertionError("the host opened no control port at all: %s"
                                 % fold(json.dumps(getattr(self.port, "lines", []) or [])))

    def close(self):
        self.port.close()

    def script(self, code):
        return run_code(self.port.port, "import mmdm" + chr(10) + code)

    def state(self):
        answer = run_code(self.port.port, READ_STATE)
        if answer.get("status") != "ok":
            raise AssertionError("the state reading did not run: %s" % fold(answer.get("message")))
        block = answer.get("result")
        return block if isinstance(block, dict) else {}

    def door(self):
        answer = self.script(door_script(MODEL, MOTION))
        if answer.get("status") != "ok":
            raise AssertionError("the door did not run: %s" % fold(json.dumps(answer)))
        self.script("mmdm.invoke_operator('switch_physics', on=True)['data']")
        self.script("mmdm.invoke_operator('set_preview', name='export')['data']")

    def diagnostics(self):
        answer = run_code(self.port.port, READ_DIAGNOSTICS)
        if answer.get("status") != "ok":
            raise AssertionError("the world diagnostics reading did not run: %s" % fold(answer.get("message")))
        block = answer.get("result")
        return block if isinstance(block, dict) else {}

    def phases(self):
        answer = run_code(self.port.port, READ_PHASES)
        if answer.get("status") != "ok":
            raise AssertionError("the phase table did not run: %s" % fold(answer.get("message")))
        block = answer.get("result")
        return block if isinstance(block, dict) else {}

    def replay_since(self, before):
        after = self.phases()
        was = (before.get(REPLAY_PHASE) or {}).get(CALLS_KEY)
        now = (after.get(REPLAY_PHASE) or {}).get(CALLS_KEY)
        if not isinstance(was, int) or not isinstance(now, int):
            raise AssertionError("the phase reading carries no call count for %r: %r -> %r"
                                 % (REPLAY_PHASE, before.get(REPLAY_PHASE), after.get(REPLAY_PHASE)))
        return now - was

    def move(self, frame):
        before = self.phases()
        answer = self.script("mmdm.invoke_operator('set_frame', frame=%d)['data']" % frame)
        return {"answer": answer, "state": self.state(), "replay": self.replay_since(before),
                "world": self.diagnostics(), "target": frame}

    def appearance(self):
        before = self.phases()
        answer = run_code(self.port.port, READ_APPEARANCE)
        if answer.get("status") != "ok":
            raise AssertionError("the appearance reading did not run: %s" % fold(json.dumps(answer)))
        cells = answer.get("result")
        if not isinstance(cells, dict):
            raise AssertionError("the appearance reading carries no cells: %s" % fold(json.dumps(answer)))
        return {"answer": answer, "cells": cells, "state": self.state(), "world": self.diagnostics(),
                "replay": self.replay_since(before)}


def batch_of(read):
    return (read.get("cells") or {}).get("upload_batch_sha256")


def world_of(read):
    return (read.get("world") or {})


def cursor_of(read):
    return (read.get("state") or {}).get(CURSOR_CELL)


class TheWorldStandsElsewhereTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.host = Host(label="t298-world-elsewhere")
        cls.host.door()
        cls.first_move = cls.host.move(FRAME)
        cls.first = cls.host.appearance()
        cls.host.move(FAR_FRAME)
        cls.far = cls.host.appearance()
        cls.back = cls.host.move(FRAME)
        cls.hit = cls.host.appearance()
        cls.on = cls.host.move(NEXT_FRAME)
        cls.next = cls.host.appearance()
        for label, read in (("frame %d" % FRAME, cls.first), ("frame %d" % FAR_FRAME, cls.far),
                            ("frame %d again" % FRAME, cls.hit), ("frame %d" % NEXT_FRAME, cls.next)):
            print("[T298] %-16s cursor=%r world=%r replay=%r upload_frame=%r batch=%s"
                  % (label, cursor_of(read), world_of(read), read.get("replay"),
                     (read.get("cells") or {}).get("upload_frame"), str(batch_of(read))[:16]))

    @classmethod
    def tearDownClass(cls):
        cls.host.close()

    def test_the_first_read_runs_the_world_to_its_frame(self):
        self.assertGreater((self.first_move.get("replay") or 0) + (self.first.get("replay") or 0), 0,
                           "neither the move to frame %d nor the batch digest named after it replayed anything:"
                           " the world never ran" % FRAME)
        self.assertGreater(world_of(self.first_move).get("substeps") or 0, 0,
                           "moving the cursor to frame %d left the world taking no substep: nothing ran it"
                           " there (%r)" % (FRAME, world_of(self.first_move)))
        self.assertIs(world_of(self.first_move).get("hit"), False,
                      "the move to frame %d was a hit although the world had not run that frame yet: %r"
                      % (FRAME, world_of(self.first_move)))
        self.assertEqual((self.first.get("cells") or {}).get("upload_frame"), FRAME, self.first.get("cells"))

    def test_a_frame_the_cache_answers_does_not_run_the_world(self):
        self.assertEqual(cursor_of(self.back), FRAME,
                         "the cursor was supposed to stand on frame %d and the answer says %r"
                         % (FRAME, cursor_of(self.back)))
        self.assertEqual(world_of(self.back).get("substeps"), 0,
                         "moving the cursor back to a computed frame woke the world (%r): a cursor move is not a"
                         " read" % (world_of(self.back),))
        self.assertIs(world_of(self.back).get("hit"), True,
                      "moving the cursor back to frame %d was not a hit: a frame the cache answers does not run the"
                      " world (%r)" % (FRAME, world_of(self.back)))
        self.assertEqual(world_of(self.back).get("substeps"), 0,
                         "moving the cursor back to frame %d took %r substep(s): a frame the cache answers does not"
                         " run the world" % (FRAME, world_of(self.back).get("substeps")))
        self.assertEqual(self.hit.get("replay"), 0,
                         "the read at frame %d replayed the world %r time(s) although the frame was computed"
                         " already: %s" % (FRAME, self.hit.get("replay"), fold(json.dumps(self.hit.get("cells")))))
        self.assertEqual((self.hit.get("cells") or {}).get("upload_frame"), FRAME,
                         "the cached read answered upload_frame=%r while the cursor stands on frame %d"
                         % ((self.hit.get("cells") or {}).get("upload_frame"), FRAME))
        self.assertEqual(batch_of(self.hit), batch_of(self.first),
                         "the bytes a computed frame is handed over with the second time are not the bytes it was"
                         " handed over with the first time: %r vs %r" % (batch_of(self.hit), batch_of(self.first)))


    def test_a_frame_the_cache_cannot_answer_runs_the_world_again(self):
        self.assertEqual(cursor_of(self.on), NEXT_FRAME, self.on.get("state"))
        self.assertIs(world_of(self.on).get("hit"), False,
                      "frame %d was never computed, and moving to it answered as a hit: %r"
                      % (NEXT_FRAME, world_of(self.on)))
        self.assertGreater(world_of(self.on).get("substeps") or 0, 0,
                           "moving to frame %d, which nothing had computed, took no substep: the world did not run"
                           " (%r)" % (NEXT_FRAME, world_of(self.on)))
        self.assertGreater((self.on.get("replay") or 0) + (self.next.get("replay") or 0), 0,
                           "moving to a frame nobody computed replayed nothing, and neither did the batch digest"
                           " named after it: the world did not run")
        self.assertEqual((self.next.get("cells") or {}).get("upload_frame"), NEXT_FRAME,
                         self.next.get("cells"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
