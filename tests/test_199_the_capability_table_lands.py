#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起两次窗口程序（一次真窗口跑一串调用、一次机读出口），所以它在
#   tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。理由：能力表点名的那几条输入
#   算子与那一批菜单项只住在链接了界面层的那个程序的注册表里（一张算子表是链接期的事实），而"窗口里真
#   有这一项"只有那一扇窗自己答得出来。
"""能力表：产品自己声明的那张表，读数与判据读同一份；每一格都落在一个真存在的算子上。

这张表只有一份：src/gui/capability_table.cpp。它有两个读者 —— 一条读数算子（capability_table，答案
里逐格报"这一格的算子在不在注册表里、有没有实现、有没有会话那条路；它的触发在不在（菜单行在表里、窗口
里真有那一项、输入算子在注册表里、窗口控件按 objectName 找得到）；缺哪一样"）与这一份判据。判据里没有
第二份手抄名单：它读的是那条读数自己的答案。

一、表自己：格数不为零、每一格都有稳定名字 / 算子 / 触发 / 一句为什么、名字不重复，而且每一格都落地
    （读数说 landed == cells、not_landed 是空的）。
二、两向对账：每一格点名的算子与每一条输入触发都在这一版窗口程序的机读出口里；每一格菜单触发的菜单项
    在窗口自报的那张菜单表里，落的正是这一格点名的算子（落在脚本上的那一行除外：它落的是一个文件，
    那个文件由菜单行指着，与这一格同名的算子不在落点上）。
三、真的点：每一个落在算子上的菜单格都经 trigger_action 点一次，答案里报出它跑的算子 —— 那一格点名的
    就是它。
四、输入格真的接上了：每一条输入触发被叫一次，产品以自己的名字回话（缺哪个参数就点名哪个参数），
    不是"没有这条算子"。

射程：不判每一格在某个具体场景下真的改了多少会话状态 —— 那是各自那条判据的事（结构视图、时间视图、
叠加层、拖动、属性、IK 生成、帧步进、相机各有一条），这里判的是"这一格指着的那条算子与那个入口都真的
在，而且点下去落的就是它"。不判措辞（读的是格子的名字与真假）、不读 src/ 下的任何文本、不取时间。
"""
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _extra in (HERE, os.path.join(ROOT, "tools")):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

from test_13_gui_shell import gui_environment  # noqa: E402
from door_support import door_script  # noqa: E402
from test_161_the_menu_turns_the_display_switches import menu_rows  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t199-capability-table")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "structure-groups.pmx")
MOTION = os.path.join(FIXTURES, "structure-groups.vmd")

MENU_ROW = "menu_row"
INPUT_OPERATOR = "input_operator"
WINDOW_CELL = "window_cell"
TRIGGER_KINDS = (MENU_ROW, INPUT_OPERATOR, WINDOW_CELL)

SCRIPT = """
import json
import mmdm


def say(tag, payload):
    print(tag + " " + json.dumps(payload, ensure_ascii=False, sort_keys=True), flush=True)


def said(name, **params):
    try:
        answer = mmdm.invoke_operator(name, **params)
    except BaseException as exc:
        return {"ran": False, "said": type(exc).__name__ + ": " + str(exc).replace(chr(10), " ")}
    return {"ran": True, "ok": bool(answer.get("ok")), "said": ""}


@DOOR@
mmdm.invoke_operator("set_frame", frame=0)

table = mmdm.invoke_operator("capability_table")["data"]
say("TABLE", {"cells": table.get("cells"), "landed": table.get("landed"),
              "not_landed": table.get("not_landed"), "rows": table.get("rows")})
for row in table.get("rows") or []:
    kind = row.get("trigger_kind")
    if kind == "menu_row":
        said("trigger_action", action=row.get("trigger"))
    elif kind == "input_operator":
        say("ENTRY", {"cell": row.get("name"), "trigger": row.get("trigger"),
                      "said": said(row.get("trigger"))})
""".replace("@DOOR@", door_script(MODEL, MOTION))

TAG = re.compile(r"^(?P<tag>[A-Z][A-Z ]*[A-Z]) (?P<json>\{.*\})$")
STEP = re.compile(
    r"^\[STEP\] window op (?P<index>\d+) (?P<label>.*?) ok=(?P<ok>[01]) status=(?P<status>\S+) "
    r"action=(?P<action>\S+) command=(?P<command>\S+) ")


def tagged(blob, tag):
    out = []
    for line in (blob or "").splitlines():
        match = TAG.match(line.strip())
        if match is not None and match.group("tag") == tag:
            out.append(json.loads(match.group("json")))
    return out


