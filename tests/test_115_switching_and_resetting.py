#!/usr/bin/env python3
"""第四刀（票 07）：删掉的两条是第三次切换的幂等与其红臂，它与"切回来保留它原有的世界"那一对判同一件事。重新立的条件：第三次切换落点与第二次不同。"""
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import json
import os
import re
import subprocess
import sys
import unittest


HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _extra in (HERE, TOOLS):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

import hashing  # noqa: E402
from test_13_gui_shell import gui_environment   # noqa: E402
from test_92_control_port import Port           # noqa: E402

import tmp_root                                 # noqa: E402

from switch_reset_support import (CURRENT_STATE,
                               DEEP,
                               EVALUATIONS,
                               EXPORT,
                               HEX64,
                               LAG_FRAME,
                               MODEL,
                               MOTION,
                               REAL_TIME,
                               REASON,
                               REASONS,
                               REBUILT,
                               REPLAYED,
                               REQUESTS,
                               RESEEDED_AT,
                               ROOT,
                               START_FRAME,
                               STEPPER_STEPS,
                               TMP,
                               WALK,
                               WORLD_FRAME,
                               WORLD_START,
                               bit_for_bit_problems,
                               fields,
                               fold,
                               log_line,
                               number_of,
                               problems_named,
                               run_port_script,
                               sha256_file,
                               step_pair,
                               the_from_the_start_arm)


def switch_to_export_problems(label, log, state, wanted_frame, start_frame):
    problems = []
    got = fields(log)
    if state.get("preview") != EXPORT:
        problems.append("%s: after the switch the session's cell reads %r, not %r (the command says it switched and"
                        " the cell says otherwise)" % (label, state.get("preview"), EXPORT))
    if number_of(state, "frame", -1) != wanted_frame:
        problems.append("%s: the cursor stands at frame %r, not %d: this criterion judged another frame"
                        % (label, state.get("frame"), wanted_frame))
    if number_of(state, "world_frame", -2) != wanted_frame:
        problems.append("%s: the state's %s cell reads %r while the cursor is at %r - the world was NOT brought"
                        " along (a switch that only changes the cell is exactly the silent stall this criterion"
                        " exists for)" % (label, WORLD_FRAME, state.get("world_frame"), state.get("frame")))
    if got.get(WORLD_START) != START_FRAME:
        problems.append("%s: the switch's own reading says %s=%r, not %r"
                        % (label, WORLD_START, got.get(WORLD_START), START_FRAME))
    if got.get(REBUILT) != "1":
        problems.append("%s: the switch's own reading says %s=%r while the world must have been discarded (the old"
                        " world still carries its own history)" % (label, REBUILT, got.get(REBUILT)))
    if got.get(REQUESTS) != "1":
        problems.append("%s: the switch's own reading says %s=%r, not 1: the rebuild must have gone through the one"
                        " explicit request (the export policy's own judgment)"
                        % (label, REQUESTS, got.get(REQUESTS)))
    if got.get(REASON) not in REASONS:
        problems.append("%s: the switch's own reading names %s=%r, which is not one of the three judgments %r -"
                        " nobody can tell why the world was discarded"
                        % (label, REASON, got.get(REASON), list(REASONS)))
    if got.get(REPLAYED) != "%d->%d" % (start_frame, wanted_frame):
        problems.append("%s: the switch's own reading says %s=%r while it must have run continuously from the start"
                        " frame %d to frame %d (with the pre-roll, which is part of that world's seed)"
                        % (label, REPLAYED, got.get(REPLAYED), start_frame, wanted_frame))
    return problems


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



def must_differ_problems(label, left, right, what, why):
    if not left or not right:
        return ["%s: one of the two %s readings is empty (%r / %r): nothing was compared"
                % (label, what, str(left)[:16], str(right)[:16])]
    if left == right:
        return ["%s: the two %s readings are the same (%s): %s" % (label, what, str(left)[:16], why)]
    return []




