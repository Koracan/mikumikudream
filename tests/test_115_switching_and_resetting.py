#!/usr/bin/env python3
"""第四刀（票 07）：删掉的两条是第三次切换的幂等与其红臂，它与"切回来保留它原有的世界"那一对判同一件事。重新立的条件：第三次切换落点与第二次不同。

读数不出现在别处：动作自己打的那几行账进 result 的 account，跑完之后的会话状态进 result 的 state。
"""
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import json
import os
import sys
import unittest


HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _extra in (HERE, TOOLS):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

from door_support import door_script   # noqa: E402
from test_92_control_port import Port           # noqa: E402

from switch_reset_support import (CURRENT_STATE,
                               DEEP,
                               EXPORT,
                               MODEL,
                               MOTION,
                               REAL_TIME,
                               REBUILT,
                               REPLAYED,
                               REQUESTS,
                               STEPPER_STEPS,
                               TMP,
                               WALK,
                               WORLD_FRAME,
                               WORLD_START,
                               fields,
                               fold,
                               log_line,
                               number_of,
                               run_an_action,
                               run_port_script,
                               state_of,
                               step_pair)


def switch_back_problems(label, log, before_state, after_state):
    problems = []
    got = fields(log)
    before_world = number_of(before_state, "world_frame", -2)
    if after_state.get("preview") != REAL_TIME:
        problems.append("%s: after switching back the cell reads %r, not %r"
                        % (label, after_state.get("preview"), REAL_TIME))
    if got.get(WORLD_START) != CURRENT_STATE:
        problems.append("%s: the switch's own reading says %s=%r, not %r"
                        % (label, WORLD_START, got.get(WORLD_START), CURRENT_STATE))
    if got.get(REBUILT) != "0" or got.get(REQUESTS) != "0":
        problems.append("%s: switching back to the real-time preview claims %s=%r %s=%r: this way must KEEP the world"
                        " it has (it is neither a rebuild nor a rewind)"
                        % (label, REBUILT, got.get(REBUILT), REQUESTS, got.get(REQUESTS)))
    if got.get(REPLAYED) != "none":
        problems.append("%s: switching back replayed %r: the real-time preview must not replay anything"
                        % (label, got.get(REPLAYED)))
    was, now = step_pair(log, WORLD_FRAME)
    if was != before_world or now != number_of(after_state, "world_frame", -2) or was != now:
        problems.append("%s: the world frame moved over the switch (%s=%r, the state says %r before and %r after):"
                        " switching back must leave the world where it is"
                        % (label, WORLD_FRAME, got.get(WORLD_FRAME), before_world, after_state.get("world_frame")))
    steps_was, steps_now = step_pair(log, STEPPER_STEPS)
    if steps_was is None or steps_was != steps_now:
        problems.append("%s: the world's step ledger moved over the switch (%s=%r): the world was re-seeded instead"
                        " of being carried on" % (label, STEPPER_STEPS, got.get(STEPPER_STEPS)))
    return problems


class TheSwitchAndTheResetTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.port = Port(label="t115-switch")
        if cls.port.port is None:
            raise AssertionError("the window opened no control port at all: %s" % fold("\n".join(cls.port.lines)))
        answer = cls.script(door_script(MODEL, MOTION))
        if not answer.get("status") == "ok":
            raise AssertionError("the fixture did not load: %s" % fold(json.dumps(answer)))

        cls.to_real_time = cls.act("set_preview", name=REAL_TIME)
        #   走一帧就点一张画面（探针与控件那一侧都不替任何人踢拍）：走过三帧之后实时预览的世界才真的带着
        #   一段历史，"切回来保留它原有的世界"那一条才有东西可保。
        for frame in WALK:
            cls.walk(cls.script("mmdm.invoke_operator('set_frame', frame=%d)['data']\n"
                                "mmdm.invoke_operator('flush')['data']" % frame), frame)
        cls.before_switch = state_of(cls.script("mmdm.invoke_operator('state')['data']"))

        cls.to_export = cls.act("set_preview", name=EXPORT)
        cls.to_export_log = log_line(cls.to_export)
        cls.after_export = state_of(cls.to_export)

        cls.back = cls.act("set_preview", name=REAL_TIME)
        cls.back_log = log_line(cls.back)
        cls.after_back = state_of(cls.back)

        for name, answer in (("set_preview(real-time)", cls.to_real_time),
                             ("set_preview(export)", cls.to_export),
                             ("set_preview(real-time) again", cls.back)):
            if answer.get("status") != "ok":
                raise AssertionError("%s did not run: %s" % (name, fold(json.dumps(answer))))
        print("[T115] the switch to the export preview: %s" % fold(cls.to_export_log, 800))
        print("[T115] the switch back to the real-time preview: %s" % fold(cls.back_log, 600))
        print("[T115] the world after the switch back: cursor %s world %s (it was %s / %s in the export preview)"
              % (cls.after_back.get("frame"), cls.after_back.get("world_frame"),
                 cls.after_export.get("frame"), cls.after_export.get("world_frame")))

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    @classmethod
    def walk(cls, answer, frame):
        """走一帧的两步（一条写调用 + 一次点名）都得真的跑起来：一次拒绝在这里就是这一跑的意外。"""
        if answer.get("status") != "ok":
            raise AssertionError("the walk to frame %d did not run: %s" % (frame, fold(json.dumps(answer))))

    @classmethod
    def script(cls, code):
        return run_port_script(cls.port, code)

    @classmethod
    def act(cls, operator, **params):
        return run_an_action(cls.port, operator, params)

    def test_switching_back_keeps_the_world_it_has(self):
        problems = switch_back_problems("the switch back to the real-time preview", self.back_log,
                                        self.after_export, self.after_back)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_switch_back_that_reseeds_the_world_turns_that_criterion_red(self):
        control = switch_back_problems("the switch back to the real-time preview", self.back_log,
                                       self.after_export, self.after_back)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        rebuilt = self.back_log.replace(REBUILT + "=0", REBUILT + "=1")
        self.assertNotEqual(rebuilt, self.back_log, "the anchor for this counter-proof is not in the reading")
        problems = switch_back_problems("the switch back to the real-time preview", rebuilt,
                                        self.after_export, self.after_back)
        self.assertTrue(problems, "a switch back that rebuilt the world is still judged as fine")
        self.assertIn(REBUILT, "\n".join(problems))
        moved = dict(self.after_back)
        moved["world_frame"] = DEEP + 3
        problems = switch_back_problems("the switch back to the real-time preview", self.back_log,
                                        self.after_export, moved)
        self.assertTrue(problems, "a switch back that moved the world frame is still judged as fine")
        self.assertIn(WORLD_FRAME, "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
