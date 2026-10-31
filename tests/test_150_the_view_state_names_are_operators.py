#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""看的方式长出了算子名（票 08）：名字与参数表报得出来、经端口与窗口那条路同码同句、而且它们不是编辑。

票 09 退场一条：「三种看法之后撤销栈是空的（0 条）」。它原来判的是"三种看法一条也没往栈里加"，但用的是绝对数，而绝对数建立在"开场不往撤销栈里记东西"上；今天开场自己就落一条（装模型是一次可撤销的追加）。同一件事实由同一条用例里"before / after 两格必须相同"判。重新立的条件：开场那几次调用重新变成不留撤销项的装载，或产品自报"这一次调用有没有动撤销栈"。

判四件事，四件都是外部行为（机读出口 / 答案的结构化读数 / 盘上产物 / 退出码），不读源码、不判措辞：

一、机读出口（--api-json，读两份：没有窗口那一版 + 有窗口那一版）报得出 move_camera /
    toggle_panel / set_language，而且每一条的参数表逐格对得上：参数名 / 收到的类型 / 必不必要 /
    闭集那几格 / 哪条路履行它，以及这一条自己的路与它要的那几位上下文。期望值是这一票的口径（人写
    在这份文件里），不是被测实现自己报的 —— 出口里少一格、多一格、闭集里少一个名字都红并点名那一格。

二、给不出来的那八种各问一遍（什么都没给 / 缺数值参数 / 缺手势 / 闭集外 / 手势与参数不搭 /
    滚 0 格）：每一条都是一次具名拒绝，退出码 2，而且拒绝那一句话不是空的。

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
#   三条算子都经同一条模块入口问（脚本自己点名那一条）。
票 18 削过：三条把摘掉一个参数、换一个类型、改一个闭集取值、换码、换一句话的合成读数喂回判定函数的反证，靠弄坏内部写法才红（裁定 A），坏法记成票面一次注入。重新立的条件：出口里出现一格「这张参数表是哪一版声明的」。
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
        #   三件事经控制端口各做一遍（面板那一条连问两次：一次收起、一次放出）。
        cls.camera = ask_the_port(cls.port, "move_camera", {"gesture": "orbit", "dx": "40", "dy": "-20"})
        cls.panels_hide = ask_the_port(cls.port, "toggle_panel", {"panel": "panels"})
        cls.panels_show = ask_the_port(cls.port, "toggle_panel", {"panel": "panels"})
        #   语言那一条：先点名一种、再点名另一种（这一跑开局是哪一种语言不由这条判据假定），
        #   于是"第二次的 before 是第一次的结果"是一格可读的事实。
        cls.language_en = ask_the_port(cls.port, "set_language", {"language": "en"})
        cls.language_zh = ask_the_port(cls.port, "set_language", {"language": "zh"})
        cls.state_after = ask_the_port(cls.port, "state", {})
        cls.saved = ask_the_port(cls.port, "save_project", {"path": cls.after_file})
        cls.port.close()
        print("[T150] the three answers: camera=%r panels=%r/%r language=%r"
              % (cls.camera.get("exit_code"), cls.panels_hide.get("exit_code"),
                 cls.panels_show.get("exit_code"), cls.language_zh.get("exit_code")))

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
