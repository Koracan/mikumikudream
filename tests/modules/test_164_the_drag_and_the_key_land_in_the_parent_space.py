#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 这一整个模块只判一件事：绑上去之后，键空间就是它挂着的那根骨的父空间——手柄、拖出来的数、落下去的键与一条链的 goal 那一格都是同一个空间里的数。
"""绑定的节点拖一点微调时，画面跟着指针走同样的量，落下来的键是父骨空间里的偏移；没绑的骨拖起来与今天一样。
一条链的 goal 住在骨里时（足ＩＫ 那一格），把它写成末端此刻的世界点之后，同一帧再读回来末端不动。"""
import json
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root  # noqa: E402
from control_port_support import Port, run_code  # noqa: E402

TMP = tmp_root.tmp_dir("t164-the-drag-lands-in-the-parent-space")
PENDULUM = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
ARMS = os.path.join(ROOT, "assets", "fixtures", "arms-without-ik.pmx")
LEG = os.path.join(ROOT, "assets", "fixtures", "single-leg-ik.pmx")
MARK = "[T164] "
#  绕 z 转四分之一圈的那一格（正弦与余弦）：父骨的世界因此不是单位阵，键空间与"自家父骨"才分得开。
QUARTER_TURN = 0.7071067811865476
#  每个场景重放同一条像素路径：各场景的指针输入逐位相同，于是读数之间只差产品那一侧的事。
DRAG_START = (640, 400)
DRAG_STEPS = ((700, 430), (760, 460))
#  世界单位：这些模型高不过几格，旋转一次来回的浮点差在 1e-6 上下，判据留三个数量级的余量。
TOLERANCE = 1.0e-3
#  被绑的那根骨在完全没有键的时候站在 (0, 1, 0)：父骨挪到同一点上，有没有绑定，指针的支点与射线都是同一条。
PARENT_OFFSET = (0.0, 1.0, 0.0)
#  父骨是一根骨、被绑的节点挂上去之后站在它的头上：这两条参数在两个场景里各绑一次。
HANGING_BONE = "支点"
FAR_BONE = "先端"
PARENT_BONE = "全ての親"
#  足ＩＫ 那一格：goal 住在骨里，而那根骨可以挂到别的模型的骨上——它自己就是那条链的目标。
ROD = "棒"
LEG_GOAL = "左足ＩＫ"
LEG_END = "左足首"
#  控制器是它的链计划给它起的名字；它自己的一条轨，挂上去之后仍然按父骨空间里的偏移读。
GOAL = "left_arm_ik"

