#!/usr/bin/env python3
"""窗口与端口的关系：窗口**跟着**端口走、闲时不吃主线程、忙时排队而不是静默。

拆自 tests/test_92_control_port.py（3891 行）：共用的起跑口、线上声明的形状与共用的读数判词在
tests/control_port_support.py。

* **窗口跟着控制端口走**（票 07）：服务完一条**点名要了外观**的请求之后，窗口显示的就是会话此刻的
  样子 —— 判在一条按需的只读 op（widgets）报出来的活控件读数上；没人点名的那几条一次都不推，
  而那一块读数**只**在那条请求的答案里有（不是信封的一格）。
* **闲时不吃主线程**：两条请求之间，窗口那几格读数仍然在推进（窗口线程取件流水的计数）。
* **忙 = 排队**：模态对话框挡着时端口不跟着静止 —— 新连接照样被接受、请求照样被读完、在队伍里
  看得见（端口线程**自己的**计数），排队的请求在窗口线程空出来之后按到达顺序跑。
* **窗口线程被占住时端口不能跟着静止**：一条长活（一次被按住的导出）跑着的时候另一条连接在场，
  两条答复各自完整、各属各的请求。前提**按构造**开出来（$MMDM_EXPORT_HOLD，load 族票 08）——
  不再赌"第二条落在那 2 秒里"（见 tests/test_139 与 control_port_support 的 park_the_flight）。
"""

# WINDOW-MODULE: 本模块起窗口进程（**四**次：窗口跟着端口那一族一台、闲时那一臂一台、模态挡着
#   那一臂一台、窗口线程被长活占住那一臂一台），所以它在 tests/run_all_collect.py 的
#   WINDOW_COLD_START_BUDGETS 里有一笔预算；那个数由 worker 真的数出来（数在 subprocess.Popen
#   那条缝上），不是按耗时估的。

import json
import os
import sys
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _extra in (HERE, TOOLS):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

from control_port_support import (
    BATCH_IDENTITY,
    EXPORT_HOLD_INJECTION,
    HEX64,
    MODAL_INJECTION,
    MODEL,
    OPEN_THE_FIXTURE,
    OPEN_THE_MODEL,
    PREMISE_NOT_MET,
    PROTOCOL,
    QUEUE_FIELDS,
    RESPONSE_FIELDS,
    TMP,
    UNKNOWN_OPERATOR,
    WIDGET_FIELDS,
    WIDGET_OP,
    WIDGET_TIMELINE_FIELDS,
    WIDGET_VIEWPORT_FIELDS,
    WINDOW_OP,
    Port,
    a_hold_dir,
    fold,
    open_the_hold,
    park_the_flight,
    parked_problems,
    queue_facts,
    rearm_the_hold,
    the_ports_own_status,
    wait_for_a_reading,
    operator_declarations,
    run_cli,
    set_problems,
    setUpModule,              # noqa: F401 —— 一处实现（support 里那一份）
)


def queueing_problems(response, want_modal, min_wait_ms, min_waited_polls=0, window_block=None):
    """「这一条到底排没排队」：读数全部取自响应里 queue 那一格（端口线程自己的计数）。

    `window_block` 是可选的：那一条**点名问窗口读数**的请求的答案里那一块（它由窗口线程在**模态
    关掉之后**组装）。给了它，这一条就顺带判"这一条答案不是在对话框还挡着的时候组装的" —— 那一格
    已经从普通答案里搬进那一块（按需），所以读的是它那一条请求的答案，不是这一条的。
    """
    problems = []
    if response.get("refused") is not False:
        problems.append("it was refused (%r) instead of being queued" % (response.get("refusal"),))
    queue = response.get("queue") or {}
    if queue.get("modal_when_read") is not want_modal:
        problems.append("queue.modal_when_read=%r (expected %r: the wire thread records whether a modal was "
                        "up when it read this one)" % (queue.get("modal_when_read"), want_modal))
    if int(queue.get("waited_ms", -1)) < min_wait_ms:
        problems.append("queue.waited_ms=%r (expected at least %d)" % (queue.get("waited_ms"), min_wait_ms))
    if int(queue.get("waited_polls", -1)) < min_waited_polls:
        problems.append("queue.waited_polls=%r (expected at least %d)"
                        % (queue.get("waited_polls"), min_waited_polls))
    if window_block is not None and window_block.get("modal"):
        problems.append("window.modal=true: that answer was assembled while a dialog was still up: %r"
                        % (window_block,))
    return problems


