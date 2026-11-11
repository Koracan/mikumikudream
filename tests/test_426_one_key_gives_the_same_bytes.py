#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 11：判据合成一条 —— 同一把键给出相同的字节。

一把键是这一次调用面对的两份输入：编辑数据（答案里那一格 edit_identity）与视图（frame、start_frame、
preview）。这一条从算子调用口进（无窗口宿主上的脚本与算子），只看两样东西：答案里的值（digest 的三个
scope 摘要、row_model 整份行表、state 那份答案整份减去下面点名说清的那几格、evidence 与 appearance 各自
点名的那几格、handles 与 properties 整份）与盘上的字节（dump_bones 写下那份姿态、render_frame 写下那张
图）。相位计数、命中率、重建次数一格都不读：算两次与算零次在这里一样绿。

同一把键分五路问（一共七份读数），五路都在同一组：

一，同一个脚本里问两次：先问一次，中间写一根骨造出另一把键并问一次，撤销回来（编辑数据又变回原来
   那一份值、身份相同）把游标放回同一帧，再问一次。
二，同一个宿主的第二个脚本再问一次。
三，派生存储被删掉之后再问：同一个宿主上把它的字节预算压到 1 字节，于是四类可重算的格全归零（世界与
   快照那一格按存储自己的声明不动；画面不在这本账里 —— 它是宿主手里那一张，预算删不掉它），然后问同一
   把键。
四，另一个进程：一个新宿主从头建出同一把键（它的派生存储生来是空的），问一次。
五，工程的另一个实例：另起两个宿主，各自打开第一趟存下那份工程文件、把游标放到同一帧，各问一次。

打开一份工程回到存盘那一份身份（票 26），所以第五路与前四路是同一把键：组内每一次问都必须那四格逐格
相等，并且答案里的值与盘上的字节逐字节相同。

反证只从判据这一侧伪造：把某一次读数里的一个值多加一个字节、把一把键的四格改掉一格、把某一次读数整份
拿掉、把存储说成没丢干净、把中间那把键说成与它相同 —— 每一条都必须红并点名那一组、那一格与它该是什么。

判不了什么

- 不判"算了没算"：把整条判据写成"同一把键算两次与算零次都绿"，所以计数那几格不在这条射程里。
- 不判两把不同的键之间该有什么关系：这一条只判"同一份内容、同一把键"。打开工程那一份与命令建出来
  那一份是同一把键，这件事由票 26 的判据（存盘再打开回到原处）钉住，这一条只读它的结论。
- 不判会话自己那几格（dirty、edit_identity、from_project、history_cell_identity、load_end、
  model_reference、project_path、render_device、surface、undo_cursor、undo_depth）：它们或者是键里那一格
  自己（键比的是键，不是它的答案），或者是这一份会话自己的历时、来路与装载记录。逐格的理由写在
  NOT_THE_STATE_KEY 旁边。
- 不判控件手里那张图：这里的图是 render_frame 落盘的那一份，窗口的装配与像素在窗口那一侧。
- 不判画面外观里数"这一拍做了多少活"的那几格（逐实例写了几条顶点流、蒙了几次、版本读了多少行、几何缓存
  命中没有、装配自己那个号 upload_identity）：派生存储被删掉之后同一张图要再蒙再写一次，它答的是"我又做
  了一遍"，而这条判据问的是"这是不是同一张图"。同一张图由 upload_batch_sha256 判。
- 不问 digest 的第三个 scope（frame）：它只答这一份会话还记着那一帧的摘要时算得出来的那一份，而"存储被
  删掉"那一臂正是它答不出来的那一臂（那一趟被具名拒绝：这一帧没有记着的摘要）。于是它的字节不是这三份值
  的函数：第三个输入是那一帧的驻留摘要。这一格没有没人守：那一条路自己的拒绝由 test_104 / test_341 判。
