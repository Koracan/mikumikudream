#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 05：一条写模型变换的算子。读数是存下来的工程文件与算子表本身；算子表的号只判形状，接口换号不该让这条变红。"""
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root                                               # noqa: E402
from control_port_support import run_code                     # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow   # noqa: E402

TMP = tmp_root.tmp_dir("t505-the-model-transform-is-a-write")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
#: 七个数都写得尽：文件里读到的就是这七个数，不是取整后的近似。
TRANSLATION = [1.5, -2.0, 3.25]
ROTATION = [0.5, 0.5, 0.5, 0.5]
OTHER_TRANSLATION = [-0.25, 4.0, 0.0]
OTHER_ROTATION = [0.0, 0.0, 0.0, 1.0]
#: 还没写过变换的模型站在哪里：add_model 之后工程文件里的那一格。
DEFAULT_TRANSLATION = [0.0, 0.0, 0.0]
DEFAULT_ROTATION = [0.0, 0.0, 0.0, 1.0]
UNKNOWN_IDENTITY = "#999"
POSITION = "0"
SCHEMA = re.compile(r"^mmdm\.api/[1-9][0-9]*$")
MARK = "[T505] "

CALLS = """
import json

import mmdm


def call(name, **params):
    try:
        answer = mmdm.invoke_operator(name, **params)
        return {"ok": True, "data": answer.get("data"), "error": ""}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "data": None, "text": str(exc)[:400],
                "error": (held or {}).get("error") if isinstance(held, dict) else None}


def state():
    return call("state")["data"] or {}


def depth():
    held = state()
    return {"depth": held.get("undo_depth"), "cursor": held.get("undo_cursor"),
            "identity": held.get("edit_identity")}
"""

BUILD = CALLS + """
report = {}
call("new_project")
call("new_project")
added = call("add_model", path=__MODEL__)
report["identity"] = (added.get("data") or {}).get("identity")
call("save_project", path=__BEFORE__)
"""

REFUSE = CALLS + """
report = {}
report["before"] = depth()
report["nan"] = call("set_model_transform", identity=__IDENTITY__,
                     translation=[float("nan"), 0.0, 0.0], rotation=__ROTATION__)
report["inf"] = call("set_model_transform", identity=__IDENTITY__,
                     translation=__TRANSLATION__, rotation=[0.0, float("inf"), 0.0, 1.0])
report["unknown"] = call("set_model_transform", identity=__UNKNOWN__,
                         translation=__TRANSLATION__, rotation=__ROTATION__)
report["position"] = call("set_model_transform", identity=__POSITION__,
                          translation=__TRANSLATION__, rotation=__ROTATION__)
report["after"] = depth()
call("save_project", path=__REFUSED__)
"""

WRITE = CALLS + """
report = {}
report["before"] = depth()
report["write"] = call("set_model_transform", identity=__IDENTITY__,
                       translation=__TRANSLATION__, rotation=__ROTATION__)
call("save_project", path=__WRITTEN__)
"""

UNDO = CALLS + """
report = {}
report["before"] = depth()
report["undo"] = call("undo")
report["after"] = depth()
call("save_project", path=__UNDONE__)
"""

REOPEN = CALLS + """
report = {}
report["open"] = call("open_project", path=__WRITTEN__)
call("save_project", path=__REOPENED__)
"""

DOCTORED = CALLS + """
report = {}
report["open"] = call("open_project", path=__DOCTORED__)
report["write"] = call("set_model_transform", identity=__IDENTITY__,
                       translation=__OTHER_TRANSLATION__, rotation=__OTHER_ROTATION__)
call("save_project", path=__KEPT__)
"""


def script_of(text, **paths):
    body = text.replace("__MODEL__", repr(MODEL))
    body = body.replace("__TRANSLATION__", repr(TRANSLATION)).replace("__ROTATION__", repr(ROTATION))
    body = body.replace("__OTHER_TRANSLATION__", repr(OTHER_TRANSLATION))
    body = body.replace("__OTHER_ROTATION__", repr(OTHER_ROTATION))
    body = body.replace("__UNKNOWN__", repr(UNKNOWN_IDENTITY)).replace("__POSITION__", repr(POSITION))
    for name, value in paths.items():
        body = body.replace("__" + name + "__", repr(value))
    return body + "\nprint(" + repr(MARK) + " + json.dumps(report, sort_keys=True))\n"


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def ran(host, text, what):
    answer = run_code(host.port, text)
    if answer.get("status") != "ok":
        raise AssertionError("%s did not run: %s" % (what, fold(json.dumps(answer))))
    for line in (answer.get("stdout") or "").splitlines():
        if line.startswith(MARK):
            return json.loads(line[len(MARK):])
    raise AssertionError("%s printed no reading line: %s" % (what, fold(json.dumps(answer))))


