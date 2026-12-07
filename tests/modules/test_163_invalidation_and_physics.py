#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""失效与物理：绑定的两侧都进世界的那把键，两个预览与预滚那条路上这条边同样生效。

一个夹具、一份父模型、一份子模型。子模型的 root 上坐着一个刚体，所以世界读得到它；父模型的 move_child 是那份
模型自己的物理够不到的一根骨（它下面没有刚体），于是「子模型挂到 move_child 上」这件事只能靠这把键里跨模型的那
一行才看得见。四条主张：改一次绑定世界就重建，且重建出来的姿态与同一个场景把世界从头再走一趟时那份逐字节相同
（物理不再读上一份姿态）；父模型那一侧写一条键也让子模型的世界重建；两个预览在同一帧上让这条边给出同一个答案；
起始帧抬高之后预滚那几帧按同一条边播种。
"""
import copy
import json
import os
import shutil
import subprocess
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import fixture_bytes                                                # noqa: E402
import product_exe                                                  # noqa: E402
import tmp_root                                                     # noqa: E402

TMP = tmp_root.tmp_dir("t163-invalidation-and-physics")
MMDM = product_exe.cli()
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
HOST = os.path.join(FIXTURES, "append-physics-host.pmx")
MARK = "[T163] "
FRAME = 0
#: 子模型挂在父模型的那一根骨与另一根骨：两根都是父模型自己的物理够不到的。
PARENT_TARGET = "move_child"
OTHER_TARGET = "rotate_child"
#: 子模型的被绑节点，以及世界写回的那一根骨（它的刚体是 PhysicsAndBone）。
CHILD_NODE = "root"
CHILD_WRITTEN = "host"
FAR = [10.0, 0.0, 0.0]
NEAR = [9.0, 0.0, 0.0]
LATER = [-4.0, 0.0, 0.0]
CONTROL_AT = [7.0, 0.0, 0.0]
PREVIEW_FRAME = 10
START_FRAME = 10

SCRIPT = r"""
import json
import os
import sys

import mmdm

HOST, WORK, MARK = sys.argv[1], sys.argv[2], sys.argv[3]
CHILD_NODE, PARENT_TARGET, OTHER_TARGET = "root", "move_child", "rotate_child"
FAR, NEAR, LATER, CONTROL_AT = [10.0, 0.0, 0.0], [9.0, 0.0, 0.0], [-4.0, 0.0, 0.0], [7.0, 0.0, 0.0]


def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
        return {"ok": True, "data": answer.get("data"), "error": answer.get("error") or ""}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "data": None, "text": str(exc)[:600],
                "error": (held or {}).get("error") if isinstance(held, dict) else None}


def fresh():
    call("new_project")
    call("add_model", path=HOST)
    call("add_model", path=HOST)


def bind(target):
    return call("external_parent", model="#1", node=CHILD_NODE, frame=0, target_model="#2",
                target_bone=target)


def key(bone, at, frame=0):
    return call("motion_set_key", model="#2", name=bone, frame=frame, translation=list(at))


def worlds(row, tag):
    call("select_row", row=row)
    path = os.path.join(WORK, "bones-%s.jsonl" % tag)
    if os.path.isfile(path):
        os.remove(path)
    call("dump_bones", output=path)
    found = {}
    if not os.path.isfile(path):
        return {"ok": False, "bones": found}
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            one = json.loads(line)
            found[one["bone"]] = one["m"]
    return {"ok": True, "bones": found}


def pose(tag):
    return {"child": worlds("model:0", tag + "-child"), "parent": worlds("model:1", tag + "-parent")}


def diag():
    return call("world_diagnostics")


def rebuilt_world(tag):
    # 同一个场景、同一帧，让世界从头再走一趟：先离开这一帧，再回来，走的就是从起始帧重建的那条路。
    call("set_frame", frame=1)
    return call("set_frame", frame=0)


out = {}

# 一：一条绑定换成另一条。世界重建；重建出来的姿态与同一个场景把世界从头再走一趟时那份逐字节相同。
fresh()
out["rebind_first"] = bind(PARENT_TARGET)
call("set_frame", frame=0)
out["rebind_before"] = diag()
out["rebind_second"] = bind(OTHER_TARGET)
out["rebind_read"] = call("set_frame", frame=0)
out["rebind_after"] = diag()
out["rebind_changed"] = pose("rebind-changed")
out["rebind_rebuilt_read"] = rebuilt_world("rebind")
out["rebind_rebuilt"] = pose("rebind-rebuilt")

