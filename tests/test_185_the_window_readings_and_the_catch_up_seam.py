#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程（一台离屏窗口的控制端口 + 两台真显示窗口的控制端口），所以它在
#   tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""窗口那四条读数有名字了（票 05），活控件那一份读数与"让画面跟上"那条缝（票 06）。

判六件事，六件都读产品自报的读数（机读出口 / 算子答案 / 控制端口的答案），不读 src/ 下的任何文本、
不取时间、也不看这台机器当时有多忙：

一、四条读数在出口里：Internal（不是承诺）、只要 invoke 那条路、要一个窗口、a_reading=true，
    参数面与票面一致（pixel_of 一个必填整数，其余三条一个参数都没有）。期望值写在这份文件里，
    不是被测实现自己报的。
二、"读数一行账都不写"：一台离屏窗口上，四条各调一次，会话账那一格不动，而且它们都不是被
    "一次调用一行账"那条判词拒的；viewport_ledger 在没有真窗口时具名拒绝，拒绝里说清为什么空账不是绿。
三、"控件那一侧 vs 状态那一侧"写成两条算子答案的相等：一台真显示窗口上做完一串动作，逐格比
    widgets 那一侧与 state 那一侧；红时点名是哪一格不等。反证：同一串动作在
    $MMDM_WINDOW_SYNC_HALF=off 的那一台上必须红，而且必须点名 outline.rows —— 这一格就是
    "把大纲行数报成会话骨数"那种自证式答案过不去的地方（控件行与状态分别读，改一处不许两边一起变）。
四、flush 的答案在真窗口上判得住：dirty / frames / identity / batch_sha256 / uploads 与那一批真上传
    一致（真上传账从 viewport_ledger 那条读数来，不从 flush 自己那几句话来）。反证：把 flush 的
    identity 换成这一拍之前那一批（"报成已跟上而画的是旧帧"）喂进同一个判定函数，红并点名 identity。
五、assemble 不再是一个名字：拿它当算子名调用得到"没有这条算子"那一档；同一批装配只剩 appearance。
六、控制端口那条只读请求收的字段 / 块名 / 限额一格不变（用既有那套 set_problems 与字段表判），
    mmdm.control 仍是 /7；多出来的格是加法（七族都在，原来那四格一个不少）。

四个窗口进程：一份机读出口、一台离屏窗口的控制端口、一台真显示窗口、以及无法与它同乘一程的那一台
（$MMDM_WINDOW_SYNC_HALF 是开机读一次的环境，所以"把那根线摘掉"要一个自己的进程）。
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

from test_13_gui_shell import gui_environment  # noqa: E402

import tmp_root  # noqa: E402
from control_port_support import (  # noqa: E402
    BATCH_IDENTITY, HEX64, MODEL, MOTION, PROTOCOL, RESPONSE_FIELDS, WIDGET_FIELDS, WINDOW_FIELDS, Port,
    fold, set_problems)

TMP = tmp_root.tmp_dir("t185-window-readings-and-the-catch-up-seam")

#: 这一票落地的那四条读数，与它们的参数面（期望值：票面那张表，不是被测实现自己报的）。
#: 每一行：(参数名, 类型, 必填, 闭集取值)；空元组 = 这条读数一个参数都没有。
PARAMETER_TABLES = {
    "pixel_of": (("bone", "integer", True, []),),
    "viewport_ledger": (),
    "widgets": (),
    "flush": (),
}

READINGS = tuple(sorted(PARAMETER_TABLES))

#: 七族各自那几格（票 06 要的：大纲行、属性面板字段、帮助面板文本、console 执行计数、
#: 视口那一批的 identity / 摘要 / 尺寸、时间轴游标与区间、像素证据）。
THE_SEVEN_FAMILIES = (
    ("outline", ("rows", "selected_row", "selected_bone", "selected_name", "wired")),
    ("properties", ("has_bone", "bone", "bone_name", "frame", "fields", "pose_line", "values")),
    ("help", ("bytes", "lines", "sha256", "panel_visible", "display")),
    ("console", ("visible", "executions", "text_sha256")),
    ("viewport", ("frame", "identity", "batch_sha256", "instances", "camera_matrix_sha256",
                  "pixel_width", "pixel_height", "batch_width", "batch_height")),
    ("timeline", ("has_session", "frame", "start_frame", "end_frame", "slider_value", "interval_ms",
                  "beat_count", "schedule_lag_ms")),
    ("pixels", ("widget_width", "widget_height", "assembly_width", "assembly_height",
                "picking_width", "picking_height", "matched")),
)

