#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 属性面板哪一页摆在面板上只住在链接了界面层的那个程序里（widgets 与 properties_field
#   都是窗口那一半的算子），所以本模块起一次窗口进程（一份脚本走完整串），预算在 tests/window_ledger.py 里。
"""属性面板只摆有主语的那一页：选择站在谁身上，那一页就在；别的页连同它自己的标题一起收起来。

一次 offscreen 窗口进程（一份脚本走完整串）：装一份模型、站到第 0 帧，然后四种选择各读一次面板自己的读数
（widgets 的 properties 里那几格），并在收起来的那一页的格子上各打一次字。

一、什么都没选中：四页全不在（bone / transform / morph / camera 都是 false），相机那一页那句话也是空的；
二、相机是选择：相机页在，骨页与它里面那七格不在，形态页不在；往相机那一格打 60 进得去，面板也读 60；
   同一时刻往骨那一格打 1.5 被具名拒绝；
三、骨是选择：骨页与那七格在，相机页不在；往相机那一格打 60 被具名拒绝，答案说的是会话事实（选择不站在
   场景相机上），不是"某个控件灰了 / 关了 / 禁用了"；同一时刻往骨那一格打 1.5 进得去；
四、形态是选择：形态页在，骨页与相机页不在。

期望值来自票面（这次改动问的就是"哪些页该在、哪些格该收"）与资产：选择站在谁身上由 state 那几格回答
（镜头轨只有一行、模型只有一份），页在不在由面板自己报。判据不读 src/ 下的文本，不取时间，不判任何像素。

判不了的：页涨落时停靠区高度跳一下（那是 Qt 的版式，票面已经接受）：这里判的是读数，不是版式。
"""
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from door_support import door_script  # noqa: E402
from test_13_gui_shell import gui_environment, text_of  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t397-the-panel-shows-only-the-page-that-applies")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
#: 一份带骨的模型、一份它自己的动作：骨那一页与形态那一页都要求"这份模型里有那一行"。
MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")
MOTION = os.path.join(FIXTURES, "single-leg-ik.vmd")

#: 站到哪一帧：第 0 帧，与动作自己的第一帧同一个。
FRAME = 0
#: 骨那一行与形态那一行：这份模型的第一根骨与它唯一的那一条形态。
BONE = "bone:0"
MORPH = "morph:0"
CAMERA = "camera:0"

MARK = "[[T397]] "

#: 四页的名字：面板自己报的那几个格。
SECTIONS = ("bone", "transform", "morph", "camera")

#: 每种选择该摆出来的那几页：期望来自票面（页跟着它的主语走），不是被测实现自己报的。
NOTHING_ON = {"bone": False, "transform": False, "morph": False, "camera": False}
CAMERA_ON = {"bone": False, "transform": False, "morph": False, "camera": True}
BONE_ON = {"bone": True, "transform": True, "morph": False, "camera": False}
MORPH_ON = {"bone": False, "transform": False, "morph": True, "camera": False}

#: 打进去的两个数：相机那一格是面板给人看的正距离，骨那一格是位置 X。
CAMERA_TEXT = "60"
BONE_TEXT = "1.5"

#: 收起来的那一页拒绝时该说的会话事实（票面点名的那一句）。
CAMERA_FACT = "the scene camera is not what the selection stands on"
BONE_FACT = "a bone is not what the selection stands on"

#: 一句拒绝里不许出现的字：票面要求它说会话事实，不说某个控件灰了、关了、禁用了。
BANNED = ("grey", "gray", "disabled", "closed")

