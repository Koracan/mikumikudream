#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""看的方式长出了算子名（票 08）：名字与参数表报得出来、经端口与窗口那条路同码同句、而且它们不是编辑。

开关说出目标（票 a-switch-says-which-way 01）：面板那一条是 switch_panel(panel, on)，参数表里 on 也是必选的。
它判的是"请求的目标真的兑现了"（那一格停在目标上，同一个目标再要一次也不动它）与"坏输入被拒"（闭集外的面板名、
缺 on 各是一次具名拒绝，四格一格不动）。翻面（按一次开、再按一次关）不在算子上，在菜单那一行：同一条动作连按
两次，它落的算子每一次都只说出目标。

票 09 退场一条：「三种看法之后撤销栈是空的（0 条）」。它原来判的是"三种看法一条也没往栈里加"，但用的是绝对数，而绝对数建立在"开场不往撤销栈里记东西"上；今天开场自己就落一条（装模型是一次可撤销的追加）。同一件事实由同一条用例里"before / after 两格必须相同"判。重新立的条件：开场那几次调用重新变成不留撤销项的装载，或产品自报"这一次调用有没有动撤销栈"。

判四件事，四件都是外部行为（机读出口 / 答案的结构化读数 / 盘上产物 / 退出码），不读源码、不判措辞：

一、机读出口（--api-json，读两份：没有窗口那一版 + 有窗口那一版）报得出 move_view /
    switch_panel / set_language，而且每一条的参数表逐格对得上：参数名 / 收到的类型 / 必不必要 /
    闭集那几格 / 哪条路履行它，以及这一条自己的路与它要的那几位上下文。期望值是这一票的口径（人写
    在这份文件里），不是被测实现自己报的 —— 出口里少一格、多一格、闭集里少一个名字都红并点名那一格。

二、给不出来的那八种各问一遍（什么都没给 / 缺数值参数 / 缺手势 / 闭集外 / 手势与参数不搭 /
    滚 0 格）：每一条都是一次具名拒绝，退出码 2，而且拒绝那一句话不是空的。

三、真的做出来了：经端口做完之后这一跑自己的读数跟着动。语言那一条读答案数据那一半里的
    language / before（连问两次，第二次的 before 就是第一次的结果）；面板那一条读它自己那句话里的
    那四格（view 'panels' -> off ... viewport=on timeline=on panels=off console=off）：off 之后是 off，
    再说一遍 off 还是 off，on 之后是 on；相机那两条手势各自 rc=0，而 state 那几格一个都不动（见第四条）。

四、不进撤销栈、不动存盘点、不进工程文件：装上模型 -> 存一次工程 -> 读 state -> 经端口把三件事
    各做一遍 -> 再读 state：撤销栈深度 / 撤销游标 / 存盘点（dirty）逐格相同；再存一次工程，
    两份工程文件逐字节相同（sha256）。

射程（这条绿覆盖什么，不覆盖什么）：

它覆盖"这三条算子在这一版程序里存在、形状如这里写的、两条路给出同一个答复"，以及"做它们不动
编辑数据与工程文件"。三次真的做出来的读数都取自这一跑自己的答案（data）与盘上的字节。窗口里那条路
（菜单项 / 视口里那几下鼠标 / 窗口探针那条 op 串）真的走了算子，由 tests/test_59 / test_66 /
test_126 的逐 op 读数判，"这几条路落在算子上"由 tests/test_146 读产品
自报的那张算子表判，这几条判据不互相重复；窗口那条路上相机那几格
（[NAV] 的 gesture / dx / steps）只在窗口探针里读得到（会话那一侧没有相机这一格），所以
它们也留在那几族里。它不判措辞：第二条判的是两句话相等（不判那两句话是什么），第三条读的是格子。

成对交付（docs/agents/test-disciplines.md §1）：每一条正控旁边都有一条把坏东西喂进同一个判定函数
的反证（摘掉一个参数 / 改掉一个闭集取值 / 换掉一条路的退出码 / 换掉一句话），空表也是红。

