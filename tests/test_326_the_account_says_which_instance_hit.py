#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 03 的上传账：逐实例说明（哪一份命中、为什么重传）。

一台无窗口宿主（tests/windowless_host_support.py），开产品自己存出来的两模型工程
（tests/two_model_project_support.py），读 appearance 那一句话里的两格：instance_streams（每一条实例这一拍的
顶点流是写了还是命中了，按场景次序）与 instance_stream_whys（凭什么这么判）。读三拍：刚开工程、什么都不动、
只给模型 1（身份 #2）那根没有轨的骨写一个键之后。

四条判据：

一、一条实例一格：两格的长度都等于场景的实例数，两格一样长；写了的行数等于同一句话里既有的那一格
   vertex_stream_writes（同一个来源的第四个读者，它由 tests/test_309 判）。
二、什么都不动的那一拍：两份都命中（没有一行是 written）。
三、只动模型 1 的那一拍：一份命中 + 一份重传 —— 这就是票面点名的那一格。
四、反证两臂：
   a) 产品级注入 $MMDM_VIEWPORT_POSE_IDENTITY_FROM_THE_BATCH=1（逐实例身份退回整批那一个号）：第三条必红
      （两份都重传）；同一份判据在不注入时是绿的；两臂交出来的那一批字节逐字相同（sha256 一格不动）。
   b) 把一份好读数里的模型 0 那一行改成 written（改答案里的值）：第二条必红。

期望值从哪来：实例数与它们的身份由 state 读数回答；"这一笔真的动了画面"由这一臂自己那两份批次 sha256 不同
回答（不是本模块自己算的）。

判不了什么

- 不判那一格凭什么（instance_stream_whys 的取值）：它是产品自己的判词，随票 04 换成逐实例版本那一套；本模块
  只判它非空、与实例同数，不判它写着哪个词。
- 不判 GPU 真的传了多少字节：那是上传账（viewport_ledger）那几格，它们要真窗口；这一条只判装配这一侧的说明。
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

import fixture_bytes as fb  # noqa: E402
import tmp_root  # noqa: E402
from two_model_project_support import two_instance_project  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402
import test_133_the_first_windowless_host as windowless  # noqa: E402

MMDM = windowless.MMDM
TMP = tmp_root.tmp_dir("t326-instance-stream-standings")
MODEL = os.path.join("assets", "fixtures", "single-joint-pendulum.pmx")
MOTION = os.path.join("assets", "fixtures", "single-joint-pendulum.vmd")
BONE = "\u68d2"
FRAME = 5
POSITION = "0.1,0,0"
SECOND_IDENTITY = "#2"
BATCH_INJECTION = "MMDM_VIEWPORT_POSE_IDENTITY_FROM_THE_BATCH"
INJECTIONS = ("MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
              "MMDM_RESTORE_BYPASS", "MMDM_TAKEOVER_BYPASS", "MMDM_TIMELINE_CACHE_CORRUPT",
              "MMDM_TIMELINE_TIME_BASE", "MMDM_MODEL_IDENTITY_FROM_POSITION", "MMDM_MODEL_COUNTS_FROM_THE_BATCH",
              "MMDM_MODEL_SLOTS_FROM_THE_BATCH", "MMDM_MODEL_POSE_SERIAL_FROM_THE_BATCH",
              "MMDM_CACHE_COUNTS_FROM_THE_BATCH", "MMDM_SUMMARY_SKINS_STAY_UNCOUNTED",
              "MMDM_VIEWPORT_POSE_IDENTITY", "MMDM_VIEWPORT_CORRUPT_VERTEX", "MMDM_ASSET_KEY_FROM_PATH_ONLY",
              BATCH_INJECTION)
STANDING = re.compile(r"instance_streams=(?P<states>-|[a-z]+(?:,[a-z]+)*) "
                      r"instance_stream_whys=(?P<whys>-|[a-z_]+(?:,[a-z_]+)*)")
WRITTEN_STREAMS = re.compile(r"vertex_stream_writes=(?P<written>\d+)")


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
    if answer.get("refused") or not answer.get("ok"):
        raise AssertionError("%s: the appearance reading was refused: %s"
                             % (where, fold(answer.get("text") or json.dumps(answer))))
    text = answer.get("text") or ""
    found = STANDING.search(text)
    if found is None:
        raise AssertionError("%s: the appearance answer carries no per-instance cell (it should read"
                             " instance_streams=... instance_stream_whys=...): %s" % (where, fold(text)))
    states = [] if found.group("states") == "-" else found.group("states").split(",")
    whys = [] if found.group("whys") == "-" else found.group("whys").split(",")
    written = WRITTEN_STREAMS.search(text)
    data = answer.get("data") or {}
    batch = data.get("upload_batch_sha256")
    if not isinstance(batch, str) or not batch.strip():
        raise AssertionError("%s: the appearance reading carries no upload_batch_sha256 (it reads %r)"
                             % (where, batch))
    return {"states": states, "whys": whys,
            "written": int(written.group("written")) if written is not None else None,
            "batch": batch, "text": text}


_PROJECT = {}


def the_two_model_project():
    if _PROJECT:
        return _PROJECT["path"]
    sandbox = os.path.join(TMP, "setup")
    os.makedirs(sandbox, exist_ok=True)
    _PROJECT["path"] = two_instance_project(os.path.join(sandbox, "two-instances.project.json"), MMDM,
                                            os.path.join(ROOT, MODEL), os.path.join(ROOT, MOTION), sandbox)
    return _PROJECT["path"]


