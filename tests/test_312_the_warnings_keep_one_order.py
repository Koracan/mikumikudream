#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 11：警告按模型下标缓冲、各按自己的顺序去重、再按下标合并（按 code 去重，下标小的先赢）。

这一条判什么：

一、两条臂（串行 / $MMDM_MODEL_THREADS=4）报出来的警告序列逐字相同：同一串 code 与 message，同一个次序。
  "并行只改谁来算，不改这一拍说了什么"就是这一句。
二、两条模型发出同一个 code 时，只有一条留下，而且留下的是下标小的那一份（模型 0）的消息：这条消息
  点名它自己那根"从外部付与"的骨（名字由产品自己的 inspect 从那份 .pmx 读出），点不到模型 1 那一根。
三、反证（改答案里的值：把留下的那一条换成模型 1 的）第二条必红并点名两条消息各自的骨。产品里只有一条路
  （按模型下标合并），"按谁先跑完合并"那个形状从外面伪造不出来，所以那一臂换成了改读数。
四、反证（改答案里的值：把序列里两条对调）第一条必红。

预期值从哪来：那根骨的名字来自产品对那份 .pmx 自己的 inspect；"同一个 code 只留一条"由这一跑里那两条
  消息的存在与否回答（两份模型的 spec 各自把 external_parent 挂在一根不同的骨上）。

判不了什么：不判警告在哪一臂先出现（没有钟）；不判会话那第三层去重（TimelineSession::note_warning
  的 warned_ map）与这里合并的先后关系——它读的是会话自己的日志，不是求值器的这一串；不判物理步进的并行。
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from test_311_the_parallel_arms_hand_over_the_same_bytes import (  # noqa: E402 —— 两臂与样机的唯一一份实现
    FRAMES, GUEST_INDEX, PARALLEL_ENV, SERIAL_ENV, a_run, fold, names_of)

import tmp_root  # noqa: E402 —— 临时文件的唯一落点

TMP = tmp_root.tmp_dir("t311-parallel-arms-312")
SCALE = "small"


def guest_names(scale=SCALE):
    """两份模型那根从外部付与的骨，各自的名字（产品自己 inspect 出来的那份骨表里的第几个）。"""
    return [names[GUEST_INDEX] for names in names_of(TMP, scale)]


def arm(label, env):
    return a_run(TMP, SCALE, label, env)


def sequence(reading):
    return [(code, message) for code, message in reading["warnings"]]


def lines_about(reading, bone):
    return [(code, message) for code, message in reading["warnings"] if bone and bone in message]


def shared_code_problems(reading, guest, where):
    """同一个 code 只留一条，留下的是模型 0 那条消息。"""
    problems = []
    first = lines_about(reading, guest[0])
    second = lines_about(reading, guest[1])
    if len(first) != 1:
        problems.append("%s: the warnings carry %d line(s) about model 0's own bone '%s', expected exactly one:"
                        " that model's state is built once, so its line is said once (%s)"
                        % (where, len(first), guest[0], sequence(reading)))
        return problems
    if len(second) != 0:
        problems.append("%s: the warnings carry %d line(s) about model 1's bone '%s', expected none: two models"
                        " said the same code, so only the smaller model index keeps its line, and this one is the"
                        " line of model 1 (%s)" % (where, len(second), guest[1], sequence(reading)))
    code = first[0][0]
    same = [entry for entry in reading["warnings"] if entry[0] == code]
    if len(same) != 1:
        problems.append("%s: the code '%s' is carried by %d line(s), expected exactly one: one code keeps the"
                        " first line under it, whichever model said it (%s)"
                        % (where, code, len(same), sequence(reading)))
    return problems