def path_of(name):
    return os.path.join(TMP, name)


def read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path, doc):
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(doc, handle, ensure_ascii=False)
        handle.write("\n")


def the_model(doc):
    return doc["scene"]["models"][0]


def transform_of(doc):
    held = the_model(doc)["transform"]
    return {"translation": held["translation"], "rotation": held["rotation"]}


_ARMS = {}


def the_arm():
    if "run" in _ARMS:
        return _ARMS["run"]
    os.makedirs(TMP, exist_ok=True)
    arm = {}
    host = PortOnAHostWithNoWindow(label="t505-the-transform")
    try:
        arm["build"] = ran(host, script_of(BUILD, BEFORE=path_of("before.json")), "the build arm")
        identity = arm["build"]["identity"]
        arm["refuse"] = ran(host, script_of(REFUSE, REFUSED=path_of("refused.json"), IDENTITY=identity),
                            "the refusal arm")
        arm["write"] = ran(host, script_of(WRITE, WRITTEN=path_of("written.json"), IDENTITY=identity),
                           "the write arm")
        arm["undo"] = ran(host, script_of(UNDO, UNDONE=path_of("undone.json")), "the undo arm")
        arm["reopen"] = ran(host, script_of(REOPEN, WRITTEN=path_of("written.json"),
                                            REOPENED=path_of("reopened.json")), "the reopen arm")
        # 一份还带着别的成员的工程：写变换只换静态那一半，别的成员原样留在文件里。
        doc = read_json(path_of("written.json"))
        the_model(doc)["note"] = "kept"
        the_model(doc)["transform"]["note"] = "kept"
        write_json(path_of("doctored.json"), doc)
        arm["doctored"] = ran(host, script_of(DOCTORED, DOCTORED=path_of("doctored.json"),
                                              KEPT=path_of("kept.json"), IDENTITY=identity),
                              "the doctored arm")
    finally:
        host.close()
    arm["documents"] = dict((name, read_json(path_of(name + ".json")))
                            for name in ("before", "refused", "written", "undone", "reopened", "kept"))
    answer = subprocess.run([MMDM, "--api-json"], capture_output=True, text=True, encoding="utf-8",
                            errors="replace")
    if answer.returncode != 0:
        raise AssertionError("%s --api-json did not run (rc=%d): %s"
                             % (MMDM, answer.returncode, fold(answer.stderr or answer.stdout)))
    arm["table"] = json.loads(answer.stdout)
    _ARMS["run"] = arm
    return arm


def declared(table, name):
    found = [one for one in table["operators"] if one["name"] == name]
    return found[0] if len(found) == 1 else None


def written_problems(arm):
    problems = []
    if (arm["write"]["write"] or {}).get("ok") is not True:
        problems.append("写变换被拒绝了：%r" % (fold(str(arm["write"]["write"])),))
        return problems
    data = arm["write"]["write"].get("data") or {}
    expected = {"identity": arm["build"]["identity"], "translation": TRANSLATION, "rotation": ROTATION}
    if data != expected:
        problems.append("答案里落地的变换是 %r，而写进去的是 %r" % (data, expected))
    held = transform_of(arm["documents"]["written"])
    if held["translation"] != TRANSLATION or held["rotation"] != ROTATION:
        problems.append("存下来的工程里模型站在 %r，而写进去的是 %r"
                        % (held, {"translation": TRANSLATION, "rotation": ROTATION}))
    before = dict(the_model(arm["documents"]["before"]))
    after = dict(the_model(arm["documents"]["written"]))
    before.pop("transform", None)
    after.pop("transform", None)
    if before != after:
        problems.append("写完变换之后模型的其余成员从 %r 变成了 %r：这一次写只换静态那一半" % (before, after))
    return problems


def refusal_problems(arm):
    problems = []
    refusals = arm["refuse"]
    for name, needle in (("nan", "not a finite number"), ("inf", "not a finite number"),
                         ("unknown", "carries the identity"), ("position", "is not a model identity")):
        answer = refusals[name] or {}
        if answer.get("ok") is not False:
            problems.append("%s 被接受了：%r" % (name, fold(str(answer.get("data")))))
        elif needle not in (answer.get("error") or ""):
            problems.append("%s 被拒绝了，但答复里没有说 %r：%r"
                            % (name, needle, fold(str(answer.get("error")))))
    if refusals["after"] != refusals["before"]:
        problems.append("被拒绝之后读数从 %r 变成了 %r：拒绝时一个值都不该写"
                        % (refusals["before"], refusals["after"]))
    if arm["write"]["before"] != arm["refuse"]["before"]:
        problems.append("四次拒绝之后历史从 %r 变成了 %r：一次拒绝不是一个撤销步"
                        % (arm["refuse"]["before"], arm["write"]["before"]))
    held = transform_of(arm["documents"]["refused"])
    if held["translation"] != DEFAULT_TRANSLATION or held["rotation"] != DEFAULT_ROTATION:
        problems.append("被拒绝之后存下来的变换是 %r，而它该还是 %r"
                        % (held, {"translation": DEFAULT_TRANSLATION, "rotation": DEFAULT_ROTATION}))
    return problems


