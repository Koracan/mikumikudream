#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程（**一次**：整串 op 都跑在同一台窗口上），所以它在
#   tests/run_all_collect.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算 —— 那次冷启数是 worker 数出来的
#   （数在 subprocess.Popen 那条缝上），不是按耗时估的。一台窗口跑完整串 op 是这笔预算小的原因。
"""同一次编辑里，同一份编辑数据摘要算几遍：**数据没动就一遍都不算，真的改了就是成对的两遍**。

判的是**行为与集合**，不判措辞：

* 括号 = 读一次相位累计（on-demand 的 op=phases）→ 跑这条括号里的会话命令 → 再读一次；两次之差
  就是这几条命令在这个括号里的开销。见 tests/test_102_command_phases.py（同一个 harness、同一条读数）。
* **什么都没改的命令一遍都不算**：括号里放两条纯读命令（选一根骨、擦到它已经站着的帧）⇒
  edit_digest 的 calls 差必须是 **0**。判据**先把原始数字打出来**，再断言。
* **一条真的改了值的编辑命令算成对的两遍**：写回前一遍、写回后一遍 ⇒ calls 差必须是 **2**。
  这条判据同时在判「有没有真的改」：那个括号里世界必须真的重放过、撤销栈必须真的多了一格，
  所以它不是靠"什么都没发生"凑出来的两遍。
* **一条常规编辑命令不再编码产物**：同一个括号里 `motion_encode` 的 calls 差必须是 **0**（产物只在
  点名要它的那条请求上产生；那条读数由 tests/test_105_evidence_leaves_the_ordinary_answer.py 判）。
* **真的改了才叫改了**：编辑数据没变的那条命令（把同一个值再写一遍）必须一次产物编码都不发生 ——
  那就是 wrote_edit=false 在**一次真跑**里的读数（wrote_edit 的值逐位不变这件事，另一半由既有的
  test_16 / test_17 / test_33 / test_36 判，本模块不重复它）。
* **反证能红**：同一条判据函数喂给"机制被摘掉"的那两份读数（一份是全量重算的旧遍数、一份是
  "少了作废"的 1）必须红，并点名它判的是哪个括号、期望几个、实际拿到几个。

harness 与别处共用：起窗口、发请求、收答案都是 tests/test_92_control_port.py 那个 Port（同一形状，
一个窗口跑完整串 op）；真资产由 tests/ground_truth.py 定位（缺 ⇒ 红，不 skip）。
量在醒着的机器上；这台机器的前提与原始数字都在断言前面打出来。
"""
import json
import os
import platform
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import ground_truth                                   # noqa: E402 —— 真资产的定位与红契约
from test_92_control_port import Port                  # noqa: E402 —— 既有那个起真窗口的 harness

#: 那条按需的只读请求，以及读数里那一格的名字（相位名与两个格名都与产品同一组名字）。
PHASES_OP = "phases"
DIGEST_PHASE = "edit_digest"
ENCODE_PHASE = "motion_encode"
REPLAY_PHASE = "evaluation_replay"
CALLS_KEY = "calls"
MS_KEY = "ms"

#: 一条真的改了值的编辑命令里，这份摘要算几遍：写回前一遍、写回后一遍。
DIGESTS_PER_REAL_EDIT = 2
#: 什么都没改的命令一遍都不算：数据没动 ⇒ 版本没动 ⇒ 记住的那一份就是答案。
DIGESTS_PER_NO_CHANGE_COMMAND = 0

#: 这台窗口上那串 op 的位置：先擦到一个便宜又确定的帧（括号之外），再各取一个括号。
WARM_FRAME = 5
WARMED_BONE = 0
READ_BRACKET_BONE = 1
#: 那条真的改了值的编辑：选中骨的这个分量写成一个**与它此刻不同的**值（一个 9 位小数的数不可能撞上）。
EDIT_COMPONENT = "py"
EDIT_VALUE = 12.3456789


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def reading_of(block, phase):
    """一块相位读数里某一相的两条读数（形状不对就是 None，判据自己会点名）。"""
    if not isinstance(block, dict):
        return None
    reading = block.get(phase)
    return reading if isinstance(reading, dict) else None


