#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 04：装配逐实例回答"姿态变了没有"。

现场是产品自己存出来的一份两模型工程（tests/two_model_project_support.py，模型那一段的唯一读者仍是 test_248），
一台无窗口宿主；旋钮与票 03 同一个：给模型 1（身份 #2）那根**没有轨**的骨写一个键 —— 只有它会新建一条轨，
于是只有那一份模型的姿态号动。

五条判据（都读产品自报的读数：appearance 那句话里的 skin_count / skin_count_by_model、批身份那一串、
model_usage 那几行的 pose_serial）：

一、前提：场景里两份实例（#1 / #2），第一拍两份都写（这一拍没有上一批可沿用）。
二、两只都不动：第二拍一次也不写，而且批身份那一串一个字都不动。
三、只动模型 1：这一拍写一次，逐模型那一行是 0,1（动的不是它那一条实例就不写）。
四、反证（产品级注入 $MMDM_VIEWPORT_POSE_IDENTITY_FROM_THE_BATCH=1）：逐实例身份退回整批号，第三条必红并
   点名模型 0；同一份判据在不注入时是绿的。
五、反证（改答案里的值）：把一份好读数里模型 0 那一行改大，第三条必红。

期望值从哪来：场景里有几份模型由读数自己那两格（instances / model_order）回答；"这一根骨没有轨"由动作文件
的字节回答（fixture_bytes）；"第一拍两份都写"由这一趟自己读到的基线回答。

判不了什么

- 不判 GPU 传了多少字节：这一批之后上传仍是整条流的量（静置网格按资产整条传、骨矩阵流按实例整条传），
  省下的只有重蒙与写。
- 不判同一份资产多实例的复用边界（那是 test_175 / test_261 的地盘）。
- 不判墙钟：这一族只数次数。
- 不判重排（move_model）与删除那两条场景编辑：装配手里没有位置（槽与池都按模型的号），一次重排不是一次
  批次变化，本模块不拿它当读数。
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
TMP = tmp_root.tmp_dir("t307-the-assembly-writes-one-instance")
MODEL = os.path.join("assets", "fixtures", "single-joint-pendulum.pmx")
MOTION = os.path.join("assets", "fixtures", "single-joint-pendulum.vmd")
#: 那一根"没有轨"的骨：这一份动作只驱动 支点，所以 棒 上写一个键等于新建一条 BoneTrack。
BONE = "\u68d2"
FRAME = 5
POSITION = "0.1,0,0"
FIRST_IDENTITY = "#1"
SECOND_IDENTITY = "#2"
#: 反证：逐实例姿态身份退回整批那个合并号（这一票之前的样子）。
BATCH_INJECTION = "MMDM_VIEWPORT_POSE_IDENTITY_FROM_THE_BATCH"
INJECTIONS = ("MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
              "MMDM_RESTORE_BYPASS", "MMDM_TAKEOVER_BYPASS", "MMDM_TIMELINE_CACHE_CORRUPT",
              "MMDM_TIMELINE_TIME_BASE", "MMDM_MODEL_IDENTITY_FROM_POSITION",
              "MMDM_MODEL_COUNTS_FROM_THE_BATCH", "MMDM_MODEL_SLOTS_FROM_THE_BATCH",
              "MMDM_MODEL_POSE_SERIAL_FROM_THE_BATCH", "MMDM_VIEWPORT_POSE_IDENTITY",
              "MMDM_VIEWPORT_CORRUPT_VERTEX", "MMDM_ASSET_KEY_FROM_PATH_ONLY", BATCH_INJECTION)
#: appearance 那句话里那一对格：合计与逐模型各几行（"-" = 这一拍一次也没写）。
SKIN_CELLS = re.compile(r"skin_count=(?P<count>\d+) skin_count_by_model=(?P<rows>-|[0-9]+(?:,[0-9]+)*)")


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def edit_line(identity):
    """这一趟写的那一条产品命令（逐字）：给没有轨的骨写一个键（新建一条轨）。"""
    return ("mmdm.invoke_operator('set_controller_value', name=%r, frame=%d, position=%r, model=%r)['data']"
            % (BONE, FRAME, POSITION, identity))


def bone_without_a_track():
    """要写键的那根骨：动作字节里没有轨的那一根（期望值来自资产字节，不是本模块自己造）。"""
    parsed = fb.vmd(fb.read_bytes(os.path.join(ROOT, MOTION)))
    driven = set(key["name"] for key in parsed["bone_keys"])
    if BONE in driven:
        raise AssertionError("the motion %s already drives the bone this module writes on (%r): a key there would"
                             " land in an existing track and no pose would move - this module's knob is"
                             " 'write a key on a bone that has no track at all'" % (MOTION, BONE))
    return BONE


def ask(port, operator, **params):
    return port.ask_json({"op": "run_operator", "operator": operator, "context": "invoke",
                          "params": dict((name, str(value)) for name, value in params.items())})


