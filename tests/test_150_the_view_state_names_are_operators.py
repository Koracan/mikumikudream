#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""看的方式长出了算子名（票 08）：名字与参数表报得出来、经端口与窗口那条路同码同句、而且它们不是编辑。

判四件事，四件都是外部行为（机读出口 / 答案的结构化读数 / 盘上产物 / 退出码），不读源码、不判措辞：

一、机读出口（--api-json，读两份：没有窗口那一版 + 有窗口那一版）报得出 move_camera /
    toggle_panel / set_language，而且每一条的参数表逐格对得上：参数名 / 收到的类型 / 必不必要 /
    闭集那几格 / 哪条路履行它，以及这一条自己的路与它要的那几位上下文。期望值是这一票的口径（人写
    在这份文件里），不是被测实现自己报的 —— 出口里少一格、多一格、闭集里少一个名字都红并点名那一格。

二、同一个请求两条路同码同句：一台离屏窗口上，同一条请求经控制端口（run_operator 那一面）
    与经同一个进程里的 Python 出口（mmdm.invoke_operator）各问一次 —— 退出码相同、那一句话
    逐字相同。给不出来的那八种各问一遍（什么都没给 / 缺数值参数 / 缺手势 / 闭集外 / 手势与参数不搭 /
    滚 0 格），于是"同一件拒绝在两个前端上是一句话"是可读的。

三、真的做出来了：经端口做完之后这一跑自己的读数跟着动。语言那一条读答案数据那一半里的
    language / before（连问两次，第二次的 before 就是第一次的结果）；面板那一条连问两次
    toggle_panel(panel=panels)，两次的结论不同（真的一次开关），而两次都是 rc=0；相机那两条
    手势各自 rc=0，而 state 那几格一个都不动（见第四条）。

四、不进撤销栈、不动存盘点、不进工程文件：装上模型 -> 存一次工程 -> 读 state -> 经端口把三件事
    各做一遍 -> 再读 state：撤销栈深度 / 撤销游标 / 存盘点（dirty）逐格相同；再存一次工程，
    两份工程文件逐字节相同（sha256）。

射程（这条绿覆盖什么，不覆盖什么）：

它覆盖"这三条算子在这一版程序里存在、形状如这里写的、两条路给出同一个答复"，以及"做它们不动
编辑数据与工程文件"。三次真的做出来的读数都取自这一跑自己的答案（data）与盘上的字节。窗口里那条路
（菜单项 / 视口里那几下鼠标 / 窗口探针那条 op 串）真的走了算子，由 tests/test_59 / test_66 /
test_126 的逐 op 读数判，而"这几条路落在算子上、并且那件事要一个窗口"由 tests/test_146 读产品
自报的那张算子表判，这几条判据不互相重复；窗口那条路上相机那几格
（[NAV] 的 gesture / dx / steps / clamp）只在窗口探针里读得到（会话那一侧没有相机这一格），所以
它们也留在那几族里。它不判措辞：第二条判的是两句话相等（不判那两句话是什么），第三条读的是格子。

成对交付（docs/agents/test-disciplines.md §1）：每一条正控旁边都有一条把坏东西喂进同一个判定函数
的反证（摘掉一个参数 / 改掉一个闭集取值 / 换掉一条路的退出码 / 换掉一句话），空表也是红。

# WINDOW-MODULE: 本模块起一次窗口进程（一台离屏窗口的控制端口）：三条算子里有一条只住在界面层那一半
#   （set_language），而"这一版有没有这条算子"是链接期的事实 —— 那一条只在链接了那一层的程序里问得到。
#   同一个进程还给出"端口那条路"与"Python 出口那条路"两份答复（同码同句那一半）。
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

import hashing                                    # noqa: E402 —— sha256 那一份实现（全仓只有这一份）
import tmp_root                                   # noqa: E402
from test_92_control_port import Port             # noqa: E402 —— 控制端口那条缝的客户端只有这一份
from api_json_support import operator_face        # noqa: E402 —— 机读出口那个取数口只有那一处
from test_124_session_actions_are_operators import gui_operators   # noqa: E402 —— 它自己那份窗口出口读数

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
TMP = tmp_root.tmp_dir("t150-view-state-operators")

