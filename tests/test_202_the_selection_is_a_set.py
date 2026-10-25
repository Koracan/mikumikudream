#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起一个窗口进程（一次 python 脚本跑完整串），所以它在 tests/window_ledger.py 的
#   WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""选择是一组，主选中是最后点的那一根。

判的都是产品自报的读数：会话状态那份机读答案（selected_bone / selected_bone_name / selected_bones /
gesture_bones）、结构视图读数（selected_identities / folded / visible_rows）、活控件读数（properties 的
bone 与 bone_name）与行模型（骨的名字）。一次窗口进程走完整串，每一条都是同一个会话内的前后差。

一、两格同时可见：旧的单值那一格是主选中（最后点的那一根），新的身份数组是整组（按点击顺序）。
二、行点击算子的三种模式：替换清空再加、加选并进去、移除拿掉那一根；同一根再点一次只是成为主选中。
三、三种入口凑出的集合一致：行点击算子、视口 Ctrl + 左键、结构视图里那一次行点击。
四、主选中决定属性面板显示谁，也决定 G 那条手势落在哪一根骨上。
五、点空白清空集合（主选中变空），候选姿态不受影响；Ctrl + 在空白处按一下不动集合。
六、结构视图点组行只折叠，选择不动。
七、换模型之后选择回默认。

判不了的：手柄真正画在哪个像素（那是一张画的事，test_156 读的是像素），这里读的是"G 那条手势落在哪根骨上"
——手柄与属性面板读的是同一格主选中。Shift 连选那一段"哪几行"由控件自己的当前行算出来，无头那一路没有
把鼠标交给结构视图的缝（与结构视图表头那一条同一个形状），判的是同一条路：add 一行一行给下去的集合与读数。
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

from test_13_gui_shell import gui_environment, text_of  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t202-the-selection-is-a-set")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
OTHER_MODEL = os.path.join(FIXTURES, "append-chain.pmx")

#: 视口里点得中的两根骨（支点与先端）：第三根（棒）的像素与先端重合，点下去拾取到的是先端。
WAY_BONE = 1
TIP_BONE = 3
EMPTY_PIXEL = (10.0, 10.0)
#: 结构视图里那一段要折叠的组：pendulum 的 ungrouped 底下有三根骨。
FOLD_GROUP = "group:ungrouped"
MARK = "T202 "

