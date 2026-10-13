#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程（**一次**：整串请求都跑在同一台窗口上），所以它在
#   tests/run_all_collect.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算 —— 那次冷启数是 worker 数出来的
#   （数在 subprocess.Popen 那条缝上），不是按耗时估的。一台窗口跑完整串请求是这笔预算小的原因。
"""写回产物退出**常规**答案，只有点名那条请求才给 —— 而且点名是一个**名字**；摘要那 64 位归另一条点名请求。

判的是**行为与集合**，不判措辞：

* **两条答案的键集对着判**（都取自同一次真跑）：一条普通会话命令的答案与那条点名请求的答案，
  差**恰好**是那两格（`product_bytes` / `product_sha256`）。普通答案里一格都不许有它们 ——
  判的是**集合**，不是某句话里有没有那个词。编辑数据那 64 位不在这一条请求里：它是 `digest`
  那条请求的事，本模块另外判它不在证据里、而在那条点名请求里（见下面那两条）。
* **点名那一条的值是真的**：摘要与 sha256 都是 64 位十六进制、字节数大于零（先打原始值再断言）。
* **点名读到的产物 == 算子那条路产出的字节**（"GUI 写回 == 算子产物"那条读数经点名请求继续活着）：
  同一份夹具、同一组参数，一条走会话（端口的 invoke），一条走命令行（写一个文件），两边逐字节相同。
* **普通编辑不再编码产物**：一个括号（读一次相位累计 → 跑一条编辑命令 → 再读一次）里
  `motion_encode` 的 calls 差必须是 **0**；同一个括号里撤销深度必须动过 —— 所以这不是靠"什么都没
  发生"凑出来的 0。
* **点名就要付这笔钱**：同一台窗口上，一个括号里跑那条点名请求 ⇒ `motion_encode` 的 calls 差
  必须 **> 0**。
* **没点名 ⇒ 缺席，不是旧值**：点名之后再去问一条普通命令，那三格是**没有**（不是空串，也不是
  上一次的读数）。
* **反证能红**：同一条判据函数喂给"把证据塞回每一条答案"的那一份键集必须红，并点名是哪几格；
  控制臂先自证那两条真实读数本来是绿的。

harness 与别处共用：起窗口、发请求、收答案都是 tests/test_92_control_port.py 那个 Port（同一形状，
一个窗口跑完整串请求）；真资产由 tests/ground_truth.py 定位（缺 ⇒ 红，不 skip）。
读数只来自这一台窗口自己交出来的答案与相位累计，不读源码。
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
from test_92_control_port import Port, run_cli, sha256_file   # noqa: E402 —— 既有那个起真窗口的 harness

import tmp_root                                       # noqa: E402

TMP = tmp_root.tmp_dir("t105-evidence-leaves")

#: 那条按需的只读请求，以及读数里那一格的名字（相位名与两个格名都与产品同一组名字）。
PHASES_OP = "phases"
ENCODE_PHASE = "motion_encode"
CALLS_KEY = "calls"
MS_KEY = "ms"

#: 点名要证据的那条会话命令，以及它多出来的那两格（名字来自产品，判据按名字取值）。
EVIDENCE_COMMAND = "evidence"
#: 证据那条请求**不该**带的那一格：编辑数据的摘要归摘要那条请求（本模块判它不在证据里）。
DIGEST_CELL = "edit_digest"
BYTES_CELL = "product_bytes"
SHA_CELL = "product_sha256"
EVIDENCE_CELLS = (BYTES_CELL, SHA_CELL)
#: 摘要那条请求（点名要那 64 位的那一条）与它答出来的那一格。
DIGEST_COMMAND = "digest"
DIGEST_VALUE_CELL = "digest_value"
DIGEST_SCOPE = "edit_data"
HEX64 = r"^[0-9a-f]{64}$"

#: 这一台窗口上那串请求的位置：先擦到一个便宜又确定的帧（括号之外），编辑那条命令要先有一根选中的骨。
WARM_FRAME = 5
WARMED_BONE = 0
EDIT_COMPONENT = "py"
EDIT_VALUE = 12.3456789

#: 产物那条判据用的夹具与那一次编辑：夹具是仓里那份**可复现**的动作（源文件与重编码逐字节相同，
#: 所以算子那条路收得下它 —— 真资产里那份长动作不可复现，算子会按名字拒绝）。
SHIPPED_SOURCE = os.path.join(ROOT, "assets", "fixtures", "shrinkable-tail.vmd")
PRODUCT_BONE = "\u30bb\u30f3\u30bf\u30fc"
PRODUCT_FRAME = 7
PRODUCT_TRANSLATION = "1,2,3"
PRODUCT_ROTATION = "0,0,0,1"
SET_OPERATOR = "motion_set_key"


def setUpModule():
    #   这一模块自己的 scratch 只有一个落点（tmp_root 只算路径，不建目录）。
    os.makedirs(TMP, exist_ok=True)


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


def carried_evidence_problems(label, cells):
    """一个答案里有没有证据那两格：有 ⇒ 点名是哪几格（判**集合**，不判措辞）。

    它只用一份键集，所以把"证据塞回每一条答案"的那一份喂进来它照样判 —— 反证臂就是这么做的。
    """
    carried = sorted(name for name in EVIDENCE_CELLS if name in set(cells))
    if not carried:
        return []
    return ["%s carries %s: the evidence about the write-back product (the delivered bytes and their sha)"
            " is supposed to be **absent** from an ordinary answer and produced only when a request names it"
            % (label, ", ".join(carried))]


def carried_digest_problems(label, cells):
    """一个答案里有没有编辑数据那 64 位：有 ⇒ 点名它（那是 digest 那条请求的事）。"""
    if DIGEST_CELL not in set(cells):
        return []
    return ["%s carries %s: the edit data content digest belongs to the request that names it (the %s"
            " command); the evidence request is about the product the motion encodes to"
            % (label, DIGEST_CELL, DIGEST_COMMAND)]


def named_answer_problems(ordinary, named):
    """点名那一条的答案：普通答案里有的它都有，多出来的**恰好**是那三格。"""
    problems = []
    missing = sorted(set(ordinary) - set(named))
    if missing:
        problems.append("the answer to the named request is missing cells an ordinary answer carries: %s"
                        % ", ".join(missing))
    extra = sorted(set(named) - set(ordinary))
    if extra != sorted(EVIDENCE_CELLS):
        problems.append("the answer to the named request differs from an ordinary answer by %s; naming the"
                        " evidence is supposed to add exactly %s"
                        % (", ".join(extra) or "(nothing)", ", ".join(sorted(EVIDENCE_CELLS))))
    return problems


def encode_count_problems(label, wanted, delta):
    """一个括号里产物编码跑了几遍：期望几遍、拿到几遍（只用两次读数之差这一个数）。"""
    calls = calls_of(delta, ENCODE_PHASE)
    if calls is None:
        return ["%s: this bracket carries no call count for the whole-motion encode (the reading for %s is"
                " %r)" % (label, ENCODE_PHASE, delta.get(ENCODE_PHASE))]
    if calls != wanted:
        return ["%s: the whole-motion encode ran %d time(s) inside this bracket; this bracket is supposed to"
                " run it exactly %d (%s). More means the product is still being encoded for a command that"
                " nobody asked; fewer means the request that named the evidence did not produce it"
                % (label, calls, wanted, json.dumps(delta.get(ENCODE_PHASE)))]
    return []


class TheEvidenceLeavesTheOrdinaryAnswerTest(unittest.TestCase):
    """一台离屏窗口上：常规答案不带证据、点名那条带、普通编辑不再编码产物、点名才编码。"""

    @classmethod
    def setUpClass(cls):
        #   真资产先定位：缺了要红，而红之前不该先付一次窗口冷启。
        cls.model = ground_truth.require_miku()
        cls.motion = ground_truth.require_lamb()
        cls.port = Port(label="t105-evidence")
        if cls.port.port is None:
            raise AssertionError("the window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        for label, code in (("open_model", "mmdm.invoke_operator('open_model', path=%r)['data']" % cls.model),
                            ("open_motion", "mmdm.invoke_operator('open_motion', path=%r)['data']" % cls.motion)):
            answer = cls.run_script(code)
            if not answer.get("ok"):
                raise AssertionError("%s did not run: %s" % (label, fold(json.dumps(answer))))
        #   括号之外的两件事：编辑那条命令要先有一根选中的骨，再擦到一个便宜又确定的帧。
        cls.run_script("mmdm.invoke_operator('select_bone', index=%d)['data']" % WARMED_BONE)
        cls.run_script("mmdm.invoke_operator('set_frame', frame=%d)['data']" % WARM_FRAME)

        #   两条答案的键集：都来自这一台窗口自己交出来的对象（脚本把返回的那份对象原样印出来）。
        cls.ordinary_answer = cls.answer_object("mmdm.invoke_operator('set_frame', frame=%d)['data']" % WARM_FRAME)
        cls.ordinary_keys = sorted(cls.ordinary_answer.keys())
        cls.named_answer = cls.answer_object("mmdm.invoke_operator('%s')['data']" % EVIDENCE_COMMAND)
        cls.named_keys = sorted(cls.named_answer.keys())
        #   摘要那 64 位是**另一条**点名请求：它答出来的那一份在这里也读一遍（证据里不许有它）。
        cls.digest_answer = cls.answer_object(
            "mmdm.invoke_operator('%s', scope=%r, frame='None', start_frame='None', preview='None')['data']"
            % (DIGEST_COMMAND, DIGEST_SCOPE))
        cls.digest_keys = sorted(cls.digest_answer.keys())
        #   点名之后再去问一条普通命令：那三格在这里必须是**缺席**（旧值会是上一次的读数）。
        cls.after_the_naming = cls.answer_cells("mmdm.invoke_operator('set_frame', frame=%d)['data']" % WARM_FRAME)
        #   端口那一封信封自己那一格（state）也是常规答案：它一格证据都不许带。
        cls.envelope_cells = sorted((cls.ask({"op": "run_script",
                                              "script": "import mmdm\nmmdm.invoke_operator('set_frame', frame=%d)['data']"
                                                        % WARM_FRAME}).get("state") or {}).keys())

        #   两个括号：一条真的改了值的编辑命令、一条点名要证据的请求。
        cls.brackets = {}
        cls.brackets["one edit"] = cls.bracket(
            "one edit", "mmdm.invoke_operator('edit_pose', component=%r, value=%r)['data']" % (EDIT_COMPONENT, EDIT_VALUE))
        cls.brackets["the evidence named"] = cls.bracket(
            "the evidence named",
            "import json\nprint(json.dumps(mmdm.invoke_operator('%s')['data']))" % EVIDENCE_COMMAND)

        #   产物那条判据：换一份**可复现**的动作进这个会话，同一组参数各走一条路。
        cls.product_edit = {"bone": PRODUCT_BONE, "frame": str(PRODUCT_FRAME),
                            "translation": PRODUCT_TRANSLATION, "rotation": PRODUCT_ROTATION}
        answer = cls.run_script("mmdm.invoke_operator('open_motion', path=%r)['data']" % SHIPPED_SOURCE)
        if not answer.get("ok"):
            raise AssertionError("the reproducible fixture did not load: %s" % fold(json.dumps(answer)))
        cls.invoke = cls.ask({"op": "run_operator", "operator": SET_OPERATOR, "context": "invoke",
                              "params": cls.product_edit})
        cls.product_named = cls.answer_object("mmdm.invoke_operator('%s')['data']" % EVIDENCE_COMMAND)
        cls.cli_product = os.path.join(TMP, "cli-product.vmd")
        if os.path.isfile(cls.cli_product):
            os.remove(cls.cli_product)
        argv = ["--model", cls.model, "--motion", SHIPPED_SOURCE, "--output", cls.cli_product]
        for name, value in sorted(cls.product_edit.items()):
            argv += ["--" + name, value]
        cls.cli = run_cli(SET_OPERATOR, *argv)

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    # ---- 这一台窗口上的几件小事（只有一处实现，判据不自己拼请求）----

    @classmethod
    def ask(cls, request):
        return cls.port.ask_json(request, read_timeout=900)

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
        """一条会话命令**自己的答案**（脚本把返回的那份对象原样印出来，判据读的就是它）。"""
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
        """一个括号：读一次、跑这段脚本、再读一次。原始数字在这里就打出来。"""
        before_answer = cls.ask({"op": PHASES_OP})
        before = before_answer.get(PHASES_OP) or {}
        answer = cls.run_script(code)
        after = cls.ask({"op": PHASES_OP}).get(PHASES_OP) or {}
        delta = delta_of(before, after)
        record = {"label": label, "code": code, "answer": answer, "delta": delta,
                  "duration_ms": answer.get("duration_ms"),
                  "encode_calls": calls_of(delta, ENCODE_PHASE),
                  "undo_depth_before": int((before_answer.get("state") or {}).get("undo_depth") or 0),
                  "undo_depth_after": int((answer.get("state") or {}).get("undo_depth") or 0)}
        print("[T105] bracket %s: %s" % (label, code))
        print("[T105]   duration_ms=%r queue.waited_ms=%r ok=%r refused=%r"
              % (answer.get("duration_ms"), (answer.get("queue") or {}).get("waited_ms"),
                 answer.get("ok"), answer.get("refused")))
        for phase in sorted(delta):
            reading = delta.get(phase) or {}
            print("[T105]   %-24s calls=%-4s ms=%s"
                  % (phase, reading.get(CALLS_KEY), reading.get(MS_KEY)))
        print("[T105]   motion_encode calls in this bracket = %r; undo_depth %d -> %d"
              % (record["encode_calls"], record["undo_depth_before"], record["undo_depth_after"]))
        return record

    # ---- 判据 ----

    def test_an_ordinary_answer_carries_neither_the_digest_nor_the_product(self):
        #   读数取自**一次真跑**：这台窗口离屏，会话就开在上面。
        print("[T105] the premise: %s, %s cpu(s), offscreen window"
              % (platform.platform(), os.cpu_count()))
        print("[T105] an ordinary answer's cells: %s" % json.dumps(self.ordinary_keys))
        print("[T105] the evidence request cells: %s" % json.dumps(self.named_keys))
        print("[T105] the digest request cells:   %s" % json.dumps(self.digest_keys))
        problems = carried_evidence_problems("an ordinary session command answer", self.ordinary_keys)
        problems += carried_evidence_problems("the port answer state block", self.envelope_cells)
        problems += carried_digest_problems("an ordinary session command answer", self.ordinary_keys)
        problems += carried_digest_problems("the evidence request answer", self.named_keys)
        self.assertEqual(problems, [], "\n".join(problems))
        problems = named_answer_problems(self.ordinary_keys, self.named_keys)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_named_request_answers_with_the_product_and_not_with_the_digest(self):
        reading = self.named_answer
        print("[T105] the evidence request answered: %s"
              % json.dumps({name: reading.get(name) for name in EVIDENCE_CELLS}, sort_keys=True))
        self.assertRegex(str(reading.get(SHA_CELL)), HEX64,
                         "the named request product sha256 is not a sha256: %r" % (reading.get(SHA_CELL),))
        self.assertGreater(int(reading.get(BYTES_CELL) or 0), 0,
                           "the named request reports a product of zero bytes: %r" % (reading,))
        self.assertNotIn(DIGEST_CELL, reading,
                         "the evidence request handed out the edit-data digest: that 64-bit value belongs"
                         " to the request that names it (%s)" % DIGEST_COMMAND)

    def test_the_digest_comes_from_the_request_that_names_it(self):
        #   摘要那条请求：点名要才给，给的是 64 位小写 hex，而且它**不是**证据那一格。
        value = str(self.digest_answer.get(DIGEST_VALUE_CELL) or "")
        print("[T105] the digest request answered scope=%r value=%s"
              % (self.digest_answer.get("digest_scope"), value))
        self.assertEqual(self.digest_answer.get("digest_scope"), DIGEST_SCOPE,
                         "the digest request answered for another scope: %r" % (self.digest_answer,))
        self.assertRegex(value, HEX64,
                         "the digest request value is not a sha256: %r" % (value,))
        self.assertNotIn(DIGEST_VALUE_CELL, self.named_keys,
                         "the evidence request carries the digest value cell, so the two requests are not"
                         " two requests after all")

    def test_the_named_request_returns_the_product_the_operator_path_produces(self):
        #   同一个算子、同一组参数、同一份输入：会话这一侧点名读到的产物 == 命令行那一侧写出的文件。
        self.assertEqual(self.invoke.get("exit_code"), 0,
                         "the session-side edit did not run: %s"
                         % fold(self.invoke.get("refusal") or self.invoke.get("text")))
        self.assertEqual(self.cli.returncode, 0,
                         "the command-line side did not run: %s" % fold(self.cli.stdout + self.cli.stderr))
        self.assertTrue(os.path.isfile(self.cli_product),
                        "the command-line side wrote no product: %s" % fold(self.cli.stdout))
        on_disk = sha256_file(self.cli_product)
        named = str(self.product_named.get(SHA_CELL))
        named_bytes = int(self.product_named.get(BYTES_CELL) or 0)
        print("[T105] the named request: %s bytes sha256=%s" % (named_bytes, named))
        print("[T105] the operator path:   %d bytes sha256=%s (%s)"
              % (os.path.getsize(self.cli_product), on_disk, self.cli_product))
        self.assertEqual(named, on_disk,
                         "the product the named request reports is not the bytes the operator path produces:"
                         " %s vs %s" % (named, on_disk))
        self.assertEqual(named_bytes, os.path.getsize(self.cli_product),
                         "the two sides disagree about how many bytes the product is")

    def test_an_ordinary_edit_encodes_no_product(self):
        bracket = self.brackets["one edit"]
        problems = encode_count_problems(bracket["label"], 0, bracket["delta"])
        self.assertEqual(problems, [], "\n".join(problems))
        #   这 0 不是"什么都没发生"凑出来的：同一括号里编辑数据真的变了（撤销栈上多了一格）。
        print("[T105] the edit bracket moved the undo depth %d -> %d"
              % (bracket["undo_depth_before"], bracket["undo_depth_after"]))
        self.assertGreater(bracket["undo_depth_after"], bracket["undo_depth_before"],
                           "the edit in this bracket produced no undo step at all, so the zero above means"
                           " nothing: %s" % fold(json.dumps(bracket["answer"])))

    def test_naming_the_evidence_encodes_the_product(self):
        bracket = self.brackets["the evidence named"]
        calls = bracket["encode_calls"]
        print("[T105] the evidence bracket ran the whole-motion encode %r time(s)" % (calls,))
        self.assertTrue((calls or 0) > 0,
                        "naming the evidence did not produce the product (the whole-motion encode ran %r"
                        " time(s)): %s" % (calls, json.dumps(bracket["delta"])))

    def test_the_evidence_is_absent_after_it_was_not_asked_for(self):
        #   点名之后问的普通答案：旧值会是上一次那三个读数，所以这一条判的就是"没有"与"旧值"之分。
        print("[T105] the ordinary answer asked after the naming: %s" % json.dumps(self.after_the_naming))
        problems = carried_evidence_problems("the ordinary answer asked after the evidence was named",
                                             self.after_the_naming)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_putting_the_evidence_back_into_every_answer_turns_that_criterion_red(self):
        #   反证臂：同一条判据函数喂给"把证据塞回每一条答案"的那一份键集 —— 它必须红，并点名是哪几格。
        control = carried_evidence_problems("an ordinary session command's answer", self.ordinary_keys)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        control = carried_evidence_problems("the ordinary answer asked after the evidence was named",
                                            self.after_the_naming)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)

        every_answer = set(self.ordinary_keys) | set(EVIDENCE_CELLS)
        problems = carried_evidence_problems("an ordinary session command answer", every_answer)
        self.assertTrue(problems, "an answer that carries the product is still judged as fine =>"
                                  " this criterion spins on nothing")
        for name in EVIDENCE_CELLS:
            self.assertIn(name, "\n".join(problems),
                          "when it goes red it has to name the cell it judged: %s" % problems)
        #   第二半反证：把编辑数据那一格塞进**证据**那条答案里也必须红（它属于摘要那条请求）。
        with_the_digest = set(self.named_keys) | {DIGEST_CELL}
        problems = carried_digest_problems("the evidence request answer", with_the_digest)
        self.assertTrue(problems, "an evidence answer that carries the edit-data digest is still judged as"
                                  " fine => this criterion spins on nothing")
        self.assertIn(DIGEST_CELL, "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
