#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 03：编辑只让被编辑的那一份模型失效。

两台无窗口宿主，同一份产品自己存出来的两模型工程（tests/two_model_project_support.py，模型那一段的唯一读者
仍是 test_248）：一台给它读两次读数，另一台给模型 1（身份 #2）那根**没有轨**的骨写一个键，再读一次。旋钮按
票面定死成"新建一个键"：只有它会让那一份模型的采样器身份变（求值器的 MotionIdentity 只看容器地址与条数），
改已有键的值两份都不重绑，所以它量不到这一票要量的那件事。

五条判据：

一、逐模型各一行，每行都报得出那几格（index / runtime_builds / sampler_builds / edit_version / pose_serial）。
二、只动模型 1：模型 0 的运行态与采样器重建次数都不涨，模型 1 的两格各涨一次。红里点名是第几份模型。
三、同一操作下模型 0 的编辑版本不动、模型 1 的编辑版本涨（那个"整体编辑版本"仍是合并号，本模块不判它）。
四、什么都不动（同一份工程读两次）：任何一份模型的两格都不涨。
五、反证两臂：
   a) 产品级注入 $MMDM_MODEL_SLOTS_FROM_THE_BATCH=1：任一模型的身份一动就丢掉整批运行态与采样器，第二条
      必红并点名模型 0；同一份判据在不注入时是绿的。
   b) 把一份好读数里的模型 0 那一格改大（改答案里的值）：第二条必红并点名模型 0。

期望值从哪来：场景里有几份模型、它们是谁由读数自己那两格（instances / model_order）回答；"一次开会话每份
模型各建 1 次"由这一趟自己读到的基线回答；"这一根骨没有轨"由动作文件的字节回答（fixture_bytes）。

判不了什么

- 不判墙钟：这一族只数次数。
- 不判重排或删除一份模型那件事：运行态的指针相等仍是它的判据，逐槽只是把同一句问在那一份上。
- 不判装配侧少蒙了一次：那是下一张票（04）。
- 不判"算子报了改、字节其实没动"那一种编辑：写回缝只拿到"算子报没报改"这一格。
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
TMP = tmp_root.tmp_dir("t305-per-model-edit-version")
MODEL = os.path.join("assets", "fixtures", "single-joint-pendulum.pmx")
MOTION = os.path.join("assets", "fixtures", "single-joint-pendulum.vmd")
#: 那一根"没有轨"的骨：这一份动作只驱动 支点，所以 棒 上写一个键等于新建一条 BoneTrack。
BONE = "\u68d2"
#: 写在哪一帧、写什么：平移那一格（与动作里任何键都不同），帧在动作的键域里。
FRAME = 5
POSITION = "0.1,0,0"
#: 两份实例的身份（工程里写下的那两个号）：按身份点名，不按位置。
FIRST_IDENTITY = "#1"
SECOND_IDENTITY = "#2"
#: 反证：任一模型的身份一动就整批丢（这一票之前的形状）。
BATCH_INJECTION = "MMDM_MODEL_SLOTS_FROM_THE_BATCH"
INJECTIONS = ("MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
              "MMDM_RESTORE_BYPASS", "MMDM_TAKEOVER_BYPASS", "MMDM_TIMELINE_CACHE_CORRUPT",
              "MMDM_TIMELINE_TIME_BASE", "MMDM_MODEL_IDENTITY_FROM_POSITION",
              "MMDM_MODEL_COUNTS_FROM_THE_BATCH", "MMDM_MODEL_POSE_SERIAL_FROM_THE_BATCH", BATCH_INJECTION)
#: 一行里本模块要读的格（名字就是产品自己印的名字）。
WANTED_CELLS = ("index", "runtime_builds", "sampler_builds", "edit_version", "pose_serial")
#: 每一行里"重建了几次"那两格：这一票让它们分开的就是这一对。
TWO_COST_CELLS = ("runtime_builds", "sampler_builds")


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
                             " land in an existing track and no sampler would be rebound - this module's knob is"
                             "'write a key on a bone that has no track at all'" % (MOTION, BONE))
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


def columns_of(answer, where):
    cell = (answer.get("data") or {}).get("model_usage_columns")
    if not isinstance(cell, str) or not cell.strip():
        raise AssertionError("%s: the model_usage reading carries no batch sentence (it reads %r)" % (where, cell))
    return cell


def cells_of_row(row, where):
    missing = [name for name in WANTED_CELLS
               if not isinstance(row.get(name), int) or isinstance(row.get(name), bool)]
    if missing:
        raise AssertionError("%s: a model_usage row carries no whole number in %r (it reads %r)"
                             % (where, missing, row))
    return row


_PROJECT = {}


def the_two_model_project():
    """产品自己存一份一模型工程，再把它拼成两模型那一条（唯一拼法）。"""
    if _PROJECT:
        return _PROJECT["path"]
    sandbox = os.path.join(TMP, "setup")
    os.makedirs(sandbox, exist_ok=True)
    target = os.path.join(sandbox, "two-instances.project.json")
    _PROJECT["path"] = two_instance_project(target, MMDM, os.path.join(ROOT, MODEL), os.path.join(ROOT, MOTION),
                                            sandbox)
    return _PROJECT["path"]


