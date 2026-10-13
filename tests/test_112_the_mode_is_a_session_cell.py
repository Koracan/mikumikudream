#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程（**五**次），所以它在 tests/run_all_collect.py 的 WINDOW_COLD_START_BUDGETS 里有
#   一笔预算：一次离屏控制端口（这一格的缺省 / 切换 / 拒绝 / 不算一次编辑 / 与工程文件无关，全部在同一台窗口上）、
#   一次**真显示**控制端口（真窗口缺省实时预览）、一次离屏窗口探针（GUI 菜单上那个动作 + 状态栏那一格）、以及两次
#   脚本入口（--preview 点名的那一次、与它点名错的那一次）。冷启的数 worker 里真的数出来（数在 subprocess.Popen 那条缝上）。
"""预览模式是**会话状态的一格**，切换它是会话上的一条动作（算子面那一条 set_preview）。

判的是**行为与读数**，而且每一条读数都从**一次真跑**里取：控制端口那个窗口自己的答案、窗口探针自己印出来的
状态行与状态栏那一行、脚本入口自己印出来的那一格、以及 --api-json 那一块。不读源码、不判措辞。

这一族要买的东西：

* **一格，三处读到的是同一个值**。端口答案里的 preview 一格、脚本里 mmdm.invoke_operator('state')['data'] 读到的同一格、
  以及状态栏那一行 / 命令日志里印出来的同一格 —— 三处不可能给出两个答案（它们本来就走同一处实现）。
* **缺省按平台挣**。没有真窗口的会话（离屏、数据路径）缺省**导出预览**：既有的无头判据一个数都不用改。
  有真窗口**且**这个平台真的画得出来的会话缺省**实时预览**（一条单独的真显示窗口把它读出来）。
* **切换是设值，不是取反**。set_preview(<名字>) 把那一格设成那个名字；不认识的名字**点名拒绝**、什么都不做、
  **不退回缺省**（拒绝句里要点名的东西：那个坏名字、两个合法名字、以及这一格此刻还是什么）。
* **切换不算一次编辑**。撤销深度与游标一格都不动；会话账只多一行（它是会话上的一条动作，不是一次手势）。
* **这一格与工程文件无关**。写出来的工程文件里没有它；关掉工程再开，读到的是**缺省**，不是上一次切过的值
  （编辑器相机那条先例的同一个形状）。
* **三个入口是同一处实现**。入口参数 --preview（开场声明，名字与拒绝文本一字不改）、算子 set_preview
  （它进声明表，于是随 --api-json 在算子面里自动可见，端口像跑别条会话动作一样跑它）、GUI 菜单上那个动作
  （挂的是同一条声明，值写在动作声明里）。

反证三问都答了：每一条判据都是一个纯函数，喂给真读数必须绿、喂给弄坏的读数必须红并点名它比的是什么；控制臂先
自证真实读数本来是绿的。
"""

import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_13_gui_shell import gui_environment, text_of  # noqa: E402
from test_92_control_port import Port                 # noqa: E402 —— 既有那个起真窗口的 harness

import tmp_root                                        # noqa: E402

TMP = tmp_root.tmp_dir("t112-session-cell")

#: 这一格的两个合法取值（期望值来自 gui/preview_modes.h 那一份声明，不是被测代码自己造出来的）。
EXPORT = "export"
REAL_TIME = "real-time"
LEGAL = (EXPORT, REAL_TIME)

#: 夹具（仓里那份小的单关节摆）：这一票判的是模式这一格，不是资产。
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")

#: 那两个 GUI 菜单动作（挂的是同一条命令 set_preview）。
MENU_EXPORT = "mmdm_action_view_preview_export"
MENU_REAL_TIME = "mmdm_action_view_preview_real_time"
SESSION_COMMAND = "set_preview"

