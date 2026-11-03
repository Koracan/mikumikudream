#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 这一支判的是大纲视图的右键菜单：菜单项的名字与启用 / 勾选态只住在那扇窗口里，
#   模型删掉之后的行模型与会话状态两处读数也只在建了那块控件的进程里同时存在，所以它一步都离不开窗口。
"""票 08：大纲有右键菜单，模型删得掉。

一扇窗口走完整串，每一臂只读它自己那一步的格子：

一、右键模型行张开"删除模型"，选它之后那一份被删、后面的模型上移一位、那个身份退休（再用不会发回来）。
二、删掉当前模型时选择清空（高亮不会落到另一份模型里同号的骨上），一条撤销把整份模型连同它的行与键原样拿回来。
三、右键相机行张开"视角附着到相机"，它的勾选态读的就是会话那一格：View 菜单那一行把它改掉之后，
   再右键读到的是同一格的新值。
四、右键一个没有可用项的行（骨行、组行）不开菜单，选中也不被这一下之外的东西弄乱。

菜单那一份只读探针印的 [ROW-MENU] 行：每开一次菜单一行，行里是那一行菜单项的名字与 enabled / checked /
checkable，以及这一步选了第几项、落到了哪条命令。其余各臂读会话自己的 state / row_model / structure_view
答案，以及窗口自报的 [MENU] 行（View 菜单那一行的勾选态）。

期望值来自规范与资产：两份 PMX 的骨名由 tests/fixture_bytes.py 自己解析那两份字节得出；"附着着"的期望值
来自 View 菜单那一行与 state 的 view_attached 那一格读的是同一处。

反证在 TheJudgementItselfTest：同一套判据喂给它自己的坏读数（同一行喂两次、菜单项换成另一个名字、
启用态翻过来、勾选态翻过来、模型顺序没动、选择还指着同号的骨、回来的行少一条键、退休的身份又发回来），
每一条都必须红并点名。判据不读 src/ 下的文本，不取时间。

判不了的：菜单真的画在屏幕上（像素；无头那一跑没有屏幕，这里读的是窗口手里那一张菜单自己握着的那几项），
以及 Windows 真消息里那一次右键（探针那道门交的是同一个右按钮的按下，落哪一行由控件自己的默认决定）。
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

import fixture_bytes as fb  # noqa: E402
from test_13_gui_shell import gui_environment, text_of  # noqa: E402
from test_161_the_menu_turns_the_display_switches import menu_rows  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t396-the-outline-has-a-context-menu")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
FIRST_MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
FIRST_MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
SECOND_MODEL = os.path.join(FIXTURES, "structure-groups.pmx")
SECOND_MOTION = os.path.join(FIXTURES, "structure-groups.vmd")
PROJECT = os.path.join(TMP, "two-models.project.json")

#: 菜单项的名字是既有的那一件事的稳定名字：模型行那一项读 delete_model 这条算子，相机行那一项读
#: View 菜单那一行（mmdm_action_view_attach）。
DELETE_ITEM = "delete_model"
ATTACH_ITEM = "mmdm_action_view_attach"

#: 两根骨：骨行没有可用项，右键落到哪一根是个能读出来的事实（两份资产都有至少 3 根骨）。
FIRST_BONE = 1
SECOND_BONE = 2

MARK = "T396 "

#: 菜单开在以下的次序里：脚本里那几个 structure_menu 调用的次序就是这个次序。
MENU_LINES = ("bone", "group", "current-open", "current-choose",
              "camera-open-detached", "camera-choose-attach", "camera-open-attached",
              "camera-open-detached-again", "camera-choose-attach-again")

SCRIPT = r'''
import json
import mmdm

FIRST = @FIRST@
FIRST_MOTION = @FIRST_MOTION@
SECOND = @SECOND@
SECOND_MOTION = @SECOND_MOTION@
PROJECT = @PROJECT@
MARK = @MARK@


def state():
    cells = mmdm.invoke_operator("state")["data"]
    return {"has_model": cells.get("has_model"), "model_index": cells.get("model_index"),
            "model_identity": cells.get("model_identity"), "model_order": cells.get("model_order"),
            "instances": cells.get("instances"), "selected_bone": cells.get("selected_bone"),
            "selected_bone_name": cells.get("selected_bone_name"), "selected_bones": cells.get("selected_bones"),
            "selected_morphs": cells.get("selected_morphs"), "undo_depth": cells.get("undo_depth"),
            "undo_cursor": cells.get("undo_cursor"), "dirty": cells.get("dirty"),
            "view_attached": cells.get("view_attached")}


def view():
    cells = mmdm.invoke_operator("structure_view")["data"]
    return {"selected_identities": cells.get("selected_identities"),
            "selected_identity": cells.get("selected_identity"),
            "selected_rows": cells.get("selected_rows"),
            "session_selected_identity": cells.get("session_selected_identity"),
            "selection_matches_the_session": cells.get("selection_matches_the_session")}


def rows():
    return [{"identity": one.get("identity"), "kind": one.get("kind"), "name": one.get("name"),
             "level": one.get("level"), "key_frames": one.get("key_frames")}
            for one in mmdm.invoke_operator("row_model")["data"]["rows"]]


def call(name, **params):
    """一次调用：被拒绝也接着跑（红要红在判据那一句上，不红在脚本的半路退出上）。"""
    try:
        answer = mmdm.invoke_operator(name, **params)
        return {"ok": bool(answer.get("ok")), "refused": False, "said": ""}
    except BaseException as exc:
        return {"ok": False, "refused": True,
                "said": type(exc).__name__ + ": " + str(exc).replace(chr(10), " ")}


def say(tag, **cells):
    print(MARK + tag + " " + json.dumps(cells, ensure_ascii=False, sort_keys=True))


call("add_model", path=FIRST)
call("open_motion", path=FIRST_MOTION)
call("add_model", path=SECOND)
saved = call("save_project", path=PROJECT)
call("set_frame", frame=0)
say("setup", answer=saved, state=state(), view=view())

# 一、右键骨行与组行：那一行没有可用项
call("structure_row", row="bone:%d" % @FIRST_BONE@)
say("bone-before", state=state(), view=view())
call("structure_menu", row="bone:%d" % @SECOND_BONE@)
say("bone-after", state=state(), view=view())

call("structure_row", row="bone:%d" % @SECOND_BONE@)
say("group-before", state=state(), view=view())
call("structure_menu", row="group:0")
say("group-after", state=state(), view=view())

# 二、删掉不是当前的那一份：后面的模型上移一位、那个身份退休、选择不动
call("structure_row", row="model:1/bone:%d" % @SECOND_BONE@)
say("other-standing", state=state(), view=view(), rows=rows())
deleted = state()["model_order"][0]
call("delete_model", model=deleted)
say("other-deleted", state=state(), view=view(), rows=rows(), deleted=deleted)
call("add_model", path=SECOND)
call("open_motion", path=SECOND_MOTION)
say("readded", state=state(), view=view(), retired=deleted)

# 三、右键当前模型那一行，选删除：一条撤销把整份拿回来
call("structure_row", row="model:1/bone:%d" % @SECOND_BONE@)
say("current-before", state=state(), view=view(), rows=rows())
call("structure_menu", row="model:1")
say("current-open", state=state(), view=view())
call("structure_menu", row="model:1", item=0)
say("current-deleted", state=state(), view=view())
call("undo")
say("current-restored", state=state(), view=view(), rows=rows())

# 四、删掉当前模型那条算子自己：选择指着它的骨时，选择必须清空
call("structure_row", row="model:1/bone:%d" % @SECOND_BONE@)
say("operator-before", state=state(), view=view(), rows=rows())
standing = state()
call("delete_model", model=standing["model_order"][standing["model_index"]])
say("operator-deleted", state=state(), view=view(),
    deleted=standing["model_order"][standing["model_index"]])
call("undo")
say("operator-restored", state=state(), view=view(), rows=rows())

# 五、右键相机行：附着那一下，勾选态读的是会话那一格
call("structure_menu", row="camera:0")
call("structure_menu", row="camera:0", item=0)
say("attached", state=state())
call("structure_menu", row="camera:0")
call("trigger_action", action="mmdm_action_view_attach")
say("detached", state=state())
call("structure_menu", row="camera:0")
call("structure_menu", row="camera:0", item=0)
say("final", state=state(), view=view())
'''


def script_text():
    text = SCRIPT
    for name, value in (("@FIRST@", repr(FIRST_MODEL)), ("@FIRST_MOTION@", repr(FIRST_MOTION)),
                        ("@SECOND@", repr(SECOND_MODEL)), ("@SECOND_MOTION@", repr(SECOND_MOTION)),
                        ("@PROJECT@", repr(PROJECT)),
                        ("@MARK@", repr(MARK)), ("@FIRST_BONE@", str(FIRST_BONE)),
                        ("@SECOND_BONE@", str(SECOND_BONE))):
        text = text.replace(name, value)
    return text


def run_the_window():
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    path = os.path.join(TMP, "the-outline-has-a-context-menu.py")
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


ROW_MENU = re.compile(
    r"^\[ROW-MENU\] window op (?P<index>\d+) row=(?P<row>\S+) found=(?P<found>[01]) "
    r"opened=(?P<opened>[01]) items=(?P<items>\S+) chosen=(?P<chosen>-?\d+) landed=(?P<landed>\S+)$")
TAGGED = re.compile(r"^" + MARK + r"(?P<tag>\S+) (?P<json>\{.*\})$")


def cells_of(blob):
    out = {}
    for raw in (blob or "").splitlines():
        match = TAGGED.match(raw.strip())
        if match is not None:
            out[match.group("tag")] = json.loads(match.group("json"))
    return out


def menu_cells(text):
    if not text or text == "-":
        return []
    items = []
    for piece in text.split(","):
        fields = piece.split(":")
        if len(fields) != 4:
            raise AssertionError("a [ROW-MENU] item is not written name:enabled:checked:checkable: %r" % piece)
        items.append({"name": fields[0], "enabled": fields[1] == "1", "checked": fields[2] == "1",
                      "checkable": fields[3] == "1"})
    return items


def menu_lines(blob):
    out = []
    for raw in (blob or "").splitlines():
        match = ROW_MENU.match(raw.strip())
        if match is None:
            continue
        fields = dict(match.groupdict())
        fields["index"] = int(fields["index"])
        fields["found"] = fields["found"] == "1"
        fields["opened"] = fields["opened"] == "1"
        fields["chosen"] = int(fields["chosen"])
        fields["items"] = menu_cells(fields["items"])
        fields["landed"] = "" if fields["landed"] == "-" else fields["landed"]
        out.append(fields)
    return out


# ---------------------------------------------------------------- 判定函数（正控与反证共用）

def one_item_problems(line, name, enabled, checked, checkable):
    """这一行菜单只该有那一项，且它的三个状态是规范说的那三个。"""
    problems = []
    if not line.get("found"):
        problems.append("the row %r is not in the live structure view at all (found=0)" % (line.get("row"),))
    if not line.get("opened"):
        problems.append("the row %r opened no menu (opened=0): it has no applicable item" % (line.get("row"),))
    items = line.get("items") or []
    if len(items) != 1:
        problems.append("the menu of %r holds %d item(s) %r and it offers exactly one"
                        % (line.get("row"), len(items), [one.get("name") for one in items]))
    if items:
        item = items[0]
        if item.get("name") != name:
            problems.append("the menu of %r offers %r and this row's item reads %r"
                            % (line.get("row"), item.get("name"), name))
        if item.get("enabled") is not enabled:
            problems.append("the item %r reads enabled=%r on the row %r and the spec says %r"
                            % (item.get("name"), item.get("enabled"), line.get("row"), enabled))
        if item.get("checked") is not checked:
            problems.append("the item %r reads checked=%r on the row %r and the session cell says %r"
                            % (item.get("name"), item.get("checked"), line.get("row"), checked))
        if item.get("checkable") is not checkable:
            problems.append("the item %r reads checkable=%r and this item is %r"
                            % (item.get("name"), item.get("checkable"), checkable))
    if line.get("chosen") != -1:
        problems.append("this step only opened the menu and it reports chosen=%d" % (line.get("chosen"),))
    return problems


def choose_problems(line, name, index, landed):
    """选第 index 项：菜单里那一项还在，这一下选的是它，落到的也正是它读的那条命令。"""
    problems = []
    items = line.get("items") or []
    if not line.get("opened"):
        problems.append("the row %r opened no menu and item %d cannot be chosen" % (line.get("row"), index))
    if index < 0 or index >= len(items):
        return problems + ["item %d is outside the menu of %r (%d item(s))"
                           % (index, line.get("row"), len(items))]
    if items[index].get("name") != name:
        problems.append("item %d of %r is %r and this step chose %r"
                        % (index, line.get("row"), items[index].get("name"), name))
    if line.get("chosen") != index:
        problems.append("this step chose item %d and the line reports chosen=%d" % (index, line.get("chosen")))
    if line.get("landed") != landed:
        problems.append("the item %r landed on %r and it reads %r" % (name, line.get("landed"), landed))
    return problems


def no_menu_problems(line):
    """那一行没有可用项：不开菜单，也不选任何一项。"""
    problems = []
    if not line.get("found"):
        problems.append("the row %r is not in the live structure view at all (found=0)" % (line.get("row"),))
    if line.get("opened"):
        problems.append("the row %r opened a menu and it has no applicable item" % (line.get("row"),))
    if line.get("items"):
        problems.append("the row %r reports the items %r and it offers none"
                        % (line.get("row"), [one.get("name") for one in line["items"]]))
    if line.get("chosen") != -1:
        problems.append("this step only opened the menu and it reports chosen=%d" % (line.get("chosen"),))
    if line.get("landed"):
        problems.append("nothing was chosen and the line reports the landing %r" % (line.get("landed"),))
    return problems


def landed_on_the_click_problems(before, after, bone, bone_name):
    """右键落到那一行上（控件自己的默认）：这一下只换主选中，别的一格不动。"""
    problems = []
    if after.get("selected_bone") != bone:
        problems.append("the right click landed on bone #%d and selected_bone reads %r"
                        % (bone, after.get("selected_bone")))
    if (after.get("selected_bones") or []) != [bone_name]:
        problems.append("the selection after the right click is %r and the one row it landed on is %r"
                        % (after.get("selected_bones"), [bone_name]))
    if after.get("model_index") != before.get("model_index"):
        problems.append("the right click moved the current model %r -> %r"
                        % (before.get("model_index"), after.get("model_index")))
    if after.get("undo_depth") != before.get("undo_depth"):
        problems.append("the right click on a row entered the undo stack (%r -> %r)"
                        % (before.get("undo_depth"), after.get("undo_depth")))
    if after.get("dirty") is not False:
        problems.append("the right click lit the unsaved marker (%r)" % (after.get("dirty"),))
    return problems


def selection_untouched_problems(before, after, view, bone_identity):
    """右键一个组行：选中一组一格都不动。"""
    problems = []
    if after.get("selected_bone") != before.get("selected_bone"):
        problems.append("a right click on a group row moved the main selection %r -> %r"
                        % (before.get("selected_bone"), after.get("selected_bone")))
    if (after.get("selected_bones") or []) != (before.get("selected_bones") or []):
        problems.append("a right click on a group row moved the selection %r -> %r"
                        % (before.get("selected_bones"), after.get("selected_bones")))
    if after.get("model_index") != before.get("model_index"):
        problems.append("a right click on a group row moved the current model %r -> %r"
                        % (before.get("model_index"), after.get("model_index")))
    if (view.get("selected_identities") or []) != [bone_identity]:
        problems.append("the structure view draws %r as selected and the session still stands on %r"
                        % (view.get("selected_identities"), bone_identity))
    if view.get("selection_matches_the_session") is not True:
        problems.append("the structure view reports that its selection is not the session's: %r" % (view,))
    return problems


def moved_up_problems(rows_after):
    """后面的模型上移一位：它现在就是 model:0 那一棵，没有一个行还带着 model:1 那一层前缀。"""
    problems = []
    roots = [one.get("identity") for one in rows_after or [] if one.get("level") == 0]
    if roots != ["camera:0", "model:0"]:
        problems.append("the row model's top-level rows are %r after the first model was taken out, and the"
                        " survivor is the one at model:0" % (roots,))
    stale = [one.get("identity") for one in rows_after or []
             if str(one.get("identity") or "").startswith("model:1")]
    if stale:
        problems.append("the row model still addresses rows of a model that moved up as %r" % (stale,))
    return problems


def model_gone_problems(before, after, identity):
    """那一份被删、后面的上移一位、那个身份不在顺序里了。"""
    problems = []
    if after.get("instances") != (before.get("instances") or 0) - 1:
        problems.append("the scene holds %r model(s) and it held %r before the one was taken out"
                        % (after.get("instances"), before.get("instances")))
    old_order = before.get("model_order") or []
    new_order = after.get("model_order") or []
    survived = [one for one in old_order if one != identity]
    if new_order != survived:
        problems.append("the order after the delete is %r and the old one with %r taken out is %r"
                        % (new_order, identity, survived))
    if identity in new_order:
        problems.append("the deleted identity %r is still in the scene's order %r" % (identity, new_order))
    return problems


def selection_cleared_problems(after, view):
    """删掉当前模型之后：骨、形态那一组与控件画的选中都是空的。"""
    problems = []
    if after.get("selected_bone") != -1:
        problems.append("selected_bone reads %r after the model its bone belonged to was taken out: the"
                        " highlight would land on another model's same-numbered bone"
                        % (after.get("selected_bone"),))
    if (after.get("selected_bones") or []) != []:
        problems.append("the selection still holds %r after that model was taken out"
                        % (after.get("selected_bones"),))
    if (after.get("selected_morphs") or []) != []:
        problems.append("the selection still holds the morphs %r after that model was taken out"
                        % (after.get("selected_morphs"),))
    if (view.get("selected_identities") or []) != []:
        problems.append("the structure view still draws %r as selected" % (view.get("selected_identities"),))
    if view.get("selected_rows") != 0:
        problems.append("the structure view paints %r selected row(s) and nothing is selected"
                        % (view.get("selected_rows"),))
    return problems


def selection_kept_problems(before, after, view, bone_identity):
    """删掉别的那一份：选择还在同一个人身上（它的下标可能因前面的空位换了一格）。"""
    problems = []
    if after.get("selected_bone") != before.get("selected_bone"):
        problems.append("deleting another model moved the main selection %r -> %r"
                        % (before.get("selected_bone"), after.get("selected_bone")))
    if (after.get("selected_bones") or []) != (before.get("selected_bones") or []):
        problems.append("deleting another model moved the selection %r -> %r"
                        % (before.get("selected_bones"), after.get("selected_bones")))
    if after.get("model_identity") != before.get("model_identity"):
        problems.append("deleting another model moved the current model off %r onto %r"
                        % (before.get("model_identity"), after.get("model_identity")))
    if (view.get("selected_identities") or []) != [bone_identity]:
        problems.append("the structure view draws %r as selected and the deleted model was not the one"
                        " the selection stands on (%r)" % (view.get("selected_identities"), bone_identity))
    if view.get("selection_matches_the_session") is not True:
        problems.append("the structure view reports that its selection is not the session's: %r" % (view,))
    return problems


def retired_problems(retired, identity, order, after_order):
    """新追加的那一份拿到的是一个还没用过的身份，退休的那个不会回来。"""
    problems = []
    if not identity:
        problems.append("the model appended after the delete has no identity at all")
        return problems
    if identity == retired:
        problems.append("the model appended after the delete got the retired identity %r back" % (retired,))
    if identity in order:
        problems.append("the model appended after the delete got the identity %r, which the scene already"
                        " carried (%r)" % (identity, order))
    if (after_order or [])[:-1] != order:
        problems.append("appending a model after the delete did not keep the survivors' order: %r then %r"
                        % (order, after_order))
    return problems


def restored_problems(before, after, rows_before, rows_after):
    """一条撤销：模型数、顺序、那一份自己的每一行与它的键都原样回来。"""
    problems = []
    if after.get("instances") != before.get("instances"):
        problems.append("one undo left %r model(s) and the scene held %r before the delete"
                        % (after.get("instances"), before.get("instances")))
    if (after.get("model_order") or []) != (before.get("model_order") or []):
        problems.append("one undo left the order %r and it was %r"
                        % (after.get("model_order"), before.get("model_order")))
    if rows_after != rows_before:
        problems.append("the rows of the restored model are not the rows it had: %d row(s) then, %d now"
                        % (len(rows_before or []), len(rows_after or [])))
    return problems


def tick_problems(line, attached, view_menu_checked=None):
    """菜单那一项的勾选态与会话那一格是同一件事；View 菜单那一行读的也是同一格。"""
    problems = []
    items = line.get("items") or []
    if len(items) != 1:
        return ["the camera row's menu does not hold exactly one item: %r" % (items,)]
    if items[0].get("checked") is not attached:
        problems.append("the attach item reads checked=%r and the session cell says attached=%r"
                        % (items[0].get("checked"), attached))
    if view_menu_checked is not None and view_menu_checked is not attached:
        problems.append("the View menu row reads checked=%r and the session cell says attached=%r"
                        % (view_menu_checked, attached))
    return problems


_RUN = {}


def the_run():
    if "window" not in _RUN:
        _RUN["window"] = run_the_window()
    return _RUN["window"]


def asset_bones():
    first = fb.pmx(fb.read_bytes(FIRST_MODEL))
    second = fb.pmx(fb.read_bytes(SECOND_MODEL))
    return first["bones"], second["bones"]


def identity_of(model, bone):
    return "bone:%d" % bone if model == 0 else "model:%d/bone:%d" % (model, bone)


class TheOutlineHasAContextMenuTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = the_run()
        cls.blob = text_of(cls.proc)
        cls.cells = cells_of(cls.blob)
        cls.menus = menu_lines(cls.blob)
        cls.first_bones, cls.second_bones = asset_bones()
        wanted = ("setup", "bone-before", "bone-after", "group-before", "group-after", "other-standing",
                  "other-deleted", "readded", "current-before", "current-open", "current-deleted",
                  "current-restored", "operator-before", "operator-deleted", "operator-restored",
                  "attached", "detached", "final")
        missing = [tag for tag in wanted if tag not in cls.cells]
        if missing:
            raise AssertionError("the script printed no %r line(s):\n%s" % (missing, cls.blob[-4000:]))
        if len(cls.menus) != len(MENU_LINES):
            raise AssertionError("the window printed %d [ROW-MENU] line(s) and this script opens the menu %d"
                                 " time(s):\n%s" % (len(cls.menus), len(MENU_LINES), cls.blob[-4000:]))

    def reading(self, tag):
        if self.proc.returncode != 0:
            raise AssertionError("the window's own Python exit answered rc=%s: %s"
                                 % (self.proc.returncode, self.blob[-4000:]))
        return self.cells[tag]

    def menu(self, name):
        return self.menus[MENU_LINES.index(name)]

    def test_the_window_run_is_green(self):
        self.assertEqual(self.proc.returncode, 0,
                         "the window run did not end green, so no reading below is a reading:\n%s"
                         % self.blob[-4000:])

    # 一、模型行的菜单
    def test_a_model_row_offers_delete_and_choosing_it_deletes_that_model(self):
        opened = self.menu("current-open")
        problems = one_item_problems(opened, DELETE_ITEM, True, False, False)
        problems += choose_problems(self.menu("current-choose"), DELETE_ITEM, 0, DELETE_ITEM)
        problems += model_gone_problems(self.reading("current-before")["state"],
                                        self.reading("current-deleted")["state"],
                                        self.reading("current-before")["state"]["model_order"][1])
        print("[T396-menu] model row %r offers %r; choosing item 0 landed %r; instances %r -> %r"
              % (opened.get("row"), [one.get("name") for one in opened.get("items") or []],
                 self.menu("current-choose").get("landed"),
                 self.reading("current-before")["state"].get("instances"),
                 self.reading("current-deleted")["state"].get("instances")))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_deleting_a_later_model_moves_the_others_up_and_retires_the_identity(self):
        standing = self.reading("other-standing")
        deleted = self.reading("other-deleted")
        problems = model_gone_problems(standing["state"], deleted["state"], deleted["deleted"])
        readded = self.reading("readded")
        after_order = readded["state"].get("model_order") or []
        new_identity = after_order[-1] if after_order else None
        problems += retired_problems(readded["retired"], new_identity, deleted["state"].get("model_order") or [],
                                     after_order)
        problems += moved_up_problems(deleted.get("rows") or [])
        problems += selection_kept_problems(standing["state"], deleted["state"], deleted["view"],
                                            identity_of(0, SECOND_BONE))
        print("[T396-delete] dropped %r; order %r then %r; re-added as %r"
              % (deleted["deleted"], standing["state"].get("model_order"),
                 deleted["state"].get("model_order"), new_identity))
        self.assertEqual(problems, [], "\n".join(problems))

    # 二、删掉当前模型
    def test_deleting_the_current_model_from_the_menu_clears_the_selection(self):
        problems = one_item_problems(self.menu("current-open"), DELETE_ITEM, True, False, False)
        problems += choose_problems(self.menu("current-choose"), DELETE_ITEM, 0, DELETE_ITEM)
        deleted = self.reading("current-deleted")
        problems += selection_cleared_problems(deleted["state"], deleted["view"])
        print("[T396-current] menu delete: instances %r -> %r, selection %r"
              % (self.reading("current-open")["state"].get("instances"), deleted["state"].get("instances"),
                 deleted["state"].get("selected_bones")))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_deleting_the_current_model_by_the_operator_clears_the_selection_too(self):
        before = self.reading("operator-before")
        after = self.reading("operator-deleted")
        problems = []
        if before["state"].get("selected_bone") != SECOND_BONE:
            problems.append("this arm starts with bone #%d selected and the selection reads %r"
                            % (SECOND_BONE, before["state"].get("selected_bone")))
        problems += model_gone_problems(before["state"], after["state"], after["deleted"])
        problems += selection_cleared_problems(after["state"], after["view"])
        print("[T396-operator] delete_model on the standing model cleared the selection (%r)"
              % (after["state"].get("selected_bones"),))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_one_undo_brings_the_whole_model_back(self):
        for arm, before_tag, after_tag in (("menu", "current-before", "current-restored"),
                                           ("operator", "operator-before", "operator-restored")):
            before = self.reading(before_tag)
            after = self.reading(after_tag)
            problems = restored_problems(before["state"], after["state"], before.get("rows") or [],
                                         after.get("rows") or [])
            self.assertEqual(problems, [], "%s arm: %s" % (arm, "\n".join(problems)))
        print("[T396-undo] one undo restored %r rows of the model both times"
              % (len(self.reading("current-restored").get("rows") or []),))

    # 三、相机行的菜单
    def test_the_camera_row_offers_the_attach_and_its_tick_reads_the_session_cell(self):
        problems = []
        detached = self.menu("camera-open-detached")
        problems += one_item_problems(detached, ATTACH_ITEM, True, False, True)
        problems += choose_problems(self.menu("camera-choose-attach"), ATTACH_ITEM, 0, "attach_view")
        attached = self.menu("camera-open-attached")
        problems += one_item_problems(attached, ATTACH_ITEM, True, True, True)
        if self.reading("attached")["state"].get("view_attached") is not True:
            problems.append("after the context menu attached the view the session cell reads %r"
                            % (self.reading("attached")["state"].get("view_attached"),))
        if self.reading("detached")["state"].get("view_attached") is not False:
            problems.append("after the View menu row detached the view the session cell reads %r"
                            % (self.reading("detached")["state"].get("view_attached"),))
        problems += tick_problems(detached, False)
        problems += tick_problems(attached, True)
        problems += tick_problems(self.menu("camera-open-detached-again"), False)
        problems += choose_problems(self.menu("camera-choose-attach-again"), ATTACH_ITEM, 0, "attach_view")
        final = self.reading("final")["state"].get("view_attached")
        if final is not True:
            problems.append("the last choice from the context menu attached the view and the session cell reads %r"
                            % (final,))
        print("[T396-camera] tick before/after/again = %r / %r / %r; session cell final=%r"
              % (detached["items"][0].get("checked"), attached["items"][0].get("checked"),
                 self.menu("camera-open-detached-again")["items"][0].get("checked"), final))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_view_menu_row_and_the_context_menu_read_the_same_cell(self):
        before = menu_rows(self.proc.stdout or "", after=False).get(ATTACH_ITEM)
        after = menu_rows(self.proc.stdout or "", after=True).get(ATTACH_ITEM)
        problems = []
        if before is None or after is None:
            problems.append("the window reported no [MENU] row for %r" % (ATTACH_ITEM,))
        else:
            if before.get("checked") is not False:
                problems.append("the View menu row is ticked before anything attached (%r)" % (before,))
            if after.get("checked") is not True:
                problems.append("the View menu row is not ticked while the session cell says attached (%r)"
                                % (after,))
        print("[T396-tick] View menu row checked before=%r after=%r"
              % (before and before.get("checked"), after and after.get("checked")))
        self.assertEqual(problems, [], "\n".join(problems))

    # 四、没有可用项的行
    def test_a_row_with_no_applicable_item_opens_no_menu(self):
        problems = no_menu_problems(self.menu("bone"))
        problems += no_menu_problems(self.menu("group"))
        print("[T396-nomenu] bone row opened=%r items=%r; group row opened=%r items=%r"
              % (self.menu("bone").get("opened"), self.menu("bone").get("items"),
                 self.menu("group").get("opened"), self.menu("group").get("items")))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_right_click_lands_the_row_and_the_menu_does_not_disturb_it(self):
        problems = landed_on_the_click_problems(self.reading("bone-before")["state"],
                                                self.reading("bone-after")["state"], SECOND_BONE,
                                                self.first_bones[SECOND_BONE]["name"])
        problems += selection_untouched_problems(self.reading("group-before")["state"],
                                                 self.reading("group-after")["state"],
                                                 self.reading("group-after")["view"],
                                                 identity_of(0, SECOND_BONE))
        print("[T396-landing] the right click landed bone #%d (%r); the group row's menu moved nothing"
              % (SECOND_BONE, self.first_bones[SECOND_BONE]["name"]))
        self.assertEqual(problems, [], "\n".join(problems))


class TheJudgementItselfTest(unittest.TestCase):
    """每一条判据的反证：把同一份判断喂给它自己的坏读数，红要红在它点名的那一句上。"""

    @classmethod
    def setUpClass(cls):
        cls.proc = the_run()
        cls.blob = text_of(cls.proc)
        cls.cells = cells_of(cls.blob)
        cls.menus = menu_lines(cls.blob)
        cls.first_bones, cls.second_bones = asset_bones()

    def menu(self, name):
        return dict(self.menus[MENU_LINES.index(name)])

    def told(self, problems):
        print("[T396] forged red: " + " | ".join(problems))
        return problems

    def test_one_line_fed_twice_is_red(self):
        opened = self.menu("current-open")
        problems = self.told(choose_problems(opened, DELETE_ITEM, 0, DELETE_ITEM))
        self.assertTrue(problems, "a step that only opened the menu passed as 'it chose item 0': %r" % (opened,))

    def test_an_item_with_another_name_is_red(self):
        bad = self.menu("current-open")
        bad["items"] = [dict(bad["items"][0], name="attach_view")]
        self.assertTrue(any("offers" in line for line in
                            self.told(one_item_problems(bad, DELETE_ITEM, True, False, False))),
                        "a model row whose menu item reads another thing passed: %r" % (bad,))

    def test_an_enabled_state_that_is_flipped_is_red(self):
        bad = self.menu("current-open")
        bad["items"] = [dict(bad["items"][0], enabled=False)]
        self.assertTrue(any("enabled" in line for line in
                            self.told(one_item_problems(bad, DELETE_ITEM, True, False, False))),
                        "a disabled delete item passed as enabled: %r" % (bad,))

    def test_a_tick_that_is_flipped_is_red(self):
        bad = self.menu("camera-open-attached")
        bad["items"] = [dict(bad["items"][0], checked=False)]
        self.assertTrue(any("checked" in line for line in self.told(tick_problems(bad, True, True))),
                        "a context menu tick that says off while the cell says on passed: %r" % (bad,))
        bad = self.menu("camera-open-attached")
        bad["items"] = [dict(bad["items"][0], checked=True)]
        self.assertTrue(any("View menu" in line for line in self.told(tick_problems(bad, True, False))),
                        "the View menu row's tick was accepted while the cell says off: %r" % (bad,))

    def test_a_menu_that_opened_on_a_row_with_nothing_passed(self):
        bad = self.menu("bone")
        bad["opened"] = True
        bad["items"] = [{"name": DELETE_ITEM, "enabled": True, "checked": False, "checkable": False}]
        self.assertTrue(self.told(no_menu_problems(bad)), "a bone row that opened a menu passed: %r" % (bad,))

    def test_a_model_that_stayed_in_the_order_is_red(self):
        before = self.cells["other-standing"]["state"]
        bad = dict(self.cells["other-deleted"]["state"])
        bad["model_order"] = list(before["model_order"])
        bad["deleted"] = before["model_order"][0]
        self.assertTrue(self.told(model_gone_problems(before, bad, bad["deleted"])),
                        "an order that never lost the deleted identity passed: %r" % (bad,))

    def test_a_selection_that_stayed_on_the_deleted_models_bone_is_red(self):
        bad = dict(self.cells["operator-deleted"]["state"])
        bad["selected_bone"] = SECOND_BONE
        bad["selected_bones"] = [self.second_bones[SECOND_BONE]["name"]]
        view = dict(self.cells["operator-deleted"]["view"])
        view["selected_identities"] = [identity_of(0, SECOND_BONE)]
        view["selected_rows"] = 1
        problems = self.told(selection_cleared_problems(bad, view))
        self.assertTrue(any("same-numbered bone" in line for line in problems),
                        "a selection still standing on the deleted model's bone passed: %r" % (problems,))

    def test_a_model_that_came_back_without_one_key_is_red(self):
        before = self.cells["current-before"]
        rows_before = before.get("rows") or []
        rows_after = [dict(one) for one in rows_before]
        for one in rows_after:
            if one.get("key_frames"):
                one["key_frames"] = one["key_frames"][:-1]
                break
        problems = self.told(restored_problems(before["state"], self.cells["current-restored"]["state"],
                                               rows_before, rows_after))
        self.assertTrue(any("rows of the restored model" in line for line in problems),
                        "a model that came back with one key less passed as 'the whole model': %r" % (problems,))

    def test_a_row_model_that_did_not_move_up_is_red(self):
        before = dict(self.cells["other-standing"])
        problems = self.told(moved_up_problems(before.get("rows") or []))
        self.assertTrue(any("top-level rows" in line for line in problems),
                        "a row model that still addresses the deleted model's place passed: %r" % (problems,))

    def test_a_retired_identity_that_came_back_is_red(self):
        before = self.cells["readded"]
        order = self.cells["other-deleted"]["state"].get("model_order") or []
        after_order = list(order) + [before["retired"]]
        problems = self.told(retired_problems(before["retired"], before["retired"], order, after_order))
        self.assertTrue(any("retired identity" in line for line in problems),
                        "the retired identity handed out again passed: %r" % (problems,))

    def test_a_refusal_that_the_selection_moved_on_is_red(self):
        before = self.cells["bone-before"]["state"]
        moved = dict(self.cells["bone-after"]["state"], selected_bone=FIRST_BONE)
        problems = self.told(landed_on_the_click_problems(before, moved, SECOND_BONE,
                                                          self.first_bones[SECOND_BONE]["name"]))
        self.assertTrue(any("selected_bone" in line for line in problems),
                        "a right click that landed on another bone passed: %r" % (problems,))


if __name__ == "__main__":
    unittest.main(verbosity=2)
