#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 这一支判的是窗口里那块结构视图自己的行为（点一行、折一个组、按删除键），一步都离不开真窗口。
"""票 02：结构视图只选不删，行按身份寻址。

一次窗口进程走完整串：装载样机与动作 -> 结构视图的读数（行序与行模型同一份）-> 按身份点骨行 -> 点组行
（只折叠，不改选中）-> 在折起来的组里按身份再点一行（同一身份仍指同一行）-> 点模型行 -> 按删除键（一个键
都不删）-> 点相机行。
期望值全部来自产品自报的格子（结构视图读数、会话状态文档、行模型），不读 src/ 下的任何文本。
票 15b 削过：拒绝里「no morph evaluation support」这句措辞（refused 那一格留着）。重新立的条件：成因变成机读的 code 格。
票 13 削过：形态行那一条（它现在点得中，由 tests/test_264 判）。相机那一行现在是场景相机的选择
（tests/test_387 判那一格），这里只留"行身份根本不存在"那一种拒绝。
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
from door_support import door_script  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t191-structure-view")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "structure-groups.pmx")
MOTION = os.path.join(FIXTURES, "structure-groups.vmd")

SCRIPT = '''
import json
import mmdm


def say(tag, payload):
    print(tag + " " + json.dumps(payload, ensure_ascii=False, sort_keys=True))


def cell():
    return mmdm.invoke_operator("state")["data"]


def rows():
    return mmdm.invoke_operator("row_model")["data"]


def said(name, **params):
    try:
        answer = mmdm.invoke_operator(name, **params)
    except BaseException as exc:
        return {"ok": False, "refused": True,
                "said": type(exc).__name__ + ": " + str(exc).replace(chr(10), " ")}

    return {"ok": bool(answer.get("ok")), "data": answer.get("data")}


@DOOR@say("ROWS all", rows())
say("VIEW before", mmdm.invoke_operator("structure_view")["data"])
say("SAID bone2", said("structure_row", row="bone:2"))
say("STATE afterbone2", cell())
say("VIEW afterbone2", mmdm.invoke_operator("structure_view")["data"])
say("SAID fold", said("structure_row", row="group:1"))
say("STATE afterfold", cell())
say("VIEW afterfold", mmdm.invoke_operator("structure_view")["data"])
say("SAID bone1", said("structure_row", row="bone:1"))
say("STATE afterbone1", cell())
say("VIEW afterbone1", mmdm.invoke_operator("structure_view")["data"])
say("SAID model", said("structure_row", row="model:0"))
say("STATE aftermodel", cell())
say("VIEW aftermodel", mmdm.invoke_operator("structure_view")["data"])
say("ROWS beforedelete", rows())
say("SAID delete", said("structure_key", key="delete"))
say("STATE afterdelete", cell())
say("ROWS afterdelete", rows())
say("SAID garbage", said("structure_row", row="bone:99"))
say("SAID camera", said("structure_row", row="camera:0"))
say("VIEW last", mmdm.invoke_operator("structure_view")["data"])
'''

TAG = re.compile(r"^(?P<tag>[A-Z][A-Z ]*[A-Z]) (?P<name>\S+) (?P<json>\{.*\})$")


def text_of(proc):
    return (proc.stdout or "") + (proc.stderr or "")


def fold(text, limit=1600):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def write_script(body):
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    path = os.path.join(TMP, "structure.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)
    return path


def run_window():
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    script = write_script(SCRIPT.replace("@DOOR@", door_script(MODEL, MOTION)))
    return subprocess.run([environment.exe, "python", "--profile", "none", "--script", script],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=ROOT)


def readings(proc):
    """脚本印出来的那几行：[（标签, 名字, 那一份 JSON）]。"""
    out = []
    for line in (proc.stdout or "").splitlines():
        match = TAG.match(line.strip())
        if match is None:
            continue
        out.append((match.group("tag"), match.group("name"), json.loads(match.group("json"))))
    return out


def reading(proc, tag, name):
    for found_tag, found_name, payload in readings(proc):
        if found_tag == tag and found_name == name:
            return payload
    raise AssertionError("the script printed no %r reading for %r: %s" % (tag, name, fold(text_of(proc))))


def view(proc, name):
    return reading(proc, "VIEW", name)


def state(proc, name):
    return reading(proc, "STATE", name)


def rows(proc, name="all"):
    return reading(proc, "ROWS", name)


def said(proc, name):
    return reading(proc, "SAID", name)


class TheStructureViewSelectsAndNeverDeletesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = run_window()
        if cls.proc.returncode != 0:
            raise AssertionError("the window's own Python exit answered rc=%s: %s"
                                 % (cls.proc.returncode, fold(text_of(cls.proc))))

    def test_the_widget_shows_the_row_model_in_the_row_model_s_order(self):
        model = rows(self.proc)
        shown = view(self.proc, "before")
        identities = [row["identity"] for row in model.get("rows") or []]
        self.assertEqual(shown.get("rows"), len(identities),
                         "the structure view holds %r row(s) and the row model %r: %r"
                         % (shown.get("rows"), len(identities), identities))
        self.assertEqual(shown.get("identities"), identities,
                         "the structure view's rows are not the row model's rows in the row model's order")
        self.assertIs(shown.get("identities_match_the_row_model"), True)
        self.assertIs(shown.get("row_model_rows"), len(identities))

    def test_clicking_a_bone_row_selects_that_bone_in_the_session(self):
        self.assertIs(said(self.proc, "bone2").get("ok"), True, fold(text_of(self.proc)))
        self.assertEqual(state(self.proc, "afterbone2").get("selected_bone"), 2,
                         "a click on the row 'bone:2' did not select bone 2: %r"
                         % (state(self.proc, "afterbone2"),))
        shown = view(self.proc, "afterbone2")
        self.assertEqual(shown.get("selected_identity"), "bone:2")
        self.assertIs(shown.get("selection_matches_the_session"), True,
                      "the row the widget shows as selected is not the row the session has selected")

    def test_clicking_the_model_row_selects_the_model(self):
        self.assertIs(said(self.proc, "model").get("ok"), True, fold(text_of(self.proc)))
        self.assertEqual(state(self.proc, "aftermodel").get("selected_bone"), -1,
                         "a click on the row 'model:0' left a bone selected: %r"
                         % (state(self.proc, "aftermodel"),))
        shown = view(self.proc, "aftermodel")
        self.assertEqual(shown.get("session_selected_identity"), "model:0")
        self.assertIs(shown.get("selection_matches_the_session"), True,
                      "the widget does not stand where the session stands after the model row click: %r" % (shown,))

    def test_a_group_row_only_folds_and_leaves_the_selection_alone(self):
        before = view(self.proc, "afterbone2")
        self.assertIs(said(self.proc, "fold").get("ok"), True, fold(text_of(self.proc)))
        after = view(self.proc, "afterfold")
        self.assertEqual(after.get("folded"), ["group:1"],
                         "clicking the group row did not fold that group: folded=%r" % (after.get("folded"),))
        self.assertLess(after.get("visible_rows"), before.get("visible_rows"),
                        "the group folded and no row disappeared from view: %r -> %r"
                        % (before.get("visible_rows"), after.get("visible_rows")))
        self.assertEqual(state(self.proc, "afterfold").get("selected_bone"),
                         state(self.proc, "afterbone2").get("selected_bone"),
                         "clicking a group row changed the session's selection")
        self.assertEqual(after.get("selected_identity"), before.get("selected_identity"))

    def test_the_same_identity_still_names_the_same_row_after_the_fold(self):
        before = view(self.proc, "before")
        after = view(self.proc, "afterbone1")
        self.assertEqual(after.get("identities"), before.get("identities"),
                         "the rows changed identity across a fold: folding must not renumber or rename rows")
        self.assertIs(said(self.proc, "bone1").get("ok"), True, fold(text_of(self.proc)))
        self.assertEqual(state(self.proc, "afterbone1").get("selected_bone"), 1,
                         "a click on 'bone:1' after folding did not select bone 1: %r"
                         % (state(self.proc, "afterbone1"),))
        self.assertEqual(after.get("selected_identity"), "bone:1")
        self.assertIs(after.get("selection_matches_the_session"), True)

    def test_the_delete_key_deletes_no_key_at_all(self):
        before = rows(self.proc, "beforedelete")
        self.assertIs(said(self.proc, "delete").get("ok"), True, fold(text_of(self.proc)))
        after = rows(self.proc, "afterdelete")
        self.assertEqual(view(self.proc, "last").get("delete_keys_ignored"), 1,
                         "the structure view never saw the delete key: %r"
                         % (view(self.proc, "last"),))
        self.assertEqual(after.get("rows"), before.get("rows"),
                         "the delete key changed the row model (a key was deleted or added)")
        self.assertEqual(state(self.proc, "afterdelete").get("undo_depth"),
                         state(self.proc, "aftermodel").get("undo_depth"),
                         "the delete key landed an undo entry: something was edited")

    def test_an_identity_no_row_has_is_refused_by_name(self):
        unknown = said(self.proc, "garbage")
        self.assertIs(unknown.get("refused"), True, "an identity no row has was accepted: %r" % (unknown,))
        self.assertIn("bone:99", str(unknown.get("said") or ""))
        #   相机那一行不再是"选中格里没有它"的行：它是场景相机自己的选择（tests/test_387 判那一格），
        #   所以这里只留"行身份根本不存在"这一种拒绝。
        self.assertIs(said(self.proc, "camera").get("ok"), True,
                      "the camera row is the scene camera's own selection and no longer a refusal: %r"
                      % (said(self.proc, "camera"),))


if __name__ == "__main__":
    unittest.main(verbosity=2)