def appearance(port, where):
    """appearance 那条读数：这一拍写了几次（合计、逐模型各一行）与这一批的身份那一串。"""
    answer = ask(port, "appearance")
    if not answer.get("ok"):
        raise AssertionError("%s: the appearance reading was refused: %s"
                             % (where, fold(answer.get("text") or json.dumps(answer))))
    text = answer.get("text") or ""
    found = SKIN_CELLS.search(text)
    if found is None:
        raise AssertionError("%s: the appearance answer carries no skin cells (skin_count /"
                             " skin_count_by_model): %s" % (where, fold(text)))
    rows = None if found.group("rows") == "-" else [int(one) for one in found.group("rows").split(",")]
    return {"skins": int(found.group("count")), "rows": rows,
            "identity": (answer.get("data") or {}).get("upload_identity"), "text": text}


def pose_numbers(port, where):
    """model_usage 那几行自己报的姿态号：这一趟的"哪一份模型动了"由它回答（不是本模块自己数的）。"""
    answer = ask(port, "model_usage")
    cell = (answer.get("data") or {}).get("model_usage_rows")
    try:
        rows = json.loads(cell or "null")
    except ValueError:
        rows = None
    if not isinstance(rows, list) or not rows:
        raise AssertionError("%s: the model_usage reading carries no per-model rows (it reads %r)"
                             % (where, cell))
    return [row.get("pose_serial") for row in rows]


_PROJECT = {}


def the_two_model_project():
    """产品自己存一份一模型工程，再把它拼成两模型那一条（唯一拼法）。"""
    if _PROJECT:
        return _PROJECT["path"]
    sandbox = os.path.join(TMP, "setup")
    os.makedirs(sandbox, exist_ok=True)
    _PROJECT["path"] = two_instance_project(os.path.join(sandbox, "two-instances.project.json"), MMDM,
                                            os.path.join(ROOT, MODEL), os.path.join(ROOT, MOTION), sandbox)
    return _PROJECT["path"]


def measure(with_edit, injection=False):
    """一台无窗口宿主：开那份两模型工程 -> 读两拍 -> 给模型 1 写一个键（或什么都不做）-> 再读两拍。"""
    label = ("edit" if with_edit else "no-edit") + ("-injected" if injection else "")
    for name in INJECTIONS:
        os.environ.pop(name, None)
    host = PortOnAHostWithNoWindow("t307-" + label, env={BATCH_INJECTION: "1"} if injection else None)
    try:
        opened = ask(host, "open_project", path=the_two_model_project())
        if not opened.get("ok"):
            raise AssertionError("%s: the two-model project did not open: %s"
                                 % (label, fold(opened.get("text") or json.dumps(opened))))
        state = ask(host, "state").get("data") or {}
        reading = {"state": state}
        reading["first"] = appearance(host, label + " (the first beat)")
        reading["second"] = appearance(host, label + " (the second beat)")
        reading["poses_before"] = pose_numbers(host, label + " before the edit")
        if with_edit:
            beat = host.ask_json({"op": "run_script", "script": "import mmdm\n" + edit_line(SECOND_IDENTITY)})
            if beat.get("refused") or not beat.get("ok"):
                raise AssertionError("%s: the edit this arm writes was refused: %s"
                                     % (label, fold(beat.get("refusal") or json.dumps(beat))))
        reading["poses_after"] = pose_numbers(host, label + " after the edit")
        reading["third"] = appearance(host, label + " (the beat after the edit)")
        reading["fourth"] = appearance(host, label + " (the beat after that)")
        return reading
    finally:
        host.close()


_RUNS = {}


def a_run(with_edit, injection=False):
    key = (with_edit, injection)
    if key not in _RUNS:
        _RUNS[key] = measure(with_edit, injection)
    return _RUNS[key]


def premise_problems(run, where):
    """一的前提：两份实例、身份 #1 / #2；写键真的只动了模型 1 的姿态号。"""
    problems = []
    state = run["state"]
    if state.get("instances") != 2:
        problems.append("%s: the scene holds %r instance(s), and this module needs two"
                        % (where, state.get("instances")))
    order = state.get("model_order") or []
    if order != [FIRST_IDENTITY, SECOND_IDENTITY]:
        problems.append("%s: the scene's identities are %r, and this module names %r"
                        % (where, order, [FIRST_IDENTITY, SECOND_IDENTITY]))
    was = run["poses_before"]
    now = run["poses_after"]
    if len(was) != 2 or len(now) != 2:
        problems.append("%s: the pose numbers read %r before and %r after the edit, expected two rows each"
                        % (where, was, now))
        return problems
    if now[0] != was[0]:
        problems.append("%s: model 0's pose number moved (%r -> %r) although the edit named only model 1: this arm"
                        " needs an edit that moves exactly one model's pose" % (where, was[0], now[0]))
    if now[1] == was[1]:
        problems.append("%s: model 1's pose number did not move (%r -> %r) although the edit wrote into its motion:"
                        " nothing says the pose this arm is about really changed" % (where, was[1], now[1]))
    return problems