# 二：父模型那一侧的一条键落在子模型挂的那根骨上：世界重建，姿态同样与从头再走一趟的那份相同。
fresh()
out["key_bind"] = bind(PARENT_TARGET)
call("set_frame", frame=0)
out["key_before_diag"] = diag()
out["key_before"] = pose("key-before")
out["key_write"] = key(PARENT_TARGET, FAR)
out["key_read"] = call("set_frame", frame=0)
out["key_after_diag"] = diag()
out["key_after"] = pose("key-after")
out["key_rebuilt_read"] = rebuilt_world("key")
out["key_rebuilt"] = pose("key-rebuilt")

# 三：反证那一侧。同一份场景、同一条绑定，键落在父模型另一根骨上：两份世界都不读它，世界一次也不重建。
fresh()
out["control_bind"] = bind(PARENT_TARGET)
call("set_frame", frame=0)
out["control_before_diag"] = diag()
out["control_before"] = pose("control-before")
out["control_write"] = key(OTHER_TARGET, CONTROL_AT)
out["control_read"] = call("set_frame", frame=0)
out["control_after_diag"] = diag()
out["control_after"] = pose("control-after")

# 四：两个预览。各自从零起一个世界，在同一帧上这条边给出同一个答案；绑定换掉之后，写回的那根骨跟着新目标走。
out["preview"] = {}
for preview in ("export", "real-time"):
    fresh()
    out["preview"][preview + "-bind"] = bind(PARENT_TARGET)
    out["preview"][preview + "-key0"] = key(PARENT_TARGET, FAR, 0)
    out["preview"][preview + "-key20"] = key(PARENT_TARGET, LATER, 20)
    out["preview"][preview + "-show"] = call("set_preview", name=preview)
    out["preview"][preview + "-read"] = call("set_frame", frame=10)
    out["preview"][preview + "-one"] = pose("preview-%s-one" % preview)
    out["preview"][preview + "-rebind"] = bind(OTHER_TARGET)
    out["preview"][preview + "-read2"] = call("set_frame", frame=10)
    out["preview"][preview + "-two"] = pose("preview-%s-two" % preview)

# 五：起始帧。绑定记录在起始帧之前，起始帧抬高之后它照样持有；预滚那几帧按它的姿态播种刚体。
def start_frame_scene(bound, tag):
    fresh()
    key(PARENT_TARGET, NEAR, 0)
    key(PARENT_TARGET, LATER, 20)
    if bound:
        bind(PARENT_TARGET)
    call("set_start_frame", frame=10)
    out[tag + "-read"] = call("set_frame", frame=10)
    out[tag] = pose(tag)


start_frame_scene(True, "start-bound")
start_frame_scene(False, "start-free")