#: 这一票落地的那三个名字，与它们的参数表（期望值：这一票的口径，不是被测实现自己报的）。
#: 每一行：(参数名, 类型, 必填, 闭集取值)。出口里少一个参数 / 多一个 / 类型不符 / 闭集不同都红。
PARAMETER_TABLES = {
    "move_camera": {
        "ways": ["invoke"],
        "context": ["window", "session"],
        "params": (
            ("gesture", "text", True, ["orbit", "pan", "zoom", "align"]),
            ("dx", "number", False, []),
            ("dy", "number", False, []),
            ("steps", "integer", False, []),
        ),
    },
    "toggle_panel": {
        "ways": ["invoke"],
        "context": ["window"],
        "params": (("panel", "text", True, ["viewport", "timeline", "panels", "console"]),),
    },
    "set_language": {
        "ways": ["invoke"],
        "context": ["window"],
        "params": (("language", "text", True, ["en", "zh"]),),
    },
}

#: 那条"哪条路履行这个参数"的格子：这一族四条参数都只在会话那条路上被履行。
ON_THE_SESSION_WAY = ["invoke"]

#: 窗口那一路必须先装上会话（相机那几格要有东西可看；工程文件那一半也要有一份会话）。
FIXTURE = ("open-model:" + MODEL,)


def fold(text, limit=700):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def sentence_of(text):
    """一份答复里"那一句话"：去掉人读那一行前面的 [OK] / [FAIL] 标记（标记不是那句话）。"""
    body = (text or "").strip()
    for mark in ("[OK] ", "[FAIL] ", "[WARN] ", "[INFO] "):
        if body.startswith(mark):
            return body[len(mark):]
    return body


def table_problems(faces, expected=None):
    """出口报的那三条算子对着上面那张参数表 -> [点名的行]（空 = 一致）。

    faces：{名字: 出口里那一行}（两份出口的并集）。一条名字**不在**里面也点名 —— 那是"这一版根本没有
    它"，与"有它但形状不对"分开说。
    """
    expected = PARAMETER_TABLES if expected is None else expected
    problems = []
    if not faces:
        return ["the operator face is EMPTY: every row below would be judged against nothing"]
    if not expected:
        problems.append("the expected table is EMPTY: this criterion judges nothing then")
    for name, want in sorted(expected.items()):
        row = faces.get(name)
        if row is None:
            problems.append("%s: the machine-readable exit does not report that operator at all (the rows"
                            " this criterion judges are %s)" % (name, ", ".join(sorted(expected))))
            continue
        ways = row.get("ways")
        if list(ways or []) != list(want["ways"]):
            problems.append("%s: it reports the ways %r (expected %r)" % (name, ways, want["ways"]))
        context = row.get("context_requirements")
        if list(context or []) != list(want["context"]):
            problems.append("%s: it reports the context requirements %r (expected %r)"
                            % (name, context, want["context"]))
        if row.get("writes_edit_data") is not False:
            problems.append("%s: it reports writes_edit_data=%r - a way of looking is not an edit"
                            % (name, row.get("writes_edit_data")))
        got = {}
        for param in row.get("params") or []:
            got[str(param.get("name"))] = param
        wanted_names = [item[0] for item in want["params"]]
        if sorted(got) != sorted(wanted_names):
            problems.append("%s: it reports the parameters %r (expected exactly %r)"
                            % (name, sorted(got), sorted(wanted_names)))
        for param_name, param_type, required, values in want["params"]:
            param = got.get(param_name)
            if param is None:
                continue
            if str(param.get("type")) != param_type:
                problems.append("%s.%s: it reports the type %r (expected %r)"
                                % (name, param_name, param.get("type"), param_type))
            if bool(param.get("required")) != required:
                problems.append("%s.%s: it reports required=%r (expected %r)"
                                % (name, param_name, param.get("required"), required))
            if list(param.get("values") or []) != list(values):
                problems.append("%s.%s: it reports the closed set %r (expected %r)"
                                % (name, param_name, param.get("values"), values))
            if list(param.get("ways") or []) != ON_THE_SESSION_WAY:
                problems.append("%s.%s: it reports the ways %r (expected %r)"
                                % (name, param_name, param.get("ways"), ON_THE_SESSION_WAY))
    return problems


