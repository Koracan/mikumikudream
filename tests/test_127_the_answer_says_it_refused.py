#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起**四次**窗口进程，所以它在 tests/run_all_collect.py 的
#   WINDOW_COLD_START_BUDGETS 里有一笔预算：一台离屏控制端口（一段脚本开一个会话，然后同一串
#   拒绝在**脚本面**各跑一遍、端口那一封 run_operator 的答案逐格读），两台**带反证开关**的
#   同类窗口（各一条红臂：$MMDM_OPERATOR_ANSWER_REFUSAL=drop / force —— 开关是进程启动时读的，
#   所以它们不可能与上面那一台共用），加一次脚本入口（拒绝从一段脚本里逃出来，读的是**进程码**）。
"""算子的答案能说"这一跑是拒绝（什么都没做）"：拒绝的 rc=2 与"跑了但判定否"的 rc=1 分得开。

判的是行为与集合，不判措辞。要判的五件事：

* **实现交回来的拒绝在算子面上是真拒绝**：会话动作里"要读了会话才知道做不做得了"的那五处
  （帧越界 / 预览名不在那两个里 / 导出预览下的重置物理 / 点名一个会话没站着的帧 / 栈空时撤销），
  经**算子面**跑一遍，答案里 `refused=true`、`exit_code=2`、`ok=false`，
  `refusal` 是那一句具名拒绝、`text` 与它逐字相同、`log` 恰好那一行。
* **什么都没做**：那五处跑完之后会话状态那一份文档一格不差、会话账那一格**计数**一行不多
  （这本账的正文这一版没有面向脚本的读者：脚本读得到的就是那一格计数）且那一串拒绝自己那一跑
  在账上一行都没添（那一跑的答案里那段会话账切片是空的）、撤销栈没动，
  而**编辑数据的内容摘要**一个字节都没变（摘要由摘要算子按请求现算）。
* **同一条命令的两个已发布面同码同句**：同一件事在**脚本面**（`mmdm.invoke_operator`）与**端口面**
  （`run_operator`，同一个 `context`）上给出的 `exit_code` 相同（2）、那一句具名理由**逐字相同**
  —— 脚本面那一句就是端口那一句加上那一行的标记。
* **Python 面那一格**：这样一次拒绝抛的异常带 `exit_code == 2`、落在**机读出口声明过的**那几个
  拒绝类之一（`--api-json` 的 `python_module.refusals`，每一个都承诺 2），`str(exc)` 与别的算子面
  拒绝同形（就是命令行打印的那一行）；从一段脚本里逃出来的那一次，**进程码**是 2。
* **判定否仍然是 1**：`ok=false` 而**没有**拒绝理由的那一次（`motion_set_key` 的无头入口缺参数）在
  算子层给 1、在端口答案里 `refused=false / exit_code=1`、在 Python 面是不带 `exit_code` 的
  `RuntimeError`、在命令行上 rc=1 —— 两档不许被合成一档。

反证（两条，各自驱动**产品自己**、各自有一条会红的臂）：

* `$MMDM_OPERATOR_ANSWER_REFUSAL=drop`（把那一格折掉 = 加这一格之前的行为）⇒ 判"这是拒绝"的那几条
  必须红，并点名那一格（`refused` 没了 / 码是 1）；
* `$MMDM_OPERATOR_ANSWER_REFUSAL=force`（判定否的那一次冒充拒绝）⇒ 判"判定否还是 1"的那几条必须红，
  并点名"判定否的那一次报成了拒绝"。

那两条臂各自**也在同一条读数上**自证开关只改了那一格（一条臂里另一档仍然绿）。

为什么反证是开关而不是"改坏了再编译"：那一格住在**答案**里，而四个前端读的是同一份答案 ——
开关让同一个二进制上只有这一格失效，正控与反证读的因此是同一份代码、同一条读数。

窗口那一面不另判一份：拒绝那一次被报成 `refused` 这件事由既有那两条判（`tests/test_115` 的菜单面、
`tests/test_126` 的探针账）—— 同一个结论的第二处判词迟早会与第一处漂开。
"""
import ast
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

