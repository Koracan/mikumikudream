#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 这一支判的是两块视图在真拖拽里各拼了几份行模型，一步都离不开真窗口。
"""票 18 的窗口那一半：真拖一次而两块视图都开着，两块视图的行模型构建次数各加 0。

今天结构视图每一次刷新都现拼一份行模型（一次拖拽 = 几个指针事件 = 几份），时间视图按会话的合并编辑版本
记自己那一份。这一票之后两块视图问的是会话手里同一格：一次版本拼一份，拖拽里没有新键，所以一次拖拽
两份都不拼。读数只有一格：两块视图各自的读数都报会话那一格一共拼了几份（row_model 相位那一格的 calls）。

三趟窗口（每趟一个进程，两条注入各读一次环境，所以两臂不能同乘一趟）：

一、控制臂：真拖一次（指针 press / 两次 move / release），两块视图各自那一格都长 0；同一趟里
   "改模型 1 不动模型 0 的行模型"那一臂也长 0。前提：那一下真的拖起来了（候选姿态握着那一根骨）、
   拖拽里没有新键（撤销深度不动）、行模型的那些行没变。
二、$MMDM_ROW_MODEL_EVERY_ASK_BUILDS=1（谁问谁拼，这一票之前的形状）：拖拽那一臂必红——两块视图那一格
   都长了，而且两块视图报的数字不再相同；产品自己那一行 [WARN] ... TEST INJECTION ... 在这趟的 stderr 上。
三、$MMDM_ROW_MODEL_KEY_IS_THE_MERGED_VERSION=1（键退回合并号）：改模型 1 之后回来看模型 0 那一臂必红；
   两趟交出的行模型文档逐字相同（注入只该多花一次拼装，不许改值）。

判不了什么：
- 不判一拍的墙钟（时长只进 bench）；不判像素。
- 不判"选择变化只重算可见行"：那是行过滤那一档的事（test_263 判它）。
- 不判"一块视图只问一次"：两块视图各自的那个数读的是会话那一格，问几次都只长拼装次数。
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

from door_support import door_script  # noqa: E402
from test_13_gui_shell import gui_environment  # noqa: E402
from test_253_the_current_model_is_a_cell_that_already_exists import with_second_model  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t356-two-views-one-row-model")
CLI = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
MODEL = "assets/fixtures/structure-groups.pmx"
MOTION = "assets/fixtures/structure-groups.vmd"
PAIR = "assets/fixtures/collision-pair.pmx"
PAIR_MOTION = "assets/fixtures/collision-pair.vmd"
PAIR_FRAME = 10
#: 被拖的那一根骨：它在这一台样机里有一个手柄。
DRAG_BONE = 1
#: 拖拽的那几步：按下、两次移动、松手（拖动里没有新键，落键要回车那一下）。
DRAG_STEPS = (("press", 0.0), ("move", 20.0), ("move", 40.0), ("release", 40.0))
EDIT_COMPONENT = "py"
EDIT_VALUE = 1.25
#: 两条反证：一条把"谁问谁拼"放回去，一条把键退回合并号。
PER_ASK = "MMDM_ROW_MODEL_EVERY_ASK_BUILDS"
MERGED_KEY = "MMDM_ROW_MODEL_KEY_IS_THE_MERGED_VERSION"
ARMS = (("plain", None), ("per-ask", PER_ASK), ("merged-key", MERGED_KEY))
INJECTIONS = (PER_ASK, MERGED_KEY)
TEST_INJECTION = "TEST INJECTION"
BUILD_MEANING = ("one version of one model is assembled once: a bracket that asks for the row model of a model"
                 " whose own edit version did not move assembles nothing")

SCRIPT = """
import json
import mmdm


def say(tag, payload):
    print("T356 " + tag + " " + json.dumps(payload, sort_keys=True, ensure_ascii=False))


def named(operator, **params):
    try:
        return mmdm.invoke_operator(operator, **params)
    except BaseException as exc:
        return {"ok": False, "refused": True, "said": type(exc).__name__ + ": " + str(exc).replace(chr(10), " ")}


def both_views():
    structure = named("structure_view").get("data") or {}
    time_view = named("time_view").get("data") or {}
    return {"structure_builds": structure.get("row_model_builds"),
            "time_builds": time_view.get("row_model_builds"),
            "structure_rows": structure.get("identities"),
            "time_rows": time_view.get("identities")}


def built(reading):
    return [reading.get("structure_builds"), reading.get("time_builds")]


@DOOR@

