#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""相位表是一条读数算子：九个相位按名字各有一格，每一格是一个调用数与一段毫秒。

读数来自 mmdm.execute_operator('phases')，端口不再有这一格。跟端口那一格一起删掉的还有两条断言：
「普通答案不许多出一格相位块」（新形状里没有逐 op 的答案，这一条没有对象了）与「声明里的九个名字与答案
逐向对账」（相位表只剩算子这一处来源，对账的第二个来源不存在了）。

判不了：某一拍的钱被记进了哪一格（同一份账可以按别的相位切分，那要一次注入才看得见）。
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

import ground_truth                                   # noqa: E402
from control_port_support import run_code              # noqa: E402
from door_support import door_script                   # noqa: E402
from test_92_control_port import Port                  # noqa: E402

PHASE_NAMES = ("edit_digest", "motion_encode", "viewport_assembly", "evaluation_replay",
               "state_and_log", "outline_and_live_range", "real_time_world_advance",
               "viewport_beat_hand_over", "viewport_beat_upload_and_draw")
HAND_OVER_PHASE = "viewport_beat_hand_over"
UPLOAD_AND_DRAW_PHASE = "viewport_beat_upload_and_draw"
#   那一拍到窗口的钱分两格：交接一格、上传+画一格。判据按名字取，不按位置。
WINDOW_HALF_PHASES = (HAND_OVER_PHASE, UPLOAD_AND_DRAW_PHASE)
PHASES_OP = "phases"
CALLS_KEY = "calls"
MS_KEY = "ms"
READ_PHASES = "import mmdm\nresult = mmdm.execute_operator(%r)['data']\n" % PHASES_OP
READ_COMMAND = "mmdm.invoke_operator('set_frame', frame=500)['data']\nmmdm.invoke_operator('appearance')['data']"
EDIT_COMMAND = "mmdm.invoke_operator('edit_pose', component='py', value=1.5)['data']"
SELECT_BONE = "mmdm.invoke_operator('select_bone', index=0)['data']"


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def reading_problems(block, label):
    problems = []
    if not isinstance(block, dict):
        return ["%s: there is no phase block at all (%r)" % (label, block)]
    missing = sorted(set(PHASE_NAMES) - set(block))
    if missing:
        problems.append("%s: the phase block carries no reading for %s (it carries %r)"
                        % (label, ", ".join(missing), sorted(block)))
    for name in PHASE_NAMES:
        reading = block.get(name)
        if not isinstance(reading, dict):
            problems.append("%s: the reading for %s is not an object of two cells (%r)"
                            % (label, name, reading))
            continue
        calls = reading.get(CALLS_KEY)
        if isinstance(calls, bool) or not isinstance(calls, int) or calls < 0:
            problems.append("%s: the call count of %s is not a count of runs (%r)"
                            % (label, name, calls))
        ms = reading.get(MS_KEY)
        if isinstance(ms, bool) or not isinstance(ms, (int, float)) or ms < 0:
            problems.append("%s: the milliseconds of %s are not a total in milliseconds (%r)"
                            % (label, name, ms))
    return problems


def delta_of(before, after):
    delta = {}
    for name in sorted(set(before) | set(after)):
        was = before.get(name) if isinstance(before.get(name), dict) else {}
        now = after.get(name) if isinstance(after.get(name), dict) else {}
        delta[name] = {
            CALLS_KEY: int(now.get(CALLS_KEY) or 0) - int(was.get(CALLS_KEY) or 0),
            MS_KEY: round(float(now.get(MS_KEY) or 0.0) - float(was.get(MS_KEY) or 0.0), 6),
        }
    return delta


def named_ms(delta):
    return sum(float((delta.get(name) or {}).get(MS_KEY) or 0.0) for name in delta)


def unnamed_ms_per_beat(cpu_ms, delta, beats):
    return round((float(cpu_ms) - named_ms(delta)) / float(beats), 6)


def the_window_half_names_money_problems(label, cpu_ms, beats, delta):
    problems = []
    for name in WINDOW_HALF_PHASES:
        reading = delta.get(name)
        if not isinstance(reading, dict):
            problems.append("%s: this reading carries no %s at all (it carries %s), so the money this beat"
                            " spends on getting the batch to the window is not named there"
                            % (label, name, sorted(delta)))
            continue
        half_ms = float(reading.get(MS_KEY) or 0.0)
        if half_ms <= 0.0:
            problems.append("%s: %s recorded %r over this stretch: a phase recorded as 0 leaves the unnamed"
                            " band exactly where it was, so that half of the money this beat spends on the"
                            " window is invisible again (%s)"
                            % (label, name, reading.get(MS_KEY), json.dumps(reading)))
    if problems:
        return problems
    with_it = unnamed_ms_per_beat(cpu_ms, delta, beats)
    blanked = dict(delta)
    for name in WINDOW_HALF_PHASES:
        blanked[name] = {CALLS_KEY: 0, MS_KEY: 0.0}
    without = unnamed_ms_per_beat(cpu_ms, blanked, beats)
    half_ms = sum(float((delta.get(name) or {}).get(MS_KEY) or 0.0) for name in WINDOW_HALF_PHASES)
    per_beat = round(half_ms / float(beats), 6)
    if abs(round(without - with_it, 6) - per_beat) > 1e-6:
        problems.append("%s: blanking %s out grows the unnamed band by %r ms per beat while those phases"
                        " recorded %r ms over %r beat(s) (%r ms per beat): the band is not that sum"
                        % (label, " and ".join(WINDOW_HALF_PHASES), round(without - with_it, 6), half_ms, beats,
                           per_beat))
    return problems


class ThePhasesOfACommandAreReadableTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.model = ground_truth.require_miku()
        cls.motion = ground_truth.require_lamb()
        cls.port = Port(label="t102-phases")
        if cls.port.port is None:
            raise AssertionError("the window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        cls.reads = []
        cls.brackets = {}

        cls.before_any_session = cls.phases()
        answer = cls.run_command(door_script(cls.model, cls.motion))
        if not answer.get("ok"):
            raise AssertionError("the door did not run: %s" % fold(json.dumps(answer)))
        cls.reads.append(("after the session was opened", cls.phases()))
        cls.phase_block = cls.phases()

        cls.run_command(SELECT_BONE)
        cls.brackets["read"] = cls.bracket("set_frame+appearance", READ_COMMAND)
        cls.brackets["edit"] = cls.bracket("edit_pose", EDIT_COMMAND)

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()


    @classmethod
    def ask(cls, request):
        return cls.port.ask_json(request)

    @classmethod
    def run_command(cls, code):
        return cls.ask({"op": "run_script", "script": "import mmdm\n" + code})

    @classmethod
    def phases(cls):
        answer = run_code(cls.port.port, READ_PHASES)
        if answer.get("status") != "ok":
            raise AssertionError("the phase table did not run: %s" % fold(answer.get("message")))
        block = answer.get("result")
        return block if isinstance(block, dict) else {}

    @classmethod
    def bracket(cls, label, code):
        before = cls.phases()
        cls.reads.append(("%s: before" % label, before))
        answer = cls.run_command(code)
        after = cls.phases()
        cls.reads.append(("%s: after" % label, after))
        delta = delta_of(before, after)
        print("[T102] bracket %s: %s" % (label, code))
        print("[T102]   duration_ms=%r ok=%r refused=%r"
              % (answer.get("duration_ms"), answer.get("ok"), answer.get("refused")))
        for name in PHASE_NAMES:
            reading = delta.get(name) or {}
            print("[T102]   %-24s calls=%-4s ms=%s"
                  % (name, reading.get(CALLS_KEY), reading.get(MS_KEY)))
        return {"label": label, "code": code, "answer": answer, "delta": delta,
                "duration_ms": answer.get("duration_ms")}

    def test_every_phase_of_a_command_is_readable_by_its_own_name(self):
        problems = reading_problems(self.phase_block, "the phase table")
        self.assertEqual(problems, [], "\n".join(problems))
        for name in WINDOW_HALF_PHASES:
            self.assertIn(name, self.phase_block,
                          "the half of one beat that %s is read out of the accumulations by name too: %s"
                          % (name, json.dumps(self.phase_block)))
        print("[T102] the reading names %s" % json.dumps(sorted(self.phase_block)))

    def test_a_table_that_lost_a_name_or_a_cell_is_red(self):
        without = {name: value for name, value in self.phase_block.items() if name != HAND_OVER_PHASE}
        problems = reading_problems(without, "a table with no reading for one half of the beat")
        self.assertTrue(problems, "a table without %s is judged as fine => this criterion spins on nothing"
                                  % HAND_OVER_PHASE)
        self.assertIn(HAND_OVER_PHASE, "\n".join(problems),
                      "when it goes red it has to name the phase that is missing: %s" % problems)
        blanked = json.loads(json.dumps(self.phase_block))
        blanked[UPLOAD_AND_DRAW_PHASE][MS_KEY] = -1
        problems = reading_problems(blanked, "a table whose milliseconds are no total")
        self.assertTrue(problems, "a table carrying %r milliseconds is judged as fine => this criterion"
                                  " spins on nothing" % blanked[UPLOAD_AND_DRAW_PHASE][MS_KEY])
        self.assertIn(UPLOAD_AND_DRAW_PHASE, "\n".join(problems),
                      "when it goes red it has to name the phase whose cell is bad: %s" % problems)


if __name__ == "__main__":
    unittest.main(verbosity=2)
