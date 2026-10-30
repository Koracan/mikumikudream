#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 04：逐实例说明里那一句凭什么 —— 命中的那一份说版本没变，重传的那一份说版本变了。

现场是一台无窗口宿主（tests/windowless_host_support.py），开产品自己存出来的两模型工程
（tests/two_model_project_support.py），读 appearance 那句话里的 instance_stream_whys（按场景次序，一条实例一句）。
旋钮与票 04 的其余两条同一个：给模型 1（身份 #2）那根没有轨的骨写一个键，只有那一份模型的姿态号动。

四条判据：

一、形状：一句一条实例，句里的词都来自那一族（姿态 / 这一份自己的版本 / 资产各一半），没有空句。
二、刚开工程的这一拍：两份都没有上一批可沿用，说明是 nothing_held。
三、什么都不动的那一拍：两份都说版本还是上一批那一个（version_held）—— 这是这一票换掉的那一半
   （原来那一格说的是整批那个摘要，改一份模型会让每一份都说"字节动了"）。
四、只动模型 1 的那一拍：命中的那一份说版本没变（version_held，没有 version_moved），重传的那一份说版本变了
   （version_moved，姿态那一半是 pose_moved）。

反证两臂：

a) 产品级注入 $MMDM_BONE_STREAM_VERSION_FROM_THE_BATCH=1（逐实例版本退回整批一个摘要）：第四条的命中那一句
   必红，红里点名判什么（命中那一行要说这一份的版本没变）、期望 version_held、实际拿到的那一句。同一份判据
   在不注入时是绿的。
b) 把一份好读数里那两句话对调（改答案里的值）：第四条必红。

期望值从哪来：场景里有几份模型、它们的身份由 state 读数回答；"这道编辑只动了模型 1"由 model_usage 那几行
自己报的姿态号回答；"哪一份命中了"由同一句话里 instance_streams 那一格回答（同一个来源的另一个读者）。

判不了什么

- 不判 GPU 那本上传账（那是 tests/test_329 与既有的 test_177 / test_178）。
- 不判这一句话的措辞之外的东西：它就是产品自己的判词，本模块只判它说的是哪一半（姿态 / 版本 / 资产）与
  产品的动作对得上。
- 不判算版本用了多久、读了多少行（那是 test_327）。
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
TMP = tmp_root.tmp_dir("t328-the-standing-says-version")
MODEL = os.path.join("assets", "fixtures", "single-joint-pendulum.pmx")
MOTION = os.path.join("assets", "fixtures", "single-joint-pendulum.vmd")
BONE = "\u68d2"
FRAME = 5
POSITION = "0.1,0,0"
FIRST_IDENTITY = "#1"
SECOND_IDENTITY = "#2"
#: 反证：逐实例版本退回整批一个摘要（这一票之前的形状）。
BATCH_VERSION = "MMDM_BONE_STREAM_VERSION_FROM_THE_BATCH"
INJECTIONS = ("MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
              "MMDM_RESTORE_BYPASS", "MMDM_TAKEOVER_BYPASS", "MMDM_TIMELINE_CACHE_CORRUPT",
              "MMDM_TIMELINE_TIME_BASE", "MMDM_MODEL_IDENTITY_FROM_POSITION",
              "MMDM_MODEL_COUNTS_FROM_THE_BATCH", "MMDM_MODEL_SLOTS_FROM_THE_BATCH",
              "MMDM_MODEL_POSE_SERIAL_FROM_THE_BATCH", "MMDM_VIEWPORT_POSE_IDENTITY",
              "MMDM_VIEWPORT_POSE_IDENTITY_FROM_THE_BATCH", "MMDM_VIEWPORT_CORRUPT_VERTEX",
              "MMDM_ASSET_KEY_FROM_PATH_ONLY", BATCH_VERSION)
STANDING = re.compile(r"instance_streams=(?P<states>-|[a-z]+(?:,[a-z]+)*) "
                      r"instance_stream_whys=(?P<whys>-|[a-z_]+(?:,[a-z_]+)*)")