SCRIPT = r'''
import json
import mmdm

def named(the_operator, **params):
    try:
        answer = mmdm.invoke_operator(the_operator, **params)
    except BaseException as exc:
        return {"ok": False, "said": type(exc).__name__ + ": " + str(exc), "data": {}}
    lines = " ".join(str(line) for line in (answer.get("log") or []))
    return {"ok": bool(answer.get("ok")),
            "said": (str(answer.get("message") or "") + " " + lines).strip(),
            "data": answer.get("data") if isinstance(answer.get("data"), dict) else {}}


def panel():
    properties = (named("widgets").get("data") or {}).get("properties") or {}
    visible = properties.get("visible") or {}
    camera = properties.get("camera") or {}
    camera_values = {}
    for entry in camera.get("values") or []:
        camera_values[entry.get("component")] = entry.get("value")
    pose_values = {}
    for entry in properties.get("values") or []:
        pose_values[entry.get("component")] = entry.get("value")
    return {"visible": dict((name, visible.get(name)) for name in @SECTIONS@),
            "camera_line": camera.get("line"),
            "has_camera": camera.get("has_camera"),
            "has_bone": properties.get("has_bone"),
            "has_morph": properties.get("has_morph"),
            "camera_distance": camera_values.get("camera_distance"),
            "pose_px": pose_values.get("px")}


def state():
    cells = named("state").get("data") or {}
    return dict((name, cells.get(name)) for name in
                ("selected_camera", "selected_bone", "selected_morphs", "undo_depth", "undo_cursor",
                 "candidate_poses", "frame"))


def attempt(component, text):
    """一次打字：它自己的答案 + 打之前之后各一份面板与状态（拒绝时两边必须一样）。"""
    before = {"panel": panel(), "state": state()}
    answer = named("properties_field", component=component, phase="typing", text=text)
    after = {"panel": panel(), "state": state()}
    return {"answer": answer, "before": before, "after": after, "text": text}


def say(tag, payload):
    print(@MARK@ + json.dumps({"tag": tag, "payload": payload}, ensure_ascii=False, sort_keys=True), flush=True)


@DOOR@
named("set_frame", frame=@FRAME@)
named("select_row", row="model:0")
say("nothing", {"panel": panel(), "state": state()})
say("nothing-camera", attempt("camera_distance", @CAMERA_TEXT@))

named("select_row", row=@CAMERA_ROW@)
say("camera", {"panel": panel(), "state": state()})
say("camera-typed", attempt("camera_distance", @CAMERA_TEXT@))
named("discard_candidate_pose")
say("camera-bone", attempt("px", @BONE_TEXT@))

named("select_row", row=@BONE_ROW@)
say("bone", {"panel": panel(), "state": state()})
say("bone-camera", attempt("camera_distance", @CAMERA_TEXT@))
say("bone-typed", attempt("px", @BONE_TEXT@))
named("discard_candidate_pose")

named("select_row", row=@MORPH_ROW@)
say("morph", {"panel": panel(), "state": state()})
'''


def script_text():
    return (SCRIPT
            .replace("@DOOR@", door_script(MODEL, MOTION))
            .replace("@SECTIONS@", repr(list(SECTIONS)))
            .replace("@FRAME@", str(FRAME))
            .replace("@CAMERA_TEXT@", repr(CAMERA_TEXT))
            .replace("@BONE_TEXT@", repr(BONE_TEXT))
            .replace("@CAMERA_ROW@", repr(CAMERA))
            .replace("@BONE_ROW@", repr(BONE))
            .replace("@MORPH_ROW@", repr(MORPH))
            .replace("@MARK@", repr(MARK)))


def run_the_window():
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    env["MMDM_DATA_DIR"] = TMP
    for name in ("MMDM_UI_LANG", "MMDM_UI_LANG_CLICKS", "MMDM_FILE_DIALOG_ANSWERS"):
        env.pop(name, None)
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "the-pages.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(script_text())
    return subprocess.run([environment.exe, "python", "--profile", "none", "--script", path],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=env, cwd=ROOT)


def fold(text, limit=3000):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def facts_of(blob):
    out = {}
    for raw in (blob or "").splitlines():
        if not raw.startswith(MARK):
            continue
        record = json.loads(raw[len(MARK):])
        out[record["tag"]] = record["payload"]
    return out


# --- 判词 ------------------------------------------------------------------------------------------

def page_problems(page, wanted, what):
    """面板自己报的那四页对着这一次选择该有的那几页 -> [点名的行]（空 = 都对）。"""
    if not isinstance(page, dict):
        return ["%s: this window answered no properties reading at all: %r" % (what, page)]
    visible = page.get("visible")
    if not isinstance(visible, dict):
        return ["%s: the properties reading carries no per-page visibility answer (it says %r)"
                % (what, page)]
    problems = []
    for name in SECTIONS:
        if name not in visible:
            problems.append("%s: the properties reading answers nothing for the %r page (it answers %r)"
                            % (what, name, sorted(visible)))
            continue
        reported = visible.get(name)
        if not isinstance(reported, bool):
            problems.append("%s: the %r page reports %r, and a page is either on the panel or not"
                            % (what, name, reported))
            continue
        if reported is not wanted[name]:
            problems.append("%s: the %s page reports visible=%r and this selection should have it %r"
                            % (what, name, reported, wanted[name]))
    return problems