from test_59_window_wiring import gui_environment   # noqa: E402
from test_92_control_port import Port               # noqa: E402 —— 控制端口那条缝的客户端只有这一份
import tmp_root                                     # noqa: E402

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(BUILD, "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
TMP = tmp_root.tmp_dir("t127-answer-refused")

#: 反证开关的名字与它的两个取值（产品那一侧唯一的读处：src/operators/registry.cpp）。
INJECTION = "MMDM_OPERATOR_ANSWER_REFUSAL"
DROP = "drop"
FORCE = "force"
#: 判据要的读数不能被注入改掉：这一格是本模块自己的自变量（只认那两个取值，别的取值等于没设）。
#: 四个窗口各自**点名**给或不给（两条反证臂各给一个取值，正控那一台给空串，脚本入口那一次把它摘掉）。
INJECTIONS = (INJECTION,)

#: 端口 run 答案里那几格（形状住 src/control/control_port_declaration.cpp）。
REFUSED = "refused"
EXIT_CODE = "exit_code"
REFUSAL = "refusal"
TEXT = "text"
OK = "ok"
LOG = "log"
DATA = "data"

#: 会话状态文档里判"什么都没做"用的那几格。
CURSOR = "frame"
ACCOUNT_LINES = "account_lines"
UNDO_DEPTH = "undo_depth"
UNDO_CURSOR = "undo_cursor"
DIGEST_VALUE = "digest_value"

#: 两档的码（期望值来自 ADR-0024 那张表：0 判过 / 1 跑了但判定否 / 2 拒绝 / 3 没有这条入口；
#: 不是被测代码造出来的）。
JUDGED_NO = 1
REFUSED_CODE = 2

#: 人读那一行的标记（`log_line(Fail, ...)` 的形状）：拒绝的 log 恰好一行，就是它加上那一句。
FAIL_MARK = "[FAIL] "

#: 那几处的名字（会话那一族声明表里的名字：两个面是同一个名字）与两个闭集里的取值。
EDIT_SCOPE = "edit_data"
EXPORT_PREVIEW = "export"
OUT_OF_RANGE_FRAME = 99999
UNKNOWN_PREVIEW = "nonsense"

#: 判定否那一档用的那个无头入口：它缺 --model / --motion / --output，于是"跑了但判定否"（rc=1）。
JUDGED_NO_OPERATOR = "motion_set_key"
JUDGED_NO_PARAMS = {"bone": "head", "frame": "0", "translation": "0,0,0"}


def fold(text, limit=1400):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def tail_of(answer):
    """判词要留得下判得动的证据：红的时候把这一封答案的结论与日志一起打出来。"""
    return " | answer: ok=%r refused=%r exit_code=%r refusal=%r text=%r" % (
        answer.get(OK), answer.get(REFUSED), answer.get(EXIT_CODE), answer.get(REFUSAL),
        fold(str(answer.get(TEXT)), 400))


def ask(port, request):
    """一条请求的答案（等的是那条答案到达，见 control_port_support.Port.ask_json；不设界）。"""
    return port.ask_json(request)


def run_operator(port, name, params, context="invoke"):
    return ask(port, {"op": "run_operator", "operator": name, "params": dict(params),
                      "context": context})


def run_script(port, code):
    return ask(port, {"op": "run_script", "script": "import mmdm\n" + code})


def printed_faces(answer):
    """脚本印出来的那几行 -> {(面, 名字): (类名, 码, 那一句或 None)}。

    一行的头两个词是**面**（OP / NO）与**名字**（那一族的命令名：两个面是同一个名字），
    后面是类名 / 码 / 那一句的 repr（repr 里自带空格，所以按头两个词切、剩下那一段整段还原）。
    端口那一面（run_operator）不在这几行里 —— 它是同一串请求自己的答案信封，两行各自逐字比。
    """
    out = {}
    for line in (answer.get(TEXT) or "").splitlines():
        parts = line.split(" ")
        if len(parts) < 3 or parts[0] not in ("OP", "NO"):
            continue
        face, name = parts[0], parts[1]
        if len(parts) == 3:                       # <面> <名字> NOT-REFUSED
            out[(face, name)] = (None, parts[2], None)
            continue
        text = ast.literal_eval(" ".join(parts[4:])) if len(parts) > 4 else None
        out[(face, name)] = (parts[2], parts[3], text)
    return out


def state_cells(port):
    """会话状态那一份文档（走 state 算子那条路：它答的就是那份文档本身）。"""
    answer = run_operator(port, "state", {})
    data = answer.get(DATA)
    if not isinstance(data, dict):
        raise AssertionError("the state operator answered no data cell: %s" % fold(json.dumps(answer)))
    return data


def account_lines_of(port):
    """会话账那一格的**计数**（状态文档里那一格）：这本账的正文这一版没有面向脚本的读者。"""
    return state_cells(port).get(ACCOUNT_LINES)


def edit_digest(port):
    """编辑数据那一份**内容摘要**（点名去问：它是"会话一个字节都没动"最硬的那一条读数）。"""
    answer = run_operator(port, "digest",
                          {"scope": EDIT_SCOPE, "frame": "None", "start_frame": "None",
                           "preview": "None"})
    data = answer.get(DATA)
    value = data.get(DIGEST_VALUE) if isinstance(data, dict) else None
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise AssertionError("the edit-data digest was not computed: %s" % fold(json.dumps(answer)))
    return value


def open_a_session(port):
    """这一段脚本开一个会话、进导出预览（下面那几处拒绝的**前提**），返回那一刻的状态文档。"""
    opened = run_script(port, "mmdm.invoke_operator('open_model', path=%r)['data']\nmmdm.invoke_operator('open_motion', path=%r)['data']\n"
                        % (MODEL, MOTION))
    if opened.get("exit_code") != 0:
        raise AssertionError("the session could not be opened: %s" % fold(json.dumps(opened)))
    switched = run_operator(port, "set_preview", {"name": EXPORT_PREVIEW})
    if switched.get(EXIT_CODE) != 0:
        raise AssertionError("the export preview could not be entered: %s" % fold(json.dumps(switched)))
    return state_cells(port)


def refusal_cases(state):
    """那五处"要读了会话才知道做不做得了"的拒绝 -> [(名字, 参数, 那一句里必须出现的串)]。

    第三个格子不是抄来的措辞：它是**判据自己造出来的那个值**（越界的帧号、不在那两个里的名字、
    它点名那个钉子的帧号）—— 拒绝必须点名它判的是什么。
    参数名按各自的声明（那张参数表就是这一族唯一的声明），取值按各自的闭集造。
    """
    cursor = int(state[CURSOR])
    #   一个会话**没站着**的帧：钉子的判定只比"是不是此刻这一帧"，所以范围内外都可以。
    pinned = cursor + 100
    return (
        ("set_frame", {"frame": str(OUT_OF_RANGE_FRAME)}, str(OUT_OF_RANGE_FRAME)),
        ("set_preview", {"name": UNKNOWN_PREVIEW}, UNKNOWN_PREVIEW),
        ("reset_physics", {}, EXPORT_PREVIEW),
        ("digest", {"scope": EDIT_SCOPE, "frame": str(pinned), "start_frame": "None",
                    "preview": "None"}, str(pinned)),
        ("undo", {}, "undo"),
    )


def refused_problems(label, answer, needle):
    """一次"拒绝"的答案该有的四样（**纯函数**：喂真读数必须绿，喂弄坏的读数必须红并点名）。

    四样各是一格：码（2）、那一格（refused=true）、结论（ok=false）、那一句具名理由（非空、
    一行、点名它判的东西、text 与它逐字相同、log 恰好那一行）。
    """
    problems = []
    if answer.get(EXIT_CODE) != REFUSED_CODE:
        problems.append("%s: the run was refused and the answer carries exit_code=%r (a refusal means"
                        " nothing was done: %d)%s"
                        % (label, answer.get(EXIT_CODE), REFUSED_CODE, tail_of(answer)))
    if answer.get(REFUSED) is not True:
        problems.append("%s: the answer does not say refused=true (this run refused, so nothing was"
                        " done)%s" % (label, tail_of(answer)))
    if answer.get(OK) is not False:
        problems.append("%s: a refusal was reported as ok=%r (a refusal is never a yes)%s"
                        % (label, answer.get(OK), tail_of(answer)))
    refusal = str(answer.get(REFUSAL) or "")
    if not refusal.strip():
        problems.append("%s: the refusal names nothing (refusal=%r)%s"
                        % (label, answer.get(REFUSAL), tail_of(answer)))
    elif "\n" in refusal:
        problems.append("%s: the refusal is more than one line: %r" % (label, refusal))
    elif needle and needle not in refusal:
        problems.append("%s: the refusal does not name what it judged (%r is not in %r)"
                        % (label, needle, refusal))
    if str(answer.get(TEXT) or "") != refusal:
        problems.append("%s: the answer's text is not that one refusal sentence (%r vs %r)"
                        % (label, str(answer.get(TEXT)), refusal))
    log = answer.get(LOG)
    if not isinstance(log, list) or log != [FAIL_MARK + refusal]:
        problems.append("%s: the log is not exactly the one line of that refusal (%r vs %r)"
                        % (label, log, [FAIL_MARK + refusal]))
    return problems


def judged_no_problems(label, answer):
    """一次"跑了但判定否"的答案该有的样子（**纯函数**）：不是拒绝，码是 1。"""
    problems = []
    if answer.get(EXIT_CODE) != JUDGED_NO:
        problems.append("%s: a run that judged no carries exit_code=%r (the code of 'it ran and the"
                        " judgement was no' is %d; 2 is the code of 'nothing was done')%s"
                        % (label, answer.get(EXIT_CODE), JUDGED_NO, tail_of(answer)))
    if answer.get(REFUSED) is not False:
        problems.append("%s: a run that judged no is marked refused=%r (that is the other bucket)%s"
                        % (label, answer.get(REFUSED), tail_of(answer)))
    if answer.get(OK) is not False:
        problems.append("%s: the judgement was no and the answer says ok=%r%s"
                        % (label, answer.get(OK), tail_of(answer)))
    return problems


def nothing_done_problems(label, before, after):
    """两次读数之间"什么都没做"该有的样子（**纯函数**）：状态文档一格不差、账一行不多、摘要不变。"""
    problems = []
    if before["state"] != after["state"]:
        differing = sorted(key for key in set(before["state"]) | set(after["state"])
                           if before["state"].get(key) != after["state"].get(key))
        problems.append("%s: the refused runs moved the session state (cells that differ: %r; before=%r"
                        " after=%r)" % (label, differing, before["state"], after["state"]))
    if before["account"] != after["account"]:
        problems.append("%s: the refused runs touched the session account (its line count went %r -> %r)"
                        % (label, before["account"], after["account"]))
    if before["digest"] != after["digest"]:
        problems.append("%s: the refused runs moved one byte of the edit data (its content digest went"
                        " %s -> %s)" % (label, before["digest"], after["digest"]))
    return problems


def python_script(cases):
    """一段脚本：那一串拒绝在**脚本面**（算子面）各跑一遍，把这一面各自的形状打出来。

    另一面（端口那条 run_operator）的读数就是同一串请求自己的答案信封 —— 两边读的是**同一份实现**，
    所以"同码同句"那一条比的就是这两份读数。
    """
    lines = []
    for name, params, _needle in cases:
        kwargs = "".join(", %s=%r" % (key, value) for key, value in sorted(params.items()))
        call = "mmdm.invoke_operator(%r%s)" % (name, kwargs)
        lines += [
            "try:",
            "    %s" % call,
            "    print('OP %s NOT-REFUSED')" % name,
            "except BaseException as exc:",
            "    print('OP %s %%s %%s %%r' %% (type(exc).__name__,"
            " getattr(exc, 'exit_code', '<none>'), str(exc)))" % name,
        ]
    kwargs = "".join(", %s=%r" % (key, value) for key, value in sorted(JUDGED_NO_PARAMS.items()))
    lines += [
        "try:",
        "    mmdm.execute_operator(%r%s)" % (JUDGED_NO_OPERATOR, kwargs),
        "    print('NO NOT-JUDGED-NO')",
        "except BaseException as exc:",
        "    print('NO %%s %%s %%s' %% (%r, type(exc).__name__, getattr(exc, 'exit_code', '<none>')))"
        % JUDGED_NO_OPERATOR,
    ]
    return "\n".join(lines) + "\n"


def refusal_classes():
    """机读出口声明的那些拒绝类名与它们的码（**另一份期望值**，不是这个文件抄的名单）。

    它同时是"这样一次拒绝落在既有的那几个类之一"这一条的期望集合：出口说这一类带 2，
    Python 面就得带 2。
    """
    proc = subprocess.run([MMDM, "--api-json"], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=600, cwd=ROOT)
    if proc.returncode != 0:
        raise AssertionError("%s --api-json is not green (rc=%d): %s"
                             % (MMDM, proc.returncode, fold(proc.stdout + proc.stderr)))
    payload = json.loads(proc.stdout)
    rows = (payload.get("python_module") or {}).get("refusals") or []
    if not rows:
        raise AssertionError("the exit declares no refusal class at all: %s" % fold(proc.stdout))
    return dict((str(row["exception"]), int(row["exit_code"])) for row in rows)


class TheRefusedRunIsARefusalTest(unittest.TestCase):
    """算子面那五处拒绝 + 两个已发布面同码同句 + Python 面那一格：**一台窗口**上读完整串。"""

    @classmethod
    def setUpClass(cls):
        cls.classes = refusal_classes()
        cls.port = Port(label="t127-refusals", env={INJECTION: ""})
        cls.state = open_a_session(cls.port)
        cls.cases = refusal_cases(cls.state)
        cls.judged_no = run_operator(cls.port, JUDGED_NO_OPERATOR, JUDGED_NO_PARAMS, context="execute")
        cls.before = {"state": cls.state, "account": account_lines_of(cls.port),
                      "digest": edit_digest(cls.port)}
        cls.answers = dict((name, run_operator(cls.port, name, params))
                           for name, params, _needle in cls.cases)
        cls.after_state = state_cells(cls.port)
        cls.after = {"state": cls.after_state, "account": account_lines_of(cls.port),
                     "digest": edit_digest(cls.port)}
        cls.faces_answer = run_script(cls.port, python_script(cls.cases))
        cls.faces = printed_faces(cls.faces_answer)
        cls.escape = run_script(cls.port, "mmdm.invoke_operator('set_frame', frame=%r)\n"
                                % str(OUT_OF_RANGE_FRAME))
        print("[T127] %s (execute): %s" % (JUDGED_NO_OPERATOR, fold(json.dumps(cls.judged_no), 600)))

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_the_session_was_open_and_in_the_export_preview(self):
        #   控制组：这一串读数不是在一具空壳上取的（没有会话时这几条会各自变成另一句拒绝）。
        self.assertEqual(self.state.get("preview"), EXPORT_PREVIEW,
                         "the session is not in the preview this criterion needs: %r"
                         % (self.state.get("preview"),))
        self.assertTrue(self.state.get("has_session"), self.state)
        for name, _params, _needle in self.cases:
            self.assertIn(name, self.answers, "no answer was read for %s" % name)

    def test_every_one_of_them_is_a_refusal(self):
        problems = []
        for name, _params, needle in self.cases:
            problems += refused_problems(name, self.answers[name], needle)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_refused_runs_did_nothing(self):
        problems = nothing_done_problems("the five refusals", self.before, self.after)
        self.assertEqual(problems, [], "\n".join(problems))
        #   那两本账里的会话账那一本：① 那一格计数一格不差（上面那条也判了它）；② 这一串拒绝**自己
        #   那一跑**在账上一行都没添 —— 端口答案里那段会话账切片是空的（落账的只有真的动了会话的动作，
        #   拒绝是"什么都没做"）。这一格读数比前后两个计数更强：它是**这一次**，不是两次快照之差。
        self.assertEqual(self.faces_answer.get(LOG), [],
                         "the five refusals added an account line: %s" % fold(json.dumps(self.faces_answer)))
        self.assertEqual(self.after_state.get(ACCOUNT_LINES), self.before["state"].get(ACCOUNT_LINES))
        self.assertEqual(self.after_state.get(UNDO_DEPTH), self.before["state"].get(UNDO_DEPTH))
        self.assertEqual(self.after_state.get(UNDO_CURSOR), self.before["state"].get(UNDO_CURSOR))
        self.assertEqual(self.after_state.get(CURSOR), self.before["state"].get(CURSOR))

    def test_a_run_that_judged_no_is_not_a_refusal(self):
        #   对照臂：同一个前端、同一套注册表 API，而这一跑**跑了但判定否**。
        self.assertEqual(judged_no_problems(JUDGED_NO_OPERATOR, self.judged_no), [], "\n")
        self.assertTrue(self.answers["set_frame"].get(REFUSED),
                        "the control group: the refusal arm is not a refusal either => this pair judges"
                        " nothing")
        self.assertNotEqual(self.answers["set_frame"].get(EXIT_CODE), self.judged_no.get(EXIT_CODE),
                            "the two arms carry the same code => the pair cannot tell the buckets apart")

    def test_the_two_readers_can_tell_the_buckets_apart_when_they_are_fed_the_other_one(self):
        #   反证（纯函数那一层）：把两档互相冒充 ⇒ 两条判据各自必须红并点名。产品那一层的两条
        #   反证是最后一个类（真的驱动产品）。
        as_judged_no = dict(self.answers["set_frame"])
        as_judged_no[EXIT_CODE] = JUDGED_NO
        as_judged_no[REFUSED] = False
        problems = refused_problems("a refusal read as a judgement", as_judged_no,
                                    str(OUT_OF_RANGE_FRAME))
        self.assertTrue(problems, "a refusal folded into 'it ran and judged no' stayed green => this"
                                  " criterion cannot tell the two buckets apart")
        self.assertIn(EXIT_CODE, " ".join(problems))
        as_refused = dict(self.judged_no)
        as_refused[EXIT_CODE] = REFUSED_CODE
        as_refused[REFUSED] = True
        problems = judged_no_problems("a judgement read as a refusal", as_refused)
        self.assertTrue(problems, "a run that judged no reported as a refusal stayed green => this"
                                  " criterion cannot tell the two buckets apart")
        self.assertIn(REFUSED, " ".join(problems))

    def test_the_two_faces_were_both_reached(self):
        #   两个面：脚本那一面（脚本印出来的那几行）与端口那一面（同一串请求自己的答案信封）。
        for name, _params, _needle in self.cases:
            with self.subTest(case=name):
                self.assertIn(("OP", name), self.faces, fold(repr(self.faces), 900))
                self.assertIn(name, self.answers, fold(repr(self.answers), 900))

    def test_each_of_them_is_the_same_code_and_the_same_one_sentence_on_both_faces(self):
        problems = []
        for name, _params, _needle in self.cases:
            _op_class, op_code, op_text = self.faces[("OP", name)]
            port_code = self.answers[name].get(EXIT_CODE)
            sentence = str(self.answers[name].get(REFUSAL) or "")
            if "NOT-REFUSED" in op_code:
                problems.append("%s: the script face did not refuse at all (%s)" % (name, op_code))
                continue
            if int(op_code) != REFUSED_CODE:
                problems.append("%s: the script face answered %s for this refusal (a refusal means"
                                " nothing was done: %d)" % (name, op_code, REFUSED_CODE))
            if port_code != REFUSED_CODE:
                problems.append("%s: the port face answered %r for this refusal (a refusal means nothing"
                                " was done: %d)" % (name, port_code, REFUSED_CODE))
            if port_code != int(op_code):
                problems.append("%s: the two faces answered different codes for one and the same refusal"
                                " (script face %s, port face %r)" % (name, op_code, port_code))
            #   脚本面那句文本就是命令行打印的那一行（带那一行的标记），端口那一格那句是裸的那一句 ——
            #   两者只差那个标记（比的是"标记 + 同一句"）。
            if op_text != FAIL_MARK + sentence:
                problems.append("%s: the script face does not print the very line of that refusal"
                                " (%r vs %r)" % (name, op_text, FAIL_MARK + sentence))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_python_class_is_one_of_the_declared_refusal_classes(self):
        problems = []
        for name, _params, _needle in self.cases:
            class_name, code, _text = self.faces[("OP", name)]
            if class_name not in self.classes:
                problems.append("%s: the refusal raised %s, which the machine-readable exit does not"
                                " declare as a refusal class (%r)"
                                % (name, class_name, sorted(self.classes)))
                continue
            if int(code) != self.classes[class_name]:
                problems.append("%s: %s carries exit_code=%s and the exit declares %s for it"
                                % (name, class_name, code, self.classes[class_name]))
            if int(code) != REFUSED_CODE:
                problems.append("%s: the refusal's exit_code is %s (a refusal means nothing was done:"
                                " %d)" % (name, code, REFUSED_CODE))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_run_that_judged_no_is_a_runtime_error_without_an_exit_code(self):
        #   判定否那一档在 Python 面上**不是**拒绝的形状：一个不带 exit_code 的 RuntimeError。
        parts = self.faces.get(("NO", JUDGED_NO_OPERATOR))
        self.assertIsNotNone(parts, "the script printed no line for that judgement: %s"
                             % fold(repr(self.faces), 900))
        class_name, code = parts[0], parts[1]
        self.assertEqual(class_name, "RuntimeError",
                         "a run that judged no raised %s (it is neither one of the refusal classes nor a"
                         " judgement)" % class_name)
        self.assertNotIn(class_name, self.classes,
                         "a run that judged no raised %s, which the exit declares as a refusal class"
                         % class_name)
        self.assertEqual(code, "<none>",
                         "a run that judged no carries exit_code=%s: that is the refusal bucket's shape"
                         % code)

    def test_an_uncaught_refusal_ends_the_run_with_two(self):
        #   逃出来的那一次：这一跑自己报的码就是那个拒绝的码（不是 Python 未捕获异常的通用码 1）。
        self.assertEqual(self.escape.get(EXIT_CODE), REFUSED_CODE,
                         "an uncaught refusal did not end the run with the refusal's code: %s"
                         % fold(json.dumps(self.escape))[:600])
        self.assertTrue(self.escape.get(REFUSED),
                        "the run answer does not say it was refused: %s"
                        % fold(json.dumps(self.escape))[:600])


class TheCommandLineReadsThatCellTest(unittest.TestCase):
    """命令行那一面：同一个二进制上判定否是 1、拒绝是 2，而且拒绝那一行不在 stdout 上。"""

    def judged_no_argv(self):
        argv = [JUDGED_NO_OPERATOR]
        for key, value in sorted(JUDGED_NO_PARAMS.items()):
            argv += ["--" + key, value]
        return argv

    def run_cli(self, argv, env=None):
        environ = dict(os.environ)
        for name in INJECTIONS:        # 判据不继承跑它那台机器上的注入：每一格点名给或不给
            environ.pop(name, None)
        environ.update(env or {})
        return subprocess.run([MMDM] + argv, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=600, cwd=ROOT, env=environ)

    def test_a_run_that_judged_no_is_one(self):
        proc = self.run_cli(self.judged_no_argv())
        print("[T127] mmdm %s -> rc=%d" % (" ".join(self.judged_no_argv()), proc.returncode))
        self.assertEqual(proc.returncode, JUDGED_NO,
                         "'it ran and the judgement was no' has to be 1 on this front end too:\n%s"
                         % fold(proc.stdout + proc.stderr))
        self.assertIn(FAIL_MARK, proc.stdout,
                      "the run that judged no printed no verdict line on stdout:\n%s"
                      % fold(proc.stdout + proc.stderr))

    def test_the_same_run_reported_as_a_refusal_is_two_and_prints_on_stderr(self):
        #   反证臂（产品那一层，"把一条判定否改成拒绝 ⇒ 红"）：开关让那一跑**冒充**拒绝，于是同一个
        #   二进制的同一个命令报 2，而且那一行走 stderr（拒绝那一档的流）。
        proc = self.run_cli(self.judged_no_argv(), env={INJECTION: FORCE})
        print("[T127] mmdm %s ($%s=%s) -> rc=%d"
              % (" ".join(self.judged_no_argv()), INJECTION, FORCE, proc.returncode))
        self.assertEqual(proc.returncode, REFUSED_CODE,
                         "a run that judged no, injected as a refusal, did not report 2:\n%s"
                         % fold(proc.stdout + proc.stderr))
        self.assertEqual(proc.stdout, "",
                         "a refused run printed on stdout (every refusal of this front end prints its"
                         " line on stderr):\n%s" % fold(proc.stdout))
        self.assertIn(FAIL_MARK, proc.stderr,
                      "a refused run printed no verdict line on stderr:\n%s"
                      % fold(proc.stdout + proc.stderr))


class TheScriptEntryReportsTheRefusalCodeTest(unittest.TestCase):
    """脚本入口那一面：拒绝从一段脚本里逃出来 ⇒ **进程码**是 2。"""

    def test_an_uncaught_refusal_from_the_operator_face_exits_two(self):
        environment = gui_environment()
        os.makedirs(TMP, exist_ok=True)
        script = os.path.join(TMP, "escape.py")
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("import mmdm\nmmdm.invoke_operator('set_frame', frame=%r)\n"
                         % str(OUT_OF_RANGE_FRAME))
        env = dict(os.environ)
        env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
        env["QT_QPA_PLATFORM"] = "offscreen"
        env["MMDM_DATA_DIR"] = os.path.join(TMP, "script-entry-data")
        for name in INJECTIONS + ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_UI_LANG", "MMDM_UI_LANG_CLICKS"):
            env.pop(name, None)
        proc = subprocess.run([environment.exe, "python", "--script", script,
                               "--model", MODEL, "--motion", MOTION],
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=900, cwd=ROOT, env=env)
        print("[T127] the script entry with an escaped refusal -> rc=%d" % proc.returncode)
        self.assertEqual(proc.returncode, REFUSED_CODE,
                         "an uncaught refusal out of a script left this process with rc=%d (the refusal's"
                         " code is %d; 1 would say 'the script crashed on its own'):\n%s"
                         % (proc.returncode, REFUSED_CODE, fold(proc.stdout + proc.stderr)))
        self.assertIn(str(OUT_OF_RANGE_FRAME), proc.stdout + proc.stderr,
                      "the refusal that ended this run does not name the frame it judged:\n%s"
                      % fold(proc.stdout + proc.stderr))


class TheCounterProofTest(unittest.TestCase):
    """两条反证：让产品自己把那一格折掉 / 让它冒充拒绝 ⇒ 上面那两条判据必须红并点名。"""

    def refusal_reading(self, port):
        open_a_session(port)
        return run_operator(port, "set_frame", {"frame": str(OUT_OF_RANGE_FRAME)}), \
            str(OUT_OF_RANGE_FRAME)

    def judged_no_reading(self, port):
        return run_operator(port, JUDGED_NO_OPERATOR, JUDGED_NO_PARAMS, context="execute")

    def test_dropping_the_cell_turns_the_refusal_red_and_names_it(self):
        port = Port(label="t127-drop", env={INJECTION: DROP})
        try:
            answer, needle = self.refusal_reading(port)
            print("[T127] $%s=%s -> %s" % (INJECTION, DROP, fold(json.dumps(answer), 500)))
            problems = refused_problems("the refusal ($%s=%s)" % (INJECTION, DROP), answer, needle)
            self.assertTrue(problems, "folding the answer's refusal cell away (the shape before this"
                                      " ticket) left the criterion green => it cannot tell the two"
                                      " buckets apart")
            joined = "\n".join(problems)
            self.assertIn(REFUSED, joined,
                          "when it goes red it has to name the cell that is missing: %s" % joined)
            self.assertIn(EXIT_CODE, joined,
                          "when it goes red it has to name the code it got: %s" % joined)
            #   同一个开关下另一档仍然是绿的：它只改了那一格。
            self.assertEqual(judged_no_problems("the judgement ($%s=%s)" % (INJECTION, DROP),
                                                self.judged_no_reading(port)), [], "\n")
        finally:
            port.close()

    def test_forcing_a_judgement_to_be_a_refusal_turns_that_check_red_and_names_it(self):
        port = Port(label="t127-force", env={INJECTION: FORCE})
        try:
            answer = self.judged_no_reading(port)
            print("[T127] $%s=%s -> %s" % (INJECTION, FORCE, fold(json.dumps(answer), 500)))
            problems = judged_no_problems("the judgement ($%s=%s)" % (INJECTION, FORCE), answer)
            self.assertTrue(problems, "a run that judged no, injected as a refusal, left the criterion"
                                      " green => 'it ran and judged no' and 'nothing was done' have become"
                                      " one bucket")
            joined = "\n".join(problems)
            self.assertIn(REFUSED, joined,
                          "when it goes red it has to name the cell that changed: %s" % joined)
            self.assertIn(EXIT_CODE, joined,
                          "when it goes red it has to name the code it got: %s" % joined)
            #   同一个开关下另一档仍然是绿的：它只改了那一档。
            refused, needle = self.refusal_reading(port)
            self.assertEqual(refused_problems("the refusal ($%s=%s)" % (INJECTION, FORCE), refused,
                                              needle), [], "\n")
        finally:
            port.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
