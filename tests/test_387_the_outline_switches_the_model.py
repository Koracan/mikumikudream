#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 这一支判的是大纲视图这一面：点另一份模型的骨、点模型行、跨模型加选被拒绝，以及这些动作不亮未存盘。
#   两块视图的读数（结构视图与会话状态）只在真窗口里同时存在，所以它一步都离不开窗口。
"""票 07：大纲是编辑面——点别人就是站到别人身上；点谁就把谁那一行画成选中。

一扇窗口走完整串，每一臂只读它自己那一步的格子：

一、点另一份模型的骨（与形态）：当前模型换成那一份、那一根成为唯一的选中，结构视图与会话状态两处读数一致。
二、点后面那一份的模型行：站到那一份上，选择按点击替换；之后清空选择，当前模型仍是那一份。
三、Ctrl 与 Shift 的跨模型加选被拒绝并点名理由：选择与当前模型都不动（Shift 的连选在控件那一侧是同一串
   加选，它跨模型时整个动作只交出去被拒绝的那一行；这一段在无头那一路没有把鼠标交给结构视图的缝，
   这里判的是两个入口共用的那一处拒绝）。
四、这一串动作不进撤销栈、也不亮未存盘（存盘之后读的 undo_depth 与 dirty）。
五、点镜头那一行：选中的是场景相机，结构视图读数里画成选中的恰好就是 camera:0 那一行。
六、点控制器那一行：选中的是那个控制器，画成选中的恰好就是它那一行（controller:0）。这一臂的现场是
   一份工程：产品存下它，这一臂把唯一那条非骨控制器轨道写进那份动作，再让窗口打开它。

期望值来自资产与决定记录：两根骨的名字与身份由 tests/fixture_bytes.py 自己解析那两份 PMX 的字节得出；
镜头那一行的身份 camera:0 与控制器那一行按行身份拼法带的下标都来自决定记录与这一臂自己写进工程的那份动作。
反证在 TheJudgementItselfTest：同一套判据喂给它自己的坏读数（同一份读数喂两次、当前模型改回去、
两处读数换成不同步的那一份、撤销深度加一格、理由里的模型换成另一个、以及旧那一份只认骨与形态的映射），
每一条都必须红。

判不了的：结构视图里 Shift 连选那一段真的由键盘修饰键算出来（无头那一路没有把鼠标交给结构视图的缝，
判的是两个入口共用的那一处拒绝）；模型行被画成选中（那是像素，见 test_213）。
"""
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _extra in (HERE, os.path.join(ROOT, "tools")):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

import fixture_bytes as fb  # noqa: E402
from door_support import door_script  # noqa: E402
from test_13_gui_shell import gui_environment, text_of  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t387-the-outline-switches-the-model")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
FIRST_MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
FIRST_MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
#: 第二份带着自己的 PMX IK：换成它时若有什么东西顺手写了编辑数据（派生一张约束图就是那一种），未存盘会亮。
SECOND_MODEL = os.path.join(FIXTURES, "structure-groups.pmx")
PROJECT = os.path.join(TMP, "two-models.project.json")

#: 两处点击落在同一号骨上：两份资产的第二根骨名字不同（棒 / 左腕），所以"现在选的是谁那一根"读得出来。
FIRST_BONE = 2
SECOND_BONE = 2
#: 第一臂之前先选中的那一根（第一份模型的另一个号）：它的存在让"一次点击替换整组"读得出来。
STANDING_BONE = 1
#: 镜头那一行没有模型维度（一份场景一台相机）：ADR 具名的身份就是这一串。
CAMERA_ROW = "camera:0"
#: 控制器那一行的身份按行身份那套拼法带下标：写进工程的那份动作里只有一条非骨控制器轨道，所以是 0。
CONTROLLER_ROW = "controller:0"
CONTROLLER = "arm.ik.target"
CONTROLLER_PARENT = "上半身"
CONTROLLER_REST = [0.0, 9.0, 3.0]
#: 控制器那一臂的现场：一份带着手臂的样机与它自己的动作，工程由产品存下、由这一臂写进那条控制器轨道。
CONTENT_MODEL = os.path.join(FIXTURES, "content-rich.pmx")
CONTENT_MOTION = os.path.join(FIXTURES, "chain-hang.vmd")
BASE_PROJECT = os.path.join(TMP, "one-controller-base.project.json")
CONTROLLER_PROJECT = os.path.join(TMP, "one-controller.project.json")

MARK = "T387 "

