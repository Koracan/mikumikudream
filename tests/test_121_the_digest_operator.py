#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程（**三次**：一台离屏窗口跑完整串请求、一次 timeline dump（那一跑交出
#   两份参照值：那一帧的摘要与另一条前端点名求到的编辑数据摘要）与一次窗口探针
#   —— 后两个也是 mmdm_gui.exe 的一次启动），所以它在 tests/run_all_collect.py 的
#   WINDOW_COLD_START_BUDGETS 里有一笔预算 —— 那次冷启数是 worker 数出来的（数在 subprocess.Popen
#   那条缝上），不是按耗时估的。一台窗口跑完整串请求是这笔预算小的原因。
"""求摘要那条算子：本仓**唯一**按请求算内容摘要（那 64 位 sha256）的地方。

判的是**行为与集合**，不判措辞：

* **三个作用域的值与今天那几处产出的值逐位相同**（同一次真跑里对着判）：整份编辑数据 == 另一条前端
  （时间轴 dump 自己点名求到的那一格，两条路各自借一份宿主视图交字节）；视口那一批字节（装配出来的顶点流 + 索引流）==
  `appearance` 那条命令里点名要出来的那一格 `upload_batch_sha256`（它与装配的身份那一格是两件事）；
  某一帧 == timeline dump 的 `requests[].frames.digest`（今天给全 64 位的那一份读数）。
  **判据里没有"新算一遍自己比自己"**：两侧都是产品那一跑自己交出来的读数。
* **答案里的格子**：`digest_scope` 就是点名的那一个、`digest_value` 是 64 位小写 hex、与帧有关的
  两个作用域带 `digest_frame`（编辑数据那一份与帧无关 ⇒ 那一格**缺席**）。普通答案里这几格一个都没有。
* **同一输入求两次逐位相同**（内容摘要是字节的函数，不是"这一次"的函数）。
* **改一个受它覆盖的字节 ⇒ 值必须变**（三个作用域各判一次，改动是产品里那一条真编辑）。
* **上下文是钉子**：点名一个会话不站在那儿的帧 / 另一份预览 ⇒ 具名拒绝（什么都没算）；不认识的作用域
  ⇒ 具名拒绝并列出那几个合法取值（闭集）。
* **相位账**：普通（只读）命令那个括号里 `edit_digest` 的 calls 差是 **0**；求摘要那条命令那个括号里
  是 **1** —— 也就是说"算"这件事只发生在被点名的括号里。
* **两面同值**：脚本（`mmdm.invoke_operator('digest', …)`）与控制台那条 `console:` 路（窗口探针）在
  **同一个会话状态**下给出逐位相同的 64 位 —— 两条路点名的是同一条算子。
* **反证能红**：同一条判据函数喂给"某个作用域答空 / 少一位 / 换了别的字节 / 换了别的作用域"的那几份
  读数必须红并点名是哪个作用域；控制臂先自证三个真实读数本来是绿的。

读数的取法与 tests/test_105 同一条路：一条算子**自己的答案**由脚本把返回的那份对象原样印出来
（`ANSWER <json>` 那一行），判据读的就是它 —— 端口的信封那一格（`state`）永远是常规答案。
harness 与别处共用：起窗口、发请求、收答案都是 tests/test_92_control_port.py 那个 Port（同一形状，
一个窗口跑完整串请求）；真资产由 tests/ground_truth.py 定位（缺 ⇒ 红，不 skip）。
"""
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import ground_truth                                   # noqa: E402 —— 真资产的定位与红契约
from test_13_gui_shell import gui_environment         # noqa: E402 —— 窗口二进制与它需要的 Qt bin
from test_92_control_port import Port                 # noqa: E402 —— 既有那个起真窗口的 harness

import tmp_root                                       # noqa: E402

