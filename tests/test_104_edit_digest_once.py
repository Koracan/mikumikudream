#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 本模块**不起窗口进程**（票 14 把它那一族判据开在**没有窗口的宿主**上：`mmdm --session start` 起的
#   mmdm.exe，它不链 Qt），所以它在 tests/run_all_collect.py 的 WINDOW_COLD_START_BUDGETS 里**没有**一行
#   —— 迁移的理由逐条写在那个文件里那张判据宿主分布表上（WINDOWLESS_HOST_MODULES）。
"""默认路径上的编辑数据摘要：**一条都不算**；要它就在那一条请求里点名，而"每次编辑真的改了值"由判据自己点名两次来守。

判的是**行为与集合**，不判措辞：

* 括号 = 读一次相位累计（on-demand 的 op=phases）→ 跑这条括号里的一条会话上的动作 → 再读一次；两次之差
  就是这几条命令在这个括号里的开销。见 tests/test_102_command_phases.py（同一个 harness、同一条读数）。
* **默认路径 0 遍**：一条只读命令、一条真的改了值的编辑命令、一条把同一个值再写一遍的命令，
  edit_digest 的 calls 差都是 **0** —— 这三条都是会话上的动作，而那份摘要是**另外一条**请求的事。
  判据**先把原始数字打出来**，再断言。
* **点名那两次是判据自己求的**：那两个括号里判据先求一次 digest(scope=edit_data)、跑那条编辑、
  再求一次；两次必须**不同**（no-op 那一条则必须**相同**）。这个括号里的 calls 差因此恰好是
  **2** —— 对照：算这件事只发生在被点名的括号里。
* **产品自报必须与它一致**：同一条编辑之后撤销栈必须真的多了一格（产品自己的记账；只有真的改了值
  才会记）。有人说写了、值没变，与值变了、产品说没写，两个方向都要红并点名。
* **一条常规编辑命令不再编码产物**：那些括号里 motion_encode 的 calls 差必须是 **0**（产物只在
  点名要它的那条请求上产生；那条读数由 tests/test_105_evidence_leaves_the_ordinary_answer.py 判）。
* **反证能红**：同一条判据函数喂给顺手算了一遍的读数必须红，并点名它判的是哪个括号、期望几遍、
  实际拿到几遍；见证那一条的判据函数喂给两个方向的自相矛盾也必须红并点名。

harness 与别处共用：起**没有窗口的宿主**、发请求、收答案都是 tests/windowless_host_support.py 的
PortOnAHostWithNoWindow（同一形状，一台宿主跑完整串 op）；真资产由 tests/ground_truth.py 定位
（缺 ⇒ 红，不 skip）。
量在醒着的机器上；这台机器的前提与原始数字都在断言前面打出来。
"""
import json
import os
import platform
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import ground_truth                                   # noqa: E402 —— 真资产的定位与红契约
from windowless_host_support import PortOnAHostWithNoWindow   # noqa: E402 —— 那台没有窗口的宿主

#: 那条按需的只读请求，以及读数里那一格的名字（相位名与两个格名都与产品同一组名字）。
PHASES_OP = "phases"
DIGEST_PHASE = "edit_digest"
ENCODE_PHASE = "motion_encode"
REPLAY_PHASE = "evaluation_replay"
CALLS_KEY = "calls"
MS_KEY = "ms"

#: 默认路径（任意会话上的动作）上这份摘要算几遍：**一遍都不算**。改这些字节的只有算子，而算不算
#: 由有没有人点名它决定 —— 那条请求就是开关。
DIGESTS_PER_DEFAULT_PATH = 0
#: 判据自己点名的那个括号里算几遍：前后各一次 ⇒ 恰好两遍（这是对照，不是要求产品去算）。
DIGESTS_PER_NAMED_PAIR = 2