def same_answer_problems(port_answer, script_answer, label):
    """同一个请求两条路的答复：退出码相同、那一句话逐字相同 -> [点名的行]（空 = 一致）。"""
    problems = []
    if not isinstance(port_answer, dict) or not isinstance(script_answer, dict):
        return ["%s: one of the two paths answered nothing at all (%r / %r)"
                % (label, type(port_answer).__name__, type(script_answer).__name__)]
    port_code = port_answer.get("exit_code")
    script_code = script_answer.get("exit_code")
    if port_code != script_code:
        problems.append("%s: the port answers exit code %r and the python export %r (the same request has to"
                        " land on the same code)" % (label, port_code, script_code))
    port_sentence = sentence_of(port_answer.get("refusal") or port_answer.get("text"))
    script_sentence = sentence_of(script_answer.get("refusal") or script_answer.get("text"))
    if not port_sentence or not script_sentence:
        problems.append("%s: one path says nothing (%r / %r)" % (label, port_sentence, script_sentence))
    elif port_sentence != script_sentence:
        problems.append("%s: the two paths say different things (%r vs %r)"
                        % (label, port_sentence, script_sentence))
    return problems


#: 同一个请求两条路各问一遍的那几条：至少一条"什么都没给"、一条缺数值参数、一条闭集外、
#: 一条手势与参数不搭、一条滚 0 格。三条算子各有分量。
SAME_ANSWER_ARMS = (
    ("move_camera (nothing given)", "move_camera", {}),
    ("move_camera (orbit without the pixel delta)", "move_camera", {"gesture": "orbit"}),
    ("move_camera (a gesture outside the closed set)", "move_camera", {"gesture": "spin", "dx": "1", "dy": "2"}),
    ("move_camera (align with a pixel delta)", "move_camera", {"gesture": "align", "dx": "1", "dy": "2"}),
    ("move_camera (zoom by zero notches)", "move_camera", {"gesture": "zoom", "steps": "0"}),
    ("toggle_panel (nothing given)", "toggle_panel", {}),
    ("toggle_panel (a panel outside the closed set)", "toggle_panel", {"panel": "everything"}),
    ("set_language (nothing given)", "set_language", {}),
    ("set_language (a language this build does not have)", "set_language", {"language": "fr"}),
)


class TheViewStateOperatorFaceTest(unittest.TestCase):
    """一、机读出口：三个名字与它们的参数表（两份出口的并集）。"""

    @classmethod
    def setUpClass(cls):
        cls.headless = operator_face()
        cls.windowed = {str(entry.get("name")): entry for entry in gui_operators()}
        cls.faces = dict(cls.headless)
        cls.faces.update(cls.windowed)
        print("[T150] the two exits report %d name(s) without a window layer and %d with one"
              % (len(cls.headless), len(cls.windowed)))

    def test_the_exit_reports_the_three_names(self):
        for name in PARAMETER_TABLES:
            with self.subTest(operator=name):
                self.assertIn(name, self.faces,
                              "the machine-readable exit does not report %s at all" % name)

    def test_every_parameter_table_is_the_one_this_ticket_promises(self):
        problems = table_problems(self.faces)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_dropped_parameter_type_or_value_is_red_and_named(self):
        """反证：同一份判定函数喂三种坏读数（摘一个参数 / 换一个类型 / 改一个闭集取值）⇒ 红并点名。"""
        dropped = json.loads(json.dumps(self.faces))
        dropped["move_camera"]["params"] = [item for item in dropped["move_camera"]["params"]
                                           if item.get("name") != "steps"]
        problems = table_problems(dropped)
        self.assertTrue(problems, "a dropped parameter went green")
        self.assertIn("move_camera", "\n".join(problems))
        self.assertIn("steps", "\n".join(problems))

        retyped = json.loads(json.dumps(self.faces))
        for item in retyped["move_camera"]["params"]:
            if item.get("name") == "dx":
                item["type"] = "text"
        problems = table_problems(retyped)
        self.assertTrue(problems, "a parameter that changed its type went green")
        self.assertIn("dx", "\n".join(problems))

        renamed = json.loads(json.dumps(self.faces))
        renamed["toggle_panel"]["params"][0]["values"] = ["viewport", "timeline", "panels"]
        problems = table_problems(renamed)
        self.assertTrue(problems, "a closed set that lost a value went green")
        self.assertIn("toggle_panel", "\n".join(problems))

    def test_an_empty_face_is_red(self):
        self.assertTrue(table_problems({}), "an empty operator face went green: then it judged nothing")
        self.assertTrue(table_problems(self.faces, {}), "an empty expected table went green")