#: --api-json 那个二进制（只读注册表，一个窗口都不起）。
MMDM = os.environ.get("MMDM_EXE") or os.path.join(os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build"), "mmdm.exe")

#: 状态行 / 状态栏里这一格的样子。
CELL = re.compile(r"\bpreview=(\S+)")
#: 探针每一步印出来的那一行。
STEP = re.compile(r"^\[STEP\] window op (\d+) (\S+) ")
#: 探针印出来的菜单动作清单里那一行。
ACTION = re.compile(r"\[OK\]\s+window action (\S+) .*command=(\S+)")


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def state_of(answer):
    block = answer.get("state")
    return block if isinstance(block, dict) else {}


def cell_of(answer):
    """这一格在一条端口答案里的读数（端口那一个面）。"""
    return str(state_of(answer).get("preview") or "")


def undo_of(answer):
    block = state_of(answer)
    return (block.get("undo_depth"), block.get("undo_cursor"))


# ---------------------------------------------------------------- 纯判据函数


def default_cell_problems(label, reading, wanted):
    """这一格的缺省：没有真窗口 ⇒ 导出预览；有真窗口且画得出来 ⇒ 实时预览。空 = 一致。"""
    problems = []
    got = str(reading.get("preview") or "")
    if not got:
        problems.append("%s: the answer carries no preview cell at all: %s"
                        % (label, fold(json.dumps(reading, sort_keys=True))))
        return problems
    if got != wanted:
        problems.append("%s: the session's preview cell is %r while this platform earns %r"
                        % (label, got, wanted))
    if reading.get("has_session") is not True:
        problems.append("%s: this reading carries no session, so the cell proves nothing: %s"
                        % (label, fold(json.dumps(reading, sort_keys=True))))
    return problems


def switch_problems(label, answer, wanted):
    """set_preview(<名字>) 是**设值**：那一条成功，而且那一格就是那个名字。空 = 一致。"""
    problems = []
    if not answer.get("ok"):
        problems.append("%s: the switch was refused although %r is a legal name: %s"
                        % (label, wanted, fold(str(answer.get("refusal") or answer.get("text") or ""))))
    got = cell_of(answer)
    if got != wanted:
        problems.append("%s: after set_preview(%r) the cell is %r (a switch that lands nowhere is a toggle that lied)"
                        % (label, wanted, got))
    return problems


def refusal_problems(label, answer, bad_name, before_cell):
    """不认识的名字：**点名拒绝**、什么都不做、不退回缺省。空 = 一致。"""
    problems = []
    if answer.get("ok"):
        problems.append("%s: an unknown preview name (%r) was accepted" % (label, bad_name))
    if int(answer.get("exit_code") or 0) != 2:
        problems.append("%s: the refusal carries exit_code=%r (a refusal means nothing was done: 2)"
                        % (label, answer.get("exit_code")))
    text = " ".join(str(answer.get(key) or "") for key in ("refusal", "text", "traceback"))
    if bad_name not in text:
        problems.append("%s: the refusal does not name the value it got (%r): %s"
                        % (label, bad_name, fold(text)))
    for name in LEGAL:
        if name not in text:
            problems.append("%s: the refusal does not name the legal value %r: %s"
                            % (label, name, fold(text)))
    got = cell_of(answer)
    if got != before_cell:
        problems.append("%s: the cell moved to %r after a refused name (an unknown name must not fall back to the"
                        " default, and it must not change anything): it was %r" % (label, got, before_cell))
    return problems


def not_an_edit_problems(label, before, after):
    """切换不算一次编辑：撤销深度与游标一格都不动。空 = 一致。"""
    problems = []
    if before.get("undo_depth") != after.get("undo_depth"):
        problems.append("%s: the undo stack moved %r -> %r over a mode switch (it is NOT an edit)"
                        % (label, before.get("undo_depth"), after.get("undo_depth")))
    if before.get("undo_cursor") != after.get("undo_cursor"):
        problems.append("%s: the undo cursor moved %r -> %r over a mode switch"
                        % (label, before.get("undo_cursor"), after.get("undo_cursor")))
    return problems


def key_names(node):
    """一份 JSON 里出现过的所有键名（工程文件那一判据读的是它）。"""
    found = set()
    if isinstance(node, dict):
        for key, value in node.items():
            found.add(str(key))
            found |= key_names(value)
    elif isinstance(node, list):
        for item in node:
            found |= key_names(item)
    return found


def project_file_problems(label, document):
    """这一格与工程文件无关：写出来的文件里没有它。空 = 一致。"""
    problems = []
    if not isinstance(document, dict):
        return ["%s: the project file is not one JSON object: %s" % (label, fold(str(document)[:200]))]
    names = key_names(document)
    if "preview" in names:
        problems.append("%s: the project file carries a 'preview' member - the cell must not travel with the"
                        " project (the editor camera precedent: it is a way of looking, not edit data)" % label)
    for name in LEGAL:
        if name in names:
            problems.append("%s: the project file carries a member named %r (the two preview names must not appear"
                            " as members)" % (label, name))
    return problems


def same_cell_problems(label, readings):
    """三处读到的是**同一格**：任何一个面读出别的值都红。空 = 一致。"""
    problems = []
    seen = {}
    for where, value in readings:
        if not value:
            problems.append("%s: the %s face read no preview cell at all" % (label, where))
            continue
        seen.setdefault(value, []).append(where)
    if len(seen) > 1:
        detail = "; ".join("%s read by %s" % (value, " / ".join(sorted(where)))
                            for value, where in sorted(seen.items()))
        problems.append("%s: the faces disagree about which preview this session is in: %s" % (label, detail))
    return problems


def api_json_problems(label, payload):
    """命令名进了声明表 ⇒ 算子面报得出它，而且报得出它的闭集。空 = 一致。

    【票 08 重锚】从前这一格读的是出口里 `session` 那一块（旧面那套名字）；那一块没了 ⇒ 读的是
    `operators` 里那一条算子 —— 它是**同一条声明**交出来的那一面：名字就是这一行的名字。
    """
    problems = []
    block = payload.get("operators")
    if not isinstance(block, list) or not block:
        return ["%s: the exit reports no operator table at all" % label]
    entries = dict((str(entry.get("name")), entry) for entry in block if isinstance(entry, dict))
    if SESSION_COMMAND not in entries:
        problems.append("%s: the exit does not report the operator %r (it is declared, so it must be"
                        " visible here): %s" % (label, SESSION_COMMAND, sorted(entries)))
        return problems
    params = entries[SESSION_COMMAND].get("params") or []
    named = [str(p.get("name")) for p in params if isinstance(p, dict)]
    if named != ["name"]:
        problems.append("%s: %s declares the parameters %r (it takes exactly one: name)"
                        % (label, SESSION_COMMAND, named))
        return problems
    values = params[0].get("values")
    if list(values or []) != list(LEGAL):
        problems.append("%s: the closed set of %s is %r (expected %r)"
                        % (label, SESSION_COMMAND, values, list(LEGAL)))
    return problems


def probe_step(blob, op_text):
    """探针为某一条 op 印出来的那一行（readings：state 与 statusbar 两段）。"""
    for line in (blob or "").split("\n"):
        if op_text in line and line.startswith("[STEP]"):
            return line
    return ""


def probe_index(step_line):
    """那条 [STEP] 行为第几条 op 印的（[STATUS] 行按这个号找，它自己不带 op 文本）。"""
    match = STEP.match(step_line or "")
    return match.group(1) if match else ""


def probe_status(blob, index):
    """状态栏那一刻握着的那一行（探针为同一条 op 印的 [STATUS] 行）。"""
    for line in (blob or "").split("\n"):
        if line.startswith("[STATUS] window op %s " % index) and "statusbar=" in line:
            return line
    return ""


def cell_in(text):
    match = CELL.search(text or "")
    return match.group(1) if match else ""


def run_script_entry(argv, timeout=900):
    """脚本入口一次真跑（离屏：把 Qt 的 bin 目录前置进 PATH）。"""
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name in ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_UI_LANG", "MMDM_UI_LANG_CLICKS"):
        env.pop(name, None)
    return subprocess.run([environment.exe] + list(argv), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout, env=env, cwd=ROOT)


def run_api_json():
    proc = subprocess.run([MMDM, "--api-json"], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=300, cwd=ROOT)
    if proc.returncode != 0:
        raise AssertionError("mmdm --api-json did not judge yes (rc=%d): %s" % (proc.returncode, text_of(proc)))
    return json.loads(proc.stdout)


#   这一段只做一件事：把这一格**读出来印一行**，然后**点名**那一条动作（它真的动了一次会话 ⇒
#   这一次执行在会话账上留下一行，而那一行就在这一跑的答案里 —— 整本账没有一个面向脚本的读者）。
#   于是"三处读到同一格"的第三个面是**会话自己写的那一行**，不是判据复述一遍脚本手里的变量。
SCRIPT_PRINTS_THE_CELL = (
    "import mmdm\n"
    "state = mmdm.invoke_operator('state')['data']\n"
    "print('CELL %s' % (state['preview'],))\n"
    "mmdm.invoke_operator('set_preview', name=state['preview'])['data']\n"
)


class TheHeadlessSessionTest(unittest.TestCase):
    """一台**离屏**窗口（没有真窗口）：这一格缺省导出预览，切换它是设值，拒绝它点名，且不算一次编辑。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.port = Port(label="t112-headless")
        if cls.port.port is None:
            raise AssertionError("the window opened no control port at all: %s" % fold("\n".join(cls.port.lines)))
        for label, code in (("open_model", "mmdm.invoke_operator('open_model', path=%r)['data']" % MODEL),
                            ("open_motion", "mmdm.invoke_operator('open_motion', path=%r)['data']" % MOTION)):
            answer = cls.run_script(code)
            if not answer.get("ok"):
                raise AssertionError("%s did not run: %s" % (label, fold(json.dumps(answer))))
        cls.opened = state_of(answer)
        # 切换之前与之后各读一次会话状态：撤销那一判据比的就是这两份。
        cls.before = state_of(cls.run_script("mmdm.invoke_operator('state')['data']"))
        cls.switched = cls.run_script("mmdm.invoke_operator('set_preview', name=%r)['data']" % REAL_TIME)
        cls.refused = cls.run_script("mmdm.invoke_operator('set_preview', name='nonsense')['data']")
        cls.after = state_of(cls.run_script("mmdm.invoke_operator('state')['data']"))
        # 工程文件那一对判据读的是**同一份**盘上的文件：在这里存一次，两条判据各读一遍。
        cls.project = os.path.join(TMP, "cell-not-in-file.project.json")
        if os.path.isfile(cls.project):
            os.remove(cls.project)
        saved = cls.run_script("mmdm.invoke_operator('save_project', path=%r)['data']" % cls.project)
        if not saved.get("ok"):
            raise AssertionError("save_project did not run: %s" % fold(json.dumps(saved)))
        print("[T112] headless: after open=%s after switch=%s after refusal=%s"
              % (cls.opened.get("preview"), cell_of(cls.switched), cell_of(cls.refused)))

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    @classmethod
    def ask(cls, request):
        return cls.port.ask_json(request, read_timeout=300)

    @classmethod
    def run_script(cls, code):
        return cls.ask({"op": "run_script", "script": "import mmdm\n" + code})

    @classmethod
    def printed(cls, answer, marker):
        for line in (answer.get("text") or "").splitlines():
            if line.startswith(marker + " "):
                return line[len(marker) + 1:]
        raise AssertionError("the script printed no %s line: %s" % (marker, fold(json.dumps(answer))))

    # ---- 缺省按平台挣：没有真窗口 => 导出预览 ----

    def test_a_session_without_a_real_window_defaults_to_the_export_preview(self):
        problems = default_cell_problems("the offscreen session", self.opened, EXPORT)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_that_default_turns_red_when_the_platform_earns_the_other_one(self):
        control = default_cell_problems("the offscreen session", self.opened, EXPORT)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        drifted = dict(self.opened)
        drifted["preview"] = REAL_TIME
        problems = default_cell_problems("the offscreen session", drifted, EXPORT)
        self.assertTrue(problems, "a headless session that reports the real-time preview is still judged as fine")
        joined = "\n".join(problems)
        self.assertIn(REAL_TIME, joined)
        self.assertIn(EXPORT, joined)

    # ---- 切换是设值 ----

    def test_the_switch_sets_the_cell(self):
        problems = switch_problems("the switch", self.switched, REAL_TIME)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_switch_that_lands_nowhere_turns_that_criterion_red(self):
        control = switch_problems("the switch", self.switched, REAL_TIME)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        stuck = dict(self.switched)
        stuck["state"] = dict(state_of(self.switched))
        stuck["state"]["preview"] = EXPORT
        problems = switch_problems("the switch", stuck, REAL_TIME)
        self.assertTrue(problems, "a set_preview that leaves the cell where it was is still judged as fine")
        self.assertIn(EXPORT, "\n".join(problems))
        self.assertIn(REAL_TIME, "\n".join(problems))

    # ---- 不认识的名字：点名拒绝、什么都不做、不退回缺省 ----

    def test_an_unknown_name_is_refused_by_name_and_changes_nothing(self):
        problems = refusal_problems("the refused name", self.refused, "nonsense", REAL_TIME)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(cell_of(self.refused), REAL_TIME, "the refused name moved the cell")

    def test_a_refusal_that_falls_back_to_the_default_turns_that_criterion_red(self):
        control = refusal_problems("the refused name", self.refused, "nonsense", REAL_TIME)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        fell_back = dict(self.refused)
        fell_back["state"] = dict(state_of(self.refused))
        fell_back["state"]["preview"] = EXPORT
        problems = refusal_problems("the refused name", fell_back, "nonsense", REAL_TIME)
        self.assertTrue(problems, "an unknown name that silently fell back to the default is still judged as fine")
        self.assertIn(EXPORT, "\n".join(problems))
        accepted = dict(self.refused)
        accepted["ok"] = True
        accepted["exit_code"] = 0
        problems = refusal_problems("the refused name", accepted, "nonsense", REAL_TIME)
        self.assertTrue(problems, "an unknown name that was ACCEPTED is still judged as fine")

    # ---- 切换不算一次编辑 ----

    def test_the_switch_is_not_an_edit(self):
        problems = not_an_edit_problems("the switch", self.before, self.after)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_switch_that_reaches_the_undo_stack_turns_that_criterion_red(self):
        control = not_an_edit_problems("the switch", self.before, self.after)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        pushed = dict(self.after)
        pushed["undo_depth"] = int(self.after.get("undo_depth") or 0) + 1
        problems = not_an_edit_problems("the switch", self.before, pushed)
        self.assertTrue(problems, "a mode switch that pushed an undo-stack entry is still judged as fine")
        self.assertIn("undo", "\n".join(problems))

    # ---- 这一格与工程文件无关 ----

    def test_the_cell_is_not_inside_the_project_file(self):
        project = self.project
        self.assertTrue(os.path.isfile(project), "the project file was not written")
        with open(project, encoding="utf-8") as handle:
            document = json.load(handle)
        problems = project_file_problems("the project file", document)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T112] the project file's members: %s" % sorted(key_names(document)))

    def test_a_project_file_that_carries_the_cell_turns_that_criterion_red(self):
        control = project_file_problems("the project file", {"format": "mmdm.project/1", "session": {}})
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        problems = project_file_problems("the project file",
                                        {"format": "mmdm.project/1", "preview": REAL_TIME})
        self.assertTrue(problems, "a project file that carries the preview cell is still judged as fine")
        self.assertIn("preview", "\n".join(problems))

    def test_reopening_the_project_returns_to_the_default(self):
        answer = self.run_script("mmdm.invoke_operator('open_project', path=%r)['data']" % self.project)
        self.assertTrue(answer.get("ok"), "open_project did not run: %s" % fold(json.dumps(answer)))
        reading = state_of(answer)
        problems = default_cell_problems("the reopened project", reading, EXPORT)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T112] after reopening the project the cell is %s (it had been switched to %s)"
              % (reading.get("preview"), REAL_TIME))

    def test_a_cell_that_survives_a_project_close_and_open_turns_that_criterion_red(self):
        survived = dict(self.opened)
        survived["preview"] = REAL_TIME
        problems = default_cell_problems("the reopened project", survived, EXPORT)
        self.assertTrue(problems, "a cell that travelled with the project is still judged as fine")
        self.assertIn(REAL_TIME, "\n".join(problems))

    # ---- 三处读到的是同一格 ----

    def test_the_port_the_script_and_the_account_line_read_the_same_cell(self):
        # 这一条自己切一次：它因此不依赖用例顺序（撤销 / 工程那两条会把这一格带回缺省）。
        switched = self.run_script("mmdm.invoke_operator('set_preview', name=%r)['data']" % REAL_TIME)
        problems = switch_problems("the switch inside this criterion", switched, REAL_TIME)
        self.assertEqual(problems, [], "\n".join(problems))
        answer = self.run_script(SCRIPT_PRINTS_THE_CELL)
        if not answer.get("ok"):
            raise AssertionError("the script did not run: %s" % fold(json.dumps(answer)))
        by_script = self.printed(answer, "CELL").strip()
        #   第三个面：**会话自己写的那一行**（这一次执行新增的会话账行）—— 它在答案里那一段切片里。
        lines = answer.get("log") or []
        self.assertEqual(len(lines), 1,
                         "the answer carries %d session-account line(s) for a run that ran exactly one"
                         " session action: %r" % (len(lines), lines))
        readings = (("the port answer", cell_of(answer)),
                    ("the script's own state()", by_script),
                    ("the session's own account line", cell_in(lines[0])))
        print("[T112] the same cell read by: %s" % (readings,))
        problems = same_cell_problems("the three faces", readings)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(by_script, REAL_TIME, "the script did not read back the switched cell")

    def test_a_face_that_reads_another_cell_turns_that_criterion_red(self):
        answer = self.run_script(SCRIPT_PRINTS_THE_CELL)
        by_script = self.printed(answer, "CELL").strip()
        lines = answer.get("log") or []
        control = same_cell_problems("the three faces",
                                     (("the port answer", cell_of(answer)),
                                      ("the script's own state()", by_script),
                                      ("the session's own account line", cell_in(lines[0]))))
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        problems = same_cell_problems("the three faces",
                                      (("the port answer", EXPORT),
                                       ("the script's own state()", by_script),
                                       ("the session's own account line", cell_in(lines[0]))))
        self.assertTrue(problems, "a port answer that reports another preview is still judged as fine")
        joined = "\n".join(problems)
        self.assertIn(EXPORT, joined)
        self.assertIn(REAL_TIME, joined)


class TheRealWindowTest(unittest.TestCase):
    """一台**真显示**窗口：这一格缺省实时预览（端口与脚本读到的是同一格）。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.port = Port(label="t112-real-window", env={"QT_QPA_PLATFORM": "windows"})
        if cls.port.port is None:
            raise AssertionError("the real-display window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        answer = cls.run_script("mmdm.invoke_operator('open_model', path=%r)['data']" % MODEL)
        if not answer.get("ok"):
            raise AssertionError("open_model did not run on the real window: %s" % fold(json.dumps(answer)))
        cls.opened = state_of(answer)
        cls.script_face = cls.run_script(SCRIPT_PRINTS_THE_CELL)
        print("[T112] real-display window: the port says %s, the window reports %s"
              % (cls.opened.get("preview"), cls.port.stdout_line))

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    @classmethod
    def run_script(cls, code):
        return cls.port.ask_json({"op": "run_script", "script": "import mmdm\n" + code}, read_timeout=300)

    @classmethod
    def printed(cls, answer, marker):
        for line in (answer.get("text") or "").splitlines():
            if line.startswith(marker + " "):
                return line[len(marker) + 1:]
        raise AssertionError("the script printed no %s line: %s" % (marker, fold(json.dumps(answer))))

    def test_a_real_window_that_can_draw_defaults_to_the_real_time_preview(self):
        problems = default_cell_problems("the real-display window", self.opened, REAL_TIME)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_that_default_turns_red_when_it_reports_the_export_preview(self):
        control = default_cell_problems("the real-display window", self.opened, REAL_TIME)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        drifted = dict(self.opened)
        drifted["preview"] = EXPORT
        problems = default_cell_problems("the real-display window", drifted, REAL_TIME)
        self.assertTrue(problems, "a real window that reports the export preview is still judged as fine")
        joined = "\n".join(problems)
        self.assertIn(EXPORT, joined)
        self.assertIn(REAL_TIME, joined)

    def test_the_port_and_the_script_read_the_same_cell_there_too(self):
        by_script = self.printed(self.script_face, "CELL").strip()
        problems = same_cell_problems("the two faces on a real window",
                                      (("the port answer", cell_of(self.script_face)),
                                       ("the script's own state()", by_script)))
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(by_script, REAL_TIME, "the script did not read the real-time preview back")


class TheMenuCarriesTheSameCommandTest(unittest.TestCase):
    """GUI 菜单上那个动作挂的是**同一条命令名**，状态栏那一行读的是同一格。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        argv = ["window_probe", "--profile", "none",
                "--op", "open-model:" + MODEL,
                "--op", "trigger:" + MENU_REAL_TIME]
        proc = run_script_entry(argv)
        cls.blob = (proc.stdout or "") + (proc.stderr or "")
        if proc.returncode != 0:
            raise AssertionError("the window probe did not judge yes (rc=%d): %s" % (proc.returncode, fold(cls.blob)))
        cls.step = probe_step(cls.blob, "trigger:" + MENU_REAL_TIME)
        cls.status = probe_status(cls.blob, probe_index(cls.step))
        cls.opened_step = probe_step(cls.blob, "open-model:" + MODEL)
        cls.opened_status = probe_status(cls.blob, probe_index(cls.opened_step))
        cls.actions = dict(ACTION.findall(cls.blob))
        print("[T112] probe: cell in the state line=%s, in the status bar=%s, after open=%s"
              % (cell_in(cls.step), cell_in(cls.status), cell_in(cls.opened_step)))

    def test_the_two_menu_items_carry_the_one_command_name(self):
        for name in (MENU_EXPORT, MENU_REAL_TIME):
            with self.subTest(action=name):
                self.assertIn(name, self.actions,
                              "the window probe reports no menu action named %r: %s" % (name, sorted(self.actions)))
                self.assertEqual(self.actions[name], SESSION_COMMAND,
                                 "the menu action %r runs %r, not the session command %r"
                                 % (name, self.actions[name], SESSION_COMMAND))

    def test_the_state_line_and_the_status_bar_read_the_same_cell(self):
        self.assertTrue(self.step, "the probe printed no [STEP] line for the menu action")
        self.assertTrue(self.status, "the probe printed no [STATUS] line for the menu action")
        problems = same_cell_problems("the state line and the status bar",
                                      (("the state line", cell_in(self.step)),
                                       ("the status bar", cell_in(self.status))))
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(cell_in(self.step), REAL_TIME,
                         "triggering the menu action did not set the cell: %s" % fold(self.step))
        # 同一台窗口上：菜单动作之前状态栏读到的是缺省（离屏 ⇒ 导出预览），之后是实时预览。
        self.assertEqual(cell_in(self.opened_status), EXPORT,
                         "the same status bar did not read the default before the menu action: %s"
                         % fold(self.opened_status))

    def test_the_declared_command_is_visible_in_the_machine_readable_exit(self):
        payload = run_api_json()
        problems = api_json_problems("--api-json", payload)
        self.assertEqual(problems, [], "\n".join(problems))
        entry = [item for item in payload["operators"] if item.get("name") == SESSION_COMMAND][0]
        print("[T112] --api-json reports: %s" % json.dumps(entry, sort_keys=True))

    def test_that_verdict_turns_red_when_the_command_is_not_declared(self):
        payload = run_api_json()
        control = api_json_problems("--api-json", payload)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        stripped = dict(payload)
        stripped["operators"] = [item for item in payload["operators"]
                                 if item.get("name") != SESSION_COMMAND]
        problems = api_json_problems("--api-json", stripped)
        self.assertTrue(problems, "the exit lost this operator and the criterion is still green")
        self.assertIn(SESSION_COMMAND, "\n".join(problems))
        wrong = json.loads(json.dumps(payload))
        for item in wrong["operators"]:
            if item.get("name") == SESSION_COMMAND:
                item["params"][0]["values"] = [EXPORT]
        problems = api_json_problems("--api-json", wrong)
        self.assertTrue(problems, "a closed set that lost a value is still judged as fine")
        self.assertIn(REAL_TIME, "\n".join(problems))


class TheEntryParameterStillOpensWithTheSameNameTest(unittest.TestCase):
    """开场声明照旧：入口参数 --preview 的名字与拒绝文本一字不改。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.script = os.path.join(TMP, "prints-the-cell.py")
        with open(cls.script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(SCRIPT_PRINTS_THE_CELL)

    def test_the_entry_parameter_names_the_same_cell(self):
        proc = run_script_entry(["python", "--script", self.script, "--model", MODEL,
                                 "--motion", MOTION, "--preview", REAL_TIME])
        blob = (proc.stdout or "") + (proc.stderr or "")
        self.assertEqual(proc.returncode, 0,
                         "the entry parameter did not open the session (rc=%d): %s" % (proc.returncode, fold(blob)))
        self.assertIn("CELL " + REAL_TIME, blob,
                      "the session opened by --preview %s does not report that cell: %s" % (REAL_TIME, fold(blob)))

    def test_an_unknown_name_keeps_the_same_refusal(self):
        proc = run_script_entry(["python", "--script", self.script, "--model", MODEL,
                                 "--preview", "realtime"])
        blob = (proc.stdout or "") + (proc.stderr or "")
        print("[T112] --preview realtime: rc=%d text=%s" % (proc.returncode, fold(blob)[:300]))
        self.assertEqual(proc.returncode, 2, "an unknown --preview value was not refused: %s" % fold(blob))
        self.assertIn("--preview", blob)
        self.assertIn(EXPORT, blob)
        self.assertIn(REAL_TIME, blob)
        self.assertIn("realtime", blob, "the refusal has to name the value it got: %s" % fold(blob))
        self.assertNotIn("CELL ", blob, "a refusal means nothing was done: %s" % fold(blob))


if __name__ == "__main__":
    unittest.main(verbosity=2)