#: 见证那一段脚本：判据**自己**在编辑前后各点名求一次编辑数据摘要，并把那两条 digest 命令的
#: 返回值与产品自报的记账一起印出来（撤销深度：产品只有真的改了值才记一格）。
WITNESS_MARK = "WITNESS "
WITNESS_SCRIPT = """import json
import mmdm
before = mmdm.invoke_operator('digest', scope=%(scope)r, frame='None', start_frame='None', preview='None')['data']['digest_value']
edit = mmdm.invoke_operator('edit_pose', component=%(component)r, value=%(value)r)['data']
after = mmdm.invoke_operator('digest', scope=%(scope)r, frame='None', start_frame='None', preview='None')['data']['digest_value']
print(%(mark)r + json.dumps({'before': before, 'after': after, 'undo': edit['undo_depth']},
                            sort_keys=True))
"""
EDIT_SCOPE = "edit_data"
HEX64 = re.compile(r"^[0-9a-f]{64}$")

#: 这台宿主上那串 op 的位置：先擦到一个便宜又确定的帧（括号之外），再各取一个括号。
WARM_FRAME = 5
WARMED_BONE = 0
READ_BRACKET_BONE = 1
#: 那条真的改了值的编辑：选中骨的这个分量写成一个与它此刻不同的值（一个 9 位小数的数不可能撞上）。
#: 两个值：第一条编辑写头一个，判据点名那两次写后一个 —— 把同一个值再写一遍就是空操作，
#: 那一档测的就不是"这条编辑真的改了值"了（no-op 那两档正是拿后一个值再写一遍）。
EDIT_COMPONENT = "py"
EDIT_VALUE = 12.3456789
EDIT_VALUE_AGAIN = 12.3457789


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

    它只用两次读数之差这一个数，所以把这一份读数换成顺手算了一遍的那一份（默认路径上 1 遍、
    或者成对的两遍），它照样判 —— 反证臂就是这么做的，不必去改产品。
    """
    calls = calls_of(delta, DIGEST_PHASE)
    if calls is None:
        return ["%s: this bracket carries no call count for the edit-data digest (the reading for %s is %r)"
                % (label, DIGEST_PHASE, delta.get(DIGEST_PHASE))]
    if calls != wanted:
        return ["%s: the edit-data digest was computed %d time(s) inside this bracket; this bracket is"
                " supposed to see exactly %d (%s). More means a command computed a digest nobody asked"
                " it for (a digest is computed on request only - never as a side effect of another"
                " command); fewer means the requests that named it did not compute it at all"
                % (label, calls, wanted, json.dumps(delta.get(DIGEST_PHASE)))]
    return []


def witness_problems(label, witness, wanted_changed):
    """值真的变了没有：判据自己点名求的那两次摘要，与产品自报的记账，必须说同一件事。-> [problem, ...]

    witness = {"before": hex, "after": hex, "undo": int, "undo_before": int}：两条 digest 命令各自的
    返回值，以及那条编辑之后产品自己的撤销深度与它之前那一格。两个方向都要红并点名：有人说写了、
    而值没变；值变了、而产品说它没写。
    """
    problems = []
    before = str(witness.get("before") or "")
    after = str(witness.get("after") or "")
    undo_after = int(witness.get("undo") or 0)
    undo_before = int(witness.get("undo_before") or 0)
    if not HEX64.match(before) or not HEX64.match(after):
        problems.append("%s: the two digests this criterion named itself are not two sha256 values"
                        " (%r / %r): without them there is nothing to hold the ledger the product"
                        " keeps against" % (label, witness.get("before"), witness.get("after")))
        return problems
    changed = (before != after)
    recorded = (undo_after > undo_before)
    if changed and not recorded:
        problems.append("%s: the value CHANGED between the two digests this criterion named (%s -> %s),"
                        " yet the product recorded no edit (its own undo ledger stayed at %d): the value"
                        " changed and the product says it wrote nothing"
                        % (label, before[:16], after[:16], undo_after))
    if recorded and not changed:
        problems.append("%s: the product recorded an edit (undo depth %d -> %d), yet the value did not"
                        " change between the two digests this criterion named (both %s): someone says it"
                        " wrote and the value is the same" % (label, undo_before, undo_after, before[:16]))
    if changed != wanted_changed:
        problems.append("%s: this shape is supposed to be %s, and the two named digests say the value %s"
                        " (%s -> %s)"
                        % (label, "a real edit" if wanted_changed else "a no-op",
                           "changed" if changed else "did not change", before[:16], after[:16]))
    return problems


class OneEditDigestsTheSameDataOnceTest(unittest.TestCase):
    """一台无真窗口的会话上，默认路径一条都不算摘要；要它的人点名，判据自己付那两次。"""

    @classmethod
    def setUpClass(cls):
        #   真资产先定位：缺了要红，而红之前不该先把那台宿主起起来。
        cls.model = ground_truth.require_miku()
        cls.motion = ground_truth.require_lamb()
        cls.port = PortOnAHostWithNoWindow(label="t104-digest-once")
        if cls.port.port is None:
            raise AssertionError("the host opened no control port at all: %s"
                                 % fold(" | ".join(cls.port.lines)))
        cls.brackets = {}
        cls.witness = {}
        cls.witness_brackets = {}

        for label, code in (("open_model", "mmdm.invoke_operator('open_model', path=%r)['data']" % cls.model),
                            ("open_motion", "mmdm.invoke_operator('open_motion', path=%r)['data']" % cls.motion)):
            answer = cls.run_command(code)
            if not answer.get("ok"):
                raise AssertionError("%s did not run: %s" % (label, fold(json.dumps(answer))))
        #   括号之外的三件事：选一根骨（编辑要有一个选中骨）、擦到那个便宜又确定的帧（把它留在
        #   帧缓存里，于是括号里那条 set_frame 是一次命中，不会自己重算一遍），再记下撤销深度。
        cls.run_command("mmdm.invoke_operator('select_bone', index=%d)['data']" % WARMED_BONE)
        answer = cls.run_command("mmdm.invoke_operator('set_frame', frame=%d)['data']" % WARM_FRAME)
        if not answer.get("ok"):
            raise AssertionError("the warm-up scrub did not run: %s" % fold(json.dumps(answer)))
        cls.undo_depth_before_any_edit = int((answer.get("state") or {}).get("undo_depth") or 0)

        #   五个括号：两条什么都没改的（只读 / no-op）与一条真的改了值的编辑，默认路径都是 0 遍；
        #   再加判据**自己点名**求两次的那两个括号（一处真的改了值、一处把同一个值再写一遍）。
        cls.brackets["no change"] = cls.bracket(
            "no change",
            "mmdm.invoke_operator('select_bone', index=%d)['data']\nmmdm.invoke_operator('set_frame', frame=%d)['data']" % (READ_BRACKET_BONE, WARM_FRAME),
            DIGESTS_PER_DEFAULT_PATH)
        cls.brackets["one edit"] = cls.bracket(
            "one edit",
            "mmdm.invoke_operator('edit_pose', component=%r, value=%r)['data']" % (EDIT_COMPONENT, EDIT_VALUE),
            DIGESTS_PER_DEFAULT_PATH)
        cls.witness["one edit"] = cls.named_witness("one edit", EDIT_VALUE_AGAIN)
        cls.brackets["the same value again"] = cls.bracket(
            "the same value again",
            "mmdm.invoke_operator('edit_pose', component=%r, value=%r)['data']" % (EDIT_COMPONENT, EDIT_VALUE_AGAIN),
            DIGESTS_PER_DEFAULT_PATH)
        cls.witness["the same value again"] = cls.named_witness("the same value again", EDIT_VALUE_AGAIN)

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    # ---- 这一台宿主上的几件小事（只有一处实现，判据不自己拼请求）----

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
            "label": label,
            "code": code,
            "answer": answer,
            "delta": delta,
            "wanted": wanted,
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

    @classmethod
    def named_witness(cls, label, value):
        """判据自己点名两次的那一个括号：一条 digest -> 那条编辑 -> 再一条 digest。"""
        code = WITNESS_SCRIPT % {"scope": EDIT_SCOPE, "component": EDIT_COMPONENT, "value": value,
                                 "mark": WITNESS_MARK}
        record = cls.bracket(label + " (named twice)", code, DIGESTS_PER_NAMED_PAIR)
        cls.witness_brackets[label] = record
        witness = cls.printed(record["answer"], WITNESS_MARK)
        witness["undo_before"] = record["undo_depth_before"]
        print("[T104]   witness: before=%s after=%s undo_depth %d -> %d"
              % (str(witness.get("before"))[:16], str(witness.get("after"))[:16],
                 record["undo_depth_before"], int(witness.get("undo") or 0)))
        return witness

    @classmethod
    def printed(cls, answer, marker):
        for line in (answer.get("text") or "").splitlines():
            if line.startswith(marker):
                return json.loads(line[len(marker):])
        raise AssertionError("the script printed no %s line: %s" % (marker, fold(json.dumps(answer))))

    # ---- 判据 ----

    def test_a_command_that_changed_nothing_computes_no_digest(self):
        #   读数取自**一次真跑**：这台上没有窗口，会话就开在上面。
        bracket = self.brackets["no change"]
        print("[T104] the premise: %s, %s cpu(s), a host with no window"
              % (platform.platform(), os.cpu_count()))
        problems = edit_digest_count_problems(bracket["label"], bracket["wanted"], bracket["delta"])
        self.assertEqual(problems, [], " | ".join(problems))

    def test_a_real_edit_computes_no_digest_either(self):
        #   倒转：一条**真的改了值**的编辑命令也一遍都不算（那个值只在被点名时才有）。
        #   它不是靠什么都没发生凑出来的 0：同一个括号里世界真的重放了、撤销栈真的多了一格。
        bracket = self.brackets["one edit"]
        problems = edit_digest_count_problems(bracket["label"], bracket["wanted"], bracket["delta"])
        self.assertEqual(problems, [], " | ".join(problems))
        self.assertEqual(calls_of(bracket["delta"], ENCODE_PHASE) or 0, 0,
                         "an ordinary edit command encoded the write-back product: that product is"
                         " supposed to be produced only when a request names it: %s"
                         % json.dumps(bracket["delta"]))
        self.assertGreaterEqual(calls_of(bracket["delta"], REPLAY_PHASE) or 0, 1,
                                "this bracket did not replay the world after the edit, so the edit was"
                                " not visible: %s" % json.dumps(bracket["delta"]))
        self.assertGreater(bracket["undo_depth_after"], bracket["undo_depth_before"],
                           "this edit produced no undo step at all (depth %d -> %d), so it changed"
                           " nothing and the zero above would mean nothing: %s"
                           % (bracket["undo_depth_before"], bracket["undo_depth_after"],
                              fold(json.dumps(bracket["answer"]))))

    def test_the_witness_of_a_real_edit_is_named_by_this_criterion(self):
        #   每次编辑真的改了值这一条，由判据自己点名两次来守：那两次必须**不同**，而产品的记账必须
        #   与它一致。这个括号里 calls 差恰好是 2 —— 那 2 遍正是判据自己那两条 digest 命令
        #   （对照：算只发生在被点名的括号里）。
        label = "one edit"
        bracket = self.witness_brackets[label]
        problems = edit_digest_count_problems(bracket["label"], DIGESTS_PER_NAMED_PAIR, bracket["delta"])
        self.assertEqual(problems, [], " | ".join(problems))
        witness = self.witness[label]
        problems = witness_problems(label, witness, True)
        self.assertEqual(problems, [], " | ".join(problems))

    def test_writing_the_same_value_again_is_a_no_op_on_both_sides(self):
        #   wrote_edit 逐位不变的另一半：把同一个值再写一遍 ⇒ 撤销栈不动、那两次点名求到的值也相同。
        label = "the same value again"
        bracket = self.brackets[label]
        problems = edit_digest_count_problems(bracket["label"], bracket["wanted"], bracket["delta"])
        self.assertEqual(problems, [], " | ".join(problems))
        self.assertEqual(calls_of(bracket["delta"], ENCODE_PHASE) or 0, 0,
                         "writing the same value again produced a product: the edit data changed, so"
                         " this was a real edit and not the no-change case this bracket is about: %s"
                         % json.dumps(bracket["delta"]))
        self.assertEqual(bracket["undo_depth_after"], bracket["undo_depth_before"],
                         "writing the same value again produced an undo step (depth %d -> %d): the edit"
                         " data changed: %s" % (bracket["undo_depth_before"],
                                                bracket["undo_depth_after"],
                                                fold(json.dumps(bracket["answer"]))))
        witness = self.witness[label]
        problems = witness_problems(label, witness, False)
        self.assertEqual(problems, [], " | ".join(problems))

    def test_a_bracket_that_digested_anyway_turns_that_criterion_red(self):
        #   反证臂：同一条判据函数，喂给它顺手算了一遍的那一份读数 —— 它必须红，而且点名它判的是
        #   哪个括号、期望几遍、实际拿到几遍。控制臂先自证这几个括号本来是绿的。
        for label in ("no change", "one edit", "the same value again"):
            control = edit_digest_count_problems(self.brackets[label]["label"],
                                                 DIGESTS_PER_DEFAULT_PATH,
                                                 self.brackets[label]["delta"])
            self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)

        #   (i) 有人顺手算了一遍（默认路径上正是这一票要摘掉的形状）：必须红并点名。
        for label in ("no change", "one edit", "the same value again"):
            reading = {DIGEST_PHASE: {CALLS_KEY: 1, MS_KEY: 1.0}}
            problems = edit_digest_count_problems(label, DIGESTS_PER_DEFAULT_PATH, reading)
            self.assertTrue(problems, "%s: a bracket that digested the edit data once is still judged"
                                      " as fine => this criterion spins on nothing" % label)
            self.assertIn(label, " | ".join(problems),
                          "when it goes red it has to name the bracket it judged: %s" % problems)
            self.assertIn("exactly 0", " | ".join(problems),
                          "when it goes red it has to say how many it expected: %s" % problems)

    def test_the_witness_criteria_go_red_when_the_two_sides_disagree(self):
        #   控制臂：那两处真实读数本来是绿的，否则下面这几条反证是空转。
        for label, wanted in (("one edit", True), ("the same value again", False)):
            control = witness_problems(label, self.witness[label], wanted)
            self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        real = dict(self.witness["one edit"])
        #   (i) 有人说写了、而值没变：判据点名的两次相同，而产品的记账动了。
        told_it_wrote = {"before": real["after"], "after": real["after"],
                         "undo_before": real["undo_before"], "undo": int(real["undo"]) + 1}
        problems = witness_problems("one edit", told_it_wrote, True)
        self.assertTrue(problems, "a reading where the product says it wrote and the value did not"
                                  " change is still judged as fine => this criterion spins on nothing")
        self.assertIn("one edit", " | ".join(problems))
        #   (ii) 值变了、而产品说它没写。
        recorded_nothing = {"before": real["before"], "after": "0" * 64,
                            "undo_before": real["undo_before"], "undo": real["undo_before"]}
        problems = witness_problems("one edit", recorded_nothing, True)
        self.assertTrue(problems, "a reading where the value changed and the product recorded no edit"
                                  " is still judged as fine => this criterion spins on nothing")
        self.assertIn("one edit", " | ".join(problems))
        #   (iii) 那两次点名根本没交出摘要：也不许当成没变。
        problems = witness_problems("one edit", {"before": "", "after": ""}, True)
        self.assertTrue(problems, "a reading with no named digests at all is still judged as fine")
        self.assertIn("one edit", " | ".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