SCRIPT = r"""
import json
import os

import mmdm

PENDULUM = %r
ARMS = %r
LEG = %r
OUT = %r
QUARTER_TURN = %r
DRAG_START = %r
DRAG_STEPS = %r
HANGING_BONE = %r
FAR_BONE = %r
PARENT_BONE = %r
GOAL = %r
PARENT_OFFSET = %r
ROD = %r
LEG_GOAL = %r


def call(op, **params):
    try:
        answer = mmdm.invoke_operator(op, **params)
        return {"ok": True, "data": answer.get("data"), "error": ""}
    except BaseException as exc:
        return {"ok": False, "data": None, "error": str(exc)[:300]}


def bones(tag):
    path = os.path.join(OUT, tag + ".json")
    if os.path.exists(path):
        os.remove(path)
    answer = call("dump_bones", output=path)
    if not os.path.exists(path):
        return {"error": answer}
    out = {}
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                one = json.loads(line)
                out[one["bone"]] = one["m"]
    return out


def cells():
    '''选择那一行在属性面板上的七个数：骨或控制器，候选盖在键上。'''
    return (call("properties").get("data") or {}).get("pose")


def drag(tag):
    '''同一条像素路径：先把指针放在起点（'g' 站在它上面），按下 g，然后走两步。'''
    call("window_pointer", at="%%d,%%d" %% DRAG_START, phase="move")
    call("window_key", key="g")
    for at in DRAG_STEPS:
        call("window_pointer", at="%%d,%%d" %% at, phase="move")
    return bones(tag)


def two_models(second=PENDULUM):
    '''#1 是父模型：根骨转过四分之一圈、并挪到被绑的那根骨本来站的那一点上（于是挂上去之后指针的支点不变），
    #2 是要挂上去的那一份；交回 #1 的骨。'''
    call("new_project")
    call("switch_physics", on=False)
    call("add_model", path=PENDULUM)
    call("add_model", path=second)
    call("select_bone", index=0, model="#1")
    call("edit_pose", component="py", value=PARENT_OFFSET[1])
    call("edit_pose", component="rz", value=QUARTER_TURN)
    call("edit_pose", component="rw", value=QUARTER_TURN)
    call("keypose", frame=0)
    return bones("parent")


reading = {}

# 一、没绑的那根骨：拖一段、落键，读数与今天一样（世界动多少，键就动多少）。
reading["parent_alone"] = two_models()
call("select_bone", index=1, model="#2")
reading["alone_before"] = bones("alone-before")
reading["alone_keys_before"] = cells()
reading["alone_during"] = drag("alone-during")
reading["alone_keys_during"] = cells()
reading["alone_landed_keys"] = call("keypose", frame=0)
reading["alone_landed"] = bones("alone-landed")

# 二、挂到那根转过的父骨上：拖同样的像素，键与画面都落在父骨空间里。
reading["parent_bound"] = two_models()
call("select_bone", index=1, model="#2")
reading["bound_write"] = call("external_parent", node=HANGING_BONE, frame=0, target_model="#1",
                              target_bone=PARENT_BONE)
call("select_bone", index=1, model="#2")
reading["bound_before"] = bones("bound-before")
reading["bound_keys_before"] = cells()
reading["bound_during"] = drag("bound-during")
reading["bound_keys_during"] = cells()
reading["bound_landed_keys"] = call("keypose", frame=0)
reading["bound_landed"] = bones("bound-landed")
reading["bound_key"] = call("motion_key", name=HANGING_BONE, frame=0, model="#2")

# 三、同一份场景里另加一条别处的绑定：没绑的那根骨拖出来的数一个字节也不变。
reading["parent_elsewhere"] = two_models()
call("select_bone", index=1, model="#2")
reading["loose_during"] = drag("loose-during")
reading["loose_keys"] = cells()
call("viewport_key", key="escape")
reading["elsewhere_write"] = call("external_parent", node=FAR_BONE, frame=0, target_model="#1",
                                  target_bone="棒")
call("select_bone", index=1, model="#2")
reading["beside_during"] = drag("beside-during")
reading["beside_keys"] = cells()

# 四、绑定的那一端是控制器：手柄与标记画在它真正站着的地方，拖它记的是父骨空间里的偏移。
def controller_of_a_model(second):
    call("new_project")
    call("switch_physics", on=False)
    call("add_model", path=PENDULUM)
    call("add_model", path=second)
    rows = (call("row_model").get("data") or {}).get("rows") or []
    found = [row for row in rows if row.get("name") == GOAL]
    return found[0] if found else None


def handle_pixel():
    family = (call("handles", width=1280, height=800).get("data") or {}).get("translate") or {}
    return family.get("pivot_screen")


def marker_at(pixel):
    if pixel is None:
        return None
    picked = call("pick", x=pixel[0], y=pixel[1], width=1280, height=800)
    return (picked.get("data") or {}).get("controller")


def turned_parent():
    call("select_bone", index=0, model="#1")
    call("edit_pose", component="rz", value=QUARTER_TURN)
    call("edit_pose", component="rw", value=QUARTER_TURN)
    call("keypose", frame=0)
    return bones("turned-parent")


reading["controller_found"] = False
goal = controller_of_a_model(ARMS)
if goal is not None:
    reading["controller_found"] = True
    # 转过的父骨：手柄与标记都要挪到它挂着的那根骨头上。
    reading["controller_parent"] = turned_parent()
    call("select_row", row=goal["identity"])
    reading["controller_pixel_loose"] = handle_pixel()
    reading["controller_write"] = call("external_parent", node=GOAL, frame=0, target_model="#1",
                                       target_bone=PARENT_BONE)
    call("select_row", row=goal["identity"])
    reading["controller_pixel_bound"] = handle_pixel()
    reading["controller_marker_bound"] = marker_at(reading["controller_pixel_bound"])
    reading["controller_marker_at_the_loose_pixel"] = marker_at(reading["controller_pixel_loose"])
    reading["controller_keys_before"] = cells()
    drag("controller-during")
    reading["controller_keys_during"] = cells()
    reading["controller_landed_keys"] = call("keypose", frame=0)
    reading["controller_keys_landed"] = cells()
    reading["controller_chains_landed"] = call("ik_chains", model="#2")

# 五、同一个控制器挂在没有转过的父骨上：同一个像素路径，两者的差就是父骨世界那一次转动。
goal_flat = controller_of_a_model(ARMS)
reading["controller_flat_found"] = goal_flat is not None
if goal_flat is not None:
    call("select_row", row=goal_flat["identity"])
    reading["controller_flat_write"] = call("external_parent", node=GOAL, frame=0, target_model="#1",
                                            target_bone=PARENT_BONE)
    call("select_row", row=goal_flat["identity"])
    reading["controller_flat_keys_before"] = cells()
    drag("controller-flat-during")
    reading["controller_flat_keys_during"] = cells()


# 六、goal 住在骨里、而那根骨挂在另一份模型的骨上（足ＩＫ 那一格就是它）：ik_snapshot 把末端此刻的世界点写进那一格，
# 同一帧再读回来末端一个位置也不动；不挂的那一份作对照。
def bone_row(name):
    rows = (call("row_model").get("data") or {}).get("rows") or []
    found = [row for row in rows if row.get("kind") == "bone" and row.get("name") == name]
    return found[0] if found else None


def goal_worlds():
    chains = (call("ik_chains", model="#2").get("data") or {}).get("chains") or []
    return {chain["goal"]: chain["goal_world"] for chain in chains}


def leg_scene(bound):
    call("new_project")
    call("switch_physics", on=False)
    call("add_model", path=PENDULUM)
    call("add_model", path=LEG)
    call("select_bone", index=0, model="#1")
    call("edit_pose", component="py", value=PARENT_OFFSET[1])
    call("edit_pose", component="rz", value=QUARTER_TURN)
    call("edit_pose", component="rw", value=QUARTER_TURN)
    call("keypose", frame=0)
    out = {"write": None}
    if bound:
        call("select_row", row=bone_row(LEG_GOAL)["identity"])
        out["write"] = call("external_parent", node=LEG_GOAL, frame=0, target_model="#1", target_bone=ROD)
    call("select_row", row=bone_row(LEG_GOAL)["identity"])
    out["before"] = bones("leg-bound-before" if bound else "leg-loose-before")
    out["chains_before"] = goal_worlds()
    out["snapshot"] = call("ik_snapshot", chain=LEG_GOAL, frame=0)
    out["after"] = bones("leg-bound-after" if bound else "leg-loose-after")
    out["chains_after"] = goal_worlds()
    return out


reading["leg_found"] = bone_row(LEG_GOAL) is not None
reading["leg_bound"] = leg_scene(True) if reading["leg_found"] else None
reading["leg_loose"] = leg_scene(False) if reading["leg_found"] else None

print(%r + json.dumps(reading, ensure_ascii=False, sort_keys=True))
""" % (PENDULUM, ARMS, LEG, TMP, QUARTER_TURN, DRAG_START, DRAG_STEPS, HANGING_BONE, FAR_BONE, PARENT_BONE, GOAL,
       PARENT_OFFSET, ROD, LEG_GOAL, MARK)