def reset_at_the_cursor_problems(label, log, before_state, after_state, cursor, substeps):
    problems = []
    got = fields(log)
    world_before = number_of(before_state, "world_frame", -2)
    if got.get(RESEEDED_AT) != str(cursor):
        problems.append("%s: the reset says %s=%r while the session stands on frame %d (the world was at %r):"
                        " the reseed must land on the frame the session stands on, not on the frame the world"
                        " happens to be on (this criterion compares those two frames)"
                        % (label, RESEEDED_AT, got.get(RESEEDED_AT), cursor, world_before))
    was, now = step_pair(log, WORLD_FRAME)
    if was != world_before or now != cursor:
        problems.append("%s: the world frame ledger reads %s=%r while the world was on %r and the cursor is on %d:"
                        " the world must be brought to the frame the session stands on"
                        % (label, WORLD_FRAME, got.get(WORLD_FRAME), world_before, cursor))
    if world_before == cursor:
        problems.append("%s: this arm is not the lagging one (the world was already on the cursor frame %d):"
                        " the criterion would spin idle" % (label, cursor))
    evaluations = step_pair(log, EVALUATIONS)
    if evaluations[0] is None:
        problems.append("%s: the reset reports no evaluation ledger (%s=%r): nobody can tell whether the frames"
                        " between the world and the cursor were replayed"
                        % (label, EVALUATIONS, got.get(EVALUATIONS)))
    elif evaluations[1] - evaluations[0] != 1:
        problems.append("%s: the reset evaluated %d frame(s) (%s=%r): reseeding on the cursor frame is ONE"
                        " evaluation, a replay from the world's frame would be %d (this criterion compares those"
                        " two counts)"
                        % (label, evaluations[1] - evaluations[0], EVALUATIONS, got.get(EVALUATIONS),
                           cursor - max(world_before, 0) + 1))
    steps_was, steps_now = step_pair(log, STEPPER_STEPS)
    if steps_was is None or steps_now is None:
        problems.append("%s: the reset's step ledger does not read back (%s=%r)"
                        % (label, STEPPER_STEPS, got.get(STEPPER_STEPS)))
    else:
        if steps_now != substeps:
            problems.append("%s: after the reset the world has taken %d step(s) while this frame is %d substep(s)"
                            " (%s=%r): the real-time copy carries no seed transient, so a reseed here must land"
                            " on exactly the substeps of this frame - %d means the pre-roll ran (this criterion"
                            " compares those two numbers)"
                            % (label, steps_now, substeps, STEPPER_STEPS, got.get(STEPPER_STEPS), substeps + 220))
        if steps_now >= steps_was:
            problems.append("%s: the step ledger did not drop (%s=%r): the world was NOT discarded"
                            % (label, STEPPER_STEPS, got.get(STEPPER_STEPS)))
    if got.get(WORLD_START) != CURRENT_STATE:
        problems.append("%s: the reset says %s=%r - it only does anything in the real-time preview"
                        % (label, WORLD_START, got.get(WORLD_START)))
    if number_of(after_state, "frame", -1) != cursor:
        problems.append("%s: the cursor moved over the reset (%d -> %r): it must not move"
                        % (label, cursor, after_state.get("frame")))
    if number_of(after_state, "world_frame", -2) != cursor:
        problems.append("%s: after the reset the world does not stand on the cursor frame (%r, the cursor is %d)"
                        % (label, after_state.get("world_frame"), cursor))
    if (after_state.get("undo_depth"), after_state.get("undo_cursor")) != \
       (before_state.get("undo_depth"), before_state.get("undo_cursor")):
        problems.append("%s: the undo stack moved over the reset (%r/%r -> %r/%r): it is NOT an edit"
                        % (label, before_state.get("undo_depth"), before_state.get("undo_cursor"),
                           after_state.get("undo_depth"), after_state.get("undo_cursor")))
    return problems