SCRIPT = r'''
import json
import mmdm

MODEL = @MODEL@
MOTION = @MOTION@
OTHER_MODEL = @OTHER@
WAY = @WAY@
TIP = @TIP@
EMPTY_X = @EMPTY_X@
EMPTY_Y = @EMPTY_Y@
FOLD_GROUP = @FOLD_GROUP@


def named(the_operator, **params):
    answer = mmdm.invoke_operator(the_operator, **params)
    data = answer.get("data")
    return data if isinstance(data, dict) else {}


def st():
    cells = named("state")
    return {"sel": cells.get("selected_bone"), "name": cells.get("selected_bone_name"),
            "set": cells.get("selected_bones"), "held": cells.get("gesture_bones")}


def view():
    cells = named("structure_view")
    return {"selected": cells.get("selected_identities"), "main": cells.get("selected_identity"),
            "folded": cells.get("folded"), "visible": cells.get("visible_rows"),
            "session_main": cells.get("session_selected_identity"),
            "matches": cells.get("selection_matches_the_session")}


def props():
    cells = named("widgets").get("properties") or {}
    return {"bone": cells.get("bone"), "name": cells.get("bone_name")}


def say(tag, **cells):
    print("T202 " + tag + " " + json.dumps(cells, ensure_ascii=False, sort_keys=True))


def pixel(bone):
    read = named("pixel_of", bone=bone)
    return float(read["pixel_x"]), float(read["pixel_y"])


def trying(the_operator, **params):
    """一次调用被拒绝也接着跑：红要红在判据那一句上，不红在脚本的半路退出上。"""
    try:
        return bool(mmdm.invoke_operator(the_operator, **params).get("ok"))
    except BaseException:
        return False


def press(x, y, ctrl=False):
    params = {"phase": "press", "x": x, "y": y}
    if ctrl:
        params["ctrl"] = True
    return trying("gizmo_mouse", **params)


def drag(bone, dx):
    x, y = pixel(bone)
    trying("gizmo_mouse", phase="press", x=x, y=y)
    trying("gizmo_mouse", phase="move", x=x + dx, y=y)
    trying("gizmo_mouse", phase="release", x=x + dx, y=y)


def row(identity, mode=None):
    params = {"row": identity}
    if mode is not None:
        params["mode"] = mode
    return trying("structure_row", **params)


def clear_the_selection():
    trying("structure_row", row="model:0")


named("open_model", path=MODEL)
named("open_motion", path=MOTION)
rows = named("row_model").get("rows") or []
names = {}
for entry in rows:
    identity = str(entry.get("identity") or "")
    if identity.startswith("bone:"):
        names[int(identity[5:])] = entry.get("name")
way_x, way_y = pixel(WAY)
tip_x, tip_y = pixel(TIP)
say("opened", names=names, way_pixel=[way_x, way_y], tip_pixel=[tip_x, tip_y], **st())

# 一、三种模式
trying("select_row", row="bone:%d" % WAY)
say("replace", view=view(), props=props(), **st())
trying("select_row", row="bone:%d" % TIP, mode="add")
say("add", view=view(), props=props(), **st())
trying("select_row", row="bone:%d" % WAY, mode="add")
say("add-again", view=view(), props=props(), **st())
trying("select_row", row="bone:%d" % TIP, mode="remove")
say("remove", view=view(), props=props(), **st())
trying("select_row", row="bone:%d" % TIP, mode="replace")
say("replace-again", **st())

# 二、三种入口
clear_the_selection()
trying("select_row", row="bone:%d" % WAY)
trying("select_row", row="bone:%d" % TIP, mode="add")
say("entry-rows", **st())

clear_the_selection()
press(way_x, way_y)
press(tip_x, tip_y, ctrl=True)
say("entry-viewport", **st())

clear_the_selection()
row("bone:%d" % WAY)
row("bone:%d" % TIP, "add")
say("entry-view", view=view(), **st())

# 三、主选中：属性面板与 G 那条手势
trying("viewport_key", key="g")
trying("gizmo_mouse", phase="move", x=tip_x + 24.0, y=tip_y)
say("gesture", props=props(), **st())
trying("viewport_key", key="escape")
say("gesture-dropped", **st())

# 四、点空白：集合清空，候选姿态不受影响；Ctrl + 空白处不动集合
clear_the_selection()
trying("select_row", row="bone:%d" % WAY)
trying("select_row", row="bone:%d" % TIP, mode="add")
press(EMPTY_X, EMPTY_Y, ctrl=True)
say("ctrl-empty", **st())
drag(TIP, 30.0)
say("held", **st())
press(EMPTY_X, EMPTY_Y)
say("blank-press", **st())
trying("viewport_key", key="escape")
say("blank-dropped", **st())

# 五、组行只折叠
clear_the_selection()
trying("select_row", row="bone:%d" % WAY)
trying("select_row", row="bone:%d" % TIP, mode="add")
before = view()
row(FOLD_GROUP)
say("fold", before=before, view=view(), **st())

# 六、换模型回默认
mmdm.invoke_operator("open_model", path=OTHER_MODEL)
say("other-model", **st())
'''

SCRIPT_VALUES = (
    ("@MODEL@", repr(MODEL)),
    ("@MOTION@", repr(MOTION)),
    ("@OTHER@", repr(OTHER_MODEL)),
    ("@WAY@", str(WAY_BONE)),
    ("@TIP@", str(TIP_BONE)),
    ("@EMPTY_X@", repr(EMPTY_PIXEL[0])),
    ("@EMPTY_Y@", repr(EMPTY_PIXEL[1])),
    ("@FOLD_GROUP@", repr(FOLD_GROUP)),
)


