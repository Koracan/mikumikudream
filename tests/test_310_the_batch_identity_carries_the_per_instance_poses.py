#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 05：批身份文本尾部多出那一列逐实例身份，而前八格的形状一个字不动。

现场一台无窗口宿主，开产品自己存出来的两模型工程（tests/two_model_project_support.py，模型那一段的唯一读者
仍是 test_248）；旋钮与票 04 同一个：给模型 1（身份 #2）那根没有轨的骨写一个键。读的是 appearance 那条读数
的交出来的身份串（`upload_identity`）与它旁边那几格（这一批有几条实例、多少顶点与索引），以及产品自己在
`viewport_dump` 上对同一份资产报的顶点数。

五条判据：

一、那一列在尾部：九个域的名字按次序是 frame/start/preview/pose/edit/instances/vertices/indices/poses ——
   前八格一个也没有挪位置，新的一列排在最后（挂在 instances: 后面会造出 instances_poses: 这种前缀相撞的名字）。
二、一行一份实例，按场景次序，每份是"模型号=姿态号"：条目数等于场景里的实例数，模型号与场景的身份次序对得上。
三、只动模型 1：模型 1 那一格不变、模型 2 那一格前进；什么都不动时整串一个字不动。
四、前八格的值仍是它们的形状：instances: 等于场景里的实例数，vertices:/indices: 等于资产那两格乘实例数
   （期望值来自产品自己对这份资产报的顶点与索引数，不是本模块自己写的常数）。
五、反证（产品级注入 $MMDM_VIEWPORT_POSE_IDENTITY_FROM_THE_BATCH=1）：逐实例身份退回整批号，第三条必红；
   反证（改答案里的值）：把模型 1 那一格改大，第三条必红。

判不了什么

