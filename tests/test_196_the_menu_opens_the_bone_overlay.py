#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起四次真窗口（叠加层关着 / 点一次 / 按一次 C / 按两次 C），所以它在
#   tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""View 菜单里那一行开的是骨骼叠加层：显示声明的第四格（ADR-0055），勾选态读会话那一份。

判的是产品自己报出来的两样东西。其一是探针的读数：`[MENU]` 行（这一行挂在哪个菜单、落在哪条命令上、
参数叫什么、可不可勾选、点之前与点之后的勾选态）与 `[STEP]` 行（render_display 自己那句
`display: gizmo=off grid=off axes=off bones=on`）。其二是一次真窗口写出的整窗 PNG 里视口那一片的像素：
骨骼叠加层那三族颜色（关节的圆圈与方框 / IK 目标 / 选中骨高亮）各数一簇，关掉时三族都是零。

一、这一行在 View 菜单里、落在 render_display 上、参数是 bones、可勾选；会话那一格关着时未勾、
    点开之后勾。
二、点它一次：会话那一格从 off 变 on，同一帧的像素从零变成非零。
三、按 C 一次：同一个动作由键位表落到这一行上，开关翻到 on，像素同样从零变成非零。
四、再按一次 C：开关回到 off，像素归零。

射程：不判三族各自的形状与位置（test_189 与 test_220 判）、不判离屏那一帧（test_189 判）、不判菜单文案（目录那一份
判）；不取时间（不读任何钟、不设界，等待就是等那一跑自己结束），也不打开 src/ 下的任何文件。像素只在
探针自报的视口矩形里数，颜色族读的是显示声明里那三格；每一条都是同一次跑内两臂之差，不与存盘基线比。
"""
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

from control_port_support import window_environment  # noqa: E402
from test_13_gui_shell import gui_environment, text_of  # noqa: E402
from test_152_one_command_one_png import fixture, png_pixels  # noqa: E402
from test_161_the_menu_turns_the_display_switches import menu_rows, step_at  # noqa: E402
from test_189_the_bone_overlay_of_the_selected_model import (  # noqa: E402
    drawn_problems, overlay_pixels, taken_out_problems, viewport_of)
from test_59_window_wiring import action_lines  # noqa: E402
from test_70_atomic_bake_products import one_call, script_path, script_source  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t196-bones-menu")

ROW = "mmdm_action_view_bones"
VIEW_MENU = "mmdm_menu_view"
COMMAND = "render_display"

#   样机是白材质的那一份：带彩的像素只可能来自叠加层（test_189 用同一份样机判同一件事）。
MODEL = "content-rich"
SELECTED_BONE = 2

#   每一臂动几次这一行或这把键：关着的一臂一次都不动（缺省关），菜单那一行点一次，C 键按一次、按两次。
CLICK = one_call("trigger_action", action=ROW)
PRESS = one_call("window_key", key="c")
ARMS = (("off", ()), ("on", (CLICK,)), ("key-on", (PRESS,)), ("on-then-off", (PRESS, PRESS)))
SETUP_CALLS = 5

DISPLAY_BONES = re.compile(r"\bbones=(on|off)\b")


def shot_path(name):
    os.makedirs(TMP, exist_ok=True)
    return os.path.join(TMP, name + ".png")


def the_script(clicks):
    """打开样机、站到第 0 帧、选中一根骨，把网格 / 坐标轴 / 手柄关掉，再点这一行或按这把键若干次。

    前五个调用里那三个开关只为腾出画面：那些线与坐标轴同色系，留着就分不清是谁画的。
    """
    calls = [one_call("open_model", path=fixture(MODEL)),
             one_call("open_motion", path=fixture(MODEL, ".vmd")),
             one_call("set_frame", frame=0),
             one_call("select_bone", index=SELECTED_BONE),
             one_call("render_display", gizmo="off", grid="off", axes="off")]
    calls += list(clicks)
    return script_source(tuple(calls))


def run_the_window(name, source):
    environment = gui_environment()
    env = window_environment()
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    for variable in ("MMDM_RHI_BACKEND", "QT_WIDGETS_RHI_BACKEND", "QT_WIDGETS_RHI",
                     "QSG_RHI_PREFER_SOFTWARE_RENDERER", "QT_D3D_ADAPTER_INDEX"):
        env.pop(variable, None)
    env["QT_QPA_PLATFORM"] = "windows"
    target = shot_path(name)
    if os.path.isfile(target):
        os.remove(target)
    argv = [environment.exe, "python", "--script", script_path(source), "--shot", target]
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=env, cwd=ROOT)
    return proc, target


def bones_of(step):
    """render_display 自己那句话里这一格：\"on\" / \"off\"，那句话没报这一格时是 None。"""
    match = DISPLAY_BONES.search((step or {}).get("message") or "")
    return match.group(1) if match else None