def script_text():
    text = SCRIPT
    for name, value in SCRIPT_VALUES:
        text = text.replace(name, value)
    return text


def run_the_window():
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    path = os.path.join(TMP, "the-selection-is-a-set.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(script_text())
    argv = [environment.exe, "python", "--profile", "none", "--script", path]
    return subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=env, cwd=ROOT)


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


def name_of(names, bone):
    if bone < 0:
        return ""
    name = names.get(bone)
    if name is None:
        return "bone #%d (the row model has no such bone)" % bone
    return name


def set_problems(cells, expected, names):
    """主选中 = 最后点的那一根；身份数组 = 整组，按点击顺序；两根骨不重复。

    expected 是点击顺序里的骨下标（由行模型翻成名字）。空 = 这条读数说得对。
    """
    problems = []
    got = cells.get("set")
    if not isinstance(got, list):
        return ["selected_bones is not a list in this reading: %r" % (cells,)]
    wanted = [name_of(names, bone) for bone in expected]
    if got != wanted:
        problems.append("the identity array is %r and the click order was %r" % (got, wanted))
    if len(set(got)) != len(got):
        problems.append("the identity array carries the same bone twice: %r" % (got,))
    main = expected[-1] if expected else -1
    if cells.get("sel") != main:
        problems.append("selected_bone is %r and the last one clicked is %r" % (cells.get("sel"), main))
    if (cells.get("name") or "") != (wanted[-1] if wanted else ""):
        problems.append("selected_bone_name is %r and the last one clicked is %r"
                        % (cells.get("name"), wanted[-1] if wanted else ""))
    return problems


def changed_cells(before, after):
    keys = sorted(set(before) | set(after))
    return [key for key in keys if before.get(key) != after.get(key)]


