#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 这一支判的是窗口里那块时间视图自己的行为（行、菱形、竖线、帧号输入框、窗口私有的三格），
#   一步都离不开真窗口。
"""票 04：时间视图与结构视图读同一份行模型，菱形与游标竖线按整数帧摆，删键恰是一条撤销项。

一次窗口进程走完整串：装载样机与动作 -> 行模型 / 结构视图 / 时间视图三份读数对照 -> 行过滤开关
（默认只显示选中项与有键的行，全开 == 行模型的每一行）-> 缩放与滚动后菱形的帧位置 -> 点菱形选中那个键并
跳帧（合计行只跳帧）-> 删键恰一条撤销项、撤销一次回到原样 -> 帧号输入框（合法移帧、非法点名拒绝且不动
会话）-> 缩放 / 滚动 / 行过滤不进撤销栈也不进工程文件、换一份会话回默认 -> 这块面板里有播放按钮与帧 / 时间
读数，而旧滑块那一族一个部件都不在。

期望值全部来自产品自报的读数（行模型、结构视图读数、时间视图读数、会话状态、工程文件字节），不读 src/
下的任何文本。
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

from test_13_gui_shell import gui_environment  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t194-time-view")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "structure-groups.pmx")
MOTION = os.path.join(FIXTURES, "structure-groups.vmd")
PROJECT_BEFORE = os.path.join(TMP, "before.project.json")
PROJECT_AFTER_DISPLAY = os.path.join(TMP, "after-display.project.json")
PROJECT_EDITED = os.path.join(TMP, "edited.project.json")

SCRIPT = '''
import json
import mmdm


def say(tag, payload):
    print(tag + " " + json.dumps(payload, ensure_ascii=False, sort_keys=True))


def said(name, **params):
    try:
        answer = mmdm.invoke_operator(name, **params)
    except BaseException as exc:
        return {"ok": False, "refused": True,
                "said": type(exc).__name__ + ": " + str(exc).replace(chr(10), " ")}
    return {"ok": bool(answer.get("ok")), "data": answer.get("data")}


def rows():
    return mmdm.invoke_operator("row_model")["data"]


def view():
    return mmdm.invoke_operator("time_view")["data"]


def cell():
    return mmdm.invoke_operator("state")["data"]


mmdm.invoke_operator("open_model", path=@MODEL@)
mmdm.invoke_operator("open_motion", path=@MOTION@)
say("ROWS all", rows())
say("STRUCTURE before", mmdm.invoke_operator("structure_view")["data"])
say("VIEW default", view())
say("SAID savebefore", said("save_project", path=@PROJECT_BEFORE@))
say("SAID all", said("time_display", filter="all"))
say("VIEW all", view())
say("SAID keys", said("time_display", filter="with_keys"))
say("VIEW keys", view())
say("SAID zoom", said("time_display", zoom=23, scroll=7))
say("VIEW zoom", view())
say("SAID scroll", said("time_display", scroll=10))
say("VIEW scrolled", view())

picked = view()
target = None
for entry in picked["cells"]:
    if not entry["identity"].startswith("bone:"):
        continue
    same_row = [other for other in picked["cells"] if other["identity"] == entry["identity"]]
    if len(same_row) >= 2:
        target = same_row[1]
        break
say("PICK target", target)
say("SAID hit", said("time_cell", row=target["identity"], frame=target["frame"]))
say("VIEW clicked", view())
say("STATE clicked", cell())
say("SAID empty", said("time_cell", row=target["identity"], frame=target["frame"] - 1))
say("STATE beforedelete", cell())
say("SAID delete", said("delete_key"))
say("VIEW deleted", view())
say("STATE afterdelete", cell())
say("SAID saveedited", said("save_project", path=@PROJECT_EDITED@))
say("SAID undo", said("undo"))
say("SAID back0", said("time_frame", text="0"))
say("VIEW undone", view())
say("STATE afterundo", cell())
say("SAID saveundone", said("save_project", path=@PROJECT_AFTER_DISPLAY@))
say("SAID deleteagain", said("delete_key"))
say("SAID bad", said("time_frame", text="x1y"))
say("STATE afterbad", cell())
say("SAID range", said("time_frame", text="9999"))
say("SAID good", said("time_frame", text="12"))
say("VIEW frame", view())
say("STATE frame", cell())
say("SAID private", said("time_display", zoom=31, scroll=2, filter="all"))
say("STATE private", cell())
say("SAID back", said("time_display", zoom=8, scroll=0, filter="with_keys"))
say("SAID new", said("new_project"))
say("VIEW reset", view())
say("SAID open2", said("open_model", path=@MODEL@))
say("SAID openm2", said("open_motion", path=@MOTION@))
say("VIEW second", view())
say("WIDGETS blocks", mmdm.invoke_operator("widgets")["data"])
say("VIEW children", view())
'''

TAG = re.compile(r"^(?P<tag>[A-Z][A-Z ]*[A-Z]) (?P<name>\S+) (?P<json>\{.*\})$")

#: 缩放那一格的定义：一个整帧画几像素（默认值）。
DEFAULT_ZOOM = 8


def text_of(proc):
    return (proc.stdout or "") + (proc.stderr or "")


def fold(text, limit=1600):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def write_script(body):
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    path = os.path.join(TMP, "time-view.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)
    return path


def run_window():
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name in ("MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
                 "MMDM_WINDOW_SYNC_HALF", "MMDM_OPERATOR_NO_ACCOUNTING", "MMDM_OPERATOR_READING_ARM"):
        env.pop(name, None)
    body = (SCRIPT.replace("@MODEL@", repr(MODEL)).replace("@MOTION@", repr(MOTION))
            .replace("@PROJECT_BEFORE@", repr(PROJECT_BEFORE))
            .replace("@PROJECT_AFTER_DISPLAY@", repr(PROJECT_AFTER_DISPLAY))
            .replace("@PROJECT_EDITED@", repr(PROJECT_EDITED)))
    script = write_script(body)
    return subprocess.run([environment.exe, "python", "--profile", "none", "--script", script],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=ROOT)


_THE_RUN = []


def the_run():
    """整支模块共用一扇窗口：这一跑就是整串动作，每个用例只读它自己那几行读数。"""
    if not _THE_RUN:
        _THE_RUN.append(run_window())
    return _THE_RUN[0]


def readings(proc):
    """脚本印出来的那几行：[(标签, 名字, 那一份 JSON)]。"""
    out = []
    for line in (proc.stdout or "").splitlines():
        match = TAG.match(line.strip())
        if match is None:
            continue
        out.append((match.group("tag"), match.group("name"), json.loads(match.group("json"))))
    return out


def payload(proc, tag, name):
    for found_tag, found_name, data in readings(proc):
        if found_tag == tag and found_name == name:
            return data
    raise AssertionError("the script printed no %r reading for %r: %s" % (tag, name, fold(text_of(proc))))


def view(proc, name):
    return payload(proc, "VIEW", name)


def state(proc, name):
    return payload(proc, "STATE", name)


def said(proc, name):
    return payload(proc, "SAID", name)


def shape(cells):
    return sorted((entry["identity"], entry["frame"]) for entry in cells)


def by_identity(cells):
    out = {}
    for entry in cells:
        out.setdefault(entry["identity"], []).append(entry)
    for frames in out.values():
        frames.sort(key=lambda entry: entry["frame"])
    return out


def column_problems(cells, zoom):
    """同一行上两格菱形的横坐标差 == 帧差 x 一个整帧的宽度（列就是整数帧）。"""
    problems = []
    for identity, frames in sorted(by_identity(cells).items()):
        for earlier, later in zip(frames, frames[1:]):
            wanted = (later["frame"] - earlier["frame"]) * zoom
            if later["x"] - earlier["x"] != wanted:
                problems.append("the row %s draws frame %d at x=%d and frame %d at x=%d: the gap is %d px while"
                                " %d frame(s) at %d px per frame is %d"
                                % (identity, earlier["frame"], earlier["x"], later["frame"], later["x"],
                                   later["x"] - earlier["x"], later["frame"] - earlier["frame"], zoom, wanted))
    return problems


class TheTwoViewsReadOneRowModelTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = the_run()
        if cls.proc.returncode != 0:
            raise AssertionError("the window's own Python exit answered rc=%s: %s"
                                 % (cls.proc.returncode, fold(text_of(cls.proc))))

    def test_the_structure_view_and_the_time_view_read_the_same_row_model(self):
        model = payload(self.proc, "ROWS", "all")
        identities = [row["identity"] for row in model.get("rows") or []]
        structure = payload(self.proc, "STRUCTURE", "before")
        self.assertEqual(structure.get("identities"), identities,
                         "the structure view's rows are not the row model's rows in its order")
        shown = view(self.proc, "default")
        self.assertEqual(shown.get("row_model_rows"), len(identities))
        self.assertIs(shown.get("identities_are_the_row_model"), True,
                      "the time view shows rows the row model does not have, or in another order: %r"
                      % (shown.get("identities"),))
        self.assertGreater(len(shown.get("identities") or []), 0,
                           "the time view shows not one row with a session loaded: %r" % (shown,))

    def test_the_default_filter_keeps_the_rows_with_keys_and_the_selected_one(self):
        model = payload(self.proc, "ROWS", "all")
        rows = model.get("rows") or []
        wanted = set(row["identity"] for row in rows if row.get("key_frames"))
        shown = view(self.proc, "default")
        self.assertIs(shown.get("filter_all"), False)
        self.assertEqual(shown.get("rows"), len(shown.get("identities") or []))
        self.assertGreater(len(shown.get("identities") or []), 0, "%r" % (shown,))
        for identity in shown.get("identities") or []:
            self.assertIn(identity, wanted,
                          "the time view shows the row %r although it has no key and is not selected"
                          % (identity,))

    def test_the_switch_shows_every_row_of_the_row_model_and_keeps_the_identities(self):
        model = payload(self.proc, "ROWS", "all")
        identities = [row["identity"] for row in model.get("rows") or []]
        self.assertIs(said(self.proc, "all").get("ok"), True, fold(text_of(self.proc)))
        every = view(self.proc, "all")
        self.assertIs(every.get("filter_all"), True, "%r" % (every,))
        self.assertEqual(every.get("identities"), identities,
                         "with the filter off the time view shows something other than the row model's rows:"
                         " the row identities must not change with the filter")
        self.assertGreater(every.get("rows"), view(self.proc, "default").get("rows"),
                           "the switch did not add a single row")
        self.assertIs(said(self.proc, "keys").get("ok"), True)
        back = view(self.proc, "keys")
        self.assertEqual(back.get("identities"), view(self.proc, "default").get("identities"),
                         "turning the filter back off did not give the same rows back")


class TheDiamondsSitOnWholeFramesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = the_run()

    def test_every_diamond_is_drawn_where_its_frame_is(self):
        for name in ("default", "all", "zoom", "scrolled"):
            shown = view(self.proc, name)
            cells = shown.get("cells") or []
            self.assertGreater(len(cells), 0, "no diamond is drawn at all in %r: %r" % (name, shown))
            problems = column_problems(cells, int(shown["px_per_frame"]))
            self.assertEqual(problems, [], "reading %r:\n%s" % (name, "\n".join(problems)))

    def test_the_current_frame_is_one_line(self):
        shown = view(self.proc, "zoom")
        self.assertGreater(int(shown["line_x"]), 0, "the cursor line is not drawn at all: %r" % (shown,))

    def test_zoom_and_scroll_keep_the_diamonds_on_their_frames(self):
        zoomed = view(self.proc, "zoom")
        scrolled = view(self.proc, "scrolled")
        zoom = int(zoomed["px_per_frame"])
        self.assertEqual(int(scrolled["px_per_frame"]), zoom, "the scroll changed the zoom as well")
        shift = int(scrolled["scroll_frame"]) - int(zoomed["scroll_frame"])
        self.assertEqual(shift, 3, "the script scrolled by three frames and the widget reports %r" % (shift,))
        before = dict(((entry["identity"], entry["frame"]), entry["x"]) for entry in zoomed["cells"])
        after = dict(((entry["identity"], entry["frame"]), entry["x"]) for entry in scrolled["cells"])
        shared = sorted(set(before) & set(after))
        self.assertGreater(len(shared), 1, "the two readings share no diamond, so this compares nothing")
        problems = []
        for key in shared:
            wanted = before[key] - shift * zoom
            if after[key] != wanted:
                problems.append("the diamond of %r at frame %d moved from x=%d to x=%d while the grid scrolled by"
                                " %d frame(s) at %d px per frame (wanted %d)"
                                % (key[0], key[1], before[key], after[key], shift, zoom, wanted))
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(column_problems(scrolled["cells"], zoom), [])

    def test_the_cursor_line_lands_on_the_diamond_that_was_clicked(self):
        self.assertIs(said(self.proc, "hit").get("ok"), True, fold(text_of(self.proc)))
        clicked = view(self.proc, "clicked")
        cursor = int(clicked["frame"])
        line = int(clicked["line_x"])
        on_the_cursor = [entry for entry in clicked["cells"] if entry["frame"] == cursor]
        self.assertGreater(len(on_the_cursor), 0,
                           "the cursor stands on frame %d and not one diamond is there: %r" % (cursor, clicked))
        for entry in on_the_cursor:
            self.assertEqual(entry["x"], line,
                             "the cursor line stands at x=%d while the diamond of %r on the same frame is at x=%d"
                             % (line, entry["identity"], entry["x"]))


class TheKeyUnderTheDiamondTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = the_run()

    def test_clicking_a_diamond_selects_that_key_and_moves_the_cursor(self):
        target = payload(self.proc, "PICK", "target")
        self.assertIsNotNone(target, "the script found no bone row with two diamonds")
        self.assertIs(said(self.proc, "hit").get("ok"), True, fold(text_of(self.proc)))
        clicked = view(self.proc, "clicked")
        self.assertIs(clicked.get("selected_key_present"), True, "%r" % (clicked,))
        self.assertEqual(clicked.get("selected_key_row"), target["identity"])
        self.assertEqual(clicked.get("selected_key_frame"), target["frame"])
        self.assertEqual(int(state(self.proc, "clicked")["frame"]), target["frame"],
                         "the cursor did not move onto the clicked key's frame")

    def test_a_cell_that_is_not_a_diamond_is_refused_by_name(self):
        target = payload(self.proc, "PICK", "target")
        empty = said(self.proc, "empty")
        self.assertIs(empty.get("refused"), True, "a cell with no diamond was accepted: %r" % (empty,))
        said_text = str(empty.get("said") or "")
        self.assertIn(target["identity"], said_text)
        self.assertIn(str(target["frame"] - 1), said_text)

    def test_deleting_the_selected_key_is_exactly_one_undo_step(self):
        before = shape(view(self.proc, "clicked")["cells"])
        after = shape(view(self.proc, "deleted")["cells"])
        target = payload(self.proc, "PICK", "target")
        removed = [entry for entry in before if entry not in after]
        added = [entry for entry in after if entry not in before]
        self.assertEqual(added, [], "the delete added a diamond: %r" % (added,))
        leaves = [entry for entry in removed
                  if not entry[0].startswith("model:") and not entry[0].startswith("group:")]
        self.assertEqual(leaves, [(target["identity"], target["frame"])],
                         "the delete touched more than the selected key of the rows that hold keys: %r"
                         % (removed,))
        before = state(self.proc, "beforedelete")
        after = state(self.proc, "afterdelete")
        self.assertEqual(int(after["undo_depth"]), int(before["undo_depth"]) + 1,
                         "one delete did not land exactly one undo entry: %r -> %r" % (before, after))
        self.assertEqual(int(after["undo_cursor"]), int(before["undo_cursor"]) + 1,
                         "one delete moved the undo cursor by more than one step: %r -> %r" % (before, after))
        self.assertIs(view(self.proc, "deleted").get("selected_key_present"), False,
                      "the key is gone but the session still says one is selected")

    def test_one_undo_puts_that_key_back_and_nothing_else_changes(self):
        clicked = shape(view(self.proc, "clicked")["cells"])
        undone = shape(view(self.proc, "undone")["cells"])
        self.assertEqual(undone, clicked, "one undo did not put back exactly the keys the delete removed")
        before = state(self.proc, "beforedelete")
        undone = state(self.proc, "afterundo")
        deleted = state(self.proc, "afterdelete")
        self.assertEqual(int(undone["undo_cursor"]), int(before["undo_cursor"]),
                         "one undo did not step the undo cursor back where the delete started: %r -> %r"
                         % (before, undone))
        self.assertEqual(int(undone["undo_depth"]), int(deleted["undo_depth"]),
                         "one undo threw the entry away instead of stepping over it: %r -> %r"
                         % (deleted, undone))

    def test_a_delete_with_no_key_selected_is_refused_by_name(self):
        again = said(self.proc, "deleteagain")
        self.assertIs(again.get("refused"), True, "a delete with nothing selected went through: %r" % (again,))
        self.assertIn("NO KEY IS SELECTED", str(again.get("said") or ""))


class TheFrameBoxTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = the_run()

    def test_a_whole_frame_number_moves_the_cursor(self):
        self.assertIs(said(self.proc, "good").get("ok"), True, fold(text_of(self.proc)))
        moved = view(self.proc, "frame")
        self.assertEqual(int(moved["frame"]), 12, "the frame box did not move the cursor to frame 12: %r" % (moved,))
        self.assertEqual(int(state(self.proc, "frame")["frame"]), 12)
        self.assertEqual(moved.get("frame_text"), "12", "the frame box does not hold the frame it moved to")

    def test_text_that_is_not_a_frame_number_is_refused_by_name_and_touches_nothing(self):
        before = state(self.proc, "afterundo")
        refused = said(self.proc, "bad")
        self.assertIs(refused.get("refused"), True, "the frame box took 'x1y': %r" % (refused,))
        self.assertIn("x1y", str(refused.get("said") or ""),
                      "the refusal does not name the text it was given: %r" % (refused,))
        after = state(self.proc, "afterbad")
        self.assertEqual(after["frame"], before["frame"],
                         "an illegal frame number moved the session's cursor anyway: %r -> %r"
                         % (before["frame"], after["frame"]))
        self.assertEqual(after["undo_depth"], before["undo_depth"], "an illegal frame number wrote an edit")
        out_of_range = said(self.proc, "range")
        self.assertIs(out_of_range.get("refused"), True, "'9999' was taken although the range is [0..30]")
        self.assertIn("9999", str(out_of_range.get("said") or ""))


class TheWindowPrivateCellsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = the_run()

    def test_zoom_scroll_and_filter_are_not_edits(self):
        before = state(self.proc, "frame")
        private = state(self.proc, "private")
        self.assertEqual(private["undo_cursor"], before["undo_cursor"],
                         "changing the zoom / scroll / filter moved the undo cursor")
        self.assertEqual(private["undo_depth"], before["undo_depth"],
                         "changing the zoom / scroll / filter landed an undo entry")
        self.assertEqual(private["dirty"], before["dirty"],
                         "changing the zoom / scroll / filter marked the session as edited")

    def test_they_do_not_travel_with_the_project_file(self):
        self.assertIs(said(self.proc, "savebefore").get("ok"), True, fold(text_of(self.proc)))
        self.assertIs(said(self.proc, "saveundone").get("ok"), True, fold(text_of(self.proc)))
        with open(PROJECT_BEFORE, "rb") as handle:
            plain = handle.read()
        with open(PROJECT_AFTER_DISPLAY, "rb") as handle:
            after = handle.read()
        with open(PROJECT_EDITED, "rb") as handle:
            edited = handle.read()
        self.assertGreater(len(plain), 0, "the first save wrote no bytes at all")
        self.assertEqual(said(self.proc, "savebefore")["data"]["frame"],
                         said(self.proc, "saveundone")["data"]["frame"],
                         "the two saves were taken on two different frames, so their bytes are not comparable")
        self.assertNotEqual(edited, plain,
                            "a real edit left the project file byte for byte as it was: this comparison can never"
                            " go red")
        self.assertEqual(after, plain,
                         "the project file changed although only the zoom / scroll / filter and the cursor moved"
                         " (the one delete was undone): the window's own cells are in the project file")

    def test_a_new_session_puts_them_back_to_their_defaults(self):
        reset = view(self.proc, "reset")
        self.assertIs(reset.get("has_session"), False, "%r" % (reset,))
        second = view(self.proc, "second")
        self.assertIs(second.get("has_session"), True, "the second session did not attach to the panel")
        self.assertEqual(int(second["px_per_frame"]), DEFAULT_ZOOM,
                         "a new session kept the old zoom: %r" % (second,))
        self.assertEqual(int(second["scroll_frame"]), int(second["start_frame"]),
                         "a new session kept the old scroll: %r" % (second,))
        self.assertEqual(int(second["scroll_row"]), 0, "a new session kept the old row scroll: %r" % (second,))
        self.assertIs(second.get("filter_all"), False, "a new session kept the old row filter: %r" % (second,))


class ThePanelAndTheRetiredSliderTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = the_run()

    def test_the_play_button_and_the_frame_and_time_readouts_live_in_this_panel(self):
        children = view(self.proc, "children").get("children") or []
        kinds = dict((entry["name"], entry["kind"]) for entry in children)
        self.assertIn("mmdm_time_view_play", kinds, "%r" % (sorted(kinds),))
        self.assertEqual(kinds.get("mmdm_time_view_play"), "QToolButton")
        self.assertIn("mmdm_time_view_frame", kinds, "%r" % (sorted(kinds),))
        self.assertEqual(kinds.get("mmdm_time_view_frame"), "QLineEdit")
        for name in ("mmdm_time_view_time", "mmdm_time_view_range"):
            self.assertIn(name, kinds, "the frame / time readout %r is not in this panel: %r"
                                       % (name, sorted(kinds)))
            self.assertEqual(kinds.get(name), "QLabel")
        self.assertIn("mmdm_time_view_grid", kinds, "%r" % (sorted(kinds),))

    def test_the_old_slider_is_gone_from_the_window_contract(self):
        children = view(self.proc, "children").get("children") or []
        sliders = [entry for entry in children if entry["kind"] == "QSlider"]
        self.assertEqual(sliders, [], "a slider still lives in this panel: %r" % (sliders,))
        old_names = [entry["name"] for entry in children if entry["name"].startswith("mmdm_timeline")]
        self.assertEqual(old_names, [], "widgets of the retired panel are still here: %r" % (old_names,))
        blocks = sorted((payload(self.proc, "WIDGETS", "blocks") or {}).keys())
        self.assertIn("time_view", blocks, "the widgets reading has no time view block: %r" % (blocks,))
        self.assertNotIn("timeline", blocks,
                         "the widgets reading still carries the retired panel's block: %r" % (blocks,))


if __name__ == "__main__":
    unittest.main(verbosity=2)
