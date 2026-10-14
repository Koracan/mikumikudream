#!/usr/bin/env python3
"""菜单那一面：**人点得到同一条命令名**，而且它在导出预览下同样具名拒绝（一张声明表不能按时态
变化）。

拆自 tests/test_115_switching_and_resetting.py（1501 行）：共用的起跑口与臂在
tests/switch_reset_support.py。

这一面只有窗口探针那条路读得到：菜单那一项挂的是同一条命令名，点了真的做事，不在实时预览下
同样具名拒绝。
"""
# WINDOW-MODULE: 本模块起窗口进程（一次窗口探针（菜单那一面）），所以它在 tests/run_all_collect.py 的
#   WINDOW_COLD_START_BUDGETS 里有一笔预算；那个数由 worker 真的数出来（数在 subprocess.Popen
#   那条缝上），不是按耗时估的。
import json
import os
import re
import subprocess
import sys
import unittest


HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _extra in (HERE, TOOLS):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

import hashing  # noqa: E402
from test_13_gui_shell import gui_environment   # noqa: E402
from test_92_control_port import Port           # noqa: E402 —— 既有那个起窗口的 harness

import tmp_root                                 # noqa: E402

from switch_reset_support import (MODEL,
                               MOTION,
                               RESEEDED_AT,
                               ROOT,
                               fold)

# ------------------------------------------------------------------ 菜单那一面（GUI 动作表）

PROBE_STEP = re.compile(
    r"^\[STEP\] window op (?P<index>\d+) (?P<op>\S+) ok=(?P<ok>[01]) status=(?P<status>\S+) "
    r"action=(?P<action>\S+) command=(?P<command>\S+) account_delta=(?P<account_delta>-?\d+) "
    r"account_lines=(?P<account_lines>\d+) record_delta=(?P<record_delta>-?\d+) "
    r"record_lines=(?P<record_lines>\d+) upload=(?P<upload>\S+) viewport=(?P<viewport>\S+) "
    r"upload_vertices=(?P<upload_vertices>\d+) upload_indices=(?P<upload_indices>\d+) "
    r"upload_frame=(?P<upload_frame>\d+) state=(?P<state>.*?) "
    r"upload_error=(?P<upload_error>.*?) message=(?P<message>.*)$")
PROBE_ACTION = re.compile(
    r"^\[OK\]\s+window action (?P<name>\S+) found=1 objectName=\S+ menu=(?P<menu>\S+) "
    r"command=(?P<command>\S+) ticket=(?P<ticket>\d+) label=(?P<label>.*)$")

#: 菜单那一项（人点得到的那一条）与它挂的命令名。
RESET_ACTION = "mmdm_action_view_reset_physics"
RESET_COMMAND = "reset_physics"
RESET_MENU = "mmdm_menu_view"


def run_window_probe(*ops, timeout=900):
    environment = gui_environment()
    process_env = dict(os.environ)
    process_env["PATH"] = environment.qt_bin + os.pathsep + process_env.get("PATH", "")
    process_env["QT_QPA_PLATFORM"] = "offscreen"
    argv = ["window_probe", "--profile", "stable"]
    for op in ops:
        argv += ["--op", op]
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, env=process_env, cwd=ROOT)


def probe_steps(proc):
    out = {}
    for line in (proc.stdout or "").splitlines():
        match = PROBE_STEP.match(line.strip())
        if match:
            out[int(match.group("index"))] = match.groupdict()
    return out


def probe_actions(proc):
    out = {}
    for line in (proc.stdout or "").splitlines():
        match = PROBE_ACTION.match(line.strip())
        if match:
            out[match.group("name")] = match.groupdict()
    return out


def menu_face_problems(label, action, ran, refused):
    """菜单那一面：那一项挂的是同一条命令名；点了真的做事；不在实时预览下具名拒绝。空 = 一致。"""
    problems = []
    if action is None:
        problems.append("%s: the window has no %s menu item at all (the action table must carry it: people"
                        " click it, agents send the same command name)" % (label, RESET_ACTION))
        return problems
    if action.get("command") != RESET_COMMAND:
        problems.append("%s: the menu item %s is wired to the command %r, not %r (the menu path and the session"
                        " command must be one and the same)"
                        % (label, RESET_ACTION, action.get("command"), RESET_COMMAND))
    if action.get("menu") != RESET_MENU:
        problems.append("%s: the menu item %s sits in %r, not %r"
                        % (label, RESET_ACTION, action.get("menu"), RESET_MENU))
    if action.get("ticket") != "0":
        problems.append("%s: the menu item %s still carries ticket=%r (it is implemented now)"
                        % (label, RESET_ACTION, action.get("ticket")))
    if ran is None:
        problems.append("%s: the trigger of %s produced no step reading at all" % (label, RESET_ACTION))
    else:
        if ran.get("action") != RESET_ACTION or ran.get("command") != RESET_COMMAND:
            problems.append("%s: the step after clicking the menu item reports action=%r command=%r, not %r/%r"
                            % (label, ran.get("action"), ran.get("command"), RESET_ACTION, RESET_COMMAND))
        #   重置物理真的动了会话（在世界里重新播种）⇒ 那一行账在**会话账**里，而且恰好一行。
        account = int(ran.get("account_delta") or 0)
        record = int(ran.get("record_delta") or 0)
        if ran.get("status") != "ok" or account != 1 or account + record != 1:
            problems.append("%s: clicking the menu item in the real-time preview gave status=%r"
                            " account_delta=%r record_delta=%r (it has to really run and add exactly one"
                            " line, to the session's own account): %s"
                            % (label, ran.get("status"), ran.get("account_delta"), ran.get("record_delta"),
                               fold(ran.get("message"), 400)))
        if RESEEDED_AT + "=" not in (ran.get("message") or ""):
            problems.append("%s: the click's own conclusion does not name the reseed (%s= ...): %s"
                            % (label, RESEEDED_AT, fold(ran.get("message"), 400)))
    if refused is None:
        problems.append("%s: clicking %s in the export preview produced no step reading" % (label, RESET_ACTION))
    else:
        if refused.get("status") != "refused" or refused.get("ok") != "0":
            problems.append("%s: clicking %s in the export preview gave status=%r ok=%r (it must be a named"
                            " refusal there)" % (label, RESET_ACTION, refused.get("status"), refused.get("ok")))
        message = refused.get("message") or ""
        if "export" not in message or "real-time" not in message:
            problems.append("%s: the refusal does not name the preview this session is in (%r) and the one where"
                            " this command does anything (%r): %s"
                            % (label, "export", "real-time", fold(message, 400)))
    return problems



