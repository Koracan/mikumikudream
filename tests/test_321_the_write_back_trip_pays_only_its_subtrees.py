#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 12：写回之后那一趟只走它写过的那几棵子树。

判什么
------
一、有写回的模型：一跑自报的 after_physics_world_matrix_updates 等于"脏子树的骨数"乘以这一跑求值的帧数。
   脏子树由判据自己写的 spec 声明：挂着动力刚体的那根骨（写回宿主）与它下面那根骨，加上这一趟要重算 local
   的 after_physics 骨与它下面那根骨；挂在根上的旁支骨不在里面。
二、把与写回无关的那部分骨数翻倍（同一份 spec 多一根挂在根上的骨），这一格不涨。
三、与写回无关的那部分骨数不变、脏子树多一根时，这一格多一帧的量：它跟的是脏子树，不是模型的骨数。
四、after_physics 骨坐在写回宿主上面时，这一格不把写回走过的那一段再走一遍（那一臂与三的骨数、脏子树的
   骨数都一样，只是两块脏的地方不同：整棵走两遍的那种写法在这一臂上会大出写回那一份）。
五、仓里提交的、写回只碰一部分骨的样机上，这一格既非 0，又小于"每帧每根骨都写"那个量。

期望值从哪来：四份样机由本模块写下 spec、由产品自己的 generate_fixtures 写出来（落在 build/test-tmp 下，
不进 assets/），所以"哪几根骨在脏子树里"是输入里本来就写着的事实，不是从被测实现里读回来的。帧数来自
同一份读数自己的 evaluations 那一格。判据不读 src/，不取任何钟，不睡。

为什么它仍然绿（产品换一种同样正确的写法）：判的是一跑写了几次世界矩阵这一件事，不判它用什么结构算出
脏根（标记、祖先回溯、还是把子树预先摊平），也不判写的次序；换一份同样正确的写法，只要写的还是那几根骨，
它就绿。