def measure(with_edit, injection=False):
    """一台无窗口宿主：开工程 -> 读一次基线 -> 给模型 1 写一个键（或什么都不做）-> 再读一次。"""
    label = ("edit" if with_edit else "no-edit") + ("-injected" if injection else "")
    host = PortOnAHostWithNoWindow(label, env={BATCH_INJECTION: "1"} if injection else None)
    try:
        project = the_two_model_project()
        opened = ask(host, "open_project", path=project)
        if not opened.get("ok"):
            raise AssertionError("%s: the two-model project did not open: %s"
                                 % (label, fold(opened.get("text") or json.dumps(opened))))
        state = ask(host, "state").get("data") or {}
        before = ask(host, "model_usage")
        beat = None
        if with_edit:
            beat = host.ask_json({"op": "run_script", "script": "import mmdm\n" + edit_line(SECOND_IDENTITY)})
            if beat.get("refused") or not beat.get("ok"):
                raise AssertionError("%s: the edit this arm writes was refused: %s"
                                     % (label, fold(beat.get("refusal") or json.dumps(beat))))
        after = ask(host, "model_usage")
        #   求值器自己的警告（注入那一行就在里面）从这个出口读：appearance 把它印在它自己的 log 里。
        appearance = ask(host, "appearance")
        return {"state": state, "before": before, "after": after, "beat": beat,
                "log": list(appearance.get("log") or []) + list(after.get("log") or [])}
    finally:
        host.close()


_RUNS = {}


def a_run(with_edit, injection=False):
    key = (with_edit, injection)
    if key not in _RUNS:
        _RUNS[key] = measure(with_edit, injection)
    return _RUNS[key]


def premise_problems(run, where):
    """这一臂自己的前提：两份实例、身份 #1 / #2、写键的那根骨真的没有轨。"""
    problems = []
    state = run["state"]
    if state.get("instances") != 2:
        problems.append("%s: the scene holds %r instance(s), and this module needs two" % (where,
                                                                                          state.get("instances")))
    order = state.get("model_order") or []
    if order != [FIRST_IDENTITY, SECOND_IDENTITY]:
        problems.append("%s: the scene's identities are %r, and this module names %r"
                        % (where, order, [FIRST_IDENTITY, SECOND_IDENTITY]))
    return problems


def rows_problems(run, where):
    """一：逐模型各一行，每行都报得出那几格；行号就是场景里的下标。"""
    problems = []
    before = rows_of(run["before"], where + " before the edit")
    after = rows_of(run["after"], where + " after the edit")
    if len(after) != 2:
        problems.append("%s: the reading carries %d per-model row(s) for a two-model project: one row per model"
                        % (where, len(after)))
    for rows in (before, after):
        for index, row in enumerate(rows):
            try:
                cells_of_row(row, where)
            except AssertionError as problem:
                problems.append(str(problem))
                continue
            if row["index"] != index:
                problems.append("%s: model_usage[%d] says index=%r: the rows are the scene's own order"
                                % (where, index, row["index"]))
    return problems


def only_the_edited_model_problems(before, after, where):
    """二：只动模型 1 —— 模型 0 的两格不涨，模型 1 的两格各涨一次。"""
    problems = []
    was = rows_of(before, where + " before the edit")
    now = rows_of(after, where + " after the edit")
    for index in (0, 1):
        if index >= len(was) or index >= len(now):
            problems.append("%s: the reading has no row for model %d (it reads %d before and %d after)"
                            % (where, index, len(was), len(now)))
            continue
        was_row = cells_of_row(was[index], where)
        now_row = cells_of_row(now[index], where)
        for cell in TWO_COST_CELLS:
            if index == 0:
                if now_row[cell] != was_row[cell]:
                    problems.append("%s: model 0 reports %s=%d after an edit that named ONLY model 1 (it read %d"
                                    " before): the other model's state was rebuilt with it, so the invalidation is"
                                    " still the whole batch's"
                                    % (where, cell, now_row[cell], was_row[cell]))
            elif now_row[cell] != was_row[cell] + 1:
                problems.append("%s: model 1 reports %s=%d after the edit and read %d before: one key on one model"
                                " costs that model exactly one of these"
                                % (where, cell, now_row[cell], was_row[cell]))
    return problems


def untouched_problems(run, where):
    """四：什么都不动，两格任何一份都不涨。"""
    problems = []
    was = rows_of(run["before"], where + " the first read")
    now = rows_of(run["after"], where + " the second read")
    for index in range(min(len(was), len(now))):
        was_row = cells_of_row(was[index], where)
        now_row = cells_of_row(now[index], where)
        for cell in WANTED_CELLS[1:]:
            if now_row[cell] != was_row[cell]:
                problems.append("%s: model %d reports %s=%d on the second read and %d on the first, with nothing"
                                " in between: reading the account is not an edit"
                                % (where, index, cell, now_row[cell], was_row[cell]))
    return problems