def answer_problems(body, want_context, min_duration_ms):
    """一条答案「完整且属于它自己」：字节完整、一条 JSON，而且里面那几格属于**它那条请求**。"""
    problems = []
    if not body or not body.endswith(b"\x00"):
        problems.append("the answer does not end with NUL (it is not the whole answer): tail %r"
                        % (body[-8:] if body else b""))
        return problems
    try:
        response = json.loads(body.rstrip(b"\x00").decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        problems.append("the answer is not one whole JSON object (half an answer): %s" % exc)
        return problems
    for field, want in (("protocol", PROTOCOL), ("op", "run_script"), ("context", want_context),
                        ("exit_code", 0), ("refused", False)):
        if response.get(field) != want:
            problems.append("the answer's %s is %r (expected %r): this answer does not belong to that "
                            "request" % (field, response.get(field), want))
    if int(response.get("duration_ms", -1)) < min_duration_ms:
        problems.append("the answer's duration_ms is %r (expected at least %d)"
                        % (response.get("duration_ms"), min_duration_ms))
    problems += set_problems(QUEUE_FIELDS, sorted((response.get("queue") or {}).keys()),
                             "a field of the wire counters (queue)")
    return problems


# ============================ 窗口跟着控制端口走（票 07） ============================


def handover_problems(before, after, named):
    """这些请求把会话此刻的样子交给控件了没有？

    named = 这一段里有**几条**请求点名要了外观（脚本里点名那条算子就是"谁在问"）。点了名 ⇒ 那一处
    收尾恰好跑一次；没点名 ⇒ 一次都不许跑 —— **哪怕这条请求真的跑了东西**（这一格就是"端口那条
    路默认什么都不算"的另一半：跑过东西而没人点名的那几条也不推）。空 = 一致。纯函数：正控与
    反证各喂一次。
    """
    moved = int(after[WIDGET_OP]["handovers"]) - int(before[WIDGET_OP]["handovers"])
    if moved == named:
        return []
    return ["a request string with %d naming request(s) moved the handover count by %d (expected %d):"
            " the window %s"
            % (named, moved, named,
               "did not follow the session although someone asked for the appearance" if named
               else "was handed the session although nobody named the appearance")]


def widget_readings_problems(before, after, state):
    """「窗口显示的是不是会话此刻那份」判的那几格（空 = 一致）。

    对账的是**另一份实现**：会话自己报的 state（帧号 / 活范围）。视口身份那一半的对账是
    「一次 undo 之后必须逐字节回到改之前」—— 驱动它的是撤销栈，不是那次装配。
    """
    problems = []
    widgets = after.get(WIDGET_OP)
    if not isinstance(widgets, dict):
        return ["the answer to a %s request carries no %r block at all: %r"
                % (WIDGET_OP, WIDGET_OP, sorted(after.keys()))]
    for field in WIDGET_FIELDS:
        if field not in widgets:
            problems.append("that block is missing %r: %r" % (field, sorted(widgets.keys())))
    if problems:
        return problems
    viewport = widgets["viewport"]
    timeline = widgets["timeline"]
    if not isinstance(viewport, dict) or not isinstance(timeline, dict):
        return ["that block does not carry the two widgets' own readings: %r" % (widgets,)]
    for field in WIDGET_VIEWPORT_FIELDS:
        if field not in viewport:
            problems.append("the viewport reading is missing %r: %r" % (field, sorted(viewport.keys())))
    for field in WIDGET_TIMELINE_FIELDS:
        if field not in timeline:
            problems.append("the timeline reading is missing %r: %r" % (field, sorted(timeline.keys())))
    if problems:
        return problems
    held_before = ((before or {}).get(WIDGET_OP) or {}).get("viewport") or {}
    if not BATCH_IDENTITY.match(str(viewport["identity"])):
        problems.append("the viewport reports identity=%r: the widget holds no scene of its own"
                        % (viewport["identity"],))
    elif not HEX64.match(str(viewport.get("batch_sha256") or "")):
        problems.append("the viewport reports batch_sha256=%r: that on-demand reading carries no content"
                        " digest for the batch the widget holds" % (viewport.get("batch_sha256"),))
    #   "还在手上那份是编辑前的字节"是**内容**问题 ⇒ 比内容摘要，不比身份
    #   （身份里有编辑版本号：它本来就该在编辑前后不一样）。
    elif viewport.get("batch_sha256") == held_before.get("batch_sha256"):
        problems.append("the viewport still holds the bytes it held before the edit (batch_sha256 %s): "
                        "the window did not follow the session" % viewport.get("batch_sha256"))
    if not HEX64.match(str(viewport["camera_matrix_sha256"])):
        problems.append("the viewport reports camera_matrix_sha256=%r: the scene it holds was not built for "
                        "its own pixels" % (viewport["camera_matrix_sha256"],))
    if int(viewport["instances"]) < 1:
        problems.append("the scene the viewport holds has no instance in it: %r" % (viewport,))
    if int(viewport["frame"]) != int(state["frame"]):
        problems.append("the viewport's own scene is frame %s while the session stands at %s"
                        % (viewport["frame"], state["frame"]))
    if not timeline["has_session"]:
        problems.append("the timeline panel is not attached to this session at all: %r" % (timeline,))
    else:
        for field in ("frame", "start_frame", "end_frame"):
            if int(timeline[field]) != int(state[field]):
                problems.append("the timeline panel's %s=%s is not the session's own %s: the panel is showing "
                                "something else" % (field, timeline[field], state[field]))
        if int(timeline["slider_value"]) != int(timeline["frame"]):
            problems.append("the timeline slider is at %s while the panel's frame is %s"
                            % (timeline["slider_value"], timeline["frame"]))
    return problems


def carried_readings_problems(response):
    """普通答案里**不许**有那一块（它是按需的读数，不是信封的一格）。非空 = 它有。"""
    if WIDGET_OP in response:
        return ["this answer carries the %r block although it is not a %s request: those are readings, so "
                "putting them into every answer would make every answer read the widgets"
                % (WIDGET_OP, WIDGET_OP)]
    return []


class TheWindowFollowsThePortTest(unittest.TestCase):
    """一条经端口改**编辑数据**的请求回来之后，窗口显示的就是会话此刻的样子。

    这台窗口上按顺序跑（每一步 = 请求之前一份读数 + 那串请求 + 之后一份读数，三份都由这个窗口
    自己答）：装载（模型 + 动作）、set_frame、status、一条**拼错字段**的 widgets、kill、
    一条 invoke 的 motion_set_key（真的改了编辑数据）、status、undo —— 每一步里有几条请求点名
    要了外观（脚本里点名那条算子就是"谁在问"）就是这一步推控件的次数。于是同一条判据同时盖住：

    * **点了名的那几条**各推一次控件（"窗口跟着控制端口走"在点名这条读数上照旧成立）；
    * 点名的另一半：跑过东西而**没人点名**的那几条（纯读数的 status、被拒的拼错字段、控制类的
      kill、以及那条算子 invoke）一次都不许推 —— "端口那条路默认什么都不算"；
    * 经端口改过编辑数据之后，那条按需的只读 op 报的视口身份与时间轴读数**已经是编辑后的**；
    * 随后一条**只读**请求报出同一个读数（不是变了一下又变回去）；
    * 一次 undo 把会话带回原样 ⇒ 视口那份场景**逐字节**回到原样（另有一份实现驱动它：撤销栈）。

    判的是活控件读数：视口**自己**那份场景（帧号 / 身份 / 实例数 / 相机矩阵）与时间轴面板
    **自己**那一份（帧号 / 活范围 / 滑块），对账的是会话自己报的 state 与撤销栈的字节。
    """

    #: 改编辑数据的那一个算子（它的声明由下面第一条判据从注册表报告里核）。
    EDIT_OPERATOR = "motion_set_key"
    #: 编辑落在第 0 根骨（全ての親）：它不是物理驱动的那一根，所以这一改真的会动那一帧的字节。
    EDIT_BONE = "\u5168\u3066\u306e\u89aa"
    EDIT_FRAME = 7

    #: 点名要外观的那条算子：它答的东西就是"要上传的那批字节"，所以跑了它的那一步里，
    #: 那条收尾要把会话此刻的样子交给控件（这就是"窗口跟着控制端口走"今天唯一的入口）。
    NAMING_COMMAND = "appearance"

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="window-follows")
        cls.declarations = operator_declarations()
        cls.steps = {}
        #   空窗口那一份也是一条读数：没有会话 ⇒ 视口手里一个场景都没有、时间轴没挂上。
        cls.empty = cls.port.ask_json({"op": WIDGET_OP})
        naming = "mmdm.invoke_operator('%s')['data']" % cls.NAMING_COMMAND
        cls.step("load", {"op": "run_script",
                          "script": OPEN_THE_FIXTURE + "\n" + naming}, named=1)
        cls.step("set_frame", {"op": "run_script",
                               "script": "import mmdm\nmmdm.invoke_operator('set_frame', frame=%d)['data']\n%s"
                                         % (cls.EDIT_FRAME, naming)},
                 named=1)
        cls.step("status", {"op": "status"}, named=0)
        #   线那一层自己判定的拒绝：表里没有那个字段（拼错的名字不许被静默忽略）。
        cls.step("misspelled-field", {"op": WIDGET_OP, "widgts": 1}, named=0)
        cls.step("kill", {"op": "kill"}, named=0)
        #   改编辑数据的那一条（算子那条路）**自己点不了名**：所以它一次都不推；紧接着的那条
        #   点名请求才是把"编辑后的样子"交给控件的那一步（同一步里的第二条请求）。
        cls.step("edit", [cls.edit_request(),
                          {"op": "run_script", "script": "import mmdm\n" + naming}], named=1)
        cls.step("status-again", {"op": "status"}, named=0)
        cls.step("undo", {"op": "run_script",
                          "script": "import mmdm\nmmdm.invoke_operator('undo')['data']\n%s" % naming}, named=1)

    @classmethod
    def step(cls, name, requests, named):
        """一串请求：它们之前那份读数、它们自己、它们之后那份读数（三份都是同一个窗口答的）。

        named = 这串请求里有几条点名要了外观（端口那条收尾只对点了名的那些推控件）。
        """
        if isinstance(requests, dict):
            requests = [requests]
        before = cls.port.ask_json({"op": WIDGET_OP})
        responses = [cls.port.ask_json(request) for request in requests]
        after = cls.port.ask_json({"op": WIDGET_OP})
        cls.steps[name] = {"name": name, "requests": requests, "responses": responses,
                           "request": requests[-1], "response": responses[-1],
                           "before": before, "after": after, "named": named}
        return cls.steps[name]

    @classmethod
    def edit_request(cls):
        return {"op": "run_operator", "operator": cls.EDIT_OPERATOR, "context": "invoke",
                "params": {"bone": cls.EDIT_BONE, "frame": str(cls.EDIT_FRAME), "translation": "1,2,3"}}

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def step_of(self, name):
        found = self.steps.get(name)
        self.assertIsNotNone(found, "%s never ran (this criterion has no readings to judge): %r"
                             % (name, sorted(self.steps)))
        return found

    def readings_of(self, response):
        """那一块里被判的那几格（身份 / 帧号 / 范围 / 滑块）—— 两份读数比的就是它们。"""
        widgets = response[WIDGET_OP]
        timeline = widgets["timeline"]
        return (widgets["viewport"]["identity"], widgets["viewport"]["frame"],
                widgets["viewport"]["instances"],
                timeline["has_session"], timeline["frame"], timeline["start_frame"],
                timeline["end_frame"], timeline["slider_value"])

    # ---- 那几条请求本身 ----
    def test_the_edit_operator_is_declared_as_writing_edit_data(self):
        writing = self.declarations[self.EDIT_OPERATOR]
        self.assertTrue(writing["writes_edit_data"],
                        "%s is not declared as writing edit data => this criterion never edits anything: %s"
                        % (self.EDIT_OPERATOR, fold(json.dumps(writing, ensure_ascii=False))))
        self.assertIn("session", writing["context_requirements"],
                      "%s does not declare that it needs the session => the invoke context is the wrong one"
                      % self.EDIT_OPERATOR)

    def test_the_requests_that_were_supposed_to_run_really_ran(self):
        for name in ("load", "set_frame", "edit", "undo"):
            with self.subTest(case=name):
                response = self.step_of(name)["response"]
                self.assertEqual(response["exit_code"], 0,
                                 "%s did not run: %s" % (name, fold(response.get("refusal") or response["text"])))
                self.assertFalse(response["refused"], "%s was refused: %s" % (name, fold(response["refusal"])))

    def test_the_refusal_and_the_kill_did_what_this_criterion_needs(self):
        refused = self.step_of("misspelled-field")["response"]
        self.assertTrue(refused["refused"],
                        "a misspelled field was accepted (nothing was refused): %s" % fold(refused["text"]))
        self.assertIn("widgts", refused["refusal"],
                      "the refusal does not name the field it did not recognize: %s" % refused["refusal"])
        killed = self.step_of("kill")["response"]
        self.assertNotIn("state", killed,
                         "a control-class answer carries session readings: %r" % sorted(killed.keys()))

    def test_the_session_really_stands_on_the_edited_frame(self):
        after = self.step_of("edit")["after"]
        self.assertEqual(int(after["state"]["frame"]), self.EDIT_FRAME,
                         "the session is not on the frame this criterion edited: %s"
                         % fold(json.dumps(after["state"], ensure_ascii=False)))
        self.assertEqual(int(after[WIDGET_OP]["timeline"]["frame"]), self.EDIT_FRAME,
                         "the timeline panel is not on the frame the session stands on")

    # ---- 判据 ----
    def test_the_window_shows_the_session_as_it_is_now(self):
        step = self.step_of("edit")
        problems = widget_readings_problems(step["before"], step["after"], step["after"]["state"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_read_only_request_does_not_move_them_back(self):
        edited = self.step_of("edit")["after"]
        plain = self.step_of("status-again")["after"]
        self.assertEqual(self.readings_of(plain), self.readings_of(edited),
                         "a read-only request changed the widget readings (it moved once and moved back):\n"
                         "  after the edit  %r\n  after status    %r"
                         % (self.readings_of(edited), self.readings_of(plain)))
        problems = widget_readings_problems(self.step_of("edit")["before"], plain, plain["state"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_one_undo_puts_the_widget_back_byte_for_byte(self):
        undo = self.step_of("undo")
        self.assertEqual(undo["response"]["exit_code"], 0,
                         "the undo did not run: %s" % fold(undo["response"].get("refusal")
                                                           or undo["response"]["text"]))
        #   这一条问的是"逐位回到编辑前那一份"⇒ 读**内容摘要**
        #   【那一格是这条按需只读 op 自己点名要的】，不读身份：身份里有编辑版本号，
        #   一次 undo 之后它本来就不等于编辑前那一份。
        before = self.step_of("edit")["before"][WIDGET_OP]["viewport"]["batch_sha256"]
        after = undo["after"][WIDGET_OP]["viewport"]["batch_sha256"]
        self.assertEqual(after, before,
                         "one undo did not bring the batch of bytes the viewport holds back to the one it held "
                         "before the edit (%s vs %s): the widget is not showing the session's own bytes"
                         % (after, before))

    def test_the_timeline_panel_reports_the_sessions_own_numbers(self):
        #   两份实现说同一件事：时间轴面板自己那一份 vs 会话自己报的 state（逐格，不比措辞）。
        after = self.step_of("edit")["after"]
        state = after["state"]
        timeline = after[WIDGET_OP]["timeline"]
        self.assertTrue(timeline["has_session"],
                        "the timeline panel is not attached to this session: %r" % (timeline,))
        for field in ("frame", "start_frame", "end_frame"):
            with self.subTest(field=field):
                self.assertEqual(int(timeline[field]), int(state[field]),
                                 "the timeline panel's %s and the session's own %s disagree" % (field, field))
        self.assertEqual(int(timeline["slider_value"]), int(timeline["frame"]),
                         "the slider and the panel's frame disagree: %r" % (timeline,))

    def test_only_a_request_that_named_the_appearance_moved_the_widgets(self):
        for name in sorted(self.steps):
            step = self.step_of(name)
            with self.subTest(case=name):
                problems = handover_problems(step["before"], step["after"], step["named"])
                self.assertEqual(problems, [], "%s: %s" % (name, problems))

    def test_the_handover_count_is_the_number_of_requests_that_named_the_appearance(self):
        #   整场对账：那条 op 自己也是只读的，所以它一次都不许加（中间那几条读数都在这里被数了）。
        named = sum(int(step["named"]) for step in self.steps.values())
        base = int(self.empty[WIDGET_OP]["handovers"])
        end = int(self.step_of("undo")["after"][WIDGET_OP]["handovers"])
        self.assertEqual(end, base + named,
                         "the widgets were handed over %d time(s) while %d request(s) named the"
                         " appearance" % (end - base, named))

    def test_the_widgets_answer_is_an_ordinary_answer_plus_that_one_block(self):
        expected = sorted(set(RESPONSE_FIELDS) | {WIDGET_OP})
        response = self.step_of("status")["after"]
        problems = set_problems(expected, sorted(response.keys()), "a field of a widgets answer")
        self.assertEqual(problems, [], "%s" % problems)

    def test_the_block_carries_exactly_the_declared_sub_fields(self):
        widgets = self.step_of("status")["after"][WIDGET_OP]
        cases = ((WIDGET_FIELDS, sorted(widgets.keys()), "a field of the widgets block"),
                 (WIDGET_VIEWPORT_FIELDS, sorted(widgets["viewport"].keys()),
                  "a field of the viewport reading"),
                 (WIDGET_TIMELINE_FIELDS, sorted(widgets["timeline"].keys()),
                  "a field of the timeline reading"))
        for wanted, got, what in cases:
            with self.subTest(what=what):
                problems = set_problems(wanted, got, what)
                self.assertEqual(problems, [], "%s" % problems)

    def test_the_ordinary_answers_carry_no_widget_readings(self):
        #   那一块是**按需**的：只有问它的那条请求的答案里有它。
        for name in sorted(self.steps):
            step = self.step_of(name)
            with self.subTest(case=name, op=step["request"].get("op")):
                problems = carried_readings_problems(step["response"])
                self.assertEqual(problems, [], "%s: %s" % (name, problems))

    # ---- 反证 ----
    def test_a_widget_that_still_holds_the_bytes_from_before_the_edit_is_red(self):
        step = self.step_of("edit")
        problems = widget_readings_problems(step["before"], step["before"], step["before"]["state"])
        self.assertTrue(problems, "feeding the reading from **before** the edit back in is still green => that "
                                  "criterion spins on nothing")
        self.assertIn("before the edit", " ".join(problems))

    def test_a_timeline_reading_that_is_not_the_sessions_is_red(self):
        step = self.step_of("edit")
        stale = json.loads(json.dumps(step["after"]))
        stale[WIDGET_OP]["timeline"]["end_frame"] = int(step["after"]["state"]["end_frame"]) + 1
        problems = widget_readings_problems(step["before"], stale, stale["state"])
        self.assertTrue(problems, "a timeline reading that is not the session's own is still green")
        self.assertIn("end_frame", " ".join(problems))

    def test_a_named_request_that_did_not_move_the_widgets_is_red(self):
        #   这就是「把窗口那一处收尾摘掉」那一种坏法：有人点名了，控件一格没动。
        step = self.step_of("edit")
        problems = handover_problems(step["before"], step["before"], 2)
        self.assertTrue(problems, "a request string that named the appearance twice and did not hand the"
                                  " session over at all is still green")
        self.assertIn("did not follow", " ".join(problems))

    def test_a_status_request_that_moved_the_widgets_is_red(self):
        step = self.step_of("status")
        faked = json.loads(json.dumps(step["after"]))
        faked[WIDGET_OP]["handovers"] = int(step["before"][WIDGET_OP]["handovers"]) + 1
        problems = handover_problems(step["before"], faked, 0)
        self.assertTrue(problems, "a status request that handed the session over is still green")
        self.assertIn("nobody named the appearance", " ".join(problems))

    def test_an_ordinary_answer_that_carries_the_readings_is_red(self):
        carried = dict(self.step_of("status")["response"])
        carried[WIDGET_OP] = self.step_of("status")["after"][WIDGET_OP]
        problems = carried_readings_problems(carried)
        self.assertTrue(problems, "carrying the readings in every answer is still green => on-demand means "
                                  "nothing")
        self.assertIn(WIDGET_OP, " ".join(problems))


# ============================ 闲时不吃主线程 ============================


class TheIdleWindowStillAdvancesTest(unittest.TestCase):
    # 无头下这一条落在「请求之间窗口的状态读数仍可推进」上：窗口线程取件流水的计数必须继续走
    # （它跑在窗口线程上，所以它停了就是那个线程被端口吃掉了）。

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="idle")
        #   那几格是**窗口线程**的活读数，所以两条样本都是**点名问窗口读数**的那条请求（它们由
        #   窗口线程答，而普通答案里已经没有那一块了）。
        cls.first = cls.port.ask_json({"op": WINDOW_OP})
        #   票 06：这里原来睡 0.6 s"让窗口那一拍走几格"。现在等的是**这一条判据自己要判的那个事件**
        #   —— 产品自报的窗口 tick 计数真的动了（判据既不取时间、也不睡；等不到由 runner 那道停滞
        #   检测收走，整块记未判定）。
        cls.second = wait_for_a_reading(
            lambda: cls.port.ask_json({"op": WINDOW_OP}),
            lambda reading: (int(reading["window"]["event_polls"])
                             > int(cls.first["window"]["event_polls"])))

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def poll_delta(self, first, second):
        return int(second["window"]["event_polls"]) - int(first["window"]["event_polls"])

    def test_the_poll_counter_keeps_moving_while_nothing_is_asked_for(self):
        delta = self.poll_delta(self.first, self.second)
        self.assertGreater(delta, 0,
                           "the centre poll did not run once between the two requests (the main thread was eaten by the "
                           "port): %s" % delta)

    def test_the_window_readings_are_there_and_real(self):
        for field in ("width", "height", "event_polls", "served", "dropped", "modal"):
            with self.subTest(field=field):
                self.assertIn(field, self.second["window"],
                              "the response has no %s cell of the window: %r" % (field, sorted(self.second["window"])))
        self.assertGreater(self.second["window"]["width"], 0, "the window width is 0 (was it never laid out?)")

    def test_a_counter_that_only_moves_when_a_request_arrives_is_red(self):
        #   反证：把第二份读数的计数改成与第一份相同（= 只有在服务请求时才动）⇒ 那条必须红。
        frozen = dict(self.second)
        frozen["window"] = dict(self.second["window"])
        frozen["window"]["event_polls"] = self.first["window"]["event_polls"]
        self.assertTrue([p for p in [self.poll_delta(self.first, frozen)] if p <= 0],
                        "after freezing the counter the still-advancing criterion is still green => it spins on nothing")


# ============================ 忙 = 排队（既有判据的重锚） ============================


class TheBusyWindowQueuesTheRequestTest(unittest.TestCase):
    # 模态对话框挡着的时候发请求：**排队**，等对话框关掉之后按到达顺序跑（不再是具名拒绝且不排队）。
    #
    # 这是一次**既有判据的重锚**：旧的做法是"具名拒绝且不排队"，理由是"堆着的请求会在对话框关掉之后
    # 一起跑出来"；代价是调用方在对话框期间**完全没有出路** —— 它连自己在等都不知道。现在排队，而
    # 「排着」这件事**看得见**：响应里 queue 那一格是**端口线程自己的**计数（modal_when_read /
    # waited_ms / waited_polls），不是一句自报的散文。新的失败模式因此是"排队等很久"。
    #
    # 模态这个局面由 $MMDM_CONTROL_PORT_MODAL=<毫秒> 无头驱动：产品真开一个模态对话框，它自己在那个
    # 毫秒数之后关掉（无头下没有用户去按它）。「有没有模态」读的是**活控件树**，不是那个变量。

    MODAL_MS = 1500

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="busy", env={MODAL_INJECTION: str(cls.MODAL_MS)})
        #   两条请求都在对话框还挡着的时候发出去（各自一条连接，同时发）。
        answers = {}

        def ask_into(key, request):
            answers[key] = cls.port.ask_json(request)

        #   第三条也在对话框还挡着的时候发：它**点名问窗口读数**，于是"这一封答案组装的时候还有没有
        #   对话框"这件事有一个读数（那一块现在只在那条请求的答案里）。
        threads = [threading.Thread(target=ask_into, args=("ran", {"op": "run_script", "script": "1 + 1"})),
                   threading.Thread(target=ask_into,
                                    args=("refused", {"op": "run_operator",
                                                      "operator": UNKNOWN_OPERATOR})),
                   threading.Thread(target=ask_into, args=("window", {"op": WINDOW_OP}))]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        cls.ran = answers["ran"]
        cls.refused = answers["refused"]
        cls.window = answers["window"]
        #   对话框关掉之后的那一条：它不必再等模态（照样按到达顺序排一条）。
        cls.after = cls.port.ask_json({"op": WINDOW_OP})
        cls.cli = run_cli(UNKNOWN_OPERATOR)

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_a_request_that_arrives_while_a_modal_is_up_is_queued_not_refused(self):
        problems = queueing_problems(self.ran, want_modal=True, min_wait_ms=500, min_waited_polls=5,
                                     window_block=self.window.get("window"))
        self.assertEqual(problems, [], "%s" % problems)
        self.assertFalse(self.ran["refused"], "the request was refused instead of queued: %s"
                         % self.ran["refusal"])
        self.assertEqual(self.ran["exit_code"], 0,
                         "the queued request did not run after the dialog closed: %s" % self.ran["refusal"])

    def test_it_ran_after_the_dialog_closed(self):
        #   票 06：这一处原来还有一条"判据自己掐的墙上时间 >= 那个毫秒数"的地板。它判的是"这条请求
        #   真的等过那个对话框"，而**产品自报**的那两格已经把同一件事说清了（queue.waited_ms 与
        #   queue.waited_polls 的地板，见上面那条 queueing_problems）—— 判据掐表的那一半删掉。
        #   这条读数也排过队（它也在对话框还挡着的时候发出去），所以它组装的那一刻对话框已经关掉了
        #   —— 那一块现在是按需的，读数取自**它自己那一条**请求的答案。
        self.assertIsInstance(self.window.get("window"), dict,
                              "the window request got no window block back: %s" % fold(self.window.get("text") or ""))
        self.assertFalse(self.window["window"]["modal"],
                         "that answer was assembled while a dialog was still up: %r" % self.window["window"])

    def test_the_old_busy_refusal_sentence_is_gone(self):
        #   反锚：旧语义那两句（点名「窗口正忙」/「什么都没排队」）不该再出现在任何一条答复里。
        for name, response in (("the queued one", self.ran), ("the one after it", self.after)):
            blob = (response.get("refusal") or "") + (response.get("text") or "")
            for needle in ("the window is busy", "nothing was queued"):
                with self.subTest(answer=name, needle=needle):
                    self.assertNotIn(needle, blob,
                                     "%s still carries the old busy refusal: %r" % (name, blob))

    def test_the_request_after_the_dialog_runs_without_waiting_for_it(self):
        problems = queueing_problems(self.after, want_modal=False, min_wait_ms=0,
                                     window_block=self.after.get("window"))
        self.assertEqual(problems, [], "%s" % problems)

    def test_a_named_refusal_while_a_modal_is_up_is_red(self):
        #   反证：把「忙」那一档换回旧语义（具名拒绝且不排队）⇒ 上面那几条必须红。
        old = dict(self.ran)
        old["refused"] = True
        old["exit_code"] = 2
        old["refusal"] = ("control_port: refusing: the window is busy (a modal dialog is up), so this request "
                          "was not run and nothing was queued; nothing was done")
        problems = queueing_problems(old, want_modal=True, min_wait_ms=500, min_waited_polls=5)
        self.assertTrue(problems, "with the old refusal the queueing criterion is still green => it spins on nothing")
        self.assertIn("refused", " ".join(problems))

    def test_the_refusal_is_still_the_line_the_command_line_prints(self):
        #   既有性质：同一件拒绝在命令行与端口是**同一句**（同一份实现），排队这件事不改写它。
        self.assertEqual(self.cli.returncode, 2, "the command line took that name: %s%s"
                         % (self.cli.stdout, self.cli.stderr))
        lines = [line for line in (self.cli.stderr or "").splitlines() if line.strip()]
        self.assertTrue(lines, "the command line printed nothing on stderr for a refused operator call")
        self.assertEqual(self.refused["log"][0], lines[0],
                         "the refusal line of the control port and the one the command line prints are no longer "
                         "byte for byte the same: %r vs %r" % (self.refused["log"][0], lines[0]))
        self.assertEqual(self.refused["exit_code"], self.cli.returncode,
                         "one refusal, two exit codes: port=%r command line=%r"
                         % (self.refused["exit_code"], self.cli.returncode))
        self.assertIn(UNKNOWN_OPERATOR, self.refused["refusal"],
                      "the refusal does not name that operator: %s" % self.refused["refusal"])

    def test_a_refusal_without_a_reason_is_red(self):
        #   反证：把拒绝那一句抹掉 ⇒ 点名那条必须红。
        silent = dict(self.refused)
        silent["refusal"] = "control_port: refusing; nothing was done"
        self.assertNotIn(UNKNOWN_OPERATOR, silent["refusal"],
                         "control group: the sample names it to begin with => that criterion has no "
                         "discriminating power")


# ============================ 窗口线程被占住时端口不能跟着静止 ============================


def ask_in_a_thread(port, store, request, raw=False):
    """在**一条线程**上发一条请求（答案收进 store["answer"]）-> 那条线程。

    判据要在这一条**还在飞**的时候从另一条连接发第二条，所以每一条长活都得自己一条线程；而"它答了"
    就是"那条飞行跑完了"这个可判事件（park_the_flight 读的就是"那份 store 里还没有答案"）。
    """
    def body():
        if raw:
            store["answer"] = port.ask_raw(json.dumps(request).encode("utf-8"))
        else:
            store["answer"] = port.ask_json(request)

    thread = threading.Thread(target=body, daemon=True)
    thread.start()
    return thread


def export_request(product):
    """那条占住窗口线程的长活：一次导出（它自己就是"会泵嵌套事件循环"的那一类长活）。"""
    return {"op": "run_script",
            "script": "import mmdm\nmmdm.invoke_operator('export_baked_vmd', path=%r)['data']" % product}


class TheBusyWindowDoesNotFreezeThePortTest(unittest.TestCase):
    """窗口线程被**一条长请求**占住的时候（一次被按住的导出），端口本身不能跟着静止：新连接照样被
    接受、请求照样被读完、在队伍里看得见，而且它跑完之后那条答复带着**它自己那一次**的活读数。

    前提**按构造**开出来（load 族票 08）：那一次导出停在产品自己那条具名的缝上（$MMDM_EXPORT_HOLD，
    契约见 tests/test_139）—— 判据看见 <dir>/held 在盘上、端口自己那一格（control.running）点着它、
    而那条请求**还没有答案**，才发第二条连接。以前这一条赌的是"第二条落在那 2 秒里"（一条睡 2 s 的
    脚本 + 0.35 s 的睡）：忙的时候第二条根本来不及落地，而判词说的是"端口跟着静止了"。

    两个局面判在同一个窗口里（它们是**同一个局面**的两个来源，而一次窗口调用只买这个局面一次）：
      ① 排队要有牙：证据是**端口线程自己的计数**（queue 那一格的 accepted / received / queued /
         depth / waited_polls / polls），不是自报的散文；
      ② 重入洞按构造消失：那次导出跑着的时候另一条连接在场（它排在队伍里），两条答复各自完整、各属
         各的请求 —— 窗口线程手里没有连接对象，所以"重入那一帧把一个响应写到一条已经失效的连接上"
         没有可以发生的地方。
    """

    #: 那条请求在队伍里等的时候，端口线程自己要真的转过不止一格（地板）。它由**按构造等出来的那个
    #: 局面**保证：判据一直在问，直到产品自报的 queue.polls 比看见飞行时多了至少这么多格 —— 忙的时候
    #: 只是等得久一点，判词不会因此变。
    MIN_WIRE_TICKS_WHILE_QUEUED = 10
    #: 「那条长活真的跑了一会儿」的地板（毫秒）：等的是产品自报的 control.running.running_ms。
    RUNNING_FLOOR_MS = 1000

    @classmethod
    def setUpClass(cls):
        cls.hold = a_hold_dir(TMP, "busy-port-hold")
        cls.port = Port(label="busy-port", env={EXPORT_HOLD_INJECTION: cls.hold})
        #   基线：一条窗口线程答的读数请求（它同时带着端口线程那一格计数与窗口自己的 tick 计数）。
        cls.idle = cls.port.ask_json({"op": WIDGET_OP})
        #   另一次基线：窗口读数那一块（按需 —— 它读的是窗口线程自己的 tick 计数，见下面那一条）。
        cls.idle_window = cls.port.ask_json({"op": WINDOW_OP})
        #   那一次导出要有动作可烘：先把夹具装上（它是一条普通请求，跑完就完了）。
        cls.load = cls.port.ask_json({"op": "run_script", "script": OPEN_THE_FIXTURE})

        # ---- ① 一次被按住的导出占住窗口线程，第二条连接在这期间进来 ----
        cls.product = os.path.join(cls.port.data, "busy-baked.vmd")
        cls.reentrancy_product = os.path.join(cls.port.data, "busy-baked-again.vmd")
        long_one = {}
        cls.export_thread = ask_in_a_thread(cls.port, long_one, export_request(cls.product))
        #   前提之一：那一刻那条长活在飞（缝报出自己、而那条请求还没有答案）。
        cls.parked = park_the_flight(the_ports_own_status(cls.port), cls.hold, long_one,
                                     want_op="run_script")
        #   第二条连接：它只能排在那条被按住的飞行后面（判据自己那些 status 是控制类，不排队）。
        second = {}
        cls.second_thread = ask_in_a_thread(cls.port, second,
                                            {"op": "run_script", "script": OPEN_THE_MODEL})
        #   前提之二：第二条请求**真的落在飞行期间** —— 等的是**端口自己报**的那几格（control.running
        #   还点着那条飞行、queue.depth 到了 1、而端口线程自己的 tick 计数又走了至少
        #   MIN_WIRE_TICKS_WHILE_QUEUED 格、那条飞行自己已经跑了至少 RUNNING_FLOOR_MS），
        #   不是"睡 0.35 s 它大概就到队里了"。
        cls.waiting = wait_for_a_reading(
            the_ports_own_status(cls.port),
            lambda reading: (int(reading["queue"]["depth"]) >= 1
                             and queue_facts(reading)[2] >= cls.parked["polls"] + cls.MIN_WIRE_TICKS_WHILE_QUEUED
                             and queue_facts(reading)[3] >= cls.RUNNING_FLOOR_MS))
        #   判据说走：把那条缝那道门打开（<dir>/go）—— 那条飞行跑完，第二条才轮到它。
        open_the_hold(cls.hold)
        cls.export_thread.join()
        cls.second_thread.join()
        cls.long = long_one["answer"]
        cls.queued = second["answer"]

        # ---- ② 同一个局面，判另一条性质（两条答复各自完整、各属各的请求） ----
        rearm_the_hold(cls.hold)      # 下一次导出又会被按住（那条缝一次只按一次）
        outer = {}
        cls.outer_thread = ask_in_a_thread(cls.port, outer, export_request(cls.reentrancy_product),
                                           raw=True)
        cls.parked_again = park_the_flight(the_ports_own_status(cls.port), cls.hold, outer,
                                           want_op="run_script")
        other = {}
        cls.other_thread = ask_in_a_thread(cls.port, other,
                                           {"op": "run_script", "script": "1 + 1", "context": "invoke"},
                                           raw=True)
        cls.waiting_again = wait_for_a_reading(
            the_ports_own_status(cls.port),
            lambda reading: (int(reading["queue"]["depth"]) >= 1
                             and queue_facts(reading)[3] >= cls.RUNNING_FLOOR_MS))
        open_the_hold(cls.hold)
        cls.outer_thread.join()
        cls.other_thread.join()
        cls.outer_body = outer["answer"]
        cls.other_body = other["answer"]
        cls.outer = json.loads(cls.outer_body.rstrip(b"\x00").decode("utf-8"))

        # ---- ③ 反证臂（端到端，喂给**同一个**判定函数）：那份字据指到一个**没有任何东西会去写**的
        #   目录上 —— 而这一次导出**根本不需要被按住**（门在上面已经开着）⇒ 它跑完就答，判词点的只能
        #   是"前提没满足"，而产品那一半没有坏（下面那条判它跑完了）。 ----
        cls.nowhere = a_hold_dir(TMP, "busy-port-nowhere")
        third = {}
        cls.third_thread = ask_in_a_thread(cls.port, third,
                                           export_request(os.path.join(cls.port.data, "busy-baked-third.vmd")))
        cls.not_parked = park_the_flight(the_ports_own_status(cls.port), cls.nowhere, third,
                                        want_op="run_script")
        cls.third_thread.join()
        cls.third_answer = third["answer"]
        print("[T92] the export was parked twice: %s / %s (running=%r, held=%s, depth=%s, polls=%s); the "
              "premise verdicts: %r / %r"
              % (cls.parked["parked"], cls.parked_again["parked"], cls.parked["running_op"],
                 cls.parked["held"], cls.parked["queue_depth"], cls.parked["polls"],
                 parked_problems(cls.parked, "run_script"), parked_problems(cls.parked_again, "run_script")))

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    # ---- 前提 ----

    def test_the_flight_really_was_parked_and_the_second_one_really_landed_in_it(self):
        """前提（两半都要）：那一刻那条长活在飞，而且第二条请求真的落在它期间。

        红了要点名**前提没满足**（parked_problems 的第一句），不是"端口跟着静止了"。
        """
        for label, seen in (("the first export", self.parked), ("the second export", self.parked_again)):
            with self.subTest(flight=label):
                problems = parked_problems(seen, "run_script")
                self.assertEqual(problems, [], "\n".join(problems))
        self.assertGreaterEqual(int(self.waiting["queue"]["depth"]), 1,
                                "the second request never landed in the queue while the export was in "
                                "flight: %r" % (self.waiting["queue"],))
        self.assertEqual(queue_facts(self.waiting)[0], "run_script",
                         "the port no longer names the parked export as the one running: %r"
                         % (self.waiting.get("control"),))
        self.assertGreaterEqual(queue_facts(self.waiting)[2],
                                self.parked["polls"] + self.MIN_WIRE_TICKS_WHILE_QUEUED,
                                "the wire thread's own tick counter did not move while the flight was "
                                "parked and a request was waiting: %r then %r"
                                % (self.parked, self.waiting["queue"]))

    def test_the_same_judgement_names_the_premise_when_nothing_was_parked(self):
        """反证（端到端）：那份字据指到一个**没有任何东西会去写**的目录上 ⇒ 判词点的只能是**前提没
        满足**，而产品那一半**没有坏**（那一次导出跑完了）。"""
        problems = parked_problems(self.not_parked, "run_script")
        self.assertTrue(problems, "a run where the seam never reported itself is still green")
        self.assertTrue(all(PREMISE_NOT_MET in line for line in problems),
                        "that red does not name the premise: %s" % "\n".join(problems))
        self.assertTrue(self.not_parked["answered_while_parked"],
                        "this counter-proof is about a flight that answered before it could be held: %r"
                        % (self.not_parked,))
        self.assertEqual(int(self.third_answer["exit_code"]), 0,
                         "the export that was never parked did not run: the verdict above must be about "
                         "the premise, not about the product: %s"
                         % ((self.third_answer.get("refusal") or self.third_answer.get("text") or "")))

    def test_the_premise_judgement_has_teeth(self):
        # 反证（§1.1 第三问）：把那份读数里的"按住"那一位翻掉 ⇒ 同一个判定函数必须红并点名**前提**，
        # 否则它是一条空转的守卫（真按住与没按住它都绿）。
        self.assertEqual(parked_problems(self.parked, "run_script"), [])
        broken = dict(self.parked, held=False)
        problems = parked_problems(broken, "run_script")
        self.assertTrue(problems, "flipping 'the seam reported itself' leaves the judgement green: it "
                                  "judges nothing")
        self.assertTrue(all(PREMISE_NOT_MET in line for line in problems),
                        "that red does not name the premise: %s" % "\n".join(problems))

    # ---- ① 排队要有牙 ----

    def test_the_second_connection_was_accepted_and_read_while_the_window_was_busy(self):
        queue = self.long["queue"]
        self.assertGreaterEqual(queue["accepted"], 2,
                                "the wire thread did not accept the second connection while the window thread "
                                "was occupied: %r" % queue)
        self.assertGreaterEqual(queue["received"], 2,
                                "the second request was not read off the wire while the window thread was "
                                "occupied: %r" % queue)
        self.assertGreaterEqual(queue["queued"], 2,
                                "the second request never made it onto the queue: %r" % queue)
        self.assertGreaterEqual(queue["depth"], 1,
                                "the first answer says nothing was waiting while it ran: %r" % queue)
        #   一次一条：这一条答出去的时候**只**多跑了一条（就是它自己）；下一条要等它跑完才开跑。
        self.assertEqual(int(self.queued["queue"]["started"]) - int(queue["started"]), 1,
                         "this many requests started between the long one finishing and the next one finishing "
                         "(must be exactly 1: one at a time): %r then %r" % (queue, self.queued["queue"]))

    def test_the_queued_request_was_visibly_waiting(self):
        queue = self.queued["queue"]
        #   两格地板都读**产品自报**的计数，而且都由上面那条前提开出来（判据等到端口自己报的
        #   queue.polls 多走了 MIN_WIRE_TICKS_WHILE_QUEUED 格、那条飞行自己跑了 RUNNING_FLOOR_MS 才放手）。
        self.assertGreaterEqual(int(queue["waited_polls"]), self.MIN_WIRE_TICKS_WHILE_QUEUED,
                                "the second request does not report having waited for the wire thread "
                                "(waited_polls=%r, the floor is %d): it was not queued while the export "
                                "was in flight" % (queue.get("waited_polls"), self.MIN_WIRE_TICKS_WHILE_QUEUED))
        self.assertGreater(int(queue["waited_ms"]), 0,
                           "the second request does not report having waited at all: %r" % queue)
        self.assertGreaterEqual(int(queue["started"]), 2,
                                "the second request never started: %r" % queue)

    def test_the_wire_counters_kept_running_while_the_window_was_occupied(self):
        #   窗口线程被占住的这一段时间里端口线程必须一直在走：走没走看它**自己的** tick 计数与
        #   "这一条在队伍里等的时候它走了几格"，不看任何自报的散文。
        waited_polls = int(self.queued["queue"]["waited_polls"])
        self.assertGreaterEqual(waited_polls, self.MIN_WIRE_TICKS_WHILE_QUEUED,
                                "the wire thread ticked %d times while that request sat in the queue (the "
                                "counter must keep moving, the reading is %r)" % (waited_polls, self.queued["queue"]))
        delta = int(self.queued["queue"]["polls"]) - int(self.idle["queue"]["polls"])
        self.assertGreaterEqual(delta, self.MIN_WIRE_TICKS_WHILE_QUEUED,
                                "the wire thread's own tick counter moved %d times across this trip" % delta)

    def test_the_queued_answer_carries_the_readings_of_its_own_run(self):
        #   响应组装留在窗口线程：排队那一条的答复里，会话读数必须是**它自己跑完之后**的活读数。
        self.assertTrue(self.queued["state"]["has_model"],
                        "the queued run did not really open the model (was the answer assembled elsewhere?): %s"
                        % fold(self.queued["state"].get("model_path", "")))
        self.assertEqual(os.path.normpath(self.queued["state"]["model_path"]), os.path.normpath(MODEL),
                         "the model in the answer is not the one this request opened")
        #   窗口那几格现在是**按需**的：那条读数由同一台窗口在**这次请求之后**答出来（它在窗口线程上
        #   排队，所以它的两个数一个在这次请求之前、一个在它之后）。
        live = self.port.ask_json({"op": WINDOW_OP})
        self.assertGreater(int(live["window"]["event_polls"]), int(self.idle_window["window"]["event_polls"]),
                           "the window thread's own tick counter did not move across this trip")

    def test_the_long_answer_is_whole_and_belongs_to_its_own_request(self):
        self.assertEqual(self.long["op"], "run_script", "the long answer is not the answer to that request")
        self.assertFalse(self.long["refused"], "the long request was refused: %s" % self.long["refusal"])
        #   它自己报的时长至少跨了判据按住它的那一段（那一段的地板由上面那条前提开出来）。
        self.assertGreaterEqual(int(self.long["duration_ms"]), self.RUNNING_FLOOR_MS,
                                "the long request did not really take %d ms: %r"
                                % (self.RUNNING_FLOOR_MS, self.long["duration_ms"]))
        #   而且那次导出真的跑完了：它自己把那批字节装上了盘（按住只是停在进度边界上，一个字都不改）。
        self.assertTrue(os.path.isfile(self.product),
                        "the export that was parked and then released left no product: %s" % self.product)
        self.assertGreater(os.path.getsize(self.product), 0, "the exported product is empty: %s" % self.product)

    def test_a_counter_that_only_moves_when_the_window_is_free_is_red(self):
        #   反证：把端口线程那两个读数冻成 0（= 窗口忙的时候端口什么都没做）⇒ 上面那几条必须红。
        frozen = dict(self.queued)
        frozen["queue"] = dict(self.queued["queue"])
        frozen["queue"]["waited_ms"] = 0
        frozen["queue"]["waited_polls"] = 0
        problems = queueing_problems(frozen, want_modal=False, min_wait_ms=0,
                                     min_waited_polls=self.MIN_WIRE_TICKS_WHILE_QUEUED)
        self.assertTrue(problems, "after freezing the wire counters the queueing criterion is still green => "
                                  "it spins on nothing")

    # ---- ② 重入洞：两条答复各自完整、各属各的 ----

    def test_the_export_answer_is_whole_and_belongs_to_its_own_request(self):
        problems = answer_problems(self.outer_body, want_context="execute",
                                   min_duration_ms=self.RUNNING_FLOOR_MS)
        self.assertEqual(problems, [], "%s" % problems)

    def test_the_answer_of_the_other_connection_is_whole_and_belongs_to_it(self):
        problems = answer_problems(self.other_body, want_context="invoke", min_duration_ms=0)
        self.assertEqual(problems, [], "%s" % problems)

    def test_the_export_really_ran_inside_the_outer_request(self):
        self.assertTrue(os.path.isfile(self.reentrancy_product),
                        "the export left no product (did that request run at all?): %s"
                        % self.reentrancy_product)
        self.assertGreater(os.path.getsize(self.reentrancy_product), 0,
                           "the exported product is empty: %s" % self.reentrancy_product)

    def test_the_other_connection_was_read_while_the_export_was_pumping(self):
        queue = self.outer["queue"]
        self.assertGreaterEqual(queue["received"], 2,
                                "the other request was not read off the wire while the export was pumping the "
                                "event loop: %r" % queue)
        self.assertGreaterEqual(queue["depth"], 1,
                                "the export's own answer says nothing was waiting while it ran: %r" % queue)

    def test_a_half_answer_is_red(self):
        #   反证：一份写了一半的答复（"响应被写到一条已经失效的连接上"留下的正是这种东西）必须红。
        half = self.outer_body[: len(self.outer_body) // 2]
        problems = answer_problems(half, want_context="execute", min_duration_ms=self.RUNNING_FLOOR_MS)
        self.assertTrue(problems, "a half answer was accepted as a whole one => this criterion spins on nothing")

    def test_an_answer_that_belongs_to_the_other_request_is_red(self):
        #   反证：把两条答复对调（内容不是这一条请求的）必须红。
        swapped = answer_problems(self.other_body, want_context="execute",
                                  min_duration_ms=self.RUNNING_FLOOR_MS)
        self.assertTrue(swapped, "the answer of the other connection was accepted as this request's => it spins "
                                 "on nothing")
        self.assertTrue(answer_problems(self.outer_body, want_context="invoke", min_duration_ms=0),
                        "swapping the two answers was not caught")
