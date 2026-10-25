#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起两次窗口进程（一次走"装载 → 两个显示开关 → 改一次 → 存盘 → 切预览 → 握着拖动"，
#   一次走"改一次 → 存到缺目录被拒 → 打开不存在的模型被拒"），所以它在 tests/window_ledger.py 的
#   WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""状态行只说产品声明过的格，未存盘在标题栏一颗星。

判的是产品自己报出来的读数与盘上的字节：探针每一步的 [STATUS]（状态栏那一刻的原文）、[TITLE]（标题栏那一刻的
原文）、[STEP] 里那一份会话状态（state= 那半句，与 test_130 读 dirty 是同一个口），机读会话状态（脚本最后一步
读 state 算子的 data）与存盘写出的那个工程文件。

一、状态行只报产品自己声明过的格：每一条成功的 [STATUS] 行以 session: 起头，格名都在产品自报的那份会话状态
   声明表里（多报一格、少报一格都不在这里判 —— 这一行有几格不是这一条的事实）；其中 undo_depth / undo_cursor /
   physics / preview / candidate_poses 这几格跟着会话走 —— 翻物理开关时 physics 翻、切到实时预览时 preview
   变成 real-time、改一次之后 undo_depth 与 undo_cursor 都从 0 变成 1、按着光标拖一帧之后 candidate_poses
   从 0 变成 1。
二、失败时状态行原样说出那一句判词：存到缺目录的路径被拒、打开不存在的模型被拒，那两行都以 failed: 起头，
   后面那一整句与该步答案里的判词逐字相同，并点名那个路径。
三、标题栏的星只认"工程未存盘"：装载之后没有星；翻两个显示开关、切预览都不产生星；改一次之后标题是
   "装载时那个标题 + 空格 + 星"；存到缺目录被拒之后星还在；真的写出那个文件之后星消失。
四、拖一根骨、光标还按着、什么都没有落笔：候选姿态握着那根骨（机读状态 gesture_bones 那一格身份数组里就是
   会话说它选中的那根骨，candidate_poses 那一格说 1），标题没有星，撤销栈与存盘点都一动不动 —— 候选姿态
   不是一次编辑。
五、状态行里没有格以外的片段：这一行按空白切开，每一段都是 name=value；分号后面除了帮助那一句之外也一样。
   一句散文（整句或半句）因此混不进来。
六、星不进翻译目录：i18n/catalog.tsv 里 window.title 那两行都不带星号。

判不了的：标题被重设了几次（"只在值变化时重设"这一次没有读数，产品换一种同样正确的写法也看不出来）；
那颗星是不是真的画在屏幕上（离屏那条路没有屏幕；判据读的是窗口自己的标题那一格）。