print("%s%s" % (MARK, json.dumps(out, ensure_ascii=False, sort_keys=True)))
"""


def fold(text, limit=900):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def place(matrix):
    return [matrix[3], matrix[7], matrix[11]]


_RUN = {}


def the_read():
    if "run" in _RUN:
        return _RUN["run"]
    missing = [path for path in (MMDM, HOST) if not os.path.isfile(path)]
    if missing:
        raise AssertionError("this criterion cannot run: %r are not there (looked for the executable at %s and the"
                             " fixture in %s; mise run build makes the first one)" % (missing, MMDM, FIXTURES))
    if os.path.isdir(TMP):
        shutil.rmtree(TMP)
    work = os.path.join(TMP, "work")
    os.makedirs(work)
    script = os.path.join(TMP, "invalidation-and-physics.py")
    with open(script, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(SCRIPT)
    done = subprocess.run([MMDM, "python", script, "--", HOST, work, MARK],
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


def refused(read, name):
    answer = read[name]
    if not isinstance(answer, dict) or answer.get("ok") is not True:
        return "%s did not run: %s" % (name, fold(str((answer or {}).get("text") or (answer or {}).get("error"))))
    return None


def bone_of(read, group, model, bone):
    held = read[group][model]
    if not held.get("ok"):
        return None, "%s %s carries no pose: %s" % (group, model, held.get("bones"))
    found = held["bones"].get(bone)
    if found is None:
        return None, "%s %s carries no bone named %r" % (group, model, bone)
    return found, None


def builds(read, name):
    return ((read[name].get("data") or {}).get("world_builds", 0))


def rebind_problems(read):
    """一条绑定换成另一条：世界重建，且重建出来的姿态是把世界从头再走一趟时那份姿态。"""
    problems = [line for line in (refused(read, "rebind_first"), refused(read, "rebind_second"),
                                  refused(read, "rebind_read"), refused(read, "rebind_rebuilt_read")) if line]
    if problems:
        return problems
    rebuilt = builds(read, "rebind_after") - builds(read, "rebind_before")
    if rebuilt <= 0:
        problems.append("changing the binding from %r to %r rebuilt the world %d time(s): a record that says where"
                        " the node stands is not in the key the world is addressed by"
                        % (PARENT_TARGET, OTHER_TARGET, rebuilt))
    changed = read["rebind_changed"]["child"]["bones"]
    rebuilt_pose = read["rebind_rebuilt"]["child"]["bones"]
    if changed != rebuilt_pose:
        moved = [bone for bone in rebuilt_pose if changed.get(bone) != rebuilt_pose.get(bone)]
        problems.append("after the binding moved, the child's pose is not the pose the same scene hands out when its"
                        " world walks from the start frame again (bones that differ: %r): the world kept something of"
                        " the other binding" % moved[:6])
    root, why = bone_of(read, "rebind_changed", "child", CHILD_NODE)
    target, why2 = bone_of(read, "rebind_changed", "parent", OTHER_TARGET)
    problems.extend([line for line in (why, why2) if line])
    if root is not None and target is not None and root != target:
        problems.append("after the binding moved, the child's %r reads %r while %r reads %r: the node stands where"
                        " the record says it stands" % (CHILD_NODE, place(root), OTHER_TARGET, place(target)))
    return problems


def parent_side_problems(read):
    """父模型那一侧的一条键：它落在子模型挂的那根骨上，世界因此重建，姿态同样与从头再走一趟的那份相同。"""
    problems = [line for line in (refused(read, "key_bind"), refused(read, "key_write"), refused(read, "key_read"),
                                  refused(read, "key_rebuilt_read")) if line]
    if problems:
        return problems
    rebuilt = builds(read, "key_after_diag") - builds(read, "key_before_diag")
    if rebuilt <= 0:
        problems.append("a key on %r, the bone the child hangs on, rebuilt the world %d time(s): the side of the edge"
                        " that model carries is not in the key" % (PARENT_TARGET, rebuilt))
    if read["key_before"]["child"]["bones"] == read["key_after"]["child"]["bones"]:
        problems.append("the key on %r moved the child's pose nowhere: this arm has nothing to follow"
                        % (PARENT_TARGET,))
    if read["key_after"]["child"]["bones"] != read["key_rebuilt"]["child"]["bones"]:
        moved = [bone for bone in read["key_rebuilt"]["child"]["bones"]
                 if read["key_after"]["child"]["bones"].get(bone) != read["key_rebuilt"]["child"]["bones"].get(bone)]
        problems.append("after the key was written the child's pose is not the pose the same scene hands out when its"
                        " world walks from the start frame again (bones that differ: %r): the physics read the pose of"
                        " the frame before the key" % moved[:6])
    root, why = bone_of(read, "key_after", "child", CHILD_NODE)
    target, why2 = bone_of(read, "key_after", "parent", PARENT_TARGET)
    problems.extend([line for line in (why, why2) if line])
    if root is not None and target is not None and root != target:
        problems.append("the child's %r reads %r while the bone its record names reads %r: the world was rebuilt from"
                        " the key and the node still stands on it" % (CHILD_NODE, place(root), place(target)))
    return problems


def control_problems(read):
    """反证那一侧：一条两份世界都不读的键不该重建世界。"""
    problems = [line for line in (refused(read, "control_bind"), refused(read, "control_write"),
                                  refused(read, "control_read")) if line]
    if problems:
        return problems
    rebuilt = builds(read, "control_after_diag") - builds(read, "control_before_diag")
    if rebuilt != 0:
        problems.append("a key on %r, a bone neither world reads, rebuilt the world %d time(s): the projection is"
                        " wider than the two sides of the edge" % (OTHER_TARGET, rebuilt))
    if read["control_after"]["child"]["bones"] != read["control_before"]["child"]["bones"]:
        problems.append("the child's pose moved under a key on %r, a bone its record does not name" % (OTHER_TARGET,))
    return problems


def preview_problems(read):
    """两个预览在同一帧上对同一条边给出同一个答案。"""
    problems = []
    for preview in ("export", "real-time"):
        held = read["preview"]
        for name in ("bind", "key0", "key20", "show", "read", "rebind", "read2"):
            answer = held[preview + "-" + name]
            if not isinstance(answer, dict) or answer.get("ok") is not True:
                problems.append("the %s preview's %s did not run: %s"
                                % (preview, name, fold(str((answer or {}).get("text") or ""))))
        if problems:
            return problems
    for preview in ("export", "real-time"):
        held = read["preview"]
        for group, target in (("one", PARENT_TARGET), ("two", OTHER_TARGET)):
            root = (held[preview + "-" + group]["child"]["bones"] or {}).get(CHILD_NODE)
            bone = (held[preview + "-" + group]["parent"]["bones"] or {}).get(target)
            if root is None or bone is None:
                problems.append("the %s preview at frame %d carries no pose of %r or of %r"
                                % (preview, PREVIEW_FRAME, CHILD_NODE, target))
            elif root != bone:
                problems.append("in the %s preview the child's %r reads %r while %r reads %r: the two previews walk the"
                                " world the same way on the same frame"
                                % (preview, CHILD_NODE, place(root), target, place(bone)))
        written_one = (held[preview + "-one"]["child"]["bones"] or {}).get(CHILD_WRITTEN)
        written_two = (held[preview + "-two"]["child"]["bones"] or {}).get(CHILD_WRITTEN)
        if written_one is not None and written_two is not None and written_one == written_two:
            problems.append("in the %s preview the bone the world writes back (%r) reads %r under both bindings: the"
                            " write-back side does not follow the edge" % (preview, CHILD_WRITTEN, place(written_one)))
    return problems


def start_frame_problems(read):
    """起始帧抬高之后，起始帧之前的那条记录照样持有，预滚按它播种刚体。"""
    problems = [line for line in (refused(read, "start-bound-read"), refused(read, "start-free-read")) if line]
    if problems:
        return problems
    root, why = bone_of(read, "start-bound", "child", CHILD_NODE)
    target, why2 = bone_of(read, "start-bound", "parent", PARENT_TARGET)
    problems.extend([line for line in (why, why2) if line])
    if root is not None and target is not None and root != target:
        problems.append("at the start frame %d the child's %r reads %r while the bone its record of frame %d names"
                        " reads %r: a record holds past the start frame" % (START_FRAME, CHILD_NODE, place(root),
                                                                            FRAME, place(target)))
    bound, why3 = bone_of(read, "start-bound", "child", CHILD_WRITTEN)
    free, why4 = bone_of(read, "start-free", "child", CHILD_WRITTEN)
    problems.extend([line for line in (why3, why4) if line])
    if bound is not None and free is not None and bound == free:
        problems.append("the bone the world writes back (%r) reads %r both with and without the binding: the pre-roll"
                        " seeded it from the pose the model stands in on its own" % (CHILD_WRITTEN, place(bound)))
    return problems


def the_fixture():
    """这份夹具自己的骨头话说清了这四条判据站在什么上。"""
    parsed = fixture_bytes.pmx(fixture_bytes.read_bytes(HOST))
    parents = dict((number, bone["parent"]) for number, bone in enumerate(parsed["bones"]))
    reach = set()
    for body in parsed["rigid_bodies"]:
        walk = body["bone"]
        while 0 <= walk < len(parsed["bones"]):
            reach.add(walk)
            walk = parents[walk]
    return {"reach": reach, "indices": dict((bone["name"], bone["index"]) for bone in parsed["bones"])}


class InvalidationAndPhysicsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.read = the_read()

    def test_a_binding_that_moves_rebuilds_the_world_and_the_physics_reads_the_new_one(self):
        problems = rebind_problems(self.read)
        self.assertEqual(problems, [], "\n".join(problems))
        print("%schanging the binding rebuilt the world %d time(s) and the rebuilt pose is the pose the same scene"
              " hands out when its world walks from the start frame again"
              % (MARK, builds(self.read, "rebind_after") - builds(self.read, "rebind_before")))

    def test_a_key_on_the_side_the_parent_carries_rebuilds_the_childs_world(self):
        problems = parent_side_problems(self.read)
        self.assertEqual(problems, [], "\n".join(problems))
        print("%sa key on %r, which no body of the parent's own world reaches, rebuilt the child's world %d time(s)"
              " and the world read the pose that key makes"
              % (MARK, PARENT_TARGET, builds(self.read, "key_after_diag") - builds(self.read, "key_before_diag")))

    def test_a_key_the_two_worlds_do_not_read_rebuilds_nothing(self):
        problems = control_problems(self.read)
        self.assertEqual(problems, [], "\n".join(problems))
        print("%sa key on %r, which neither world reads, rebuilt the world %d time(s) and moved the child nowhere"
              % (MARK, OTHER_TARGET, builds(self.read, "control_after_diag") - builds(self.read, "control_before_diag")))

    def test_the_two_previews_answer_the_same_edge_on_the_same_frame(self):
        problems = preview_problems(self.read)
        self.assertEqual(problems, [], "\n".join(problems))
        print("%sin both previews, at frame %d, the child's %r is the bone its record names and the bone the world"
              " writes back follows it" % (MARK, PREVIEW_FRAME, CHILD_NODE))

    def test_the_binding_holds_across_the_start_frame_and_seeds_the_pre_roll(self):
        problems = start_frame_problems(self.read)
        self.assertEqual(problems, [], "\n".join(problems))
        print("%sat the start frame %d the record of frame %d still holds and the pre-roll seeded the world from it"
              % (MARK, START_FRAME, FRAME))

    def test_the_fixture_carries_the_two_sides_this_criterion_stands_on(self):
        facts = the_fixture()
        problems = []
        if facts["indices"].get(CHILD_NODE, -1) not in facts["reach"]:
            problems.append("no rigid body of %s reaches %r, so the world does not read the node this criterion binds"
                            % (os.path.basename(HOST), CHILD_NODE))
        for name in (PARENT_TARGET, OTHER_TARGET):
            if facts["indices"].get(name, -2) in facts["reach"]:
                problems.append("%r is a bone the parent's own world reads: a key on it is not the other side of an"
                                " edge" % (name,))
        self.assertEqual(problems, [], "\n".join(problems))
        print("%s%s: %r sits on a rigid body the world reads, %r and %r are out of its reach"
              % (MARK, os.path.basename(HOST), CHILD_NODE, PARENT_TARGET, OTHER_TARGET))


class TheDoctoredReadingsGoRedTest(unittest.TestCase):
    """反证只改判据这一侧的读数：世界没重建、或者物理读的还是上一份姿态，这两条都要红。"""

    def setUp(self):
        self.read = copy.deepcopy(the_read())
        self.assertEqual(rebind_problems(self.read), [], "the control arm is not green")
        self.assertEqual(parent_side_problems(self.read), [], "the control arm is not green")

    def test_a_world_that_stood_still_under_a_new_binding_is_red(self):
        self.read["rebind_after"]["data"]["world_builds"] = self.read["rebind_before"]["data"]["world_builds"]
        problems = rebind_problems(self.read)
        self.assertTrue(problems, "换了一条绑定而世界没重建，这条被接受了")
        self.assertIn("not in the key", " ".join(problems))
        print("%scounter-proof (the world stood still): %s" % (MARK, problems[0][:220]))

    def test_a_physics_pose_from_the_previous_binding_is_red(self):
        self.read["key_rebuilt"]["child"]["bones"] = copy.deepcopy(self.read["key_before"]["child"]["bones"])
        problems = parent_side_problems(self.read)
        self.assertTrue(problems, "父模型那一侧写了键而物理还在读上一份姿态，这条被接受了")
        self.assertIn("read the pose of the frame before the key", " ".join(problems))
        print("%scounter-proof (the physics read the previous pose): %s" % (MARK, problems[0][:220]))


if __name__ == "__main__":
    unittest.main()