_ARM = {}


def the_window_arm():
    if "run" in _ARM:
        return _ARM["run"]
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    window = Port(label="t164-the-drag-lands-in-the-parent-space")
    if window.port is None:
        raise AssertionError("the window opened no control port at all: %s" % " / ".join(window.lines[-20:]))
    try:
        answer = run_code(window.port, SCRIPT)
        if answer.get("status") != "ok":
            raise AssertionError("the window script did not run: %s" % json.dumps(answer)[-1500:])
        block = None
        for line in (answer.get("stdout") or "").splitlines():
            if line.startswith(MARK):
                block = json.loads(line[len(MARK):])
        if block is None:
            raise AssertionError("the window script printed no reading line: %s" % json.dumps(answer)[-1500:])
    finally:
        window.close()
    _ARM["run"] = block
    return block


def head(matrix):
    return [matrix[3], matrix[7], matrix[11]]


def placed(parent_world, offset):
    '''把父空间里的那个偏移搬到世界：父骨的 world 乘它（行主序，第四列是原点）。'''
    return [parent_world[0] * offset[0] + parent_world[1] * offset[1] + parent_world[2] * offset[2] + parent_world[3],
            parent_world[4] * offset[0] + parent_world[5] * offset[1] + parent_world[6] * offset[2] + parent_world[7],
            parent_world[8] * offset[0] + parent_world[9] * offset[1] + parent_world[10] * offset[2] + parent_world[11]]


