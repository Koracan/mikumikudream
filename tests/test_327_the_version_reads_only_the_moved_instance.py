#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 04：这一拍算骨矩阵流的版本读了多少行骨矩阵。

现场是一台无窗口宿主（tests/windowless_host_support.py），开产品自己存出来的工程
（tests/two_model_project_support.py 的一份模型存盘 + 产品自己的 add_model / save_project），读 appearance
那句话里新加的一格：version_read_bone_matrix_rows（这一拍算版本从多少行骨矩阵里算出来）。

四条判据：

一、两模型工程（两份都是四根骨）、只给模型 1（身份 #2）那根没有轨的骨写一个键：这一格 = 模型 1 的骨数 + 1
   = 5。整批那个摘要今天会读两份（10），所以 5 说明读的只有姿态动过的那一份。
二、把与这次编辑无关的那份模型（#1）的骨数翻倍（四根 -> 八根）：这一格仍是 5，不涨（整批会是 9 + 5 = 14）。
三、什么都不动的那一拍读 0：上一批那两份实例的版本都是沿用下来的，一行骨矩阵也不必读。
四、单模型工程：每一拍（刚开、不动、写键之后）的批次 sha256 与注入整批摘要那一臂逐字相同 —— 只有一份模型时
   逐实例那一串与整批那一串本来就是同一个；逐实例切分因此不换来另一份字节，设备那一侧的命中键也逐字不变，
   于是每拍传上去的行数与字节数不会多一次。注入换的只是这笔代价：什么都不动的两拍上它照旧每拍读一遍（0 对 5）。

反证两臂：

a) 产品级注入 $MMDM_BONE_STREAM_VERSION_FROM_THE_BATCH=1（逐实例版本退回整批一个摘要，这一票之前的形状）：
   第一条必红，红里点名判什么、期望 5、实际拿到全部模型的骨数（8+1 与 4+1 = 14）。同一份判据在不注入时是绿的。
b) 把一份好读数里的那一格改成整批那个数：第一条必红。

期望值从哪来：两份模型的骨数由资产字节回答（tests/fixture_bytes.py）；场景里有几份模型、它们的身份由 state
读数回答；"这道编辑只动了模型 1 的姿态号"由 model_usage 那几行自己报的姿态号回答。

判不了什么

- 不判 GPU 那本上传账（uploaded_bone_matrix_rows / uploaded_morph_weight_bytes）：那几格要真窗口，住在
  tests/test_329 与既有的 test_177 / test_178 里；这一条只判装配这一侧"算版本读了多少行"。
- 不判算一个摘要用了多久：这一格只数行，判的是读了多少，不是花了多少。
- 不判换资产几何（材质与几何身份）那一路：那是别的票。
- 全部实例都在动的情况逐实例切分没有收益，本模块不打算有，也不拿它当读数。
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
from two_model_project_support import save_one_model_project, two_instance_project  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402
import test_133_the_first_windowless_host as windowless  # noqa: E402

MMDM = windowless.MMDM
TMP = tmp_root.tmp_dir("t327-version-reads-one-model")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
PENDULUM = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
PENDULUM_MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
WIDE = os.path.join(FIXTURES, "structure-groups.pmx")
WIDE_MOTION = os.path.join(FIXTURES, "structure-groups.vmd")
#: 那一根"没有轨"的骨：这条动作只驱动 支点，所以在 棒 上写一个键等于新建一条 BoneTrack。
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
ROWS_CELL = re.compile(r"version_read_bone_matrix_rows=(?P<rows>-|\d+)")


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def bones_of(path):
    """这一份资产自己写了几根骨（期望值来自资产字节，不是产品的中间量）。"""
    return len(fb.pmx(fb.read_bytes(path))["bones"])


def edit_line(identity):
    return ("mmdm.invoke_operator('set_controller_value', name=%r, frame=%d, position=%r, model=%r)['data']"
            % (BONE, FRAME, POSITION, identity))


