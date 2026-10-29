#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 05：这一拍写了几份实例的顶点流 —— 一格读数。

现场一台无窗口宿主，开产品自己存出来的两模型工程（tests/two_model_project_support.py，模型那一段的唯一读者
仍是 test_248）；旋钮与票 04 同一个：给模型 1（身份 #2）那根没有轨的骨写一个键。读的是 appearance 那句话里
的三格：skin_count、skin_count_by_model、vertex_stream_writes。

四条判据：

一、这一格在：同一句话里报得出它，而且它与合计、与逐模型那几行是同一个数（同一次写入只记一处，三格都是
   那条记录的读者）。
二、什么都不动的那一拍读 0；只动模型 1 的那一拍读 1（不是 2）。
三、反证（产品级注入 $MMDM_VIEWPORT_POSE_IDENTITY_FROM_THE_BATCH=1）：逐实例身份退回整批号，第二条必红。
四、反证（改答案里的值）：把一份好读数里那一格改成 2，第二条必红。

期望值从哪来：场景里有几份模型由读数自己那两格（instances / model_order）回答；"这一根骨没有轨"由动作文件
的字节回答（fixture_bytes）。

判不了什么

- 不判那本上传账里的同一格（`viewport_ledger` 的 JSON 也带一格 `vertex_stream_writes`）：那条读数要真窗口，
  这一条只在外观读数那一句上判；账里那一格与这一格同源，但这一条不为它作证。
- 不判 GPU 传了多少字节：这一批之后上传仍是整条流的量。
- 不判墙钟。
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
from two_model_project_support import two_instance_project  # noqa: E402 —— 两模型工程那一条拼法的唯一实现
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402 —— 无窗口宿主的唯一 harness
import test_133_the_first_windowless_host as windowless  # noqa: E402 —— 宿主是哪一份二进制

MMDM = windowless.MMDM
TMP = tmp_root.tmp_dir("t309-how-many-vertex-streams")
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
#: 这一票要判的那一格，连同它旁边那两格（同一个来源的三个读者）。
THE_THREE_CELLS = re.compile(r"skin_count=(?P<count>\d+) skin_count_by_model=(?P<rows>-|[0-9]+(?:,[0-9]+)*) "
                             r"vertex_stream_writes=(?P<written>\d+)")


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


def ask(port, operator, **params):
    return port.ask_json({"op": "run_operator", "operator": operator, "context": "invoke",
                          "params": dict((name, str(value)) for name, value in params.items())})


def appearance(port, where):
    answer = ask(port, "appearance")
    if not answer.get("ok"):
        raise AssertionError("%s: the appearance reading was refused: %s"
                             % (where, fold(answer.get("text") or json.dumps(answer))))
    text = answer.get("text") or ""
    found = THE_THREE_CELLS.search(text)
    if found is None:
        raise AssertionError("%s: the appearance answer carries no 'this beat wrote how many vertex streams' cell"
                             " next to the two skin cells (it should read skin_count=... skin_count_by_model=..."
                             " vertex_stream_writes=...): %s" % (where, fold(text)))
    rows = None if found.group("rows") == "-" else [int(one) for one in found.group("rows").split(",")]
    return {"skins": int(found.group("count")), "rows": rows, "written": int(found.group("written")),
            "text": text}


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
    label = "t309-" + ("injected" if injection else "plain")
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


def one_number_problems(reading, where):
    """一：那一格在，而且它与合计、与逐模型那几行是同一个数（同一次写入只记一处）。"""
    problems = []
    if reading["written"] != reading["skins"]:
        problems.append("%s: the beat says it wrote %d instance(s) of vertex stream and the skin total reads %d:"
                        " the two cells are two readers of the same record, so they cannot disagree"
                        % (where, reading["written"], reading["skins"]))
    rows = reading["rows"]
    if rows is None:
        if reading["written"] != 0:
            problems.append("%s: the beat wrote %d instance(s) and the per-model rows are empty: one row per model"
                            " that was written, or none at all" % (where, reading["written"]))
    elif sum(rows) != reading["written"]:
        problems.append("%s: the per-model rows sum to %d and the beat says it wrote %d instance(s): the rows are"
                        " that number, per model" % (where, sum(rows), reading["written"]))
    return problems


def the_beat_problems(run, where, expected):
    """二：什么都不动读 0，只动模型 1 读 1。"""
    beat = run["third"]
    problems = one_number_problems(beat, where)
    if beat["written"] != expected:
        problems.append("%s: the beat after an edit that named ONLY model 1 says it wrote %d instance(s) of vertex"
                        " stream, expected %d: the other model's pose did not move, so its stream was not written"
                        % (where, beat["written"], expected))
    return problems


class TheBeatSaysHowManyVertexStreamsItWroteTest(unittest.TestCase):
    """一、二：那一格在，而且它只数真的写了的那几份。"""

    @classmethod
    def setUpClass(cls):
        bone_without_a_track()
        cls.measured = a_run()

    def test_the_cell_is_one_of_the_readings_and_agrees_with_the_other_two(self):
        run = self.measured
        problems = []
        if run["state"].get("instances") != 2:
            problems.append("the scene holds %r instance(s), and this module needs two"
                            % (run["state"].get("instances"),))
        problems += one_number_problems(run["first"], "the first beat")
        problems += one_number_problems(run["second"], "the second beat")
        problems += one_number_problems(run["third"], "the beat after the edit")
        self.assertEqual(problems, [], "\n".join(problems) + "\n" + fold(run["third"]["text"]))
        print("[T309] A: written %r / %r / %r, skins %r / %r / %r, rows %r / %r / %r"
              % (run["first"]["written"], run["second"]["written"], run["third"]["written"],
                 run["first"]["skins"], run["second"]["skins"], run["third"]["skins"],
                 run["first"]["rows"], run["second"]["rows"], run["third"]["rows"]))

    def test_only_the_moved_instance_is_counted(self):
        run = self.measured
        problems = []
        if run["second"]["written"] != 0:
            problems.append("the second beat says it wrote %d instance(s) with nothing moved in between, expected 0"
                            % (run["second"]["written"],))
        problems += the_beat_problems(run, "the beat after the edit", 1)
        self.assertEqual(problems, [], "\n".join(problems) + "\n" + fold(run["third"]["text"]))
        print("[T309] B: written %r -> %r, rows %r" % (run["second"]["written"], run["third"]["written"],
                                                       run["third"]["rows"]))


class TheWholeBatchIdentityGoesRedTest(unittest.TestCase):
    """三、四：反证两臂。"""

    def test_the_batch_identity_injection_is_red(self):
        control = a_run()
        injected = a_run(injection=True)
        red = the_beat_problems(injected, "the injected run", 1)
        self.assertTrue(red, "one model's pose moving still writes every instance's stream and this cell does not"
                             " say so")
        self.assertEqual(the_beat_problems(control, "the good run", 1), [],
                         "the control arm is not green: the counter-proof would spin on nothing")
        print("[T309] C: injected written=%r (rows %r) -> %s"
              % (injected["third"]["written"], injected["third"]["rows"], red[0][:200]))

    def test_a_doctored_cell_is_red(self):
        good = a_run()
        doctored = dict(good)
        doctored["third"] = dict(good["third"])
        doctored["third"]["written"] = 2
        red = the_beat_problems(doctored, "a doctored reading", 1)
        self.assertTrue(red, "a reading that says two instances were written is still judged as fine")
        print("[T309] D: %s" % red[0][:200])


if __name__ == "__main__":
    unittest.main(verbosity=2)