SCRIPT = r'''
import json
import mmdm

SECOND = @SECOND@
PROJECT = @PROJECT@
FIRST_BONE = @FIRST_BONE@
SECOND_BONE = @SECOND_BONE@
STANDING_BONE = @STANDING_BONE@
CAMERA_ROW = @CAMERA_ROW@
CONTROLLER_ROW = @CONTROLLER_ROW@
CONTROLLER = @CONTROLLER@
CONTROLLER_PARENT = @CONTROLLER_PARENT@
CONTROLLER_REST = @CONTROLLER_REST@
CONTENT_MODEL = @CONTENT_MODEL@
CONTENT_MOTION = @CONTENT_MOTION@
BASE_PROJECT = @BASE_PROJECT@
CONTROLLER_PROJECT = @CONTROLLER_PROJECT@


def state():
    cells = mmdm.invoke_operator("state")["data"]
    return {"model_index": cells.get("model_index"), "model_identity": cells.get("model_identity"),
            "selected_bone": cells.get("selected_bone"), "selected_bone_name": cells.get("selected_bone_name"),
            "selected_bones": cells.get("selected_bones"), "selected_morph": cells.get("selected_morph"),
            "selected_morphs": cells.get("selected_morphs"), "selected_camera": cells.get("selected_camera"),
            "instances": cells.get("instances"),
            "undo_depth": cells.get("undo_depth"), "undo_cursor": cells.get("undo_cursor"),
            "dirty": cells.get("dirty")}


def view():
    cells = mmdm.invoke_operator("structure_view")["data"]
    return {"selected_rows": cells.get("selected_rows"),
            "selected_row_identities": cells.get("selected_row_identities"),
            "selected_identities": cells.get("selected_identities"),
            "selected_identity": cells.get("selected_identity"),
            "session_selected_identity": cells.get("session_selected_identity"),
            "selection_matches_the_session": cells.get("selection_matches_the_session")}


def load(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def store(path, document):
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(document, handle, ensure_ascii=False)


def call(name, **params):
    """一次调用：被拒绝也接着跑（红要红在判据那一句上，不红在脚本的半路退出上）。"""
    try:
        answer = mmdm.invoke_operator(name, **params)
        return {"ok": bool(answer.get("ok")), "refused": False, "said": ""}
    except BaseException as exc:
        return {"ok": False, "refused": True,
                "said": type(exc).__name__ + ": " + str(exc).replace(chr(10), " ")}


def say(tag, **cells):
    print(@MARK@ + tag + " " + json.dumps(cells, ensure_ascii=False, sort_keys=True))


@DOOR@
call("add_model", path=SECOND)
saved = call("save_project", path=PROJECT)
say("saved", answer=saved, state=state())

# 一、点另一份模型的骨
call("structure_row", row="model:0")
call("structure_row", row="bone:%d" % STANDING_BONE)
say("before-bone", state=state(), view=view())
bone = call("structure_row", row="model:1/bone:%d" % SECOND_BONE)
say("bone-switch", answer=bone, state=state(), view=view())

# 一（续）、点另一份模型的形态行：形态行不是骨，换模型这一步一样得先发生
call("structure_row", row="model:0")
call("structure_row", row="bone:%d" % STANDING_BONE)
say("before-morph", state=state(), view=view())
rows = mmdm.invoke_operator("row_model")["data"]["rows"]
morph_rows = [one for one in rows
              if one.get("kind") == "morph" and str(one.get("identity") or "").startswith("model:1/")]
say("morph-row", rows=[{"identity": one.get("identity"), "name": one.get("name")} for one in morph_rows])
clicked = call("structure_row", row=morph_rows[0]["identity"])
say("morph-switch", answer=clicked, state=state(), view=view())

# 二、点后面那一份的模型行；之后清空选择
call("structure_row", row="model:0")
call("structure_row", row="bone:%d" % STANDING_BONE)
say("before-model-row", state=state(), view=view())
row = call("structure_row", row="model:1")
say("model-row", answer=row, state=state(), view=view())
cleared = call("select_model")
say("cleared", answer=cleared, state=state(), view=view())

# 三、Ctrl 与 Shift 的跨模型加选：两个入口共用的那一处拒绝
call("structure_row", row="model:0")
call("structure_row", row="bone:%d" % STANDING_BONE)
say("before-refusal", state=state(), view=view())
ctrl = call("structure_row", row="model:1/bone:%d" % SECOND_BONE, mode="add")
say("ctrl-refused", answer=ctrl, state=state(), view=view())
shift = call("structure_row", row="model:1/bone:%d" % SECOND_BONE, mode="add")
say("shift-refused", answer=shift, state=state(), view=view())
script = call("select_row", row="model:1/bone:%d" % SECOND_BONE, mode="add")
say("script-refused", answer=script, state=state(), view=view())
take = call("select_row", row="model:1/bone:%d" % SECOND_BONE, mode="remove")
say("remove-refused", answer=take, state=state(), view=view())

# 五、点镜头那一行：选中的是场景相机，这一行自己画成选中（旧的那一份映射一行都不画）
call("structure_row", row="model:0")
call("structure_row", row="bone:%d" % STANDING_BONE)
say("before-camera", state=state(), view=view())
camera = call("structure_row", row=CAMERA_ROW)
say("camera-row", answer=camera, state=state(), view=view())

# 六、点控制器那一行：工程里只有一条非骨控制器轨道，它那一行的身份是 controller:0
call("new_project")
call("add_model", path=CONTENT_MODEL)
call("open_motion", path=CONTENT_MOTION)
call("save_project", path=BASE_PROJECT)
document = load(BASE_PROJECT)
document["scene"]["models"][0]["motion"]["controller_tracks"] = [
    {"name": CONTROLLER, "parent_bone": CONTROLLER_PARENT, "rest": CONTROLLER_REST, "keys": []}]
store(CONTROLLER_PROJECT, document)
opened = call("open_project", path=CONTROLLER_PROJECT)
say("controller-ready", answer=opened, state=state())
controller = call("structure_row", row=CONTROLLER_ROW)
say("controller-row", answer=controller, state=state(), view=view())
'''