named("select_bone", index=@DRAG_BONE@)
pixel = named("pixel_of", bone=@DRAG_BONE@).get("data") or {}
before = both_views()
state_before = named("state").get("data") or {}
steps = []
for phase, offset in @DRAG_STEPS@:
    answer = named("gizmo_mouse", phase=phase, x=pixel.get("pixel_x") + offset, y=pixel.get("pixel_y"))
    steps.append({"phase": phase, "ok": bool(answer.get("ok")), "refusal": answer.get("said")})
after = both_views()
state_after = named("state").get("data") or {}
say("drag", {"pixel": [pixel.get("pixel_x"), pixel.get("pixel_y")], "steps": steps,
             "builds_before": built(before), "builds_after": built(after),
             "rows_before": before.get("structure_rows"), "rows_after": after.get("structure_rows"),
             "gesture_bones": state_after.get("gesture_bones"),
             "undo_before": state_before.get("undo_depth"), "undo_after": state_after.get("undo_depth")})

opened = named("open_project", path=@PROJECT@)
named("select_bone", index=1, model="#1")
first_document = named("row_model").get("data")
first = both_views()
named("row_model")
settled = both_views()
named("select_bone", index=1, model="#2")
second_document = named("row_model").get("data")
second = both_views()
edit = named("edit_pose", component=@EDIT_COMPONENT@, value=@EDIT_VALUE@)
second_document_after = named("row_model").get("data")
second_after = both_views()
named("select_bone", index=1, model="#1")
back_document = named("row_model").get("data")
back = both_views()
say("models", {"opened": bool(opened.get("ok")), "edit": bool(edit.get("ok")),
               "builds": {"standing": built(first), "settled": built(settled), "second": built(second),
                          "second_after_the_edit": built(second_after), "back": built(back)},
               "first_document": first_document, "first_document_again": back_document,
               "second_document": second_document, "second_document_after_the_edit": second_document_after,
               "first_rows": len((first_document or {}).get("rows") or []),
               "second_rows": len((second_document or {}).get("rows") or [])})
