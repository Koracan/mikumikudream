#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""场景相机进选择：点它那一行就是选中它，骨那一组清空，读数说出来。

判的都是产品自报的读数：select_row 的答案与 state 的 data 块（selected_camera / selected_bone /
selected_bone_name / selected_bones / instances / model_index），一次后台宿主上的脚本跑完整串，每条都是
同一个会话内的前后差。场景相机一份场景一台，它不是任何模型池的成员，于是"选中它"不该动当前模型与模型数。

判据的期望值来自资产与规范：一台场景一份场景相机、它进选择时骨那一组为空（ADR 0044）。
这台宿主没有界面层：这条准则只读算子答案，不读任何控件，所以同一个答案在这个宿主上就是同一个答案。

判不了的：属性面板那五个数（那是控件那一侧，见 test_388）、相机图形画在哪个像素（同一张票的另一半）。
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from control_port_support import run_code  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")

#: 这根模型的第 1 根骨：先选它，再点相机那一行，骨那一组必须空。
A_BONE = 1


def run_operator(port, name, params=None):
    named = "".join(", %s=%r" % (key, str(value)) for key, value in sorted((params or {}).items()))
    answer = run_code(port.port, "import mmdm\n"
                            "try:\n"
                            "    result['answer'] = mmdm.invoke_operator(%r%s)\n"
                            "except Exception as exc:\n"
                            "    code = getattr(exc, 'exit_code', 1)\n"
                            "    lines = list((getattr(exc, 'result', None) or {}).get('log') or [])\n"
                            "    result.update(ok=False, exit_code=code, refused=code == 2, log=lines, text=str(exc),\n"
                            "                  refusal=str(exc), exception=type(exc).__name__)\n" % (name, named))
    seen = answer.get("result") or {}
    if "answer" in seen:
        ran = dict(seen["answer"])
        ran["text"] = "\n".join(ran.get("log") or [])
        ran["exit_code"] = 0
        ran["refused"] = False
        return ran
    seen.setdefault("exit_code", 1)
    seen.setdefault("refused", False)
    if seen.get("log"):
        seen["text"] = "\n".join(seen["log"])
    seen.setdefault("text", answer.get("message") or "")
    return seen


def state_of(port):
    answer = run_operator(port, "state")
    if answer.get("exit_code") != 0:
        raise AssertionError("the state reading was refused: %r" % (answer.get("text"),))
    return answer.get("data") or {}


def selection_cells(cells):
    """会话状态那一份里说"选择是什么"的那四格。"""
    return {"selected_camera": cells.get("selected_camera"),
            "selected_bone": cells.get("selected_bone"),
            "selected_bone_name": cells.get("selected_bone_name"),
            "selected_bones": cells.get("selected_bones")}


def follows(reading, wanted, names=None):
    """一条读数的判词：空 = 它说得对；非空 = 每一句点名期望什么、实际拿到什么。

    期望不在实现里：场景相机选中时骨那一组是空的（一台相机不是一根骨），没选中时不能说它是选中。
    names 是骨下标 -> 名字的那一张表（行模型给的），用它把期望翻成身份数组。
    """
    problems = []
    if not isinstance(reading, dict):
        return ["the reading is not a set of cells: %r" % (reading,)]
    want_camera = bool(wanted.get("camera"))
    if reading.get("selected_camera") != want_camera:
        problems.append("selected_camera is %r and the camera %s the selection"
                        % (reading.get("selected_camera"), "is" if want_camera else "is not"))
    bones = reading.get("selected_bones")
    if not isinstance(bones, list):
        problems.append("selected_bones is not a list: %r" % (bones,))
        bones = []
    if want_camera:
        if bones:
            problems.append("the bone group holds %r while the camera is the selection" % (bones,))
        if reading.get("selected_bone") != -1:
            problems.append("selected_bone is %r while the camera is the selection (a camera is not a bone)"
                            % (reading.get("selected_bone"),))
        if (reading.get("selected_bone_name") or ""):
            problems.append("selected_bone_name is %r while the camera is the selection"
                            % (reading.get("selected_bone_name"),))
    else:
        wanted_bones = [names.get(bone, "bone #%d" % bone) for bone in (wanted.get("bones") or [])]
        if bones != wanted_bones:
            problems.append("the bone group is %r and this reading was supposed to hold %r" % (bones, wanted_bones))
        if (reading.get("selected_bone") if reading.get("selected_bone") is not None else -1) != (
                (wanted.get("bones") or [-1])[-1]):
            problems.append("selected_bone is %r and the main selection is %r"
                            % (reading.get("selected_bone"), (wanted.get("bones") or [-1])[-1]))
    return problems


class TheCameraRowIsTheSelectionTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.port = PortOnAHostWithNoWindow(label="t387-camera-row")
        if cls.port.port is None:
            raise AssertionError("the background host opened no control port at all")
        cls.answers = {}
        cls.cells = {}
        for name, params in (("add_model", {"path": MODEL}), ("open_motion", {"path": MOTION})):
            answer = run_operator(cls.port, name, params)
            if answer.get("exit_code") != 0:
                raise AssertionError("%s was refused: %r" % (name, answer.get("text")))
        cls.cells["opened"] = state_of(cls.port)
        rows = run_operator(cls.port, "row_model").get("data") or {}
        cls.names = {}
        for entry in rows.get("rows") or []:
            identity = str(entry.get("identity") or "")
            if identity.startswith("bone:"):
                cls.names[int(identity[5:])] = entry.get("name")
        cls.answers["bone"] = run_operator(cls.port, "select_row", {"row": "bone:%d" % A_BONE})
        cls.cells["bone"] = state_of(cls.port)
        cls.answers["camera"] = run_operator(cls.port, "select_row", {"row": "camera:0"})
        cls.cells["camera"] = state_of(cls.port)
        cls.answers["camera_again"] = run_operator(cls.port, "select_row", {"row": "camera:0"})
        cls.cells["camera_again"] = state_of(cls.port)
        cls.answers["camera_row_text"] = run_operator(cls.port, "row_model")

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def reading(self, tag):
        return selection_cells(self.cells[tag])

    def test_A_a_fresh_session_has_no_camera_selected(self):
        cells = self.reading("opened")
        print("[t387] opened: %r" % (cells,))
        self.assertEqual(cells.get("selected_camera"), False,
                         "a session with nothing selected already says the camera is the selection: %r" % (cells,))
        self.assertEqual(cells.get("selected_bones"), [],
                         "a fresh session's bone group is not empty: %r" % (cells,))

    def test_B_the_camera_row_selects_the_camera_and_empties_the_bone_group(self):
        answer = self.answers["camera"]
        self.assertEqual(answer.get("exit_code"), 0,
                         "clicking the camera row was refused: %r" % (answer.get("text"),))
        cells = self.reading("camera")
        print("[t387] camera row: %r (the bone group before it was %r)"
              % (cells, self.reading("bone").get("selected_bones")))
        self.assertEqual(follows(cells, {"camera": True}, self.names), [],
                         "after the camera row the reading says %r" % (cells,))
        self.assertIn("scene camera", answer.get("text") or "",
                      "the answer of the camera row does not say what was selected: %r" % (answer.get("text"),))

    def test_C_the_camera_row_left_the_model_and_the_pool_where_they_were(self):
        before = self.cells["bone"]
        after = self.cells["camera"]
        for cell in ("instances", "model_index", "model_identity", "model_order", "has_model", "bones"):
            self.assertEqual(after.get(cell), before.get(cell),
                             "selecting the camera moved the state cell %r: %r -> %r"
                             % (cell, before.get(cell), after.get(cell)))
        print("[t387] instances=%r model_index=%r (before %r / %r)"
              % (after.get("instances"), after.get("model_index"), before.get("instances"),
                 before.get("model_index")))

    def test_D_selecting_a_bone_takes_the_camera_out_of_the_selection(self):
        cells = self.reading("bone")
        print("[t387] bone #%d: %r" % (A_BONE, cells))
        self.assertEqual(cells.get("selected_camera"), False,
                         "a bone row left the camera in the selection: %r" % (cells,))
        self.assertEqual(cells.get("selected_bones"), [self.names.get(A_BONE)],
                         "the bone row did not put that bone in the group: %r" % (cells,))
        self.assertNotEqual(follows(cells, {"camera": True}, self.names), [],
                            "the camera judgement accepted a reading whose camera cell is false")

    def test_E_the_same_judgement_turns_red_on_forged_readings(self):
        good = {"selected_camera": True, "selected_bone": -1, "selected_bone_name": "", "selected_bones": []}
        self.assertEqual(follows(good, {"camera": True}, self.names), [],
                         "the control reading is already red: %r" % (good,))
        still_bones = dict(good, selected_bones=[self.names.get(A_BONE)], selected_bone=A_BONE,
                           selected_bone_name=self.names.get(A_BONE))
        self.assertNotEqual(follows(still_bones, {"camera": True}, self.names), [],
                            "a reading that keeps the old bone group was accepted as 'the camera is selected': %r"
                            % (still_bones,))
        no_camera = dict(good, selected_camera=False)
        self.assertNotEqual(follows(no_camera, {"camera": True}, self.names), [],
                            "a reading whose camera cell is false was accepted: %r" % (no_camera,))
        self.assertNotEqual(follows(dict(good), {"camera": False, "bones": []}, self.names), [],
                            "the camera reading was accepted where a bone was expected")
        self.assertNotEqual(follows({"selected_camera": True}, {"camera": True}, self.names), [],
                            "a reading with no bone cells in it at all was accepted (a missing cell is not an"
                            " empty group)")
        print("[t387] five forged readings each went red on the same judgement")


if __name__ == "__main__":
    unittest.main(verbosity=2)