#: 那一族词：姿态身份、这一份自己的版本、资产身份各一半；上一批什么都没拿着是另一句。
WORDS = frozenset(("nothing_held", "another_batch", "pose_held", "pose_moved",
                   "version_held", "version_moved", "asset_moved"))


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


def tokens_of(why):
    if why in ("nothing_held", "another_batch"):
        return [why]
    return why.split("_and_")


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
    return {"states": states, "whys": whys, "words": [tokens_of(one) for one in whys], "text": text}


def pose_numbers(port, where):
    answer = ask(port, "model_usage")
    cell = (answer.get("data") or {}).get("model_usage_rows")
    try:
        rows = json.loads(cell or "null")
    except ValueError:
        rows = None
    if not isinstance(rows, list) or not rows:
        raise AssertionError("%s: the model_usage reading carries no per-model rows (it reads %r)" % (where, cell))
    return [row.get("pose_serial") for row in rows]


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
    """一台无窗口宿主：开工程 -> 读两拍 -> 给模型 1 写一个键 -> 再读一拍。"""
    label = "t328-" + ("injected" if injection else "plain")
    for name in INJECTIONS:
        os.environ.pop(name, None)
    host = PortOnAHostWithNoWindow(label, env={BATCH_VERSION: "1"} if injection else None)
    try:
        opened = ask(host, "open_project", path=the_two_model_project())
        if not opened.get("ok"):
            raise AssertionError("%s: the two-model project did not open: %s"
                                 % (label, fold(opened.get("text") or json.dumps(opened))))
        reading = {"state": ask(host, "state").get("data") or {}}
        reading["first"] = appearance(host, label + " (the first beat)")
        reading["second"] = appearance(host, label + " (the second beat)")
        reading["poses_before"] = pose_numbers(host, label + " before the edit")
        beat = host.ask_json({"op": "run_script", "script": "import mmdm\n" + edit_line(SECOND_IDENTITY)})
        if beat.get("refused") or not beat.get("ok"):
            raise AssertionError("%s: the edit this arm writes was refused: %s"
                                 % (label, fold(beat.get("refusal") or json.dumps(beat))))
        reading["poses_after"] = pose_numbers(host, label + " after the edit")
        reading["third"] = appearance(host, label + " (the beat after the edit)")
        return reading
    finally:
        host.close()


_RUNS = {}


def a_run(injection=False):
    if injection not in _RUNS:
        _RUNS[injection] = measure(injection)
    return _RUNS[injection]


def shape_problems(run, where):
    problems = []
    if (run["state"].get("instances") or 0) != 2 or (run["state"].get("model_order") or []) != [FIRST_IDENTITY,
                                                                                              SECOND_IDENTITY]:
        problems.append("%s: the scene reads %r instance(s) with identities %r, and this module needs %r"
                        % (where, run["state"].get("instances"), run["state"].get("model_order"),
                           [FIRST_IDENTITY, SECOND_IDENTITY]))
    was, now = run["poses_before"], run["poses_after"]
    moved = [at for at in range(min(len(was), len(now))) if was[at] != now[at]]
    if moved != [1]:
        problems.append("%s: the edit moved the pose numbers %r -> %r, and this arm needs exactly model 1's number"
                        " to move" % (where, was, now))
    for name in ("first", "second", "third"):
        beat = run[name]
        if len(beat["whys"]) != len(beat["states"]) or len(beat["states"]) != 2:
            problems.append("%s the %s beat: %d why cell(s) for %d state(s), expected one of each per instance"
                            % (where, name, len(beat["whys"]), len(beat["states"])))
            continue
        for at, words in enumerate(beat["words"]):
            if not words:
                problems.append("%s the %s beat: row %d carries no word at all (%r)" % (where, name, at, beat["whys"]))
            for word in words:
                if word not in WORDS:
                    problems.append("%s the %s beat: row %d says %r, which is not one of the words this account uses"
                                    " (%s)" % (where, name, at, word, sorted(WORDS)))
    return problems


