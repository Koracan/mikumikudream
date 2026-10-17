#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程（**一次**：一台离屏窗口跑完整串请求），所以它在
#   tests/run_all_collect.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算 —— 那次冷启数是 worker
#   数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。一台窗口跑完整串请求是这笔预算小的
#   原因（票 load/10 之前它还多起一次「进程内计时那一跑」，那一跑连同它的读数搬去 bench 了）。
"""要上传的那批字节退出**常规**答案：只有点名的那条请求才装配视口（全顶点蒙皮 + 两遍哈希）。

判的是**行为与集合**，不判措辞：

* **两条答案的键集对着判**（都取自同一次真跑）：一条普通会话上的动作的答案与那条点名要外观的请求的
  答案，差**恰好**是那四格（`upload_identity` / `upload_frame` / `upload_vertices` /
  `upload_indices`）。普通答案里一格都不许有它们 —— 判的是**集合**，不是某句话里有没有那个词。
* **活控件读数同理**：那条**按需**的只读 op（`widgets`）报的那一块只在问它的那条答案里；普通答案
  与它差**恰好**是那一格。两处报出同一批字节：点名那条答案里的身份与控件**自己**手里那份场景的
  身份必须逐位相同（一个是会话现装出来的，一个是窗口真的收下的）。
* **点名那条的值是真的**：那一格是 64 位十六进制（点名才算的内容摘要）、帧号是会话此刻那一帧、顶点与索引都大于零
  （先打原始值再断言）。
* **没点名 ⇒ 缺席，不是旧值**：点名之后再去问一条普通命令，那四格是**没有**。
* **相位**：一个括号（读一次相位累计 → 跑一条命令 → 再读一次）里 `viewport_assembly` 的 calls 差：
  普通命令 **0**、点名那条 **> 0**（这也正是"谁点名谁付钱"）。
* **留在这里的是**同一个契约的**计数**那一半**：普通命令那个括号里 `viewport_assembly` 的 calls 差
  **0**、点名那条 **> 0**（「谁点名谁付钱」），加上上面那两条集合判据。这几条读的是计数与键集，与这台
  机器当时有多忙无关。
* **那条绝对量级的读数搬去 bench 了**（票 load/10）：真资产上 `select_bone` 与同帧 `set_frame` 的
  **进程内**耗时曾经被要求「个位数毫秒」，而**绝对量级写不出与负载无关的判据**（它量的是机器 + 产品，
  ADR-0037 第 3 条）。它现在住 `benchmarks/in_process_command_cost.py`：判据换成**同一次跑内两条路
  之差**（同一条命令的进程内那一笔对端口那一条路那一笔 —— 端口那条路的 `duration_ms` 带着每次调用
  100-300 ms 的地板：Python 层 + socket + 收尾，那是另一笔账），绝对毫秒只记不判。
* **反证能红**：同一条判据函数喂给"每条命令都装配"的那一份键集必须红，并点名是哪几格；控制臂
  先自证那两条真实读数本来是绿的。

harness 与别处共用：起窗口、发请求、收答案都是 tests/test_92_control_port.py 那个 Port（同一形状，
一个窗口跑完整串请求）；真资产由 tests/ground_truth.py 定位（缺 ⇒ 红，不 skip）。读数只来自这一台
窗口自己交出来的答案与它的相位累计 —— 不读源码，也不取时间。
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
from test_92_control_port import Port                 # noqa: E402 —— 既有那个起真窗口的 harness

#: 那条**按需**的只读 op（活控件读数），以及它多出来的那一格的名字。
WIDGETS_OP = "widgets"
#: 另一条按需的只读 op：分相累计。
PHASES_OP = "phases"
#: 记账的那一相（装配与它的身份）。
ASSEMBLY_PHASE = "viewport_assembly"
CALLS_KEY = "calls"

#: 点名要外观的那条算子，以及它多出来的五格（名字来自产品，判据按名字取值）：
#: **身份**那四格（它与每一条命令都不一样：帧号 / 起始帧 / 预览态 / 会话侧序号 / 编辑版本号 / 条数）
#: 加**内容摘要**那一格—— 后者只在有人点名要它时才算，前者一个字节都不喂给 sha256。
APPEARANCE_COMMAND = "appearance"
IDENTITY_CELL = "upload_identity"
BATCH_CELL = "upload_batch_sha256"
FRAME_CELL = "upload_frame"
VERTICES_CELL = "upload_vertices"
INDICES_CELL = "upload_indices"
APPEARANCE_CELLS = (IDENTITY_CELL, BATCH_CELL, FRAME_CELL, VERTICES_CELL, INDICES_CELL)
HEX64 = r"^[0-9a-f]{64}$"
#: 那一批要上传的字节的**身份**（它不是内容摘要）：形状逐格判，
#: 不然"两次都是同一个非空串"也会是绿的。
BATCH_IDENTITY = re.compile(
r"^frame:-?\d+/start:-?\d+/preview:[a-z-]+/sequence:\d+/edit:\d+/instances:\d+"
    r"/vertices:\d+/indices:\d+$")

#: 这一台窗口上那串请求的位置：先有一根选中的骨，再擦到一个便宜又确定的帧。
WARM_FRAME = 5
WARMED_BONE = 0
#: 两个括号里那**一条**命令：一条什么都没改的读命令、一条点名要外观的请求。
ORDINARY_COMMAND = "mmdm.invoke_operator('select_bone', index=2)['data']"
NAMED_COMMAND = "mmdm.invoke_operator('%s')['data']" % APPEARANCE_COMMAND


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def calls_of(block, phase):
    """某一相在那个括号里跑了几次；不是一个计数就交回 None（缺格与不是计数分开判）。"""
    if not isinstance(block, dict):
        return None
    reading = block.get(phase)
    if not isinstance(reading, dict):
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
        }
    return delta


def carried_appearance_problems(label, cells):
    """一个答案里有没有那四格外观读数：有 ⇒ 点名是哪几格（判**集合**，不判措辞）。

    它只用一份键集，所以把"每条命令都装配"的那一份喂进来它照样判 —— 反证臂就是这么做的。
    """
    carried = sorted(name for name in APPEARANCE_CELLS if name in set(cells))
    if not carried:
        return []
    return ["%s carries %s: the batch of bytes the viewport uploads (the assembly, its identity and its"
            " content digest) is supposed to be **absent** from an ordinary answer and assembled only when"
            " a request names it" % (label, ", ".join(carried))]


def named_answer_problems(ordinary, named):
    """点名那一条的答案：普通答案里有的它都有，多出来的**恰好**是那四格。"""
    problems = []
    missing = sorted(set(ordinary) - set(named))
    if missing:
        problems.append("the answer to the named request is missing cells an ordinary answer carries: %s"
                        % ", ".join(missing))
    extra = sorted(set(named) - set(ordinary))
    if extra != sorted(APPEARANCE_CELLS):
        problems.append("the answer to the named request differs from an ordinary answer by %s; naming"
                        " the appearance is supposed to add exactly %s"
                        % (", ".join(extra) or "(nothing)", ", ".join(sorted(APPEARANCE_CELLS))))
    return problems


def assembly_count_problems(label, wanted, delta):
    """一个括号里装配跑了几遍：期望几遍、拿到几遍（只用两次读数之差这一个数）。"""
    calls = calls_of(delta, ASSEMBLY_PHASE)
    if calls is None:
        return ["%s: this bracket carries no call count for the viewport assembly (the reading for %s"
                " is %r)" % (label, ASSEMBLY_PHASE, delta.get(ASSEMBLY_PHASE))]
    if calls != wanted:
        return ["%s: the viewport assembly ran %d time(s) inside this bracket; this bracket is supposed"
                " to run it exactly %d (%s). More means a command nobody named still assembles the"
                " batch it uploads" % (label, calls, wanted, json.dumps(delta.get(ASSEMBLY_PHASE)))]
    return []



class TheAppearanceLeavesTheOrdinaryAnswerTest(unittest.TestCase):
    """一台离屏窗口上：常规答案不带那批字节、点名那条带、普通命令一个装配都不跑（计数，不是时长）。"""

    @classmethod
    def setUpClass(cls):
        #   真资产先定位：缺了要红，而红之前不该先付一次窗口冷启。
        cls.model = ground_truth.require_miku()
        cls.motion = ground_truth.require_lamb()
        cls.port = Port(label="t106-appearance")
        if cls.port.port is None:
            raise AssertionError("the window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        for label, code in (("open_model", "mmdm.invoke_operator('open_model', path=%r)['data']" % cls.model),
                            ("open_motion", "mmdm.invoke_operator('open_motion', path=%r)['data']" % cls.motion)):
            answer = cls.run_script(code)
            if not answer.get("ok"):
                raise AssertionError("%s did not run: %s" % (label, fold(json.dumps(answer))))
        #   括号之外的两件事：点名那条命令要先有一根选中的骨，再擦到一个便宜又确定的帧。
        cls.run_script("mmdm.invoke_operator('select_bone', index=%d)['data']" % WARMED_BONE)
        cls.run_script("mmdm.invoke_operator('set_frame', frame=%d)['data']" % WARM_FRAME)

        #   两条答案的键集：都来自这一台窗口自己交出来的对象（脚本把返回的那份对象原样印出来）。
        cls.ordinary_answer = cls.answer_object(ORDINARY_COMMAND)
        cls.ordinary_keys = sorted(cls.ordinary_answer.keys())
        cls.named_answer = cls.answer_object(NAMED_COMMAND)
        cls.named_keys = sorted(cls.named_answer.keys())
        #   点名之后再去问一条普通命令：那四格在这里必须是**缺席**（旧值会是上一次的读数）。
        cls.after_the_naming = cls.answer_cells(ORDINARY_COMMAND)
        #   端口那一封信封自己那一格（state）也是常规答案：它一格外观读数都不许带。
        cls.envelope_state_cells = sorted((cls.ask({"op": "run_script",
                                                    "script": "import mmdm\n" + ORDINARY_COMMAND}
                                                   ).get("state") or {}).keys())
        #   按需的那一块（活控件读数）与普通答案的键集：差**恰好**是那一格。
        cls.ordinary_response_keys = sorted(cls.ask({"op": "run_script",
                                                     "script": "import mmdm\n" + ORDINARY_COMMAND}
                                                    ).keys())
        widgets_answer = cls.ask({"op": WIDGETS_OP})
        cls.widgets_keys = sorted(widgets_answer.keys())
        cls.widgets = widgets_answer.get(WIDGETS_OP) or {}

        #   两个括号：一条什么都没改的读命令、一条点名要外观的请求。
        cls.brackets = {}
        cls.brackets["an ordinary command"] = cls.bracket("an ordinary command", ORDINARY_COMMAND)
        #   点名那一条紧接着读一次控件读数：窗口真的收下的那一批就是它自己手里那份场景的身份。
        cls.named_bracket = cls.brackets["the appearance named"] = cls.bracket(
            "the appearance named", NAMED_COMMAND)
        cls.widgets_after_the_naming = cls.ask({"op": WIDGETS_OP}).get(WIDGETS_OP) or {}

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    # ---- 这一台窗口上的几件小事（只有一处实现，判据不自己拼请求）----

    @classmethod
    def ask(cls, request):
        return cls.port.ask_json(request)

    @classmethod
    def run_script(cls, code):
        return cls.ask({"op": "run_script", "script": "import mmdm\n" + code})

    @classmethod
    def printed(cls, answer, marker):
        for line in (answer.get("text") or "").splitlines():
            if line.startswith(marker + " "):
                return json.loads(line[len(marker) + 1:])
        raise AssertionError("the script printed no %s line: %s" % (marker, fold(json.dumps(answer))))

    @classmethod
    def answer_object(cls, code):
        """一条算子**自己的答案**（脚本把返回的那份对象原样印出来，判据读的就是它）。"""
        answer = cls.run_script("import json\nprint('ANSWER', json.dumps(%s, sort_keys=True))" % code)
        if not answer.get("ok"):
            raise AssertionError("the command did not run: %s" % fold(json.dumps(answer)))
        return cls.printed(answer, "ANSWER")

    @classmethod
    def answer_cells(cls, code):
        return sorted(cls.answer_object(code).keys())

    @classmethod
    def phases(cls):
        block = cls.ask({"op": PHASES_OP}).get(PHASES_OP)
        return block if isinstance(block, dict) else {}

    @classmethod
    def bracket(cls, label, code):
        """一个括号：读一次、跑**一条**命令、再读一次。原始数字在这里就打出来。"""
        before = cls.phases()
        answer = cls.run_script(code)
        after = cls.phases()
        delta = delta_of(before, after)
        record = {"label": label, "code": code, "answer": answer, "delta": delta,
                  "duration_ms": answer.get("duration_ms"),
                  "assembly_calls": calls_of(delta, ASSEMBLY_PHASE)}
        print("[T106] bracket %s: %s" % (label, code))
        print("[T106]   duration_ms=%r queue.waited_ms=%r ok=%r refused=%r"
              % (answer.get("duration_ms"), (answer.get("queue") or {}).get("waited_ms"),
                 answer.get("ok"), answer.get("refused")))
        for phase in sorted(delta):
            print("[T106]   %-24s calls=%s" % (phase, (delta.get(phase) or {}).get(CALLS_KEY)))
        print("[T106]   viewport_assembly calls in this bracket = %r" % (record["assembly_calls"],))
        return record

    # ---- 判据 ----

    def test_an_ordinary_answer_carries_no_upload_identity_and_no_widget_readings(self):
        #   读数取自**一次真跑**：这台窗口离屏，会话就开在上面。
        print("[T106] the premise: %s, %s cpu(s), offscreen window"
              % (platform.platform(), os.cpu_count()))
        print("[T106] an ordinary answer's cells: %s" % json.dumps(self.ordinary_keys))
        print("[T106] the named request's cells:  %s" % json.dumps(self.named_keys))
        problems = carried_appearance_problems("an ordinary operator answer", self.ordinary_keys)
        problems += carried_appearance_problems("the port answer's state block", self.envelope_state_cells)
        self.assertEqual(problems, [], "\n".join(problems))
        problems = named_answer_problems(self.ordinary_keys, self.named_keys)
        self.assertEqual(problems, [], "\n".join(problems))
        #   活控件读数同一件事：普通答案与那条按需的只读 op 的答案差**恰好**是那一格。
        print("[T106] an ordinary response's cells: %s" % json.dumps(self.ordinary_response_keys))
        print("[T106] a widgets answer's cells:    %s" % json.dumps(self.widgets_keys))
        extra = sorted(set(self.widgets_keys) - set(self.ordinary_response_keys))
        missing = sorted(set(self.ordinary_response_keys) - set(self.widgets_keys))
        self.assertEqual(missing, [], "the widgets answer is missing envelope fields: %s" % missing)
        self.assertEqual(extra, [WIDGETS_OP],
                         "a widgets answer differs from an ordinary answer by %s, and the only thing it"
                         " may add is %r" % (extra, WIDGETS_OP))
        self.assertEqual(sorted(self.widgets.keys()),
                         sorted(("handovers", "geometry_handovers", "viewport", "timeline")),
                         "the live widget readings block does not carry the parts it is supposed to"
                         " (how many times the session named itself is one account; how many times the"
                         " same state was re-assembled for another pixel pair is another): %s"
                         % json.dumps(self.widgets))

    def test_the_named_request_answers_with_the_identity_and_the_shape(self):
        reading = {name: self.named_answer.get(name) for name in APPEARANCE_CELLS}
        print("[T106] the named request answered: %s" % json.dumps(reading, sort_keys=True))
        #   两格分开判：身份那一格是身份，BATCH_CELL 是内容摘要（后者才是那 64 位）。
        self.assertRegex(str(reading.get(IDENTITY_CELL)), BATCH_IDENTITY,
                         "the named request's identity cell is not the batch's identity: %r"
                         % (reading.get(IDENTITY_CELL),))
        self.assertRegex(str(reading.get(BATCH_CELL)), HEX64,
                         "the named request did not answer the content digest of that batch: %r"
                         % (reading.get(BATCH_CELL),))
        #   它答的那一批字节必须是**你此刻站着的那一帧**的（答案自己那一格就是会话此刻的帧号）。
        self.assertEqual(int(reading.get(FRAME_CELL)), int(self.named_answer.get("frame")),
                         "the named request says the batch is for another frame than the one the"
                         " session stands on: %r vs frame %r"
                         % (reading, self.named_answer.get("frame")))
        self.assertGreater(int(reading.get(VERTICES_CELL) or 0), 0,
                           "the named request reports a batch with no vertex in it: %r" % (reading,))
        self.assertGreater(int(reading.get(INDICES_CELL) or 0), 0,
                           "the named request reports a batch with no index in it: %r" % (reading,))

    def test_the_named_read_and_the_window_report_the_same_batch(self):
        #   两处报出同一批字节：会话现装出来的那一份（点名那条答的）与窗口**自己**手里那份场景。
        viewport = (self.widgets_after_the_naming or {}).get("viewport") or {}
        print("[T106] the named request's identity: %s"
              % self.named_answer.get(IDENTITY_CELL))
        print("[T106] the viewport widget's own scene: %s" % json.dumps(viewport))
        self.assertRegex(str(viewport.get("identity")), BATCH_IDENTITY,
                         "the viewport widget holds no scene of its own: %r" % (viewport,))
        #   两道各自说一件事：**身份**相等（是同一批）与**内容摘要**相等（这些字节逐位一样）。
        self.assertEqual(viewport.get("identity"), self.named_answer.get(IDENTITY_CELL),
                         "the batch the named request assembled and the one the window holds are not"
                         " the same one: %r vs %r"
                         % (self.named_answer.get(IDENTITY_CELL), viewport.get("identity")))
        self.assertRegex(str(viewport.get("batch_sha256")), HEX64,
                         "the window's own reading carries no content digest for the batch it holds: %r"
                         % (viewport.get("batch_sha256"),))
        self.assertEqual(viewport.get("batch_sha256"), self.named_answer.get(BATCH_CELL),
                         "the batch the named request assembled and the one the window holds are not"
                         " byte-for-byte the same: %r vs %r"
                         % (self.named_answer.get(BATCH_CELL), viewport.get("batch_sha256")))
        timeline = (self.widgets_after_the_naming or {}).get("timeline") or {}
        self.assertEqual(int(timeline.get("frame")), int(self.named_answer.get("frame")),
                         "the timeline panel is not standing on the frame this batch is for: %r vs"
                         " frame %r" % (timeline, self.named_answer.get("frame")))

    def test_the_appearance_is_absent_after_it_was_not_asked_for(self):
        #   点名之后问的普通答案：旧值会是上一次那四个读数，所以这一条判的就是"没有"与"旧值"之分。
        print("[T106] the ordinary answer asked after the naming: %s" % json.dumps(self.after_the_naming))
        problems = carried_appearance_problems("the ordinary answer asked after the appearance was"
                                               " named", self.after_the_naming)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_viewport_assembly_phase_does_not_move_over_an_ordinary_bracket(self):
        bracket = self.brackets["an ordinary command"]
        problems = assembly_count_problems(bracket["label"], 0, bracket["delta"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_naming_the_appearance_moves_that_phase(self):
        bracket = self.brackets["the appearance named"]
        calls = bracket["assembly_calls"]
        print("[T106] the named bracket ran the viewport assembly %r time(s)" % (calls,))
        self.assertTrue((calls or 0) > 0,
                        "naming the appearance assembled nothing (the viewport_assembly phase ran %r"
                        " time(s)): %s" % (calls, json.dumps(bracket["delta"])))

    def test_putting_the_appearance_back_into_every_answer_turns_that_criterion_red(self):
        #   反证臂：同一条判据函数喂给"每条命令都装配"的那一份键集 —— 它必须红，并点名是哪几格。
        control = carried_appearance_problems("an ordinary operator answer", self.ordinary_keys)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        control = carried_appearance_problems("the ordinary answer asked after the appearance was named",
                                              self.after_the_naming)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)

        every_answer = set(self.ordinary_keys) | set(APPEARANCE_CELLS)
        problems = carried_appearance_problems("an ordinary operator answer", every_answer)
        self.assertTrue(problems, "an answer that carries the identity and the shape of the batch"
                                  " is still judged as fine => this criterion spins on nothing")
        for name in APPEARANCE_CELLS:
            self.assertIn(name, "\n".join(problems),
                          "when it goes red it has to name the cell it judged: %s" % problems)



if __name__ == "__main__":
    unittest.main(verbosity=2)