def reset_problems(label, log, before_state, after_state, digest_before, digest_after,
                   product_before, product_after, sha_before, sha_after):
    problems = []
    got = fields(log)
    frame = number_of(before_state, "frame", -1)
    if got.get(WORLD_START) != CURRENT_STATE:
        problems.append("%s: the reset says %s=%r - it only does anything in the real-time preview"
                        % (label, WORLD_START, got.get(WORLD_START)))
    if got.get(RESEEDED_AT) != str(frame):
        problems.append("%s: the reset says %s=%r while the cursor stands at frame %r: the reseed must land on the"
                        " frame the session stands on" % (label, RESEEDED_AT, got.get(RESEEDED_AT), frame))
    if got.get(REQUESTS) != "1":
        problems.append("%s: the reset says %s=%r, not 1: it must be exactly one explicit rebuild request through"
                        " that seam" % (label, REQUESTS, got.get(REQUESTS)))
    was, now = step_pair(log, WORLD_FRAME)
    if was != frame or now != frame:
        problems.append("%s: the reset moved the world frame (%s=%r, the cursor is at %d): the frame number must not"
                        " move" % (label, WORLD_FRAME, got.get(WORLD_FRAME), frame))
    steps_was, steps_now = step_pair(log, STEPPER_STEPS)
    if steps_was is None or steps_now is None:
        problems.append("%s: the reset's own step ledger does not read back (%s=%r): nobody can tell whether the"
                        " world was discarded" % (label, STEPPER_STEPS, got.get(STEPPER_STEPS)))
    elif steps_now >= steps_was:
        problems.append("%s: the world's step ledger did not drop (%s=%r): the world was NOT discarded, so this is"
                        " not a reseed" % (label, STEPPER_STEPS, got.get(STEPPER_STEPS)))
    if number_of(after_state, "frame", -1) != frame:
        problems.append("%s: the cursor moved over the reset (%r -> %r)"
                        % (label, frame, after_state.get("frame")))
    if (after_state.get("undo_depth"), after_state.get("undo_cursor")) != \
       (before_state.get("undo_depth"), before_state.get("undo_cursor")):
        problems.append("%s: the undo stack moved over the reset (%r/%r -> %r/%r): it is NOT an edit"
                        % (label, before_state.get("undo_depth"), before_state.get("undo_cursor"),
                           after_state.get("undo_depth"), after_state.get("undo_cursor")))
    if digest_before != digest_after or not digest_before:
        problems.append("%s: the edit-data digest moved over the reset (%s -> %s): the action's bytes must not change"
                        " by one byte" % (label, str(digest_before)[:16], str(digest_after)[:16]))
    if product_before != product_after or not product_before:
        problems.append("%s: the product's sha256 moved over the reset (%s -> %s): the delivered bytes must not"
                        " change by one byte" % (label, str(product_before)[:16], str(product_after)[:16]))
    problems += must_differ_problems(label, sha_before, sha_after, "frame readings",
                                     "the world must really have changed: the reseed discarded its history")
    return problems


def reset_refusal_problems(label, answer, cell, wanted_cell):
    problems = []
    if answer.get("ok"):
        problems.append("%s: the reset was ACCEPTED in the %r preview (it must only do anything in the %r one)"
                        % (label, cell, wanted_cell))
    if number_of(answer, "exit_code", -1) != 2:
        problems.append("%s: the refusal carries exit_code=%r (a refusal means nothing was done: 2)"
                        % (label, answer.get("exit_code")))
    text = " ".join(str(answer.get(key) or "") for key in ("refusal", "text", "traceback"))
    if "reset" not in text:
        problems.append("%s: the refusal does not name the command it refused: %s" % (label, fold(text, 400)))
    if cell not in text:
        problems.append("%s: the refusal does not name the preview this session is in (%r): %s"
                        % (label, cell, fold(text, 400)))
    if wanted_cell not in text:
        problems.append("%s: the refusal does not name the preview where this command does anything (%r): %s"
                        % (label, wanted_cell, fold(text, 400)))
    return problems



