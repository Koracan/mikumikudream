#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""动作的第五条轨：一个节点挂到另一份模型的某根骨上，记录逐帧持有，空记录解除。

一条记录说「这一帧起，挂到那个号上的那根骨」，一条台阶式持有到下一条，没有记录与第一条记录之前都读作不挂。
一次绑定是一次写、一格撤销；装一份新动作覆盖四条旧轨而不动这一条；存盘读回还是那一条边；五类拒绝各自具名
且一个字节都不写。工程文件的形状变了，旧形状的号被点名拒绝，不被读成另一份。
"""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import product_exe                                                     # noqa: E402
import tmp_root                                                        # noqa: E402

TMP = tmp_root.tmp_dir("t161-the-fifth-track")
MMDM = product_exe.cli()
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
IK_MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")
PENDULUM = os.path.join(FIXTURES, "pendulum-free.pmx")
ARMS = os.path.join(FIXTURES, "arms-without-ik.pmx")
IK_MOTION = os.path.join(FIXTURES, "single-leg-ik.vmd")
MARK = "[T161] "
#: 第五条轨之前的工程文件的号：一份那时写下的工程说这个号，这一版不许把它读成现在的形状。
THE_NUMBER_BEFORE_THIS_TRACK = "d1e56959"
#: 五类拒绝各自该点名的那一件事实。判的是它说了哪一类，不是它怎么措辞。
REFUSAL_NAMES = {
    "self": "itself",
    "ring": "ring",
    "no_target_model": "no model of this scene carries",
    "no_target_bone": "carries no bone named",
    "ik_chain": "IK chain",
    "physics": "physics bone",
}

SCRIPT = r"""
import json
import os
import re
import sys

import mmdm

IK_MODEL, PENDULUM, ARMS, IK_MOTION, WORK = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5]


def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
        return {"ok": True, "data": answer.get("data"), "error": answer.get("error") or ""}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "data": None, "text": str(exc)[:600],
                "error": (held or {}).get("error") if isinstance(held, dict) else None}


def nodes(model, frame=None):
    params = {"model": model}
    if frame is not None:
        params["frame"] = frame
    answer = call("external_parents", **params)
    return answer["data"].get("nodes") if answer["data"] else None


def identity():
    return (call("digest", scope="edit_data")["data"] or {}).get("value")


def depth():
    return (call("state")["data"] or {}).get("undo_depth")


def one(nodes_at, node):
    for row in nodes_at or []:
        if row.get("node") == node:
            return row
    return None


def fresh(*models):
    mmdm.invoke_operator("new_project")
    for path in models:
        call("add_model", path=path)


out = {}

# 一：一条记录持有到下一条，第一条记录之前一帧都不绑；改绑与解除各是一次写。
fresh(IK_MODEL, PENDULUM, ARMS)
out["bind"] = call("external_parent", model="#3", node="センター", frame=10, target_model="#1",
                   target_bone="左足首")
out["holds"] = {str(frame): nodes("#3", frame) for frame in (0, 9, 10, 41)}
out["rebind"] = call("external_parent", model="#3", node="センター", frame=20, target_model="#2",
                     target_bone="支点")
out["after_rebind"] = {str(frame): nodes("#3", frame) for frame in (19, 20)}
out["unbind"] = call("external_parent", model="#3", node="センター", frame=30)
out["after_unbind"] = {str(frame): nodes("#3", frame) for frame in (29, 30)}
# 允许的绑定点：非骨控制器与 IK 骨（自身是那条链的目标）。
out["controller"] = call("external_parent", model="#3", node="left_arm_ik", frame=0, target_model="#1",
                         target_bone="左足首")
out["ik_goal"] = call("external_parent", model="#3", node="左足ＩＫ", frame=0, target_model="#2",
                      target_bone="支点")
out["three_nodes"] = nodes("#3", 0)

# 二：一次绑定是一格撤销。脚本里的格子由 push_checkpoint 落下。
fresh(IK_MODEL, PENDULUM)
call("push_checkpoint", label="nothing bound yet")
out["undo_first"] = call("external_parent", model="#1", node="全ての親", frame=5, target_model="#2",
                         target_bone="支点")
call("push_checkpoint", label="bound to 支点")
out["undo_second"] = call("external_parent", model="#1", node="全ての親", frame=9, target_model="#2",
                          target_bone="先端")
call("push_checkpoint", label="bound to 先端")
out["before_undo"] = nodes("#1", 9)
out["undo_once"] = call("undo")
out["after_one_undo"] = nodes("#1", 9)
out["undo_twice"] = call("undo")
out["after_two_undos"] = nodes("#1", 9)
out["redo"] = call("redo")
out["after_redo"] = nodes("#1", 9)