def hidden_typing_problems(opened, component, fact):
    """往收起来的那一页的格子上打字：被具名拒绝、说的是会话事实、一个数都没写。空 = 都对。"""
    problems = []
    answer = (opened or {}).get("answer") or {}
    before = (opened or {}).get("before") or {}
    after = (opened or {}).get("after") or {}
    if answer.get("ok") is not False:
        problems.append("typing %r into the %r cell was accepted while that cell's page is not on the panel"
                        % ((opened or {}).get("text"), component))
        return problems
    said = str(answer.get("said") or "")
    for wanted in (component, fact, "NOTHING"):
        if wanted not in said:
            problems.append("the refusal of the %r cell does not say %r (it says %r)"
                            % (component, wanted, said[:400]))
    lowered = said.lower()
    for banned in BANNED:
        if banned in lowered:
            problems.append("the refusal of the %r cell still talks about a control being %r (it says %r)"
                            % (component, banned, said[:400]))
    for cell in ("undo_depth", "undo_cursor", "candidate_poses", "frame"):
        here = (after.get("state") or {}).get(cell)
        there = (before.get("state") or {}).get(cell)
        if here != there:
            problems.append("the refused typing moved the session's %s (%r -> %r): a field that is not on the"
                            " panel wrote something" % (cell, there, here))
    if (after.get("panel") or {}) != (before.get("panel") or {}):
        problems.append("the refused typing changed the panel's own reading (%r -> %r)"
                        % (before.get("panel"), after.get("panel")))
    return problems


def typed_through_problems(opened, component, expected):
    """往摆在面板上的那格打字：答案绿、面板读到的就是打的数（正控）。空 = 都对。"""
    problems = []
    answer = (opened or {}).get("answer") or {}
    if answer.get("ok") is not True:
        problems.append("typing %r into the %r cell was refused while that cell's page is on the panel (%r)"
                        % ((opened or {}).get("text"), component, str(answer.get("said"))[:400]))
        return problems
    panel = (opened or {}).get("after", {}).get("panel") or {}
    reported = panel.get("camera_distance") if component == "camera_distance" else panel.get("pose_px")
    if reported is None or abs(float(reported) - float(expected)) > 1.0e-6:
        problems.append("the %r cell reads %r after %r was typed into it and its page is on the panel"
                        % (component, reported, (opened or {}).get("text")))
    return problems


def empty_camera_line_problems(page, what):
    """没有相机页的时候那一页一句提示都不留。空 = 都对。"""
    if not isinstance(page, dict):
        return ["%s: this window answered no properties reading at all: %r" % (what, page)]
    line = page.get("camera_line")
    if line:
        return ["%s: the camera page is not on the panel and it still carries the sentence %r: a hint that"
                " explains a page nobody sees is the same problem as the page" % (what, line)]
    return []