- 不问导出进度：它不是这三份值的函数（那是宿主机跑的一次作业），而且它自报的临时目录名是这一趟现取的，
  两个进程天然不同。它由那条飞行自己的判据（test_68）判，这一条一个字节都没动它。
"""
import hashlib
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import hashing                                           # noqa: E402
import tmp_root                                          # noqa: E402
from control_port_support import run_code                # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
MOTION = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.vmd")
TMP = tmp_root.tmp_dir("t426-one-key")
PROJECT = os.path.join(TMP, "one.mmmproject")
FRAME = 12
#   样机的骨架是 全ての親 / 支点 / 棒 / 先端：先端上没有刚体，写它的键才真会挪动这一帧的姿态。
TIP = u"\u5148\u7aef"
KEY_CELLS = ("edit_identity", "frame", "start_frame", "preview")
VALUE_CELLS = ("edit_data", "batch", "rows", "state", "evidence", "appearance", "handles", "properties", "bones",
               "picture")
#  证据那一条读数报的那几格：点名那一份模型的产物字节、它们的 sha256、是哪一份模型、骨与键的条数。
EVIDENCE_CELLS = ("product_bytes", "product_sha256", "evidence_model", "evidence_model_identity", "evidence_bones",
                  "evidence_bone_keys", "evidence_morph_keys", "evidence_camera_keys")
#  画面外观那一条读数报的那几格：这一批的字节摘要、相机矩阵、站哪一帧、多少个顶点与索引。
#  upload_identity 不在里面：它是装配自己的号，盖住预览名与"这一帧求值了几次"（pose_serial），
#  而后者是这一份会话的历时，不是这把键的四格；同一张画面的那几格由 upload_batch_sha256 判。
APPEARANCE_CELLS = ("upload_batch_sha256", "upload_camera_matrix_sha256", "upload_frame", "upload_vertices",
                    "upload_indices")
#  状态那份答案整份比，减掉下面这几格：它们不是这把键的函数，逐格说清为什么（从外面改它们各自的那件
#  事实，答案里这一格就变，而这把键的四格不动 —— 存盘、走一步撤销、开一份工程、换一次渲染设备都试过）。
#  dirty：手上的值与存盘点比出来的，存盘点是这一份会话自己的事实（同一个键，脚本中途与存过一次之后答得不一样）。
#  edit_identity：这把键自己那一格，键那一侧已经在比它。
#  from_project：这一份编辑数据是谁写下的（命令建出来的，还是从工程文件里打开的），同一份身份两种来路。
#  history_cell_identity：撤销游标站着那一格值的身份。它在这一份会话的戳里有自己一格，而这几路都站在不变量
#   上（手上那份值就是游标站着那一格）：它与键那一格 edit_identity 是同一个身份，比它是重言式。
#  load_end：这一次是怎么开出来的装载记录的末帧。它在戳里有自己一格，而这七份读数是不同的装载记录。
#  model_reference：工程文件给这一份模型写下的来源。它在戳里有自己一格，而命令建出来写绝对来源、打开的那一份
#   写文件里的引用 —— 同一份内容两种拼法，两种拼法各是各的键。
#  project_path：键里的同名那一格，它自己就是键。
#  render_device：键里的同名那一格，而且这一版的无窗口宿主只答 cpu，比它等于比一个常量。
#  surface：哪条门问的这一次，说的是这次调用，不是状态；它不在被记忆化的那一份里，问一次就答一次。
#  undo_cursor / undo_depth：键里的那两格，两把键在这里不同就是两把键。
NOT_THE_STATE_KEY = ("dirty", "edit_identity", "from_project", "history_cell_identity",
                     "load_end", "model_reference", "project_path", "render_device", "surface",
                     "undo_cursor", "undo_depth")
#   那把键自己的摘要换了是重言式：中间那把键必须至少挪动一项派生量，交旧值才看得见。
DERIVED_CELLS = ("batch", "rows", "state", "bones", "picture")
HELD_KINDS = ("assembly", "row_model_and_digests", "frames_and_records", "parsed_graphs")
ONE_CALL = "one call, twice"
SECOND_SCRIPT = "a second script"
STORE_DROPPED = "the store dropped"
ANOTHER_PROCESS = "another process"
ANOTHER_INSTANCE = "another instance"
EXPECTED = {ONE_CALL: 2, SECOND_SCRIPT: 1, STORE_DROPPED: 1, ANOTHER_PROCESS: 1, ANOTHER_INSTANCE: 2}
GROUPS = (("the key one host built", (ONE_CALL, SECOND_SCRIPT, STORE_DROPPED, ANOTHER_PROCESS, ANOTHER_INSTANCE)),)


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


PREAMBLE = '''
import hashlib
import json
import mmdm


def call(operator, **params):
    return mmdm.invoke_operator(operator, **params)


def sha256_of(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def cells(data, names):
    return {name: data.get(name) for name in names}


def ask(tag):
    state = call("digest", scope="edit_data", frame=None, start_frame=None, preview=None)["data"]
    doc = {"key": {cell: state.get(cell) for cell in __KEY_CELLS__}, "values": {}}
    doc["values"]["edit_data"] = state["digest_value"]
    doc["values"]["batch"] = call("digest", scope="viewport_batch", frame=None, start_frame=None,
                                  preview=None)["data"]["digest_value"]
    doc["values"]["rows"] = call("row_model")["data"]
    doc["values"]["state"] = call("state")["data"]
    doc["values"]["evidence"] = cells(call("evidence")["data"], __EVIDENCE_CELLS__)
    doc["values"]["handles"] = call("handles")["data"]
    doc["values"]["properties"] = call("properties")["data"]
    call("dump_bones", output=__OUT__ % ("bones-" + tag))
    call("render_frame", output=__OUT__ % ("picture-" + tag), device="cpu")
    doc["values"]["appearance"] = cells(call("appearance")["data"], __APPEARANCE_CELLS__)
    doc["values"]["bones"] = sha256_of(__OUT__ % ("bones-" + tag))
    doc["values"]["picture"] = sha256_of(__OUT__ % ("picture-" + tag))
    return doc
'''

BUILD = '''
call("new_project")
call("add_model", path=__MODEL__)
call("open_motion", path=__MOTION__)
call("switch_physics", on=True)
call("set_preview", name="export")
call("set_frame", frame=__FRAME__)
'''

#   这一段脚本自己要三步：装好的场景、那一笔键、以及撤销之后。一步就是一层作用域，而这一层要到跑完才收尾，
#   于是这两处按名喊一次推检查点（脚本作者要更早的一步时就这么喊；不喊就是整段一次）。
ONE_HOST = BUILD + '''
call("push_checkpoint")
first = ask("one")
call("motion_set_key", bone=__TIP__, frame=__FRAME__, translation="0.05,0,0")
call("set_frame", frame=__FRAME__)
call("push_checkpoint")
between = ask("between")
call("undo")
call("set_frame", frame=__FRAME__)
again = ask("again")
call("save_project", path=__PROJECT__)
result = {"readings": [first, again], "between": between}
'''

SECOND_SCRIPT_ON_THE_SAME_HOST = '''
result = {"readings": [ask("second")]}
'''

THE_STORE_DROPPED = '''
call("derived_store_budget", bytes=1)
result = {"readings": [ask("dropped")], "store": call("derived_store")["data"]}
'''

ONE_PROCESS = BUILD + '''
result = {"readings": [ask("process")]}
'''

ONE_PROJECT_INSTANCE = '''
call("open_project", path=__PROJECT__)
call("set_frame", frame=__FRAME__)
result = {"readings": [ask("instance")]}
'''


def the_script(text, tag):
    return (PREAMBLE.replace("__KEY_CELLS__", repr(KEY_CELLS))
            .replace("__EVIDENCE_CELLS__", repr(EVIDENCE_CELLS))
            .replace("__APPEARANCE_CELLS__", repr(APPEARANCE_CELLS))
            .replace("__OUT__", repr(os.path.join(TMP, tag + "-%s.jsonl")))
            + text.replace("__MODEL__", repr(MODEL)).replace("__MOTION__", repr(MOTION))
                  .replace("__FRAME__", str(FRAME)).replace("__TIP__", repr(TIP))
                  .replace("__PROJECT__", repr(PROJECT)))


def run_on(port, text, tag, what):
    answer = run_code(port.port, "import mmdm\n" + the_script(text, tag))
    if answer.get("status") != "ok":
        raise AssertionError("%s did not run: %s" % (what, fold(json.dumps(answer))))
    return answer["result"]


def every_script_on_one_host(label, scripts, tag):
    """一个宿主、一串脚本：宿主只开一次，所以第二个脚本拿到的还是这一份会话与这一份派生存储。"""
    port = PortOnAHostWithNoWindow(label=label)
    try:
        return [run_on(port, text, tag, "%s, script %d" % (label, number + 1))
                for number, text in enumerate(scripts)]
    finally:
        port.close()


_RUN = []


def the_run():
    if _RUN:
        return _RUN[0]
    os.makedirs(TMP, exist_ok=True)
    built, second, dropped = every_script_on_one_host(
        "t426-one-host", (ONE_HOST, SECOND_SCRIPT_ON_THE_SAME_HOST, THE_STORE_DROPPED), "one-host")
    process, = every_script_on_one_host("t426-other-process", (ONE_PROCESS,), "other-process")
    instance_one, = every_script_on_one_host("t426-instance-one", (ONE_PROJECT_INSTANCE,), "instance-one")
    instance_two, = every_script_on_one_host("t426-instance-two", (ONE_PROJECT_INSTANCE,), "instance-two")
    arm = {"readings": [
        {"arm": ONE_CALL, "doc": built["readings"][0]},
        {"arm": ONE_CALL, "doc": built["readings"][1]},
        {"arm": SECOND_SCRIPT, "doc": second["readings"][0]},
        {"arm": STORE_DROPPED, "doc": dropped["readings"][0]},
        {"arm": ANOTHER_PROCESS, "doc": process["readings"][0]},
        {"arm": ANOTHER_INSTANCE, "doc": instance_one["readings"][0]},
        {"arm": ANOTHER_INSTANCE, "doc": instance_two["readings"][0]},
    ], "between": {"doc": built["between"]}, "store": dropped["store"]}
    _RUN.append(arm)
    return arm


def bytes_of(value):
    if isinstance(value, (dict, list)):
        return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return (u"" if value is None else u"%r" % (value,)).encode("utf-8")


def short(value):
    return hashing.sha256_bytes(bytes_of(value))[:16]


def key_of(reading):
    return (reading.get("doc") or {}).get("key") or {}


def values_of(reading):
    return (reading.get("doc") or {}).get("values") or {}


def arm_problems(readings):
    problems = []
    for arm in sorted(EXPECTED):
        got = len([one for one in readings if one.get("arm") == arm])
        if got != EXPECTED[arm]:
            problems.append("the arm %r came back %d time(s) and this criterion asks it %d time(s): a reading"
                            " nobody reported and a reading that never ran look the same here"
                            % (arm, got, EXPECTED[arm]))
    return problems


def key_problems(label, arm, got, want):
    problems = []
    for cell in KEY_CELLS:
        if got.get(cell) != want.get(cell):
            problems.append("%r: %s answered %s=%r where the key it is compared with answers %r: these two are not"
                            " the same key, so comparing their values would be comparing two different questions"
                            % (label, arm, cell, got.get(cell), want.get(cell)))
    return problems


def the_cells_that_differ(got, want):
    """两份读数里不一样的那几格：值是一份表时点名到格，否则点这一份值本身。"""
    if not isinstance(got, dict) or not isinstance(want, dict):
        return ""
    cells = sorted(set(got) | set(want))
    named = ["%s=%r != %r" % (cell, got.get(cell), want.get(cell)) for cell in cells if got.get(cell) != want.get(cell)]
    return " (the cell(s): " + ", ".join(named) + ")" if named else ""


def the_state_the_key_answers(state):
    """状态那一份答案里由这把键决定的那几格：整份答案减掉点名说清的那些。"""
    return {cell: value for cell, value in (state or {}).items() if cell not in NOT_THE_STATE_KEY}


def value_problems(label, arm, got, want):
    problems = []
    for name in VALUE_CELLS:
        left = the_state_the_key_answers(got.get(name)) if name == "state" else got.get(name)
        right = the_state_the_key_answers(want.get(name)) if name == "state" else want.get(name)
        if bytes_of(left) != bytes_of(right):
            problems.append("%r: %s answered %s=%s where the same key answered %s: one key gave two different"
                            " values (a digest of what each names: %s vs %s)%s"
                            % (label, arm, name, short(left) if isinstance(left, (dict, list))
                               else repr(left)[:80], short(right)
                               if isinstance(right, (dict, list)) else repr(right)[:80],
                               short(left), short(right), the_cells_that_differ(left, right)))
    return problems


def group_problems(readings):
    problems = []
    for label, arms in GROUPS:
        members = [one for one in readings if one.get("arm") in arms]
        if not members:
            problems.append("%r: no reading of this group came back at all: there is nothing to judge" % (label,))
            continue
        first = members[0]
        for other in members[1:]:
            problems += key_problems(label, other.get("arm"), key_of(other), key_of(first))
            problems += value_problems(label, other.get("arm"), values_of(other), values_of(first))
    return problems


def between_problems(run):
    """那条中间写下的键必须真的交出了别的字节，否则"交出旧值"在这条判据上根本看不见。"""
    between = run.get("between")
    reference = (run.get("readings") or [{}])[0]
    if not isinstance(between, dict):
        return ["this run reported no reading for the key written in between: a store that handed out the value"
                " of the other key could not be told apart from a store that answered this one"]
    if not any(bytes_of(values_of(between).get(name)) != bytes_of(values_of(reference).get(name))
               for name in DERIVED_CELLS):
        return ["the key written in between answered the very same bytes as the key this criterion is about"
                " (%s): a store that handed out the other key's value would be indistinguishable here"
                % (short(values_of(between)),)]
    return []


def store_problems(run):
    """压到 1 字节之后，存储自报四类可重算的格归零，剩下的只有世界与快照那一格。"""
    store = run.get("store")
    if not isinstance(store, dict):
        return ["this run reported no ledger of the derived store after its budget was pressed to one byte:"
                " whether the store really dropped what this arm is about is what makes the arm an arm"]
    held = store.get("held") or {}
    problems = []
    for kind in HELD_KINDS:
        if held.get(kind) != 0:
            problems.append("the derived store still held %r byte(s) of %r after its budget was pressed to one"
                            " byte: the arm that asks the same key after the store was emptied is not that arm"
                            % (held.get(kind), kind))
    if store.get("held_bytes") != held.get("world_and_snapshot"):
        problems.append("after the budget was pressed to one byte the store reports %r byte(s) held, and what it"
                        " says the world and its snapshot take is %r: a budget drops the recomputable classes only,"
                        " so those two numbers are the same number"
                        % (store.get("held_bytes"), held.get("world_and_snapshot")))
    return problems


class OneKeyGivesTheSameBytesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.arm = the_run()

    def test_the_run_asked_the_key_it_says_it_asked(self):
        problems = arm_problems(self.arm["readings"]) + between_problems(self.arm) + store_problems(self.arm)
        self.assertEqual(problems, [], "\n".join(problems))
        for one in self.arm["readings"]:
            key = key_of(one)
            print("[T426] %-18s frame=%r start=%r preview=%r edit=%s sha=%s"
                  % (one["arm"], key.get("frame"), key.get("start_frame"), key.get("preview"),
                     str(key.get("edit_identity"))[:12], short(values_of(one))))
        print("[T426] the key written in between: sha=%s" % (short(values_of(self.arm["between"])),))

    def test_one_key_gives_the_same_bytes(self):
        problems = group_problems(self.arm["readings"])
        self.assertEqual(problems, [], "\n".join(problems))


class TheDoctoredReadingsGoRedTest(unittest.TestCase):
    """反证：只在判据这一侧把读数改坏，每一条都必须红并点名。"""

    def setUp(self):
        self.arm = the_run()
        self.assertEqual(group_problems(self.arm["readings"]), [],
                         "the control arm is not green: %r" % (group_problems(self.arm["readings"]),))

    def test_a_value_with_one_more_byte_is_red(self):
        readings = [dict(one) for one in self.arm["readings"]]
        readings[1] = dict(readings[1])
        readings[1]["doc"] = json.loads(json.dumps(readings[1]["doc"]))
        rows = readings[1]["doc"]["values"]["rows"]
        rows["rows"][0]["name"] = rows["rows"][0]["name"] + " "
        problems = group_problems(readings)
        self.assertTrue(problems, "the same key answering one more byte than itself was accepted as the same bytes")
        self.assertIn("rows", " ".join(problems))
        print("[T426] a value with one more byte: %s" % problems[0][:260])
        #  同一个反证落在 state 那一份上：这台判据同样看见它、并且点名 state 与那一格。
        readings[1]["doc"]["values"]["rows"] = json.loads(json.dumps(self.arm["readings"][1]["doc"]["values"]["rows"]))
        readings[1]["doc"]["values"]["state"]["model_name"] = readings[1]["doc"]["values"]["state"]["model_name"] + " "
        problems = group_problems(readings)
        self.assertTrue(problems, "the same key answering one more byte of its state reading was accepted")
        self.assertIn("state", " ".join(problems))
        self.assertIn("model_name", " ".join(problems))
        print("[T426] the state reading with one more byte: %s" % problems[0][:260])

    def test_a_key_cell_that_differs_is_red(self):
        readings = [dict(one) for one in self.arm["readings"]]
        readings[1] = dict(readings[1])
        readings[1]["doc"] = json.loads(json.dumps(readings[1]["doc"]))
        readings[1]["doc"]["key"]["frame"] = FRAME + 8
        problems = group_problems(readings)
        self.assertTrue(problems, "two arms asking two different keys were accepted as one key")
        self.assertIn("not the same key", " ".join(problems))
        print("[T426] a key cell that differs: %s" % problems[0][:260])

    def test_a_missing_arm_is_red(self):
        readings = [one for one in self.arm["readings"] if one.get("arm") != ANOTHER_PROCESS]
        problems = arm_problems(readings)
        self.assertTrue(problems, "a run that lost its whole other-process arm was accepted")
        self.assertIn(ANOTHER_PROCESS, " ".join(problems))
        print("[T426] a missing arm: %s" % problems[0][:260])

    def test_a_store_that_still_held_something_is_red(self):
        arm = dict(self.arm)
        arm["store"] = json.loads(json.dumps(self.arm["store"]))
        arm["store"]["held"][HELD_KINDS[0]] = 4096
        problems = store_problems(arm)
        self.assertTrue(problems, "a store that still held a recomputable class was accepted as emptied")
        self.assertIn(HELD_KINDS[0], " ".join(problems))
        print("[T426] a store that still held something: %s" % problems[0][:260])

    def test_a_key_written_in_between_that_answered_the_same_is_red(self):
        arm = dict(self.arm)
        arm["between"] = {"doc": json.loads(json.dumps((arm.get("readings") or [{}])[0].get("doc") or {}))}
        problems = between_problems(arm)
        self.assertTrue(problems, "the key written in between answering the same bytes was accepted")
        self.assertIn("indistinguishable", " ".join(problems))
        print("[T426] a key in between that answered the same: %s" % problems[0][:260])


if __name__ == "__main__":
    unittest.main(verbosity=2)
