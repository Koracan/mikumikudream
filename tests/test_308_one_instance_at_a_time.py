#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 04：顶点池只对变了的那一份再写一次；两条实例各带自己那份资产几何时也不串。

现场两台无窗口宿主：一台开产品自己存出来的两模型工程（tests/two_model_project_support.py，模型那一段的唯一
读者仍是 test_248），给模型 1（身份 #2）那根没有轨的骨写一个键；另一台开一份两模型、两条实例各是**另一份
资产**的工程（同一份一模型工程复制一段，只换 reference 与身份）。读的都是产品自报的读数：appearance 那句话
里的 vertex_buffer_writes 那三格、skin_count 那两格、每一条实例的 asset_geometry_id。

三条判据：

一、只动模型 1：这一拍顶点池的写入次数只涨 1（场景里两条实例），逐模型那一行是 0,1；新分配的块也只涨 1
   （那一份的第二块），不是 2。
二、两条实例各带一份资产几何（两个号）：第一拍两条都写、后面两拍两条都不写 —— 每一条的字节按它自己那份
   几何认了回来，没有串成别人的。
三、反证（产品级注入 $MMDM_VIEWPORT_POSE_IDENTITY_FROM_THE_BATCH=1）：逐实例身份退回整批号，第一条必红
   （写入涨 2、新分配的块涨 2）；同一份判据在不注入时是绿的。另加一条改答案里的值。

期望值从哪来：场景里有几条实例由读数自己那两格（instances / model_order）回答；"这一根骨没有轨"由动作文件
的字节回答（fixture_bytes）；两条实例各是另一份资产由产品自己报的 asset_geometry_id 回答。

判不了什么

- 池子那三格是**合计**（一份实例一池，数的是全部池子）：两条实例的一拍涨 1 就是"只写了一份"，但哪一份由
  逐模型那一行说，不由这三格说。
- 判不了"给一份已经在场的实例换一份资产几何之后只有那一份重写"：没有任何算子做得到这件事 —— 换资产几何的
  路只有装载、追加与开工程，而这三条要么换整批、要么多一份实例、要么让求值器把已经在场那几份的姿态号一起
  重发（读数自己说得出这件事：追加一份模型之后，原来那一份的 pose_serial 也前进）。所以这一条判的是它旁边
  那半句：两条实例各带一份几何时不串（第二条）；装配里"几何的号不匹配就重写这一份"那一支没有产品级的读数
  能与姿态那一支分开。