反证：一、二、三、四、五各有产品级的另一臂 —— 盘上那个文件真的写出来 / 那个目录真的不存在 / 那一次编辑真的
落进了撤销栈 / 坏读数里那一格与那一个片段。第六条的坏法是往目录里加一颗星，那是改产品数据（不是改答案里的
值），所以它只留正控。
"""
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _extra in (HERE, os.path.join(ROOT, "tools")):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

from test_70_atomic_bake_products import one_call, run_raw, script_path, script_source, steps  # noqa: E402
from test_82_i18n_catalog import read_catalog, text_of as catalog_text  # noqa: E402
from test_123_session_state_shape import read_declared_cells  # noqa: E402

import tmp_root  # noqa: E402

FIXTURE_MODEL = "assets/fixtures/single-joint-pendulum.pmx"
FIXTURE_MOTION = "assets/fixtures/single-joint-pendulum.vmd"
DRAGGED_BONE = 1

TMP = tmp_root.tmp_dir("t210-status-line")

STATUS_LINE = re.compile(
    r"^\[STATUS\] window op (?P<index>\d+) path=(?P<path>\S*) from_queue=(?P<from_queue>[01]) "
    r"statusbar=(?P<statusbar>.*)$")
TITLE_LINE = re.compile(r"^\[TITLE\] window op (?P<index>\d+) title='(?P<title>.*)'$")
STATE_JSON = re.compile(r"^\[STATE-JSON\] (?P<json>\{.*\})$")

STAR = " *"

#   这一次跑里每一步在哪一格上（两份脚本的顺序；判据按位置读那一步自己的三行读数）。
GREEN_STEPS = {
    "open_model": 0,
    "open_motion": 1,
    "display_switch": 2,
    "physics_switch": 3,
    "edit": 5,
    "save": 6,
    "preview_switch": 7,
    "drag_grab": 9,
    "drag_frame": 10,
    "state_answer": 11,
}
REFUSED_STEPS = {"edit": 3, "refused_save": 4, "missing_model": 5}


def work(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def the_green_script(good_path):
    return (
        one_call("open_model", path=FIXTURE_MODEL),
        one_call("open_motion", path=FIXTURE_MOTION),
        one_call("trigger_action", action="mmdm_action_view_grid"),
        one_call("trigger_action", action="mmdm_action_view_physics"),
        one_call("select_bone", index=DRAGGED_BONE),
        one_call("edit_pose", component="pz", value=2),
        one_call("save_project", path=good_path),
        one_call("trigger_action", action="mmdm_action_view_preview_real_time"),
        one_call("select_bone", index=DRAGGED_BONE),
        one_call("viewport_key", key="g"),
        one_call("gizmo_mouse", phase="move", x=140.0, y=380.0),
    )


def the_refused_script(bad_path, missing_path):
    return (
        one_call("open_model", path=FIXTURE_MODEL),
        one_call("open_motion", path=FIXTURE_MOTION),
        one_call("select_bone", index=DRAGGED_BONE),
        one_call("edit_pose", component="pz", value=2),
        one_call("save_project", path=bad_path),
        one_call("open_model", path=missing_path),
    )


STATE_READER = ("\nimport json\n"
                "print('[STATE-JSON] ' + json.dumps(mmdm.invoke_operator('state')['data'], sort_keys=True))\n")


def run_a_script(calls, extra=""):
    return run_raw("python", "--profile", "none", "--script", script_path(script_source(calls) + extra))


_RUNS = {}


def the_runs():
    """这一趟的两份读数只起一次窗口：两个类读的是同一对跑（谁先跑都一样）。"""
    if not _RUNS:
        _RUNS["good"] = work("saved.project.json")
        _RUNS["green"] = run_a_script(the_green_script(_RUNS["good"]), STATE_READER)
        _RUNS["bad"] = os.path.join(TMP, "no-such-directory", "saved.project.json")
        _RUNS["missing"] = os.path.join(TMP, "no-such-model.pmx")
        _RUNS["refused"] = run_a_script(the_refused_script(_RUNS["bad"], _RUNS["missing"]))
    return _RUNS


def statuses(proc):
    out = {}
    for line in (proc.stdout or "").splitlines():
        match = STATUS_LINE.match(line.strip())
        if match:
            out[int(match.group("index"))] = {"statusbar": match.group("statusbar"), "raw": line.strip()}
    return out


def titles(proc):
    out = {}
    for line in (proc.stdout or "").splitlines():
        match = TITLE_LINE.match(line.strip())
        if match:
            out[int(match.group("index"))] = match.group("title")
    return out


def machine_state(proc):
    for line in (proc.stdout or "").splitlines():
        match = STATE_JSON.match(line.strip())
        if match:
            return json.loads(match.group("json"))
    raise AssertionError("this run printed no machine-readable session state:\n%s" % fold(proc))


def fold(proc, limit=3000):
    return " / ".join(line.strip() for line in ((proc.stdout or "") + (proc.stderr or "")).split("\n")
                      if line.strip())[:limit]


def session_part(statusbar):
    """状态行里"会话现在是什么样"那一句（session: 之后、第一条分号之前）；不是 session: 开头时返回 None。"""
    head = statusbar.split("; ")[0]
    if not head.startswith("session:"):
        return None
    return head[len("session:"):]


def fragments_of(text):
    """一句话按空白切成片段；单引号里的空白不切（值是会话自己写的一句带空格的文本时）。"""
    out, current, quoted = [], [], False
    for character in text:
        if character == "'":
            quoted = not quoted
        if character == " " and not quoted:
            if current:
                out.append("".join(current))
                current = []
            continue
        current.append(character)
    if current:
        out.append("".join(current))
    return out


def cells_from_a_line(statusbar):
    part = session_part(statusbar)
    if part is None:
        return {}
    cells = {}
    for fragment in fragments_of(part):
        name, equals, value = fragment.partition("=")
        if equals and name:
            cells[name] = value.strip("'")
    return cells


def declared_cell_problems(statuses, declared):
    """状态行上的每一个格名都得在产品自己那份会话状态声明表里。"""
    problems = []
    for index in sorted(statuses):
        bar = statuses[index]["statusbar"]
        if not bar.startswith("session:"):
            problems.append("op #%d does not carry a session line at all: %r" % (index, bar[:300]))
            continue
        for name in sorted(cells_from_a_line(bar)):
            if name not in declared:
                problems.append("op #%d says the cell %r, and the product's session-state declaration has no"
                                " such cell (declared: %s): %r"
                                % (index, name, ", ".join(sorted(declared)), bar[:300]))
    return problems


def bare_fragment_problems(statuses):
    """状态行里不属于任何一格的片段：这一行按空白切开，每一段都是 name=value；分号后面除了帮助那一句
    （Help -> ...）之外也一样。一句散文因此混不进来。"""
    problems = []
    for index in sorted(statuses):
        bar = statuses[index]["statusbar"]
        if not bar.startswith("session:"):
            problems.append("op #%d does not carry a session line at all: %r" % (index, bar[:300]))
            continue
        for segment in bar.split(";"):
            segment = segment.strip()
            if not segment or segment.startswith("Help -> "):
                continue
            if segment.startswith("session:"):
                segment = segment[len("session:"):]
            for fragment in fragments_of(segment):
                if "=" not in fragment:
                    problems.append("op #%d carries %r in its status line, and that fragment is no name=value"
                                    " cell: %r" % (index, fragment, bar[:300]))
    return problems


class TheStatusLineNamesItsCellsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        runs = the_runs()
        cls.good = runs["good"]
        cls.green = runs["green"]
        cls.green_steps = steps(cls.green)
        cls.green_status = statuses(cls.green)
        cls.green_titles = titles(cls.green)
        cls.refused = runs["refused"]
        cls.refused_steps = steps(cls.refused)
        cls.refused_status = statuses(cls.refused)
        cls.declared = set(name for name, _when, _line in read_declared_cells())

    def step(self, reading, index):
        for step in reading:
            if int(step["index"]) == index:
                return step
        raise AssertionError("this run printed no [STEP] line for op #%d:\n%s"
                             % (index, fold(self.green if reading is self.green_steps else self.refused)))

    def test_the_green_run_is_green(self):
        self.assertEqual(self.green.returncode, 0, fold(self.green))
        self.assertNotIn("[FAIL]", self.green.stdout + self.green.stderr, fold(self.green))
        self.assertTrue(os.path.isfile(self.good),
                        "the run's own save never wrote the project file down:\n%s" % fold(self.green))

    def test_a_successful_line_names_only_declared_cells(self):
        problems = declared_cell_problems(self.green_status, self.declared)
        cells = sum(len(cells_from_a_line(line["statusbar"])) for line in self.green_status.values())
        print("[T210-status] %d line(s), %d cell(s) on them; the product's session-state declaration names"
              " %d cell(s)" % (len(self.green_status), cells, len(self.declared)))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_named_cells_follow_the_session(self):
        problems = []
        before_switch = cells_from_a_line(self.green_status[GREEN_STEPS["display_switch"]]["statusbar"])
        after_switch = cells_from_a_line(self.green_status[GREEN_STEPS["physics_switch"]]["statusbar"])
        if before_switch.get("physics") == after_switch.get("physics"):
            problems.append("the physics cell did not move over View -> physics preview (%r -> %r)"
                            % (before_switch.get("physics"), after_switch.get("physics")))
        before_edit = cells_from_a_line(self.green_status[GREEN_STEPS["physics_switch"]]["statusbar"])
        after_edit = cells_from_a_line(self.green_status[GREEN_STEPS["edit"]]["statusbar"])
        for cell in ("undo_depth", "undo_cursor"):
            if (before_edit.get(cell), after_edit.get(cell)) != ("0", "1"):
                problems.append("the %s cell went %r -> %r over one edit (one key is one undo entry)"
                                % (cell, before_edit.get(cell), after_edit.get(cell)))
        after_preview = cells_from_a_line(self.green_status[GREEN_STEPS["preview_switch"]]["statusbar"])
        if after_preview.get("preview") != "real-time":
            problems.append("after View -> real-time preview the preview cell reads %r"
                            % (after_preview.get("preview"),))
        if after_preview.get("preview") == before_edit.get("preview"):
            problems.append("the preview cell did not move over the preview switch (%r)"
                            % (after_preview.get("preview"),))
        before_drag = cells_from_a_line(self.green_status[GREEN_STEPS["drag_grab"]]["statusbar"])
        after_drag = cells_from_a_line(self.green_status[GREEN_STEPS["drag_frame"]]["statusbar"])
        if (before_drag.get("candidate_poses"), after_drag.get("candidate_poses")) != ("0", "1"):
            problems.append("the candidate_poses cell went %r -> %r over one drag frame while no key was"
                            " written" % (before_drag.get("candidate_poses"), after_drag.get("candidate_poses")))
        print("[T210-cells] physics %r -> %r; undo %r/%r -> %r/%r; preview %r -> %r; candidate_poses %r -> %r"
              % (before_switch.get("physics"), after_switch.get("physics"),
                 before_edit.get("undo_depth"), before_edit.get("undo_cursor"),
                 after_edit.get("undo_depth"), after_edit.get("undo_cursor"),
                 before_edit.get("preview"), after_preview.get("preview"),
                 before_drag.get("candidate_poses"), after_drag.get("candidate_poses")))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_status_line_carries_no_bare_fragment(self):
        problems = bare_fragment_problems(self.green_status)
        print("[T210-fragments] %d line(s) read" % len(self.green_status))
        self.assertEqual(problems, [], "\n".join(problems))
        broken = {0: {"statusbar": "session:undo_depth=0; this drag moved 1 bone"}}
        self.assertTrue(bare_fragment_problems(broken),
                        "a status line that carries the drag sentence was accepted as cells only")
        clean = {0: {"statusbar": "session:undo_depth=0 undo_cursor=0 physics=off preview=export"
                                  " candidate_poses=0 dirty=0"}}
        self.assertEqual(bare_fragment_problems(clean), [],
                         "a status line that carries cells only was judged as carrying a bare fragment")

    def test_a_refused_command_is_in_the_status_line_verbatim(self):
        refused = [(int(step["index"]), step["status"]) for step in self.refused_steps if step["ok"] != "1"]
        self.assertEqual(refused,
                         [(REFUSED_STEPS["refused_save"], "refused"),
                          (REFUSED_STEPS["missing_model"], "refused")],
                         "the two refusals this run was built for are not the two it met:\n%s"
                         % fold(self.refused))
        problems = []
        for label, index in (("the save into a directory that is not there", REFUSED_STEPS["refused_save"]),
                             ("the open of a model that is not there", REFUSED_STEPS["missing_model"])):
            step = self.step(self.refused_steps, index)
            line = self.refused_status.get(index)
            if line is None:
                problems.append("%s left no status-bar line behind" % label)
                continue
            if not line["statusbar"].startswith("failed:"):
                problems.append("%s is in the status bar as %r, not as that one verdict"
                                % (label, line["statusbar"][:120]))
                continue
            if line["statusbar"] != "failed: " + step["message"]:
                problems.append("%s: the status bar does not repeat that verdict verbatim:\n  bar: %r\n  answer: %r"
                                % (label, line["statusbar"][:400], step["message"][:400]))
        missing = os.path.join(TMP, "no-such-model.pmx")
        bar = self.refused_status.get(REFUSED_STEPS["missing_model"], {}).get("statusbar", "")
        for wanted in (missing, "file not found"):
            if wanted not in bar:
                problems.append("the refusal of a model that is not there does not name %r: %r"
                                % (wanted, bar[:300]))
        self.assertEqual(problems, [], "\n".join(problems))


class TheStarFollowsTheSavePointTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        runs = the_runs()
        cls.good = runs["good"]
        cls.green = runs["green"]
        cls.green_steps = steps(cls.green)
        cls.green_titles = titles(cls.green)
        cls.refused = runs["refused"]
        cls.refused_steps = steps(cls.refused)
        cls.refused_titles = titles(cls.refused)

    def set_up(self, run, step_list, title_map):
        self.assertEqual(run.returncode in (0, 1), True, fold(run))
        self.assertTrue(title_map, "this run printed no [TITLE] reading at all:\n%s" % fold(run))
        for index in sorted(title_map):
            self.assertIn(int(index), [int(step["index"]) for step in step_list],
                          "the [TITLE] line of op #%d has no step behind it:\n%s" % (index, fold(run)))

    def step(self, step_list, index):
        for step in step_list:
            if int(step["index"]) == index:
                return step
        raise AssertionError("no [STEP] line for op #%d" % index)

    def field(self, step_list, index, name):
        return self.step(step_list, index)["state_fields"].get(name)

    def test_the_edit_wears_the_star_and_the_save_takes_it_away(self):
        self.set_up(self.green, self.green_steps, self.green_titles)
        problems = []
        clean = self.green_titles.get(GREEN_STEPS["open_model"])
        for label, index in (("after the model", GREEN_STEPS["open_model"]),
                             ("after the motion", GREEN_STEPS["open_motion"])):
            if self.green_titles.get(index) != clean:
                problems.append("%s the title is %r; a freshly loaded session is not unsaved (expected %r)"
                                % (label, self.green_titles.get(index), clean))
        for label, index in (("after View -> grid", GREEN_STEPS["display_switch"]),
                             ("after View -> physics preview", GREEN_STEPS["physics_switch"])):
            if self.green_titles.get(index) != clean:
                problems.append("%s the title is %r; a display switch is not an edit (expected %r)"
                                % (label, self.green_titles.get(index), clean))
        if self.green_titles.get(GREEN_STEPS["edit"]) != clean + STAR:
            problems.append("after one edit the title is %r, not %r"
                            % (self.green_titles.get(GREEN_STEPS["edit"]), clean + STAR))
        if self.green_titles.get(GREEN_STEPS["save"]) != clean:
            problems.append("after the save wrote the project file the title is %r, not %r"
                            % (self.green_titles.get(GREEN_STEPS["save"]), clean))
        if self.field(self.green_steps, GREEN_STEPS["edit"], "dirty") != "1":
            problems.append("the session does not say it is unsaved after that edit")
        if self.field(self.green_steps, GREEN_STEPS["save"], "dirty") != "0":
            problems.append("the session still says it is unsaved after the save")
        titled = [self.green_titles.get(index) == clean + STAR for index in sorted(self.green_titles)]
        print("[T210-star] titles: %s" % [self.green_titles[index] for index in sorted(self.green_titles)])
        if not any(titled):
            problems.append("not one reading of this run carries the star => the arms above spin on nothing")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_save_that_is_refused_leaves_the_star_alone(self):
        self.set_up(self.refused, self.refused_steps, self.refused_titles)
        problems = []
        clean = self.refused_titles.get(REFUSED_STEPS["edit"] - 1)
        if self.field(self.refused_steps, REFUSED_STEPS["edit"], "dirty") != "1":
            problems.append("this arm never got to an unsaved session, so the refusals below prove nothing")
        after_edit = self.refused_titles.get(REFUSED_STEPS["edit"])
        if after_edit != clean + STAR:
            problems.append("after the edit the title is %r, not %r" % (after_edit, clean + STAR))
        if os.path.isdir(os.path.dirname(os.path.join(TMP, "no-such-directory", "saved.project.json"))):
            problems.append("this arm's save target directory exists after all: the refusal below is not a refusal")
        for label, index in (("after the refused save", REFUSED_STEPS["refused_save"]),
                             ("after the refused open", REFUSED_STEPS["missing_model"])):
            if self.refused_titles.get(index) != clean + STAR:
                problems.append("%s the title is %r, not %r: a refused command must not take the star away"
                                % (label, self.refused_titles.get(index), clean + STAR))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_held_candidate_is_not_an_edit(self):
        self.set_up(self.green, self.green_steps, self.green_titles)
        problems = []
        clean = self.green_titles.get(GREEN_STEPS["open_model"])
        after_state = machine_state(self.green)
        held = after_state.get("gesture_bones")
        dragged = after_state.get("selected_bone_name")
        if not isinstance(held, list) or list(held) != [dragged]:
            problems.append("nothing is held after the drag frames (gesture_bones reads %r, expected the dragged"
                            " bone %r alone): the arms below would spin on an empty gesture" % (held, dragged))
        if after_state.get("candidate_poses") != len(held):
            problems.append("the candidate_poses cell reads %r while gesture_bones holds %r"
                            % (after_state.get("candidate_poses"), held))
        undo_before = self.field(self.green_steps, GREEN_STEPS["drag_grab"] - 1, "undo_depth")
        for label, index in (("the grab", GREEN_STEPS["drag_grab"]),
                             ("the drag frame", GREEN_STEPS["drag_frame"]),
                             ("the read after it", GREEN_STEPS["state_answer"])):
            if self.green_titles.get(index) != clean:
                problems.append("%s: the title is %r; a candidate pose is not an edit (expected %r)"
                                % (label, self.green_titles.get(index), clean))
        for label, index in (("the grab", GREEN_STEPS["drag_grab"]), ("the drag frame", GREEN_STEPS["drag_frame"])):
            if self.field(self.green_steps, index, "dirty") != "0":
                problems.append("%s: the session says it is unsaved")
            if self.field(self.green_steps, index, "undo_depth") != undo_before:
                problems.append("%s: the undo stack moved (%r -> %r)"
                                % (label, undo_before, self.field(self.green_steps, index, "undo_depth")))
        print("[T210-drag] gesture_bones=%r candidate_poses=%r undo_depth=%r dirty=%r title=%r"
              % (after_state.get("gesture_bones"), after_state.get("candidate_poses"),
                 self.field(self.green_steps, GREEN_STEPS["drag_frame"], "undo_depth"),
                 self.field(self.green_steps, GREEN_STEPS["drag_frame"], "dirty"),
                 self.green_titles.get(GREEN_STEPS["drag_frame"])))
        self.assertEqual(problems, [], "\n".join(problems))


class TheStarIsNotInTheCatalogTest(unittest.TestCase):

    def test_the_window_title_rows_carry_no_star(self):
        table, rows, _raw = read_catalog()
        self.assertTrue(rows, "the text catalog is empty => this criterion spins on nothing")
        wanted = [lang for (key, lang) in table if key == "window.title"]
        self.assertTrue(wanted, "the text catalog has no window.title row at all: %r" % (sorted(table)[:5],))
        problems = []
        for lang in sorted(wanted):
            rendered = catalog_text(table, "window.title", lang)
            if "*" in rendered:
                problems.append("the %s window.title row carries the star (%r): the star is not a translated"
                                " string, it is appended to the title" % (lang, rendered))
        print("[T210-catalog] window.title rows: %s"
              % [(lang, catalog_text(table, "window.title", lang)) for lang in sorted(wanted)])
        self.assertEqual(problems, [], "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