TMP = tmp_root.tmp_dir("t121-digest-operator")
#: 时间轴那条读数的启动器（命令行那个程序：不链 Qt，不占窗口冷启账）。
CLI = os.path.join(ROOT, "build", "mmdm.exe")
HEX64 = re.compile(r"^[0-9a-f]{64}$")

#: 那条算子与它多出来的三格（名字来自产品，判据按名字取值）。
DIGEST_COMMAND = "digest"
SCOPE_CELL = "digest_scope"
VALUE_CELL = "digest_value"
FRAME_CELL = "digest_frame"
DIGEST_CELLS = (SCOPE_CELL, VALUE_CELL, FRAME_CELL)
#: 算子入口（端口那条 invoke 路）与它的名字。
DIGEST_OPERATOR = "content_digest"
#: 三个作用域（闭集；名字来自产品那一份声明）。
EDIT_SCOPE = "edit_data"
VIEWPORT_SCOPE = "viewport_batch"
FRAME_SCOPE = "frame"
SCOPES = (EDIT_SCOPE, VIEWPORT_SCOPE, FRAME_SCOPE)
#: 与"某一帧"有关的两个作用域才有 `digest_frame` 那一格。
FRAME_SCOPES = (VIEWPORT_SCOPE, FRAME_SCOPE)

#: 相位账：那一相的名字与它的那一格读数。
PHASES_OP = "phases"
DIGEST_PHASE = "edit_digest"
CALLS_KEY = "calls"

#: 这一台窗口上那串请求的位置：先擦到一个便宜又确定的帧、选一根骨（编辑要它）。
WARM_FRAME = 5
WARMED_BONE = 0
READ_BRACKET_BONE = 1
#: 那条真的改了值的编辑：选中骨的这个分量写成一个**与它此刻不同的**值。
EDIT_COMPONENT = "py"
EDIT_VALUE = 12.3456789
#: 上下文钉子的两个反证：会话不站在那儿的帧、不是会话此刻那一份的预览。
OTHER_FRAME = 999
OTHER_PREVIEW = "real-time"
#: 不认识的作用域名字：一个词，不像那三个里的任何一个。
UNKNOWN_SCOPE = "everything"
#: 控制台那一段（窗口探针那条 console: 路）打出来的那一行。
CONSOLE_MARK = "CONSOLE-DIGEST "
#: 脚本把一条算子自己的答案印出来的那一行的标记。
ANSWER_MARK = "ANSWER"


def setUpModule():
    os.makedirs(TMP, exist_ok=True)


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def digest_scope_code(scope):
    """那条会话动作的调用：作用域照给，三格上下文一律 None（用会话此刻那一份）。"""
    return ("mmdm.invoke_operator('%s', scope=%r, frame='None', start_frame='None', preview='None')['data']"
            % (DIGEST_COMMAND, scope))


def case_problems(label, scope, answer, frame=None, wanted=None):
    """一条算子自己的答案：算出来了没有、是不是 64 位、作用域那一格对不对、与参照值一样吗。

    反证臂就是把这个函数喂给"答空 / 少一位 / 另一个作用域的答案"那几份读数（不必去改产品）。
    """
    if not isinstance(answer, dict):
        return ["%s (%s): the answer is not an object: %r" % (label, scope, answer)]
    problems = []
    value = answer.get(VALUE_CELL)
    if not isinstance(value, str) or not value:
        problems.append("%s (%s): the answer carries no %s (or an empty one): %r"
                        % (label, scope, VALUE_CELL, value))
    elif not HEX64.match(value):
        problems.append("%s (%s): %s is not 64 lowercase hex digits: %r" % (label, scope, VALUE_CELL, value))
    elif wanted is not None and value != wanted:
        problems.append("%s (%s): the digest of that scope is not the value today's producer hands over"
                        " for the same bytes: %s != %s" % (label, scope, value, wanted))
    reported = answer.get(SCOPE_CELL)
    if reported != scope:
        problems.append("%s (%s): the answer says the digest is of the scope %r: %r"
                        % (label, scope, SCOPE_CELL, reported))
    if scope in FRAME_SCOPES and frame is not None and answer.get(FRAME_CELL) != frame:
        problems.append("%s (%s): the answer says this digest is about %r, and the session stands on frame %r"
                        % (label, scope, answer.get(FRAME_CELL), frame))
    if scope == EDIT_SCOPE and FRAME_CELL in answer:
        problems.append("%s (%s): the answer carries a %s for the whole edit data, which is not about one"
                        " frame: %r" % (label, scope, FRAME_CELL, answer.get(FRAME_CELL)))
    return problems


