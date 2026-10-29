#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 11：每帧一轮 fan-out（物理写回那半与蒙皮那半合成一轮），工人常驻。

这一条判什么：

一、要蒙皮的那一拍不多花一轮：同一份输入、同一个帧数，两趟只差"要不要蒙皮"（器械的 --no-skin），
  求值器自报的 fan-out 轮次相同。今天那两个半边（物理写回之后的那一半、蒙皮那一半）在调用侧是分开的
  入口，各唤醒一轮就是两次白花 —— 这一条判的正是"它们共用一轮"。
二、一轮的边界：不蒙皮的那一趟付的轮次不超过"每帧两轮"（FK 一轮、物理写回之后一轮）加上建槽那一轮。
三、工人常驻：并行臂自报的线程"起过几次"正好等于它自己的常驻线程数，而它服务的轮次远多于这个数。
  反证那一臂（$MMDM_MODEL_THREADS_SPAWN_PER_ROUND=1：每一轮新建线程）交出同样的字节，但起过的线程数
  每轮都涨 —— 第三条必红并点名两个数。
四、反证（产品级注入 $MMDM_MODEL_THREADS_SKIN_ROUND=1：蒙皮自己单独一轮）第一条必红，并点名多出来的
  那一轮正好是每帧一次。

读数是产品自报的（求值器自己的 threads / resident / starts / rounds / jobs），不是秒表：这一条不取钟，
也不判快慢。快慢只有 bench 与那一趟手工对照在记。

判不了什么：不判并行臂比串行臂快（那是 bench 与手工对照的读数，不作判据）；不判物理步进的并行（按票面
  它仍是串行的，这里也读不到它）；不判模型数超过核数时的收益；不判 GUI 那条路径（这一条全在控制台里）。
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
    FRAMES, PARALLEL_ENV, SERIAL_ENV, SKIN_ROUND_ENV, SPAWN_ENV, a_run, fold, run_arm, whole)

SCALE = "small"
MODELS = 2


def with_skin():
    return a_run(SCALE, "t311-small-parallel", PARALLEL_ENV)


def without_skin():
    return a_run(SCALE, "t311-small-no-skin", PARALLEL_ENV, ("--no-skin",))


def round_problems(skin, no_skin, where):
    """一：要蒙皮的那一拍不多花一轮。"""
    problems = []
    if whole(no_skin["arm"], "rounds", where + " without the skin") != \
            whole(skin["arm"], "rounds", where + " with the skin"):
        problems.append("%s: asking for the skin moved the per-model rounds from %d to %d: the skin pass is woken"
                        " in a round of its own instead of sharing the round of the trip after the physics"
                        " write-back"
                        % (where, whole(no_skin["arm"], "rounds", where), whole(skin["arm"], "rounds", where)))
    return problems


def budget_problems(no_skin, where):
    """二：不蒙皮的那一趟付的轮次不超过每帧两轮加建槽那一轮。"""
    problems = []
    rounds = whole(no_skin["arm"], "rounds", where)
    budget = 2 * FRAMES + MODELS
    if rounds > budget:
        problems.append("%s: this beat paid %d per-model round(s) over %d frame(s), expected at most %d (one FK"
                        " round and one round for the trip after the physics write-back per frame, plus the round"
                        " that builds the %d slot(s)): the per-model work is fanned out more often than this"
                        " shape allows" % (where, rounds, FRAMES, budget, MODELS))
    jobs = whole(no_skin["arm"], "jobs", where)
    if jobs > MODELS * rounds:
        problems.append("%s: this beat ran %d per-model job(s) over %d round(s) with %d model(s): a round runs one"
                        " job per model, so the jobs cannot outnumber the rounds' model slots"
                        % (where, jobs, rounds, MODELS))
    if jobs < MODELS * FRAMES:
        problems.append("%s: this beat ran %d per-model job(s) over %d frame(s) and %d model(s): every frame has to"
                        " walk every model at least once, otherwise the bytes of some frame were never computed"
                        % (where, jobs, FRAMES, MODELS))
    return problems


def resident_problems(reading, where):
    """三：工人常驻 —— 起过的线程数正好等于常驻线程数，而服务的轮次远多于它。"""
    problems = []
    threads = whole(reading["arm"], "threads", where)
    resident = whole(reading["arm"], "resident", where)
    starts = whole(reading["arm"], "starts", where)
    rounds = whole(reading["arm"], "rounds", where)
    if threads < 2 or resident != threads - 1:
        problems.append("%s: the pool reports %d thread(s), %d of its own, expected one worker thread short of"
                        " the number it was asked for (%r)" % (where, threads, resident, reading["arm"]))
    if starts != resident:
        problems.append("%s: the pool started %d thread(s) in all and keeps %d of its own: a pool that starts a"
                        " thread per round says so here (%r)" % (where, starts, resident, reading["arm"]))
    if rounds <= resident:
        problems.append("%s: the pool served %d round(s) with %d thread(s): this arm never woke them more than"
                        " once, so 'they stay' would be a statement about one round"
                        % (where, rounds, resident))
    return problems