def edit_version_problems(before, after, where):
    """三：逐模型编辑版本只跟着被点名的那一份走。"""
    problems = []
    was = rows_of(before, where + " before the edit")
    now = rows_of(after, where + " after the edit")
    for index in (0, 1):
        if index >= len(was) or index >= len(now):
            continue
        was_row = cells_of_row(was[index], where)
        now_row = cells_of_row(now[index], where)
        if index == 0 and now_row["edit_version"] != was_row["edit_version"]:
            problems.append("%s: model 0's edit version moved (%d -> %d) although the edit named only model 1:"
                            " the version is the whole scene's, not that model's"
                            % (where, was_row["edit_version"], now_row["edit_version"]))
        if index == 1 and now_row["edit_version"] <= was_row["edit_version"]:
            problems.append("%s: model 1's edit version did not move (%d -> %d) although the edit wrote into its"
                            " motion: nothing says the edit really landed"
                            % (where, was_row["edit_version"], now_row["edit_version"]))
    return problems


class TheEditedModelIsTheOnlyOneInvalidatedTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        bone_without_a_track()
        cls.measured = a_run(with_edit=True)

    def test_the_two_models_answer_with_their_own_rows(self):
        """一：逐模型各一行，那几格都在。"""
        problems = premise_problems(self.measured, "this run") + rows_problems(self.measured, "this run")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T305] A: before=%s after=%s"
              % (rows_of(self.measured["before"], "before"), rows_of(self.measured["after"], "after")))

    def test_only_the_edited_model_is_rebuilt(self):
        """二：模型 0 的两格不涨，模型 1 的两格各涨一次。"""
        problems = only_the_edited_model_problems(self.measured["before"], self.measured["after"], "this run")
        self.assertEqual(problems, [], "\n".join(problems) + "\n" + columns_of(self.measured["after"], "this run"))
        print("[T305] B: %s" % columns_of(self.measured["after"], "this run"))

    def test_the_edit_version_belongs_to_the_model_it_names(self):
        """三：逐模型编辑版本只跟着被点名的那一份走。"""
        problems = edit_version_problems(self.measured["before"], self.measured["after"], "this run")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T305] C: edit versions %r -> %r"
              % ([row["edit_version"] for row in rows_of(self.measured["before"], "before")],
                 [row["edit_version"] for row in rows_of(self.measured["after"], "after")]))


class NothingMovesWhenNothingHappensTest(unittest.TestCase):
    """四：读两次读数不是一次编辑：任何一份模型的两格都不涨。"""

    def test_two_reads_are_not_an_edit(self):
        run = a_run(with_edit=False)
        problems = premise_problems(run, "this run") + untouched_problems(run, "this run")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T305] D: two reads -> %s" % rows_of(run["after"], "the second read"))


class TheBatchInvalidationGoesRedTest(unittest.TestCase):
    """五：反证两臂 —— 整批丢（产品级注入）与改过一份读数。"""

    def test_the_injection_that_drops_the_whole_batch_is_red(self):
        control = a_run(with_edit=True)
        injected = a_run(with_edit=True, injection=True)
        red = only_the_edited_model_problems(injected["before"], injected["after"], "the injected run")
        self.assertTrue(red, "one model's identity moving still rebuilds the whole batch and no judgement says"
                             " so: the per-model slot is judged by nothing")
        self.assertIn("model 0", " ".join(red))
        grew = [row["runtime_builds"] for row in rows_of(injected["after"], "the injected run")]
        self.assertTrue(all(now > was for now, was in zip(grew,
                                                          [row["runtime_builds"]
                                                           for row in rows_of(injected["before"], "the injected"
                                                                              " run")])),
                        "the injection is on ($%s=1) and the baseline is not below the reading (%r): this arm would"
                        " pass while the injection is not in effect" % (BATCH_INJECTION, grew))
        self.assertEqual(only_the_edited_model_problems(control["before"], control["after"], "the good run"), [],
                         "the control arm is not green: the counter-proof would spin on nothing")
        print("[T305] E: injected %s -> %s"
              % ([row["runtime_builds"] for row in rows_of(injected["after"], "the injected run")], red[0][:180]))

    def test_a_doctored_reading_of_model_0_is_red(self):
        good = a_run(with_edit=True)
        after = json.loads(json.dumps(good["after"]))
        rows = json.loads(after["data"]["model_usage_rows"])
        rows[0]["runtime_builds"] += 1
        after["data"]["model_usage_rows"] = json.dumps(rows)
        red = only_the_edited_model_problems(good["before"], after, "a doctored reading")
        self.assertTrue(red, "a reading that says model 0 was rebuilt after an edit of model 1 is still judged as"
                             " fine")
        self.assertIn("model 0", " ".join(red))
        print("[T305] F: %s" % red[0][:180])


if __name__ == "__main__":
    unittest.main(verbosity=2)