def bone_without_a_track():
    parsed = fb.vmd(fb.read_bytes(PENDULUM_MOTION))
    driven = set(key["name"] for key in parsed["bone_keys"])
    if BONE in driven:
        raise AssertionError("the motion %s already drives the bone this module writes on (%r): a key there would"
                             " land in an existing track and no pose would move" % (PENDULUM_MOTION, BONE))
    return BONE


def ask(port, operator, **params):
    return port.ask_json({"op": "run_operator", "operator": operator, "context": "invoke",
                          "params": dict((name, str(value)) for name, value in params.items())})


def appearance(port, where):
    """appearance 那条读数：这一拍算版本读了多少行，以及这一批的 sha256。"""
    answer = ask(port, "appearance")
    if answer.get("refused") or not answer.get("ok"):
        raise AssertionError("%s: the appearance reading was refused: %s"
                             % (where, fold(answer.get("text") or json.dumps(answer))))
    text = answer.get("text") or ""
    found = ROWS_CELL.search(text)
    if found is None:
        raise AssertionError("%s: the appearance answer carries no version row cell (it should read"
                             " version_read_bone_matrix_rows=...): %s" % (where, fold(text)))
    data = answer.get("data") or {}
    batch = data.get("upload_batch_sha256")
    if not isinstance(batch, str) or not batch.strip():
        raise AssertionError("%s: the appearance reading carries no upload_batch_sha256 (it reads %r)"
                             % (where, batch))
    identity = data.get("upload_identity")
    if not isinstance(identity, str) or not identity.strip():
        raise AssertionError("%s: the appearance reading carries no upload_identity (it reads %r)" % (where, identity))
    return {"rows": int(found.group("rows")), "batch": batch, "identity": identity, "text": text}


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


def state_of(port, where):
    cells = ask(port, "state").get("data") or {}
    if cells.get("instances") not in (1, 2):
        raise AssertionError("%s: the scene holds %r instance(s), and this module needs one or two"
                             % (where, cells.get("instances")))
    return cells


_PROJECTS = {}


def the_two_model_project():
    """产品自己存一份一模型工程，再把它拼成两模型那一条（唯一拼法）。"""
    if "two" not in _PROJECTS:
        sandbox = os.path.join(TMP, "setup-two")
        os.makedirs(sandbox, exist_ok=True)
        _PROJECTS["two"] = two_instance_project(os.path.join(sandbox, "two-instances.project.json"), MMDM,
                                                PENDULUM, PENDULUM_MOTION, sandbox)
    return _PROJECTS["two"]


def the_one_model_project():
    if "one" not in _PROJECTS:
        sandbox = os.path.join(TMP, "setup-one")
        os.makedirs(sandbox, exist_ok=True)
        _PROJECTS["one"] = save_one_model_project(os.path.join(sandbox, "one-model.project.json"),
                                                  os.path.join(sandbox, "one-model.timeline.json"), MMDM,
                                                  PENDULUM, PENDULUM_MOTION, profile="none", cwd=ROOT)
    return _PROJECTS["one"]