- 不判外部脚本怎么读这一列（那是它们各自的事）：这一条只判这一串自己说的那几件事。
- 不判这一列在别的出口（`widgets`、`viewport_ledger`）上的同一串：那些出口交的是同一格身份，判一处够。
- 不判墙钟。
"""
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

import fixture_bytes as fb  # noqa: E402 —— 动作字节的唯一读者（哪根骨有轨）
import tmp_root  # noqa: E402 —— 临时文件的唯一落点
from test_13_gui_shell import gui_environment  # noqa: E402 —— 命令行那一路的环境
from two_model_project_support import two_instance_project  # noqa: E402 —— 两模型工程那一条拼法的唯一实现
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402 —— 无窗口宿主的唯一 harness
import test_133_the_first_windowless_host as windowless  # noqa: E402 —— 宿主是哪一份二进制

MMDM = windowless.MMDM
TMP = tmp_root.tmp_dir("t310-the-per-instance-poses")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
MODEL = os.path.join("assets", "fixtures", "single-joint-pendulum.pmx")
MOTION = os.path.join("assets", "fixtures", "single-joint-pendulum.vmd")
BONE = "\u68d2"
FRAME = 5
POSITION = "0.1,0,0"
SECOND_IDENTITY = "#2"
BATCH_INJECTION = "MMDM_VIEWPORT_POSE_IDENTITY_FROM_THE_BATCH"
INJECTIONS = ("MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
              "MMDM_RESTORE_BYPASS", "MMDM_TAKEOVER_BYPASS", "MMDM_TIMELINE_CACHE_CORRUPT",
              "MMDM_TIMELINE_TIME_BASE", "MMDM_MODEL_IDENTITY_FROM_POSITION",
              "MMDM_MODEL_COUNTS_FROM_THE_BATCH", "MMDM_MODEL_SLOTS_FROM_THE_BATCH",
              "MMDM_MODEL_POSE_SERIAL_FROM_THE_BATCH", "MMDM_VIEWPORT_POSE_IDENTITY",
              "MMDM_VIEWPORT_CORRUPT_VERTEX", "MMDM_ASSET_KEY_FROM_PATH_ONLY", BATCH_INJECTION)
#: 前八格是产品一直有的那八个域（票 05 之前的那八个），第九个是这一票新加的那一列。
THE_EIGHT = ("frame", "start", "preview", "pose", "edit", "instances", "vertices", "indices")
NEW_COLUMN = "poses"
#: 一串身份的域：名字到值（按 / 切；不认识的段跳过）。
ENTRY = re.compile(r"^(?P<model>\d+)=(?P<pose>\d+)$")


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def edit_line(identity):
    return ("mmdm.invoke_operator('set_controller_value', name=%r, frame=%d, position=%r, model=%r)['data']"
            % (BONE, FRAME, POSITION, identity))


def bone_without_a_track():
    parsed = fb.vmd(fb.read_bytes(os.path.join(ROOT, MOTION)))
    driven = set(key["name"] for key in parsed["bone_keys"])
    if BONE in driven:
        raise AssertionError("the motion %s already drives the bone this module writes on (%r): a key there would"
                             " land in an existing track and no pose would move" % (MOTION, BONE))
    return BONE


def identity_cells(identity):
    """这一串身份的域：名字到值，按它印出来的次序（一个字不改）。"""
    cells = []
    for piece in (identity or "").split("/"):
        name, colon, value = piece.partition(":")
        if colon and name:
            cells.append((name, value))
    return cells


def the_poses(identity):
    """尾部那一列逐实例身份：[(模型号, 姿态号)]。"""
    cells = dict(identity_cells(identity))
    value = cells.get(NEW_COLUMN)
    if value is None or value == "-":
        return []
    poses = []
    for entry in value.split(","):
        found = ENTRY.match(entry)
        if found is None:
            return None
        poses.append((int(found.group("model")), int(found.group("pose"))))
    return poses


def ask(port, operator, **params):
    return port.ask_json({"op": "run_operator", "operator": operator, "context": "invoke",
                          "params": dict((name, str(value)) for name, value in params.items())})


def appearance(port, where):
    answer = ask(port, "appearance")
    if not answer.get("ok"):
        raise AssertionError("%s: the appearance reading was refused: %s"
                             % (where, fold(answer.get("text") or json.dumps(answer))))
    identity = (answer.get("data") or {}).get("upload_identity")
    if not identity:
        raise AssertionError("%s: the appearance answer carries no batch identity at all: %s"
                             % (where, fold(answer.get("text"))))
    return {"identity": identity, "poses": the_poses(identity), "cells": dict(identity_cells(identity)),
            "text": answer.get("text") or ""}


_ASSET = {}


def the_asset_counts():
    """这份资产有多少顶点与索引：产品自己在数据路径上对同一份文件报出来的那两格。"""
    if not _ASSET:
        report = os.path.join(TMP, "asset.json")
        os.makedirs(TMP, exist_ok=True)
        environment = gui_environment()
        env = dict(os.environ)
        env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
        for name in INJECTIONS:
            env.pop(name, None)
        proc = subprocess.run([CLI, "viewport_dump", "--model", MODEL, "--output", report, "--print-vertices", "0"],
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              cwd=ROOT, env=env)
        if proc.returncode != 0 or not os.path.isfile(report):
            raise AssertionError("the product cannot assemble %s at all, so this module's expectation has no"
                                 " source:\n%s" % (MODEL, fold(proc.stdout)))
        with open(report, encoding="utf-8") as handle:
            document = json.load(handle)
        instances = document.get("instances") or []
        if not instances:
            raise AssertionError("the data path assembled no instance: %r" % (document,))
        _ASSET["vertices"] = int(instances[0]["vertex_count"])
        _ASSET["indices"] = int(instances[0]["index_count"])
    return _ASSET["vertices"], _ASSET["indices"]


_PROJECT = {}


def the_two_model_project():
    if not _PROJECT:
        sandbox = os.path.join(TMP, "setup")
        os.makedirs(sandbox, exist_ok=True)
        _PROJECT["path"] = two_instance_project(os.path.join(sandbox, "two-instances.project.json"), MMDM,
                                                os.path.join(ROOT, MODEL), os.path.join(ROOT, MOTION), sandbox)
    return _PROJECT["path"]


def measure(injection=False):
    """两模型工程：读两拍 -> 给模型 1 写一个键 -> 再读一拍。"""
    label = "t310-" + ("injected" if injection else "plain")
    for name in INJECTIONS:
        os.environ.pop(name, None)
    host = PortOnAHostWithNoWindow(label, env={BATCH_INJECTION: "1"} if injection else None)
    try:
        opened = ask(host, "open_project", path=the_two_model_project())
        if not opened.get("ok"):
            raise AssertionError("%s: the two-model project did not open: %s"
                                 % (label, fold(opened.get("text") or json.dumps(opened))))
        reading = {"state": ask(host, "state").get("data") or {}}
        reading["first"] = appearance(host, label + " (the first beat)")
        reading["second"] = appearance(host, label + " (the second beat)")
        beat = host.ask_json({"op": "run_script", "script": "import mmdm\n" + edit_line(SECOND_IDENTITY)})
        if beat.get("refused") or not beat.get("ok"):
            raise AssertionError("%s: the edit this arm writes was refused: %s"
                                 % (label, fold(beat.get("refusal") or json.dumps(beat))))
        reading["third"] = appearance(host, label + " (the beat after the edit)")
        return reading
    finally:
        host.close()


_RUNS = {}


def a_run(injection=False):
    if injection not in _RUNS:
        _RUNS[injection] = measure(injection)
    return _RUNS[injection]


def column_problems(reading, instances, where):
    """一：那一列在尾部，前八格没有挪位置。"""
    problems = []
    names = [name for name, _value in identity_cells(reading["identity"])]
    wanted = list(THE_EIGHT) + [NEW_COLUMN]
    if names[:len(wanted)] != wanted:
        problems.append("%s: the batch identity carries the cells %r, expected the first nine to be %r (the eight"
                        " cells it has always had, in order, and the per-instance column at the tail: a column"
                        " hung right after instances: would read instances_poses: and the cell in front of it"
                        " would become its prefix)" % (where, names, wanted))
    return problems


def per_instance_problems(reading, instances, where):
    """二、四：一行一份实例、模型号与场景次序对得上、前八格的值仍是它们的形状。"""
    problems = column_problems(reading, instances, where)
    poses = reading["poses"]
    if poses is None:
        problems.append("%s: the per-instance column %r does not read as \"model number=pose number\" entries"
                        " (%r)" % (where, NEW_COLUMN + ":", reading["cells"].get(NEW_COLUMN)))
        return problems
    if len(poses) != instances:
        problems.append("%s: the per-instance column carries %d entr(y/ies) for %r instance(s): one entry per"
                        " instance, in scene order" % (where, len(poses), instances))
    vertices, indices = the_asset_counts()
    cells = reading["cells"]
    wanted = {"instances": str(instances), "vertices": str(vertices * instances),
              "indices": str(indices * instances)}
    for name, value in wanted.items():
        if cells.get(name) != value:
            problems.append("%s: the %r cell of the batch identity reads %r, expected %r: the eight cells it has"
                            " always had keep their shape and their numbers" % (where, name, cells.get(name), value))
    return problems


def the_edit_problems(run, where):
    """三：只动模型 1 —— 模型 1 那一格不变、模型 2 那一格前进。"""
    before = run["second"]
    after = run["third"]
    problems = per_instance_problems(after, int(run["state"].get("instances") or 0), where)
    was = dict(before["poses"] or [])
    now = dict(after["poses"] or [])
    first = int((run["state"].get("model_order") or ["#0", "#0"])[0].lstrip("#"))
    second = int((run["state"].get("model_order") or ["#0", "#0"])[1].lstrip("#"))
    if was.get(first) != now.get(first):
        problems.append("%s: model %d's pose number moved in the batch identity (%r -> %r) although the edit named"
                        " only model %d: the column is the whole batch's, not that instance's"
                        % (where, first, was.get(first), now.get(first), second))
    if was.get(second) == now.get(second):
        problems.append("%s: model %d's pose number did not move (%r -> %r) although the edit wrote into its"
                        " motion: nothing says the identity follows the bytes" % (where, second, was.get(second),
                                                                                 now.get(second)))
    return problems


class TheBatchIdentityCarriesThePerInstancePosesTest(unittest.TestCase):
    """一、二、三、四：那一列在尾部，一行一份实例，只跟着变的那一份走。"""

    @classmethod
    def setUpClass(cls):
        bone_without_a_track()
        cls.measured = a_run()

    def test_the_column_sits_at_the_tail_with_one_entry_per_instance(self):
        run = self.measured
        problems = per_instance_problems(run["first"], int(run["state"].get("instances") or 0), "the first beat")
        self.assertEqual(problems, [], "\n".join(problems) + "\n" + run["first"]["identity"])
        print("[T310] A: %r" % run["first"]["identity"])

    def test_nothing_moving_leaves_the_whole_string_alone(self):
        run = self.measured
        self.assertEqual(run["second"]["identity"], run["first"]["identity"],
                         "two beats with nothing in between answer with two identities (%r -> %r): the same bytes"
                         " have to answer with the same string" % (run["first"]["identity"],
                                                                   run["second"]["identity"]))
        print("[T310] B: unchanged -> %r" % run["second"]["identity"])

    def test_only_the_moved_instance_number_moves(self):
        run = self.measured
        problems = the_edit_problems(run, "the beat after the edit")
        self.assertEqual(problems, [], "\n".join(problems) + "\n" + run["third"]["identity"])
        print("[T310] C: %r -> %r" % (run["second"]["identity"], run["third"]["identity"]))


class TheWholeBatchNumberGoesRedTest(unittest.TestCase):
    """五：反证两臂。"""

    def test_the_batch_identity_injection_is_red(self):
        control = a_run()
        injected = a_run(injection=True)
        red = the_edit_problems(injected, "the injected run")
        self.assertTrue(red, "every instance's number moves with the batch and no judgement says so: the column"
                             " does not answer \"which instance's pose\"")
        self.assertEqual(the_edit_problems(control, "the good run"), [],
                         "the control arm is not green: the counter-proof would spin on nothing")
        print("[T310] D: injected %r -> %s" % (injected["third"]["identity"], red[0][:220]))

    def test_a_doctored_column_is_red(self):
        good = a_run()
        doctored = dict(good)
        doctored["third"] = dict(good["third"])
        first_model = int((good["state"].get("model_order") or ["#0", "#0"])[0].lstrip("#"))
        poses = list(good["third"]["poses"] or [])
        poses[0] = (first_model, poses[0][1] + 1)
        doctored["third"]["poses"] = poses
        red = the_edit_problems(doctored, "a doctored reading")
        self.assertTrue(red, "a column that says the untouched instance's number moved is still judged as fine")
        print("[T310] E: %s" % red[0][:220])


if __name__ == "__main__":
    unittest.main(verbosity=2)
