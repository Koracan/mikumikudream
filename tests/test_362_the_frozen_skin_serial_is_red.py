#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 14 的反证：把逐模型的蒙皮号冻住，第 1 条与第 3 条必红，而两臂的字节与摘要逐位相同。

产品级注入 $MMDM_SKIN_SERIAL_FROZEN=1 让"这一份蒙皮是不是那一份"永远答不上来：求值器于是不认识自己留下的
结果，每一个读者都各蒙一遍。它只改读数（逐模型 skins 与 skinned_vertices 那两格），不改一个字节。

四条判据：

一、产品自己说它在注入下跑：那一趟的 stderr 有一行 [WARN] ... TEST INJECTION ...，点名这个变量。
二、第 1 条（同一帧的第二个读者不再付）在注入臂上红，判词点名 model 0：2 而不是 1。
三、第 3 条（只有蒙皮输入动了的那一份重蒙）在注入臂上红：两份都读 2，静置那一份本该读 1。
四、两臂逐位相同：每一帧的摘要与逐模型那几行除 skins 以外的每一格都一样 —— 注入只让同一份结果被多算一遍，
   不让它变成另一个答案。

判不了什么

- 不判"最坏情况"：注入臂上红的是"付了第二次钱"，不是"算错了"。算错的臂这一票没有，因为共用的那一份就是第一次
  算出来的那一份。
- 不判墙钟：这一次多付的代价不进任何读数。
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root  # noqa: E402
from test_361_the_skins_are_shared import (  # noqa: E402
    MOVING_FRAME,
    OTHER_FRAME,
    SKIN_FROZEN_INJECTION,
    a_run,
    fold,
    moved_one_problems,
    named_digest,
    once_run,
    second_reader_problems,
    skins_of,
    twice_run,
    two_frames_run,
)

#   这一支的 scratch 是自己的那一个落点：两支模块共用一份目录时，一个进程删掉另一个刚要读的那份报告，
#   读出来的就是"这一跑没写报告"（不是产品的问题，是两支模块抢同一个文件名）。
TMP = tmp_root.tmp_dir("t362-frozen-skin-serial")

INJECTED = {SKIN_FROZEN_INJECTION: "1"}


def injected_run(label, scrub, digest):
    return a_run(label, scrub, digest, env_extra=INJECTED, where=TMP)


def injected_twice_run():
    return injected_run("twice-injected", "%d,%d" % (MOVING_FRAME, MOVING_FRAME), str(MOVING_FRAME))


def injected_two_frames_run():
    return injected_run("two-frames-injected", "%d,%d" % (MOVING_FRAME, OTHER_FRAME),
                        "%d,%d" % (MOVING_FRAME, OTHER_FRAME))


def rows_without_the_skin_count(document):
    rows = []
    for row in document.get("model_usage") or []:
        row = dict(row)
        row.pop("skins", None)
        rows.append(row)
    totals = dict(document.get("model_usage_totals") or {})
    totals.pop("skins", None)
    return {"rows": rows, "totals": totals}


def the_injection_is_noticed_problems(run, where):
    """一：产品自己说它在注入下跑。"""
    notices = [line for line in run["stderr"].splitlines() if "TEST INJECTION" in line]
    if not any(SKIN_FROZEN_INJECTION in line for line in notices):
        return ["%s: the injected run names no [WARN] line about the injection it ran under (its stderr is %r)"
                % (where, fold(run["stderr"]))]
    return []


def unchanged_bytes_problems(control, injected, where):
    """四：两臂的摘要与逐模型那几格（除 skins 以外）逐位相同。"""
    problems = []
    if control["document"].get("named_digests") != injected["document"].get("named_digests"):
        problems.append("%s: the injected run named other frame digests (%r) than the control run (%r): the"
                        " injection is only allowed to charge the second skin again, not to change the bytes"
                        % (where, injected["document"].get("named_digests"),
                           control["document"].get("named_digests")))
    if rows_without_the_skin_count(control["document"]) != rows_without_the_skin_count(injected["document"]):
        problems.append("%s: the injected run answers other per-model cells (%r) than the control run (%r): only"
                        " the skin count is allowed to move"
                        % (where, rows_without_the_skin_count(injected["document"]),
                           rows_without_the_skin_count(control["document"])))
    return problems


class TheFrozenSkinSerialIsRedTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.once = once_run(TMP)
        cls.twice = twice_run(TMP)
        cls.two_frames = two_frames_run(TMP)
        cls.injected_twice = injected_twice_run()
        cls.injected_two_frames = injected_two_frames_run()

    def test_the_product_says_the_injection_is_on(self):
        """一：产品自己那一行。"""
        problems = the_injection_is_noticed_problems(self.injected_twice, "the injected run")
        self.assertEqual(problems, [], "\n".join(problems))
        notices = [line for line in self.injected_twice["stderr"].splitlines() if "TEST INJECTION" in line]
        print("[T362] A: %s" % fold(notices[0] if notices else "", 240))

    def test_the_control_arm_passes_the_criterion(self):
        """二的前半：不注入时第二条是绿的，否则红的是判据本身。"""
        problems = second_reader_problems(self.once, self.twice, "the control arm")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T362] B: the control arm: one reader %r -> two readers %r"
              % (skins_of(self.once["document"], "one reader"),
                 skins_of(self.twice["document"], "two readers")))

    def test_the_second_reader_of_the_same_frame_is_red(self):
        """二：注入臂上同一帧的第二个读者又付了一次钱。"""
        red = second_reader_problems(self.once, self.injected_twice, "the injected run")
        self.assertTrue(red, "the injected run pays the same skin twice and is still judged as shared")
        self.assertIn("model 0", " ".join(red))
        injected_skins = skins_of(self.injected_twice["document"], "the injected run")
        self.assertEqual(injected_skins, [2, 2],
                         "the injected run reads %r for two readers of one frame, expected [2, 2]: this arm has to"
                         " be the double payment it is judged as" % (injected_skins,))
        print("[T362] C: injected one reader %r -> two readers %r -> %s"
              % (skins_of(self.once["document"], "one reader"), injected_skins, red[0][:200]))

    def test_the_model_that_did_not_move_is_red(self):
        """三：注入臂上静置的那一份也重蒙了。"""
        red = moved_one_problems(self.injected_two_frames, "the injected run")
        self.assertTrue(red, "the injected run skins the model that did not move again and is still judged as"
                             " paying only for what changed")
        self.assertIn("scene index 1", " ".join(red))
        control_skins = skins_of(self.two_frames["document"], "the control arm")
        self.assertEqual(control_skins, [2, 1],
                         "the control arm reads %r, expected [2, 1]: this arm needs the two models to differ"
                         % (control_skins,))
        print("[T362] D: control %r -> injected %r -> %s"
              % (control_skins, skins_of(self.injected_two_frames["document"], "the injected run"), red[0][:200]))

    def test_the_two_arms_hand_over_the_same_bytes(self):
        """四：两臂的摘要与逐模型那几格逐位相同。"""
        problems = unchanged_bytes_problems(self.twice, self.injected_twice, "the injected run")
        problems += unchanged_bytes_problems(self.two_frames, self.injected_two_frames, "the two-frame run")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T362] E: both arms name frame %d %s and frame %d %s"
              % (MOVING_FRAME, named_digest(self.injected_twice["document"], MOVING_FRAME, "the injected run"),
                 OTHER_FRAME, named_digest(self.injected_two_frames["document"], OTHER_FRAME, "the injected run")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
