#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 这一支判的是两块视图在真拖拽里各拼了几份行模型，一步都离不开真窗口。
"""票 18 的窗口那一半：真拖一次而两块视图都开着，两块视图的行模型构建次数各加 0。

今天结构视图每一次刷新都现拼一份行模型（一次拖拽 = 几个指针事件 = 几份），时间视图按会话的合并编辑版本
记自己那一份。这一票之后两块视图问的是会话手里同一格：一版拼一份，拖拽里没有新键，所以一次拖拽两份都
不拼。读数只有一格：两块视图各自的读数都报会话那一格一共拼了几份（row_model 相位那一格的 calls）。

这一趟窗口判三件事：

一、真拖一次（指针 press / 两次 move / release），两块视图各自那一格都长 0。前提：那一下真的拖起来了
   （候选姿态握着那一根骨）、拖拽里没有新键（撤销深度不动）、行模型的那些行没变。
二、这一版是会话的"这几份模型"：换当前模型一份都不拼，交回的文档逐字相同；任意一份模型自己写了键之后
   再问，拼一份，文档变了（第二份的正控）；改完之后回到第一份再问，一份都不拼，交回的还是改过的那一份。
三、反证从判据这一侧伪造：把两块视图交出的拼装次数改坏（拖拽里长了一份），判定函数必红并点名期望 0、
   实际拿到多少。产品里没有为了让判据变红的开关。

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
BUILD_MEANING = ("one version of the session's models is assembled once: a bracket that asks for the row"
                 " model while no model's own edit version moved assembles nothing")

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
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=dict(os.environ))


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


def run_arm(label, project):
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    #   手柄像素与指针事件只有真窗口才有：离屏的空壳没有像素
    env["QT_QPA_PLATFORM"] = "windows"
    for name in ("MMDM_WINDOW_SYNC_HALF", "MMDM_OPERATOR_NO_ACCOUNTING",
                 "MMDM_OPERATOR_READING_ARM", "MMDM_RHI_BACKEND", "QT_WIDGETS_RHI_BACKEND"):
        env.pop(name, None)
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
        proc = run_arm(label, project)
        _RUNS[label] = {"label": label, "proc": proc, "readings": readings(proc)}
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

    def test_a_model_switch_assembles_nothing_and_moves_no_row(self):
        models = payload(the_run("plain"), "models")
        self.assertIs(models.get("opened"), True, "the two-model project did not open: %s" % the_text(the_run("plain")))
        builds = models.get("builds") or {}
        print("[T356] B: settled after a first ask %r, on model 1 %r; the document is the same one %s"
              % (builds.get("settled"), builds.get("second"),
                 models.get("first_document") == models.get("second_document")))
        self.assertGreater(int(models.get("first_rows") or 0), 1,
                           "the row model carries %r row(s): %s"
                           % (models.get("first_rows"), the_text(the_run("plain"))))
        self.assertEqual(build_delta_problems("moving the current model", builds.get("settled"), builds.get("second"),
                                              0, "a current-model switch"), [])
        self.assertEqual(models.get("first_document"), models.get("second_document"),
                         "the row model changed when the current model moved: it is the session's table of every"
                         " model, so the model the selection stands on is not its key")

    def test_an_edit_on_either_model_moves_the_session_s_version(self):
        models = payload(the_run("plain"), "models")
        self.assertIs(models.get("edit"), True, "writing one key on model 1 did not run: %s"
                                                % the_text(the_run("plain")))
        builds = models.get("builds") or {}
        print("[T356] C: after the edit %r, back on model 0 %r; the document moved %s, and the hit is the edited one"
              " %s" % (builds.get("second_after_the_edit"), builds.get("back"),
                       models.get("second_document") != models.get("second_document_after_the_edit"),
                       models.get("first_document_again") == models.get("second_document_after_the_edit")))
        self.assertEqual(build_delta_problems("the edit on model 1", builds.get("second"),
                                              builds.get("second_after_the_edit"), 1,
                                              "an edit on one of the models"), [])
        self.assertNotEqual(models.get("second_document"), models.get("second_document_after_the_edit"),
                            "the edit on model 1 left the row model byte for byte what it was: then the bracket"
                            " above reads a value that never moves")
        self.assertEqual(build_delta_problems("the same version asked again on model 0",
                                              builds.get("second_after_the_edit"), builds.get("back"), 0,
                                              "one version after an edit"), [])
        self.assertEqual(models.get("first_document_again"), models.get("second_document_after_the_edit"),
                         "the row model this version already assembled came back as a different document when it was"
                         " asked again on another model: the hit has to be the same bytes")


class AForgedBuildReadingIsRed(unittest.TestCase):
    """反证从判据这一侧伪造：把两块视图交出的拼装次数改坏，拖拽那条判定函数必红并点名期望 0。"""

    def test_a_drag_that_grew_a_build_reading_is_red(self):
        self.assertEqual(build_delta_problems("the control", [3, 3], [3, 3], 0, "one drag"), [],
                         "the control reading is judged red")
        problems = build_delta_problems("a forged drag", [3, 3], [4, 3], 0, "one drag with both views open")
        self.assertTrue(problems, "a reading that says the structure view assembled one row model across a drag is"
                                  " judged green: this criterion cannot tell a hit from an assembly")
        self.assertIn("the structure view", problems[0], problems[0])
        self.assertIn("expected 0, got 1", problems[0], problems[0])
        print("[T356] D: %s" % problems[0][:240])


if __name__ == "__main__":
    unittest.main(verbosity=2)