# WINDOW-MODULE: 本模块起一次窗口进程（一台离屏窗口的控制端口）：三条算子里有一条只住在界面层那一半
#   （set_language），而"这一版有没有这条算子"是链接期的事实 —— 那一条只在链接了那一层的程序里问得到。
#   三条算子都经同一条模块入口问（脚本自己点名那一条）。
票 18 削过：三条把摘掉一个参数、换一个类型、改一个闭集取值、换码、换一句话的合成读数喂回判定函数的反证，靠弄坏内部写法才红（裁定 A），坏法记成票面一次注入。重新立的条件：出口里出现一格「这张参数表是哪一版声明的」。
"""
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import hashing                                    # noqa: E402 —— sha256 那一份实现（全仓只有这一份）
import tmp_root                                   # noqa: E402
from control_port_support import run_code          # noqa: E402
from test_92_control_port import Port             # noqa: E402 —— 控制端口那条缝的客户端只有这一份
from door_support import door                     # noqa: E402 —— 开场那几次调用的顺序只有那一处
from api_json_support import operator_face        # noqa: E402 —— 机读出口那个取数口只有那一处
from test_124_session_actions_are_operators import gui_operators   # noqa: E402 —— 它自己那份窗口出口读数

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
TMP = tmp_root.tmp_dir("t150-view-state-operators")

#: 这一票落地的那三个名字，与它们的参数表（期望值：这一票的口径，不是被测实现自己报的）。
#: 每一行：(参数名, 类型, 必填, 闭集取值)。出口里少一个参数 / 多一个 / 类型不符 / 闭集不同都红。
PARAMETER_TABLES = {
    "move_view": {
        "params": (
            ("gesture", "text", True, ["orbit", "pan", "zoom"]),
            ("dx", "number", False, []),
            ("dy", "number", False, []),
            ("steps", "integer", False, []),
        ),
    },
    "switch_panel": {
        "params": (
            ("panel", "text", True, ["viewport", "timeline", "panels", "console"]),
            ("on", "switch", True, []),
        ),
    },
    "set_language": {
        "params": (("language", "text", True, ["en", "zh"]),),
    },
}

#: 窗口那一路必须先装上会话（相机那几格要有东西可看；工程文件那一半也要有一份会话）。
FIXTURE = ("open-model:" + MODEL,)


def fold(text, limit=700):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


PANELS = ("viewport", "timeline", "panels", "console")


def panel_cells(text):
    """产品自己那句话里的那四格：{'viewport': 'on', 'timeline': 'on', ...}（空 = 那句话没报这一族）。"""
    return dict(re.findall(r"\b(%s)=(on|off)\b" % "|".join(PANELS), text or ""))


def a_changed_cell(text, panel):
    """把那一格改坏：反证用的读数就从这里来（改的是读数，不是产品）。"""
    return re.sub(r"\b%s=(on|off)\b" % panel,
                  lambda match: "%s=%s" % (panel, "off" if match.group(1) == "on" else "on"), text or "")


def panel_problems(label, answer, panel, target):
    """一条 switch_panel 的答复：它说那个面板现在就是 target（请求的目标兑现了）。"""
    if answer.get("exit_code") != 0:
        return ["%s: switch_panel was refused (rc=%r): %s"
                % (label, answer.get("exit_code"), fold(json.dumps(answer)))]
    cells = panel_cells(answer.get("text"))
    if not cells:
        return ["%s: the answer says nothing about the four panel cells: %r" % (label, fold(answer.get("text")))]
    problems = []
    missing = [name for name in PANELS if name not in cells]
    if missing:
        problems.append("%s: the answer names no cell for %s (the four are %s): %r"
                        % (label, missing, list(PANELS), fold(answer.get("text"))))
    if cells.get(panel) != target:
        problems.append("%s: the panel %r is reported as %r and this run asked for %r: %r"
                        % (label, panel, cells.get(panel), target, fold(answer.get("text"))))
    return problems


def physics_problems(label, answer, wanted_on):
    """一条 switch_physics 的答复：它说出这次的目标（on / off），不是这次变了多少。"""
    if answer.get("exit_code") != 0:
        return ["%s: switch_physics was refused (rc=%r): %s"
                % (label, answer.get("exit_code"), fold(json.dumps(answer)))]
    match = re.search(r"\bon=(on|off)\b", answer.get("text") or "")
    if match is None:
        return ["%s: the answer names no target at all (on=on / on=off): %r"
                % (label, fold(answer.get("text")))]
    if (match.group(1) == "on") != wanted_on:
        return ["%s: the answer names the target %r and this run asked for %r"
                % (label, match.group(1), "on" if wanted_on else "off")]
    return []


def refusal_problems(bad_name, answer):
    """坏名字的那一次：rc=2、标记成拒绝、而且那句话里真的点名叫了那个坏名字。"""
    problems = []
    if answer.get("exit_code") != 2:
        problems.append("switch_panel(panel=%r) answered rc=%r (a refusal is exit code 2): %s"
                        % (bad_name, answer.get("exit_code"), fold(json.dumps(answer))))
    if answer.get("refused") is not True:
        problems.append("the answer is not marked as a refusal: %s" % fold(json.dumps(answer)))
    if bad_name not in (answer.get("text") or ""):
        problems.append("the refusal does not name %r at all: %r" % (bad_name, fold(answer.get("text"))))
    return problems


def row_flip_problems(action, answers, cell, targets):
    """一条 View 菜单行按两次那两句话：第一次说 off、第二次说 on，而且每句话都只说出目标。"""
    problems = []
    if len(answers) != len(targets):
        return ["%s: this run pressed the row %d time(s) and the criterion needs %d reading(s)"
                % (action, len(answers), len(targets))]
    for index, (answer, target) in enumerate(zip(answers, targets)):
        label = "%s press %d" % (action, index + 1)
        if answer.get("exit_code") != 0:
            problems.append("%s was refused: %s" % (label, fold(json.dumps(answer))))
            continue
        if cell == "on":
            problems.extend(physics_problems(label, answer, target == "on"))
        else:
            problems.extend(panel_problems(label, answer, cell, target))
    return problems


def panel_refusal_problems(bad_name, refusal, before_text, after_text):
    """坏名字那一次前后四格逐格相同；判据喂哪一份读数，红绿就跟着它走。"""
    problems = refusal_problems(bad_name, refusal)
    before = panel_cells(before_text)
    after = panel_cells(after_text)
    if not before or not after:
        problems.append("the four panel cells could not be read around the refusal (%r / %r)" % (before, after))
    elif before != after:
        problems.append("the refused call moved a panel cell: %r -> %r" % (before, after))
    return problems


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
    return problems


#: 同一个请求两条路各问一遍的那几条：至少一条"什么都没给"、一条缺数值参数、一条闭集外、
#: 一条手势与参数不搭、一条滚 0 格。三条算子各有分量。
SAME_ANSWER_ARMS = (
    ("move_view (nothing given)", "move_view", {}),
    ("move_view (orbit without the pixel delta)", "move_view", {"gesture": "orbit"}),
    ("move_view (a gesture outside the closed set)", "move_view", {"gesture": "spin", "dx": "1", "dy": "2"}),
    ("move_view (zoom with a pixel delta)", "move_view", {"gesture": "zoom", "dx": "1", "dy": "2"}),
    ("move_view (zoom by zero notches)", "move_view", {"gesture": "zoom", "steps": "0"}),
    ("switch_panel (nothing given)", "switch_panel", {}),
    ("switch_panel (a panel outside the closed set)", "switch_panel", {"panel": "everything", "on": "on"}),
    ("switch_panel (the target not named)", "switch_panel", {"panel": "panels"}),
    ("set_language (nothing given)", "set_language", {}),
    ("set_language (a language this build does not have)", "set_language", {"language": "fr"}),
)


def entry_answer(port, name, params=None, entry="invoke_operator", with_state=False):
    """One module entry named once by the script; the cells below are what that script saw."""
    code = ("try:\n"
            "    result['answer'] = mmdm.%s(%r, **%r)\n"
            "except Exception as exc:\n"
            "    result['error'] = type(exc).__name__\n"
            "    result['exit_code'] = getattr(exc, 'exit_code', 1)\n"
            "    result['text'] = str(exc)\n" % (entry, name, dict(params or {})))
    if with_state:
        code += "result['state'] = mmdm.invoke_operator('state')['data']\n"
    seen = (run_code(port.port, "import mmdm\n" + code) or {}).get("result") or {}
    if "answer" in seen:
        log = seen["answer"].get("log") or []
        return {"ok": True, "exit_code": 0, "refused": False, "log": log,
                "text": "\n".join(str(line) for line in log), "data": seen["answer"].get("data"),
                "state": seen.get("state") or {}}
    return {"ok": False, "exit_code": seen.get("exit_code"), "refused": seen.get("exit_code") == 2,
            "error": seen.get("error"), "log": [], "text": str(seen.get("text") or ""),
            "state": seen.get("state") or {}}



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



def ask_the_port(port, name, params):
    """One module entry, named by the script that runs on this window's session."""
    return entry_answer(port, name, params)