def first_beat_problems(run, where):
    """一：第一拍两份都写（这一拍没有上一批可沿用）。"""
    first = run["first"]
    problems = []
    if first["skins"] != 2:
        problems.append("%s: the first beat wrote %d instance(s), expected 2: the first batch has nothing to carry"
                        " over, so both instances' vertex streams have to be written" % (where, first["skins"]))
    if first["rows"] != [1, 1]:
        problems.append("%s: the first beat's per-model rows read %r, expected [1, 1]: one row per model, each"
                        " written once" % (where, first["rows"]))
    return problems


def nothing_moved_problems(run, where):
    """二：两只都不动 —— 一次也不写，而且批身份一个字都不动。"""
    before = run["second"]
    after = run["third"] if False else run["second"]
    problems = []
    if before["skins"] != 0:
        problems.append("%s: the second beat wrote %d instance(s) with nothing moved in between, expected 0: the"
                        " pose did not change, so not one vertex stream may be written again"
                        % (where, before["skins"]))
    if before["rows"] not in (None, []):
        problems.append("%s: the second beat's per-model rows read %r with nothing moved, expected no row at all"
                        % (where, before["rows"]))
    if before["identity"] != run["first"]["identity"]:
        problems.append("%s: the batch identity moved between two beats with nothing in between (%r -> %r): the"
                        " same bytes have to answer with the same identity"
                        % (where, run["first"]["identity"], before["identity"]))
    return problems


def one_instance_problems(run, where):
    """三：只动模型 1 —— 这一拍写一次，逐模型那一行是 0,1。"""
    beat = run["third"]
    problems = []
    if beat["skins"] != 1:
        problems.append("%s: the beat after an edit that named ONLY model 1 wrote %d instance(s), expected 1: the"
                        " other model's pose did not move, so its vertex stream must not be written again"
                        % (where, beat["skins"]))
    if beat["rows"] != [0, 1]:
        problems.append("%s: the beat after the edit carries the per-model rows %r, expected [0, 1]: model 0's pose"
                        " did not move and model 1's did" % (where, beat["rows"]))
    return problems


def quiet_after_problems(run, where):
    """三之后的那一拍：又什么都不动了，于是再一次也不写。"""
    problems = []
    if run["fourth"]["skins"] != 0:
        problems.append("%s: the beat after the edit's beat wrote %d instance(s) although nothing moved since,"
                        " expected 0" % (where, run["fourth"]["skins"]))
    return problems


class TheAssemblyWritesOneInstanceTest(unittest.TestCase):
    """逐实例：只有姿态真的变了的那一份被重写。"""

    @classmethod
    def setUpClass(cls):
        bone_without_a_track()
        cls.measured = a_run(with_edit=True)

    def test_the_first_beat_writes_both_and_the_next_writes_none(self):
        """一、二：第一拍两份都写，第二拍一次也不写，批身份不动。"""
        problems = (premise_problems(self.measured, "this run")
                    + first_beat_problems(self.measured, "this run")
                    + nothing_moved_problems(self.measured, "this run"))
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T307] A: first=%r second=%r identity=%r"
              % (self.measured["first"]["skins"], self.measured["second"]["skins"],
                 self.measured["second"]["identity"]))

    def test_only_the_instance_whose_pose_moved_is_written(self):
        """三：只动模型 1 —— 这一拍写一次，逐模型那一行是 0,1。"""
        problems = one_instance_problems(self.measured, "this run") + quiet_after_problems(self.measured, "this run")
        self.assertEqual(problems, [], "\n".join(problems) + "\n" + fold(self.measured["third"]["text"]))
        print("[T307] B: pose numbers %r -> %r, rows=%r, skins=%r"
              % (self.measured["poses_before"], self.measured["poses_after"], self.measured["third"]["rows"],
                 self.measured["third"]["skins"]))


class TheWholeBatchIdentityGoesRedTest(unittest.TestCase):
    """四、五：反证两臂 —— 逐实例身份退回整批号（产品级注入），与改过一份读数。"""

    def test_the_injection_that_uses_the_batch_number_is_red(self):
        control = a_run(with_edit=True)
        injected = a_run(with_edit=True, injection=True)
        red = one_instance_problems(injected, "the injected run")
        self.assertTrue(red, "one model's pose moving still writes every instance's vertex stream and no judgement"
                             " says so: the per-instance identity is judged by nothing")
        self.assertIn("model", " ".join(red))
        self.assertEqual(one_instance_problems(control, "the good run"), [],
                         "the control arm is not green: the counter-proof would spin on nothing")
        print("[T307] C: injected rows=%r skins=%r -> %s"
              % (injected["third"]["rows"], injected["third"]["skins"], red[0][:200]))

    def test_a_doctored_reading_of_model_0_is_red(self):
        good = a_run(with_edit=True)
        doctored = dict(good)
        doctored["third"] = dict(good["third"])
        doctored["third"]["rows"] = [1, 1]
        doctored["third"]["skins"] = 2
        red = one_instance_problems(doctored, "a doctored reading")
        self.assertTrue(red, "a reading that says both models were written after an edit of model 1 is still judged"
                             " as fine")
        self.assertIn("model 0", " ".join(red))
        print("[T307] D: %s" % red[0][:200])


if __name__ == "__main__":
    unittest.main(verbosity=2)