class TheMenuFaceTest(unittest.TestCase):
    """菜单那一面：**人点得到同一条命令名**，而且它在导出预览下同样具名拒绝（一张声明表不能按时态变化）。"""

    @classmethod
    def setUpClass(cls):
        ops = ["open-model:" + MODEL, "open-motion:" + MOTION,
               "trigger:mmdm_action_view_preview_real_time",
               "trigger:" + RESET_ACTION,
               "trigger:mmdm_action_view_preview_export",
               "trigger:" + RESET_ACTION]
        cls.proc = run_window_probe(*ops)
        cls.blob = (cls.proc.stdout or "") + (cls.proc.stderr or "")
        cls.actions = probe_actions(cls.proc)
        cls.steps = probe_steps(cls.proc)
        #   op 0/1 = 装载，op 2 = 切到实时，op 3 = 点那一项（真的做事），op 4 = 切回导出，op 5 = 再点一次（具名拒绝）。
        cls.ran = cls.steps.get(3)
        cls.refused = cls.steps.get(5)
        #   这一跑**故意**以一条具名拒绝收尾（导出预览下点那一项），所以探针自己的退出码是 1：这一条判据要的
        #   读数就是那条拒绝本身（每一条 op 的 status 都在下面逐一比）。缺 op / 崩掉 ⇒ 步骤表里少东西 ⇒ 红。
        missing = [index for index in (0, 1, 2, 3, 4, 5) if index not in cls.steps]
        if missing:
            raise AssertionError("the probe run did not produce the op readings %s (rc=%d): %s"
                                 % (missing, cls.proc.returncode, fold(cls.blob)))
        print("[T115] the menu item %s: %s" % (RESET_ACTION, fold(json.dumps(cls.actions.get(RESET_ACTION, {})), 300)))
        print("[T115] clicking it in the real-time preview: status=%s account_delta=%s record_delta=%s message=%s"
              % (None if cls.ran is None else cls.ran.get("status"),
                 None if cls.ran is None else cls.ran.get("account_delta"),
                 None if cls.ran is None else cls.ran.get("record_delta"),
                 fold(None if cls.ran is None else cls.ran.get("message"), 400)))
        print("[T115] clicking it in the export preview: status=%s message=%s"
              % (None if cls.refused is None else cls.refused.get("status"),
                 fold(None if cls.refused is None else cls.refused.get("message"), 300)))

    def test_the_menu_item_carries_the_same_command_and_refuses_outside_the_real_time_preview(self):
        problems = menu_face_problems("the menu item " + RESET_ACTION, self.actions.get(RESET_ACTION),
                                      self.ran, self.refused)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_menu_item_wired_to_another_command_or_a_click_that_did_nothing_turns_that_criterion_red(self):
        control = menu_face_problems("the menu item " + RESET_ACTION, self.actions.get(RESET_ACTION),
                                     self.ran, self.refused)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        elsewhere = dict(self.actions.get(RESET_ACTION) or {})
        elsewhere["command"] = "set_preview"
        problems = menu_face_problems("the menu item " + RESET_ACTION, elsewhere, self.ran, self.refused)
        self.assertTrue(problems, "a menu item wired to another command is still judged as fine")
        self.assertIn(RESET_COMMAND, "\n".join(problems))
        accepted = dict(self.refused or {})
        accepted["status"] = "ok"
        accepted["ok"] = "1"
        problems = menu_face_problems("the menu item " + RESET_ACTION, self.actions.get(RESET_ACTION),
                                      self.ran, accepted)
        self.assertTrue(problems, "a click that was ACCEPTED in the export preview is still judged as fine")
        self.assertIn("export", "\n".join(problems))
        silent = dict(self.ran or {})
        silent["message"] = "reset physics: nothing to say"
        problems = menu_face_problems("the menu item " + RESET_ACTION, self.actions.get(RESET_ACTION),
                                      silent, self.refused)
        self.assertTrue(problems, "a click whose conclusion names no reseed is still judged as fine")
        self.assertIn(RESEEDED_AT, "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