def first_beat_problems(run, where):
    problems = []
    if run["first"]["whys"] != ["nothing_held", "nothing_held"]:
        problems.append("%s: the first beat's rows read %r, expected ['nothing_held', 'nothing_held']: nothing is"
                        " carried over yet" % (where, run["first"]["whys"]))
    return problems


def quiet_beat_problems(run, where):
    problems = []
    for at, words in enumerate(run["second"]["words"]):
        if "version_held" not in words:
            problems.append("%s: the beat with nothing moved, row %d, says %r and not that this instance's version is"
                            " the one the batch already holds (version_held)" % (where, at, run["second"]["whys"][at]))
    return problems


def one_moved_problems(run, where):
    """只动模型 1：命中的那一行说版本没变，重传的那一行说版本变了。"""
    problems = []
    beat = run["third"]
    if beat["states"] != ["hit", "written"]:
        problems.append("%s: the beat after an edit that named only model 1 reads %r, expected ['hit', 'written']"
                        % (where, beat["states"]))
        return problems
    hit, written = beat["words"][0], beat["words"][1]
    if "version_held" not in hit:
        problems.append("%s: the hit row says %r and not that this instance's version did not change"
                        " (version_held): the row has to answer why THIS instance's bytes are still the device's,"
                        " not whether the whole batch moved" % (where, beat["whys"][0]))
    if "version_moved" in hit:
        problems.append("%s: the hit row says its version moved while the instance hit (%r)" % (where, beat["whys"][0]))
    if "version_moved" not in written:
        problems.append("%s: the written row says %r and not that a version was written that the batch did not hold"
                        " (version_moved)" % (where, beat["whys"][1]))
    if "version_held" in written:
        problems.append("%s: the written row says its version held while it was written again (%r)"
                        % (where, beat["whys"][1]))
    return problems


class TheStandingSaysTheVersionHeldTest(unittest.TestCase):
    """一、二、三、四：那一句话说的是这一份自己的版本（不是整批那一个摘要）。"""

    @classmethod
    def setUpClass(cls):
        bone_without_a_track()
        cls.measured = a_run()

    def test_every_row_says_which_half_decided_it(self):
        run = self.measured
        problems = shape_problems(run, "this run") + first_beat_problems(run, "this run")
        problems += quiet_beat_problems(run, "this run")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T328-A] whys %r -> %r" % (run["first"]["whys"], run["second"]["whys"]))

    def test_the_hit_row_says_the_version_did_not_change_and_the_written_one_says_it_did(self):
        run = self.measured
        problems = one_moved_problems(run, "this run")
        self.assertEqual(problems, [], "\n".join(problems) + "\n" + fold(run["third"]["text"]))
        print("[T328] A: %r -> %r" % (run["third"]["states"], run["third"]["whys"]))


class TheBatchVersionGoesRedTest(unittest.TestCase):
    """反证：整批一个摘要那一臂的第四条的命中那一句必红；对调一句话的那一份读数也红。"""

    def test_the_batch_version_injection_is_red(self):
        control = a_run()
        injected = a_run(injection=True)
        self.assertEqual(one_moved_problems(control, "the good run"), [],
                         "the control arm is not green: the counter-proof would spin on nothing")
        red = quiet_beat_problems(injected, "the injected run") + one_moved_problems(injected, "the injected run")
        self.assertTrue(red, "one summary covers every model again and the per-instance row still says its own"
                             " version held")
        print("[T328] B: injected whys %r -> %s" % (injected["third"]["whys"], red[0][:260]))

    def test_a_doctored_pair_of_rows_is_red(self):
        good = a_run()
        doctored = dict(good)
        doctored["third"] = dict(good["third"])
        doctored["third"]["whys"] = [good["third"]["whys"][1], good["third"]["whys"][0]]
        doctored["third"]["words"] = [good["third"]["words"][1], good["third"]["words"][0]]
        red = one_moved_problems(doctored, "a doctored reading")
        self.assertTrue(red, "a reading that swaps the hit row's and the written row's reasons is still judged as"
                             " fine")
        print("[T328] C: %s" % red[0][:220])


if __name__ == "__main__":
    unittest.main(verbosity=2)
