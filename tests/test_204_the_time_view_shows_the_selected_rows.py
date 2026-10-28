#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 这一支判的是窗口里时间视图的行集合（哪几行看得见、按什么顺序），一步都离不开真窗口。
"""时间视图的行集合就是"选中的那几行 + 它们的祖先聚合行"，行过滤是三选一：默认只看选中的、看有键的、看全部。

一次窗口进程走完整串：装载样机与动作 -> 没选中任何骨时只有模型行 -> 选一根骨（连同它的组行与模型行）->
在三个不同的组里各选一根（三根都看得见）-> 三档各读一次行集合 -> 一次非法的档名被具名拒绝且一格不动 ->
切档不产生撤销项、也不改工程文件的一个字节 -> 切档之后点菱形选键、删键仍是一条撤销项 -> 换一份会话回默认档。

期望值全部来自产品自报的读数（行模型的身份 / 父身份 / 有键的帧、时间视图读数、会话状态、工程文件字节），
不读 src/ 下的任何文本；"祖先链"这条规则由本模块自己按行模型的 parent 格算出来，不是把实现的输出抄一遍。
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

TMP = tmp_root.tmp_dir("t204-time-rows")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "structure-groups.pmx")
MOTION = os.path.join(FIXTURES, "structure-groups.vmd")
PROJECT_BEFORE = os.path.join(TMP, "before.project.json")
PROJECT_AFTER_LEVELS = os.path.join(TMP, "after-levels.project.json")

#: 三根骨落在两个表示枠组里，其中一根没有键：于是"有键的"那一档里它只能靠"被选中"进来。
TARGETS = ("bone:2", "bone:4", "bone:5")

#: 三档的名字（产品在 --filter 那一格的闭集）。
LEVELS = ("selected", "with_keys", "all")

SCRIPT = """
import json
import mmdm


def say(tag, name, payload):
    print(tag + " " + name + " " + json.dumps(payload, ensure_ascii=False, sort_keys=True))


def said(name, **params):
    try:
        answer = mmdm.invoke_operator(name, **params)
    except BaseException as exc:
        return {"ok": False, "refused": True,
                "said": type(exc).__name__ + ": " + str(exc).replace(chr(10), " ")}
    return {"ok": bool(answer.get("ok")), "data": answer.get("data")}


def view():
    return mmdm.invoke_operator("time_view")["data"]


def cell():
    return mmdm.invoke_operator("state")["data"]


def said_row(**params):
    return said("structure_row", **params)


mmdm.invoke_operator("open_model", path=@MODEL@)
mmdm.invoke_operator("open_motion", path=@MOTION@)
say("ROWS", "all", mmdm.invoke_operator("row_model")["data"])
say("VIEW", "nothing", view())
say("SAID", "arm", said_row(row=@FIRST@))
say("VIEW", "one", view())
for extra in (@SECOND@, @THIRD@):
    say("SAID", extra, said_row(row=extra, mode="add"))
say("VIEW", "three", view())
say("SAID", "savebefore", said("save_project", path=@PROJECT_BEFORE@))
say("STATE", "beforelevels", cell())
say("SAID", "keys", said("time_display", filter="with_keys"))
say("VIEW", "keys", view())
say("SAID", "all", said("time_display", filter="all"))
say("VIEW", "all", view())
say("SAID", "back", said("time_display", filter="selected"))
say("VIEW", "back", view())
say("SAID", "bad", said("time_display", filter="everything"))
say("VIEW", "afterbad", view())
say("STATE", "afterlevels", cell())
say("SAID", "saveafter", said("save_project", path=@PROJECT_AFTER_LEVELS@))

picked = view()
target = None
for entry in picked["cells"]:
    if entry["identity"].startswith("bone:"):
        target = entry
        break
say("PICK", "target", target)
say("SAID", "hit", said("time_cell", row=target["identity"], frame=target["frame"]))
say("VIEW", "clicked", view())
say("STATE", "beforedelete", cell())
say("SAID", "delete", said("delete_key"))
say("VIEW", "deleted", view())
say("STATE", "afterdelete", cell())
say("SAID", "undo", said("undo"))
say("VIEW", "undone", view())