def the_wide_second_model_project():
    """产品自己拼一份"两份模型，骨数不同"的工程：先存一份八根骨的一模型工程，再 add_model 一根四根骨的。

    两份模型的骨数因此一个是八、一个是四；编辑只落在第二份（四根骨）上，于是整批那个摘要会读 9 + 5 = 14 行，
    逐实例那一串该读 5 行。
    """
    if "wide" in _PROJECTS:
        return _PROJECTS["wide"]
    sandbox = os.path.join(TMP, "setup-wide")
    os.makedirs(sandbox, exist_ok=True)
    one = save_one_model_project(os.path.join(sandbox, "wide-one-model.project.json"),
                                 os.path.join(sandbox, "wide-one-model.timeline.json"), MMDM, WIDE, WIDE_MOTION,
                                 profile="none", cwd=ROOT)
    target = os.path.join(sandbox, "wide-two-models.project.json")
    for name in INJECTIONS:
        os.environ.pop(name, None)
    host = PortOnAHostWithNoWindow("t327-wide-setup")
    try:
        opened = ask(host, "open_project", path=one)
        if not opened.get("ok"):
            raise AssertionError("the one-model project would not open: %s"
                                 % fold(opened.get("text") or json.dumps(opened)))
        added = ask(host, "add_model", path=PENDULUM)
        if not added.get("ok"):
            raise AssertionError("the product would not append the second model: %s"
                                 % fold(added.get("text") or json.dumps(added)))
        saved = ask(host, "save_project", path=target)
        if not saved.get("ok") or not os.path.isfile(target):
            raise AssertionError("the product would not save the two-model project: %s"
                                 % fold(saved.get("text") or json.dumps(saved)))
    finally:
        host.close()
    _PROJECTS["wide"] = target
    return target


def measure(project, edit_identity, injection=False):
    """一台无窗口宿主：开工程 -> 读一拍 -> 再读一拍（什么都不动）-> 给那一份模型写一个键 -> 再读两拍。"""
    label = "t327-" + os.path.basename(project) + ("-injected" if injection else "")
    for name in INJECTIONS:
        os.environ.pop(name, None)
    host = PortOnAHostWithNoWindow(label, env={BATCH_VERSION: "1"} if injection else None)
    try:
        opened = ask(host, "open_project", path=project)
        if not opened.get("ok"):
            raise AssertionError("%s: the project did not open: %s"
                                 % (label, fold(opened.get("text") or json.dumps(opened))))
        reading = {"state": state_of(host, label)}
        reading["first"] = appearance(host, label + " (the first beat)")
        reading["second"] = appearance(host, label + " (the second beat)")
        reading["poses_before"] = pose_numbers(host, label + " before the edit")
        beat = host.ask_json({"op": "run_script", "script": "import mmdm\n" + edit_line(edit_identity)})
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


def a_run(key, project, edit_identity, injection=False):
    if key not in _RUNS:
        _RUNS[key] = measure(project, edit_identity, injection)
    return _RUNS[key]


def the_run():
    return a_run("plain", the_two_model_project(), SECOND_IDENTITY)


def the_wide_run():
    return a_run("wide", the_wide_second_model_project(), SECOND_IDENTITY)


def the_one_model_run(injection=False):
    return a_run("one-injected" if injection else "one", the_one_model_project(), FIRST_IDENTITY, injection)


def premise_problems(run, where, instances, identity):
    problems = []
    state = run["state"]
    if state.get("instances") != instances:
        problems.append("%s: the scene holds %r instance(s), expected %d" % (where, state.get("instances"), instances))
    order = state.get("model_order") or []
    if identity is not None and order != [FIRST_IDENTITY, SECOND_IDENTITY]:
        problems.append("%s: the scene's identities are %r, and this module names %r"
                        % (where, order, [FIRST_IDENTITY, SECOND_IDENTITY]))
    was = run["poses_before"]
    now = run["poses_after"]
    if len(was) != instances or len(now) != instances:
        problems.append("%s: the pose numbers read %r before and %r after the edit, expected %d row(s) each"
                        % (where, was, now, instances))
        return problems
    moved = [at for at in range(instances) if was[at] != now[at]]
    if moved != [instances - 1]:
        problems.append("%s: the edit moved the pose numbers %r -> %r, and this arm needs exactly the last model's"
                        " number to move" % (where, was, now))
    return problems


def edit_beat_rows(run, expected, where):
    problems = []
    if run["third"]["rows"] != expected:
        problems.append("%s: the beat after the edit reads version_read_bone_matrix_rows=%d, expected %d (the bone"
                        " matrix rows of the one model whose pose moved, plus the identity row); the reading is %r"
                        % (where, run["third"]["rows"], expected, run["third"]["text"][-400:]))
    return problems