判不了什么
----------
- 不判写这几根骨花了多少时间（时长只进 bench）。
- 不判 append 与 IK 在那一趟里额外写过几次（那是别的票的事）：五只判这一格非 0 且小于"每帧每根骨"。
- 不判形态驱动造成的牵连：脏根只覆盖被写回的骨与这一趟重算 local 的骨。
- 不判"没有刚体的模型那一趟为 0"：那条在 test_319 与 test_323 里（本模块的样机都有写回）。
"""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t321-write-back-subtrees")
CLI = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")

#   $MMDM_* 注入：这一票只有一条（把整棵树那一趟退回来，由 test_323 判），这里把它连同别的族一起从环境里清掉。
INJECTIONS = ("MMDM_AFTER_PHYSICS_WHOLE_TREE", "MMDM_MODEL_FK_FROZEN", "MMDM_MODEL_COUNTS_FROM_THE_BATCH",
              "MMDM_MODEL_POSE_SERIAL_FROM_THE_BATCH", "MMDM_MODEL_SLOTS_FROM_THE_BATCH",
              "MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
              "MMDM_RESTORE_BYPASS", "MMDM_TAKEOVER_BYPASS", "MMDM_TIMELINE_TIME_BASE")

#   四份样机的声明。骨表都是"根（bone.center）+ 写回宿主（挂一个动力刚体）+ 宿主下面那根（host_child）+ 挂在根上
#   的旁支骨"。dirty 是这一趟该写的那几根骨，按声明数得出来：
#   narrow —— 宿主是叶子，旁支骨 1 根：脏 1 根。
#   wide   —— 与 narrow 同一棵写回子树，旁支骨 2 根：各 1 根。
#   deep   —— 旁支骨 1 根，宿主下面多一根：脏 2 根。
#   nest   —— 旁支骨 1 根，而 after_physics 骨（bone.arm）坐在宿主（bone.elbow）上面：脏 2 根，
#             而写回那一趟先把宿主那一根写过了，写回之后那一趟不许再走它。
NARROW = {"fixture": "t321-narrow", "host": "bone.arm", "host_child": False, "after_physics": (),
          "spares": ("bone.neck",), "dirty": 1}
WIDE = {"fixture": "t321-wide", "host": "bone.arm", "host_child": False, "after_physics": (),
        "spares": ("bone.neck", "bone.head"), "dirty": 1}
DEEP = {"fixture": "t321-deep", "host": "bone.arm", "host_child": True, "after_physics": (),
        "spares": ("bone.neck",), "dirty": 2}
NEST = {"fixture": "t321-nest", "host": "bone.elbow", "host_child": False, "after_physics": ("bone.arm",),
        "spares": ("bone.neck",), "dirty": 2}
SHAPES = (NARROW, WIDE, DEEP, NEST)
FRAMES = (0, 1)

#   仓里提交的两份样机：写回只碰链上的几根骨，不是整份模型。
COMMITTED = ("single-joint-pendulum", "chain-hang")


def work(*parts):
    path = os.path.join(TMP, *parts)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.isfile(path):
        os.remove(path)
    return path


def clean_environment(**overrides):
    env = dict(os.environ)
    for name in INJECTIONS:
        env.pop(name, None)
    env.update(overrides)
    return env


def run_cli(*argv):
    if not os.path.isfile(CLI):
        raise AssertionError("%s was not built (mise run build builds it)" % CLI)
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=clean_environment())


def spec_text(shape):
    """一份样机的 spec：写回宿主挂一个动力刚体，after_physics 骨由声明标出来，脏子树由本模块声明。"""
    after_physics = set(shape["after_physics"])

    def bone(name, parent):
        return ('bone name="%s" name_en="%s" position=(0,8,0) parent_index=%s tail_offset=(0,1,0)'
                " flags=(rotatable, movable, visible, controllable%s)"
                % (name, name.split(".")[-1], '"%s"' % parent if parent else "none",
                   ", deform_after_physics" if name in after_physics else ""))

    lines = ["fixture " + shape["fixture"],
             "",
             'pmx version=2.0 model_name="model.structure-group" model_name_en="%s"' % shape["fixture"],
             "",
             'material name="material.bare" name_en="bare" index_count=6',
             "",
             bone("bone.center", None)]
    host_parent = "bone.center"
    if shape["host"] != "bone.arm":
        lines.append(bone("bone.arm", "bone.center"))
        host_parent = "bone.arm"
    lines.append(bone(shape["host"], host_parent))
    if shape["host_child"]:
        child = "bone.elbow" if shape["host"] == "bone.arm" else "bone.wrist"
        lines.append(bone(child, shape["host"]))
    for spare in shape["spares"]:
        lines.append(bone(spare, "bone.center"))
    lines += ["",
              'quad bone="%s" center=(0,8,0) right=(1,0,0) up=(0,1,0) half=(0.5,0.5) normal=(0,0,-1)'
              " winding=forward" % shape["host"],
              "",
              'rigid_body name="rigid-body.ball" name_en="ball" bone_index="%s" group=0 mask=65535 shape=sphere'
              " size=(0.5,0.5,0.5) position=(0,8,0) rotation=(0,0,0) mass=1 move_damping=0.5"
              " rotation_damping=0.5 restitution=0.1 friction=0.5 mode=dynamic" % shape["host"],
              "",
              'vmd version=2 model_name="model.structure-group" kind=model_motion measures=bone',
              "",
              'bone_key bone_name="bone.center" frame=%d position=(0,8,0) rotation=(0,0,0,1)' % FRAMES[0],
              'bone_key bone_name="bone.center" frame=%d position=(1,8,0) rotation=(0,0,0,1)' % FRAMES[-1],
              ""]
    return "\n".join(lines)


_MODELS = {}


def the_models():
    """四份样机：产品自己的 generate_fixtures 读本模块写下的 spec 写出来。"""
    if _MODELS:
        return _MODELS
    spec_dir = os.path.join(TMP, "specs")
    out_dir = os.path.join(TMP, "models")
    #   上一次跑写下的字节是盘上的事实：先清掉，否则产品按它自己的规矩拒绝覆盖（那是它该做的）。
    for directory in (spec_dir, out_dir):
        shutil.rmtree(directory, ignore_errors=True)
        os.makedirs(directory, exist_ok=True)
    for shape in SHAPES:
        path = os.path.join(spec_dir, shape["fixture"] + ".spec")
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(spec_text(shape))
    proc = run_cli("generate_fixtures", "--spec-dir", spec_dir, "--output-dir", out_dir)
    if proc.returncode != 0:
        raise AssertionError("the product would not write the fixtures this module judges (rc=%d):\n%s\n%s"
                             % (proc.returncode, proc.stdout, proc.stderr))
    for shape in SHAPES:
        base = os.path.join(out_dir, shape["fixture"])
        if not os.path.isfile(base + ".pmx") or not os.path.isfile(base + ".vmd"):
            raise AssertionError("the product named no bytes for %r (it wrote %r): %s"
                                 % (shape["fixture"], os.listdir(out_dir), proc.stdout[-800:]))
        _MODELS[shape["fixture"]] = {"model": base + ".pmx", "motion": base + ".vmd"}
    return _MODELS


def a_dump(tag, model, motion):
    report = work(tag + ".timeline.json")
    proc = run_cli("timeline_dump", "--model", model, "--motion", motion, "--profile", "stable",
                   "--no-frame-cache", "--scrub", ",".join(str(frame) for frame in FRAMES),
                   "--output", report)
    if proc.returncode != 0:
        raise AssertionError("the dump %r ended rc=%d, so the readings this module judges were never written:\n%s\n%s"
                             % (tag, proc.returncode, proc.stdout, proc.stderr))
    with open(report, encoding="utf-8") as handle:
        document = json.load(handle)
    return {"document": document, "stdout": proc.stdout, "report": report}


def summary_line(stdout):
    for line in (stdout or "").splitlines():
        if "timeline dump: wrote " in line:
            return line.strip()
    return ""


def one_row(document, where):
    rows = document.get("model_usage")
    if not isinstance(rows, list) or len(rows) != 1:
        raise AssertionError("%s: the report carries %r where this reading wants one model_usage row: the cells"
                             " this criterion judges are per model" % (where, rows))
    row = rows[0]
    for name in ("after_physics_world_matrix_updates", "world_matrix_updates"):
        value = row.get(name)
        if not isinstance(value, int) or isinstance(value, bool):
            raise AssertionError("%s: the row carries %r where this reading wants a whole number in %r"
                                 % (where, value, name))
    return row


def this_run(document, where):
    """一跑的两个数：这一跑走到的那一帧有几根骨、它求值了几帧。"""
    bones = None
    for request in document.get("requests") or []:
        match = re.search(r"bones:(?P<bones>\d+)", request.get("frame_identity") or "")
        if match:
            bones = int(match.group("bones"))
    if bones is None:
        raise AssertionError("%s: no request carries a frame identity with a bone count (it reads %r)"
                             % (where, document.get("requests")))
    evaluations = document.get("evaluations")
    if not isinstance(evaluations, int) or isinstance(evaluations, bool) or evaluations != len(FRAMES):
        raise AssertionError("%s: this run evaluated %r frame(s) over the frames it was told to scrub (%r): the"
                             " count of world writes below is a per-evaluation count and this arm cannot divide by it"
                             % (where, evaluations, list(FRAMES)))
    return bones, evaluations


class TheWriteBackTripPaysOnlyItsSubtreesTest(unittest.TestCase):

    def test_the_cell_is_the_dirty_subtree_and_not_the_bones_of_the_model(self):
        models = the_models()
        problems = []
        seen = {}
        last = ""
        for shape in SHAPES:
            tag = shape["fixture"]
            run = a_dump(tag, models[tag]["model"], models[tag]["motion"])
            last = run["stdout"]
            document = run["document"]
            where = "the model %r" % tag
            row = one_row(document, where)
            bones, evaluations = this_run(document, where)
            seen[tag] = (bones, row["after_physics_world_matrix_updates"], evaluations, row["world_matrix_updates"])
            if document.get("physics_bodies") != 1 or document.get("physics_advanced") is not True:
                problems.append("%s: the world holds %r rigid body/bodies and reports physics_advanced=%r: this arm"
                                " judges a trip a write-back made dirty, so the one dynamic body has to be there and"
                                " the world has to step"
                                % (where, document.get("physics_bodies"), document.get("physics_advanced")))
                continue
            expected = evaluations * shape["dirty"]
            if row["after_physics_world_matrix_updates"] != expected:
                problems.append("%s: the trip after the write-back wrote a world matrix %d time(s), and the dirty"
                                " subtree this spec declares holds %d bone(s) over %d evaluation(s) (expected %d):"
                                " that trip walks the subtrees the write-back and this half made dirty, each bone"
                                " once"
                                % (where, row["after_physics_world_matrix_updates"], shape["dirty"], evaluations,
                                   expected))
        narrow, wide, deep, nest = (seen.get(shape["fixture"]) for shape in SHAPES)
        if narrow and wide:
            if wide[0] != narrow[0] + 1 or wide[2] != narrow[2]:
                problems.append("the two arms declare %r and %r bone(s) over %r and %r evaluation(s): the arm this"
                                " criterion doubles the unrelated bones on did not grow by one"
                                % (narrow[0], wide[0], narrow[2], wide[2]))
            elif wide[1] != narrow[1]:
                problems.append("doubling the bones that have nothing to do with the write-back (%d -> %d bone(s),"
                                " the same write-back host) moved the cell from %d to %d: it has to stay the one the"
                                " dirty subtree pays" % (narrow[0], wide[0], narrow[1], wide[1]))
        if wide and deep:
            if deep[0] != wide[0]:
                problems.append("the two arms declare %d and %d bone(s): the arm with one more dirty bone was meant to"
                                " keep the model the same size" % (wide[0], deep[0]))
            elif deep[1] - wide[1] != deep[2]:
                problems.append("the arm whose write-back host has a child of its own reports the cell %d and the arm"
                                " whose host is a leaf %d over %d evaluation(s): one more bone in the dirty subtree"
                                " has to cost one more write per evaluation" % (deep[1], wide[1], wide[2]))
        if deep and nest:
            if nest[0] != deep[0] or nest[2] != deep[2]:
                problems.append("the two arms declare %r and %r bone(s) over %r and %r evaluation(s): the arm whose"
                                " after_physics bone sits above the write-back host was meant to be the same size"
                                % (deep[0], nest[0], deep[2], nest[2]))
            elif nest[1] != deep[1]:
                problems.append("the arm whose after_physics bone sits above the write-back host reports the cell %d"
                                " and the arm with the same two dirty bones below the root %d: the trip after the"
                                " write-back must not walk the part the write-back already wrote (it would read %d"
                                " there)" % (nest[1], deep[1], deep[1] + deep[2]))
        self.assertEqual(problems, [], "\n".join(problems) + "\n" + summary_line(last))
        print("[T321] A: %r" % (seen,))

    def test_a_committed_model_whose_write_back_touches_a_part_pays_that_part(self):
        problems = []
        seen = {}
        for fixture in COMMITTED:
            run = a_dump("committed-" + fixture, os.path.join(FIXTURES, fixture + ".pmx"),
                         os.path.join(FIXTURES, fixture + ".vmd"))
            document = run["document"]
            where = "the committed model %r" % fixture
            row = one_row(document, where)
            bones, evaluations = this_run(document, where)
            after = row["after_physics_world_matrix_updates"]
            seen[fixture] = (bones, after, evaluations, row["world_matrix_updates"])
            if after <= 0:
                problems.append("%s: the trip after the write-back wrote %d world matrix/matrices, expected more"
                                " than 0: this model's bones are written back on every frame, so that trip has a"
                                " dirty subtree to walk" % (where, after))
            elif after >= evaluations * bones:
                problems.append("%s: that trip wrote %d world matrix/matrices over %d evaluation(s) of a model of %d"
                                " bone(s), and walking the whole model every time would write %d: the write-back"
                                " touches a part of this model, so the cell has to stay below the whole model"
                                % (where, after, evaluations, bones, evaluations * bones))
            if row["world_matrix_updates"] <= after:
                problems.append("%s: the whole beat wrote %d world matrix/matrices and the trip after the write-back"
                                " %d: the FK pass of this model writes its bones too"
                                % (where, row["world_matrix_updates"], after))
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T321] B: %r" % (seen,))


if __name__ == "__main__":
    unittest.main(verbosity=2)