def counts_of(found):
    return {family: len(found[family]) for family in sorted(found)}


def row_problems(label, row):
    problems = []
    if row is None:
        return ["%s: the menu table has no row for %s" % (label, ROW)]
    if row["landing"] != "operator":
        problems.append("%s: it does not land on an operator (landing=%s)" % (label, row["landing"]))
    if row["target"] != COMMAND:
        problems.append("%s: it lands on %s instead of %s" % (label, row["target"], COMMAND))
    if row["args"] != "bones":
        problems.append("%s: it names the argument %s instead of bones" % (label, row["args"]))
    if not row["checkable"]:
        problems.append("%s: it is not checkable, so the menu cannot show which way the overlay stands"
                        % label)
    if not row["enabled"]:
        problems.append("%s: it is disabled" % label)
    return problems


class TheMenuOpensTheBoneOverlayTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.arms = {}
        for name, clicks in ARMS:
            proc, target = run_the_window(name, the_script(clicks))
            arm = {"proc": proc, "target": target, "found": None, "viewport": None, "blob": text_of(proc)}
            if proc.returncode == 0 and os.path.isfile(target):
                arm["viewport"] = viewport_of(arm["blob"])
                arm["found"] = overlay_pixels(png_pixels(target), arm["viewport"])
            cls.arms[name] = arm

    def arm(self, name):
        arm = self.arms[name]
        self.assertEqual(arm["proc"].returncode, 0,
                         "the %s arm of the window run has to be green before its readings are read:\n%s"
                         % (name, arm["blob"]))
        self.assertIsNotNone(arm["found"],
                             "the %s arm wrote no readable picture of the viewport:\n%s"
                             % (name, arm["blob"]))
        return arm

    def test_the_row_is_in_the_view_menu_and_the_check_mark_follows_the_session(self):
        problems = []
        checked = {}
        for name, _clicks in ARMS:
            arm = self.arm(name)
            blob = arm["blob"]
            before = menu_rows(blob)
            after = menu_rows(blob, after=True)
            problems.extend(row_problems("the menu row before the ops (%s)" % name, before.get(ROW)))
            problems.extend(row_problems("the menu row after the ops (%s)" % name, after.get(ROW)))
            if before.get(ROW) is not None and before[ROW]["checked"]:
                problems.append("%s: the row is ticked before anything was clicked, and this session has"
                                " the overlay switched off" % name)
            if after.get(ROW) is not None:
                checked[name] = after[ROW]["checked"]
            action = action_lines(arm["proc"]).get(ROW)
            if action is None:
                problems.append("%s: the window reports no action named %s" % (name, ROW))
                continue
            if action["objectName"] != ROW:
                problems.append("%s: its objectName is %s, not the stable name" % (name, action["objectName"]))
            if action["menu"] != VIEW_MENU:
                problems.append("%s: it sits in the menu %s instead of %s"
                                % (name, action["menu"], VIEW_MENU))
            if action["command"] != COMMAND:
                problems.append("%s: it runs %s instead of %s" % (name, action["command"], COMMAND))
        print("[T196-checked] the row's check mark after the ops: %s" % checked)
        wanted = {"off": False, "on": True, "key-on": True, "on-then-off": False}
        for name in sorted(wanted):
            if name in checked and checked[name] != wanted[name]:
                problems.append("%s: the row's check mark is %s while the session's own cell says the"
                                " overlay is %s"
                                % (name, "on" if checked[name] else "off",
                                   "on" if wanted[name] else "off"))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_one_click_turns_the_switch_on_and_the_layer_appears(self):
        off = self.arm("off")
        on = self.arm("on")
        problems = []
        setup = step_at(off["blob"], SETUP_CALLS - 1)
        if bones_of(setup) != "off":
            problems.append("this session does not start with the overlay switched off (its own line says"
                            " %r): %s" % (bones_of(setup), (setup or {}).get("message")))
        problems.extend(taken_out_problems("the overlay with the menu row untouched", off["found"]))
        click = step_at(on["blob"], SETUP_CALLS)
        if click is None:
            problems.append("the click on %s left no reading behind" % ROW)
        else:
            if click["action"] != ROW:
                problems.append("the click reports the conclusion of %r instead of %s: %s"
                                % (click["action"], ROW, click["message"]))
            if click["command"] != COMMAND:
                problems.append("the click ran %s instead of %s: %s"
                                % (click["command"], COMMAND, click["message"]))
            if (click["ok"], click["status"]) != ("1", "ok"):
                problems.append("the click was refused: %s" % click["message"])
            if bones_of(click) != "on":
                problems.append("after one click the session's own line says %r instead of bones=on: %s"
                                % (bones_of(click), click["message"]))
        print("[T196-pixels] off: %s; on: %s" % (counts_of(off["found"]), counts_of(on["found"])))
        if sum(counts_of(on["found"]).values()) < 1:
            problems.append("the session says the overlay is on and the viewport holds not one pixel of"
                            " its four families: %s" % counts_of(on["found"]))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_c_key_turns_the_layer_on_and_the_picture_follows(self):
        """按一次 C：开关翻到 on，画面里就出现那三族；同一个动作走菜单那一行，两张图必须一样满。"""
        pressed = self.arm("key-on")
        clicked = self.arm("on")
        step = step_at(pressed["blob"], SETUP_CALLS)
        problems = []
        if step is None:
            problems.append("the press on c left no reading behind")
        else:
            if (step["ok"], step["status"]) != ("1", "ok"):
                problems.append("the press on c was refused: %s" % step["message"])
            if bones_of(step) != "on":
                problems.append("the press on c says %r where the session's own cell has to read bones=on: %s"
                                % (bones_of(step), step["message"]))
        print("[T196-pixels] after one press of c: %s (the menu row's own arm: %s)"
              % (counts_of(pressed["found"]), counts_of(clicked["found"])))
        problems.extend(drawn_problems("the overlay the c key opened", pressed["found"]))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_second_press_of_c_puts_it_back_to_zero(self):
        arm = self.arm("on-then-off")
        problems = []
        first = step_at(arm["blob"], SETUP_CALLS)
        second = step_at(arm["blob"], SETUP_CALLS + 1)
        for label, step, wanted in (("the first press of c", first, "on"),
                                    ("the second press of c", second, "off")):
            if step is None:
                problems.append("%s left no reading behind" % label)
                continue
            if (step["ok"], step["status"]) != ("1", "ok"):
                problems.append("%s was refused: %s" % (label, step["message"]))
            if bones_of(step) != wanted:
                problems.append("%s says %r where the session's own cell has to read bones=%s: %s"
                                % (label, bones_of(step), wanted, step["message"]))
        print("[T196-pixels] after two presses of c: %s" % counts_of(arm["found"]))
        problems.extend(taken_out_problems("the overlay after the second press of c", arm["found"]))
        self.assertEqual(problems, [], "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