def quiet_beat_rows(run, expected, where):
    problems = []
    if run["second"]["rows"] != expected:
        problems.append("%s: the beat with nothing moved reads version_read_bone_matrix_rows=%d, expected %d (this"
                        " beat carries the versions the batch already holds, so it reads no bone matrix row at all)"
                        % (where, run["second"]["rows"], expected))
    if run["fourth"]["rows"] != expected:
        problems.append("%s: the beat after the edit's beat reads version_read_bone_matrix_rows=%d, expected %d"
                        % (where, run["fourth"]["rows"], expected))
    return problems


class TheVersionReadsOnlyTheMovedInstanceTest(unittest.TestCase):
    """一、二、三：两模型只动一份时读那一份；无关那份的骨数翻倍不涨；什么都不动读 0。"""

    @classmethod
    def setUpClass(cls):
        bone_without_a_track()
        cls.measured = the_run()
        cls.wide = the_wide_run()

    def test_the_beat_after_the_edit_reads_only_the_moved_instance(self):
        run = self.measured
        expected = bones_of(PENDULUM) + 1
        total = 2 * expected
        problems = premise_problems(run, "the two-model run", 2, SECOND_IDENTITY)
        problems += edit_beat_rows(run, expected, "the two-model run")
        problems += quiet_beat_rows(run, 0, "the two-model run")
        if run["first"]["rows"] != total:
            problems.append("the first beat of the two-model run reads version_read_bone_matrix_rows=%d, expected %d:"
                            " the first batch has nothing to carry over, so both instances are hashed"
                            % (run["first"]["rows"], total))
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T327] A: rows first=%d quiet=%d edit=%d quiet=%d (the whole batch would be %d)"
              % (run["first"]["rows"], run["second"]["rows"], run["third"]["rows"], run["fourth"]["rows"], total))

    def test_doubling_the_unrelated_models_bones_does_not_raise_the_cell(self):
        run = self.wide
        narrow = bones_of(PENDULUM)
        wide = bones_of(WIDE)
        if wide != 2 * narrow:
            raise AssertionError("the unrelated model declares %d bone(s) and the edited one %d: this arm needs the"
                                 " unrelated one to carry twice as many" % (wide, narrow))
        problems = premise_problems(run, "the two-different-models run", 2, SECOND_IDENTITY)
        problems += edit_beat_rows(run, narrow + 1, "the two-different-models run")
        problems += quiet_beat_rows(run, 0, "the two-different-models run")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T327] B: unrelated model %d bones, edited model %d bones -> the edit's beat reads %d row(s) (the"
              " whole batch would be %d)" % (wide, narrow, run["third"]["rows"], wide + 1 + narrow + 1))