class TheWarningsKeepOneOrder(unittest.TestCase):

    def test_the_two_arms_warn_the_same_sequence(self):
        serial = arm("t311-small-serial", SERIAL_ENV)
        parallel = arm("t311-small-parallel", PARALLEL_ENV)
        problems = []
        if sequence(serial) != sequence(parallel):
            problems.append("the parallel arm's warnings are not the serial arm's: it reads %s and %s"
                            % (sequence(serial), sequence(parallel)))
        guest = guest_names()
        if not lines_about(serial, guest[0]) and not lines_about(serial, guest[1]):
            problems.append("neither arm carries a line about either model's own bone (%r / %r): this criterion's"
                            " 'the same sequence' would be a comparison of nothing with nothing (%s)"
                            % (guest[0], guest[1], sequence(serial)))
        print("[T312] A: serial %d line(s) %r, parallel %d line(s) %r"
              % (len(serial["warnings"]), [code for code, _message in sequence(serial)],
                 len(parallel["warnings"]), [code for code, _message in sequence(parallel)]))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_shared_code_keeps_the_smaller_models_line(self):
        guest = guest_names()
        serial = arm("t311-small-serial", SERIAL_ENV)
        parallel = arm("t311-small-parallel", PARALLEL_ENV)
        problems = (shared_code_problems(serial, guest, "the serial arm") +
                    shared_code_problems(parallel, guest, "the parallel arm"))
        print("[T312] B: the shared code %r, the two bones %r / %r, the surviving line about model 0: %r"
              % (lines_about(parallel, guest[0])[0][0] if lines_about(parallel, guest[0]) else None,
                 guest[0], guest[1], lines_about(parallel, guest[0])))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_reading_whose_surviving_line_is_model_1s_is_red(self):
        guest = guest_names()
        control = arm("t311-small-parallel", PARALLEL_ENV)
        self.assertEqual(shared_code_problems(control, guest, "the control arm"), [],
                         "the control arm is not green: the counter-proof would spin on nothing")
        kept = lines_about(control, guest[0])
        self.assertEqual(len(kept), 1, "the control arm carries %d line(s) about model 0's bone '%s', so there is"
                                       " no line to swap" % (len(kept), guest[0]))
        #   把留下的那一条换成模型 1 的：这正是"按谁先跑完合并"那个形状（模型 1 先跑完）。
        dropped = lines_about(control, guest[1])
        if dropped:
            raise AssertionError("the control arm already carries a line about model 1's bone '%s', so this"
                                 " counter-proof could not tell the two apart: %s" % (guest[1], sequence(control)))
        swapped = dict((code, message.replace(guest[0], guest[1])) for code, message in kept)
        doctored = {"warnings": [entry for entry in control["warnings"] if entry[0] != kept[0][0]]
                                + [(kept[0][0], swapped[kept[0][0]])]}
        red = shared_code_problems(doctored, guest, "a reading whose surviving line is model 1's")
        self.assertTrue(red, "the models' warnings were merged in finish order and no judgement says which line"
                             " survived a shared code: the small index does not win (%s)" % sequence(doctored))
        self.assertIn(guest[1], " ".join(red), "the red did not name model 1's bone '%s': %s"
                      % (guest[1], "\n".join(red)))
        print("[T312] C: swapped %r -> %s" % (kept[0][1][:80], fold(red[0], 300)))

    def test_a_doctored_sequence_is_red(self):
        serial = arm("t311-small-serial", SERIAL_ENV)
        parallel = arm("t311-small-parallel", PARALLEL_ENV)
        doctored = {"warnings": list(parallel["warnings"])}
        doctored["warnings"] = list(reversed(doctored["warnings"]))
        problems = []
        if doctored["warnings"] != serial["warnings"]:
            problems.append("a doctored sequence (the same lines in the other order) is not the serial arm's: %s vs %s"
                            % (doctored["warnings"], serial["warnings"]))
        self.assertTrue(problems, "two warning sequences in different orders were called the same: the first"
                                  " criterion cannot tell an order from another")
        print("[T312] D: a doctored sequence %s" % fold(problems[0], 300))


if __name__ == "__main__":
    unittest.main(verbosity=2)
