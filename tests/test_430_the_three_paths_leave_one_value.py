#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起两扇离屏窗口（各带一台控制端口）来读窗口那一侧的答案，所以它在
#   tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算：六个动作共用一扇，播放那一格单独
#   一扇；控制端口那一条路与命令行那一条路都不需要窗口。
"""一个动作，三条路，同一份值：窗口、控制端口、命令行各把同一个用户动作翻成算子调用。

射程：产品自报的读数（state / handles / playback），以及命令行那一跑的退出码与它写下的那一句。它不读
src/ 下的任何文本、不取时间、也不看这台机器当时有多忙。

每一条的期望值都来自**声明**，不来自另一条路：动作表那一行自己写下的东西（落到哪个算子、参数写的是什么、
路径从哪一种对话框来），算子的参数名，与资产（帧范围、骨数、骨名）。三条路各交一次读数，都必须兑现那一份
声明；于是"三条路给出同一份答案"是它判出来的**结果**，不是它的期望值。

逐条：
一、打开工程：File 菜单那一行（路径由这一跑自己的答案队列给出）与控制端口、命令行打开同一个工程文件。
二、装载模型：窗口那一行（import PMX）与 add_model 读出同一份场景。
三、装载动作：窗口那一行（import VMD）与 open_motion 读出同一份帧范围与动作路径。
四、步进：窗口的 View 菜单那一行与 step_frame(1) 都从第 0 帧走到第 1 帧。
五、选行：窗口的 structure_row 与脚本的 select_row 都选中 bone:1 那一把。
六、视图导航：窗口的中键拖拽（(300,250) -> (400,300)，即 100 x 50 像素）与脚本的
   move_view(orbit, dx=100, dy=50) 是同一次相机手势——相机那几格是会话里唯一的落地，两条入口读它。
七、播放：窗口那一侧的两条路（View 菜单那一行与控制端口）都留下 playing。

判不了什么：不判三条路的话逐字相同（界面层与算子层各写自己那一句）；不判窗口里真的看得见；不判播放的
拍子（无窗口的宿主上没有拍，见 test_420）；不判相机那几格的具体数（手势那一步的数是相机自己的事，两条
入口只判"同一份"）。也不判"指针落在同一处"：两个宿主的视口与控制口画布不是同一对像素，那个像素对不是
同一件事；这一半由导航那一臂（一处落地、两条入口）与 test_160 / test_220 看着。它也不判"某个算子不存在"：
一层还没有门是这一版的样子，不是行为。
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

import tmp_root                                              # noqa: E402

from control_port_support import Port, run_code               # noqa: E402
from door_support import door_script                          # noqa: E402

TMP = tmp_root.tmp_dir("t430-one-action-three-paths")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
EXE = os.path.join(ROOT, "build", "mmdm.exe")
PROJECT = os.path.join(TMP, "one-action.mmdm")

TAG = "[R430]"
#: 那一把骨的名字（资产里的字面量，用转义写，源码保持 ASCII）。
BONE_ONE = "\u652f\u70b9"

READ = '''
def the_reading():
    return {"state": mmdm.invoke_operator('state')['data'],
            "camera": mmdm.invoke_operator('handles')['data']}
'''

DOOR = door_script(MODEL, MOTION).rstrip("\n")
RESET_ONLY = "mmdm.invoke_operator('new_project')['data']\n"
RESET_WITH_A_MODEL = RESET_ONLY + "mmdm.invoke_operator('add_model', path=%r)\n" % MODEL


def a_script(reset, action):
    return "import json\nimport mmdm\n" + READ + "\n" + reset + "\n" + action + "\nresult = the_reading()\n"


#: 每个动作：开场、脚本那一侧的写法、窗口那一侧的写法、**声明给出的**期望值、只判"同一处"的那几格。
#: 期望值来自动作表那一行与算子的参数名；"同一处"那几格来自会话里唯一的落地（相机），没有第二个来源。
ARMS = (
    ("open project", RESET_ONLY,
     "mmdm.invoke_operator('open_project', path=%r)\n" % PROJECT,
     "mmdm.invoke_operator('trigger_action', action='mmdm_action_open_project')\n",
     (("from_project", True), ("has_model", True), ("instances", 1), ("project_path", PROJECT),
      ("model_path", MODEL), ("bones", 4), ("start_frame", 0), ("end_frame", 40), ("frame", 0),
      ("cursor", 0)),
     ()),
    ("load model", RESET_ONLY,
     "mmdm.invoke_operator('add_model', path=%r)\n" % MODEL,
     "mmdm.invoke_operator('trigger_action', action='mmdm_action_import_pmx')\n",
     (("instances", 1), ("has_model", True), ("has_motion", False), ("model_path", MODEL), ("bones", 4),
      ("frame", 0)),
     ()),
    ("load motion", RESET_WITH_A_MODEL,
     "mmdm.invoke_operator('open_motion', path=%r)\n" % MOTION,
     "mmdm.invoke_operator('trigger_action', action='mmdm_action_import_vmd')\n",
     (("instances", 1), ("has_motion", True), ("motion_path", MOTION), ("start_frame", 0), ("end_frame", 40),
      ("frame", 0)),
     ()),
    ("step", DOOR + "\n",
     "mmdm.invoke_operator('step_frame', frames=1)\n",
     "mmdm.invoke_operator('trigger_action', action='mmdm_action_step_forward_one')\n",
     (("frame", 1), ("cursor", 1), ("start_frame", 0), ("end_frame", 40)),
     ()),
    ("select a row", DOOR + "\n",
     "mmdm.invoke_operator('select_row', row='bone:1')\n",
     "mmdm.invoke_operator('structure_row', row='bone:1')\n",
     (("selected_bone", 1), ("selected_bones", [BONE_ONE]), ("selected_camera", False)),
     ()),
    ("navigate the view", DOOR + "\n",
     "mmdm.invoke_operator('move_view', gesture='orbit', dx=100, dy=50)\n",
     "mmdm.invoke_operator('view_mouse', phase='press', button='middle', x=300, y=250)\n"
     "mmdm.invoke_operator('view_mouse', phase='move', x=400, y=300)\n"
     "mmdm.invoke_operator('view_mouse', phase='release', button='middle')\n",
     (("editor_camera", True),),
     ("yaw", "pitch", "distance", "pivot")),
)

ENTRIES = ("control port", "window", "command line")
#: 播放那一格只有两条入口：命令行那一层没有这个门，那是一件还没有发生的事，不是行为。
PLAYBACK_ENTRIES = ("control port", "window")


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def with_a_window(port, code):
    """一次脚本跑在那一扇窗口的会话上：它的 result 就是这一次读到的三份值。"""
    answer = run_code(port, code)
    if answer.get("status") != "ok":
        raise AssertionError("the window's script did not run (%r): %s"
                             % (answer.get("status"), fold(answer.get("message"))))
    block = answer.get("result")
    if not isinstance(block, dict):
        raise AssertionError("the window's script answered no reading: %r" % (block,))
    return block


def on_the_command_line(code, name):
    """同一条脚本交给命令行那一侧：它自己那份临时会话，答案从它自己印的那一行读。"""
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "%s.py" % (name,))
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(code + "print(%r + json.dumps({'reading': result}, ensure_ascii=False, sort_keys=True))\n" % TAG)
    environment = dict(os.environ)
    for name_of_a_knob in ("MMDM_DATA_DIR", "MMDM_DATA_MODE", "QT_QPA_PLATFORM", "MMDM_FILE_DIALOG_ANSWERS"):
        environment.pop(name_of_a_knob, None)
    proc = subprocess.run([EXE, "python", path], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=environment)
    for line in (proc.stdout or "").splitlines():
        if line.startswith(TAG):
            return json.loads(line[len(TAG):])["reading"]
    said = [line for line in ((proc.stdout or "") + (proc.stderr or "")).splitlines()
            if line.strip() and not line.startswith("[INFO]") and not line.startswith("[WARN]")]
    return {"refused": True, "rc": proc.returncode, "said": fold("\n".join(said))}


def cell_of(reading, cell):
    state = (reading or {}).get("state") or {}
    camera = (reading or {}).get("camera") or {}
    if cell in state:
        return state.get(cell)
    if cell in camera:
        return camera.get(cell)
    return None


def the_problems(found, expected, the_same_place):
    """三条路各一次读数：每一份都要兑现那一份声明；标了"同一处"的那几格还要三条路一致。"""
    lookup = found or {}
    label = lookup.get("label", "an action")
    problems = []
    for entry in ENTRIES:
        if not lookup.get(entry):
            problems.append("%s: the %s arm was never read" % (label, entry))
    if problems:
        return problems
    for entry in ENTRIES:
        reading = lookup[entry]
        for cell, wanted in expected:
            got = cell_of(reading, cell)
            if got != wanted:
                problems.append("%s: the %s arm does not fulfil what that row declares: '%s' should be %r and is %r"
                                % (label, entry, cell, wanted, got))
    for cell in the_same_place:
        values = dict((entry, cell_of(lookup[entry], cell)) for entry in ENTRIES)
        if not (values[ENTRIES[0]] == values[ENTRIES[1]] == values[ENTRIES[2]]):
            problems.append("%s: '%s' is not one value at the one place it lands: %s"
                            % (label, cell, ", ".join("%s %r" % (entry, value) for entry, value in values.items())))
    return problems


def the_playback_problems(seen):
    """View 菜单那一行落到 play_pause：那一行说它开播，两条入口就都得留下开播。"""
    problems = []
    for entry in PLAYBACK_ENTRIES:
        reading = (seen or {}).get(entry) or {}
        if not reading:
            problems.append("the playback switch: the %s arm was never read" % (entry,))
            continue
        if reading.get("playing") is not True:
            problems.append("the playback switch: the %s arm left it %r, and that row lands on play_pause, which"
                            " switches it on" % (entry, reading.get("playing")))
    return problems


WORLD = {}


def the_world():
    """三份读数一次取齐：一扇离屏窗口（窗口那一侧的门与控制端口那一条都在这上面），加命令行的几次跑。"""
    if "world" in WORLD:
        return WORLD["world"]
    os.makedirs(TMP, exist_ok=True)
    #  三条路都要打开的那份工程文件由命令行写出来（它自己那一份临时会话，不需要窗口）。
    if os.path.isfile(PROJECT):
        os.remove(PROJECT)
    written = on_the_command_line(
        "import mmdm\n" + DOOR + "\nmmdm.invoke_operator('save_project', path=%r)\n" % PROJECT + READ, "write-project")
    if not os.path.isfile(PROJECT):
        raise AssertionError("the command line wrote no project file at %s (%s): this criterion's premise is that"
                             " there is one project three paths can open" % (PROJECT, fold(json.dumps(written))))
    seen = {}
    window = Port(label="t430-one-action",
                  env={"QT_QPA_PLATFORM": "offscreen",
                       "MMDM_FILE_DIALOG_ANSWERS": PROJECT + ";" + MODEL + ";" + MOTION})
    if window.port is None:
        raise AssertionError("the window opened no control port at all: %s" % fold("\n".join(window.lines[-20:])))
    try:
        for index, (label, reset, by_the_script, by_the_window, _expected, _same) in enumerate(ARMS):
            found = seen.setdefault(label, {"label": label})
            found["control port"] = with_a_window(window.port, a_script(reset, by_the_script))
            found["window"] = with_a_window(window.port, a_script(reset, by_the_window))
            found["command line"] = on_the_command_line(a_script(reset, by_the_script), "the-same-action-%d" % index)
    finally:
        window.close()
    WORLD["world"] = seen
    return seen


def the_playback_arm():
    """播放这一格按开关判：控制端口与菜单行各开一次、各读一次 playback 那条读数。"""
    if "playback" in WORLD:
        return WORLD["playback"]
    read_the_switch = ("import mmdm\ncells = mmdm.invoke_operator('playback')['data']\n"
                       "result = {'playing': bool(cells.get('playing'))}\n")
    seen = {}
    window = Port(label="t430-playback", env={"QT_QPA_PLATFORM": "offscreen"})
    if window.port is None:
        raise AssertionError("the window opened no control port at all: %s" % fold("\n".join(window.lines[-20:])))
    try:
        for entry, action in (("control port", "mmdm.invoke_operator('play_pause')\n"),
                             ("window", "mmdm.invoke_operator('trigger_action', action='mmdm_action_play_pause')\n")):
            with_a_window(window.port, a_script(DOOR + "\n", action))
            seen[entry] = with_a_window(window.port, read_the_switch)
    finally:
        window.close()
    WORLD["playback"] = seen
    return seen


class TheThreePathsAgreeTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.seen = the_world()

    def test_01_every_action_fulfils_its_own_row_on_all_three_paths(self):
        problems = []
        for label, _reset, _script, _window, expected, same in ARMS:
            problems.extend(the_problems(self.seen.get(label), expected, same))
        self.assertEqual(problems, [], "\n".join(problems))
        for label, _reset, _script, _window, expected, same in ARMS:
            found = self.seen[label]
            print("%s %s: %s" % (TAG, label,
                                 ", ".join("%s %r" % (cell, cell_of(found["control port"], cell))
                                           for cell, _wanted in expected) +
                                 ("" if not same else " / the same place: " + ", ".join(
                                     "%s %r" % (cell, cell_of(found["control port"], cell)) for cell in same))))

    def test_02_the_view_menu_row_switches_the_playback_on(self):
        seen = the_playback_arm()
        problems = the_playback_problems(seen)
        self.assertEqual(problems, [], "\n".join(problems))
        print("%s the playback switch: the window's row %r, the control port %r"
              % (TAG, (seen.get("window") or {}).get("playing"), (seen.get("control port") or {}).get("playing")))


class TheReadingCanGoRedTest(unittest.TestCase):
    """判据自己那一半：从判据这一侧把一份读数改坏，同一个判定必须红并点名那一格。"""

    @classmethod
    def setUpClass(cls):
        cls.seen = the_world()
        cls.playback = the_playback_arm()

    def arm(self, label):
        for _label, _reset, _script, _window, expected, same in ARMS:
            if _label == label:
                return expected, same
        raise AssertionError("no arm named %r" % (label,))

    def test_01_the_three_doses_of_the_same_judgement_go_red(self):
        expected, same = self.arm("step")
        control = the_problems(self.seen.get("step"), expected, same)
        self.assertEqual(control, [], "the arm this counter-proof doctors is red to begin with: %s"
                         % "\n".join(control))
        doctored = json.loads(json.dumps(self.seen))
        doctored["step"]["command line"]["state"]["cursor"] = 99
        problems = the_problems(doctored["step"], expected, same)
        self.assertTrue(problems, "a cursor that misses what the row declares went green")
        named = "\n".join(problems)
        self.assertIn("cursor", named, "the red has to name the cell it judged: %s" % named[:900])
        self.assertIn("command line", named)
        print("%s counter-proof arm (one path's cursor misses the declaration): red as it must be -- %s"
              % (TAG, named[:900]))

        expected, same = self.arm("navigate the view")
        doctored = json.loads(json.dumps(self.seen))
        doctored["navigate the view"]["command line"]["camera"]["yaw"] = 3.5
        problems = the_problems(doctored["navigate the view"], expected, same)
        self.assertTrue(problems, "two entries that leave two cameras went green")
        named = "\n".join(problems)
        self.assertIn("yaw", named, "the red has to name the cell it judged: %s" % named[:900])
        self.assertIn("one place", named)
        print("%s counter-proof arm (two entries, two cameras): red as it must be -- %s" % (TAG, named[:900]))

        expected, same = self.arm("select a row")
        doctored = json.loads(json.dumps(self.seen))
        doctored["select a row"].pop("window", None)
        problems = the_problems(doctored["select a row"], expected, same)
        self.assertTrue(problems, "an arm with no window reading went green")
        self.assertIn("never read", "\n".join(problems))
        print("%s counter-proof arm (an arm nobody read): red as it must be -- %s"
              % (TAG, "\n".join(problems)[:900]))

    def test_02_a_menu_row_that_leaves_the_other_switch_goes_red(self):
        control = the_playback_problems(self.playback)
        self.assertEqual(control, [], "the arm this counter-proof doctors is red to begin with: %s"
                         % "\n".join(control))
        doctored = {"window": {"playing": False}, "control port": self.playback.get("control port")}
        problems = the_playback_problems(doctored)
        self.assertTrue(problems, "a menu row that left the other switch went green")
        self.assertIn("play_pause", "\n".join(problems))
        print("%s counter-proof arm (a menu row that leaves the other switch): red as it must be -- %s"
              % (TAG, "\n".join(problems)[:900]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