def calls_of(block, phase):
    """某一相在那个括号里跑了几次；不是一个计数就交回 None（缺格与不是计数分开判）。"""
    reading = reading_of(block, phase)
    if reading is None:
        return None
    calls = reading.get(CALLS_KEY)
    if isinstance(calls, bool) or not isinstance(calls, int):
        return None
    return calls


def delta_of(before, after):
    """两次累计读数之差：按**名字**减，不假设顺序，也不假设只有这几个名字。"""
    delta = {}
    for name in sorted(set(before) | set(after)):
        was = before.get(name) if isinstance(before.get(name), dict) else {}
        now = after.get(name) if isinstance(after.get(name), dict) else {}
        delta[name] = {
            CALLS_KEY: int(now.get(CALLS_KEY) or 0) - int(was.get(CALLS_KEY) or 0),
            MS_KEY: round(float(now.get(MS_KEY) or 0.0) - float(was.get(MS_KEY) or 0.0), 6),
        }
    return delta


def edit_digest_count_problems(label, wanted, delta):
    """一个括号里那份编辑数据摘要算了几遍：期望几遍、拿到几遍。

    它只用两次读数之差这一个数，所以把这一份读数换成"机制还在旧形状"的那一份（全量重算 4/5 遍、
    或者少了作废之后只剩 1 遍），它照样判 —— 反证臂就是这么做的，不必去改产品。
    """
    calls = calls_of(delta, DIGEST_PHASE)
    if calls is None:
        return ["%s: this bracket carries no call count for the edit-data digest (the reading for %s is %r)"
                % (label, DIGEST_PHASE, delta.get(DIGEST_PHASE))]
    if calls != wanted:
        return ["%s: the edit-data digest was computed %d time(s) inside this bracket; this edit shape has"
                " exactly %d (%s). More means the same data is still being digested again after it was"
                " digested once; fewer means the data changed and the digest was NOT recomputed - it is"
                " answering with a value that belongs to the state before the change"
                % (label, calls, wanted, json.dumps(delta.get(DIGEST_PHASE)))]
    return []


