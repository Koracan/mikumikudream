#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程（**一次**：整串 op 都跑在同一台窗口上），所以它在
#   tests/run_all_collect.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算 —— 那次冷启数是 worker 数出来的
#   （数在 subprocess.Popen 那条缝上），不是按耗时估的。一台窗口跑完整串 op 是这笔预算小的原因。
"""一条会话命令的时间花在哪几相上：按需的读数，与它与 duration_ms 的同量级。

判的是**行为与集合**，不判措辞：

* **七个相位按名字读得到**：一台**没有真窗口**的会话（离屏窗口，state.has_window 为假）上，
  那条按需的只读请求（op=phases）报出六个名字各自的**两条**读数 —— 跑过几次（calls）与一共多少
  毫秒（ms）。名字是稳定名，判据按名字取值、不按位置。
* **常规答案里一格都不带**：判的是**集合** —— 一条 run_script 答案与一条 phases 答案的顶层键集
  之差**只有** phases 这一格；status 与 widgets 的答案里也没有它。
* **累计，不是逐请求**：同一相位的两条读数在一串读取之间**只增不减**。
* **同量级**：一个括号里那一条请求的 duration_ms 与那七个相位在这段区间里的差之和，先**把原始
  数字打出来**，再判成对的下界与上界。括号里那一条读请求 = 挪游标 + 点名要那一帧要画的那批字节
  （挪游标自己什么都不算，所以耗时的那些步骤只有点名那一步才会进相里）。（量在醒着的机器上；
  这台机器的原始数字就在断言前面那一行。）
* **反证能红**：同一条判据函数喂给"累计没了"（六相全零）的一份读数必须红，并点名它判的是什么。

harness 与别处共用：起窗口、发请求、收答案都是 tests/test_92_control_port.py 那个 Port（同一形状，
一个窗口跑完整串 op）；真资产由 tests/ground_truth.py 定位（缺 ⇒ 红，不 skip）。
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

import ground_truth                                   # noqa: E402 —— 真资产的定位与红契约
from test_92_control_port import Port                  # noqa: E402 —— 既有那个起真窗口的 harness

#: 那七个相位的稳定名（产品那边同一组名字；判据按名字取值，所以这里也按名字写一份期望）。
PHASE_NAMES = ("edit_digest", "motion_encode", "viewport_assembly", "evaluation_replay",
               "state_and_log", "outline_and_live_range", "real_time_world_advance")
#: 那条按需的只读请求，以及它多出来的那一格的名字。
PHASES_OP = "phases"
#: 那两条读数的名字（计数与毫秒）。
CALLS_KEY = "calls"
MS_KEY = "ms"
#: 一个括号里那**一条**请求：先挪游标到 500，再点名要那一帧要画的那批字节（读那条路），
#: 另一条括号改一个键（编辑命令）。
#: 为什么括号里要带那条**点名**的读：挪游标那条路（set_frame）按规格**什么都不算** —— 世界只在
#: 有人点名要一个需要它的读数时才走过去。所以"这个括号的耗时花在哪一相上"只有把点名那一步包进来
#: 才量得到：只挪游标的话，括号里剩下的全是**每次调用**的地板（Python 层、端口、收尾），而地板
#: 不进任何相，量出来的比例判的是地板。为什么擦到 500 而不是第 5 帧：一条**什么都没改**的命令不再
#: 重算整份编辑数据摘要，于是近处的擦洗里相里那几步也只剩装配那几十毫秒。到第 500 帧时，这个括号
#: 的耗时真的是相里那一步（连续重放到这一帧 + 装配），这条判据量的就又是它本来要量的事了。
READ_COMMAND = "mmdm.session.set_frame(500)\nmmdm.session.appearance()"
EDIT_COMMAND = "mmdm.session.edit_pose('py', 1.5)"
SELECT_BONE = "mmdm.session.select_bone(0)"
#: 计时是毫秒，而 Python 那一层的固定开销也在毫秒量级 ⇒ 太短的命令没有分辨力，先点名它。
SHORTEST_USEFUL_DURATION_MS = 5
#: 「同量级」那条闸：相位和与 duration_ms 各自不许跑到对方的五分之一以下 / 五倍以上（再加上一个
#: 固定余量，好让 Python / JSON 那一层不计入相位的固定开销不被读成缺陷）。
MAGNITUDE_FACTOR = 5.0
MAGNITUDE_SLACK_MS = 50.0


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def reading_problems(block, label):
    """一块相位读数：六个名字一个不少，每条两格（计数是不小于零的整数、毫秒是不小于零的数）。"""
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
    """两次累计读数之差：按**名字**减，不假设顺序，也不假设只有六个名字。"""
    delta = {}
    for name in sorted(set(before) | set(after)):
        was = before.get(name) if isinstance(before.get(name), dict) else {}
        now = after.get(name) if isinstance(after.get(name), dict) else {}
        delta[name] = {
            CALLS_KEY: int(now.get(CALLS_KEY) or 0) - int(was.get(CALLS_KEY) or 0),
            MS_KEY: round(float(now.get(MS_KEY) or 0.0) - float(was.get(MS_KEY) or 0.0), 6),
        }
    return delta


def phase_sum_ms(delta):
    """那七个相位在这个括号里的毫秒和（不认识的名字不算进来，它们由名字那一半单独判）。"""
    return round(sum(float((delta.get(name) or {}).get(MS_KEY) or 0.0) for name in PHASE_NAMES), 6)


def magnitude_problems(label, duration_ms, total_ms):
    """一个括号：相位和与那条命令的 duration_ms **同量级**（成对的下界与上界）。

    它只用两个数（产品的 duration_ms 与两次读数之差），所以把这一份读数换成"累计没了"的那一份
    （全零），这一条就红 —— 反证臂就是这么做的，不必去改产品。
    """
    if not isinstance(duration_ms, int) or isinstance(duration_ms, bool):
        return ["%s: this answer carries no duration_ms to compare against (%r)" % (label, duration_ms)]
    if duration_ms < SHORTEST_USEFUL_DURATION_MS:
        return ["%s: the command inside this bracket took %d ms, under the %d ms at which these two"
                " readings have any resolving power left (the fixed cost of the Python layer is of the"
                " same order, so the comparison would spin on nothing)"
                % (label, duration_ms, SHORTEST_USEFUL_DURATION_MS)]
    problems = []
    lower = duration_ms / MAGNITUDE_FACTOR
    upper = duration_ms * MAGNITUDE_FACTOR + MAGNITUDE_SLACK_MS
    if total_ms < lower:
        problems.append("%s: the phases account for %.3f ms of a command whose own duration_ms is %d"
                        " (under a fifth of it: either the accumulation is not there any more, or the"
                        " command's time is spent somewhere no phase counts)"
                        % (label, total_ms, duration_ms))
    if total_ms > upper:
        problems.append("%s: the phases account for %.3f ms of a command whose own duration_ms is %d"
                        " (over five times it: a phase is counting work this command did not do, or"
                        " counting the same work twice)"
                        % (label, total_ms, duration_ms))
    return problems


def non_decreasing_problems(earlier, later, label):
    """累计读数：后一次读到的每一个名字都不许比前一次小（计数与毫秒都是）。"""
    problems = []
    for name in sorted(set(earlier) | set(later)):
        was = earlier.get(name) if isinstance(earlier.get(name), dict) else {}
        now = later.get(name) if isinstance(later.get(name), dict) else {}
        for key in (CALLS_KEY, MS_KEY):
            if float(now.get(key) or 0.0) < float(was.get(key) or 0.0):
                problems.append("%s: %s went DOWN between two reads (%s: %r -> %r): this block is the"
                                " accumulation of a whole session, not a per-request reading"
                                % (label, name, key, was.get(key), now.get(key)))
    return problems


class ThePhasesOfACommandAreReadableTest(unittest.TestCase):
    """一台无真窗口的会话上，七个相位按名字读得到；只有问它的那条答案带它；它与 duration_ms 同量级。"""

    @classmethod
    def setUpClass(cls):
        #   真资产先定位：缺了要红，而红之前不该先付一次窗口冷启。
        cls.model = ground_truth.require_miku()
        cls.motion = ground_truth.require_lamb()
        cls.port = Port(label="t102-phases")
        if cls.port.port is None:
            raise AssertionError("the window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        #   单调那一条判的那些读取：**一个会话之内**按顺序的每一次（见下面为什么不含装载之前那一次）。
        cls.reads = []
        cls.answers = {}        # op -> 那一封答案的顶层键集合
        cls.brackets = {}       # 括号名 -> 那一段的读数

        #   一串 op 都在这一台窗口上：装载（模型 + 动作）、两条括号、若干次按需读数。
        #   单调那一条只判**一个会话之内**的读取：会话被换上来时这份账要清零（它属于那个会话），
        #   所以跨一次装载去比大小读的是清零，不是累计。
        before_any_session = cls.ask({"op": PHASES_OP})
        cls.answers[PHASES_OP] = set(before_any_session.keys())
        cls.before_any_session = before_any_session.get(PHASES_OP)
        for label, code in (("open_model", "mmdm.session.open_model(%r)" % cls.model),
                            ("open_motion", "mmdm.session.open_motion(%r)" % cls.motion)):
            answer = cls.run_command(code)
            if not answer.get("ok"):
                raise AssertionError("%s did not run: %s" % (label, fold(json.dumps(answer))))
        cls.reads.append(("after the session was opened", cls.phases()))
        with_a_session = cls.ask({"op": PHASES_OP})
        cls.answers[PHASES_OP] = set(with_a_session.keys())
        cls.phase_block = with_a_session.get(PHASES_OP)
        cls.window_state = with_a_session.get("state") or {}

        cls.run_command(SELECT_BONE)                       # 编辑那条命令要先有一根选中的骨（括号之外）
        cls.brackets["read"] = cls.bracket("set_frame+appearance", READ_COMMAND)
        cls.brackets["edit"] = cls.bracket("edit_pose", EDIT_COMMAND)
        #   普通答案那几封：一条跑了脚本的、一条按需的控件读数、一条控制类的。
        cls.answers["run_script"] = set(cls.run_command("mmdm.session.state()").keys())
        cls.answers["widgets"] = set(cls.ask({"op": "widgets"}).keys())
        cls.answers["status"] = set(cls.ask({"op": "status"}).keys())

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    # ---- 这一台窗口上的几件小事（只有一处实现，判据不自己拼请求）----

    @classmethod
    def ask(cls, request):
        return cls.port.ask_json(request, read_timeout=900)

    @classmethod
    def run_command(cls, code):
        return cls.ask({"op": "run_script", "script": "import mmdm\n" + code})

    @classmethod
    def phases(cls):
        block = cls.ask({"op": PHASES_OP}).get(PHASES_OP)
        return block if isinstance(block, dict) else {}

    @classmethod
    def bracket(cls, label, code):
        """一个括号：读一次、跑**一条**会话命令、再读一次。原始数字在这里就打出来。"""
        before = cls.phases()
        cls.reads.append(("%s: before" % label, before))
        answer = cls.run_command(code)
        after = cls.phases()
        cls.reads.append(("%s: after" % label, after))
        delta = delta_of(before, after)
        total = phase_sum_ms(delta)
        print("[T102] bracket %s: %s" % (label, code))
        print("[T102]   duration_ms=%r queue.waited_ms=%r ok=%r refused=%r"
              % (answer.get("duration_ms"), (answer.get("queue") or {}).get("waited_ms"),
                 answer.get("ok"), answer.get("refused")))
        for name in PHASE_NAMES:
            reading = delta.get(name) or {}
            print("[T102]   %-24s calls=%-4s ms=%s"
                  % (name, reading.get(CALLS_KEY), reading.get(MS_KEY)))
        print("[T102]   sum_ms=%.3f duration_ms=%r (sum over duration = %.3f)"
              % (total, answer.get("duration_ms"),
                 total / float(answer.get("duration_ms") or 1)))
        return {"label": label, "code": code, "answer": answer, "delta": delta, "sum_ms": total,
                "duration_ms": answer.get("duration_ms")}

    # ---- 判据 ----

    def test_a_session_without_a_real_window_reads_the_six_phases_by_name(self):
        #   读数取自**一次真跑**：这台窗口离屏（没有真窗口），会话就开在上面。
        self.assertIs(self.window_state.get("has_window"), False,
                      "this window claims a real window is up, so the session under judgement is not"
                      " the one this criterion is about: %s" % fold(json.dumps(self.window_state)))
        self.assertIs(self.window_state.get("has_session"), True,
                      "there is no session to read phases for: %s" % fold(json.dumps(self.window_state)))
        problems = reading_problems(self.phase_block, "a phase reading on that session")
        self.assertEqual(problems, [], "\n".join(problems))
        #   同一个形状在**没有会话**的时候也成立：那一块不是"会话开起来之后才长出来的一格"。
        problems = reading_problems(self.before_any_session, "a phase reading before any session")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T102] the session reads the seven phases by name: %s" % json.dumps(self.phase_block))

    def test_an_ordinary_answer_carries_no_phase_block(self):
        ordinary = self.answers.get("run_script")
        with_the_block = self.answers.get(PHASES_OP)
        self.assertTrue(ordinary, "no run_script answer was recorded")
        self.assertTrue(with_the_block, "no phases answer was recorded")
        extra = sorted(with_the_block - ordinary)
        missing = sorted(ordinary - with_the_block)
        self.assertEqual(missing, [],
                         "the phases answer is missing fields the ordinary answer carries: %s" % missing)
        self.assertEqual(extra, [PHASES_OP],
                         "a phases answer differs from an ordinary answer by %s, and the only thing it"
                         " may add is %r (an ordinary answer carrying a phase block would make every"
                         " answer a reading)" % (extra, PHASES_OP))
        for op in ("status", "widgets"):
            keys = self.answers.get(op) or set()
            self.assertNotIn(PHASES_OP, keys,
                             "a %s answer carries a phase block too (%s): the reading is supposed to"
                             " appear only in the answer to the request that asks for it"
                             % (op, sorted(keys)))

    def test_the_two_readings_only_grow_between_reads(self):
        problems = []
        for (was_label, was), (now_label, now) in zip(self.reads, self.reads[1:]):
            problems += non_decreasing_problems(was, now, "%s -> %s" % (was_label, now_label))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_bracket_moved_at_least_one_of_the_two_readings(self):
        for name, bracket in sorted(self.brackets.items()):
            moved = [phase for phase in PHASE_NAMES
                     if int((bracket["delta"].get(phase) or {}).get(CALLS_KEY) or 0) > 0]
            self.assertTrue(moved, "the %s bracket moved not one call count: %s"
                            % (name, json.dumps(bracket["delta"])))

    def test_the_phase_sum_is_the_same_order_of_magnitude_as_the_command(self):
        problems = []
        for name, bracket in sorted(self.brackets.items()):
            print("[T102] %s: duration_ms=%r sum_ms=%.3f" % (name, bracket["duration_ms"],
                                                            bracket["sum_ms"]))
            problems += magnitude_problems(name, bracket["duration_ms"], bracket["sum_ms"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_phase_block_with_no_accumulation_turns_that_criterion_red(self):
        #   反证臂：同一条判据函数，喂给它"累计没了"的那一份（六相全零、duration_ms 原样）——
        #   它必须红，而且点名它判的是哪个括号与哪两个数。
        bracket = self.brackets["read"]
        control = magnitude_problems(bracket["label"], bracket["duration_ms"], bracket["sum_ms"])
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        vanished = {name: {CALLS_KEY: 0, MS_KEY: 0.0} for name in PHASE_NAMES}
        problems = magnitude_problems(bracket["label"], bracket["duration_ms"], phase_sum_ms(vanished))
        self.assertTrue(problems, "a bracket whose accumulation vanished is still judged as fine =>"
                                  " this criterion spins on nothing")
        self.assertIn(bracket["label"], "\n".join(problems),
                      "when it goes red it has to name the bracket it judged: %s" % problems)


if __name__ == "__main__":
    unittest.main(verbosity=2)