class ThePanelShowsOnlyThePageThatAppliesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = run_the_window()
        cls.blob = text_of(cls.proc)
        cls.facts = facts_of(cls.proc.stdout or "")
        if not cls.facts:
            raise AssertionError("the window run printed no fact line (rc=%r):\n%s"
                                 % (cls.proc.returncode, fold(cls.blob)))
        cls.green = cls.proc.returncode == 0

    def fact(self, tag):
        if not self.green:
            raise AssertionError("the window run did not end green (rc=%r):\n%s"
                                 % (self.proc.returncode, fold(self.blob)))
        self.assertIn(tag, self.facts, "this run reported no %r arm (it reported %r)"
                      % (tag, sorted(self.facts)))
        return self.facts[tag]

    def test_A_nothing_selected_leaves_only_the_header_cells(self):
        arm = self.fact("nothing")
        page = arm.get("panel") or {}
        state = arm.get("state") or {}
        print("[t397] nothing selected: visible=%r camera_line=%r selected_bone=%r selected_camera=%r"
              % (page.get("visible"), page.get("camera_line"), state.get("selected_bone"),
                 state.get("selected_camera")))
        self.assertIn(state.get("selected_bone"), (-1, None),
                      "this arm is not the empty selection: state says selected_bone=%r"
                      % (state.get("selected_bone"),))
        self.assertIs(state.get("selected_camera"), False,
                      "this arm is not the empty selection: state says selected_camera=%r"
                      % (state.get("selected_camera"),))
        problems = page_problems(page, NOTHING_ON, "nothing selected")
        problems += empty_camera_line_problems(page, "nothing selected")
        problems += hidden_typing_problems(self.fact("nothing-camera"), "camera_distance", CAMERA_FACT)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_B_the_camera_selected_shows_the_camera_page_alone(self):
        arm = self.fact("camera")
        page = arm.get("panel") or {}
        state = arm.get("state") or {}
        print("[t397] camera selected: visible=%r camera_line=%r selected_bone=%r selected_camera=%r"
              % (page.get("visible"), page.get("camera_line"), state.get("selected_bone"),
                 state.get("selected_camera")))
        self.assertIs(state.get("selected_camera"), True,
                      "the camera row did not put the camera in the selection: %r" % (state,))
        problems = page_problems(page, CAMERA_ON, "the camera selected")
        problems += typed_through_problems(self.fact("camera-typed"), "camera_distance", CAMERA_TEXT)
        problems += hidden_typing_problems(self.fact("camera-bone"), "px", BONE_FACT)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_C_the_bone_selected_shows_the_bone_page_and_hides_the_camera_page(self):
        arm = self.fact("bone")
        page = arm.get("panel") or {}
        state = arm.get("state") or {}
        print("[t397] bone selected: visible=%r camera_line=%r selected_bone=%r selected_camera=%r"
              % (page.get("visible"), page.get("camera_line"), state.get("selected_bone"),
                 state.get("selected_camera")))
        selected = state.get("selected_bone")
        selected = -1 if selected is None else int(selected)
        self.assertGreaterEqual(selected, 0,
                                "the bone row did not put a bone in the selection: %r" % (state,))
        self.assertIs(state.get("selected_camera"), False,
                      "a bone row left the camera in the selection: %r" % (state,))
        problems = page_problems(page, BONE_ON, "the bone selected")
        problems += empty_camera_line_problems(page, "the bone selected")
        problems += hidden_typing_problems(self.fact("bone-camera"), "camera_distance", CAMERA_FACT)
        problems += typed_through_problems(self.fact("bone-typed"), "px", BONE_TEXT)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_D_the_morph_selected_shows_the_morph_page_alone(self):
        arm = self.fact("morph")
        page = arm.get("panel") or {}
        state = arm.get("state") or {}
        print("[t397] morph selected: visible=%r selected_morphs=%r selected_bone=%r"
              % (page.get("visible"), state.get("selected_morphs"), state.get("selected_bone")))
        self.assertTrue(state.get("selected_morphs"),
                        "the morph row did not put a morph in the selection: %r" % (state,))
        problems = page_problems(page, MORPH_ON, "the morph selected")
        problems += empty_camera_line_problems(page, "the morph selected")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_E_the_same_judgement_turns_red_on_the_other_visibility_answer(self):
        nothing = (self.fact("nothing").get("panel") or {})
        camera = (self.fact("camera").get("panel") or {})
        bone = (self.fact("bone").get("panel") or {})
        morph = (self.fact("morph").get("panel") or {})
        self.assertEqual(page_problems(nothing, NOTHING_ON, "nothing selected"), [],
                         "the control reading for the empty selection is already red: %r" % (nothing,))
        self.assertEqual(page_problems(camera, CAMERA_ON, "the camera selected"), [],
                         "the control reading for the camera is already red: %r" % (camera,))
        #  反证一：把另一条选择的可见性答案喂给同一个判据（相机那一份读数当作"什么都没选中"）。
        self.assertNotEqual(page_problems(dict(camera, visible=dict(camera["visible"])), NOTHING_ON,
                                          "the camera's own answer judged as the empty selection"), [],
                            "the reading that shows the camera page was accepted as the empty selection")
        #  反证二：两张页的答案对调（骨与相机），判据必须点名两页都不对。
        swapped = {"bone": bone["visible"]["camera"], "transform": bone["visible"]["camera"],
                   "morph": bone["visible"]["morph"], "camera": bone["visible"]["bone"]}
        self.assertNotEqual(page_problems(dict(bone, visible=swapped), BONE_ON, "the swapped answer"), [],
                            "a reading with the bone and camera pages swapped was accepted")
        #  反证三：少答一页（答案里没有 transform 这一格）也必须红并点名。
        short = dict(bone["visible"])
        short.pop("transform", None)
        self.assertNotEqual(page_problems(dict(bone, visible=short), BONE_ON, "an answer with a page missing"),
                            [], "a reading that answers nothing for the transform page was accepted")
        #  反证四：拒绝那一条判据——把同一格上被接受的那一次喂进去，它必须红。
        self.assertEqual(hidden_typing_problems(self.fact("bone-camera"), "camera_distance", CAMERA_FACT), [],
                         "the control refusal reading is already red: %r" % (self.fact("bone-camera"),))
        self.assertNotEqual(hidden_typing_problems(self.fact("camera-typed"), "camera_distance", CAMERA_FACT), [],
                            "an accepted typing was accepted as 'the hidden field refused it'")
        #  反证五：把拒绝的判词换成"控件关了"那种话，判据必须红。
        doctored = json.loads(json.dumps(self.fact("bone-camera")))
        doctored["answer"]["said"] = ("the properties field 'camera_distance': it is closed and disabled, so"
                                      " NOTHING was written")
        self.assertNotEqual(hidden_typing_problems(doctored, "camera_distance", CAMERA_FACT), [],
                            "a refusal that refers to a control being closed / disabled was accepted")
        #  反证六：把那一页那句提示塞回去，判据必须红。
        self.assertNotEqual(empty_camera_line_problems(dict(nothing, camera_line="the scene camera is not the"
                                                            " selection: its row or its gaze dot selects it"),
                                                       "nothing selected"), [],
                            "a camera page that is not on the panel and still carries a sentence was accepted")
        print("[t397] six forged readings each went red on the same judgements")


if __name__ == "__main__":
    unittest.main(verbosity=2)