#   这里原来有三条读 timeline_world.cpp 与 physics_stepper.h 的文本的判据（request_rebuild( 只许两处调用、
#   重置的函数体里不许出现判断词、共用器械里不许出现预览的名字），连同上面对它们做反证的两条。
#   按 ADR-0045 的次序换成读数：
#     原来拦：世界重新开始这件事被第二处判断（多一个调用点把世界丢掉），或者重置自己去问那个判断。
#     现在由谁拦：switch_to_export_problems（world_rebuilt=1 rebuild_requests=1 且理由必须是那三个之一）、
#     switch_back_problems 与 reset_problems / reset_at_the_cursor_problems（逐步账本只许在报出来的请求
#     那一侧动：切回来不许动，重置必须掉下来），加上 reset_refusal_problems（重置在导出预览里被点名拒绝）。
#     重置自己判断的后果是它在实时预览里不再丢世界（那里的判断答案是不重建），reset_problems 会当场红。
#   现在没有谁拦的只剩两件，都是实测过的：
#     一是"多一处请求重建的地方"。把 request_rebuild( 塞进 seek_world（原来那条反证的原样改法）、
#     再塞进切回实时预览那一支，建好再跑本模块，15 条全绿：请求是记账之外发出去的，步账本要等到下一次
#     推进才动，所以那一下落在所有读数的括号之外。要接住它得让世界自己报"我收到过几次重建请求"
#     （器械/产品的读数），那是产品的公共面，不在这张票的边界里。
#     二是共用器械里一个不改变行为的预览名字：外面根本看不出差别，判不了，也不该判。


class TheSwitchAndTheResetTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.port = Port(label="t115-switch")
        if cls.port.port is None:
            raise AssertionError("the window opened no control port at all: %s" % fold("\n".join(cls.port.lines)))
        answer = cls.script("mmdm.invoke_operator('open_model', path=%r)['data']\nmmdm.invoke_operator('open_motion', path=%r)['data']" % (MODEL, MOTION))
        if not answer.get("ok"):
            raise AssertionError("the fixture did not load: %s" % fold(json.dumps(answer)))

        def dump(tag):
            path = os.path.join(TMP, tag + ".jsonl")
            return cls.script("mmdm.invoke_operator('dump_bones', output=%r)['data']" % path), path

        cls.to_real_time = cls.script("mmdm.invoke_operator('set_preview', name=%r)['data']" % REAL_TIME)
        for frame in WALK:
            cls.script("mmdm.invoke_operator('set_frame', frame=%d)['data']\nmmdm.invoke_operator('appearance')['data']" % frame)
        cls.before_switch = cls.script("mmdm.invoke_operator('state')['data']").get("state") or {}
        cls.rt_dump, cls.rt_path = dump("real-time")
        cls.rt_evidence = cls.named("mmdm.invoke_operator('evidence')['data']")
        cls.rt_digest = cls.edit_digest()
        cls.rt_product = cls.rt_evidence.get("product_sha256")

        cls.to_export = cls.script("mmdm.invoke_operator('set_preview', name=%r)['data']" % EXPORT)
        cls.to_export_log = log_line(cls.to_export)
        cls.after_export = cls.to_export.get("state") or {}
        cls.switched_dump, cls.switched_path = dump("switched-once")
        cls.switched_evidence = cls.named("mmdm.invoke_operator('evidence')['data']")
        cls.switched_digest = cls.edit_digest()
        cls.switched_product = cls.switched_evidence.get("product_sha256")

        cls.back = cls.script("mmdm.invoke_operator('set_preview', name=%r)['data']" % REAL_TIME)
        cls.back_log = log_line(cls.back)
        cls.after_back = cls.back.get("state") or {}

        cls.to_export_again = cls.script("mmdm.invoke_operator('set_preview', name=%r)['data']" % EXPORT)
        cls.to_export_again_log = log_line(cls.to_export_again)
        cls.switched_again_dump, cls.switched_again_path = dump("switched-twice")

        cls.back_again = cls.script("mmdm.invoke_operator('set_preview', name=%r)['data']" % REAL_TIME)
        cls.back_again_log = log_line(cls.back_again)
        cls.before_reset = cls.script("mmdm.invoke_operator('state')['data']").get("state") or {}
        cls.reset = cls.script("mmdm.invoke_operator('reset_physics')['data']")
        cls.reset_log = log_line(cls.reset)
        cls.after_reset = cls.reset.get("state") or {}
        cls.reset_dump, cls.reset_path = dump("after-reset")
        cls.reset_evidence = cls.named("mmdm.invoke_operator('evidence')['data']")
        cls.reset_digest = cls.edit_digest()
        cls.reset_product = cls.reset_evidence.get("product_sha256")
        cls.undo_after_reset = cls.script("mmdm.invoke_operator('undo')['data']")

        cls.to_export_for_the_refusal = cls.script("mmdm.invoke_operator('set_preview', name=%r)['data']" % EXPORT)
        cls.refusal_state = cls.to_export_for_the_refusal.get("state") or {}
        cls.refused = cls.script("mmdm.invoke_operator('reset_physics')['data']")
        cls.after_refusal = cls.script("mmdm.invoke_operator('state')['data']").get("state") or {}

        cls.back_for_the_lag = cls.script("mmdm.invoke_operator('set_preview', name=%r)['data']" % REAL_TIME)
        cls.read_at_the_world_frame = cls.script("mmdm.invoke_operator('set_frame', frame=0)['data']\nmmdm.invoke_operator('appearance')['data']")
        cls.lag_world_state = cls.script("mmdm.invoke_operator('state')['data']").get("state") or {}
        cls.move_the_cursor = cls.script("mmdm.invoke_operator('set_frame', frame=%d)['data']" % LAG_FRAME)
        cls.lag_before = cls.script("mmdm.invoke_operator('state')['data']").get("state") or {}
        cls.lag_reset = cls.script("mmdm.invoke_operator('reset_physics')['data']")
        cls.lag_reset_log = log_line(cls.lag_reset)
        cls.lag_after = cls.lag_reset.get("state") or {}
        cls.lag_undo = cls.script("mmdm.invoke_operator('undo')['data']")

        for name, answer in (("set_preview(real-time) for the lagging arm", cls.back_for_the_lag),
                             ("the read at the world frame", cls.read_at_the_world_frame),
                             ("the cursor move", cls.move_the_cursor),
                             ("the reset at the cursor frame", cls.lag_reset)):
            if not answer.get("ok"):
                raise AssertionError("%s did not run: %s" % (name, fold(json.dumps(answer))))

        for name, answer in (("set_preview(real-time)", cls.to_real_time),
                             ("set_preview(export)", cls.to_export),
                             ("set_preview(real-time) again", cls.back),
                             ("set_preview(export) again", cls.to_export_again),
                             ("reset_physics", cls.reset)):
            if not answer.get("ok"):
                raise AssertionError("%s did not run: %s" % (name, fold(json.dumps(answer))))
        print("[T115] the switch to the export preview: %s" % fold(cls.to_export_log, 800))
        print("[T115] the switch back to the real-time preview: %s" % fold(cls.back_log, 600))
        print("[T115] the reset: %s" % fold(cls.reset_log, 700))
        print("[T115] the refused reset in the export preview: rc=%s text=%s"
              % (cls.refused.get("exit_code"), fold(str(cls.refused.get("refusal") or cls.refused.get("text")), 400)))
        print("[T115] the frame-%d bytes: real-time %s | switched once %s | switched twice %s | after the reset %s"
              % (DEEP, sha256_file(cls.rt_path)[:16], sha256_file(cls.switched_path)[:16],
                 sha256_file(cls.switched_again_path)[:16], sha256_file(cls.reset_path)[:16]))
        print("[T115] the world lagging the cursor: cursor %s world %s -> after the reset cursor %s world %s | %s"
              % (cls.lag_before.get("frame"), cls.lag_before.get("world_frame"),
                 cls.lag_after.get("frame"), cls.lag_after.get("world_frame"), fold(cls.lag_reset_log, 500)))

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    @classmethod
    def script(cls, code):
        return run_port_script(cls.port, code)

    @classmethod
    def edit_digest(cls):
        answer = cls.named("mmdm.invoke_operator('digest', scope='edit_data', frame='None', start_frame='None', preview='None')['data']")
        value = str(answer.get("digest_value") or "")
        if not HEX64.match(value):
            raise AssertionError("naming the edit-data digest answered %r, not a sha256: %s"
                                 % (value, fold(json.dumps(answer))))
        return value

    @classmethod
    def named(cls, code):
        answer = cls.script("import json\nprint('NAMED ' + json.dumps(%s, sort_keys=True))" % code)
        if not answer.get("ok"):
            raise AssertionError("the named command did not run: %s" % fold(json.dumps(answer)))
        for line in (answer.get("text") or "").splitlines():
            if line.startswith("NAMED "):
                return json.loads(line[len("NAMED "):])
        raise AssertionError("the script printed no NAMED line: %s" % fold(json.dumps(answer)))

    def sha(self, path):
        return sha256_file(path)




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