def ask_each(port, arms):
    return dict((label, ask_the_port(port, name, params)) for label, name, params in arms)


class TheRefusalsAreAllNamedTest(unittest.TestCase):
    """二、给不出来的那几种：每一条都是一次具名拒绝（rc=2），而不是一次静默的半成功。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.port = Port(label="t150-offscreen")
        if cls.port.port is None:
            raise AssertionError("the offscreen window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        #   先装上一个模型：没有会话时那五条相机臂都会在框架那一条上被拦下（"要一个现成会话"），
        #   于是它们说的是同一件事 —— 那样这一族就判不出"参数缺失 / 闭集外 / 手势与参数不搭"各是什么。
        cls.loaded = [ask_the_port(cls.port, name, params) for name, params in door(MODEL)]
        cls.answers = ask_each(cls.port, SAME_ANSWER_ARMS)
        cls.state = ask_the_port(cls.port, "state", {})
        cls.port.close()
        for label, answer in sorted(cls.answers.items()):
            print("[T150] %s -> rc=%r %s" % (label, answer.get("exit_code"),
                                             fold(answer.get("text"), 160)))

    def test_the_session_was_really_there(self):
        state = self.state.get("data") or {}
        self.assertIs(state.get("has_model"), True,
                      "the fixture model never got loaded, so the refusals below would all be the same"
                      " 'there is no session' one: %s" % fold(json.dumps(self.loaded)))

    def test_every_arm_answered(self):
        self.assertEqual(sorted(self.answers), sorted(label for label, _n, _p in SAME_ANSWER_ARMS))

    def test_every_one_of_them_is_a_named_refusal_and_nothing_was_done(self):
        for label, _name, _params in SAME_ANSWER_ARMS:
            with self.subTest(arm=label):
                answer = self.answers.get(label) or {}
                self.assertEqual(answer.get("exit_code"), 2,
                                 "%s answered rc=%r (a refusal is exit code 2): %s"
                                 % (label, answer.get("exit_code"), fold(json.dumps(answer))))
                self.assertIs(answer.get("refused"), True, fold(json.dumps(answer)))
                self.assertTrue(str(answer.get("text") or "").strip(),
                                "%s: the refusal says nothing at all" % label)
                self.assertNotIn("answer", answer,
                                 "%s: a refusal handed a data half over: %r" % (label, sorted(answer)))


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
        cls.loaded = [ask_the_port(cls.port, name, params) for name, params in door(MODEL)]
        cls.loaded.append(ask_the_port(cls.port, "save_project", {"path": cls.before_file}))
        cls.state_before = ask_the_port(cls.port, "state", {})
        #   三件事经控制端口各做一遍（面板那一条点名两次 off、两次 on：目标说出来之后重复不算错）。
        cls.camera = ask_the_port(cls.port, "move_view", {"gesture": "orbit", "dx": "40", "dy": "-20"})
        cls.panels_off = ask_the_port(cls.port, "switch_panel", {"panel": "panels", "on": "off"})
        cls.panels_off_again = ask_the_port(cls.port, "switch_panel", {"panel": "panels", "on": "off"})
        cls.panels_on = ask_the_port(cls.port, "switch_panel", {"panel": "panels", "on": "on"})
        cls.panels_on_again = ask_the_port(cls.port, "switch_panel", {"panel": "panels", "on": "on"})
        #   四格的一次点名（什么都没改的那一次）：坏名字前后各问一次，两句话里的四格必须逐格相同。
        cls.cells_before_the_refusal = ask_the_port(cls.port, "switch_panel", {"panel": "viewport", "on": "on"})
        cls.bad_panel = ask_the_port(cls.port, "switch_panel", {"panel": "everything", "on": "on"})
        cls.cells_after_the_refusal = ask_the_port(cls.port, "switch_panel", {"panel": "viewport", "on": "on"})
        #   语言那一条：先点名一种、再点名另一种（这一跑开局是哪一种语言不由这条判据假定），
        #   于是"第二次的 before 是第一次的结果"是一格可读的事实。
        cls.language_en = ask_the_port(cls.port, "set_language", {"language": "en"})
        cls.language_zh = ask_the_port(cls.port, "set_language", {"language": "zh"})
        cls.state_after = ask_the_port(cls.port, "state", {})
        cls.saved = ask_the_port(cls.port, "save_project", {"path": cls.after_file})
        #   翻面住在菜单那一行：同一条动作各按两次，按一次关、再按一次开（存盘之后按，这一跑的字节不受它影响）。
        cls.panel_row = [ask_the_port(cls.port, "trigger_action", {"action": "mmdm_action_view_panels"})
                         for _ in range(2)]
        cls.physics_row = [ask_the_port(cls.port, "trigger_action", {"action": "mmdm_action_view_physics"})
                           for _ in range(2)]
        cls.port.close()
        print("[T150] the answers: camera=%r panels=%r/%r/%r/%r bad_panel=%r rows=%r/%r language=%r"
              % (cls.camera.get("exit_code"), cls.panels_off.get("exit_code"),
                 cls.panels_off_again.get("exit_code"), cls.panels_on.get("exit_code"),
                 cls.panels_on_again.get("exit_code"), cls.bad_panel.get("exit_code"),
                 [answer.get("exit_code") for answer in cls.panel_row],
                 [answer.get("exit_code") for answer in cls.physics_row], cls.language_zh.get("exit_code")))

    # ---- 三、真的做出来了（读数 = 答案里那一格 + 盘上那份字节）----

    def test_the_session_was_really_there(self):
        #   空转的防线：没有会话时三条算子都会按名拒绝，那时"它们没改会话"什么都判不出来。
        before = self.state_before.get("data") or {}
        self.assertIs(before.get("has_model"), True,
                      "the fixture model never got loaded, so every arm below spins on nothing: %s"
                      % fold(json.dumps(before)))
        self.assertFalse(before.get("dirty"), "the session is dirty right after a save: %s"
                         % fold(json.dumps(before)))

    def test_the_camera_panel_and_language_requests_ran(self):
        for label, answer in (("move_view", self.camera), ("switch_panel off", self.panels_off),
                              ("switch_panel off again", self.panels_off_again),
                              ("switch_panel on", self.panels_on), ("switch_panel on again", self.panels_on_again),
                              ("set_language", self.language_en), ("set_language again", self.language_zh)):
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

    def test_the_panel_lands_where_the_target_says(self):
        """面板那一格停在点上：off 之后是 off（再说一次 off 还是 off），on 之后是 on。"""
        problems = []
        for label, answer, target in (("off", self.panels_off, "off"),
                                      ("off again", self.panels_off_again, "off"),
                                      ("on", self.panels_on, "on"),
                                      ("on again", self.panels_on_again, "on")):
            problems.extend(panel_problems(label, answer, "panels", target))
        #   反证：把真实读数里的那一格改坏（off 那一句改成 on），同一个判定函数必须叫。
        doctored = a_changed_cell(self.panels_off.get("text"), "panels")
        self.assertNotEqual(doctored, self.panels_off.get("text"),
                            "the counter-proof could not even be built: the off answer names no panels cell: %r"
                            % fold(self.panels_off.get("text")))
        red = panel_problems("off (a reading whose cell was changed)", dict(self.panels_off, text=doctored),
                             "panels", "off")
        print("[T150-red] panels cell changed -> %r" % (red,))
        self.assertTrue(red, "the criterion stayed green on a reading whose panels cell was changed to on")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_panel_name_outside_the_closed_set_is_refused_and_no_cell_moves(self):
        """坏名字：具名拒绝（rc=2）、点名叫了那个坏名字，而且四格逐格不动。"""
        before = self.cells_before_the_refusal.get("text")
        after = self.cells_after_the_refusal.get("text")
        problems = panel_refusal_problems("everything", self.bad_panel, before, after)
        moved = a_changed_cell(after, "panels")
        self.assertNotEqual(moved, after, "the counter-proof could not even be built: %r" % fold(after))
        wounds = (("a cell moved", self.bad_panel, before, moved, "everything"),
                  ("the exit code read as ran", dict(self.bad_panel, exit_code=0), before, after, "everything"),
                  ("the refusal read as naming another panel", self.bad_panel, before, after, "something-else"))
        for label, refusal, before_text, after_text, bad_name in wounds:
            with self.subTest(doctored=label):
                red = panel_refusal_problems(bad_name, refusal, before_text, after_text)
                print("[T150-red] %s -> %r" % (label, red))
                self.assertTrue(red, "the criterion stayed green on a reading whose %s was changed" % label)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_view_menu_row_flips_both_ways_and_the_operator_only_says_the_target(self):
        """菜单那一行是翻面：按一次换到另一面、再按一次换回来，而它落的算子每一次都只说出目标。"""
        problems = []
        #   第一次按下的目标跟着那一格此刻的读数走（这一跑开局是哪一面不由这条判据假定）。
        opening = {"panels": panel_cells(self.cells_after_the_refusal.get("text")).get("panels"),
                   "on": "on" if (self.state_after.get("data") or {}).get("physics") else "off"}
        rows = (("mmdm_action_view_panels", self.panel_row, "panels"),
                ("mmdm_action_view_physics", self.physics_row, "on"))
        for action, answers, cell in rows:
            now = opening.get(cell)
            if now not in ("on", "off"):
                problems.append("%s: the %s cell reads %r before the row is pressed, so this criterion cannot"
                                " say which side the first press lands on" % (action, cell, now))
                continue
            targets = ("off" if now == "on" else "on", now)
            problems.extend(row_flip_problems(action, answers, cell, targets))
            if len(answers) == 2:
                #   反证：把两次按下的读数对调（"换到另一面、再换回来"反过来），同一个判定函数必须叫。
                red = row_flip_problems(action, list(reversed(answers)), cell, targets)
                print("[T150-red] %s readings swapped -> %r" % (action, red))
                self.assertTrue(red, "%s: the criterion stayed green on the two readings swapped" % action)
        self.assertEqual(problems, [], "\n".join(problems))

    # ---- 四、不是编辑：撤销栈 / 存盘点 / 工程文件 ----

    def test_the_undo_stack_and_the_save_point_did_not_move(self):
        before = self.state_before.get("data") or {}
        after = self.state_after.get("data") or {}
        for cell in ("undo_depth", "undo_cursor", "dirty", "project_path", "has_model", "frame"):
            with self.subTest(cell=cell):
                self.assertEqual(after.get(cell), before.get(cell),
                                 "the cell %s moved from %r to %r: a way of looking is not an edit"
                                 % (cell, before.get(cell), after.get(cell)))
        #   票 09 退场一条：原来这里还判"三种看法之后撤销栈是空的（0 条）"。那个绝对数建立在"开场不往
        #   撤销栈里记东西"上；今天开场自己就落一条（装模型是一次可撤销的追加）。它判的事实——三种看法
        #   一条也没往栈里加——由上面那一条格子对格子地判（before / after 两格必须相同）。重新立的条件：
        #   开场那几次调用重新变成不留撤销项的装载，或产品自报"这一次调用有没有动撤销栈"。

    def test_the_project_file_is_byte_identical_before_and_after(self):
        self.assertTrue(os.path.isfile(self.before_file), fold(json.dumps(self.loaded)))
        self.assertTrue(os.path.isfile(self.after_file), fold(json.dumps(self.saved)))
        self.assertEqual(hashing.sha256_file(self.before_file), hashing.sha256_file(self.after_file),
                         "the project file written after a camera move / a panel toggle / a language switch"
                         " is not the same one: one of them got into the project file (%s vs %s)"
                         % (self.before_file, self.after_file))


if __name__ == "__main__":
    unittest.main(verbosity=2)
