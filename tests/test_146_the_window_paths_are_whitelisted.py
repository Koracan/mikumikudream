#!/usr/bin/env python3
#   这一族判的是"窗口自己的事留在窗口、它要做会话的事就得落在算子上"。
#   口径（ADR-0045）：判据不读 src/ 下的文本。这里判的是产品自报的那张算子表（mmdm --api-json，一个不进
#   窗口的进程），不是源码。
#
#   原来拦什么：界面层直调会话的那批调用点（白名单，按键是 文件 x 会话上的名字，逐处数几处），以及
#   退役的五个名字（orbit_view / pan_view / zoom_view / align_view / toggle_view）不许回来，外加
#   "窗口探针那套 op 语法只住在界面层"这一族源码形状判据。
#   现在由谁拦：
#     - "这些路现在落在算子上、而且那件事要一个窗口" -> 本模块（产品自报的算子表：context_requirements
#       里必须有 window，writes_edit_data 必须是 false，手势与面板的名字集合两向对账）；
#     - "每条真走起来的路口都报出它落的那个算子" -> test_59（窗口探针的 [MENU] / [STEP] 行，command= 与
#       landing= 那两格）与 test_150（视口里那几下鼠标与三个面板开关自己那一族）；
#     - 判不了的：界面层里"有没有新添一处直调会话"（那是一处源码调用点，产品的自报里没有这一格）；它
#       的链接期形式（哪个符号被哪个目标链）属票 10 那一族，开符号表要单独立一条带理由的决定。
#     - 判不了的：op 语法（parse_window_op / window_op_grammar）的"家"在不界面层 —— 同上，属票 10。
#   窗口那一台自己的两句话（有界面层但没窗口 / 根本没有那个名字）在 test_135 与 test_137。
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

#   产品自报的算子表只有一份读法：api_json_support 读 mmdm --api-json（不进窗口的进程）
from api_json_support import operator_face  # noqa: E402

WINDOW_CONTEXT = "window"

#: 退役的那几处界面层直调会话，如今由这两个算子做。键是算子，值是它声明的那一个"选哪个手势 / 哪一块
#: 面板"的参数与**契约里的值集合**（手写，不是实现自己报的：所以多一个值 / 少一个值都红）。
WINDOW_PATHS = {
    "move_camera": ("gesture", ("orbit", "pan", "zoom", "align")),
    "toggle_panel": ("panel", ("viewport", "timeline", "panels", "console")),
}

#: 退役的直接调用 -> (接手的算子, 它落在那个算子的哪个值上)。两个方向都要真：每个退役名字说得出它接在
#: 哪儿，每个值也说得出它是哪一处退役路的手势。
RETIRED = {
    "orbit_view": ("move_camera", "orbit"),
    "pan_view": ("move_camera", "pan"),
    "zoom_view": ("move_camera", "zoom"),
    "align_view": ("move_camera", "align"),
    "toggle_view": ("toggle_panel", "viewport"),
}

_TABLE = {}


def table():
    if "face" not in _TABLE:
        _TABLE["face"] = operator_face()
    return _TABLE["face"]


def path_problems(faces, paths=None, retired=None):
    paths = WINDOW_PATHS if paths is None else paths
    retired = RETIRED if retired is None else retired
    problems = []
    if not paths:
        problems.append("the list of window paths is EMPTY: then this criterion spins on nothing")
    for name, (param, values) in sorted(paths.items()):
        entry = faces.get(name)
        if entry is None:
            problems.append("%s: the product's own operator table has no such name: the window path that used"
                            " to call the session directly has nowhere to land any more" % name)
            continue
        contexts = list(entry.get("context_requirements") or ())
        if WINDOW_CONTEXT not in contexts:
            problems.append("%s: it declares the context requirements %r and not 'window': this path is the"
                            " window's own business (it can only run where there is a window)"
                            % (name, contexts))
        if entry.get("writes_edit_data") is not False:
            problems.append("%s: it writes edit data (%r): a way of looking must not - that is what makes"
                            " these paths the window's own" % (name, entry.get("writes_edit_data")))
        cells = {param_row.get("name"): param_row for param_row in entry.get("params") or ()}
        if param not in cells:
            problems.append("%s: it declares no %r parameter (its parameters are %s): there is no cell that"
                            " says which of these paths this is" % (name, param, sorted(cells)))
            continue
        got = list(cells[param].get("values") or ())
        missing = [value for value in values if value not in got]
        extra = [value for value in got if value not in values]
        if missing:
            problems.append("%s / %s: the values %s are gone (the contract names exactly %s): a window path"
                            " that used to be there has nowhere to land" % (name, param, missing, list(values)))
        if extra:
            problems.append("%s / %s: the values %s are extra (the contract names exactly %s): either write"
                            " the path into that contract with a reason, or it does not belong here"
                            % (name, param, extra, list(values)))
    for name, (operator, value) in sorted(retired.items()):
        if operator not in paths:
            problems.append("%s: the operator that took it over (%s) is not on the list of window paths"
                            % (name, operator))
            continue
        if value not in paths[operator][1]:
            problems.append("%s: it is supposed to land on %s / %s, and that value is not one of %s"
                            % (name, operator, value, list(paths[operator][1])))
        if name in faces:
            problems.append("%s: that retired direct session call is an operator name in the product's own"
                            " table now (a name of its own is exactly what it must not get)" % name)
    return problems