def undo_problems(arm):
    problems = []
    # 一次写是在那一段脚本收尾时压成一格的，所以写之后的历史要下一段脚本开头去读。
    built = arm["refuse"]["before"]
    written = arm["undo"]["before"]
    undone = arm["undo"]["after"]
    if written.get("depth") != (built.get("depth") or 0) + 1:
        problems.append("一次写变换把历史从 %r 带到了 %r，而一个调用只该多一格" % (built, written))
    if written.get("cursor") != (built.get("cursor") or 0) + 1:
        problems.append("写完之后历史游标在 %r，而它该从 %r 往前一步" % (written.get("cursor"), built.get("cursor")))
    if (arm["undo"]["undo"] or {}).get("ok") is not True:
        problems.append("撤销这一步被拒绝了：%r" % (fold(str(arm["undo"]["undo"])),))
        return problems
    if (arm["undo"]["undo"].get("data") or {}).get("label") != "set_model_transform":
        problems.append("撤销退掉的那一步叫 %r，而不是写变换这一次调用"
                        % ((arm["undo"]["undo"].get("data") or {}).get("label"),))
    if undone.get("depth") != written.get("depth") or undone.get("cursor") != built.get("cursor"):
        problems.append("撤销之后历史是 %r，而它该退回到 %r（写之前那一格）" % (undone, built))
    held = transform_of(arm["documents"]["undone"])
    if held["translation"] != DEFAULT_TRANSLATION or held["rotation"] != DEFAULT_ROTATION:
        problems.append("撤销一次之后模型站在 %r，而写之前它是 %r"
                        % (held, {"translation": DEFAULT_TRANSLATION, "rotation": DEFAULT_ROTATION}))
    return problems


def reopen_problems(arm):
    problems = []
    if (arm["reopen"]["open"] or {}).get("ok") is not True:
        problems.append("存下去的工程读不回来：%r" % (fold(str(arm["reopen"]["open"])),))
        return problems
    held = transform_of(arm["documents"]["reopened"])
    if held["translation"] != TRANSLATION or held["rotation"] != ROTATION:
        problems.append("读回来再存下去的变换是 %r，而原文件里是 %r"
                        % (held, {"translation": TRANSLATION, "rotation": ROTATION}))
    return problems


def kept_problems(arm):
    problems = []
    if (arm["doctored"]["write"] or {}).get("ok") is not True:
        problems.append("带着别的成员的工程里写变换被拒绝了：%r" % (fold(str(arm["doctored"]["write"])),))
        return problems
    model = the_model(arm["documents"]["kept"])
    if model.get("note") != "kept" or (model.get("transform") or {}).get("note") != "kept":
        problems.append("写变换之后工程文件里的别的成员丢了：模型段是 %r" % (sorted(model),))
    held = transform_of(arm["documents"]["kept"])
    if held["translation"] != OTHER_TRANSLATION or held["rotation"] != OTHER_ROTATION:
        problems.append("工程里带着别的成员时，写进去的变换是 %r" % (held,))
    return problems


def table_problems(arm):
    problems = []
    table = arm["table"]
    if not SCHEMA.match(str(table.get("schema"))):
        problems.append("算子表的号是 %r，而不是 mmdm.api/<正整数>" % (table.get("schema"),))
    entry = declared(table, "set_model_transform")
    if entry is None:
        problems.append("算子表里没有 set_model_transform")
        return problems
    if entry.get("visible") is not True:
        problems.append("set_model_transform 不是显式条目：%r" % (entry.get("visible"),))
    if entry.get("writes") != ["document"]:
        problems.append("它答应的写是 %r，而它写的只有文档" % (entry.get("writes"),))
    summary = entry.get("summary") or ""
    if "set_model_transform(identity, translation, rotation)" not in summary:
        problems.append("摘要里没有调用形状：%r" % (summary[-120:],))
    params = dict((one["name"], one) for one in entry.get("params") or [])
    if sorted(params) != ["identity", "rotation", "translation"]:
        problems.append("参数是 %r" % (sorted(params),))
    else:
        if params["identity"].get("type") != "text" or params["identity"].get("required") is not True:
            problems.append("identity 那一格是 %r" % (params["identity"],))
        for name in ("translation", "rotation"):
            if params[name].get("type") != "numbers" or params[name].get("required") is not True:
                problems.append("%s 那一格是 %r" % (name, params[name]))
            if not params[name].get("help"):
                problems.append("%s 没有说明：%r" % (name, params[name]))
    fields = [one["name"] for one in (entry.get("data") or {}).get("fields") or []]
    if fields != ["identity", "translation", "rotation"]:
        problems.append("答复的 data 声明成 %r，而它写的是这三个" % (fields,))
    return problems


class TheTransformIsAModelWriteTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.arm = the_arm()

    def test_the_project_file_carries_the_transform_it_was_given(self):
        problems = written_problems(self.arm)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T505] written: %r" % (transform_of(self.arm["documents"]["written"]),))

    def test_a_number_that_is_not_finite_is_refused_and_writes_nothing(self):
        problems = refusal_problems(self.arm)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T505] refused: %r" % (fold(str(self.arm["refuse"]["nan"].get("error")))[:160],))

    def test_one_call_is_one_undo_step(self):
        problems = undo_problems(self.arm)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T505] history: built=%r written=%r undone=%r"
              % (self.arm["refuse"]["before"], self.arm["undo"]["before"], self.arm["undo"]["after"]))

    def test_the_transform_survives_a_save_and_a_reopen(self):
        problems = reopen_problems(self.arm)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T505] reopened: %r" % (transform_of(self.arm["documents"]["reopened"]),))

    def test_the_model_keeps_the_members_the_write_does_not_name(self):
        problems = kept_problems(self.arm)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T505] kept: %r" % (sorted(the_model(self.arm["documents"]["kept"])),))

    def test_the_table_declares_the_operator(self):
        problems = table_problems(self.arm)
        self.assertEqual(problems, [], "\n".join(problems))
        entry = declared(self.arm["table"], "set_model_transform")
        print("[T505] schema=%r params=%r" % (self.arm["table"].get("schema"),
                                              [one["name"] for one in entry["params"]]))


class TheDoctoredReadingsGoRedTest(unittest.TestCase):
    """反证只改判据这一侧的读数。"""

    def setUp(self):
        self.arm = json.loads(json.dumps(the_arm()))
        self.assertEqual(written_problems(self.arm) + refusal_problems(self.arm) + undo_problems(self.arm)
                         + reopen_problems(self.arm) + kept_problems(self.arm) + table_problems(self.arm), [],
                         "the control arm is not green")

    def test_a_transform_that_did_not_land_is_red(self):
        arm = json.loads(json.dumps(self.arm))
        arm["documents"]["written"]["scene"]["models"][0]["transform"]["translation"] = DEFAULT_TRANSLATION
        problems = written_problems(arm)
        self.assertTrue(problems, "存下来的变换还是原点、答案却说写进去了，这条被接受了")
        self.assertIn("站在", " ".join(problems))
        print("[T505] counter-proof (a transform that did not land): %s" % problems[0][:220])

    def test_a_refusal_that_wrote_is_red(self):
        arm = json.loads(json.dumps(self.arm))
        arm["refuse"]["after"]["identity"] = "0" * 64
        problems = refusal_problems(arm)
        self.assertTrue(problems, "被拒绝却改了值的读数被接受了")
        self.assertIn("一个值都不该写", " ".join(problems))
        print("[T505] counter-proof (a refusal that wrote): %s" % problems[0][:220])

    def test_an_undo_that_leaves_the_transform_is_red(self):
        arm = json.loads(json.dumps(self.arm))
        arm["documents"]["undone"]["scene"]["models"][0]["transform"]["translation"] = TRANSLATION
        problems = undo_problems(arm)
        self.assertTrue(problems, "撤销之后变换还在的读数被接受了")
        self.assertIn("撤销一次之后", " ".join(problems))
        print("[T505] counter-proof (an undo that leaves the transform): %s" % problems[0][:220])

    def test_a_write_that_drops_an_unknown_member_is_red(self):
        arm = json.loads(json.dumps(self.arm))
        arm["documents"]["kept"]["scene"]["models"][0].pop("note", None)
        problems = kept_problems(arm)
        self.assertTrue(problems, "写变换丢掉别的成员的读数被接受了")
        self.assertIn("丢了", " ".join(problems))
        print("[T505] counter-proof (an unknown member dropped): %s" % problems[0][:220])

    def test_a_table_that_forgets_a_parameter_is_red(self):
        arm = json.loads(json.dumps(self.arm))
        entry = declared(arm["table"], "set_model_transform")
        entry["params"] = [one for one in entry["params"] if one["name"] != "rotation"]
        problems = table_problems(arm)
        self.assertTrue(problems, "少一个参数的算子表被接受了")
        self.assertIn("参数是", " ".join(problems))
        print("[T505] counter-proof (a parameter forgotten): %s" % problems[0][:220])


if __name__ == "__main__":
    unittest.main(verbosity=2)