def ask_the_port(port, name, params):
    """控制端口那条路（run_operator, context=invoke）。"""
    return port.ask_json({"op": "run_operator", "operator": name, "context": "invoke",
                          "params": dict(params)})


def ask_the_script(port, arms):
    """同一个进程里的 Python 出口那条路：**一条** run_script 把每一条都问一遍 -> {标签: 答复}。

    答复的**形状**与端口那条路对齐（exit_code / refused / text / refusal）：两种前端读的是同一份答案，
    所以"两条路同码同句"能按同一组格子比。
    """
    table = [[label, name, dict(params)] for label, name, params in arms]
    script = (
        "import json, mmdm\n"
        "ARMS = json.loads(%r)\n"
        "for label, name, params in ARMS:\n"
        "    try:\n"
        "        answer = mmdm.invoke_operator(name, **params)\n"
        "        print('ARM ' + label + ' :: 0 :: ' + json.dumps({'exit_code': 0, 'ok': True,"
        " 'text': (answer.get('log') or [''])[0]}))\n"
        "    except BaseException as exc:\n"
        "        code = getattr(exc, 'exit_code', None)\n"
        "        print('ARM ' + label + ' :: ' + json.dumps(code) + ' :: ' + json.dumps({'exit_code': code,"
        " 'refused': True, 'refusal': str(exc)}))\n"
        % json.dumps(table))
    answer = port.ask_json({"op": "run_script", "context": "invoke", "script": script})
    out = {}
    for line in (answer.get("text") or "").splitlines():
        if not line.startswith("ARM "):
            continue
        body = line[len("ARM "):]
        try:
            label, _code, payload = body.split(" :: ", 2)
        except ValueError:
            continue
        try:
            out[label] = json.loads(payload)
        except ValueError:
            out[label] = {"exit_code": None, "text": payload}
    return out