def measure(injection=False):
    label = "t326-" + ("injected" if injection else "plain")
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


def instances_of(run, where):
    count = run["state"].get("instances")
    if count != 2:
        raise AssertionError("%s: the scene holds %r instance(s), and this module needs two" % (where, count))
    return count


def shape_problems(run, where):
    """一：一条实例一格，而且写了的行数与同一句话里那一格同数。"""
    problems = []
    count = instances_of(run, where)
    for name in ("first", "second", "third"):
        beat = run[name]
        if len(beat["states"]) != count:
            problems.append("%s the %s beat: %d row(s) for %d instance(s): one cell per instance in scene order"
                            % (where, name, len(beat["states"]), count))
        if len(beat["whys"]) != len(beat["states"]):
            problems.append("%s the %s beat: %d why cell(s) for %d row(s): every row says what decided it"
                            % (where, name, len(beat["whys"]), len(beat["states"])))
        if any(not one.strip() for one in beat["whys"]):
            problems.append("%s the %s beat: a row carries an empty why (%r)" % (where, name, beat["whys"]))
        written = [state for state in beat["states"] if state == "written"]
        if beat["written"] is not None and len(written) != beat["written"]:
            problems.append("%s the %s beat: %d row(s) say written and vertex_stream_writes reads %d: the same"
                            " record has one answer" % (where, name, len(written), beat["written"]))
    return problems


def quiet_problems(run, where):
    """二：什么都不动的那一拍，两份都命中。"""
    problems = []
    states = run["second"]["states"]
    if any(state != "hit" for state in states):
        problems.append("%s: the beat with nothing moved reads %r: not one instance's vertex stream is written"
                        " again" % (where, states))
    return problems


def one_moved_problems(run, where):
    """三：只动模型 1 的那一拍 = 一份命中 + 一份重传。"""
    problems = []
    states = run["third"]["states"]
    hits = [state for state in states if state == "hit"]
    written = [state for state in states if state == "written"]
    if len(hits) != 1 or len(written) != 1:
        problems.append("%s: the beat after an edit that named only model 1 reads %r (hits %d, written %d), expected"
                        " one hit and one written: the other instance's pose did not move, so its bytes are the"
                        " ones the batch already holds" % (where, states, len(hits), len(written)))
    return problems


class TheInstanceStreamStandingTest(unittest.TestCase):
    """一、二、三：一条实例一格，静的那一拍全命中，只动一份的那一拍一份命中一份重传。"""

    @classmethod
    def setUpClass(cls):
        bone_without_a_track()
        cls.measured = a_run()

    def test_the_cell_says_which_instance_hit_and_which_one_was_written(self):
        run = self.measured
        problems = shape_problems(run, "this run") + quiet_problems(run, "this run")
        problems += one_moved_problems(run, "this run")
        self.assertEqual(problems, [], "\n".join(problems) + "\n" + fold(run["third"]["text"]))
        print("[T326] A: %r -> %r -> %r (whys %r), batch %s"
              % (run["first"]["states"], run["second"]["states"], run["third"]["states"],
                 run["third"]["whys"], run["third"]["batch"][:16]))

    def test_the_edit_really_moved_the_picture_and_the_still_beat_kept_it(self):
        run = self.measured
        problems = []
        if run["first"]["batch"] == run["third"]["batch"]:
            problems.append("the edit wrote a key and the assembled batch is the same one (%s): this run's knob"
                            " does not move the picture, so the row below it proves nothing"
                            % run["first"]["batch"])
        if run["second"]["batch"] != run["first"]["batch"]:
            problems.append("the beat with nothing moved assembled another batch (%s -> %s): the premise of the"
                            " all-hit arm is that the bytes did not move"
                            % (run["first"]["batch"], run["second"]["batch"]))
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T326] B: batch %s -> %s -> %s"
              % (run["first"]["batch"][:16], run["second"]["batch"][:16], run["third"]["batch"][:16]))


class TheWholeBatchIdentityGoesRedTest(unittest.TestCase):
    """四：反证两臂。"""

    def test_the_batch_identity_injection_is_red(self):
        control = a_run()
        injected = a_run(injection=True)
        self.assertEqual(one_moved_problems(control, "the good run"), [],
                         "the control arm is not green: the counter-proof would spin on nothing")
        red = one_moved_problems(injected, "the injected run")
        self.assertTrue(red, "one model's pose moving still writes every instance's stream and the per-instance"
                             " cell does not say so")
        #   注入换的是"凭什么判"那一半，不是第一批交出去的字节：第一拍两臂都不可能从上一批拿，
        #   所以那一批的 sha256 逐字相同（从第三拍起，被打回的那一臂把一份本来可以沿用上一批的实例重写了一遍，
        #   那一份带的版本号因此是这一拍的 —— 那是"退回整批身份"这件事本身，不是另一份字节）。
        self.assertEqual(control["first"]["batch"], injected["first"]["batch"],
                         "the injection assembled another first batch of bytes: it is only allowed to change which"
                         " arm decided the stream")
        print("[T326] C: injected %r -> %s" % (injected["third"]["states"], red[0][:220]))

    def test_a_doctored_row_is_red(self):
        good = a_run()
        doctored = json.loads(json.dumps(good))
        doctored["third"] = dict(good["third"])
        doctored["third"]["states"] = ["written", "written"]
        red = one_moved_problems(doctored, "a doctored reading")
        self.assertTrue(red, "a reading that says both instances were written is still judged as one hit")
        print("[T326] D: %s" % red[0][:220])


if __name__ == "__main__":
    unittest.main(verbosity=2)