say("SAID", "new", said("new_project"))
say("VIEW", "reset", view())
say("SAID", "open2", said("open_model", path=@MODEL@))
say("SAID", "openm2", said("open_motion", path=@MOTION@))
say("VIEW", "second", view())
say("SAID", "third", said_row(row=@FIRST@))
say("VIEW", "second_selected", view())
"""

TAG = re.compile(r"^(?P<tag>[A-Z][A-Z ]*[A-Z]) (?P<name>\S+) (?P<json>\{.*\})$")


def text_of(proc):
    return (proc.stdout or "") + (proc.stderr or "")


def fold(text, limit=1600):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def write_script(body):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "time-rows.py")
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
            .replace("@PROJECT_AFTER_LEVELS@", repr(PROJECT_AFTER_LEVELS))
            .replace("@FIRST@", repr(TARGETS[0])).replace("@SECOND@", repr(TARGETS[1]))
            .replace("@THIRD@", repr(TARGETS[2])))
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


def row_model(proc):
    model = payload(proc, "ROWS", "all")
    rows = model.get("rows") or []
    return [row["identity"] for row in rows], dict((row["identity"], row) for row in rows)


def ancestors(rows, by_identity, identities):
    """那几行 + 从模型行到它们的那条祖先链，按行模型的顺序：期望值是行模型的 parent 格，不是实现的输出。"""
    wanted = set()
    for identity in identities:
        cursor = identity
        while cursor and cursor in by_identity and cursor not in wanted:
            wanted.add(cursor)
            cursor = by_identity[cursor]["parent"]
    return [identity for identity in rows if identity in wanted]


def with_keys(rows, by_identity, selected):
    """今天那一档：有键的行，加上选中的那几行（它们自己有没有键都算）。"""
    return [identity for identity in rows
            if by_identity[identity].get("key_frames") or identity in selected]


class TheRowsInTheSelectedLevelTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = the_run()
        if cls.proc.returncode != 0:
            raise AssertionError("the window's own Python exit answered rc=%s: %s"
                                 % (cls.proc.returncode, fold(text_of(cls.proc))))

    def test_the_default_level_is_the_selected_one(self):
        nothing = view(self.proc, "nothing")
        self.assertEqual(nothing.get("filter"), "selected",
                         "the time view's default row level is not the selected-rows one: %r" % (nothing,))
        self.assertEqual(nothing.get("identities"), ["model:0"],
                         "with no bone selected the time view shows something other than the model row"
                         " (an empty grid and the whole row model are both refused by this line): %r"
                         % (nothing.get("identities"),))

    def test_one_selected_bone_comes_with_its_group_and_the_model_row(self):
        rows, by_identity = row_model(self.proc)
        self.assertIs(said(self.proc, "arm").get("ok"), True, fold(text_of(self.proc)))
        one = view(self.proc, "one")
        self.assertEqual(one.get("filter"), "selected", "%r" % (one,))
        self.assertEqual(one.get("identities"), ancestors(rows, by_identity, [TARGETS[0]]),
                         "the row set of one selected bone is not that row plus the chain up to the model row:"
                         " %r" % (one.get("identities"),))
        self.assertGreater(len(one.get("identities") or []), 2,
                           "one selected bone shows %r: the group and the model row are missing"
                           % (one.get("identities"),))

    def test_three_bones_in_two_groups_all_stay_visible(self):
        rows, by_identity = row_model(self.proc)
        for name in (TARGETS[1], TARGETS[2]):
            self.assertIs(said(self.proc, name).get("ok"), True,
                          "the structure view did not take %r: %s" % (name, fold(text_of(self.proc))))
        three = view(self.proc, "three")
        wanted = ancestors(rows, by_identity, list(TARGETS))
        self.assertEqual(three.get("identities"), wanted,
                         "the three selected bones do not come with their groups and the model row in row order:"
                         " %r" % (three.get("identities"),))
        for identity in TARGETS:
            self.assertIn(identity, three.get("identities") or [],
                          "the selected bone %r is not in the grid: %r" % (identity, three.get("identities")))
        groups = [identity for identity in wanted if identity.startswith("group:")]
        self.assertGreaterEqual(len(groups), 2,
                                "the three bones live in one group, so this reading judges no grouping: %r"
                                % (wanted,))


class TheThreeLevelsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = the_run()

    def test_the_rows_with_keys_level_is_the_row_set_the_product_had_before(self):
        rows, by_identity = row_model(self.proc)
        self.assertIs(said(self.proc, "keys").get("ok"), True, fold(text_of(self.proc)))
        keys = view(self.proc, "keys")
        self.assertEqual(keys.get("filter"), "with_keys", "%r" % (keys,))
        self.assertEqual(keys.get("identities"), with_keys(rows, by_identity, set(TARGETS)),
                         "the rows-with-keys level is not 'the rows that have a key plus the selected rows': %r"
                         % (keys.get("identities"),))
        with_a_key_less_selected = [identity for identity in TARGETS
                                    if not by_identity[identity].get("key_frames")]
        self.assertNotEqual(with_a_key_less_selected, [],
                           "every selected bone has keys, so this reading cannot tell the selected clause apart")
        for identity in with_a_key_less_selected:
            self.assertIn(identity, keys.get("identities") or [],
                          "the selected bone %r has no key and is missing from the rows-with-keys level" % identity)

    def test_the_widest_level_is_the_whole_row_model(self):
        rows, _by_identity = row_model(self.proc)
        self.assertIs(said(self.proc, "all").get("ok"), True, fold(text_of(self.proc)))
        every = view(self.proc, "all")
        self.assertEqual(every.get("filter"), "all", "%r" % (every,))
        self.assertEqual(every.get("identities"), rows,
                         "the widest level is not the row model's rows in its own order: %r"
                         % (every.get("identities"),))

    def test_the_three_levels_are_three_different_row_sets_and_keep_the_row_identities(self):
        rows, _by_identity = row_model(self.proc)
        sets = {}
        for name in ("three", "keys", "all", "back"):
            shown = view(self.proc, name)
            identities = shown.get("identities") or []
            self.assertEqual(shown.get("rows"), len(identities), "reading %r: %r" % (name, shown))
            self.assertIs(shown.get("identities_are_the_row_model"), True,
                          "reading %r shows rows the row model does not have, or in another order: %r"
                          % (name, identities))
            cursor = 0
            for identity in identities:
                while cursor < len(rows) and rows[cursor] != identity:
                    cursor += 1
                self.assertLess(cursor, len(rows),
                                "reading %r puts %r out of the row model's order" % (name, identity))
                cursor += 1
            sets[name] = identities
        self.assertNotEqual(sets["three"], sets["keys"], "the two narrower levels show the same rows")
        self.assertNotEqual(sets["keys"], sets["all"], "the widest level shows the rows-with-keys level's rows")
        self.assertEqual(sets["back"], sets["three"],
                         "coming back to the default level does not restore the selected rows: %r -> %r"
                         % (sets["three"], sets["back"]))

    def test_a_level_name_the_product_does_not_have_is_refused_by_name_and_moves_nothing(self):
        refused = said(self.proc, "bad")
        self.assertIs(refused.get("refused"), True, "a filter level called 'everything' was accepted: %r"
                                                   % (refused,))
        named = str(refused.get("said") or "")
        for level in LEVELS:
            self.assertIn(level, named, "the refusal does not name %r as one of the levels: %r" % (level, named))
        self.assertIn("everything", named, "the refusal does not quote the level it was given: %r" % named)
        self.assertEqual(view(self.proc, "afterbad").get("identities"),
                         view(self.proc, "back").get("identities"),
                         "a refused level changed the rows the grid shows")


class TheLevelIsNotAnEditTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = the_run()

    def test_switching_the_level_writes_no_undo_entry_and_leaves_the_session_clean(self):
        before = state(self.proc, "beforelevels")
        after = state(self.proc, "afterlevels")
        for cell in ("undo_depth", "undo_cursor", "dirty"):
            self.assertEqual(after[cell], before[cell],
                             "switching the row level (and selecting bones) moved %r from %r to %r"
                             % (cell, before[cell], after[cell]))

    def test_the_level_does_not_travel_with_the_project_file(self):
        self.assertIs(said(self.proc, "savebefore").get("ok"), True, fold(text_of(self.proc)))
        self.assertIs(said(self.proc, "saveafter").get("ok"), True, fold(text_of(self.proc)))
        self.assertEqual(said(self.proc, "savebefore")["data"]["frame"],
                         said(self.proc, "saveafter")["data"]["frame"],
                         "the two saves were taken on two different frames, so their bytes are not comparable")
        with open(PROJECT_BEFORE, "rb") as handle:
            plain = handle.read()
        with open(PROJECT_AFTER_LEVELS, "rb") as handle:
            after = handle.read()
        self.assertGreater(len(plain), 0, "the first save wrote no bytes at all")
        self.assertEqual(after, plain,
                         "the project file changed although only the selection and the row level moved:"
                         " the row level is the window's own and does not travel with the project")


class TheKeyWorkStaysTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = the_run()

    def test_clicking_a_diamond_still_selects_that_key_and_moves_the_cursor(self):
        target = payload(self.proc, "PICK", "target")
        self.assertIsNotNone(target, "no bone row shows a diamond on the narrow levels: %s"
                                     % fold(text_of(self.proc)))
        self.assertIs(said(self.proc, "hit").get("ok"), True, fold(text_of(self.proc)))
        clicked = view(self.proc, "clicked")
        self.assertIs(clicked.get("selected_key_present"), True, "%r" % (clicked,))
        self.assertEqual(clicked.get("selected_key_row"), target["identity"])
        self.assertEqual(clicked.get("selected_key_frame"), target["frame"])
        self.assertEqual(int(state(self.proc, "beforedelete")["frame"]), target["frame"],
                         "the cursor did not move onto the clicked key's frame")

    def test_deleting_the_selected_key_is_still_exactly_one_undo_step(self):
        self.assertIs(said(self.proc, "delete").get("ok"), True, fold(text_of(self.proc)))
        before = state(self.proc, "beforedelete")
        after = state(self.proc, "afterdelete")
        self.assertEqual(int(after["undo_depth"]), int(before["undo_depth"]) + 1,
                         "one delete did not land exactly one undo entry: %r -> %r" % (before, after))
        self.assertIs(view(self.proc, "deleted").get("selected_key_present"), False,
                      "the key is gone but the session still says one is selected")
        self.assertIs(said(self.proc, "undo").get("ok"), True, fold(text_of(self.proc)))
        undone = view(self.proc, "undone")
        self.assertEqual(int(undone["cells_total"]), int(view(self.proc, "clicked")["cells_total"]),
                         "one undo did not put the deleted key back: the grid holds %d diamond(s) after the"
                         " undo and held %d before the delete"
                         % (int(undone["cells_total"]), int(view(self.proc, "clicked")["cells_total"])))


class TheNextSessionTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = the_run()

    def test_a_new_session_comes_back_to_the_default_level(self):
        self.assertIs(said(self.proc, "new").get("ok"), True, fold(text_of(self.proc)))
        reset = view(self.proc, "reset")
        #   票 04：新建工程之后面板挂的是一份空工程（有会话、0 份模型），不是"没有会话"。
        self.assertIs(reset.get("has_session"), True, "new project left no session for the panel: %r" % (reset,))
        self.assertIs(reset.get("has_model"), False, "new project left a model: %r" % (reset,))
        second = view(self.proc, "second")
        self.assertIs(second.get("has_session"), True, "the second session did not attach to the panel")
        self.assertEqual(second.get("filter"), "selected", "a new session kept the old row level: %r" % (second,))
        self.assertEqual(second.get("identities"), ["model:0"],
                         "a new session shows %r: with nothing selected the model row is the whole set"
                         % (second.get("identities"),))

    def test_the_second_session_shows_the_bone_it_selects(self):
        rows, by_identity = row_model(self.proc)
        self.assertIs(said(self.proc, "third").get("ok"), True, fold(text_of(self.proc)))
        shown = view(self.proc, "second_selected")
        self.assertEqual(shown.get("identities"), ancestors(rows, by_identity, [TARGETS[0]]),
                         "the selected rows of the second session are not the same shape as the first's: %r"
                         % (shown.get("identities"),))


if __name__ == "__main__":
    unittest.main(verbosity=2)