class OneEditDigestsTheSameDataOnceTest(unittest.TestCase):
    """一台无真窗口的会话上，一条命令里那份编辑数据摘要算几遍 —— 从同一次真跑的相位读数里读。"""

    @classmethod
    def setUpClass(cls):
        #   真资产先定位：缺了要红，而红之前不该先付一次窗口冷启。
        cls.model = ground_truth.require_miku()
        cls.motion = ground_truth.require_lamb()
        cls.port = Port(label="t104-digest-once")
        if cls.port.port is None:
            raise AssertionError("the window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        cls.brackets = {}
        cls.answers = {}

        for label, code in (("open_model", "mmdm.session.open_model(%r)" % cls.model),
                            ("open_motion", "mmdm.session.open_motion(%r)" % cls.motion)):
            answer = cls.run_command(code)
            if not answer.get("ok"):
                raise AssertionError("%s did not run: %s" % (label, fold(json.dumps(answer))))
        #   括号之外的三件事：选一根骨（编辑要有一个选中骨）、擦到那个便宜又确定的帧（把它留在
        #   帧缓存里，于是括号里那条 set_frame 是一次命中，不会自己重算一遍），再记下撤销深度。
        cls.run_command("mmdm.session.select_bone(%d)" % WARMED_BONE)
        answer = cls.run_command("mmdm.session.set_frame(%d)" % WARM_FRAME)
        if not answer.get("ok"):
            raise AssertionError("the warm-up scrub did not run: %s" % fold(json.dumps(answer)))
        cls.undo_depth_before_any_edit = int((answer.get("state") or {}).get("undo_depth") or 0)

        #   三个括号：一条什么都没改的纯读（两条命令）、一条真的改了值的编辑、一条把同一个值再写一遍。
        cls.brackets["no change"] = cls.bracket(
            "no change",
            "mmdm.session.select_bone(%d)\nmmdm.session.set_frame(%d)" % (READ_BRACKET_BONE, WARM_FRAME),
            DIGESTS_PER_NO_CHANGE_COMMAND)
        cls.brackets["one edit"] = cls.bracket(
            "one edit",
            "mmdm.session.edit_pose(%r, %r)" % (EDIT_COMPONENT, EDIT_VALUE),
            DIGESTS_PER_REAL_EDIT)
        cls.brackets["the same value again"] = cls.bracket(
            "the same value again",
            "mmdm.session.edit_pose(%r, %r)" % (EDIT_COMPONENT, EDIT_VALUE),
            DIGESTS_PER_REAL_EDIT)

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
        block = cls.ask({"op": PHASES_OP})
        answer = block.get(PHASES_OP)
        return answer if isinstance(answer, dict) else {}

    @classmethod
    def bracket(cls, label, code, wanted):
        """一个括号：读一次、跑这段脚本、再读一次。原始数字在这里就打出来。"""
        before_answer = cls.ask({"op": PHASES_OP})
        before = before_answer.get(PHASES_OP) or {}
        answer = cls.run_command(code)
        after_answer = cls.ask({"op": PHASES_OP})
        after = after_answer.get(PHASES_OP) or {}
        delta = delta_of(before, after)
        record = {
            "label": label, "code": code, "answer": answer, "delta": delta, "wanted": wanted,
            "duration_ms": answer.get("duration_ms"),
            "digest_calls": calls_of(delta, DIGEST_PHASE),
            "undo_depth_before": int((before_answer.get("state") or {}).get("undo_depth") or 0),
            "undo_depth_after": int((answer.get("state") or {}).get("undo_depth") or 0),
        }
        print("[T104] bracket %s: %s" % (label, code.replace("\n", " | ")))
        print("[T104]   duration_ms=%r queue.waited_ms=%r ok=%r refused=%r"
              % (answer.get("duration_ms"), (answer.get("queue") or {}).get("waited_ms"),
                 answer.get("ok"), answer.get("refused")))
        for phase in (DIGEST_PHASE, ENCODE_PHASE, REPLAY_PHASE):
            reading = delta.get(phase) or {}
            print("[T104]   %-24s calls=%-4s ms=%s"
                  % (phase, reading.get(CALLS_KEY), reading.get(MS_KEY)))
        print("[T104]   undo_depth %d -> %d state.frame=%r"
              % (record["undo_depth_before"], record["undo_depth_after"],
                 (answer.get("state") or {}).get("frame")))
        return record

    # ---- 判据 ----

    def test_a_command_that_changed_nothing_computes_no_digest(self):
        #   读数取自**一次真跑**：这台窗口离屏（没有真窗口），会话就开在上面。
        bracket = self.brackets["no change"]
        print("[T104] the premise: %s, %s cpu(s), offscreen window"
              % (platform.platform(), os.cpu_count()))
        problems = edit_digest_count_problems(bracket["label"], bracket["wanted"], bracket["delta"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_one_real_edit_computes_the_digest_a_pair_of_times(self):
        bracket = self.brackets["one edit"]
        problems = edit_digest_count_problems(bracket["label"], bracket["wanted"], bracket["delta"])
        self.assertEqual(problems, [], "\n".join(problems))
        #   这两遍是**真的改了值**的那一种成对：这个括号里世界真的从起始帧重放到你站的那一帧、
        #   撤销栈上真的多了一格（下面两格）。少了它们，这个括号测的就是"什么都没发生"。
        #   产物编码**不在这里**：一条常规编辑命令不再替谁编产物（那笔账归点名要它的请求，
        #   见 tests/test_105_evidence_leaves_the_ordinary_answer.py），所以这一格现在是 0 ——
        #   它由"真的改了值"的另外两个读数兜着，不是靠"什么都没发生"凑出来的。
        self.assertEqual(calls_of(bracket["delta"], ENCODE_PHASE) or 0, 0,
                         "an ordinary edit command encoded the write-back product: that product is"
                         " supposed to be produced only when a request names it: %s"
                         % json.dumps(bracket["delta"]))
        self.assertGreaterEqual(calls_of(bracket["delta"], REPLAY_PHASE) or 0, 1,
                                "this bracket did not replay the world after the edit, so the edit was"
                                " not visible: %s" % json.dumps(bracket["delta"]))
        self.assertGreater(bracket["undo_depth_after"], bracket["undo_depth_before"],
                           "this edit produced no undo step at all (depth %d -> %d), so it changed"
                           " nothing: %s" % (bracket["undo_depth_before"], bracket["undo_depth_after"],
                                             fold(json.dumps(bracket["answer"]))))

    def test_writing_the_same_value_again_encodes_no_product(self):
        #   wrote_edit 逐位不变的另一半：把同一个值再写一遍 ⇒ 撤销栈不动（下面那一格判的就是它）。
        #   产物编码这一格在普通命令上恒为 0（那条路上谁都不编），所以这一条的判别力在撤销深度那一半。
        #   这一格是**真跑的读数**，不是从源码里读出来的结论。
        bracket = self.brackets["the same value again"]
        problems = edit_digest_count_problems(bracket["label"], bracket["wanted"], bracket["delta"])
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(calls_of(bracket["delta"], ENCODE_PHASE) or 0, 0,
                         "writing the same value again produced a product: the edit data changed, so"
                         " this was a real edit and not the no-change case this bracket is about: %s"
                         % json.dumps(bracket["delta"]))
        self.assertEqual(bracket["undo_depth_after"], bracket["undo_depth_before"],
                         "writing the same value again produced an undo step (depth %d -> %d): the edit"
                         " data changed: %s" % (bracket["undo_depth_before"],
                                                bracket["undo_depth_after"],
                                                fold(json.dumps(bracket["answer"]))))

    def test_a_bracket_with_the_old_shape_of_the_mechanism_turns_that_criterion_red(self):
        #   反证臂：同一条判据函数，喂给它"机制被摘掉"的那两份读数 —— 它必须红，而且点名它判的是
        #   哪个括号、期望几个、实际拿到几个。控制臂先自证这个括号本来是绿的。
        control = edit_digest_count_problems(self.brackets["no change"]["label"],
                                             DIGESTS_PER_NO_CHANGE_COMMAND,
                                             self.brackets["no change"]["delta"])
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        control = edit_digest_count_problems(self.brackets["one edit"]["label"],
                                             DIGESTS_PER_REAL_EDIT,
                                             self.brackets["one edit"]["delta"])
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)

        #   (i) 摘掉记忆化（回到"每次都全量算一遍"）：一条编辑命令 4~5 遍、纯读 1 遍。
        for label, wanted, calls in (("no change", DIGESTS_PER_NO_CHANGE_COMMAND, 2),
                                     ("one edit", DIGESTS_PER_REAL_EDIT, 5)):
            before_after_the_change = {DIGEST_PHASE: {CALLS_KEY: calls, MS_KEY: 1.0}}
            problems = edit_digest_count_problems(label, wanted, before_after_the_change)
            self.assertTrue(problems, "%s: a bracket that digested the same data %d time(s) is still"
                                      " judged as fine => this criterion spins on nothing"
                            % (label, calls))
            self.assertIn(label, "\n".join(problems),
                          "when it goes red it has to name the bracket it judged: %s" % problems)
        #   (ii) 少了作废（数据改了、那份记住的摘要没被作废）：只剩写回前那一遍。
        for label, wanted in (("one edit", DIGESTS_PER_REAL_EDIT),):
            missed = {DIGEST_PHASE: {CALLS_KEY: 1, MS_KEY: 1.0}}
            problems = edit_digest_count_problems(label, wanted, missed)
            self.assertTrue(problems, "%s: a bracket whose digest was computed once although the data"
                                      " changed is still judged as fine => this criterion cannot see a"
                                      " missing invalidation" % label)
            self.assertIn(label, "\n".join(problems),
                          "when it goes red it has to name the bracket it judged: %s" % problems)


if __name__ == "__main__":
    unittest.main(verbosity=2)