def count_problems(label, wanted, delta):
    """一个括号里那份编辑数据摘要算了几遍（两次累计读数之差）。"""
    reading = delta.get(DIGEST_PHASE)
    if not isinstance(reading, dict):
        return ["%s: this bracket carries no %r reading: %r" % (label, DIGEST_PHASE, delta)]
    calls = reading.get(CALLS_KEY)
    if isinstance(calls, bool) or not isinstance(calls, int):
        return ["%s: %r is not a call count: %r" % (label, DIGEST_PHASE, reading)]
    if calls != wanted:
        return ["%s: the edit-data digest was computed %d time(s) inside this bracket; the contract says %d"
                " for this shape (a digest is computed on request only - never as a side effect of another"
                " command): %s" % (label, calls, wanted, json.dumps(reading))]
    return []


def phase_delta(before, after):
    delta = {}
    for name in sorted(set(before) | set(after)):
        was = before.get(name) if isinstance(before.get(name), dict) else {}
        now = after.get(name) if isinstance(after.get(name), dict) else {}
        delta[name] = {CALLS_KEY: int(now.get(CALLS_KEY) or 0) - int(was.get(CALLS_KEY) or 0)}
    return delta


class TheDigestOperatorTest(unittest.TestCase):
    """一台离屏窗口上现读三个作用域、三面与那几格读数。"""

    @classmethod
    def setUpClass(cls):
        cls.model = ground_truth.require_miku()
        cls.motion = ground_truth.require_lamb()
        cls.port = Port(label="t121-digest")
        if cls.port.port is None:
            raise AssertionError("the window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        cls.answers = {}
        for label, code in (("open_model", "mmdm.invoke_operator('open_model', path=%r)['data']" % cls.model),
                            ("open_motion", "mmdm.invoke_operator('open_motion', path=%r)['data']" % cls.motion),
                            ("warm frame", "mmdm.invoke_operator('set_frame', frame=%d)['data']" % WARM_FRAME),
                            ("select a bone", "mmdm.invoke_operator('select_bone', index=%d)['data']" % WARMED_BONE)):
            answer = cls.run_script(code)
            if not answer.get("ok"):
                raise AssertionError("%s did not run: %s" % (label, fold(json.dumps(answer))))

        #   今天那几处产出（同一次真跑、同一台会话上读；判据不自己算一份参照值）。
        #   编辑数据那一份来自**另一条前端**：时间轴 dump 自己点名求的那一格（它借的那份宿主视图与那条算子借的
        #   不是同一份，所以这两处对上不是"自己比自己"）。
        other = cls.readings_from_the_other_front_end(cls.model, cls.motion)
        cls.today = {
            EDIT_SCOPE: other["edit_data"],
            #   视口那一批：那一格是**内容摘要**（装配自己不算摘要，它拼的是身份）——
            #   值与改动前那一份逐位相同：这一条正控一字未动。
            VIEWPORT_SCOPE: cls.answer_object("mmdm.invoke_operator('appearance')['data']").get("upload_batch_sha256"),
            FRAME_SCOPE: other["frame"],
        }
        #   三个作用域各点名一次（这一跑的三份答案就是后面所有判据的读数）。
        for scope in SCOPES:
            cls.answers[scope] = cls.answer_object(digest_scope_code(scope))
        #   同一输入求两次。
        cls.answers["twice"] = cls.answer_object(digest_scope_code(FRAME_SCOPE))
        #   算子入口那条路（端口自己的 invoke）：与上面那三份答案取在**同一个**会话状态上
        #（下面那条真编辑会把编辑数据那一份换掉）。
        cls.operator_entry = cls.ask({"op": "run_operator", "context": "invoke",
                                      "operator": DIGEST_OPERATOR,
                                      "params": {"scope": EDIT_SCOPE}})
        #   两个括号：一条什么都没改的读命令、一条求摘要的命令。
        cls.brackets = {
            "a command that changed nothing": cls.bracket(
                "a command that changed nothing",
                "mmdm.invoke_operator('select_bone', index=%d)['data']\nmmdm.invoke_operator('set_frame', frame=%d)['data']" % (READ_BRACKET_BONE, WARM_FRAME)),
            "the digest request": cls.bracket("the digest request", digest_scope_code(EDIT_SCOPE)),
        }
        #   改一个受摘要覆盖的字节：编辑前后各求一次（三个作用域各一对）。
        cls.before_edit = {scope: cls.answer_object(digest_scope_code(scope)) for scope in SCOPES}
        cls.edit = cls.run_script("mmdm.invoke_operator('edit_pose', component=%r, value=%r)['data']" % (EDIT_COMPONENT, EDIT_VALUE))
        cls.after_edit = {scope: cls.answer_object(digest_scope_code(scope)) for scope in SCOPES}
        #   退出口：不认识的 scope、对不上的帧、对不上的预览。
        cls.unknown_scope = cls.refused_script(digest_scope_code(UNKNOWN_SCOPE))
        cls.pinned_frame = cls.refused_script(
            "mmdm.invoke_operator('%s', scope=%r, frame=%r, start_frame='None', preview='None')['data']"
            % (DIGEST_COMMAND, FRAME_SCOPE, str(OTHER_FRAME)))
        cls.pinned_preview = cls.refused_script(
            "mmdm.invoke_operator('%s', scope=%r, frame='None', start_frame='None', preview=%r)['data']"
            % (DIGEST_COMMAND, EDIT_SCOPE, OTHER_PREVIEW))
        #   普通答案里那几格是缺席（键集来自脚本印出来的那份对象）。
        cls.ordinary = cls.answer_object("mmdm.invoke_operator('select_bone', index=0)['data']")
        #   第三面：窗口里那条算子（控制台那条 console: 路）。
        cls.console = cls.console_face(cls.model, cls.motion)

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    # ---- 几件小事（只有一处实现）----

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
        answer = cls.run_script("import json\nprint(%r, json.dumps(%s, sort_keys=True))"
                                % (ANSWER_MARK, code))
        if not answer.get("ok"):
            raise AssertionError("the command did not run: %s" % fold(json.dumps(answer)))
        return cls.printed(answer, ANSWER_MARK)

    @classmethod
    def refused_script(cls, code):
        """点名一条**会被拒绝**的命令：把拒绝接住，好让这一跑判过、那两样读数原样带回来。"""
        lines = ["import mmdm", "try:", "    " + code,
                 "    print('ACCEPTED')",
                 "except mmdm.ContextRefusedError as exc:",
                 "    print('REFUSED %d %s' % (exc.exit_code, exc))"]
        return cls.run_script("\n".join(lines))

    @classmethod
    def phases(cls):
        block = cls.ask({"op": PHASES_OP})
        return block.get(PHASES_OP) if isinstance(block.get(PHASES_OP), dict) else {}

    @classmethod
    def bracket(cls, label, code):
        before = cls.phases()
        answer = cls.run_script(code)
        after = cls.phases()
        record = {"label": label, "code": code, "answer": answer, "delta": phase_delta(before, after)}
        print("[T121] bracket %s: %s" % (label, code.replace("\n", " | ")))
        print("[T121]   edit_digest delta = %s" % json.dumps(record["delta"].get(DIGEST_PHASE)))
        return record

    @classmethod
    def readings_from_the_other_front_end(cls, model, motion):
        """**另一条前端**那一跑的两份参照值（一次时间轴 dump 就够，别再起第二个进程）：

        * edit_data：那份 dump 自己点名求到的编辑数据摘要（它借的那份宿主视图与端口上那条算子借的不是同一份，
          所以两边逐位相同这件事才说得过去）；
        * frame：那一帧的全 64 位摘要（端口那边没有这一格：摘要只由这条前端印出来）。
        """
        os.makedirs(TMP, exist_ok=True)
        path = os.path.join(TMP, "frame-%d.json" % WARM_FRAME)
        if os.path.isfile(path):
            os.remove(path)
        #   时间轴那条读数的启动器是**命令行那个程序**（它不链 Qt）：票 04 换的只是启动器，
        #   产物（那一跑自己写出来的 JSON）一个字节不变。
        environment = gui_environment()
        env = dict(os.environ)
        env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
        proc = subprocess.run([CLI, "timeline_dump", "--output", path, "--model", model,
                               "--motion", motion, "--scrub", str(WARM_FRAME)],
                              capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=ROOT)
        if proc.returncode != 0 or not os.path.isfile(path):
            raise AssertionError("what this repository hands over today could not be read"
                                 " (timeline_dump rc=%d): %s" % (proc.returncode, fold(proc.stdout + proc.stderr)))
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        hits = [request for request in data["requests"] if request["frame"] == WARM_FRAME]
        if not hits:
            raise AssertionError("the timeline dump carries no request for frame %d" % WARM_FRAME)
        return {"edit_data": data.get("edit_before_sha256"),
                "frame": hits[-1]["frames"]["digest"]}

    @classmethod
    def console_face(cls, model, motion):
        """控制台那条路（窗口探针的 console: op）：点名的是同一条算子。"""
        environment = gui_environment()
        env = dict(os.environ)
        env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
        env["QT_QPA_PLATFORM"] = "offscreen"
        env["MMDM_DATA_DIR"] = os.path.join(TMP, "probe")
        argv = [environment.exe, "window_probe",
                "--op", "console:import mmdm",
                "--op", "console:mmdm.invoke_operator('open_model', path=%r)['data']" % model.replace("\\", "/"),
                "--op", "console:mmdm.invoke_operator('open_motion', path=%r)['data']" % motion.replace("\\", "/"),
                "--op", "console:mmdm.invoke_operator('set_frame', frame=%d)['data']" % WARM_FRAME,
                "--op", "console:print(%r + mmdm.invoke_operator('%s', scope=%r, frame='None',"
                        " start_frame='None', preview='None')['data']['%s'])"
                        % (CONSOLE_MARK, DIGEST_COMMAND, FRAME_SCOPE, VALUE_CELL)]
        proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", env=env, cwd=ROOT)
        #   探针那几行里既有**打印出来的**那一行，也有控制台回显的**代码**那一行（代码里就带着那个标记），
        #   所以只认后面跟着 64 位十六进制的那几次。
        values = re.findall(re.escape(CONSOLE_MARK) + r"([0-9a-f]{64})", proc.stdout)
        return {"returncode": proc.returncode, "values": values,
                "tail": [line for line in proc.stdout.splitlines() if line.startswith("[STEP]")][-2:]}

    # ---- 判据 ----

    def test_the_three_scopes_are_the_values_today_produces(self):
        print("[T121] the values today's producers hand over: %s" % json.dumps(self.today, sort_keys=True))
        problems = []
        for scope in SCOPES:
            print("[T121] %-15s digest=%s matches_today=%s"
                  % (scope, self.answers[scope].get(VALUE_CELL),
                     self.answers[scope].get(VALUE_CELL) == self.today[scope]))
            problems += case_problems("the named request", scope, self.answers[scope],
                                      frame=WARM_FRAME, wanted=self.today[scope])
        self.assertEqual(problems, [], "\n".join(problems))
        # 那三份参照值自己必须是真的 64 位（否则上面那几条是空转：空 == 空也"逐位相同"）。
        for scope, value in sorted(self.today.items()):
            self.assertIsNotNone(value, "today's producer %s handed over nothing at all" % scope)
            self.assertRegex(str(value), HEX64, "today's producer %s handed over %r" % (scope, value))

    def test_the_same_request_twice_is_bit_for_bit_the_same(self):
        first = self.answers[FRAME_SCOPE].get(VALUE_CELL)
        second = self.answers["twice"].get(VALUE_CELL)
        print("[T121] two identical requests: %s / %s" % (first, second))
        self.assertRegex(str(first), HEX64)
        self.assertEqual(first, second, "two identical requests to the same session gave two different"
                                        " content digests, so the value is not a function of the bytes")

    def test_one_changed_byte_changes_every_scope(self):
        problems = []
        for scope in SCOPES:
            before = self.before_edit[scope].get(VALUE_CELL)
            after = self.after_edit[scope].get(VALUE_CELL)
            print("[T121] %-15s before=%s after=%s" % (scope, before, after))
            if not self.edit.get("ok"):
                problems.append("the edit this criterion needs did not happen: %s" % fold(self.edit.get("text")))
                break
            if before == after:
                problems.append("(%s): the digest of that scope did not change after a real edit, so it does"
                                " not cover the bytes it claims to (before == after == %r)" % (scope, before))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_pin_the_session_does_not_say_is_refused_by_name(self):
        for label, answer, needle in (("a frame the session does not stand on", self.pinned_frame,
                                       str(OTHER_FRAME)),
                                      ("a preview the session is not in", self.pinned_preview,
                                       OTHER_PREVIEW)):
            text = fold(answer.get("text"))
            print("[T121] %s -> %s" % (label, text))
            self.assertIn("REFUSED 2", answer.get("text") or "",
                          "a context pin this session does not say was not refused (rc=2): %s" % text)
            self.assertIn(needle, text, "the refusal does not name the value that did not match: %s" % text)
        # 拒绝 = 什么都没做：那一次不许交出一份摘要（脚本没走到打印那一行）。
        for answer in (self.pinned_frame, self.pinned_preview):
            self.assertNotIn("ACCEPTED", answer.get("text") or "",
                             "a refused request still ran through: %s" % fold(json.dumps(answer)))

    def test_an_unknown_scope_is_refused_and_the_closed_set_is_named(self):
        text = fold(self.unknown_scope.get("text"))
        print("[T121] an unknown scope -> %s" % text)
        self.assertIn("REFUSED 2", self.unknown_scope.get("text") or "",
                      "an unknown scope was not refused (rc=2): %s" % text)
        self.assertIn(UNKNOWN_SCOPE, text, "the refusal does not name the value it refused: %s" % text)
        for scope in SCOPES:
            self.assertIn(scope, text, "the refusal does not list the legal scope %r: %s" % (scope, text))

    def test_the_phase_ledger_counts_it_inside_that_bracket_only(self):
        ordinary = self.brackets["a command that changed nothing"]
        named = self.brackets["the digest request"]
        for label, record in (("a command that changed nothing", ordinary), ("the digest request", named)):
            self.assertTrue(record["answer"].get("ok"), "%s did not run: %s"
                            % (label, fold(json.dumps(record["answer"]))))
        problems = count_problems(ordinary["label"], 0, ordinary["delta"])
        problems += count_problems(named["label"], 1, named["delta"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_operator_entry_computes_the_same_value(self):
        print("[T121] run_operator %s -> ok=%r refused=%r text=%s"
              % (DIGEST_OPERATOR, self.operator_entry.get("ok"), self.operator_entry.get("refused"),
                 fold(self.operator_entry.get("text"))))
        #   端口那条 invoke 路的答案里没有数据那几格（它答的是这次执行，不是那条算子的答案），所以这里判的是它真的
        #   跑过并且点名了那 64 位；那一串与上面那条算子逐位相同这件事由那段文本兜着。
        self.assertTrue(self.operator_entry.get("ok"),
                        "the operator entry did not run: %s" % fold(json.dumps(self.operator_entry)))
        value = self.answers[EDIT_SCOPE].get(VALUE_CELL)
        self.assertIn(str(value), self.operator_entry.get("text") or "",
                      "the operator entry ran but did not name the digest the script face computed")

    def test_the_console_face_computes_the_same_value(self):
        value = self.answers[FRAME_SCOPE].get(VALUE_CELL)
        print("[T121] console face rc=%d values=%s" % (self.console["returncode"], self.console["values"]))
        self.assertEqual(self.console["returncode"], 0, "the window probe went red: %s" % self.console["tail"])
        self.assertTrue(self.console["values"], "the console face printed no digest at all: %s"
                                                % self.console["tail"])
        self.assertEqual(self.console["values"][-1], value,
                         "the digest operator read through the console computed another value (%r) than the"
                         " same operator read through the script face (%r)" % (self.console["values"][-1], value))

    def test_the_ordinary_answer_carries_none_of_those_cells(self):
        keys = sorted(self.ordinary.keys())
        print("[T121] the ordinary answer's cells: %s" % keys)
        for cell in DIGEST_CELLS:
            self.assertNotIn(cell, keys, "an ordinary command's answer carries %r, so the digest leaks out of"
                                         " the request that named it" % cell)

    def test_the_criteria_go_red_when_a_scope_answers_nothing(self):
        #   控制臂：三个真实读数本来是绿的（否则下面那几条反证是空转）。
        for scope in SCOPES:
            control = case_problems("the named request", scope, self.answers[scope],
                                    frame=WARM_FRAME, wanted=self.today[scope])
            self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        good = str(self.answers[EDIT_SCOPE].get(VALUE_CELL))
        #   反证：某一格被摘掉（答空）、被答成半截、被换成别的字节、被换成别的作用域。
        broken = {
            "the value is empty": {SCOPE_CELL: EDIT_SCOPE, VALUE_CELL: ""},
            "the value cell is missing": {SCOPE_CELL: EDIT_SCOPE},
            "the value is not a sha256": {SCOPE_CELL: EDIT_SCOPE, VALUE_CELL: good[:63]},
            "the value is another scope's": {SCOPE_CELL: EDIT_SCOPE, VALUE_CELL: self.today[FRAME_SCOPE]},
            "the scope cell is another scope": {SCOPE_CELL: FRAME_SCOPE, VALUE_CELL: good},
            "the frame cell is missing": {SCOPE_CELL: FRAME_SCOPE, VALUE_CELL: good},
        }
        for label, answer in sorted(broken.items()):
            problems = case_problems("the named request", EDIT_SCOPE, answer,
                                     frame=WARM_FRAME, wanted=self.today[EDIT_SCOPE])
            self.assertTrue(problems, "%s: a reading with %s is still judged as fine => this criterion spins on"
                                      " nothing" % (label, label))
            self.assertIn(EDIT_SCOPE, "\n".join(problems),
                          "when it goes red it has to name the scope it judged: %s" % problems)
        #   反证：一个把"每一相都在涨"读成 0 的括号台账也必须红（相位那一条判据的判别力）。
        for label, wanted, reading in (("the digest request", 1, {DIGEST_PHASE: {CALLS_KEY: 0}}),
                                       ("a command that changed nothing", 0, {DIGEST_PHASE: {CALLS_KEY: 1}})):
            problems = count_problems(label, wanted, reading)
            self.assertTrue(problems, "%s: a bracket reading %r is still judged as fine" % (label, reading))
            self.assertIn(label, "\n".join(problems), "it has to name the bracket it judged: %s" % problems)


if __name__ == "__main__":
    unittest.main(verbosity=2)
