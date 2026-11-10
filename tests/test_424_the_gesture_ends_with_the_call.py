#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""手势的现场随调用走：每一种收场之后，会话里都读不到"上一次拖到哪儿"。

一条拖拽的现场（按在哪、拖到哪、抓的哪几根、候选种子、这一跑算到哪一帧）不住在会话上：它由调用者
握着，每一次指针 / 按键调用把它带进来。于是同一条手势只有一种活法：调用者手上那一份还在，它就在；
收场的那一下把它交回去，交回来的是空的。

判的都是产品自报的读数，同一次跑内前后两步之差，不与任何存盘基线比：

一、按下去就有一条拖拽开着：handles 那条读数的 dragging 是 true（否则这一臂什么都没判）。
二、每一种收场之后 dragging 是 false，而且下一次移动被点名拒绝（没有拖拽可跟）：放弃（Esc）、
   丢掉候选姿态（discard_candidate_pose）、撤销、换一份文档（new_project）、松手（release）各一臂。
三、收场之后候选姿态该留的留、该走的走：松手那一步候选姿态仍握着（画面停在它上面，落笔的是回车），
   而放弃 / 丢候选 / 撤销 / 换文档之后一根骨都不握。
四、正控：每一种收场之后，再按一次照样拖得起来（判据拦的是"现场没走"，不是"手势坏了"）。

判不了的：会话上到底还留没留那一格（那是编译期的事实：每一次调用都要一份 GizmoGesture，少一格编不过），
拖动期间每显示帧一拍的跟随（test_192 的射程）。
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from test_92_control_port import Port  # noqa: E402
from control_port_support import run_code  # noqa: E402
from door_support import door_script  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t424-gesture-ends")

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")

#   这台样机：1 是被拖的那根骨（支点），与 test_192 同一台。
BONE = 1
FRAME = 0
TRACE = "T424 "

#   一次指针落点离上一处多远：够让手柄认出一条真的位移。
STEPS = (20.0, 30.0, 40.0, 50.0, 60.0)

DOOR = "import mmdm\n" + door_script(MODEL, MOTION)


def open_door(port):
    """一份空工程、一份模型、一份动作，游标停在起始帧上、选中被拖的那根骨。"""
    answer = run_code(port.port, DOOR)
    if answer.get("status") != "ok":
        raise AssertionError("the door did not open: %s" % str(answer.get("message"))[:600])
    if ask(port, "result = mmdm.invoke_operator('set_frame', frame=%d)['data']['frame']" % FRAME) != FRAME:
        raise AssertionError("the door did not leave the cursor on frame %d" % FRAME)
    if ask(port, "result = mmdm.invoke_operator('select_bone', index=%d)['ok']" % BONE) is not True:
        raise AssertionError("the door did not select bone #%d" % BONE)


def ask(port, code):
    """一段读法：答 ok 就是它算出来的那一格，被拒绝就是 None（判据自己点名哪一格读不到）。"""
    answer = run_code(port.port, "import mmdm\n" + code)
    if answer.get("status") != "ok":
        return None
    return answer.get("result")


def try_it(port, code):
    """一次写调用：收下了答 ok，被拒绝了答那条判词（拒绝在这一侧是一次异常）。"""
    answer = run_code(port.port, "import mmdm\n" + code)
    if answer.get("status") == "ok":
        return {"ok": True}
    return {"ok": False, "why": str(answer.get("message"))[:400]}


def dragging(port):
    """手上有没有一条拖拽开着：handles 那条读数里的那一格。"""
    value = ask(port, "result = mmdm.invoke_operator('handles')['data'].get('dragging')")
    if not isinstance(value, bool):
        raise AssertionError("the handles reading carries no 'dragging' cell: %r" % (value,))
    return value


def held(port):
    """候选姿态握着的那几根骨（身份 = 名字）。"""
    value = ask(port, "result = mmdm.invoke_operator('state')['data'].get('gesture_bones')")
    if not isinstance(value, list):
        raise AssertionError("the state reading carries no 'gesture_bones' cell: %r" % (value,))
    return value


def press(port):
    return try_it(port, "p = mmdm.invoke_operator('pixel_of', bone=%d)['data']\n"
                        "mmdm.invoke_operator('gizmo_mouse', phase='press', x=p['pixel_x'], y=p['pixel_y'])"
                  % BONE)


def drag(port, pixels):
    return try_it(port, "mmdm.invoke_operator('gizmo_mouse', phase='move', x=%r, y=%r)"
                  % (pixels[0], pixels[1]))


def let_go(port, pixels):
    return try_it(port, "mmdm.invoke_operator('gizmo_mouse', phase='release', x=%r, y=%r)"
                  % (pixels[0], pixels[1]))


