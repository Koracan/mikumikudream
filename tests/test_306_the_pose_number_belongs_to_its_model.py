#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 03：逐模型的姿态号（下一张票按实例认姿态的前置），以及"把这一笔拿回去"之后逐位不变。

一台无窗口宿主，同一份产品自己存出来的两模型工程（物理与帧缓存都关着，tests/two_model_project_support.py）：
开工程 -> 读基线 -> 给模型 1（身份 #2）那根**没有轨**的骨在会话站着的第 0 帧写一个键 -> 读 -> 撤销这一笔 ->
再读。写键在会话站着的那一帧上，于是"这一笔有没有动画面"是这一臂自己的前提。

五条判据：

一、逐模型各一个姿态号：两行都有 pose_serial，开工程之后各至少是 1（第一份姿态是 1 号）。
二、同一份姿态读两次答同一个号：没有任何东西动过的两次读数，两行的姿态号都不动（读一次不是一次姿态发布）。
三、编辑只让被编辑的那一份的姿态号前进：模型 0 的号不动，模型 1 的号涨；红里点名是第几份模型。
四、改回原值（撤销这一笔）之后：这一帧的内容摘要（六份流与姿态水印合成的那一枚）与装配那一批字节的
   sha256 都与改动前逐字相同，模型 0 的姿态号仍是基线那一个。
五、反证两臂：
   a) 产品级注入 $MMDM_MODEL_POSE_SERIAL_FROM_THE_BATCH=1：每一行改报那个合并号（两行同数），第三条必红
      并点名模型 0；同一份判据在不注入时是绿的。
   b) 把一份好读数里模型 0 的姿态号改大（改答案里的值）：第三条必红并点名模型 0。

期望值从哪来：场景里有几份模型、它们是谁由读数自己那两格回答；"这一笔真的动了画面"由这一臂自己的两份内容
摘要不同回答（不是本模块自己算的）；"改回去逐位相同"由同一份摘要与装配字节的 sha256 逐字相等回答。

判不了什么