class OneRoundPerBeatAndResidentWorkers(unittest.TestCase):

    def test_asking_for_the_skin_adds_no_round(self):
        skin = with_skin()
        no_skin = without_skin()
        problems = round_problems(skin, no_skin, "this beat")
        if not os.path.getsize(skin["skinned"]):
            problems.append("the arm that asks for the skin wrote %d skinned byte(s): this criterion's two arms"
                            " would be the same arm twice" % os.path.getsize(skin["skinned"]))
        if os.path.getsize(no_skin["skinned"]):
            problems.append("the arm that asks for NO skin still wrote %d skinned byte(s): the knob this criterion"
                            " turns does not turn anything" % os.path.getsize(no_skin["skinned"]))
        print("[T313] A: rounds with the skin %s, without it %s; jobs %s / %s; skinned bytes %s / %s"
              % (skin["arm"].get("rounds"), no_skin["arm"].get("rounds"), skin["arm"].get("jobs"),
                 no_skin["arm"].get("jobs"), skin["bytes"].get("skinned_bytes"),
                 no_skin["bytes"].get("skinned_bytes")))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_beat_pays_at_most_two_rounds(self):
        no_skin = without_skin()
        problems = budget_problems(no_skin, "this beat")
        print("[T313] B: %d frame(s) x %d model(s): rounds=%s jobs=%s (the budget is %d round(s) and %d job(s))"
              % (FRAMES, MODELS, no_skin["arm"].get("rounds"), no_skin["arm"].get("jobs"), 2 * FRAMES + MODELS,
                 MODELS * (2 * FRAMES + 1)))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_workers_stay_resident(self):
        parallel = with_skin()
        problems = resident_problems(parallel, "the parallel arm")
        print("[T313] C: threads %s, resident %s, starts %s, rounds %s"
              % (parallel["arm"].get("threads"), parallel["arm"].get("resident"), parallel["arm"].get("starts"),
                 parallel["arm"].get("rounds")))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_pool_that_starts_a_thread_per_round_is_named(self):
        parallel = with_skin()
        spawned = run_arm(SCALE, "t311-small-spawn", SPAWN_ENV)
        red = resident_problems(spawned, "the spawned-rounds run")
        self.assertTrue(red, "a pool that starts its threads every round and one that keeps them report the same"
                             " numbers: the reading cannot tell them apart (%r)" % spawned["arm"])
        self.assertIn("thread(s) in all", " ".join(red), "the red did not name the thread count it read: %s"
                      % "\n".join(red))
        self.assertEqual(resident_problems(parallel, "the control arm"), [],
                         "the control arm is not green: the counter-proof would spin on nothing")
        #   这一臂的字节与常驻那一臂相同：红的是线程怎么起，不是结果换了。
        with open(spawned["bones"], "rb") as left, open(parallel["bones"], "rb") as right:
            self.assertEqual(left.read(), right.read(),
                             "the two pools handed over different bone matrices: this counter-proof would be red"
                             " for a reason that is not the thread count")
        print("[T313] D: a thread per round -> starts %s over %s round(s), resident %s; the same bytes as the"
              " resident pool" % (spawned["arm"].get("starts"), spawned["arm"].get("rounds"),
                                  spawned["arm"].get("resident")))

    def test_the_injection_that_skins_alone_is_red(self):
        no_skin = without_skin()
        skin = with_skin()
        alone = run_arm(SCALE, "t311-small-skin-round", SKIN_ROUND_ENV)
        red = round_problems(alone, no_skin, "the injected run")
        self.assertTrue(red, "the skin pass was woken in a round of its own and no judgement says so: %r vs %r"
                        % (alone["arm"].get("rounds"), no_skin["arm"].get("rounds")))
        extra = whole(alone["arm"], "rounds", "the injected run") - whole(no_skin["arm"], "rounds", "the control")
        self.assertEqual(extra, FRAMES, "the injected run paid %d round(s) more than the control over %d frame(s),"
                                        " expected exactly one more per frame: %s" % (extra, FRAMES, fold(red[0], 300)))
        self.assertEqual(round_problems(skin, no_skin, "the good run"), [],
                         "the control arm is not green: the counter-proof would spin on nothing")
        print("[T313] E: divergent %s" % fold(red[0], 320))


if __name__ == "__main__":
    unittest.main(verbosity=2)