class TheSingleModelProjectKeepsItsBytesTest(unittest.TestCase):
    """四：单模型工程的每一拍与"整批一个摘要"那一臂逐字相同（逐实例切分不换来另一份字节）。"""

    @classmethod
    def setUpClass(cls):
        cls.control = the_one_model_run()
        cls.injected = the_one_model_run(injection=True)

    def test_every_beat_is_bit_identical_to_the_batch_summary_shape(self):
        problems = premise_problems(self.control, "the one-model run", 1, None)
        expected = bones_of(PENDULUM) + 1
        problems += edit_beat_rows(self.control, expected, "the one-model run")
        problems += quiet_beat_rows(self.control, 0, "the one-model run")
        sparse = bones_of(PENDULUM) + 1
        for beat in ("first", "second", "third", "fourth"):
            left = self.control[beat]
            right = self.injected[beat]
            if left["batch"] != right["batch"]:
                problems.append("the %s beat of the one-model project assembled two different batches (%s and %s):"
                                " with one model the per-instance summary and the batch summary are the same digest,"
                                " so this split may not change one byte" % (beat, left["batch"], right["batch"]))
        #   两臂在"要算版本"的那两拍上读的行数相同；在什么都不动的两拍上，注入那一臂照旧每拍把所有模型读一遍
        #   （它换的正是这笔代价），而这一臂读 0。
        for beat in ("first", "third"):
            if self.control[beat]["rows"] != self.injected[beat]["rows"]:
                problems.append("the %s beat reads version_read_bone_matrix_rows=%d here and %d when one summary"
                                " covers the batch: with one model those are the same work"
                                % (beat, self.control[beat]["rows"], self.injected[beat]["rows"]))
        for beat in ("second", "fourth"):
            if self.control[beat]["rows"] != 0 or self.injected[beat]["rows"] != sparse:
                problems.append("the %s beat reads version_read_bone_matrix_rows=%d here and %d when one summary"
                                " covers the batch, expected 0 and %d: with nothing moved this arm carries the"
                                " version it holds, and the batch shape still reads every model"
                                % (beat, self.control[beat]["rows"], self.injected[beat]["rows"], sparse))
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T327] C: one model, batch %s at all four beats; rows %r (one summary: %r)"
              % (self.control["first"]["batch"][:16],
                 [self.control[beat]["rows"] for beat in ("first", "second", "third", "fourth")],
                 [self.injected[beat]["rows"] for beat in ("first", "second", "third", "fourth")]))


class TheBatchVersionGoesRedTest(unittest.TestCase):
    """反证：整批一个摘要那一臂的第一条必红；改一份读数的第一条也红。"""

    def test_the_batch_version_injection_is_red(self):
        control = the_wide_run()
        injected = a_run("wide-injected", the_wide_second_model_project(), SECOND_IDENTITY, injection=True)
        narrow = bones_of(PENDULUM)
        wide = bones_of(WIDE)
        self.assertEqual(edit_beat_rows(control, narrow + 1, "the good run"), [],
                         "the control arm is not green: the counter-proof would spin on nothing")
        red = edit_beat_rows(injected, narrow + 1, "the injected run")
        red += quiet_beat_rows(injected, 0, "the injected run")
        self.assertTrue(red, "one summary covers every model again and the cell does not say so")
        joined = " ".join(red)
        self.assertIn(str(wide + 1 + narrow + 1), joined,
                      "the red does not name the whole batch's rows: %s" % joined[:400])
        #   两臂交出去的是同一批字节，只是版本号不同：批身份那一串（帧 / 逐实例姿态 / 实例数 / 顶点 / 索引）
        #   与每拍写了几份实例都不动，动的是那一串版本号（它在批次摘要里面，所以摘要会换）。只有一份模型的项目
        #   上两者本来就是同一个摘要，那一臂判的就是"逐字相同"。
        for beat in ("first", "second", "third", "fourth"):
            if control[beat]["identity"] != injected[beat]["identity"]:
                problems = ["the %s beat's batch identity reads %r on the control arm and %r on the injected one: the"
                            " injection is only allowed to change which version is computed, not which bytes this"
                            " beat hands over" % (beat, control[beat]["identity"], injected[beat]["identity"])]
                self.assertEqual(problems, [], "\n".join(problems))
        print("[T327] D: injected rows first=%d quiet=%d edit=%d -> %s"
              % (injected["first"]["rows"], injected["second"]["rows"], injected["third"]["rows"], red[0][:220]))

    def test_a_doctored_cell_is_red(self):
        good = the_wide_run()
        doctored = dict(good)
        doctored["third"] = dict(good["third"])
        doctored["third"]["rows"] = bones_of(WIDE) + 1 + bones_of(PENDULUM) + 1
        red = edit_beat_rows(doctored, bones_of(PENDULUM) + 1, "a doctored reading")
        self.assertTrue(red, "a reading that says the whole batch was read is still judged as one model")
        print("[T327] E: %s" % red[0][:220])


if __name__ == "__main__":
    unittest.main(verbosity=2)