def the_table(blob):
    found = tagged(blob, "TABLE")
    if len(found) != 1:
        raise AssertionError("this run reported %d capability table(s), not one:\n%s"
                             % (len(found), (blob or "")[-2000:]))
    return found[0]


def the_steps(blob):
    """每一次最外层调用的那一行 [STEP] -> 标签（标签就是算子名加它收到的参数）。

    标签是探针自己印的"这一次是怎么写的"，所以一格菜单的点击不必按行序去猜：点的是
    trigger_action action=<菜单项>，那一条标签就是它。
    """
    out = {}
    for line in (blob or "").splitlines():
        match = STEP.match(line.strip())
        if match is not None:
            out[match.group("label")] = match.groupdict()
    return out


def the_click_label(trigger):
    return "trigger_action action=" + str(trigger or "")


def the_entries(blob):
    return dict((entry["cell"], entry) for entry in tagged(blob, "ENTRY"))


def the_window_operator_face():
    environment = gui_environment()
    variables = dict(os.environ)
    variables["PATH"] = environment.qt_bin + os.pathsep + variables.get("PATH", "")
    variables["QT_QPA_PLATFORM"] = "offscreen"
    variables["MMDM_DATA_DIR"] = os.path.join(TMP, "api-json-data")
    for name in ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_UI_LANG", "MMDM_UI_LANG_CLICKS"):
        variables.pop(name, None)
    os.makedirs(TMP, exist_ok=True)
    proc = subprocess.run([environment.exe, "--api-json"], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", cwd=ROOT, env=variables)
    if proc.returncode != 0:
        raise AssertionError("mmdm_gui --api-json answered rc=%s: %s"
                             % (proc.returncode, (proc.stderr or "")[:900]))
    payload = json.loads(proc.stdout)
    return dict((str(entry.get("name")), entry) for entry in payload.get("operators") or [])


def run_the_window():
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name in ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_UI_LANG", "MMDM_UI_LANG_CLICKS"):
        env.pop(name, None)
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "capability-table.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(SCRIPT)
    return subprocess.run([environment.exe, "python", "--profile", "none", "--script", path],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=env, cwd=ROOT)


def cell_problems(rows, table):
    problems = []
    seen = {}
    for position, row in enumerate(rows, 1):
        name = str(row.get("name") or "")
        label = "cell %d (%s)" % (position, name or "(no stable name)")
        for key in ("name", "operator", "trigger", "why"):
            if not str(row.get(key) or "").strip():
                problems.append("%s carries no %s" % (label, key))
        if name and name in seen:
            problems.append("%s repeats the stable name of cell %d: one user-visible thing is one cell"
                            % (label, seen[name]))
        elif name:
            seen[name] = position
        if row.get("trigger_kind") not in TRIGGER_KINDS:
            problems.append("%s is triggered by %r, and the three kinds are %s"
                            % (label, row.get("trigger_kind"), " / ".join(TRIGGER_KINDS)))
        if not row.get("operator_present"):
            problems.append("%s names the operator %s, and this build's registry has no such operator"
                            % (label, row.get("operator")))
        elif not row.get("operator_implemented"):
            problems.append("%s names the operator %s, and it carries neither an invoke nor an execute"
                            % (label, row.get("operator")))
        elif not row.get("operator_in_a_session"):
            problems.append("%s names the operator %s, and its declaration has no session way: a window"
                            " entry cannot reach it" % (label, row.get("operator")))
        if not row.get("trigger_present"):
            problems.append("%s is triggered by the %s %s, and this window carries no such entry"
                            % (label, row.get("trigger_kind"), row.get("trigger")))
        if row.get("lands_on_known") and row.get("lands_on") != row.get("operator"):
            problems.append("%s is triggered by the menu row %s, which lands on %s and not on %s"
                            % (label, row.get("trigger"), row.get("lands_on"), row.get("operator")))
        if row.get("missing"):
            problems.append("%s is missing %s" % (label, row.get("missing")))
    if not rows:
        problems.append("the capability table is EMPTY: this criterion judges nothing then (an empty table is"
                        " not 'the window can change nothing' but 'nobody looked')")
    if table.get("cells") != len(rows):
        problems.append("the reading says %r cell(s) and lists %d row(s)" % (table.get("cells"), len(rows)))
    if table.get("landed") != len(rows) - len(table.get("not_landed") or []):
        problems.append("the reading says %r landed while its own not_landed list holds %r"
                        % (table.get("landed"), table.get("not_landed")))
    if table.get("not_landed"):
        problems.append("the reading names %d cell(s) that did not land: %s"
                        % (len(table["not_landed"]), ", ".join(str(item) for item in table["not_landed"])))
    return problems


class TheCapabilityTableLandsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = run_the_window()
        cls.blob = (cls.proc.stdout or "") + (cls.proc.stderr or "")
        cls.face = the_window_operator_face()

    def the_table(self):
        self.assertEqual(self.proc.returncode, 0,
                         "the window run has to be green before its readings are read:\n%s"
                         % self.blob[-3000:])
        return the_table(self.proc.stdout)

    def test_the_table_is_one_declaration_and_every_cell_lands(self):
        table = self.the_table()
        rows = table.get("rows") or []
        print("[T199] %d cell(s), %d landed, not landed: %r"
              % (table.get("cells") or 0, table.get("landed") or 0, table.get("not_landed")))
        self.assertEqual(cell_problems(rows, table), [], "\n".join(cell_problems(rows, table)))

    def test_every_cell_names_an_operator_and_an_entry_the_exit_reports(self):
        rows = self.the_table().get("rows") or []
        problems = []
        for row in rows:
            name = str(row.get("name") or "?")
            if str(row.get("operator") or "") not in self.face:
                problems.append("%s names the operator %s, and the window program's own exit does not report"
                                " that operator" % (name, row.get("operator")))
            if row.get("trigger_kind") == INPUT_OPERATOR and str(row.get("trigger") or "") not in self.face:
                problems.append("%s is triggered by the input operator %s, and the exit does not report it"
                                % (name, row.get("trigger")))
        live = menu_rows(self.proc.stdout)
        for row in rows:
            if row.get("trigger_kind") != MENU_ROW:
                continue
            if not row.get("lands_on_known"):
                continue  # 落在脚本上的那一行：它落的是一个文件，没有一个与这一格同名的算子可比
            trigger = str(row.get("trigger") or "")
            if trigger not in live:
                continue  # 面板开关那一族不在那张菜单表里（它是窗口自己的 QAction）；它的落地由下面那条点一次判
            if live[trigger]["target"] != row.get("operator"):
                problems.append("%s is triggered by the menu row %s, and the live menu row lands on %s instead"
                                " of %s" % (row.get("name"), trigger, live[trigger]["target"], row.get("operator")))
        print("[T199] %d cell(s) reconciled against %d operator(s) the window program reports and %d live"
              " menu row(s)" % (len(rows), len(self.face), len(live)))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_every_menu_cell_runs_the_operator_it_names(self):
        rows = [row for row in (self.the_table().get("rows") or [])
                if row.get("trigger_kind") == MENU_ROW and row.get("lands_on_known")]
        steps = the_steps(self.proc.stdout)
        problems, ran = [], []
        for row in rows:
            name = str(row.get("name") or "?")
            trigger = str(row.get("trigger") or "")
            step = steps.get(the_click_label(trigger))
            if step is None:
                problems.append("%s: the click on %s printed no [STEP] line" % (name, trigger))
                continue
            ran.append("%s->%s" % (name, step["command"]))
            if step["command"] != row.get("operator"):
                problems.append("%s: clicking %s ran %s, and this cell names %s"
                                % (name, trigger, step["command"], row.get("operator")))
            if step["action"] not in (trigger, row.get("operator")):
                problems.append("%s: the click on %s reports the action %s"
                                % (name, trigger, step["action"]))
        print("[T199] %d menu cell(s) clicked; the commands they ran: %s" % (len(rows), ", ".join(ran)))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_every_input_cell_answers_as_itself(self):
        rows = [row for row in (self.the_table().get("rows") or []) if row.get("trigger_kind") == INPUT_OPERATOR]
        entries = the_entries(self.proc.stdout)
        problems = []
        for row in rows:
            name = str(row.get("name") or "?")
            trigger = str(row.get("trigger") or "")
            if name not in entries:
                problems.append("%s left no entry call behind (the script called every input cell once)" % name)
                continue
            said = entries[name].get("said") or {}
            if said.get("ran"):
                continue
            text = str(said.get("said") or "")
            if trigger and trigger in text:
                continue
            problems.append("%s: calling the input operator %s answered %r, and an entry that is really there"
                            " answers as itself" % (name, trigger, text[:200]))
        print("[T199] %d input cell(s) called: %s" % (len(rows), ", ".join(sorted(entries))))
        self.assertEqual(problems, [], "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