def one_arm(port, name, pixels, ending, reopen=None):
    """一臂：按下、拖一格、收场、再读四格，最后再按一次（正控）。

    reopen 是"收场把那台样机一起带走了"的那一臂要补的一步（换一份文档之后没有模型可点）。"""
    if press(port).get("ok") is not True:
        raise AssertionError("%s: the press was refused, so this arm judges nothing" % name)
    opened = dragging(port)
    moved = drag(port, (pixels + STEPS[0], pixels))
    still_open = dragging(port)
    ended = ending(port)
    closed = dragging(port)
    out = {"arm": name, "opened": opened, "moved": moved, "open_after_drag": still_open, "ended": ended,
           "closed": closed, "held_after": held(port)}
    out["move_after"] = drag(port, (pixels + STEPS[1], pixels))
    if reopen is not None:
        reopen(port)
    out["pressed_again"] = press(port)
    out["open_again"] = dragging(port)
    print(TRACE + name + " " + repr(out))
    return out


class TheGestureEndsWithTheCallTest(unittest.TestCase):
    """五条收场：放弃、丢候选、撤销、换文档、松手。"""

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="t424-gesture", env={"QT_QPA_PLATFORM": "windows"})
        if cls.port.port is None:
            raise AssertionError("the window opened no control port at all:\n%s"
                                 % "\n".join(cls.port.lines)[-4000:])
        cls.arms = {}

        open_door(cls.port)
        cls.arms["escape"] = one_arm(
            cls.port, "escape", 100.0,
            lambda port: try_it(port, "mmdm.invoke_operator('viewport_key', key='escape')"))

        open_door(cls.port)
        cls.arms["discard"] = one_arm(
            cls.port, "discard", 150.0,
            lambda port: try_it(port, "mmdm.invoke_operator('discard_candidate_pose')"))

        open_door(cls.port)
        #   这一段脚本装的模型与动作是一步撤销：撤销一次连它们一起退回去，于是这一臂要像"换文档"那一臂一样把门
        #   重新开一次，才按得下去（判的是手势的现场随调用走，不是撤销留了几个模型）。
        cls.arms["undo"] = one_arm(
            cls.port, "undo", 200.0, lambda port: try_it(port, "mmdm.invoke_operator('undo')"),
            reopen=open_door)

        open_door(cls.port)
        cls.arms["document"] = one_arm(
            cls.port, "document", 250.0, lambda port: try_it(port, "mmdm.invoke_operator('new_project')"),
            reopen=open_door)

        open_door(cls.port)
        cls.arms["release"] = one_arm(
            cls.port, "release", 300.0, lambda port: let_go(port, (300.0 + STEPS[0], 300.0)))

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    def arm(self, name):
        arm = self.arms.get(name)
        if arm is None:
            raise AssertionError("the %r arm never ran" % name)
        return arm

    def test_every_ending_leaves_no_drag_for_the_next_call_to_read(self):
        """二：五种收场之后 dragging 是 false，而且下一次移动被点名拒绝。"""
        for name in ("escape", "discard", "undo", "document", "release"):
            arm = self.arm(name)
            self.assertIs(arm["opened"], True,
                          "%s: the press opened no drag (dragging %r): this arm judges nothing"
                          % (name, arm["opened"]))
            self.assertIs(arm["moved"].get("ok"), True,
                          "%s: the dragged frame was refused (%r)" % (name, arm["moved"]))
            self.assertIs(arm["open_after_drag"], True,
                          "%s: the dragged frame did not hold the drag open (dragging %r)"
                          % (name, arm["open_after_drag"]))
            self.assertIs(arm["ended"].get("ok"), True,
                          "%s: the ending itself was refused (%r)" % (name, arm["ended"]))
            self.assertIs(arm["closed"], False,
                          "%s: a drag is still held open after it ended (dragging %r): the scene outlived the"
                          " call that ended it" % (name, arm["closed"]))
            self.assertIs(arm["move_after"].get("ok"), False,
                          "%s: a move after the end was accepted (%r): the session still reads where the last"
                          " drag went" % (name, arm["move_after"]))

    def test_a_candidate_outlives_the_release_and_nothing_else(self):
        """三：松手留着候选姿态（落笔的是回车），其余的收场一根骨都不握。"""
        released = self.arm("release")
        self.assertEqual(released["held_after"], ["\u652f\u70b9"],
                         "the release left no candidate pose in the session (%r): the picture is not standing on"
                         " what the drag held" % (released["held_after"],))
        for name in ("escape", "discard", "undo", "document"):
            arm = self.arm(name)
            self.assertEqual(arm["held_after"], [],
                             "%s: a candidate pose is still held after it ended (%r)"
                             % (name, arm["held_after"]))

    def test_a_fresh_press_still_drags_after_every_ending(self):
        """四：正控 —— 收场之后的手势照常起得来（拦的是现场没走，不是手势坏了）。"""
        for name in ("escape", "discard", "undo", "document", "release"):
            arm = self.arm(name)
            self.assertIs(arm["pressed_again"].get("ok"), True,
                          "%s: the press after the end was refused (%r)" % (name, arm["pressed_again"]))
            self.assertIs(arm["open_again"], True,
                          "%s: the press after the end opened no drag (dragging %r)"
                          % (name, arm["open_again"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