class TheSameRequestOnTwoPathsTest(unittest.TestCase):
    """二、同一个请求经控制端口与经同一个进程里的 Python 出口：退出码相同、那一句话逐字相同。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.port = Port(label="t150-offscreen")
        if cls.port.port is None:
            raise AssertionError("the offscreen window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        #   先装上一个模型：没有会话时那五条相机臂都会在框架那一条上被拦下（"要一个现成会话"），
        #   于是它们说的是同一件事 —— 那样这一族就判不出"参数缺失 / 闭集外 / 手势与参数不搭"各是什么。
        cls.loaded = ask_the_script(cls.port, (("open", "open_model", {"path": MODEL}),))
        cls.from_the_port = dict((label, ask_the_port(cls.port, name, params))
                                 for label, name, params in SAME_ANSWER_ARMS)
        cls.from_the_script = ask_the_script(cls.port, SAME_ANSWER_ARMS)
        cls.port.close()
        for label, answer in sorted(cls.from_the_port.items()):
            print("[T150] %s -> rc=%r %s" % (label, answer.get("exit_code"),
                                             fold(answer.get("refusal") or answer.get("text"), 160)))

    def test_the_session_was_really_there(self):
        state = (self.from_the_port.get(SAME_ANSWER_ARMS[0][0]) or {}).get("state") or {}
        self.assertIs(state.get("has_model"), True,
                      "the fixture model never got loaded, so the refusals below would all be the same"
                      " 'there is no session' one: %s" % fold(json.dumps(self.loaded)))

    def test_every_arm_answered_on_both_paths(self):
        self.assertEqual(sorted(self.from_the_port), sorted(label for label, _n, _p in SAME_ANSWER_ARMS))
        self.assertEqual(sorted(self.from_the_script), sorted(label for label, _n, _p in SAME_ANSWER_ARMS),
                         "the python export path answered %d of the %d arms"
                         % (len(self.from_the_script), len(SAME_ANSWER_ARMS)))

    def test_the_two_paths_land_on_the_same_code_and_the_same_sentence(self):
        for label, _name, _params in SAME_ANSWER_ARMS:
            with self.subTest(arm=label):
                problems = same_answer_problems(self.from_the_port.get(label),
                                                self.from_the_script.get(label), label)
                self.assertEqual(problems, [], "\n".join(problems))

    def test_every_one_of_them_is_a_named_refusal_and_nothing_was_done(self):
        """这几条都是给不出来的那几种：两条路都必须是拒绝（rc=2），而不是一次静默的半成功。"""
        for label, _name, _params in SAME_ANSWER_ARMS:
            with self.subTest(arm=label):
                answer = self.from_the_port.get(label) or {}
                self.assertEqual(answer.get("exit_code"), 2,
                                 "%s answered rc=%r (a refusal is exit code 2): %s"
                                 % (label, answer.get("exit_code"), fold(json.dumps(answer))))
                self.assertIs(answer.get("refused"), True, fold(json.dumps(answer)))

    def test_a_different_code_or_a_different_sentence_is_red_and_named(self):
        """反证：同一份判定函数喂三种坏读数（换码 / 换一句话 / 一条路什么都没答）⇒ 红并点名那一臂。"""
        label, _name, _params = SAME_ANSWER_ARMS[0]
        port_answer = self.from_the_port[label]
        script_answer = self.from_the_script[label]
        renumbered = dict(script_answer)
        renumbered["exit_code"] = 1
        problems = same_answer_problems(port_answer, renumbered, label)
        self.assertTrue(problems, "a different exit code on the two paths went green")
        self.assertIn(label, "\n".join(problems))
        reworded = dict(script_answer)
        reworded["refusal"] = str(script_answer.get("refusal") or "") + " (and another word)"
        problems = same_answer_problems(port_answer, reworded, label)
        self.assertTrue(problems, "two different sentences went green")
        self.assertIn(label, "\n".join(problems))
        problems = same_answer_problems(port_answer, {}, label)
        self.assertTrue(problems, "a path that answered nothing went green")
        self.assertIn(label, "\n".join(problems))
        self.assertEqual(same_answer_problems(port_answer, script_answer, label), [],
                         "the control arm is red to begin with")


class TheThreeThingsReallyHappenTest(unittest.TestCase):
    """三 + 四：经端口做完之后读数跟着动；而它们不动撤销栈、不动存盘点、不进工程文件。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.before_file = os.path.join(TMP, "before.project.json")
        cls.after_file = os.path.join(TMP, "after.project.json")
        for path in (cls.before_file, cls.after_file):
            if os.path.isfile(path):
                os.remove(path)
        cls.port = Port(label="t150-doing")
        if cls.port.port is None:
            raise AssertionError("the offscreen window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        #   装上一个模型、存一次工程：从这里开始"存盘点"与"工程文件"都是可读的事实。
        cls.loaded = ask_the_script(cls.port, (
            ("open", "open_model", {"path": MODEL}),
            ("save before", "save_project", {"path": cls.before_file}),
        ))
        cls.state_before = ask_the_port(cls.port, "state", {})
        #   三件事经控制端口各做一遍（面板那一条连问两次：一次收起、一次放出）。
        cls.camera = ask_the_port(cls.port, "move_camera", {"gesture": "orbit", "dx": "40", "dy": "-20"})
        cls.panels_hide = ask_the_port(cls.port, "toggle_panel", {"panel": "panels"})
        cls.panels_show = ask_the_port(cls.port, "toggle_panel", {"panel": "panels"})
        #   语言那一条：先点名一种、再点名另一种（这一跑开局是哪一种语言不由这条判据假定），
        #   于是"第二次的 before 是第一次的结果"是一格可读的事实。
        cls.language_en = ask_the_port(cls.port, "set_language", {"language": "en"})
        cls.language_zh = ask_the_port(cls.port, "set_language", {"language": "zh"})
        cls.state_after = ask_the_port(cls.port, "state", {})
        cls.saved = ask_the_script(cls.port, (("save after", "save_project", {"path": cls.after_file}),))
        cls.port.close()
        print("[T150] the three answers: camera=%r panels=%r/%r language=%r"
              % (cls.camera.get("exit_code"), cls.panels_hide.get("exit_code"),
                 cls.panels_show.get("exit_code"), cls.language_zh.get("exit_code")))

    # ---- 三、真的做出来了（读数 = 答案里那一格 + 盘上那份字节）----

    def test_the_session_was_really_there(self):
        #   空转的防线：没有会话时三条算子都会按名拒绝，那时"它们没改会话"什么都判不出来。
        before = self.state_before.get("state") or {}
        self.assertIs(before.get("has_model"), True,
                      "the fixture model never got loaded, so every arm below spins on nothing: %s"
                      % fold(json.dumps(before)))
        self.assertFalse(before.get("dirty"), "the session is dirty right after a save: %s"
                         % fold(json.dumps(before)))

    def test_the_camera_panel_and_language_requests_ran(self):
        for label, answer in (("move_camera", self.camera), ("toggle_panel", self.panels_hide),
                              ("toggle_panel again", self.panels_show), ("set_language", self.language_en),
                              ("set_language again", self.language_zh)):
            with self.subTest(arm=label):
                self.assertEqual(answer.get("exit_code"), 0,
                                 "%s was refused through the port: %s"
                                 % (label, fold(json.dumps(answer))))

    def test_the_language_cell_moved_and_stayed_moved(self):
        """语言那一格：答案的数据那一半里 `language` / `before`（问两种语言，后一次的 before 是前一次的结果）。"""
        first = (self.language_en.get("data") or {})
        second = (self.language_zh.get("data") or {})
        self.assertEqual(first.get("language"), "en", fold(json.dumps(first)))
        self.assertEqual(second.get("language"), "zh", fold(json.dumps(second)))
        self.assertEqual(second.get("before"), "en",
                         "the second request did not find the window in the language the first one put it in: %s"
                         % fold(json.dumps(second)))
        self.assertIs(second.get("changed"), True, fold(json.dumps(second)))

    def test_the_panel_toggle_is_a_real_toggle(self):
        """面板显隐：连问两次，两次的结论不同（一次收起、一次放出）—— 同一句话说明它没动。"""
        hide = sentence_of(self.panels_hide.get("text"))
        show = sentence_of(self.panels_show.get("text"))
        self.assertTrue(hide and show, "one of the two answers says nothing: %r / %r" % (hide, show))
        self.assertNotEqual(hide, show,
                            "two toggles of the same panel answered the same thing, so the cell never moved: %r"
                            % hide)

    # ---- 四、不是编辑：撤销栈 / 存盘点 / 工程文件 ----

    def test_the_undo_stack_and_the_save_point_did_not_move(self):
        before = self.state_before.get("state") or {}
        after = self.state_after.get("state") or {}
        for cell in ("undo_depth", "undo_cursor", "dirty", "project_path", "has_model", "frame"):
            with self.subTest(cell=cell):
                self.assertEqual(after.get(cell), before.get(cell),
                                 "the cell %s moved from %r to %r: a way of looking is not an edit"
                                 % (cell, before.get(cell), after.get(cell)))
        self.assertEqual(after.get("undo_depth"), 0,
                         "the undo stack holds %r entry/entries after three ways of looking: %s"
                         % (after.get("undo_depth"), fold(json.dumps(after))))

    def test_the_project_file_is_byte_identical_before_and_after(self):
        self.assertTrue(os.path.isfile(self.before_file), fold(json.dumps(self.loaded)))
        self.assertTrue(os.path.isfile(self.after_file), fold(json.dumps(self.saved)))
        self.assertEqual(hashing.sha256_file(self.before_file), hashing.sha256_file(self.after_file),
                         "the project file written after a camera move / a panel toggle / a language switch"
                         " is not the same one: one of them got into the project file (%s vs %s)"
                         % (self.before_file, self.after_file))


if __name__ == "__main__":
    unittest.main(verbosity=2)