# 三：存盘读回还是那一条边；第五条轨之前的号被点名拒绝，读成不另一份。
fresh(IK_MODEL, PENDULUM)
call("external_parent", model="#1", node="全ての親", frame=7, target_model="#2", target_bone="支点")
path = os.path.join(WORK, "the-binding.mmdmproj")
out["save"] = call("save_project", path=path, encoding="text")
mmdm.invoke_operator("new_project")
out["open"] = call("open_project", path=path)
out["after_open"] = {str(frame): nodes("#1", frame) for frame in (6, 7)}
with open(path, encoding="utf-8", newline="") as handle:
    written = handle.read()
out["format"] = re.search(r'"format": "([0-9a-f]{8})"', written).group(1)
out["written_bytes"] = len(written.encode("utf-8"))
kept_before = identity()
old = os.path.join(WORK, "the-old-shape.mmdmproj")
with open(old, "w", encoding="utf-8", newline="\n") as handle:
    handle.write(written.replace('"format": "%s"' % out["format"], '"format": "%s"' % sys.argv[6]))
out["open_old"] = call("open_project", path=old)
out["kept_the_open_project"] = identity() == kept_before

# 四：装一份新动作，四条旧轨被覆盖，第五条轨不动。
fresh(IK_MODEL, PENDULUM)
call("select_row", row="model:0")
out["key_frames_before"] = (call("row_model")["data"] or {}).get("rows")
call("external_parent", model="#1", node="全ての親", frame=3, target_model="#2", target_bone="支点")
out["open_motion"] = call("open_motion", path=IK_MOTION)
out["key_frames_after"] = (call("row_model")["data"] or {}).get("rows")
out["after_new_action"] = nodes("#1", 3)

# 五：五类拒绝各自具名，且一个字节都没写。
fresh(IK_MODEL, PENDULUM)
call("external_parent", model="#1", node="全ての親", frame=0, target_model="#2", target_bone="支点")
REFUSED = {
    "self": dict(model="#1", node="全ての親", frame=0, target_model="#1", target_bone="全ての親"),
    "ring": dict(model="#2", node="全ての親", frame=0, target_model="#1", target_bone="左足首"),
    "no_target_model": dict(model="#1", node="全ての親", frame=0, target_model="#9", target_bone="左足首"),
    "no_target_bone": dict(model="#1", node="全ての親", frame=0, target_model="#2", target_bone="nope"),
    "ik_chain": dict(model="#1", node="左足", frame=0, target_model="#2", target_bone="支点"),
    "physics": dict(model="#2", node="棒", frame=0, target_model="#1", target_bone="左足首"),
}
out["refusals"] = {}
for name, params in REFUSED.items():
    before = identity()
    out["refusals"][name] = {"answer": call("external_parent", **params), "identity": identity(),
                             "kept": identity() == before, "nodes": nodes("#1", 0)}
out["records_after_refusals"] = nodes("#1", 0)

# 同一份模型里的另一根骨也是目标：不成环的那一条边照收。
out["same_model_lands"] = call("external_parent", model="#1", node="左つま先", frame=0, target_model="#1",
                               target_bone="全ての親")
out["same_model_nodes"] = nodes("#1", 0)

# 六：目标不在了，那一段读作死，而不是读作没绑过。
fresh(IK_MODEL, PENDULUM)
call("external_parent", model="#1", node="全ての親", frame=0, target_model="#2", target_bone="支点")
out["before_delete"] = nodes("#1", 0)
out["delete"] = call("delete_model", model="#2")
out["after_delete"] = nodes("#1", 0)