- 不判 GPU 侧按实例的重传：上传仍是整条流的量。
- 不判墙钟：这一族只数次数。
"""
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import fixture_bytes as fb  # noqa: E402 —— 动作字节的唯一读者（哪根骨有轨）
import tmp_root  # noqa: E402 —— 临时文件的唯一落点
from test_248_a_multi_model_project_survives_the_round_trip import (  # noqa: E402 —— 模型那一段的唯一读者
    model_segments, with_another_identity)
from two_model_project_support import two_instance_project  # noqa: E402 —— 两模型工程那一条拼法的唯一实现
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402 —— 无窗口宿主的唯一 harness
import test_133_the_first_windowless_host as windowless  # noqa: E402 —— 宿主是哪一份二进制

MMDM = windowless.MMDM
TMP = tmp_root.tmp_dir("t308-one-instance-at-a-time")
MODEL = "single-joint-pendulum.pmx"
MOTION = "single-joint-pendulum.vmd"
FIXTURES = os.path.join("assets", "fixtures")
#: 第二条实例换的那一份资产：与第一份同目录、不同文件，于是两份资产几何是两个号。
OTHER_ASSET = "chain-hang.pmx"
SECOND_OFFSET = "2.5"
BONE = "\u68d2"
FRAME = 5
POSITION = "0.1,0,0"
FIRST_IDENTITY = "#1"
SECOND_IDENTITY = "#2"
SECOND_IDENTITY_NUMBER = 2
BATCH_INJECTION = "MMDM_VIEWPORT_POSE_IDENTITY_FROM_THE_BATCH"
INJECTIONS = ("MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
              "MMDM_RESTORE_BYPASS", "MMDM_TAKEOVER_BYPASS", "MMDM_TIMELINE_CACHE_CORRUPT",
              "MMDM_TIMELINE_TIME_BASE", "MMDM_MODEL_IDENTITY_FROM_POSITION",
              "MMDM_MODEL_COUNTS_FROM_THE_BATCH", "MMDM_MODEL_SLOTS_FROM_THE_BATCH",
              "MMDM_MODEL_POSE_SERIAL_FROM_THE_BATCH", "MMDM_VIEWPORT_POSE_IDENTITY",
              "MMDM_VIEWPORT_CORRUPT_VERTEX", "MMDM_ASSET_KEY_FROM_PATH_ONLY", BATCH_INJECTION)
SKIN_CELLS = re.compile(r"skin_count=(?P<count>\d+) skin_count_by_model=(?P<rows>-|[0-9]+(?:,[0-9]+)*)")
#: 顶点池那三格（合计：一份实例一池，数的是全部池子）。
POOL_CELLS = re.compile(r"vertex_buffer_writes=(?P<writes>\d+) vertex_buffer_allocations=(?P<allocations>\d+) "
                        r"vertex_buffer_writes_on_a_held_buffer=(?P<on_a_held>\d+)")
#: 每一条实例各说一句的那一格：它此刻指向哪一份资产几何。
GEOMETRY = re.compile(r"instance (?P<instance>\d+) asset_geometry_id=(?P<id>\d+)")


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def edit_line(identity):
    return ("mmdm.invoke_operator('set_controller_value', name=%r, frame=%d, position=%r, model=%r)['data']"
            % (BONE, FRAME, POSITION, identity))


def bone_without_a_track():
    parsed = fb.vmd(fb.read_bytes(os.path.join(ROOT, FIXTURES, MOTION)))
    driven = set(key["name"] for key in parsed["bone_keys"])
    if BONE in driven:
        raise AssertionError("the motion %s already drives the bone this module writes on (%r): a key there would"
                             " land in an existing track and no pose would move" % (MOTION, BONE))
    return BONE


def ask(port, operator, **params):
    return port.ask_json({"op": "run_operator", "operator": operator, "context": "invoke",
                          "params": dict((name, str(value)) for name, value in params.items())})


def appearance(port, where):
    answer = ask(port, "appearance")
    if not answer.get("ok"):
        raise AssertionError("%s: the appearance reading was refused: %s"
                             % (where, fold(answer.get("text") or json.dumps(answer))))
    text = answer.get("text") or ""
    skins = SKIN_CELLS.search(text)
    pool = POOL_CELLS.search(text)
    if skins is None:
        raise AssertionError("%s: the appearance answer carries no skin cells: %s" % (where, fold(text)))
    if pool is None:
        raise AssertionError("%s: the appearance answer carries no vertex buffer cells: %s" % (where, fold(text)))
    rows = None if skins.group("rows") == "-" else [int(one) for one in skins.group("rows").split(",")]
    geometries = [int(found.group("id")) for found in GEOMETRY.finditer(text)]
    return {"skins": int(skins.group("count")), "rows": rows,
            "writes": int(pool.group("writes")), "allocations": int(pool.group("allocations")),
            "on_a_held": int(pool.group("on_a_held")), "geometries": geometries,
            "identity": (answer.get("data") or {}).get("upload_identity"), "text": text}


_SANDBOX = {}
_ONE = {}
_TWO = {}
_TWO_ASSETS = {}
_EDIT = {}


def a_sandbox():
    if not _SANDBOX:
        sandbox = os.path.join(TMP, "setup")
        os.makedirs(sandbox, exist_ok=True)
        _SANDBOX["path"] = sandbox
    return _SANDBOX["path"]


def the_one_model_project():
    """产品自己存的那一份一模型工程：两模型那两条拼法的原料都是它。"""
    if not _ONE:
        _ONE["path"] = two_instance_project(os.path.join(a_sandbox(), "seed.project.json"), MMDM,
                                            os.path.join(ROOT, FIXTURES, MODEL),
                                            os.path.join(ROOT, FIXTURES, MOTION), a_sandbox())
    return os.path.join(a_sandbox(), "one-model.project.json")


def the_two_model_project():
    if not _TWO:
        _TWO["path"] = two_instance_project(os.path.join(a_sandbox(), "two.project.json"), MMDM,
                                            os.path.join(ROOT, FIXTURES, MODEL),
                                            os.path.join(ROOT, FIXTURES, MOTION), a_sandbox())
    return _TWO["path"]


def two_assets_of(project, target, other_asset):
    """同一份工程里放两份模型：第二份换一份资产的 reference、沿 x 挪开、换一个身份。"""
    with open(project, encoding="utf-8") as handle:
        text = handle.read()
    segments = model_segments(project)
    if len(segments) != 1:
        raise AssertionError("the setup project %s holds %d model object(s), not 1" % (project, len(segments)))
    segment = segments[0]
    reference = json.loads(segment)["reference"]
    swapped = reference[:reference.rfind("/") + 1] + other_asset
    if swapped == reference:
        raise AssertionError("the second reference did not change: the two models would be the same file")
    second = segment.replace(reference, swapped, 1)
    second = second.replace('"translation": [0, 0, 0]', '"translation": [%s, 0, 0]' % SECOND_OFFSET, 1)
    second = with_another_identity(second, SECOND_IDENTITY_NUMBER)
    if second == segment:
        raise AssertionError("the copied model segment did not change: the setup cannot tell the two models apart")
    end = text.index(segment) + len(segment)
    with open(target, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text[:end] + ",\n      " + second + text[end:])
    return target


def the_two_asset_project():
    target = os.path.join(a_sandbox(), "two-assets.project.json")
    if not os.path.isfile(target):
        two_assets_of(the_one_model_project(), target, OTHER_ASSET)
    return target


def strip_the_injections():
    for name in INJECTIONS:
        os.environ.pop(name, None)


def measure_the_edit(injection=False):
    """两模型工程：读两拍 -> 给模型 1 写一个键 -> 再读一拍。"""
    label = "t308-edit" + ("-injected" if injection else "")
    strip_the_injections()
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


def measure_the_two_assets():
    """两条实例各是另一份资产：读三拍（谁也没有动）。"""
    strip_the_injections()
    host = PortOnAHostWithNoWindow("t308-two-assets")
    try:
        opened = ask(host, "open_project", path=the_two_asset_project())
        if not opened.get("ok"):
            raise AssertionError("the two-asset project did not open: %s"
                                 % fold(opened.get("text") or json.dumps(opened)))
        reading = {"state": ask(host, "state").get("data") or {}}
        reading["first"] = appearance(host, "the first beat")
        reading["second"] = appearance(host, "the second beat")
        reading["third"] = appearance(host, "the third beat")
        return reading
    finally:
        host.close()


def the_edit_run(injection=False):
    if injection not in _EDIT:
        _EDIT[injection] = measure_the_edit(injection)
    return _EDIT[injection]


def the_two_asset_run():
    if "run" not in _TWO_ASSETS:
        _TWO_ASSETS["run"] = measure_the_two_assets()
    return _TWO_ASSETS["run"]


def premise_problems(run, where):
    problems = []
    if run["state"].get("instances") != 2:
        problems.append("%s: the scene holds %r instance(s), and this module needs two"
                        % (where, run["state"].get("instances")))
    if (run["state"].get("model_order") or []) != [FIRST_IDENTITY, SECOND_IDENTITY]:
        problems.append("%s: the scene's identities are %r, and this module names %r"
                        % (where, run["state"].get("model_order"), [FIRST_IDENTITY, SECOND_IDENTITY]))
    if run["first"]["writes"] != 2:
        problems.append("%s: the first beat wrote %d vertex stream(s), expected 2 (nothing to carry over yet)"
                        % (where, run["first"]["writes"]))
    if run["second"]["writes"] != run["first"]["writes"]:
        problems.append("%s: the second beat with nothing moved wrote %d time(s) after %d: a beat that writes"
                        " nothing must not move that cell"
                        % (where, run["second"]["writes"], run["first"]["writes"]))
    return problems


def one_write_problems(run, where):
    """一：这一拍只写了一份实例的顶点流（写入 +1、逐模型那一行 0,1、新分配的块 +1）。"""
    problems = []
    before = run["second"]
    after = run["third"]
    delta = after["writes"] - before["writes"]
    if delta != 1:
        problems.append("%s: this beat's vertex pool went from %d to %d write(s) (%+d) with two instances in the"
                        " scene and one of them moved, expected exactly 1: model 0's stream was written again"
                        " although its pose did not move" % (where, before["writes"], after["writes"], delta))
    if after["rows"] != [0, 1]:
        problems.append("%s: this beat's per-model rows read %r, expected [0, 1]" % (where, after["rows"]))
    blocks = after["allocations"] - before["allocations"]
    if blocks != 1:
        problems.append("%s: the pool asked for %d new block(s) while one instance was written, expected 1: each"
                        " pool needs at most two blocks, and only the written instance's pool may need its second"
                        % (where, blocks))
    if after["on_a_held"] != 0:
        problems.append("%s: the session wrote into a block somebody else was holding %d time(s)"
                        % (where, after["on_a_held"]))
    return problems


class OneInstanceAtATimeTest(unittest.TestCase):
    """一：两模型工程只动模型 1 时，顶点池只再写一次。"""

    @classmethod
    def setUpClass(cls):
        bone_without_a_track()
        cls.measured = the_edit_run()

    def test_only_the_moved_instance_is_written_again(self):
        problems = premise_problems(self.measured, "this run") + one_write_problems(self.measured, "this run")
        self.assertEqual(problems, [], "\n".join(problems) + "\n" + fold(self.measured["third"]["text"]))
        print("[T308] A: writes %r -> %r, allocations %r -> %r, rows=%r"
              % (self.measured["second"]["writes"], self.measured["third"]["writes"],
                 self.measured["second"]["allocations"], self.measured["third"]["allocations"],
                 self.measured["third"]["rows"]))

    def test_the_batch_identity_injection_is_red(self):
        control = the_edit_run()
        injected = the_edit_run(injection=True)
        red = one_write_problems(injected, "the injected run")
        self.assertTrue(red, "one model's pose moving still writes every instance's vertex stream and no judgement"
                             " says so")
        self.assertIn("model 0", " ".join(red))
        self.assertEqual(one_write_problems(control, "the good run"), [],
                         "the control arm is not green: the counter-proof would spin on nothing")
        print("[T308] B: injected writes %r -> %r, allocations %r -> %r -> %s"
              % (injected["second"]["writes"], injected["third"]["writes"], injected["second"]["allocations"],
                 injected["third"]["allocations"], red[0][:200]))

    def test_a_doctored_pool_reading_is_red(self):
        good = the_edit_run()
        doctored = dict(good)
        doctored["third"] = dict(good["third"])
        doctored["third"]["writes"] = good["second"]["writes"] + 2
        red = one_write_problems(doctored, "a doctored reading")
        self.assertTrue(red, "a reading that says both instances were written is still fine")
        self.assertIn("model 0", " ".join(red))
        print("[T308] C: %s" % red[0][:200])


class TwoAssetGeometriesDoNotGetMixedUpTest(unittest.TestCase):
    """二：两条实例各带一份资产几何（两个号）时，每一条的字节按它自己那份认回来。"""

    @classmethod
    def setUpClass(cls):
        cls.measured = the_two_asset_run()

    def test_each_instance_keeps_the_bytes_of_its_own_asset_geometry(self):
        run = self.measured
        problems = []
        if run["state"].get("instances") != 2:
            problems.append("the scene holds %r instance(s), and this arm needs two"
                            % (run["state"].get("instances"),))
        if len(run["first"]["geometries"]) != 2:
            problems.append("the batch names %d asset geometry instance(s), expected 2: %s"
                            % (len(run["first"]["geometries"]), fold(run["first"]["text"])))
        elif run["first"]["geometries"][0] == run["first"]["geometries"][1]:
            problems.append("both instances answer with the same asset geometry (#%d), so this arm is about one"
                            " asset geometry and not two" % run["first"]["geometries"][0])
        if run["first"]["skins"] != 2:
            problems.append("the first beat wrote %d instance(s), expected 2 (nothing to carry over yet)"
                            % (run["first"]["skins"],))
        for tag in ("second", "third"):
            if run[tag]["skins"] != 0:
                problems.append("the %s beat wrote %d instance(s) with nothing moved in between, expected 0: the two"
                                " instances' bytes are each other's second copy, so they are written again"
                                % (tag, run[tag]["skins"]))
        self.assertEqual(problems, [], "\n".join(problems) + "\n" + fold(run["second"]["text"]))
        print("[T308] D: geometries %r, skins %r / %r / %r"
              % (run["first"]["geometries"], run["first"]["skins"], run["second"]["skins"], run["third"]["skins"]))

    def test_the_two_geometries_stay_the_same_over_beats(self):
        run = self.measured
        self.assertEqual(run["second"]["geometries"], run["first"]["geometries"],
                         "the second beat points at other asset geometries (%r -> %r) although neither model"
                         " changed: the geometry slots were rebuilt"
                         % (run["first"]["geometries"], run["second"]["geometries"]))
        self.assertEqual(run["third"]["geometries"], run["first"]["geometries"],
                         "the third beat points at other asset geometries (%r -> %r)"
                         % (run["first"]["geometries"], run["third"]["geometries"]))
        print("[T308] E: the slots hold over three beats: %r" % (run["third"]["geometries"],))


if __name__ == "__main__":
    unittest.main(verbosity=2)