class TheSelectionIsASet(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = run_the_window()
        cls.blob = text_of(cls.proc)
        cls.cells = readings(cls.blob)
        wanted = ("opened", "replace", "add", "add-again", "remove", "replace-again",
                  "entry-rows", "entry-viewport", "entry-view", "gesture", "gesture-dropped",
                  "ctrl-empty", "held", "blank-press", "blank-dropped", "fold", "other-model")
        missing = [tag for tag in wanted if tag not in cls.cells]
        if missing:
            raise AssertionError("the script printed no %r line(s):\n%s" % (missing, cls.blob[-4000:]))
        #: 行模型给出的骨头身份是 JSON 的键，所以这里翻回整数（名字本身来自资产，不是这一份判据造的）。
        cls.names = {int(key): value for key, value in (cls.cells["opened"].get("names") or {}).items()}

    def reading(self, tag):
        cells = self.cells[tag]
        if self.proc.returncode != 0:
            raise AssertionError("the window's own Python exit answered rc=%s: %s"
                                 % (self.proc.returncode, self.blob[-4000:]))
        return cells

    def assert_selection(self, tag, expected):
        cells = self.reading(tag)
        problems = set_problems(cells, expected, self.names)
        self.assertFalse(problems, "%s: %s (reading %r)" % (tag, "; ".join(problems), cells))
        print("[t202] %s: selected_bones=%r main=%r" % (tag, cells.get("set"), cells.get("sel")))

    # 一、两格同时可见，那一组与主选中
    def test_A_the_two_cells_are_both_there_and_the_main_is_the_last_clicked(self):
        self.assert_selection("opened", [])
        self.assert_selection("replace", [WAY_BONE])
        self.assert_selection("add", [WAY_BONE, TIP_BONE])
        self.assert_selection("remove", [WAY_BONE])
        self.assert_selection("replace-again", [TIP_BONE])
        main = self.reading("add")
        self.assertEqual(main.get("name"), name_of(self.names, TIP_BONE),
                         "the main selection is not the last one clicked: %r" % (main,))
        print("[t202] A: the single cell follows the last click and the array keeps the whole group")

    # 二、三种模式
    def test_B_the_three_modes_each_give_the_right_set(self):
        self.assert_selection("add", [WAY_BONE, TIP_BONE])
        self.assert_selection("remove", [WAY_BONE])
        self.assert_selection("replace-again", [TIP_BONE])
        again = self.reading("add-again")
        self.assertEqual(again.get("set"), [name_of(self.names, TIP_BONE), name_of(self.names, WAY_BONE)],
                         "clicking a bone that is already in the set did not just make it the main one: %r"
                         % (again.get("set"),))
        print("[t202] B: replace clears and adds, add joins the group, remove takes that one out")

    # 三、三种入口
    def test_C_the_three_entries_assemble_the_same_set(self):
        rows = self.reading("entry-rows")
        viewport = self.reading("entry-viewport")
        through_view = self.reading("entry-view")
        wanted = [name_of(self.names, WAY_BONE), name_of(self.names, TIP_BONE)]
        for tag, cells in (("row clicks", rows), ("viewport ctrl + left", viewport),
                           ("a structure view row click", through_view)):
            self.assertEqual(cells.get("set"), wanted,
                             "the %s path assembled %r instead of %r" % (tag, cells.get("set"), wanted))
            self.assertEqual(cells.get("sel"), TIP_BONE,
                             "the %s path left %r as the main selection" % (tag, cells.get("sel")))
        self.assertEqual(through_view.get("view", {}).get("selected"),
                         ["bone:%d" % WAY_BONE, "bone:%d" % TIP_BONE],
                         "the structure view does not show the whole set it assembled: %r"
                         % (through_view.get("view"),))
        print("[t202] C: all three entries assembled %r with main %r" % (wanted, TIP_BONE))

    # 四、主选中决定属性面板与 G 那条手势
    def test_D_the_main_selection_is_what_the_panel_and_the_gesture_read(self):
        cells = self.reading("gesture")
        self.assertEqual(cells.get("props", {}).get("bone"), TIP_BONE,
                         "the properties panel shows a bone that is not the main selection: %r" % (cells.get("props"),))
        self.assertEqual(cells.get("props", {}).get("name"), name_of(self.names, TIP_BONE),
                         "the properties panel names another bone: %r" % (cells.get("props"),))
        self.assertEqual(cells.get("held"), [name_of(self.names, WAY_BONE), name_of(self.names, TIP_BONE)],
                         "the G gesture did not move the whole selected group (gesture_bones %r)"
                         % (cells.get("held"),))
        dropped = self.reading("gesture-dropped")
        self.assertEqual(dropped.get("held"), [], "Esc left the candidate pose behind: %r" % (dropped.get("held"),))
        print("[t202] D: the panel and the gesture both read %r" % (name_of(self.names, TIP_BONE),))

    # 五、点空白清空集合，候选不受影响；Ctrl + 空白不动集合
    def test_E_a_blank_click_clears_the_set_and_keeps_the_candidate(self):
        ctrl = self.reading("ctrl-empty")
        self.assertEqual(ctrl.get("set"), [name_of(self.names, WAY_BONE), name_of(self.names, TIP_BONE)],
                         "Ctrl + a press on empty pixels dropped the set that was being assembled: %r"
                         % (ctrl.get("set"),))
        held = self.reading("held")
        self.assertEqual(held.get("held"), [name_of(self.names, WAY_BONE), name_of(self.names, TIP_BONE)],
                         "this arm did not hold a candidate pose on the whole selected group before the blank"
                         " click: %r" % (held.get("held"),))
        blank = self.reading("blank-press")
        self.assert_selection("blank-press", [])
        self.assertEqual(blank.get("held"), [name_of(self.names, WAY_BONE), name_of(self.names, TIP_BONE)],
                         "clicking empty space dropped the candidate pose (gesture_bones %r)"
                         % (blank.get("held"),))
        dropped = self.reading("blank-dropped")
        self.assertEqual(dropped.get("held"), [], "Esc did not drop the candidate pose")
        print("[t202] E: the blank click emptied the set and the candidate stayed %r" % (held.get("held"),))

    # 六、组行只折叠
    def test_F_a_group_row_only_folds(self):
        fold = self.reading("fold")
        before = fold.get("before") or {}
        after = fold.get("view") or {}
        self.assertIn(FOLD_GROUP, after.get("folded") or [],
                      "clicking the group row did not fold that group: %r" % (after,))
        self.assertLess(after.get("visible"), before.get("visible"),
                        "the group folded and no row disappeared from view: %r -> %r"
                        % (before.get("visible"), after.get("visible")))
        self.assertEqual(fold.get("set"), [name_of(self.names, WAY_BONE), name_of(self.names, TIP_BONE)],
                         "clicking the group row changed the session's set: %r" % (fold.get("set"),))
        self.assertEqual((fold.get("sel"), fold.get("name")),
                         (TIP_BONE, name_of(self.names, TIP_BONE)),
                         "clicking the group row changed the main selection: %r" % (fold,))
        print("[t202] F: the group folded (%r -> %r) and the selection did not move"
              % (before.get("visible"), after.get("visible")))

    # 七、换模型回默认
    def test_G_another_model_puts_the_selection_back_to_its_default(self):
        self.assert_selection("other-model", [])
        other = self.reading("other-model")
        self.assertEqual(other.get("name"), "", "another model still shows a main selection: %r" % (other,))
        print("[t202] G: opening another model left %r" % (other.get("set"),))

    # 成对的反证：同一套判据喂给坏读数，各条都必须红
    def test_H_the_same_judgement_turns_red_on_the_bad_readings(self):
        good = {"set": [name_of(self.names, WAY_BONE), name_of(self.names, TIP_BONE)],
                "sel": TIP_BONE, "name": name_of(self.names, TIP_BONE)}
        self.assertFalse(set_problems(good, [WAY_BONE, TIP_BONE], self.names),
                         "the control reading is judged red: %r" % (good,))
        replaced = dict(good, set=[name_of(self.names, TIP_BONE)])
        self.assertTrue(set_problems(replaced, [WAY_BONE, TIP_BONE], self.names),
                        "an add that replaced the set was accepted: %r" % (replaced,))
        duplicated = dict(good, set=[name_of(self.names, TIP_BONE), name_of(self.names, TIP_BONE)])
        self.assertTrue(set_problems(duplicated, [WAY_BONE, TIP_BONE], self.names),
                        "an add that put the same bone in twice was accepted: %r" % (duplicated,))
        main_first = dict(good, set=[name_of(self.names, TIP_BONE), name_of(self.names, WAY_BONE)],
                          sel=WAY_BONE, name=name_of(self.names, WAY_BONE))
        self.assertTrue(set_problems(main_first, [WAY_BONE, TIP_BONE], self.names),
                        "a set whose main selection is not the last one clicked was accepted: %r" % (main_first,))
        stale = dict(good, sel=-1, name="")
        self.assertTrue(set_problems(stale, [WAY_BONE, TIP_BONE], self.names),
                        "the old single cell losing the main selection was accepted: %r" % (stale,))
        survived = dict(good)
        self.assertTrue(set_problems(survived, [], self.names),
                        "a blank click that left the set standing was accepted: %r" % (survived,))
        before = {"sel": TIP_BONE, "name": name_of(self.names, TIP_BONE),
                  "set": [name_of(self.names, WAY_BONE), name_of(self.names, TIP_BONE)]}
        moved = dict(before, sel=WAY_BONE, name=name_of(self.names, WAY_BONE))
        self.assertTrue(changed_cells(before, moved),
                        "a group row that moved the main selection was accepted: %r" % (moved,))
        print("[t202] H: five bad readings and one moved reading each went red on the same judging functions")


if __name__ == "__main__":
    unittest.main(verbosity=2)