- 不判墙钟。
- 不判绝对姿态号：它只增不减，起点是开会话那一次发布，本模块只判"动了没动"。
- 不判装配侧按实例跳过蒙皮：那是下一张票（04）——这一票只把逐模型那一个号交给它。
- 不判墙钟与阈值：一条也没有。
"""
import json
import os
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
TMP = tmp_root.tmp_dir("t306-per-model-pose-serial")
MODEL = os.path.join("assets", "fixtures", "single-joint-pendulum.pmx")
MOTION = os.path.join("assets", "fixtures", "single-joint-pendulum.vmd")
#: 那一根"没有轨"的骨：这一份动作只驱动 支点，所以 棒 上写一个键等于新建一条 BoneTrack。
BONE = "\u68d2"
#: 写在会话站着的那一帧（工程存的是第 0 帧）：这一笔因此动了这一帧的画面。
FRAME = 0
POSITION = "0.1,0,0"
FIRST_IDENTITY = "#1"
SECOND_IDENTITY = "#2"
#: 反证：每一行改报那个合并的姿态号（这一票之前的形状）。
POSE_INJECTION = "MMDM_MODEL_POSE_SERIAL_FROM_THE_BATCH"
INJECTIONS = ("MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
              "MMDM_RESTORE_BYPASS", "MMDM_TAKEOVER_BYPASS", "MMDM_TIMELINE_CACHE_CORRUPT",
              "MMDM_TIMELINE_TIME_BASE", "MMDM_MODEL_IDENTITY_FROM_POSITION",
              "MMDM_MODEL_COUNTS_FROM_THE_BATCH", "MMDM_MODEL_SLOTS_FROM_THE_BATCH", POSE_INJECTION)


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def edit_line(identity):
    """这一趟写的那一条产品命令（逐字）：给没有轨的骨在会话站着的那一帧写一个键。"""
    return ("mmdm.invoke_operator('set_controller_value', name=%r, frame=%d, position=%r, model=%r)['data']"
            % (BONE, FRAME, POSITION, identity))


def bone_without_a_track():
    """要写键的那根骨：动作字节里没有轨的那一根（期望值来自资产字节，不是本模块自己造）。"""
    parsed = fb.vmd(fb.read_bytes(os.path.join(ROOT, MOTION)))
    driven = set(key["name"] for key in parsed["bone_keys"])
    if BONE in driven:
        raise AssertionError("the motion %s already drives the bone this module writes on (%r): a key there would"
                             " land in an existing track - this module's knob is 'write a key on a bone that has no"
                             " track at all'" % (MOTION, BONE))
    return BONE


def ask(port, operator, **params):
    return port.ask_json({"op": "run_operator", "operator": operator, "context": "invoke",
                          "params": dict((name, str(value)) for name, value in params.items())})


def rows_of(answer, where):
    cell = (answer.get("data") or {}).get("model_usage_rows")
    try:
        rows = json.loads(cell or "null")
    except ValueError:
        rows = None
    if not isinstance(rows, list) or not rows:
        raise AssertionError("%s: the model_usage reading carries no per-model rows (it reads %r, the log says %s)"
                             % (where, cell, fold(answer.get("text") or "")))
    return rows


def pose_numbers(answer, where):
    numbers = []
    for index, row in enumerate(rows_of(answer, where)):
        value = row.get("pose_serial")
        if not isinstance(value, int) or isinstance(value, bool):
            raise AssertionError("%s: model_usage[%d] carries no whole number in 'pose_serial' (it reads %r): every"
                                 " model answers with its own pose number" % (where, index, row))
        numbers.append(value)
    return numbers


def frame_digest(host, where):
    """这一帧的内容摘要（六份流与姿态水印合成的那一枚）：它是"逐位结果"的读数。"""
    answer = ask(host, "digest", scope="frame", frame=FRAME, start_frame=FRAME, preview="export")
    if answer.get("refused") or not answer.get("ok"):
        raise AssertionError("%s: the frame digest was refused: %s"
                             % (where, fold(answer.get("refusal") or answer.get("text") or "")))
    value = (answer.get("data") or {}).get("digest_value")
    if not isinstance(value, str) or not value.strip():
        raise AssertionError("%s: the digest reading carries no digest_value (it reads %r)" % (where, value))
    return value


def upload_bytes(host, where):
    """装配交出来的那一批字节的 sha256：蒙皮真的跑过才有这一格。"""
    answer = ask(host, "appearance")
    if answer.get("refused") or not answer.get("ok"):
        raise AssertionError("%s: the appearance reading was refused: %s"
                             % (where, fold(answer.get("refusal") or answer.get("text") or "")))
    data = answer.get("data") or {}
    value = data.get("upload_batch_sha256")
    if not isinstance(value, str) or not value.strip():
        raise AssertionError("%s: the appearance reading carries no upload_batch_sha256 (it reads %r)"
                             % (where, value))
    return value


_PROJECT = {}


def the_two_model_project():
    if _PROJECT:
        return _PROJECT["path"]
    sandbox = os.path.join(TMP, "setup")
    os.makedirs(sandbox, exist_ok=True)
    target = os.path.join(sandbox, "two-instances.project.json")
    _PROJECT["path"] = two_instance_project(target, MMDM, os.path.join(ROOT, MODEL), os.path.join(ROOT, MOTION),
                                            sandbox)
    return _PROJECT["path"]


def measure(injection=False):
    """一台无窗口宿主：开工程 -> 基线 -> 给模型 1 写一个键 -> 读写 -> 撤销 -> 再读。"""
    label = "edit-and-undo" + ("-injected" if injection else "")
    host = PortOnAHostWithNoWindow(label, env={POSE_INJECTION: "1"} if injection else None)
    try:
        opened = ask(host, "open_project", path=the_two_model_project())
        if not opened.get("ok"):
            raise AssertionError("%s: the two-model project did not open: %s"
                                 % (label, fold(opened.get("text") or json.dumps(opened))))
        state = ask(host, "state").get("data") or {}
        reading = {"state": state}
        reading["before"] = ask(host, "model_usage")
        reading["digest_before"] = frame_digest(host, label + " before the edit")
        reading["bytes_before"] = upload_bytes(host, label + " before the edit")
        reading["before_again"] = ask(host, "model_usage")
        beat = host.ask_json({"op": "run_script", "script": "import mmdm\n" + edit_line(SECOND_IDENTITY)})
        if beat.get("refused") or not beat.get("ok"):
            raise AssertionError("%s: the edit this run writes was refused: %s"
                                 % (label, fold(beat.get("refusal") or json.dumps(beat))))
        reading["after_edit"] = ask(host, "model_usage")
        reading["digest_after_edit"] = frame_digest(host, label + " after the edit")
        step = ask(host, "undo")
        if step.get("refused") or not step.get("ok"):
            raise AssertionError("%s: the edit could not be taken back: %s"
                                 % (label, fold(step.get("refusal") or step.get("text") or "")))
        reading["after_undo"] = ask(host, "model_usage")
        reading["digest_after_undo"] = frame_digest(host, label + " after the undo")
        reading["bytes_after_undo"] = upload_bytes(host, label + " after the undo")
        return reading
    finally:
        host.close()


_RUNS = {}


def a_run(injection=False):
    if injection not in _RUNS:
        _RUNS[injection] = measure(injection)
    return _RUNS[injection]


def premise_problems(run, where):
    problems = []
    state = run["state"]
    if state.get("instances") != 2:
        problems.append("%s: the scene holds %r instance(s), and this module needs two"
                        % (where, state.get("instances")))
    if (state.get("model_order") or []) != [FIRST_IDENTITY, SECOND_IDENTITY]:
        problems.append("%s: the scene's identities are %r, and this module names %r"
                        % (where, state.get("model_order"), [FIRST_IDENTITY, SECOND_IDENTITY]))
    if state.get("profile") != "none" or state.get("physics") is not False:
        problems.append("%s: this run is not the physics-free one the project spells (profile=%r physics=%r): the"
                        " bytes of a frame would then carry a world this store was not saved with"
                        % (where, state.get("profile"), state.get("physics")))
    if run["digest_before"] == run["digest_after_edit"]:
        problems.append("%s: the edit at frame %d left this frame's digest where it was (%s): this run's knob does"
                        " not move the picture, so nothing below it can be judged"
                        % (where, FRAME, run["digest_before"]))
    return problems


def numbers_problems(run, where):
    """一、二：逐模型各一个号；同一份姿态读两次答同一个号。"""
    problems = []
    before = pose_numbers(run["before"], where + " the first read")
    again = pose_numbers(run["before_again"], where + " the second read")
    if len(before) != 2:
        problems.append("%s: the reading carries %d pose number(s) for a two-model project: one per model"
                        % (where, len(before)))
    for index, value in enumerate(before):
        if value < 1:
            problems.append("%s: model %d reports pose_serial=%d on the first read: the first pose it publishes is"
                            " its first number" % (where, index, value))
    if before != again:
        problems.append("%s: two readings of the same pose answered %r then %r: reading the account is not a pose"
                        " publish, so no number may move" % (where, before, again))
    return problems


def only_the_edited_model_moved_problems(run, where):
    """三：编辑只让被编辑的那一份的姿态号前进。"""
    problems = []
    before = pose_numbers(run["before"], where + " before the edit")
    after = pose_numbers(run["after_edit"], where + " after the edit")
    for index in (0, 1):
        if index >= len(before) or index >= len(after):
            continue
        if index == 0 and after[index] != before[index]:
            problems.append("%s: model 0's pose number moved (%d -> %d) although the edit named only model 1: one"
                            " model's pose publish moved another model's number, so the number is the batch's"
                            % (where, before[index], after[index]))
        if index == 1 and after[index] <= before[index]:
            problems.append("%s: model 1's pose number did not move (%d -> %d) although the edit changed this"
                            " frame's picture: its publish was not counted"
                            % (where, before[index], after[index]))
    return problems


def unchanged_after_the_undo_problems(run, where):
    """四：把这一笔拿回去之后，这一帧的摘要与那一批字节逐字回到改动前。"""
    problems = []
    if run["digest_after_undo"] != run["digest_before"]:
        problems.append("%s: this frame's digest after the undo is %s, and it read %s before the edit: taking the"
                        " key back did not give back the same bytes (the pose watermark is one of the streams that"
                        " digest covers)" % (where, run["digest_after_undo"], run["digest_before"]))
    if run["bytes_after_undo"] != run["bytes_before"]:
        problems.append("%s: the assembled batch after the undo has sha256 %s, and it read %s before the edit: the"
                        " vertices are not the bytes they were"
                        % (where, run["bytes_after_undo"], run["bytes_before"]))
    before = pose_numbers(run["before"], where + " before the edit")
    after = pose_numbers(run["after_undo"], where + " after the undo")
    if before and after and after[0] != before[0]:
        problems.append("%s: model 0's pose number is %d after the undo and read %d before the edit, although its"
                        " pose was never published as another one: its number does not answer its own pose"
                        % (where, after[0], before[0]))
    return problems


class ThePoseNumberBelongsToItsModelTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        bone_without_a_track()
        cls.measured = a_run()

    def test_every_model_answers_with_its_own_pose_number(self):
        """一、二：逐模型各一个号；同一份姿态读两次同一个号。"""
        problems = premise_problems(self.measured, "this run") + numbers_problems(self.measured, "this run")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T306] A: poses %r then %r; digest %s"
              % (pose_numbers(self.measured["before"], "before"),
                 pose_numbers(self.measured["before_again"], "again"),
                 self.measured["digest_before"]))

    def test_only_the_edited_model_pose_number_moves(self):
        """三：模型 0 的号不动，模型 1 的号涨。"""
        problems = only_the_edited_model_moved_problems(self.measured, "this run")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T306] B: %r -> %r"
              % (pose_numbers(self.measured["before"], "before"),
                 pose_numbers(self.measured["after_edit"], "after the edit")))

    def test_taking_the_edit_back_gives_the_same_bytes(self):
        """四：撤销之后这一帧的摘要与那一批字节逐字相同。"""
        problems = unchanged_after_the_undo_problems(self.measured, "this run")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T306] C: digest %s -> %s -> %s; bytes %s -> %s"
              % (self.measured["digest_before"], self.measured["digest_after_edit"],
                 self.measured["digest_after_undo"], self.measured["bytes_before"],
                 self.measured["bytes_after_undo"]))


class TheBatchPoseNumberGoesRedTest(unittest.TestCase):
    """五：反证两臂 —— 一个号报给每一份（产品级注入）与改过一份读数。"""

    def test_the_injection_that_reports_one_pose_number_is_red(self):
        control = a_run()
        injected = a_run(injection=True)
        self.assertEqual(only_the_edited_model_moved_problems(control, "the good run"), [],
                         "the control arm is not green: the counter-proof would spin on nothing")
        red = only_the_edited_model_moved_problems(injected, "the injected run")
        self.assertTrue(red, "one pose number handed to every model is still judged as one per model: the"
                             " per-model number is judged by nothing")
        self.assertIn("model 0", " ".join(red))
        print("[T306] D: injected %r -> %r -> %s"
              % (pose_numbers(injected["before"], "the injected run"),
                 pose_numbers(injected["after_edit"], "the injected run"), red[0][:180]))

    def test_a_doctored_pose_number_of_model_0_is_red(self):
        good = a_run()
        after = json.loads(json.dumps(good["after_edit"]))
        rows = json.loads(after["data"]["model_usage_rows"])
        rows[0]["pose_serial"] += 1
        after["data"]["model_usage_rows"] = json.dumps(rows)
        red = only_the_edited_model_moved_problems({"before": good["before"], "after_edit": after},
                                                   "a doctored reading")
        self.assertTrue(red, "a reading that says model 0 published another pose after an edit of model 1 is still"
                             " judged as fine")
        self.assertIn("model 0", " ".join(red))
        print("[T306] E: %s" % red[0][:180])


if __name__ == "__main__":
    unittest.main(verbosity=2)