#: 原来那四格：票 06 之后一个不少（多出来的格是加法）。
WIDGETS_PARTS = ("handovers", "geometry_handovers", "viewport", "timeline")

#: 反证用的那一格注入：它是这个产品里唯一能造出"控件停在旧批次"的坏法。
SYNC_HALF_ENV = "MMDM_WINDOW_SYNC_HALF"

#: 那条"一次调用一行账"判词自己的尾句。读数的结论里也写着"not one accounting line"，所以判
#: "这一条不是被那条判词拒的"要认这一句，不能认 accounting line 这个词。
ONE_LINE_VERDICT = "does not say it ran"

#: 一次 flush 只推一拍（产品里没有时长界），驱动那一侧循环；这个数是拍的次数，不是秒数。
PUMPS = 600

FAR_FRAME = 5
SELECTED_BONE = 1

OPEN_THE_FIXTURE = ("import mmdm\n"
                    "mmdm.invoke_operator('open_model', path=%r)['data']\n"
                    "mmdm.invoke_operator('open_motion', path=%r)['data']\n" % (MODEL, MOTION))


_FACE = {}
_PORTS = {}


def text_of(proc):
    return (proc.stdout or "") + (proc.stderr or "")


def the_operator_face():
    """窗口程序自己那份机读出口（界面层那几条算子只在这个程序里有：这是链接期的事实）。"""
    if "face" in _FACE:
        return _FACE["face"]
    environment = gui_environment()
    environ = dict(os.environ)
    environ["PATH"] = environment.qt_bin + os.pathsep + environ.get("PATH", "")
    environ["QT_QPA_PLATFORM"] = "offscreen"
    environ["MMDM_DATA_DIR"] = os.path.join(TMP, "api-json-data")
    os.makedirs(environ["MMDM_DATA_DIR"], exist_ok=True)
    for name in ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_UI_LANG", "MMDM_UI_LANG_CLICKS", SYNC_HALF_ENV):
        environ.pop(name, None)
    proc = subprocess.run([environment.exe, "--api-json"], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", cwd=ROOT, env=environ)
    if proc.returncode != 0:
        raise AssertionError("%s --api-json answered rc=%s: %s"
                             % (environment.exe, proc.returncode, fold(text_of(proc))))
    payload = json.loads(proc.stdout or "{}")
    operators = payload.get("operators")
    if not isinstance(operators, list) or not operators:
        raise AssertionError("that exit reports %r under 'operators': not one operator means this"
                             " criterion spins on nothing" % type(operators).__name__)
    _FACE["face"] = dict((str(entry.get("name")), entry) for entry in operators)
    return _FACE["face"]


def the_offscreen_port():
    """那一台离屏窗口的控制端口：四条读数在那里各调一次，读数是读，一行账都不写。"""
    if "offscreen" not in _PORTS:
        _PORTS["offscreen"] = Port(label="t185-offscreen")
    return _PORTS["offscreen"]


def tearDownModule():
    for label in list(_PORTS):
        _PORTS.pop(label).close()


def declaration_problems(face, expected=None):
    """四条读数对着票面那张表 -> [点名的行]（空 = 一致）。缺一条也点名。"""
    expected = PARAMETER_TABLES if expected is None else expected
    problems = []
    if not face:
        return ["the operator face is EMPTY: every row below would be judged against nothing"]
    for name in sorted(expected):
        entry = face.get(name)
        if entry is None:
            problems.append("%s: this version has no operator of that name at all" % name)
            continue
        if entry.get("visible") is not False:
            problems.append("%s: it reports visible=%r, and the four readings of this ticket are"
                            " Internal (a name with parameters and a sheet, but not a promise)"
                            % (name, entry.get("visible")))
        if entry.get("a_reading") is not True:
            problems.append("%s: it reports a_reading=%r, and this call hands back what is there and"
                            " writes not one accounting line" % (name, entry.get("a_reading")))
        if entry.get("ways") != ["invoke"]:
            problems.append("%s: it reports the ways %r, and a reading of the window is only ever"
                            " called on the invoke way" % (name, entry.get("ways")))
        if "window" not in (entry.get("context_requirements") or []):
            problems.append("%s: it reports the context %r, and it reads the window in front of this"
                            " session" % (name, entry.get("context_requirements")))
        problems += parameter_problems(name, entry.get("params"), expected[name])
    return problems


def parameter_problems(name, got, wanted):
    if not isinstance(got, list):
        return ["%s: it reports no parameter list at all: %r" % (name, got)]
    mine = tuple((str(param.get("name")), str(param.get("type")), param.get("required"),
                  list(param.get("values") or [])) for param in got)
    if mine != tuple(wanted):
        return ["%s: the params cell says %r, and this ticket's table is %r"
                % (name, list(mine), list(wanted))]
    return []


def asked(port, operator, **params):
    request = {"op": "run_operator", "operator": operator, "context": "invoke"}
    if params:
        request["params"] = dict((key, str(value)) for key, value in params.items())
    return port.ask_json(request)


def data_of(answer):
    document = answer.get("data")
    if not isinstance(document, dict):
        raise AssertionError("that call answered no data half: %s"
                             % fold(answer.get("refusal") or json.dumps(answer))[:900])
    return document


def ran(answer, what):
    if answer.get("exit_code") != 0 or answer.get("refused"):
        raise AssertionError("%s did not run on this window: %s"
                             % (what, fold(answer.get("refusal") or answer.get("text") or ""))[:900])
    return answer


def open_the_session(port):
    answer = port.ask_json({"op": "run_script", "script": OPEN_THE_FIXTURE})
    if answer.get("exit_code") != 0:
        raise AssertionError("the fixture did not load on this window: %s"
                             % fold(answer.get("refusal") or answer.get("text") or "")[:900])
    return answer


def the_export_preview(port):
    """导出预览：世界不自己走，于是画面只在有人点名时才动 —— flush 那一条这才判得住。"""
    return ran(asked(port, "set_preview", name="export"), "set_preview(export)")


def account_lines_of(answer):
    return (answer.get("state") or {}).get("account_lines")


def accounting_problems(before, after, name):
    if before is None or after is None:
        return ["%s: the session account could not be read on both sides of that call (%r -> %r)"
                % (name, before, after)]
    if int(before) != int(after):
        return ["%s: it is declared a reading and the session account grew from %d to %d line(s)"
                " across that one call" % (name, int(before), int(after))]
    return []


def the_cells(widgets, state):
    """控件那一侧与状态那一侧要相等的那几张格：(名字, 控件那一侧, 状态那一侧)。"""
    outline = widgets.get("outline") or {}
    properties = widgets.get("properties") or {}
    timeline = widgets.get("timeline") or {}
    #   画面那一批（viewport.frame / identity）不在下面这张表里：同步那一半只让控件格子跟上，画面那一半
    #   是"GPU 真收下那一批"，由 flush 与被驱动的那一侧决定（本模块另有三条判据判它）。
    bones = state.get("bones")
    cells = [
        ("outline.rows", outline.get("rows"), None if bones is None else int(bones) + 1),
        ("outline.selected_bone", outline.get("selected_bone"), state.get("selected_bone")),
        ("properties.bone", properties.get("bone"), state.get("selected_bone")),
        ("timeline.frame", timeline.get("frame"), state.get("frame")),
        ("timeline.start_frame", timeline.get("start_frame"), state.get("start_frame")),
        ("timeline.end_frame", timeline.get("end_frame"), state.get("end_frame")),
    ]
    #   这两格只在"有一根骨被选中"时才是同一件事：没有选中时面板说的是整份会话，大纲说的是第 0 行
    #   （模型那一行），拿它们与"选中哪一根骨"比就是拿两件不同的事比。
    if int(state.get("selected_bone", -1)) >= 0:
        cells.append(("outline.selected_name", outline.get("selected_name"),
                      state.get("selected_bone_name")))
        cells.append(("properties.bone_name", properties.get("bone_name"),
                      state.get("selected_bone_name")))
    if properties.get("has_bone") is True:
        cells.append(("properties.frame", properties.get("frame"), state.get("frame")))
    return tuple(cells)


def widget_state_problems(widgets, state, label):
    """控件那一侧 vs 状态那一侧 -> [点名的行]，点名是哪一格不等、两边各是什么。"""
    problems = []
    if not isinstance(widgets, dict):
        return ["%s: the widgets answer is not one object: %r" % (label, widgets)]
    if not isinstance(state, dict):
        return ["%s: the state answer is not one object: %r" % (label, state)]
    if not state.get("has_session"):
        return ["%s: this window has no session, so 'the widgets hold the session' would be judged"
                " against nothing" % label]
    if not state.get("bones"):
        return ["%s: the session has no bone at all, so the outline's row count cannot move with it"
                % label]
    for name, here, there in the_cells(widgets, state):
        if here is None or there is None:
            problems.append("%s: %s is missing on one side (%r on the widget side, %r on the state"
                            " side)" % (label, name, here, there))
            continue
        if str(here) != str(there):
            problems.append("%s: %s does not agree: the widget side says %r and the state side says"
                            " %r - the widgets are not showing the session as it is now"
                            % (label, name, here, there))
    pixels = widgets.get("pixels") or {}
    if pixels.get("matched") is not True:
        problems.append("%s: the pixel evidence is not consistent (widget %rx%r, assembly %rx%r,"
                        " picking %rx%r): the batch and the picking matrix were not assembled for"
                        " the widget's own pixel pair"
                        % (label, pixels.get("widget_width"), pixels.get("widget_height"),
                           pixels.get("assembly_width"), pixels.get("assembly_height"),
                           pixels.get("picking_width"), pixels.get("picking_height")))
    return problems


def flush_the_picture(port):
    """单拍推进，直到这一批真的被收下；循环的次数是拍的次数，不是秒数。"""
    answers = []
    for _ in range(PUMPS):
        answers.append(data_of(ran(asked(port, "flush"), "flush")))
        if answers[-1].get("dirty") is False:
            break
    return answers


def flush_problems(flushes, widgets, ledger, before):
    """flush 的答案对着那一批真上传 -> [点名的行]（空 = 判得住）。"""
    if not flushes:
        return ["flush answered nothing at all: this criterion would spin on nothing"]
    last = flushes[-1]
    problems = []
    if last.get("dirty") is not False:
        problems.append("flush: dirty: after %d pump(s) the viewport still reports %r, so this run"
                        " never reached the beat it compares" % (len(flushes), last.get("dirty")))
    for cell in ("frames", "identity", "batch_sha256", "uploads"):
        if cell not in last:
            problems.append("flush: %s: its answer carries no such cell (the ticket names five:"
                            " dirty / frames / identity / batch_sha256 / uploads)" % cell)
    viewport = (widgets or {}).get("viewport") or {}
    if last.get("identity") != viewport.get("identity"):
        problems.append("flush: identity: the batch it reports (%r) is not the batch the viewport"
                        " holds (%r) - it reported the picture as caught up while this beat drew"
                        " another batch" % (last.get("identity"), viewport.get("identity")))
    if last.get("batch_sha256") != viewport.get("batch_sha256"):
        problems.append("flush: batch_sha256: the digest it reports (%r) is not the one of the"
                        " batch the viewport holds (%r): the cells describe two different batches"
                        % (last.get("batch_sha256"), viewport.get("batch_sha256")))
    if not HEX64.match(str(last.get("batch_sha256") or "")):
        problems.append("flush: batch_sha256: %r is not a sha256 (64 lowercase hex digits)"
                        % (last.get("batch_sha256"),))
    if not BATCH_IDENTITY.match(str(last.get("identity") or "")):
        problems.append("flush: identity: %r is not a batch identity" % (last.get("identity"),))
    if int(last.get("uploads") or 0) != int((ledger or {}).get("uploads") or 0):
        problems.append("flush: uploads: it reports %r upload(s) and the real upload ledger holds"
                        " %r: the accounting of 'the GPU took it' has to be the ledger's own count"
                        % (last.get("uploads"), (ledger or {}).get("uploads")))
    if (ledger or {}).get("last_identity") != last.get("identity"):
        problems.append("flush: identity: the batch it reports (%r) is not the last batch the GPU"
                        " really took (%r)" % (last.get("identity"), (ledger or {}).get("last_identity")))
    if int(last.get("frames") or 0) < 1:
        problems.append("flush: frames: it reports %r drawn frame(s), and a window that really"
                        " drew has at least one" % (last.get("frames"),))
    if int((ledger or {}).get("uploads") or 0) < 1:
        problems.append("flush: uploads: the real ledger holds %r upload(s), so 'the GPU took it' is"
                        " not a fact of this run" % ((ledger or {}).get("uploads"),))
    return problems


def ledger_problems(ledger, real_uploads, label):
    """上传账的答案对着真上传过的次数 -> [点名的行]。"""
    if not isinstance(ledger, dict):
        return ["%s: the ledger answer is not one object: %r" % (label, ledger)]
    problems = []
    if int(ledger.get("uploads") or 0) != int(real_uploads):
        problems.append("%s: uploads: it reports %r upload(s) and the viewport really took %d"
                        " batch(es): an upload ledger that says nothing was uploaded while the"
                        " picture moved is a green light nothing can fail"
                        % (label, ledger.get("uploads"), real_uploads))
    if real_uploads > 0 and not BATCH_IDENTITY.match(str(ledger.get("last_identity") or "")):
        problems.append("%s: last_identity: %r is not the identity of a batch"
                        % (label, ledger.get("last_identity")))
    return problems


def named_refusal_problems(answer, name, needles):
    text = str(answer.get("refusal") or answer.get("text") or "")
    if answer.get("refused") is not True:
        return ["%s: it was not refused by name (exit_code=%r, refusal=%r)"
                % (name, answer.get("exit_code"), text)]
    problems = []
    for needle in needles:
        if needle not in text:
            problems.append("%s: its refusal does not say %r: %s" % (name, needle, fold(text)))
    if ONE_LINE_VERDICT in text:
        problems.append("%s: it was refused by the one-line judgment instead of answering as a"
                        " reading: %s" % (name, fold(text)))
    return problems


def missing_parts(wanted, got):
    return [part for part in wanted if part not in got]


class TheFourReadingsHaveNamesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.face = the_operator_face()
        cls.problems = declaration_problems(cls.face)

    def test_the_exit_ran(self):
        self.assertTrue(self.face, "the window program's machine-readable exit answered no operator")

    def test_the_four_readings_are_declared_as_this_ticket_says(self):
        self.assertEqual(self.problems, [], "\n".join(self.problems))
        print("[T185] declared as this ticket says: %s" % json.dumps(
            dict((name, {"ways": self.face[name].get("ways"),
                         "context": self.face[name].get("context_requirements"),
                         "a_reading": self.face[name].get("a_reading"),
                         "params": self.face[name].get("params")}) for name in READINGS),
            sort_keys=True)[:1200])

    def test_a_broken_declaration_goes_red_and_names_the_cell(self):
        for broken, wanted in (("a_reading", "a_reading"), ("visible", "visible"), ("params", "params")):
            with self.subTest(cell=broken):
                doctored = json.loads(json.dumps(self.face))
                if broken == "params":
                    doctored["pixel_of"]["params"] = []
                else:
                    doctored["pixel_of"][broken] = not doctored["pixel_of"][broken]
                problems = declaration_problems(doctored)
                self.assertTrue(problems, "a declaration whose %s cell was broken went green" % broken)
                self.assertIn("pixel_of", "\n".join(problems))
                self.assertIn(wanted, "\n".join(problems),
                              "the red has to name the cell that is wrong: %s" % problems)
        flipped = json.loads(json.dumps(self.face))
        flipped["pixel_of"]["a_reading"] = False
        flipped["flush"]["ways"] = ["invoke", "execute"]
        print("[T185] counter-proof arm: red as it must be -- %s"
              % "; ".join(declaration_problems(flipped)))


class NoLineForAReadingTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.port = the_offscreen_port()
        open_the_session(cls.port)
        cls.answers, cls.account = {}, []
        for name in READINGS:
            before = account_lines_of(asked(cls.port, "state"))
            params = {"bone": 0} if name == "pixel_of" else {}
            cls.answers[name] = asked(cls.port, name, **params)
            cls.account.append((name, before, account_lines_of(asked(cls.port, "state"))))

    def test_a_reading_writes_not_one_accounting_line(self):
        problems = []
        for name, before, after in self.account:
            problems += accounting_problems(before, after, name)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T185] the four readings, one call each: (name, account before, account after) = %s"
              % json.dumps(self.account))

    def test_viewport_ledger_refuses_by_name_when_there_is_no_real_window(self):
        answer = self.answers["viewport_ledger"]
        problems = named_refusal_problems(answer, "viewport_ledger",
                                          ("REAL WINDOW", "NOT green", "offscreen"))
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T185] viewport_ledger on an offscreen shell: %s"
              % fold(answer.get("refusal"))[:600])

    def test_the_readings_are_not_refused_by_the_one_line_judgment(self):
        problems = []
        for name in READINGS:
            answer = self.answers[name]
            text = str(answer.get("refusal") or answer.get("text") or "")
            if ONE_LINE_VERDICT in text:
                problems.append("%s was refused by the one-line judgment: %s" % (name, fold(text)))
        self.assertEqual(problems, [], "\n".join(problems))
        for name in ("widgets", "flush", "pixel_of"):
            with self.subTest(reading=name):
                self.assertTrue(data_of(self.answers[name]),
                                "%s answered an empty data half" % name)

    def test_assemble_is_not_an_operator_name(self):
        answer = self.port.ask_json({"op": "run_operator", "operator": "assemble", "context": "invoke"})
        self.assertIs(answer.get("refused"), True,
                      "asking for 'assemble' has to be refused - there is no operator of that name; it"
                      " answered %s" % fold(json.dumps(answer))[:600])
        self.assertIn("unknown operator", str(answer.get("refusal") or ""),
                      "that answer has to say there is no operator of that name: %s"
                      % fold(answer.get("refusal"))[:400])
        self.assertNotIn("data", answer, "a refused answer carries no data half: %r" % sorted(answer))
        face = the_operator_face()
        self.assertIn("appearance", face,
                      "the batch of bytes this session would upload is answered by 'appearance'")
        self.assertNotIn("assemble", face, "'assemble' is not a second name for that same batch")


class ThePortStillLooksTheSameTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.port = the_offscreen_port()

    def test_the_protocol_does_not_gain_a_number(self):
        status = self.port.ask_json({"op": "status"})
        self.assertEqual(status.get("protocol"), PROTOCOL,
                         "the port reports %r; the live widget readings are an addition, not a new"
                         " protocol" % (status.get("protocol"),))

    def test_the_read_only_requests_receive_the_same_fields_and_blocks(self):
        widgets_answer = self.port.ask_json({"op": "widgets"})
        window_answer = self.port.ask_json({"op": "window"})
        problems = set_problems(sorted(set(RESPONSE_FIELDS) | {"widgets"}), sorted(widgets_answer.keys()),
                                "a field of an ordinary answer (widgets)")
        problems += set_problems(sorted(set(RESPONSE_FIELDS) | {"window"}), sorted(window_answer.keys()),
                                 "a field of an ordinary answer (window)")
        problems += set_problems(WINDOW_FIELDS, sorted((window_answer.get("window") or {}).keys()),
                                 "a field of the window block")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_widgets_block_carries_the_seven_families_and_not_one_part_fewer(self):
        block = self.port.ask_json({"op": "widgets"}).get("widgets")
        self.assertIsInstance(block, dict, "the widgets answer carries no widgets block: %r" % (block,))
        problems = ["a part of the widgets block that was there before ticket 06 is gone: %r" % part
                    for part in missing_parts(WIDGETS_PARTS, block.keys())]
        for part, cells in THE_SEVEN_FAMILIES:
            got = block.get(part)
            if got is None:
                problems.append("the widgets block carries no %r family at all" % part)
                continue
            if not isinstance(got, dict):
                problems.append("the %r family is not one object: %r" % (part, got))
                continue
            problems += ["a cell of the %r family is missing: %r" % (part, cell)
                         for cell in missing_parts(cells, got.keys())]
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T185] the widgets block's families: %s" % json.dumps(sorted(block.keys())))

    def test_a_short_block_goes_red_and_names_the_family(self):
        block = self.port.ask_json({"op": "widgets"}).get("widgets")
        doctored = json.loads(json.dumps(block))
        doctored.pop("pixels", None)
        if isinstance(doctored.get("outline"), dict):
            doctored["outline"].pop("rows", None)
        problems = ["a part of the widgets block that was there before ticket 06 is gone: %r" % part
                    for part in missing_parts(WIDGETS_PARTS, doctored.keys())]
        for part, cells in THE_SEVEN_FAMILIES:
            got = doctored.get(part)
            if got is None:
                problems.append("the widgets block carries no %r family at all" % part)
                continue
            problems += ["a cell of the %r family is missing: %r" % (part, cell)
                         for cell in missing_parts(cells, got.keys())]
        self.assertTrue(problems, "a widgets block without its pixel evidence went green")
        named = "\n".join(problems)
        self.assertIn("pixels", named, named)
        self.assertIn("rows", named, named)


