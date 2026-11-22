#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 05：一条写模型变换的算子。读数是存下来的工程文件与算子表本身；撤销步与脚本作用域对应，不与调用对应，所以算子表那一号只判形状。"""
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

SINGLE = CALLS + """
report = {}
report["before"] = depth()
report["write"] = call("set_model_transform", identity=__IDENTITY__,
                       translation=__TRANSLATION__, rotation=__ROTATION__)
call("save_project", path=__WRITTEN__)
"""

SINGLE_UNDO = CALLS + """
report = {}
report["before"] = depth()
report["undo"] = call("undo")
report["after"] = depth()
call("save_project", path=__UNDONE__)
"""

DOUBLE = CALLS + """
report = {}
report["before"] = depth()
report["first"] = call("set_model_transform", identity=__IDENTITY__,
                       translation=__TRANSLATION__, rotation=__ROTATION__)
report["second"] = call("set_model_transform", identity=__IDENTITY__,
                        translation=__OTHER_TRANSLATION__, rotation=__OTHER_ROTATION__)
call("save_project", path=__DOUBLE__)
"""

DOUBLE_UNDO = CALLS + """
report = {}
report["before"] = depth()
report["undo"] = call("undo")
report["after"] = depth()
call("save_project", path=__DOUBLE_UNDONE__)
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
        # 一段作用域里只写一次：收尾的检查点把这一步压成一格。
        arm["single"] = ran(host, script_of(SINGLE, WRITTEN=path_of("written.json"), IDENTITY=identity),
                            "the single-write arm")
        arm["single_undo"] = ran(host, script_of(SINGLE_UNDO, UNDONE=path_of("undone.json")), "the single undo arm")
        # 同一段作用域里连写两次：收尾只压一格，撤销一步回到这段作用域之前。
        arm["double"] = ran(host, script_of(DOUBLE, DOUBLE=path_of("double.json"), IDENTITY=identity),
                            "the double-write arm")
        arm["double_undo"] = ran(host, script_of(DOUBLE_UNDO, DOUBLE_UNDONE=path_of("double-undone.json")),
                                 "the double undo arm")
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
                            for name in ("before", "refused", "written", "undone", "double", "double-undone",
                                         "reopened", "kept"))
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
    if (arm["single"]["write"] or {}).get("ok") is not True:
        problems.append("写变换被拒绝了：%r" % (fold(str(arm["single"]["write"])),))
        return problems
    data = arm["single"]["write"].get("data") or {}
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
    if arm["single"]["before"] != arm["refuse"]["before"]:
        problems.append("四次拒绝之后历史从 %r 变成了 %r：拒绝不动文档，也就不该压出一格"
                        % (arm["refuse"]["before"], arm["single"]["before"]))
    held = transform_of(arm["documents"]["refused"])
    if held["translation"] != DEFAULT_TRANSLATION or held["rotation"] != DEFAULT_ROTATION:
        problems.append("被拒绝之后存下来的变换是 %r，而它该还是 %r"
                        % (held, {"translation": DEFAULT_TRANSLATION, "rotation": DEFAULT_ROTATION}))
    return problems


#: 一段作用域收尾时压的那一格，与撤销那一步的读法：harness 把两段脚本各算一个作用域，所以一段写之后的历史要在下一段开头读。
#  一段作用域收尾时压一格：新的一格落在旧游标之上，历史不比它更长。撤销之后新起的那条尾巴会先丢掉，
#  所以这里判的是「旧游标 + 1 = 新的深度 = 新的游标」，而不是「深度加一」。
def one_step_added(built, after, what):
    problems = []
    wanted = (built.get("cursor") or 0) + 1
    if after.get("cursor") != wanted:
        problems.append("%s：历史游标从 %r 走到了 %r，而这一段作用域该只往前走一格"
                        % (what, built.get("cursor"), after.get("cursor")))
    if after.get("depth") != wanted:
        problems.append("%s：历史从 %r 变成了 %r，而这一段作用域收尾只该压一格（深度该是 %d）"
                        % (what, built, after, wanted))
    return problems


def one_step_taken_back(before, after, label, what):
    problems = []
    if after.get("depth") != before.get("depth"):
        problems.append("%s：撤销之后历史深度是 %r，而它该还是 %r（撤销只挪游标）"
                        % (what, after.get("depth"), before.get("depth")))
    if after.get("cursor") != (before.get("cursor") or 0) - 1:
        problems.append("%s：撤销之后游标在 %r，而它该从 %r 退回一格" % (what, after.get("cursor"),
                                                                 before.get("cursor")))
    if label != "set_model_transform":
        problems.append("%s：撤销退掉的那一格叫 %r，而这一段作用域最后一次写文档的调用是 set_model_transform"
                        % (what, label))
    return problems


def undo_answer(answer):
    return {"ok": (answer or {}).get("ok"), "data": (answer or {}).get("data") or {}}


def single_write_problems(arm):
    problems = []
    built = arm["refuse"]["before"]
    written = arm["single_undo"]["before"]
    undone = arm["single_undo"]["after"]
    problems += one_step_added(built, written, "一段作用域里写一次")
    undo = undo_answer(arm["single_undo"]["undo"])
    if undo["ok"] is not True:
        problems.append("撤销这一步被拒绝了：%r" % (fold(str(arm["single_undo"]["undo"])),))
        return problems
    problems += one_step_taken_back(written, undone, undo["data"].get("label"), "一段作用域里写一次")
    held = transform_of(arm["documents"]["undone"])
    if held["translation"] != DEFAULT_TRANSLATION or held["rotation"] != DEFAULT_ROTATION:
        problems.append("撤销一次之后模型站在 %r，而这段作用域之前它是 %r"
                        % (held, {"translation": DEFAULT_TRANSLATION, "rotation": DEFAULT_ROTATION}))
    return problems


def double_write_problems(arm):
    problems = []
    opened = arm["double"]["before"]
    written = arm["double_undo"]["before"]
    undone = arm["double_undo"]["after"]
    for name in ("first", "second"):
        if (arm["double"][name] or {}).get("ok") is not True:
            problems.append("同一段作用域里的第 %s 次写被拒绝了：%r" % (name, fold(str(arm["double"][name]))))
            return problems
    problems += one_step_added(opened, written, "一段作用域里连写两次")
    landed = transform_of(arm["documents"]["double"])
    if landed["translation"] != OTHER_TRANSLATION or landed["rotation"] != OTHER_ROTATION:
        problems.append("连写两次之后存下来的是 %r，而这段作用域最后写的是 %r"
                        % (landed, {"translation": OTHER_TRANSLATION, "rotation": OTHER_ROTATION}))
    undo = undo_answer(arm["double_undo"]["undo"])
    if undo["ok"] is not True:
        problems.append("撤销这一步被拒绝了：%r" % (fold(str(arm["double_undo"]["undo"])),))
        return problems
    problems += one_step_taken_back(written, undone, undo["data"].get("label"), "一段作用域里连写两次")
    held = transform_of(arm["documents"]["double-undone"])
    if held["translation"] == TRANSLATION and held["rotation"] == ROTATION:
        problems.append("撤销一次之后模型站在这段作用域第一次写的 %r：撤销步与作用域对应，不是每次调用一步"
                        % (held,))
    elif held["translation"] != DEFAULT_TRANSLATION or held["rotation"] != DEFAULT_ROTATION:
        problems.append("撤销一次之后模型站在 %r，而这段作用域之前它是 %r"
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


def all_problems(arm):
    return (written_problems(arm) + refusal_problems(arm) + single_write_problems(arm)
            + double_write_problems(arm) + reopen_problems(arm) + kept_problems(arm) + table_problems(arm))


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

    def test_one_write_in_one_scope_is_one_step(self):
        problems = single_write_problems(self.arm)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T505] one write: before=%r after_scope=%r undone=%r"
              % (self.arm["refuse"]["before"], self.arm["single_undo"]["before"],
                 self.arm["single_undo"]["after"]))

    def test_two_writes_in_one_scope_are_one_step(self):
        problems = double_write_problems(self.arm)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T505] two writes: before=%r after_scope=%r undone=%r landed=%r"
              % (self.arm["double"]["before"], self.arm["double_undo"]["before"],
                 self.arm["double_undo"]["after"], transform_of(self.arm["documents"]["double-undone"])))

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
        self.assertEqual(all_problems(self.arm), [], "the control arm is not green")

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
        problems = single_write_problems(arm)
        self.assertTrue(problems, "撤销之后变换还在的读数被接受了")
        self.assertIn("撤销一次之后", " ".join(problems))
        print("[T505] counter-proof (an undo that leaves the transform): %s" % problems[0][:220])

    def test_two_steps_for_one_scope_is_red(self):
        arm = json.loads(json.dumps(self.arm))
        arm["double_undo"]["before"]["depth"] += 1
        arm["double_undo"]["before"]["cursor"] += 1
        problems = double_write_problems(arm)
        self.assertTrue(problems, "一段作用域连写两次却压了两格的历史被接受了")
        self.assertIn("一格", " ".join(problems))
        print("[T505] counter-proof (two steps for one scope): %s" % problems[0][:220])

    def test_an_undo_that_lands_on_the_first_write_is_red(self):
        arm = json.loads(json.dumps(self.arm))
        held = arm["documents"]["double-undone"]["scene"]["models"][0]["transform"]
        held["translation"] = TRANSLATION
        held["rotation"] = ROTATION
        problems = double_write_problems(arm)
        self.assertTrue(problems, "撤销一步落在这段作用域第一次写的读数被接受了")
        self.assertIn("第一次写", " ".join(problems))
        print("[T505] counter-proof (an undo landing inside the scope): %s" % problems[0][:220])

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