print("%s%s" % (sys.argv[7], json.dumps(out, ensure_ascii=False, sort_keys=True)))
"""


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


_RUN = {}


def the_read():
    if "run" in _RUN:
        return _RUN["run"]
    if not os.path.isfile(MMDM):
        raise AssertionError("no executable at %s: mise run build first" % MMDM)
    if os.path.isdir(TMP):
        shutil.rmtree(TMP)
    work = os.path.join(TMP, "work")
    os.makedirs(work)
    script = os.path.join(TMP, "the-fifth-track.py")
    with open(script, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(SCRIPT)
    done = subprocess.run([MMDM, "python", script, "--", IK_MODEL, PENDULUM, ARMS, IK_MOTION, work,
                           THE_NUMBER_BEFORE_THIS_TRACK, MARK],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    if done.returncode != 0:
        raise AssertionError("the script did not run (rc=%d): %s"
                             % (done.returncode, fold((done.stdout or "") + (done.stderr or ""))))
    report = None
    for line in (done.stdout or "").splitlines():
        if line.startswith(MARK):
            report = json.loads(line[len(MARK):])
    if report is None:
        raise AssertionError("the script printed no reading line: %s"
                             % fold((done.stdout or "") + (done.stderr or "")))
    _RUN["run"] = report
    return report


def answer_problems(read, names):
    problems = []
    for name in names:
        answer = read[name]
        if answer.get("ok") is not True:
            problems.append("%s did not run: %s" % (name, fold(str(answer.get("text") or answer.get("error")))))
    return problems


class TheFifthTrackHoldsABindingTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.read = the_read()

    def test_a_record_holds_until_the_next_one_and_nothing_before_the_first(self):
        problems = answer_problems(self.read, ("bind", "rebind", "unbind", "controller", "ik_goal"))
        holds = self.read["holds"]
        early = [row for frame in ("0", "9") for row in holds[frame] or [] if row.get("bound")]
        if early:
            problems.append("the node reads bound before its first record: %r" % (early,))
        for frame in ("10", "41"):
            row = (holds[frame] or [None])[0]
            if not row or not row.get("bound") or row.get("target_model") != "#1" \
                    or row.get("target_bone") != "左足首":
                problems.append("at frame %s the node reads %r, while a record there says it hangs on #1 左足首"
                                % (frame, row))
        rebound = (self.read["after_rebind"]["19"] or [None])[0]
        if not rebound or rebound.get("target_model") != "#1":
            problems.append("frame 19 reads %r after a rebind at 20: a record only says from its own frame"
                            % (rebound,))
        if (self.read["after_rebind"]["20"] or [{}])[0].get("target_bone") != "支点":
            problems.append("frame 20 does not read the record the rebind wrote: %r"
                            % (self.read["after_rebind"]["20"],))
        if (self.read["after_unbind"]["29"] or [{}])[0].get("bound") is not True:
            problems.append("frame 29 stopped hanging, while the record that ends the binding starts at 30")
        if (self.read["after_unbind"]["30"] or [{}])[0].get("bound") is not False:
            problems.append("frame 30 still hangs, while the record there names no target")
        rows = {row.get("node"): row for row in self.read["three_nodes"] or []}
        if not rows.get("センター") or rows["センター"].get("records") != [10, 20, 30]:
            problems.append("the node's records read %r, while the three writes stand at 10, 20 and 30"
                            % (rows.get("センター", {}).get("records"),))
        for name in ("left_arm_ik", "左足ＩＫ"):
            if not rows.get(name) or not rows[name].get("bound"):
                problems.append("%r could not be bound, while its own local is written by nobody else" % (name,))
        self.assertEqual(problems, [], "\n".join(problems))
        print("%sbound at 10 and 41, not at 0 and 9, rebound at 20, unbound at 30" % MARK)

    def test_one_binding_is_one_undo_cell(self):
        problems = answer_problems(self.read, ("undo_first", "undo_second"))
        if not self.read["undo_once"].get("ok") or not self.read["undo_twice"].get("ok"):
            problems.append("an undo over two bindings was refused: %r / %r"
                            % (self.read["undo_once"], self.read["undo_twice"]))
        elif not self.read["redo"].get("ok"):
            problems.append("the redo over them was refused: %r" % (self.read["redo"],))
        if (self.read["before_undo"] or [{}])[0].get("target_bone") != "先端":
            problems.append("the second binding did not land: %r" % (self.read["before_undo"],))
        if (self.read["after_one_undo"] or [{}])[0].get("target_bone") != "支点":
            problems.append("one undo landed on %r, while one binding is one cell"
                            % (self.read["after_one_undo"],))
        if self.read["after_two_undos"]:
            problems.append("two undos left %r behind, while the first binding was the second cell"
                            % (self.read["after_two_undos"],))
        if (self.read["after_redo"] or [{}])[0].get("target_bone") != "支点":
            problems.append("the redo landed on %r, not on the first binding" % (self.read["after_redo"],))
        self.assertEqual(problems, [], "\n".join(problems))
        print("%sundo goes binding by binding: 先端 -> 支点 -> nothing" % MARK)

    def test_the_binding_survives_a_save_and_an_open(self):
        problems = answer_problems(self.read, ("save", "open"))
        opened = self.read["after_open"]
        if (opened["6"] or [{}])[0].get("bound"):
            problems.append("the frame before the record reads bound after the open: %r" % (opened["6"],))
        row = (opened["7"] or [None])[0]
        if not row or row.get("target_model") != "#2" or row.get("target_bone") != "支点" \
                or row.get("alive") is not True:
            problems.append("the record read back as %r, while it was written to hang on #2 支点" % (row,))
        self.assertEqual(problems, [], "\n".join(problems))
        print("%sthe binding of %d bytes of project came back" % (MARK, self.read["written_bytes"]))

    def test_the_shape_before_this_track_is_refused_by_its_number(self):
        refused = self.read["open_old"]
        problems = []
        if refused.get("ok"):
            problems.append("a project of the shape before this track was opened, read as another shape")
        text = str(refused.get("error") or refused.get("text") or "")
        if "format" not in text:
            problems.append("the refusal names no format: %s" % fold(text))
        for number in (THE_NUMBER_BEFORE_THIS_TRACK, self.read["format"]):
            if number not in text:
                problems.append("the refusal does not name %r: %s" % (number, fold(text)))
        if not self.read["kept_the_open_project"]:
            problems.append("refusing it moved the project that stood open")
        self.assertEqual(problems, [], "\n".join(problems))
        print("%s%s is refused by %s, and the open project is kept"
              % (MARK, THE_NUMBER_BEFORE_THIS_TRACK, self.read["format"]))

    def test_a_new_action_replaces_the_four_old_tracks_and_leaves_the_fifth(self):
        problems = answer_problems(self.read, ("open_motion",))
        if not self.read["open_motion"].get("data", {}).get("bone_keys"):
            problems.append("the action this call opened carries no bone key: %r" % (self.read["open_motion"],))

        def keyed(rows):
            found = {}
            for row in rows or []:
                if row.get("kind") == "bone" and row.get("key_frames"):
                    found[row.get("name")] = row["key_frames"]
            return found

        before = keyed(self.read["key_frames_before"])
        after = keyed(self.read["key_frames_after"])
        if before:
            problems.append("the model carried bone keys before the open: this criterion has nothing replaced (%r)"
                            % (before,))
        if not after:
            problems.append("the four old tracks still carry nothing after the open: nothing replaced them")
        row = (self.read["after_new_action"] or [None])[0]
        if not row or not row.get("bound") or row.get("target_model") != "#2":
            problems.append("the binding read %r after a new action, while a file carries no binding" % (row,))
        self.assertEqual(problems, [], "\n".join(problems))
        print("%sthe bones %r carry the file's keys and the binding stood" % (MARK, sorted(after)))

    def test_each_refusal_is_named_and_writes_nothing(self):
        refusals = self.read["refusals"]
        problems = []
        messages = {}
        for name, wanted in REFUSAL_NAMES.items():
            entry = refusals.get(name) or {}
            answer = entry.get("answer") or {}
            if answer.get("ok"):
                problems.append("%s was accepted" % name)
                continue
            text = str(answer.get("error") or answer.get("text") or "")
            messages[name] = text
            if wanted not in text:
                problems.append("%s is refused without naming %r: %s" % (name, wanted, fold(text)))
            if not entry.get("kept"):
                problems.append("%s moved the edit data, while a refusal writes nothing" % name)
            if entry.get("nodes") != self.read["records_after_refusals"]:
                problems.append("%s changed what the track reads" % name)
        two = [(one, other) for one in messages for other in messages if one < other]
        same = [pair for pair in two if messages[pair[0]] == messages[pair[1]]]
        if same:
            problems.append("these refusals say the same thing: %r" % (same,))
        self.assertEqual(problems, [], "\n".join(problems))
        for name in sorted(messages):
            print("%s%-16s %s" % (MARK, name, fold(messages[name], 160)))

    def test_a_target_in_the_node_own_model_lands(self):
        entry = self.read["same_model_lands"] or {}
        self.assertTrue(entry.get("ok"), "绑到同一份模型里的另一根骨被拒了: %s"
                        % fold(str(entry.get("text") or entry.get("error"))))
        row = None
        for one in self.read["same_model_nodes"] or []:
            if one.get("node") == "左つま先":
                row = one
                break
        self.assertIsNotNone(row, "那条轨上没有这根节点的记录: %s" % fold(str(self.read["same_model_nodes"])))
        self.assertTrue(row.get("bound"), "同一份模型里的目标没读成绑着: %r" % (row,))
        self.assertEqual(row.get("target_model"), "#1", "目标读成了另一份模型: %r" % (row,))
        self.assertEqual(row.get("target_bone"), "全ての親", "目标读成了另一根骨: %r" % (row,))
        print("%sa node hangs on a bone of its own model" % MARK)

    def test_a_target_that_is_gone_reads_as_dead(self):
        problems = answer_problems(self.read, ("delete",))
        if not (self.read["before_delete"] or [{}])[0].get("alive"):
            problems.append("the target did not read alive before it was deleted: %r"
                            % (self.read["before_delete"],))
        row = (self.read["after_delete"] or [None])[0]
        if not row:
            problems.append("the track lost its record when the target model was deleted")
        elif not row.get("bound") or row.get("alive") is not False:
            problems.append("the record reads %r after its target was deleted, while a dead record is still a"
                            " record" % (row,))
        self.assertEqual(problems, [], "\n".join(problems))
        print("%sa binding whose model was deleted still reads bound, and dead" % MARK)


if __name__ == "__main__":
    unittest.main(verbosity=2)
