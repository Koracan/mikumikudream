#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""打开工程之后，会话就站在那份文档的一份模型上。

判据全部走同一条接缝：`mmdm.exe python` 里的一次 invoke_operator。场景里有一份模型时总是有当前模型——这条规矩落在
换模型的那几个写上：新开一个进程打开一份两份模型的工程，读数说 has_model、当前模型在第一份上、骨数不是零，而读模型
的算子（这里用 ik_chains）答得出话；再打开同一份工程，选择留在它原来站着的那一份上；删掉当前模型，选择站到顶替它那
一份上（同位置的那一份，末位由前一个顶替）；打开一份一份模型都没有的工程，选择谁都不站；撤销把一个被删掉的模型带
回来时，选择站到那一份上。行身份与模型号是两件事：拿 `#2` 去 select_row 会被拒绝，而拒绝里点名 `model:1`。
"""
import json
import os
import subprocess
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import product_exe  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t178-the-opened-project-stands-on-a-model")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
ONE = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
TWO = os.path.join(FIXTURES, "leg-through-skirt.pmx")
TWO_PROJECT = os.path.join(TMP, "two-models.mmdm")
BARE_PROJECT = os.path.join(TMP, "no-model.mmdm")
MMDM = product_exe.cli()

CALLS = '''
def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
        return {"ok": answer["ok"], "data": answer.get("data"), "error": answer.get("error", "")}
    except BaseException as exc:
        return {"ok": False, "data": None, "error": str(exc)[:1200]}


def seat():
    state = call("state")["data"] or {}
    chains = call("ik_chains")
    return {"instances": state.get("instances"),
            "has_model": state.get("has_model"),
            "bones": state.get("bones"),
            "identity": state.get("model_identity"),
            "current": state.get("model_index"),
            "models": [row["identity"] for row in state.get("models") or []],
            "answered": chains["ok"],
            "answered_model": (chains.get("data") or {}).get("model")}
'''

#: 先造两份工程：一份两份模型，一份一份模型都没有。
BUILD = "import json\nimport mmdm\n" + CALLS + '''
out = {}
out["new"] = call("new_project")
out["one"] = call("add_model", path=ONE)
out["two"] = call("add_model", path=TWO)
out["save"] = call("save_project", path=TWO_PROJECT, encoding="text")
out["new_again"] = call("new_project")
out["bare"] = call("save_project", path=BARE_PROJECT, encoding="text")
print(MARK + json.dumps(out, ensure_ascii=False))
'''

#: 一个新进程：它这一趟从来没有点名过任何模型。
READ = "import json\nimport mmdm\n" + CALLS + '''
out = {}
out["fresh"] = call("open_project", path=TWO_PROJECT)
out["fresh_seat"] = seat()
out["hint"] = call("select_row", row="#2")
out["on_second"] = call("select_row", row="model:1")
out["second_seat"] = seat()
out["reopen"] = call("open_project", path=TWO_PROJECT)
out["reopen_seat"] = seat()
out["on_first"] = call("select_row", row="model:0")
out["first_seat"] = seat()
out["delete_first"] = call("delete_model")
out["after_first_delete"] = seat()
out["reopen_again"] = call("open_project", path=TWO_PROJECT)
out["on_last"] = call("select_row", row="model:1")
out["delete_last"] = call("delete_model")
out["after_last_delete"] = seat()
out["bare"] = call("open_project", path=BARE_PROJECT)
out["bare_seat"] = seat()
print(MARK + json.dumps(out, ensure_ascii=False))
'''

#: 撤销一个把模型删掉的一格：那一格里有一份模型，选择就站到它上面。
UNDO = "import json\nimport mmdm\n" + CALLS + '''
out = {}
out["new"] = call("new_project")
out["add"] = call("add_model", path=ONE)
out["standing"] = seat()
out["checkpoint"] = call("push_checkpoint", label="one")
out["delete"] = call("delete_model", model="#1")
out["emptied"] = seat()
out["checkpoint_again"] = call("push_checkpoint", label="none")
out["undo"] = call("undo")
out["after_undo"] = seat()
print(MARK + json.dumps(out, ensure_ascii=False))
'''

MARK = "[T178] "
RUNS = {"build": BUILD, "read": READ, "undo": UNDO}


def fold(text, limit=900):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def a_script(text):
    head = "\n".join("%s = %r" % (name, value)
                    for name, value in (("ONE", ONE), ("TWO", TWO), ("TWO_PROJECT", TWO_PROJECT),
                                        ("BARE_PROJECT", BARE_PROJECT)))
    return head + "\n" + text.replace("MARK", repr(MARK))


def run_script(what):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "%s.py" % what)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(a_script(RUNS[what]))
    done = subprocess.run([MMDM, "python", path], capture_output=True, text=True, encoding="utf-8",
                          errors="replace")
    if done.returncode != 0:
        raise AssertionError("the %s script did not run (rc=%d): %s"
                             % (what, done.returncode, fold((done.stderr or "") + (done.stdout or ""))))
    for line in (done.stdout or "").splitlines():
        if line.startswith(MARK):
            return json.loads(line[len(MARK):])
    raise AssertionError("the %s script printed no reading: %s" % (what, fold(done.stdout)))


_RUNS = {}
#: 读那一趟站在造好的工程上：问它之前先问造，免得它先把一份还不存在的工程读成空会话，后面几条用例再拿它当真。
STANDS_ON_THE_BUILD = frozenset(("read",))


def a_run(what):
    if what not in _RUNS:
        if what in STANDS_ON_THE_BUILD:
            a_run("build")
        _RUNS[what] = run_script(what)
    return _RUNS[what]


def the_run():
    a_run("build")
    return a_run("read")


def a_seat(what, name):
    return a_run(what)[name]


class TheOpenedProjectStandsOnAModelTest(unittest.TestCase):

    def test_a_session_that_named_no_model_opens_a_project_on_one(self):
        opened = the_run()["fresh"]
        self.assertTrue(opened["ok"], "the project was not opened: %s" % opened["error"])
        seat = a_seat("read", "fresh_seat")
        self.assertEqual(2, seat["instances"])
        self.assertEqual(["#1", "#2"], seat["models"])
        self.assertTrue(seat["has_model"], "a scene with two models stood on none of them")
        self.assertEqual("#1", seat["identity"])
        self.assertEqual(0, seat["current"])
        self.assertGreater(seat["bones"], 0)
        self.assertTrue(seat["answered"], "a reading of the model was refused right after the project opened")
        self.assertEqual("#1", seat["answered_model"])

    def test_reopening_keeps_the_model_the_session_stood_on(self):
        self.assertEqual("#2", a_seat("read", "second_seat")["identity"])
        seat = a_seat("read", "reopen_seat")
        self.assertEqual(2, seat["instances"])
        self.assertEqual("#2", seat["identity"], "reopening moved the session off the model it stood on")
        self.assertEqual(1, seat["current"])

    def test_a_model_identity_is_refused_with_the_row_that_stands_on_it(self):
        held = the_run()["hint"]
        self.assertFalse(held["ok"], "a model identity was taken for a row identity")
        text = str(held.get("error"))
        self.assertIn("#2", text)
        self.assertIn("model:1", text)
        self.assertIn("nothing was done", text)

    def test_deleting_the_current_model_stands_on_the_model_that_takes_its_place(self):
        #   站在第 0 位的那一份被删掉：第 1 位的那一份顶上来。
        self.assertEqual("#1", a_seat("read", "first_seat")["identity"])
        self.assertTrue(the_run()["delete_first"]["ok"])
        first = a_seat("read", "after_first_delete")
        self.assertEqual(1, first["instances"])
        self.assertTrue(first["has_model"], "the scene kept a model and the session stood on none")
        self.assertEqual("#2", first["identity"])
        #   站在末位的那一份被删掉：前一个顶上来。
        self.assertTrue(the_run()["reopen_again"]["ok"])
        self.assertTrue(the_run()["on_last"]["ok"])
        self.assertTrue(the_run()["delete_last"]["ok"])
        last = a_seat("read", "after_last_delete")
        self.assertEqual(1, last["instances"])
        self.assertEqual("#1", last["identity"], "the end of the order took the removed model's place")

    def test_a_document_that_holds_no_model_leaves_the_selection_naming_none(self):
        seat = a_seat("read", "bare_seat")
        self.assertEqual(0, seat["instances"])
        self.assertFalse(seat["has_model"])
        self.assertEqual([], seat["models"])

    def test_undo_stands_the_selection_on_a_model_of_the_cell_it_lands(self):
        self.assertEqual("#1", a_seat("undo", "standing")["identity"])
        emptied = a_seat("undo", "emptied")
        self.assertEqual(0, emptied["instances"])
        self.assertFalse(emptied["has_model"])
        self.assertTrue(a_run("undo")["undo"]["ok"])
        back = a_seat("undo", "after_undo")
        self.assertEqual(1, back["instances"])
        self.assertTrue(back["has_model"], "undo brought the model back and left the session on none")
        self.assertEqual("#1", back["identity"])
        self.assertTrue(back["answered"])


if __name__ == "__main__":
    unittest.main()