def script_text():
    text = SCRIPT
    text = text.replace("@DOOR@", door_script(FIRST_MODEL, FIRST_MOTION))
    for name, value in (("@MARK@", repr(MARK)), ("@SECOND@", repr(SECOND_MODEL)),
                        ("@PROJECT@", repr(PROJECT)), ("@FIRST_BONE@", str(FIRST_BONE)),
                        ("@SECOND_BONE@", str(SECOND_BONE)), ("@STANDING_BONE@", str(STANDING_BONE)),
                        ("@CAMERA_ROW@", repr(CAMERA_ROW)), ("@CONTROLLER_ROW@", repr(CONTROLLER_ROW)),
                        ("@CONTROLLER@", repr(CONTROLLER)), ("@CONTROLLER_PARENT@", repr(CONTROLLER_PARENT)),
                        ("@CONTROLLER_REST@", repr(CONTROLLER_REST)),
                        ("@CONTENT_MODEL@", repr(CONTENT_MODEL)), ("@CONTENT_MOTION@", repr(CONTENT_MOTION)),
                        ("@BASE_PROJECT@", repr(BASE_PROJECT)),
                        ("@CONTROLLER_PROJECT@", repr(CONTROLLER_PROJECT))):
        text = text.replace(name, value)
    return text


def run_the_window():
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    path = os.path.join(TMP, "the-outline-switches-the-model.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(script_text())
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name in ("MMDM_WINDOW_SYNC_HALF", "MMDM_OPERATOR_NO_ACCOUNTING", "MMDM_OPERATOR_READING_ARM",
                 "MMDM_EDIT_BYPASS", "MMDM_RESTORE_BYPASS", "MMDM_WINDOW_PANE_STEP"):
        env.pop(name, None)
    return subprocess.run([environment.exe, "python", "--profile", "none", "--script", path],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=ROOT)


def readings(blob):
    out = {}
    for raw in (blob or "").splitlines():
        if not raw.startswith(MARK):
            continue
        tag, _, payload = raw[len(MARK):].partition(" ")
        try:
            out[tag] = json.loads(payload)
        except ValueError:
            raise AssertionError("the script's own line for %r does not parse: %r" % (tag, raw))
    return out


def bone_names():
    """两份资产各自的骨名：由 PMX 的字节读出来，不由被测的实现说。"""
    first = fb.pmx(fb.read_bytes(FIRST_MODEL))
    second = fb.pmx(fb.read_bytes(SECOND_MODEL))
    return (first["bones"][FIRST_BONE]["name"], second["bones"][SECOND_BONE]["name"],
            first["bones"][STANDING_BONE]["name"])


def identity_of(model, bone):
    return "bone:%d" % bone if model == 0 else "model:%d/bone:%d" % (model, bone)


def model_identity(model):
    return "model:%d" % model


def switched_problems(before, after, view, model, bone, bone_name, identity):
    """点过之后：当前模型是那一份、那一根是唯一的选中、结构视图与会话两处读数说的是同一根。"""
    problems = []
    if before.get("model_index") == model:
        problems.append("this arm starts on model %r and the row it clicks belongs to model %d: it is not about a"
                        " switch" % (before.get("model_index"), model))
    if after.get("model_index") != model:
        problems.append("the current model after the click is %r and the row that was clicked belongs to model %d"
                        % (after.get("model_index"), model))
    if after.get("selected_bone") != bone:
        problems.append("selected_bone is %r and the clicked bone is #%d" % (after.get("selected_bone"), bone))
    if after.get("selected_bones") != [bone_name]:
        problems.append("the selection holds %r and the one bone clicked alone is %r"
                        % (after.get("selected_bones"), [bone_name]))
    if view.get("selected_identities") != [identity]:
        problems.append("the structure view names %r as the drawn selection and the session's set is the one row %r"
                        % (view.get("selected_identities"), identity))
    if view.get("selected_identity") != identity:
        problems.append("the structure view's current row is %r and the row that was clicked is %r"
                        % (view.get("selected_identity"), identity))
    if view.get("session_selected_identity") != identity:
        problems.append("the structure view says the session stands on %r and the click selected %r"
                        % (view.get("session_selected_identity"), identity))
    if view.get("selection_matches_the_session") is not True:
        problems.append("the structure view reports that its selection is not the session's: %r" % (view,))
    return problems


def standing_problems(before, after, view, model, identity):
    """点模型行：站到那一份上，选择按点击替换（骨那一组空掉），两处读数说同一份模型。"""
    problems = []
    if before.get("model_index") == model:
        problems.append("this arm starts on model %r and the model row it clicks is model %d: it is not about a"
                        " switch" % (before.get("model_index"), model))
    if not (before.get("selected_bones") or []):
        problems.append("this arm starts with no bone selected, so 'the click replaced the selection' cannot be"
                        " read: %r" % (before,))
    if after.get("model_index") != model:
        problems.append("the current model after the click on the model row is %r and the row is model %d"
                        % (after.get("model_index"), model))
    if after.get("selected_bone") != -1 or (after.get("selected_bones") or []) != []:
        problems.append("clicking the model row left a bone selected (selected_bone=%r, selected_bones=%r): the"
                        " selection is replaced by the click"
                        % (after.get("selected_bone"), after.get("selected_bones")))
    if view.get("selected_identities") != []:
        problems.append("the structure view still draws %r as selected after the model row was clicked"
                        % (view.get("selected_identities"),))
    if view.get("session_selected_identity") != identity:
        problems.append("the session's row after the model row click is %r and the model's own row is %r"
                        % (view.get("session_selected_identity"), identity))
    if view.get("selection_matches_the_session") is not True:
        problems.append("the structure view reports that its selection is not the session's: %r" % (view,))
    return problems


def morph_switched_problems(before, after, view, model, morph_name, identity):
    """点另一份模型的形态行：模型换成那一份，选中的是那个形态（骨那一组空掉），两处读数说同一行。"""
    problems = []
    if before.get("model_index") == model:
        problems.append("this arm starts on model %r and the morph row it clicks is model %d: it is not about a"
                        " switch" % (before.get("model_index"), model))
    if after.get("model_index") != model:
        problems.append("the current model after the morph row click is %r and the row is model %d"
                        % (after.get("model_index"), model))
    if (after.get("selected_morphs") or []) != [morph_name]:
        problems.append("the selection holds the morphs %r and the one morph clicked alone is %r"
                        % (after.get("selected_morphs"), [morph_name]))
    if after.get("selected_bone") != -1 or (after.get("selected_bones") or []) != []:
        problems.append("a morph row click left a bone selected (selected_bone=%r, selected_bones=%r)"
                        % (after.get("selected_bone"), after.get("selected_bones")))
    if view.get("selected_identities") != [identity]:
        problems.append("the structure view names %r as the drawn selection and the session's set is the one row %r"
                        % (view.get("selected_identities"), identity))
    if view.get("session_selected_identity") != identity:
        problems.append("the structure view says the session stands on %r and the morph row clicked is %r"
                        % (view.get("session_selected_identity"), identity))
    if view.get("selection_matches_the_session") is not True:
        problems.append("the structure view reports that its selection is not the session's: %r" % (view,))
    return problems


def cleared_problems(after, view, model, identity):
    """清空选择之后：骨那一组还是空的，当前模型还是原来那一份。"""
    problems = []
    if after.get("model_index") != model:
        problems.append("clearing the selection moved the current model from %d to %r: cancelling a selection never"
                        " changes the model you stand on" % (model, after.get("model_index")))
    if after.get("selected_bone") != -1 or (after.get("selected_bones") or []) != []:
        problems.append("the selection is still %r after it was cleared"
                        % (after.get("selected_bones"),))
    if view.get("selected_identities") != []:
        problems.append("the structure view still draws %r as selected" % (view.get("selected_identities"),))
    if view.get("session_selected_identity") != identity:
        problems.append("the session's row after the selection was cleared is %r and the model's own row is %r"
                        % (view.get("session_selected_identity"), identity))
    return problems


def not_an_edit_problems(before, after):
    """换人不是编辑：撤销深度一格不动、未存盘不亮。"""
    problems = []
    if after.get("undo_depth") != before.get("undo_depth"):
        problems.append("the undo stack depth moved %r -> %r: switching is not an edit"
                        % (before.get("undo_depth"), after.get("undo_depth")))
    if after.get("dirty") is not False:
        problems.append("the unsaved marker reads %r after the click: switching is not an edit"
                        % (after.get("dirty"),))
    return problems


def painted_problems(view, identity, what):
    """点过之后：画成选中的恰好是点中的那一行，两处读数（画家的读者与会话的主选中）说的是同一行。"""
    problems = []
    painted = [str(one) for one in (view.get("selected_row_identities") or [])]
    if painted != [identity]:
        problems.append("after %s the widget paints the rows %r as selected and the row that was clicked alone is"
                        " %r (it counts %r painted row(s)): the outline paints every selected object"
                        % (what, painted, identity, view.get("selected_rows")))
    if view.get("selected_rows") != 1:
        problems.append("after %s the widget counts %r painted row(s) and exactly one object is selected"
                        % (what, view.get("selected_rows")))
    held = [str(one) for one in (view.get("selected_identities") or [])]
    if held != [identity]:
        problems.append("after %s the widget reads the session's set as %r and the session holds the one row %r"
                        % (what, held, identity))
    if view.get("selected_identity") != identity:
        problems.append("after %s the widget's current row is %r and the row that was clicked is %r"
                        % (what, view.get("selected_identity"), identity))
    if view.get("session_selected_identity") != identity:
        problems.append("after %s the widget says the session stands on %r and the click selected %r"
                        % (what, view.get("session_selected_identity"), identity))
    if view.get("selection_matches_the_session") is not True:
        problems.append("after %s the widget reports that its selection is not the session's: %r" % (what, view))
    return problems


def camera_arm_problems(answer, before, after, view):
    """点镜头那一行：选中的是场景相机（骨那一组空掉），这一行自己画成选中。"""
    problems = []
    if answer.get("ok") is not True:
        problems.append("the click on the camera row was refused: %r" % (answer,))
    if not (before.get("selected_bones") or []):
        problems.append("this arm starts with no bone selected, so 'the click replaced the selection' cannot be"
                        " read: %r" % (before,))
    if after.get("selected_camera") is not True:
        problems.append("after the click on the camera row selected_camera is %r: the camera row is the scene"
                        " camera's own selection" % (after.get("selected_camera"),))
    if after.get("selected_bone") != -1 or (after.get("selected_bones") or []) != []:
        problems.append("the camera row click left a bone selected (selected_bone=%r, selected_bones=%r)"
                        % (after.get("selected_bone"), after.get("selected_bones")))
    problems += painted_problems(view, CAMERA_ROW, "the click on the camera row")
    return problems


def controller_arm_problems(answer, after, view):
    """点控制器那一行：选中的是它自己（名字即身份），这一行自己画成选中。"""
    problems = []
    if answer.get("ok") is not True:
        problems.append("the click on the controller row was refused: %r" % (answer,))
    if after.get("selected_camera") is not False:
        problems.append("the controller row click left the scene camera the selection: %r"
                        % (after.get("selected_camera"),))
    if after.get("selected_bone") != -1 or (after.get("selected_bones") or []) != []:
        problems.append("the controller row click left a bone selected (selected_bone=%r, selected_bones=%r)"
                        % (after.get("selected_bone"), after.get("selected_bones")))
    problems += painted_problems(view, CONTROLLER_ROW, "the click on the controller row")
    return problems


def the_old_bone_and_morph_list_only(view, model_row):
    """把这一份读数换成旧那一份映射的答案：画成选中的只有骨与形态那几行，控制器与相机一行都不在里面，
    会话那一格主选中退回模型行。"""
    kept = [str(one) for one in (view.get("selected_row_identities") or [])
            if str(one).startswith("bone:") or str(one).startswith("morph:")]
    return dict(view, selected_row_identities=kept, selected_rows=len(kept), selected_identities=kept,
                session_selected_identity=model_row, selection_matches_the_session=False)


def refusal_problems(cells, row, row_model, standing_model):
    """被拒绝，并且那句话点名了那一行与两份模型。"""
    problems = []
    if cells.get("refused") is not True:
        problems.append("a cross-model add was accepted instead of refused by name: %r" % (cells,))
    said = str(cells.get("said") or "")
    if row not in said:
        problems.append("the refusal does not name the row that was clicked (%r): %r" % (row, said))
    for number in (row_model, standing_model):
        if "model %d" % number not in said:
            problems.append("the refusal does not name model %d (the row's and the selection's): %r"
                            % (number, said))
    return problems


def stayed_problems(before, after):
    """拒绝之后：选择与当前模型都没动。"""
    problems = []
    if after.get("model_index") != before.get("model_index"):
        problems.append("a refused cross-model add moved the current model %r -> %r"
                        % (before.get("model_index"), after.get("model_index")))
    if (after.get("selected_bones") or []) != (before.get("selected_bones") or []):
        problems.append("a refused cross-model add moved the selection %r -> %r"
                        % (before.get("selected_bones"), after.get("selected_bones")))
    if after.get("selected_bone") != before.get("selected_bone"):
        problems.append("a refused cross-model add moved the main selection %r -> %r"
                        % (before.get("selected_bone"), after.get("selected_bone")))
    return problems


_RUN = {}


def the_run():
    if "window" not in _RUN:
        _RUN["window"] = run_the_window()
    return _RUN["window"]


class TheOutlineSwitchesTheModelTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = the_run()
        cls.blob = text_of(cls.proc)
        cls.cells = readings(cls.blob)
        wanted = ("saved", "before-bone", "bone-switch", "before-morph", "morph-row", "morph-switch",
                  "before-model-row", "model-row", "cleared", "before-refusal", "ctrl-refused", "shift-refused",
                  "script-refused", "remove-refused", "before-camera", "camera-row", "controller-ready",
                  "controller-row")
        missing = [tag for tag in wanted if tag not in cls.cells]
        if missing:
            raise AssertionError("the script printed no %r line(s):\n%s" % (missing, cls.blob[-4000:]))
        cls.first_name, cls.second_name, cls.standing_name = bone_names()
        cls.second_identity = identity_of(1, SECOND_BONE)
        cls.morphs = fb.pmx(fb.read_bytes(SECOND_MODEL))["morphs"]
        cls.morph_identity = str((cls.cells["morph-row"].get("rows") or [{}])[0].get("identity") or "")

    def reading(self, tag):
        if self.proc.returncode != 0:
            raise AssertionError("the window's own Python exit answered rc=%s: %s"
                                 % (self.proc.returncode, self.blob[-4000:]))
        return self.cells[tag]

    def test_the_two_models_are_loaded_and_the_project_is_saved_first(self):
        saved = self.reading("saved")
        self.assertIs(saved.get("answer", {}).get("ok"), True,
                      "saving the project the two models live in did not run: %r" % (saved,))
        self.assertEqual(saved.get("state", {}).get("instances"), 2,
                         "this arm needs two model instances and the session reports %r"
                         % (saved.get("state", {}).get("instances"),))
        self.assertIs(saved.get("state", {}).get("dirty"), False,
                      "the session is still unsaved after saving it, so 'switching does not light the marker'"
                      " cannot be read: %r" % (saved.get("state"),))

    # 一
    def test_a_click_on_another_models_bone_switches_the_model_and_selects_that_bone(self):
        problems = switched_problems(self.reading("before-bone").get("state") or {},
                                     self.reading("bone-switch").get("state") or {},
                                     self.reading("bone-switch").get("view") or {},
                                     1, SECOND_BONE, self.second_name, self.second_identity)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[t387] the click on %r stands on model 1 and selects %r" % (self.second_identity, self.second_name))

    def test_a_click_on_another_models_morph_row_switches_the_model_too(self):
        identity = self.morph_identity
        index = int(identity.rsplit(":", 1)[1]) if ":" in identity else -1
        if index < 0 or index >= len(self.morphs):
            raise AssertionError("the row the script clicked is %r and the second asset carries %d morph(s), so"
                                 " the asset cannot say which one that row stands for"
                                 % (identity, len(self.morphs)))
        problems = morph_switched_problems(self.reading("before-morph").get("state") or {},
                                           self.reading("morph-switch").get("state") or {},
                                           self.reading("morph-switch").get("view") or {},
                                           1, self.morphs[index]["name"], identity)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[t387] the morph row %r stands on model 1 and selects %r" % (identity, self.morphs[index]["name"]))

    # 二
    def test_a_click_on_the_later_models_row_stands_on_that_model(self):
        problems = standing_problems(self.reading("before-model-row").get("state") or {},
                                     self.reading("model-row").get("state") or {},
                                     self.reading("model-row").get("view") or {},
                                     1, model_identity(1))
        self.assertEqual(problems, [], "\n".join(problems))
        print("[t387] the model row of model 1 stands on model 1 and replaces the selection")

    def test_clearing_the_selection_keeps_the_current_model(self):
        problems = cleared_problems(self.reading("cleared").get("state") or {},
                                    self.reading("cleared").get("view") or {},
                                    1, model_identity(1))
        self.assertEqual(problems, [], "\n".join(problems))
        print("[t387] clearing the selection left the current model on model 1")

    # 三
    def test_a_cross_model_add_is_refused_by_name_and_moves_nothing(self):
        before = self.reading("before-refusal").get("state") or {}
        for tag, entry in (("ctrl-refused", "the Ctrl add"),
                           ("shift-refused", "the Shift extend"),
                           ("script-refused", "the script's add"),
                           ("remove-refused", "the remove")):
            arm = self.reading(tag)
            problems = refusal_problems(arm.get("answer") or {}, self.second_identity, 1,
                                        before.get("model_index"))
            problems += stayed_problems(before, arm.get("state") or {})
            self.assertEqual(problems, [], "%s, arm %r: %s" % (entry, tag, "\n".join(problems)))
        print("[t387] every cross-model add was refused and named the row and the two models")

    # 四
    def test_none_of_it_enters_the_undo_stack_or_lights_the_unsaved_marker(self):
        saved = self.reading("saved").get("state") or {}
        for tag in ("bone-switch", "morph-switch", "model-row", "cleared", "ctrl-refused", "shift-refused",
                    "script-refused", "remove-refused"):
            problems = not_an_edit_problems(saved, self.reading(tag).get("state") or {})
            self.assertEqual(problems, [], "arm %r: %s" % (tag, "\n".join(problems)))
        print("[t387] the undo stack depth and the unsaved marker stayed at the saved reading")

    # 五
    def test_a_click_on_the_camera_row_paints_that_row(self):
        arm = self.reading("camera-row")
        problems = camera_arm_problems(arm.get("answer") or {}, self.reading("before-camera").get("state") or {},
                                       arm.get("state") or {}, arm.get("view") or {})
        self.assertEqual(problems, [], "\n".join(problems))
        print("[t387] the click on %r stands on the scene camera and that row is painted" % CAMERA_ROW)

    # 六
    def test_a_click_on_a_controller_row_paints_that_row(self):
        ready = self.reading("controller-ready")
        self.assertIs(ready.get("answer", {}).get("ok"), True,
                      "the project the controller row lives in was not opened: %r" % (ready,))
        arm = self.reading("controller-row")
        problems = controller_arm_problems(arm.get("answer") or {}, arm.get("state") or {}, arm.get("view") or {})
        self.assertEqual(problems, [], "\n".join(problems))
        print("[t387] the click on %r stands on that controller and that row is painted" % CONTROLLER_ROW)


class TheJudgementItselfTest(unittest.TestCase):
    """每一条判据的反证：把同一份判断喂给它自己的坏读数，红要红在它点名的那一句上。"""

    @classmethod
    def setUpClass(cls):
        cls.proc = the_run()
        cls.blob = text_of(cls.proc)
        cls.cells = readings(cls.blob)
        cls.first_name, cls.second_name, cls.standing_name = bone_names()
        cls.second_identity = identity_of(1, SECOND_BONE)

    def doctored(self, tag, **cells):
        arm = dict(self.cells[tag])
        for name, value in cells.items():
            arm[name] = value
        return arm

    def told(self, problems):
        """反证真的红了：把判据点名的那几句印出来，红的断言因此读得到自己说的是什么。"""
        print("[t387] forged red: " + " | ".join(problems))
        return problems

    def test_the_same_reading_fed_twice_does_not_pass_the_switch_judgement(self):
        before = self.cells["before-bone"]
        problems = self.told(switched_problems(before.get("state") or {}, before.get("state") or {},
                                               self.cells["bone-switch"].get("view") or {},
                                               1, SECOND_BONE, self.second_name, self.second_identity))
        self.assertTrue(problems, "a reading that never left model 0 passed as a switch: %r" % (before,))

    def test_a_current_model_that_did_not_move_is_named(self):
        after = self.doctored("bone-switch", state=dict(self.cells["bone-switch"]["state"], model_index=0))
        problems = self.told(switched_problems(self.cells["before-bone"]["state"], after.get("state") or {},
                                               after.get("view") or {},
                                               1, SECOND_BONE, self.second_name, self.second_identity))
        self.assertTrue(any("the current model after the click" in line for line in problems),
                        "a current model that stayed on model 0 was accepted: %r" % (problems,))

    def test_two_readings_that_disagree_are_named(self):
        after = self.doctored("bone-switch",
                              view=dict(self.cells["bone-switch"]["view"],
                                        selection_matches_the_session=False,
                                        selected_identities=[identity_of(0, SECOND_BONE)]))
        problems = self.told(switched_problems(self.cells["before-bone"]["state"], after.get("state") or {},
                                               after.get("view") or {},
                                               1, SECOND_BONE, self.second_name, self.second_identity))
        self.assertTrue(any("not the session's" in line for line in problems),
                        "a structure view that does not stand where the session stands was accepted: %r"
                        % (problems,))

    def test_a_selection_that_is_not_the_one_bone_is_named(self):
        after = self.doctored("bone-switch",
                              state=dict(self.cells["bone-switch"]["state"],
                                         selected_bones=[self.second_name, self.standing_name]))
        problems = self.told(switched_problems(self.cells["before-bone"]["state"], after.get("state") or {},
                                               after.get("view") or {},
                                               1, SECOND_BONE, self.second_name, self.second_identity))
        self.assertTrue(any("the selection holds" in line for line in problems),
                        "a click that left two bones selected was accepted: %r" % (problems,))

    def test_a_morph_arm_that_switched_nothing_is_named(self):
        before = self.cells["before-morph"]
        problems = self.told(morph_switched_problems(before.get("state") or {}, before.get("state") or {},
                                                     self.cells["morph-switch"].get("view") or {},
                                                     1, "a morph name the asset does not carry",
                                                     self.cells["morph-row"]["rows"][0]["identity"]))
        self.assertTrue(problems, "a morph row click that never left model 0 passed: %r" % (before,))

    def test_an_undo_entry_or_a_lit_marker_is_named(self):
        saved = self.cells["saved"]["state"]
        moved = {"undo_depth": (saved.get("undo_depth") or 0) + 1, "dirty": False}
        self.assertTrue(any("undo stack depth" in line for line in self.told(not_an_edit_problems(saved, moved))),
                        "an undo entry was accepted as 'not an edit': %r" % (moved,))
        lit = {"undo_depth": saved.get("undo_depth"), "dirty": True}
        self.assertTrue(any("unsaved marker" in line for line in self.told(not_an_edit_problems(saved, lit))),
                        "a lit unsaved marker was accepted as 'not an edit': %r" % (lit,))

    def test_a_refusal_that_names_another_model_is_named(self):
        before = self.cells["before-refusal"]["state"]
        arm = dict(self.cells["ctrl-refused"]["answer"],
                   said=str(self.cells["ctrl-refused"]["answer"].get("said") or "").replace("model 0", "model 7"))
        problems = self.told(refusal_problems(arm, self.second_identity, 1, before.get("model_index")))
        self.assertTrue(any("does not name model 0" in line for line in problems),
                        "a refusal that names the wrong standing model was accepted: %r" % (problems,))

    def test_a_refused_add_that_moved_the_selection_is_named(self):
        before = self.cells["before-refusal"]["state"]
        moved = dict(before, selected_bones=[self.first_name, self.second_name], model_index=1)
        problems = self.told(stayed_problems(before, moved))
        self.assertTrue(problems, "a refused add that moved the selection and the current model was accepted: %r"
                        % (moved,))

    def test_the_old_bone_and_morph_list_leaves_the_camera_row_unpainted(self):
        arm = self.cells["camera-row"]
        forged = the_old_bone_and_morph_list_only(arm.get("view") or {}, model_identity(0))
        problems = self.told(painted_problems(forged, CAMERA_ROW, "the click on the camera row"))
        self.assertTrue(any("paints the rows" in line for line in problems),
                        "a camera row that no painted list names was accepted as painted: %r" % (forged,))

    def test_the_old_bone_and_morph_list_leaves_the_controller_row_unpainted(self):
        arm = self.cells["controller-row"]
        forged = the_old_bone_and_morph_list_only(arm.get("view") or {}, model_identity(0))
        problems = self.told(painted_problems(forged, CONTROLLER_ROW, "the click on the controller row"))
        self.assertTrue(any("paints the rows" in line for line in problems),
                        "a controller row that no painted list names was accepted as painted: %r" % (forged,))


if __name__ == "__main__":
    unittest.main(verbosity=2)