def difference(one, other):
    return [other[0] - one[0], other[1] - one[1], other[2] - one[2]]


class TheDragAndTheKeyLandInTheParentSpace(unittest.TestCase):

    def assertPlaced(self, message, expected, actual):
        gap = max(abs(a - b) for a, b in zip(expected, actual))
        self.assertLessEqual(gap, TOLERANCE, "%s: expected %r, read %r (gap %.6g)"
                             % (message, expected, actual, gap))

    def test_the_bound_bone_moves_by_the_amount_the_pointer_asked_for(self):
        arm = the_window_arm()
        loose = difference(head(arm["alone_before"][HANGING_BONE]), head(arm["alone_during"][HANGING_BONE]))
        bound = difference(head(arm["bound_before"][HANGING_BONE]), head(arm["bound_during"][HANGING_BONE]))
        self.assertPlaced("the same pointer path moved the bound bone by another amount than it moved the same bone"
                          " with no binding (a turned parent read in the wrong space is a rotation of the movement,"
                          " not the movement)", loose, bound)
        keyed = difference(arm["bound_keys_before"]["translation"], arm["bound_keys_during"]["translation"])
        self.assertPlaced("the offset the drag wrote is not the movement read in the parent's own space",
                          placed(arm["parent_bound"][PARENT_BONE], keyed), bound)

    def test_the_key_lands_as_the_offset_and_the_picture_stays_where_it_stood(self):
        arm = the_window_arm()
        self.assertTrue(arm["bound_landed_keys"]["data"]["written"], arm["bound_landed_keys"])
        written = arm["bound_key"]["data"]
        self.assertTrue(written["found"], written)
        self.assertEqual(written["translation"], arm["bound_keys_during"]["translation"],
                         "the key that landed is not the number the drag showed")
        self.assertEqual(arm["bound_landed"], arm["bound_during"],
                         "reading the frame back after the key landed moved the picture")
        parent = arm["parent_bound"][PARENT_BONE]
        self.assertPlaced("the bone does not stand where its key puts it in the parent's space",
                          placed(parent, written["translation"]), head(arm["bound_landed"][HANGING_BONE]))

    def test_a_loose_bone_still_moves_by_its_own_key_and_lands_where_it_stood(self):
        arm = the_window_arm()
        moved = difference(head(arm["alone_before"][HANGING_BONE]), head(arm["alone_during"][HANGING_BONE]))
        self.assertGreater(max(abs(cell) for cell in moved), TOLERANCE,
                           "the drag moved the loose bone nowhere: %r" % (moved,))
        keyed = difference(arm["alone_keys_before"]["translation"], arm["alone_keys_during"]["translation"])
        self.assertPlaced("a bone under its own parent no longer moves by its own key", keyed, moved)
        self.assertEqual(arm["alone_landed"], arm["alone_during"],
                         "reading the frame back after the key landed moved the loose picture")

    def test_a_binding_elsewhere_leaves_a_loose_drag_exactly_where_it_was(self):
        arm = the_window_arm()
        self.assertTrue(arm["elsewhere_write"]["ok"], arm["elsewhere_write"])
        self.assertEqual(arm["loose_keys"], arm["beside_keys"],
                         "a binding on another node changed the numbers a loose bone's drag writes")
        self.assertEqual(arm["loose_during"][HANGING_BONE], arm["beside_during"][HANGING_BONE],
                         "a binding on another node changed where a loose bone's drag puts it")

    def test_a_bound_controller_is_handled_where_it_stands(self):
        arm = the_window_arm()
        self.assertTrue(arm["controller_found"], "the fixture carries no controller")
        self.assertTrue(arm["controller_write"]["ok"], arm["controller_write"])
        self.assertNotEqual(arm["controller_pixel_bound"], arm["controller_pixel_loose"],
                            "the handle stays where the capture bone puts the controller instead of standing on the"
                            " bone it hangs on")
        self.assertEqual(arm["controller_marker_bound"], GOAL,
                         "the marker under the bound controller's handle is not that controller")
        self.assertNotEqual(arm["controller_marker_at_the_loose_pixel"], GOAL,
                            "the bound controller's marker is still drawn where it stood before the binding")

    def test_a_bound_controller_is_dragged_in_the_parent_space(self):
        arm = the_window_arm()
        self.assertTrue(arm["controller_found"], "the fixture carries no controller")
        self.assertTrue(arm["controller_flat_found"], "the second controller scene did not open")
        turned = difference(arm["controller_keys_before"]["translation"],
                            arm["controller_keys_during"]["translation"])
        flat = difference(arm["controller_flat_keys_before"]["translation"],
                          arm["controller_flat_keys_during"]["translation"])
        self.assertGreater(max(abs(cell) for cell in flat), TOLERANCE,
                           "the drag moved the controller nowhere: %r" % (flat,))
        self.assertPlaced("the same pointer path written under a turned parent bone is not the same world offset",
                          flat, placed(arm["controller_parent"][PARENT_BONE], turned))
        self.assertTrue(arm["controller_landed_keys"]["data"]["written"], arm["controller_landed_keys"])
        landed = arm["controller_keys_landed"]["translation"]
        self.assertPlaced("the key that landed is not the value the drag showed", arm["controller_keys_during"]["translation"],
                          landed)
        goals = {chain["goal"]: chain["goal_world"] for chain in arm["controller_chains_landed"]["data"]["chains"]}
        self.assertPlaced("the key that landed is not the offset the chain's goal stands at, read in the parent's"
                          " space", goals[GOAL], placed(arm["controller_parent"][PARENT_BONE], landed))

    def the_goal_takes_the_end_place(self, scene, what):
        '''这一格写成末端此刻站的那一点：写完之后 goal 就站在末端站过的地方，同一帧再读回来末端不动。'''
        self.assertTrue(scene["snapshot"]["data"]["written"], "%s: the snapshot wrote nothing: %r" % (what, scene["snapshot"]))
        end_before = head(scene["before"][LEG_END])
        goal_before = head(scene["before"][LEG_GOAL])
        goal_after = scene["chains_after"][LEG_GOAL]
        self.assertGreater(max(abs(a - b) for a, b in zip(goal_before, goal_after)), TOLERANCE,
                           "%s: the goal already stood where the end bone stands, so this scene judges nothing"
                           % what)
        self.assertPlaced("%s: the goal does not stand where the end bone stood, so the key written is not that"
                          " point read in the space the goal lives in" % what, end_before, goal_after)
        self.assertPlaced("%s: reading the frame back after the snapshot moved the end bone" % what, end_before,
                          head(scene["after"][LEG_END]))

    def test_a_goal_bone_that_hangs_takes_the_end_s_place(self):
        arm = the_window_arm()
        self.assertTrue(arm["leg_found"], "the fixture carries no goal bone this scene can name")
        self.assertTrue(arm["leg_bound"]["write"]["ok"], arm["leg_bound"]["write"])
        self.the_goal_takes_the_end_place(arm["leg_bound"], "a goal bone hanging on another model's bone")

    def test_a_goal_bone_under_its_own_parent_takes_the_end_s_place(self):
        arm = the_window_arm()
        self.assertTrue(arm["leg_found"], "the fixture carries no goal bone this scene can name")
        self.the_goal_takes_the_end_place(arm["leg_loose"], "a goal bone under its own parent")


if __name__ == "__main__":
    unittest.main()