"""

TAG = re.compile(r"^T356 (?P<name>\S+) (?P<json>\{.*\})$")


def fold(text, limit=1200):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[limit * 0:limit]


def work(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def run_cli(*argv):
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("the command line program %s is missing; add it with: mise run build" % CLI)
    env = dict(os.environ)
    for name in INJECTIONS:
        env.pop(name, None)
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)


def a_two_model_project():
    """两模型工程：产品自己的 timeline_dump 存一份，再把第二段模型并进去（拼接只有一个实现）。"""
    one = work("one-model.project.json")
    two = work("two-model.project.json")
    proc = run_cli("timeline_dump", "--model", PAIR, "--motion", PAIR_MOTION, "--profile", "none",
                   "--scrub", str(PAIR_FRAME), "--output", work("one-model.json"), "--project-save", one)
    if proc.returncode != 0 or not os.path.isfile(one):
        raise AssertionError("the one-model project this module's setup needs cannot be built (%d): %s"
                             % (proc.returncode, fold(proc.stdout + proc.stderr)))
    with_second_model(one, two)
    return two


def script_text(project):
    return (SCRIPT.replace("@DOOR@", door_script(MODEL, MOTION))
            .replace("@DRAG_BONE@", str(DRAG_BONE))
            .replace("@DRAG_STEPS@", repr(DRAG_STEPS))
            .replace("@PROJECT@", repr(project))
            .replace("@EDIT_COMPONENT@", repr(EDIT_COMPONENT))
            .replace("@EDIT_VALUE@", repr(EDIT_VALUE)))


def run_arm(label, injection, project):
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    #   手柄像素与指针事件只有真窗口才有：离屏的空壳没有像素
    env["QT_QPA_PLATFORM"] = "windows"
    for name in INJECTIONS + ("MMDM_WINDOW_SYNC_HALF", "MMDM_OPERATOR_NO_ACCOUNTING",
                              "MMDM_OPERATOR_READING_ARM", "MMDM_RHI_BACKEND", "QT_WIDGETS_RHI_BACKEND"):
        env.pop(name, None)
    if injection is not None:
        env[injection] = "1"
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "the-two-views-%s.py" % label)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(script_text(project))
    return subprocess.run([environment.exe, "python", "--script", path], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env, cwd=ROOT)


_RUNS = {}


def the_run(label):
    if label not in _RUNS:
        project = a_two_model_project()
        injection = dict(ARMS)[label]
        proc = run_arm(label, injection, project)
        _RUNS[label] = {"label": label, "injection": injection, "proc": proc, "readings": readings(proc)}
    return _RUNS[label]


def readings(proc):
    out = []
    for line in (proc.stdout or "").splitlines():
        match = TAG.match(line.strip())
        if match is not None:
            out.append((match.group("name"), json.loads(match.group("json"))))
    return out


def the_text(run):
    return fold((run["proc"].stdout or "") + (run["proc"].stderr or ""))


def payload(run, name):
    for found, data in run["readings"]:
        if found == name:
            return data
    raise AssertionError("the window script printed no %r reading: %s" % (name, the_text(run)))


def both_numbers(reading):
    pair = reading if isinstance(reading, list) else None
    if pair is None or len(pair) != 2:
        raise AssertionError("the two views' build cells are %r: each view's reading has to carry how many row"
                             " models this session assembled (row_model_builds)" % (reading,))
    for value in pair:
        if isinstance(value, bool) or not isinstance(value, int):
            raise AssertionError("one of the two views carries no row_model_builds cell (%r): the criterion reads how"
                                 " many row models the session assembled, and both views read that one cell" % (pair,))
    return pair


def build_delta_problems(label, before, after, expected, where):
    """一处读数：这两块视图格子里各长了几份行模型。红里点名判什么 / 期望什么 / 实际拿到什么。"""
    start, end = both_numbers(before), both_numbers(after)
    problems = []
    for name, at, to in zip(("the structure view", "the time view"), start, end):
        if to - at == expected:
            continue
        problems.append("%s: %s assembled the row model %d time(s) across %s (%d -> %d); %s (expected %d,"
                        " got %d)" % (label, name, to - at, where, at, to, BUILD_MEANING, expected, to - at))
    return problems


class TheTwoViewsShareOneRowModel(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        run = the_run("plain")
        if run["proc"].returncode != 0:
            raise AssertionError("the window run this module reads ended rc=%d: %s"
                                 % (run["proc"].returncode, the_text(run)))
        drag = payload(run, "drag")
        print("[T356] the control arm: a real drag of bone %d at %r, the four pointer steps landed %r; the two views"
              " assembled %r -> %r; the candidate holds %r; undo %r -> %r"
              % (DRAG_BONE, drag.get("pixel"), [step.get("ok") for step in drag.get("steps") or []],
                 drag.get("builds_before"), drag.get("builds_after"), drag.get("gesture_bones"),
                 drag.get("undo_before"), drag.get("undo_after")))

    def test_a_real_drag_assembles_no_row_model_in_either_view(self):
        drag = payload(the_run("plain"), "drag")
        self.assertEqual([step.get("ok") for step in drag.get("steps") or []], [True] * len(DRAG_STEPS),
                         "the pointer steps this criterion drags with did not all land: %r"
                         % (drag.get("steps"),))
        self.assertTrue(drag.get("gesture_bones"),
                        "the drag left no candidate pose holding a bone (%r): then nothing was dragged and"
                        " 'a drag assembles nothing' would be judged on a drag that never happened"
                        % (drag.get("gesture_bones"),))
        self.assertEqual(drag.get("undo_before"), drag.get("undo_after"),
                         "the drag wrote a key (the undo depth moved %r -> %r): this bracket has to be a drag with"
                         " no new key in it, because a written key really does change the rows"
                         % (drag.get("undo_before"), drag.get("undo_after")))
        self.assertEqual(drag.get("rows_before"), drag.get("rows_after"),
                         "the rows the structure view draws moved across the drag (%d -> %d)"
                         % (len(drag.get("rows_before") or []), len(drag.get("rows_after") or [])))
        problems = build_delta_problems("one real drag", drag.get("builds_before"), drag.get("builds_after"), 0,
                                        "one drag with both views open")
        print("[T356] A: the drag's deltas are %r" % ([b - a for a, b in zip(both_numbers(drag.get("builds_before")),
                                                                              both_numbers(drag.get("builds_after")))],))
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(both_numbers(drag.get("builds_before")),
                         list(reversed(both_numbers(drag.get("builds_before")))),
                         "the two views started this bracket on two different numbers (%r): they were not reading"
                         " the same one row model" % (drag.get("builds_before"),))

    def test_an_edit_that_names_model_one_leaves_model_zero_s_assembly_alone(self):
        models = payload(the_run("plain"), "models")
        self.assertIs(models.get("opened"), True, "the two-model project did not open: %s" % the_text(the_run("plain")))
        self.assertIs(models.get("edit"), True, "writing one key on model 1 did not run: %s"
                                                % the_text(the_run("plain")))
        builds = models.get("builds") or {}
        print("[T356] B: standing %r, settled after a first ask %r, on model 1 %r, after the edit %r, back on model 0"
              " %r; model 0's document is the same one %s; model 1's moved %s"
              % (builds.get("standing"), builds.get("settled"), builds.get("second"),
                 builds.get("second_after_the_edit"), builds.get("back"),
                 models.get("first_document") == models.get("first_document_again"),
                 models.get("second_document") != models.get("second_document_after_the_edit")))
        self.assertGreater(int(models.get("first_rows") or 0), 1,
                           "model 0's row model carries %r row(s): %s"
                           % (models.get("first_rows"), the_text(the_run("plain"))))
        self.assertEqual(build_delta_problems("the ask that finds model 0 still there", builds.get("second_after_the_edit"),
                                              builds.get("back"), 0, "an edit that named model 1"), [])
        self.assertEqual(models.get("first_document"), models.get("first_document_again"),
                         "model 0's row model came back as a different document after an edit that named model 1")
        self.assertNotEqual(models.get("second_document"), models.get("second_document_after_the_edit"),
                            "the edit that named model 1 left its row model byte for byte what it was: then the"
                            " bracket above reads a value that never moves")


class TheInjectionsAreRed(unittest.TestCase):

    def test_every_ask_builds_makes_the_drag_bracket_red(self):
        run = the_run("per-ask")
        self.assertEqual(run["proc"].returncode, 0, "the injected window run ended rc=%d: %s"
                                                   % (run["proc"].returncode, the_text(run)))
        drag = payload(run, "drag")
        problems = build_delta_problems("the injected drag", drag.get("builds_before"), drag.get("builds_after"), 0,
                                        "one drag with both views open")
        print("[T356] C: injected per-ask: the two views assembled %r -> %r (%r); the red this arm is: %r"
              % (drag.get("builds_before"), drag.get("builds_after"),
                 [b - a for a, b in zip(both_numbers(drag.get("builds_before")),
                                        both_numbers(drag.get("builds_after")))], problems))
        self.assertTrue(problems, "with every ask building its own row model the drag bracket is still green: this"
                                  " criterion cannot tell one shared row model from a copy per view")
        self.assertIn("expected 0, got", problems[0], problems[0])

    def test_the_merged_key_makes_the_model_bracket_red(self):
        run = the_run("merged-key")
        self.assertEqual(run["proc"].returncode, 0, "the injected window run ended rc=%d: %s"
                                                   % (run["proc"].returncode, the_text(run)))
        models = payload(run, "models") or {}
        builds = models.get("builds") or {}
        problems = build_delta_problems("the injected come-back", builds.get("second_after_the_edit"),
                                        builds.get("back"), 0, "an edit that named model 1")
        print("[T356] D: injected merged key: the two views assembled back %r after the edit that named model 1"
              " (%r -> %r); the red this arm is: %r"
              % (builds.get("back"), builds.get("second_after_the_edit"), builds.get("back"), problems))
        self.assertTrue(problems, "with the merged edit version as the key, an edit that names model 1 still leaves"
                                  " model 0's row model alone: this criterion cannot tell the two keys apart")
        self.assertIn("expected 0, got", problems[0], problems[0])

    def test_the_product_says_both_injections_are_on(self):
        for label, variable in (("per-ask", PER_ASK), ("merged-key", MERGED_KEY)):
            run = the_run(label)
            lines = [line for line in (run["proc"].stderr or "").splitlines()
                     if "[WARN]" in line and TEST_INJECTION in line]
            print("[T356] E: %s: %r" % (label, lines[:1]))
            self.assertEqual(len(lines), 1, "the injected run printed %d '[WARN] ... TEST INJECTION ...' line(s): %s"
                                            % (len(lines), the_text(run)))
            self.assertIn(variable, lines[0], lines[0])

    def test_the_two_arms_hand_over_the_same_documents(self):
        plain = payload(the_run("plain"), "models") or {}
        self.assertTrue((plain.get("first_document") or {}).get("rows"),
                        "the control arm handed over no row at all for model 0: two absent documents are equal, so"
                        " this comparison would be about nothing")
        self.assertTrue((plain.get("second_document") or {}).get("rows"),
                        "the control arm handed over no row at all for model 1")
        for label in ("merged-key", "per-ask"):
            injected = payload(the_run(label), "models") or {}
            print("[T356] F: %s: model 0's document is the control arm's one %s; model 1's %s"
                  % (label, injected.get("first_document") == plain.get("first_document"),
                     injected.get("second_document") == plain.get("second_document")))
            self.assertEqual(injected.get("first_document"), plain.get("first_document"),
                             "%s: the injected run handed over another document for model 0 than the control arm:"
                             " the injection may cost one more assembly, it may not change the value" % label)
            self.assertEqual(injected.get("second_document"), plain.get("second_document"),
                             "%s: the injected run handed over another document for model 1 than the control arm"
                             % label)


if __name__ == "__main__":
    unittest.main(verbosity=2)