_WALKS = {}


def the_walked_run(label, env, with_the_pump):
    """一台真显示窗口上的一串动作只跑一次：两个类读的是同一份读数。"""
    if label not in _WALKS:
        _WALKS[label] = TheWidgetsMatchTheStateTest.the_walk(label, env, with_the_pump)
    return _WALKS[label]


class TheWidgetsMatchTheStateTest(unittest.TestCase):
    """一台真显示窗口上的一串动作：每一步之后读 widget 那一侧与 state 那一侧，然后推进画面。"""

    STEPS = (("set_frame", {"frame": FAR_FRAME}), ("select_bone", {"index": SELECTED_BONE}))

    @classmethod
    def the_walk(cls, label, env, with_the_pump):
        port = Port(label=label, env=dict(env, QT_QPA_PLATFORM="windows"))
        walked = []
        extra = {}
        try:
            extra["empty_rows"] = (data_of(asked(port, "widgets")).get("outline") or {}).get("rows")
            open_the_session(port)
            walked.append(("open", data_of(asked(port, "widgets")), data_of(asked(port, "state"))))
            the_export_preview(port)
            if with_the_pump:
                flush_the_picture(port)
                extra["widgets_before"] = data_of(asked(port, "widgets"))
                extra["ledger_before"] = data_of(asked(port, "viewport_ledger"))
            for name, params in cls.STEPS:
                ran(asked(port, name, **params), name)
                walked.append((name, data_of(asked(port, "widgets")), data_of(asked(port, "state"))))
            if with_the_pump:
                #   画面那一半是点名要的：写算子收尾只让控件格子跟上，不装配也不交画面。
                ran(asked(port, "appearance"), "appearance")
                extra["flushes"] = flush_the_picture(port)
                extra["ledger_after"] = data_of(asked(port, "viewport_ledger"))
                extra["widgets_after"] = data_of(asked(port, "widgets"))
        finally:
            port.close()
        extra["walked"] = walked
        extra["problems"] = []
        for name, widgets, state in walked:
            extra["problems"] += widget_state_problems(widgets, state, "after %s" % name)
        return extra

    @classmethod
    def setUpClass(cls):
        cls.extra = the_walked_run("t185-sync-on", {}, with_the_pump=True)
        cls.walked = cls.extra["walked"]
        cls.problems = cls.extra["problems"]
        cls.broken_problems = the_walked_run("t185-sync-off", {SYNC_HALF_ENV: "off"},
                                             with_the_pump=False)["problems"]

    def test_the_two_sides_are_the_same_answers(self):
        self.assertTrue(self.walked, "that window answered nothing at all")
        self.assertEqual(self.problems, [], "\n".join(self.problems))
        for name, widgets, _state in self.walked:
            print("[T185] after %-12s outline.rows=%r timeline.frame=%r"
                  % (name, (widgets.get("outline") or {}).get("rows"),
                     (widgets.get("timeline") or {}).get("frame")))

    def test_the_widgets_really_moved_with_the_session(self):
        frames = [int((widgets.get("timeline") or {}).get("frame") or -1)
                  for _name, widgets, _state in self.walked]
        rows = [int((widgets.get("outline") or {}).get("rows") or -1)
                for _name, widgets, _state in self.walked]
        self.assertEqual(frames[-1], FAR_FRAME,
                         "the timeline cursor never followed the frame this run set: %r" % (frames,))
        self.assertGreater(rows[-1], int(self.extra["empty_rows"] or 0),
                           "the outline's row count never moved while the model was opened: it was"
                           " %r before the model and %r after every step"
                           % (self.extra["empty_rows"], rows))

    def test_taking_the_catch_up_seam_away_goes_red_and_names_the_cells(self):
        self.assertTrue(self.broken_problems,
                        "with $%s=off the two sides were still equal, so this comparison cannot fail"
                        " - and a widget side computed from the state side would pass it forever"
                        % SYNC_HALF_ENV)
        named = "\n".join(self.broken_problems)
        self.assertIn("outline.rows", named,
                      "the counter-proof has to name the outline's own row count (that is where"
                      " 'the outline has as many rows as the session has bones' would hide): %s"
                      % named[:1200])
        print("[T185] counter-proof arm ($%s=off): red as it must be -- %s"
              % (SYNC_HALF_ENV, named[:900]))


class TheCatchUpSeamTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.extra = the_walked_run("t185-sync-on", {}, with_the_pump=True)
        cls.problems = flush_problems(cls.extra["flushes"], cls.extra["widgets_after"],
                                      cls.extra["ledger_after"], cls.extra["ledger_before"])

    def test_the_ledger_is_a_real_one(self):
        ledger = self.extra["ledger_after"]
        self.assertGreater(int(ledger.get("uploads") or 0), 0,
                           "this real display never uploaded once, so 'the picture follows' has"
                           " nothing to be judged against: %s" % fold(json.dumps(ledger)))
        problems = ledger_problems(ledger, int(ledger.get("uploads") or 0),
                                   "the ledger this run really read")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T185] the real upload ledger: %s" % json.dumps(ledger, sort_keys=True)[:600])

    def test_the_batch_the_window_holds_is_the_batch_the_gpu_took(self):
        #   票 06 把画面那一半交给 flush 与被驱动的那一侧，所以这里判的是同一条链：控件手里那一批、
        #   真上传账的最后一批、flush 报的那一批，是同一批。
        held = (self.extra["widgets_after"].get("viewport") or {}).get("identity")
        self.assertTrue(held, "the window holds no batch at all after naming the appearance: %s"
                        % fold(json.dumps(self.extra["widgets_after"].get("viewport"))))
        self.assertEqual(held, self.extra["ledger_after"].get("last_identity"),
                         "the batch the window holds (%r) is not the last batch the GPU really took"
                         " (%r): the picture never reached the device"
                         % (held, self.extra["ledger_after"].get("last_identity")))
        self.assertEqual(held, self.extra["flushes"][-1].get("identity"),
                         "flush reports another batch (%r) than the one the window holds (%r)"
                         % (self.extra["flushes"][-1].get("identity"), held))

    def test_flush_answers_where_the_picture_stopped(self):
        self.assertEqual(self.problems, [], "\n".join(self.problems))
        print("[T185] flush after %d pump(s): %s"
              % (len(self.extra["flushes"]),
                 json.dumps(self.extra["flushes"][-1], sort_keys=True)[:700]))

    def test_an_answer_that_says_caught_up_on_the_old_frame_goes_red(self):
        real = dict(self.extra["flushes"][-1])
        stale = dict(real)
        stale["identity"] = "frame:999/" + str(real.get("identity"))
        stale["batch_sha256"] = "0" * 64
        self.assertNotEqual(stale["identity"], real.get("identity"),
                            "the doctored reading is the very same reading: nothing was filled wrong")
        problems = flush_problems([stale], self.extra["widgets_after"],
                                  self.extra["ledger_after"], self.extra["ledger_before"])
        self.assertTrue(problems, "flush reporting a batch the GPU never took, while claiming"
                                  " dirty=false, went green")
        named = "\n".join(problems)
        self.assertIn("identity", named, "the red has to name the identity cell: %s" % named[:800])
        print("[T185] counter-proof arm: red as it must be -- %s" % named[:900])

    def test_a_ledger_that_says_nothing_was_uploaded_goes_red_and_names_the_count(self):
        real = int(self.extra["ledger_after"].get("uploads") or 0)
        lying = dict(self.extra["ledger_after"])
        lying["uploads"] = 0
        lying["last_identity"] = ""
        problems = ledger_problems(lying, real, "a ledger that says nothing was uploaded")
        self.assertTrue(problems, "an upload ledger that answers 0 while the picture really moved"
                                  " went green")
        named = "\n".join(problems)
        self.assertIn(str(real), named,
                      "the red has to name the count it expected: %s" % named[:800])
        print("[T185] counter-proof arm: red as it must be -- %s" % named[:900])


if __name__ == "__main__":
    unittest.main(verbosity=2)