class TheWindowPathsAreOperatorsThatNeedAWindowTest(unittest.TestCase):

    def test_the_reading_is_the_products_own_table(self):
        faces = table()
        self.assertGreaterEqual(len(faces), 20,
                                "only %d operator(s) were read out of the product's own table: this criterion"
                                " would spin on nothing" % len(faces))
        for name in WINDOW_PATHS:
            self.assertIn(name, faces, "the product's own table does not name %r: no material here" % name)

    def test_every_window_path_lands_on_an_operator_that_needs_a_window(self):
        problems = path_problems(table())
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_dropped_gesture_is_red_and_names_it(self):
        self.assertEqual(path_problems(table()), [], "the control group is red to begin with")
        faces = dict(table())
        entry = dict(faces["move_camera"])
        entry["params"] = [dict(row) for row in entry["params"]]
        for row in entry["params"]:
            if row["name"] == "gesture":
                row["values"] = [value for value in row["values"] if value != "pan"]
        faces["move_camera"] = entry
        problems = path_problems(faces)
        self.assertTrue(problems, "a gesture that is no longer declared anywhere stayed green")
        self.assertIn("pan", " ".join(problems))
        self.assertIn("move_camera", " ".join(problems))

    def test_a_path_that_writes_edit_data_is_red_and_names_it(self):
        faces = dict(table())
        faces["toggle_panel"] = dict(faces["toggle_panel"], writes_edit_data=True)
        problems = path_problems(faces)
        self.assertTrue(problems, "a window path that writes edit data stayed green")
        self.assertIn("toggle_panel", " ".join(problems))
        self.assertIn("writes edit data", " ".join(problems))

    def test_a_path_that_does_not_say_it_needs_a_window_is_red_and_names_it(self):
        faces = dict(table())
        faces["move_camera"] = dict(faces["move_camera"], context_requirements=["session"])
        problems = path_problems(faces)
        self.assertTrue(problems, "a window path that does not declare the window context stayed green")
        self.assertIn("move_camera", " ".join(problems))
        self.assertIn("window", " ".join(problems))

    def test_a_retired_direct_call_that_got_a_name_of_its_own_is_red_and_names_it(self):
        faces = dict(table())
        faces["orbit_view"] = dict(faces["move_camera"])
        problems = path_problems(faces)
        self.assertTrue(problems, "a retired direct session call turned into an operator name stayed green")
        self.assertIn("orbit_view", " ".join(problems))

    def test_a_retired_name_whose_successor_moved_is_red_and_names_it(self):
        moved = dict(RETIRED)
        moved["align_view"] = ("toggle_panel", "align")
        problems = path_problems(table(), retired=moved)
        self.assertTrue(problems, "a retired path pointing at a value that operator does not have stayed green")
        self.assertIn("align_view", " ".join(problems))
        self.assertIn("toggle_panel", " ".join(problems))

    def test_an_empty_list_is_red(self):
        self.assertTrue(path_problems(table(), paths={}), "an empty list of window paths went green")
        self.assertTrue(path_problems({}, paths=WINDOW_PATHS), "an empty operator table went green")


if __name__ == "__main__":
    unittest.main(verbosity=2)
