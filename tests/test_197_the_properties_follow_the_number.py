#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程（一次真窗口的脚本跑一个 profile，一次控制端口的窗口），所以它在
#   tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""属性面板跟手：一格数字走的是拖动那一条手势覆盖，落笔只在回车或失焦那一下，非法输入点名拒绝。

判的都是产品自报的读数，同一次跑内两臂之差，不与任何存盘基线比：

一、输入中画面跟手：一条写调用本身一格画面都不交（交接那一格不涨、手里那一张不变），紧随其后点名的那
   一条 flush 交出去一批（uploads 涨 1）、那一批恰好蒙一次皮（skin_count = 1），被改那根骨的子骨世界位置跟
   着变；落笔之后读到的子骨位置就是最后一个字打出来的那一份（写下的键复现了你看见的画面）。
二、覆盖只喂求值：打字期间撤销栈深度一格不涨、编辑数据摘要一个字节不变、世界停在那一帧、导出预览里不重放。
三、一次编辑一条撤销项：连打几个字是 0，回车之后恰 1；紧接着失焦不再落第二笔（不是 +2）；另一次编辑失焦
   之后恰又 +1。
四、非法输入点名拒绝：答案里那句话点名这一格与这一串字，一个字节都没写；画面回到打这串字之前的那一份，
   撤销栈与编辑数据摘要一格不动，控件里的字也回到那个数。
五、取消（Esc）不写任何东西，画面回到编辑数据那一份。
六、两次打字与落笔各自的相位账：打字那几拍 evaluation_replay 是 0，落笔那一拍涨（重放与整模型摘要只在
   落笔发生）。
七、步进键（| 与箭头）走的是同一条路：它改的是这一格的数，预览跟手（同一条 flush 前提）、撤销栈不涨，
   回车才落一笔。

判不了的：跟随的帧率与落后（只进 mise run bench，绝对读数只记不判）；覆盖进不进工程文件、导出里看不看得
见（那是导出那几条判据的射程）；面板把这一串字显示成什么样子（那是 i18n / 排版，不是事实）。

跑过的注入（各改一处、重编、跑本模块，跑完改回去）：

* 预览绕开手势覆盖、只把这一帧交出去（app_session_edit.cpp 的 preview_pose_component：
  不再 set_gesture_override / beat_the_gesture）⇒ 七条里六条红，第一条红在"画面跟着走"：uploads
  [3, 3, 3, 4]（两个打字帧一格都没交），子骨一动不动（[0.3, 0.7, 0] -> [0.3, 0.7, 0]）；"覆盖只喂求值"那
  一条红在"this arm judges nothing: the child bone never moved while typing"。
* 去掉"一次编辑只落一笔"那条闸（properties_panel.cpp 的 finished：dirty_ 那两行），并让失焦那一下再把
  同一个槽走一次（Qt 在一次回车之后再失焦时真的会再发一次）⇒ 第三条红："the script drove no two successful
  blurs at all: []"（那一次调用落了两笔事务，被"一次调用写一次「上一次结果」"点名拒绝）。带闸时同一个脚本、同一个第二个
  信号是绿的：闸挡的就是同一个槽的第二个信号。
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

from test_13_gui_shell import gui_environment, text_of  # noqa: E402
from test_92_control_port import Port  # noqa: E402
from control_port_support import run_code  # noqa: E402
from door_support import door, door_script  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t197-properties-follow")

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")

#   这台样机：0 全ての親 / 1 支点 / 2 棒 / 3 先端。1 是被改的那根，2 是它的子骨。
BONE = 1
CHILD = 2
FRAME = 0
COMPONENT = "px"
FIRST = "0.5"
SECOND = "0.75"
THIRD = "1.5"
CANCELLED = "3"
BROKEN = "2x"
#   一个档位的步进：1.5 那一格按一下 | 就是 1.6（步长 0.1 是控件自己的那一格）。
STEP = "1"
STEPPED_VALUE = 1.6
#   打这串字之前先打一个合法的数：于是"画面回到原值"这一条有东西可回（预览真的先动过）。
BROKEN_PREFIX = "2"

MARK = "T197 "
REPLAY_PHASE = "evaluation_replay"
ASSEMBLY_PHASE = "viewport_assembly"
BEAT_HAND_OVER = "viewport_beat_hand_over"

WORLD_SCRIPT = r'''
import json
import mmdm

def named(the_operator, **params):
    answer = mmdm.invoke_operator(the_operator, **params)
    data = answer.get('data')
    return data if isinstance(data, dict) else {}

def line(tag, **cells):
    print("T197 " + tag + " " + json.dumps(cells, sort_keys=True))

def world(bone):
    read = named('pixel_of', bone=bone)
    return [read.get('world_x'), read.get('world_y'), read.get('world_z')]

def ledger():
    cells = named('viewport_ledger')
    return {"uploads": cells.get('uploads'), "skin_count": cells.get('skin_count'),
            "uploaded_vertex_bytes": cells.get('uploaded_vertex_bytes'),
            "uploaded_bone_matrix_rows": cells.get('uploaded_bone_matrix_rows')}

def phases():
    block = named('phases')
    out = {}
    for name, reading in (block or {}).items():
        if isinstance(reading, dict) and isinstance(reading.get('calls'), int):
            out[name] = reading['calls']
    return out

def delta(before, after):
    return {name: after.get(name, 0) - before.get(name, 0) for name in set(before) | set(after)}

def picture():
    cells = named('appearance')
    return {"identity": cells.get('identity'), "batch_sha256": cells.get('batch_sha256'),
            "frame": cells.get('frame')}

def flush():
    cells = named('flush')
    return {"uploads": cells.get('uploads'), "identity": cells.get('identity'),
            "frame": cells.get('frame'), "dirty": cells.get('dirty'),
            "pixels_matched": cells.get('pixels_matched')}

def state():
    cells = named('state')
    return {"undo_depth": cells.get('undo_depth'), "undo_cursor": cells.get('undo_cursor'),
            "frame": cells.get('frame'), "world_frame": cells.get('world_frame'),
            "preview": cells.get('preview'), "profile": cells.get('profile')}

def digest():
    cells = named('digest', scope='edit_data', frame='None', start_frame='None', preview='None')
    return cells.get('digest_value')

def panel():
    cells = named('widgets')
    block = cells.get('properties') or {}
    return {"bone": block.get('bone'), "values": {row.get('component'): row.get('value')
                                                  for row in (block.get('values') or [])},
            "pose_line": block.get('pose_line')}

def say(tag, answer, component=COMPONENT):
    cells = {"answer": answer}
    value = (panel().get('values') or {}).get(component)
    cells["panel_value"] = value
    line(tag, child=world(CHILD), digest=digest(), **state(), **ledger(), **cells)

def the_step(tag, the_call, component=COMPONENT):
    """一条写调用，与它之后点名的那一张画面。

    探针不踢拍：这一次调用自己一格画面都不交（交接那一格不涨，手里那一张还是调用之前那一张），
    画面要由这一条 flush 点名，之后它才是这一步的结果。"""
    before_phases = phases()
    before_picture = picture()
    before_uploads = ledger().get("uploads")
    answer = the_call()
    cells = {"answer": answer}
    cells["call_phases"] = delta(before_phases, phases())
    cells["call_picture_before"] = before_picture
    cells["call_picture_after"] = picture()
    cells["call_uploads"] = {"before": before_uploads, "after": ledger().get("uploads")}
    cells["flush"] = flush()
    value = (panel().get('values') or {}).get(component)
    cells["panel_value"] = value
    line(tag, child=world(CHILD), digest=digest(), **state(), **ledger(), **cells)

def typed(text):
    return lambda: field('typing', text)

def field(phase, text=None):
    params = {"component": COMPONENT, "phase": phase}
    if text is not None:
        params["text"] = text
    try:
        answer = mmdm.invoke_operator('properties_field', **params)
    except Exception as problem:
        return {"ok": False, "message": type(problem).__name__ + ": " + str(problem), "text": None}
    data = answer.get('data') or {}
    return {"ok": bool(answer.get('ok')), "text": data.get('text'), "holding": data.get('holding'),
            "message": answer.get('message')}

for _name, _params in DOOR:
    named(_name, **_params)
    named('flush')
#   这一臂点名了 physics off（--profile none）：新建项目把档位换回这一台宿主形状推出来的那一档（窗口这一跑
#   是默认档），所以这一臂在门之后自己把它关掉。
named('switch_physics', on='off')
named('flush')
named('set_preview', name='export')
named('flush')
named('set_frame', frame=FRAME_NUMBER)
named('flush')
named('select_bone', index=BONE_INDEX)
named('flush')
say("opened", {"ok": True})

the_step("typed-1", typed(FIRST_TEXT))
the_step("typed-2", typed(SECOND_TEXT))
the_step("commit", lambda: field('commit'))
the_step("blur-after-commit", lambda: field('blur'))
the_step("typed-3", typed(THIRD_TEXT))
the_step("blur", lambda: field('blur'))
the_step("typed-broken-1", typed(BROKEN_PREFIX_TEXT))
the_step("typed-broken-2", typed(BROKEN_TEXT))
the_step("commit-broken", lambda: field('commit'))
the_step("typed-cancel", typed(CANCELLED_TEXT))
the_step("cancel", lambda: field('cancel'))
the_step("stepped", lambda: field('step', STEP_TEXT))
the_step("commit-step", lambda: field('commit'))
'''

WORLD_VALUES = (
    ("DOOR", repr(tuple(door(MODEL, MOTION)))),
    ("MODEL_PATH", repr(MODEL)),
    ("MOTION_PATH", repr(MOTION)),
    ("FRAME_NUMBER", str(FRAME)),
    ("BONE_INDEX", str(BONE)),
    ("CHILD", str(CHILD)),
    ("COMPONENT", repr(COMPONENT)),
    ("FIRST_TEXT", repr(FIRST)),
    ("SECOND_TEXT", repr(SECOND)),
    ("THIRD_TEXT", repr(THIRD)),
    ("BROKEN_PREFIX_TEXT", repr(BROKEN_PREFIX)),
    ("BROKEN_TEXT", repr(BROKEN)),
    ("CANCELLED_TEXT", repr(CANCELLED)),
    ("STEP_TEXT", repr(STEP)),
)


def world_script():
    text = WORLD_SCRIPT
    for name, value in WORLD_VALUES:
        text = text.replace(name, value)
    return text


def script_file(name, source):
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    path = os.path.join(TMP, name)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(source)
    return path


def probe_environment():
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "windows"
    env["MMDM_UI_LANG"] = "zh"
    return environment.exe, env


def run_the_window():
    program, env = probe_environment()
    argv = [program, "python", "--script", script_file("properties-follow.py", world_script()),
            "--profile", "none", "--model", MODEL, "--motion", MOTION, "--frame", str(FRAME)]
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=env, cwd=ROOT)
    return proc, text_of(proc)


def cells_of(blob):
    out = {}
    for raw in blob.splitlines():
        if not raw.startswith(MARK):
            continue
        tag, _, payload = raw[len(MARK):].partition(" ")
        try:
            out[tag] = json.loads(payload)
        except ValueError:
            raise AssertionError("the script's own line for %r does not parse: %r" % (tag, raw))
    return out


STEP = re.compile(r"^\[STEP\] window op (?P<index>\d+) (?P<label>.+?) ok=(?P<ok>[01]) status=(?P<status>\S+) "
                  r"action=(?P<action>\S+) command=(?P<command>\S+)")
GIZMO = re.compile(r"^\[GIZMO\] window op (?P<index>\d+) .*?edit_attempted=(?P<attempted>[01]) "
                   r"edit_wrote=(?P<wrote>[01])")


def steps_of(blob):
    out = {}
    for raw in blob.splitlines():
        match = STEP.match(raw)
        if match is not None:
            out[int(match.group("index"))] = {"ok": int(match.group("ok")), "status": match.group("status"),
                                             "label": match.group("label"), "command": match.group("command")}
    return out


def gizmo_edits(blob):
    out = {}
    for raw in blob.splitlines():
        match = GIZMO.match(raw)
        if match is not None:
            out[int(match.group("index"))] = {"attempted": int(match.group("attempted")),
                                             "wrote": int(match.group("wrote"))}
    return out


def field_steps(blob, phase, ok=None):
    """这一次跑里面板那一格走过的算子步：标签是写下来的参数，写回缝那几格在 [GIZMO] 行上按同一个 op 号对。"""
    out = []
    for index, step in sorted(steps_of(blob).items()):
        label = step["label"]
        if not label.startswith("properties_field component=%s " % COMPONENT):
            continue
        if "phase=%s" % phase not in label:
            continue
        if ok is not None and step["ok"] != ok:
            continue
        out.append((index, step))
    return out


def moved(before, after, tolerance=1.0e-4):
    if before is None or after is None:
        return False
    return any(abs(float(a) - float(b)) > tolerance for a, b in zip(before, after))


def same(before, after, tolerance=1.0e-4):
    if before is None or after is None:
        return False
    return all(abs(float(a) - float(b)) <= tolerance for a, b in zip(before, after))


def number(cells, cell):
    value = cells.get(cell)
    if not isinstance(value, int) or isinstance(value, bool):
        raise AssertionError("the reading %r carries no integer in %r: %r" % (cell, sorted(cells), cells))
    return value


TAGS = ("opened", "typed-1", "typed-2", "commit", "blur-after-commit", "typed-3", "blur", "typed-broken-1",
        "typed-broken-2", "commit-broken", "typed-cancel", "cancel", "stepped", "commit-step")


class TheNumberFollowsThePanelTest(unittest.TestCase):
    """一次真窗口的脚本跑：读的是上传账、状态块、编辑数据摘要、面板活控件与答案本身。"""

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.blob = run_the_window()
        cls.cells = cells_of(cls.blob)
        missing = [tag for tag in TAGS if tag not in cls.cells]
        if missing:
            raise AssertionError("the script printed no %r line(s):\n%s" % (missing, cls.blob[-4000:]))

    def test_the_picture_follows_every_typed_number(self):
        """一（第二类：判的是"这一次调用把画面带出来了"那一面，它被推翻了）。

        今天画面只有两处来源：常驻拍那口钟与具名的 flush。探针不踢拍，所以打字与落笔那三次调用自己
        一格画面都不交 —— 交接那一格不涨、上传账不涨、手里那一张还是调用之前那一张；画面是这一次
        flush 点名之后才成为这一步的结果。于是"每个字一批上传、那批恰好蒙一次皮"读的是 flush 之后那一
        拍。拦的仍是同一件事：一次编辑把画面带到这一格的新数上，落笔复现的就是你看过的那一份。"""
        cells = self.cells
        for tag in ("typed-1", "typed-2", "commit"):
            call = cells[tag]
            self.assertEqual(call["call_phases"].get(BEAT_HAND_OVER, 0), 0,
                             "%s handed the picture over inside the call itself (%s=%r): a picture has two sources"
                             " and neither of them is an editing call"
                             % (tag, BEAT_HAND_OVER, call["call_phases"]))
            self.assertEqual(call["call_uploads"]["after"], call["call_uploads"]["before"],
                             "%s put a batch on the device inside the call itself (uploads %r -> %r)"
                             % (tag, call["call_uploads"]["before"], call["call_uploads"]["after"]))
            self.assertEqual(call["call_picture_after"], call["call_picture_before"],
                             "%s changed the picture in hand (%r -> %r): only the resident beat and flush may"
                             % (tag, call["call_picture_before"], call["call_picture_after"]))
        uploaded = [number(cells[tag], "uploads")
                    for tag in ("opened", "typed-1", "typed-2", "commit")]
        self.assertEqual(uploaded[1], uploaded[0] + 1,
                         "the flush named after the first typed number did not hand over exactly one batch"
                         " (uploads %r): the picture does not follow the field" % (uploaded,))
        self.assertEqual(uploaded[2], uploaded[1] + 1,
                         "the flush named after the second typed number did not hand over exactly one batch"
                         " (uploads %r)" % (uploaded,))
        self.assertEqual(uploaded[3], uploaded[2] + 1,
                         "the flush named after the Enter did not hand over exactly one batch (uploads %r): the"
                         " written pose never reached the picture" % (uploaded,))
        #   改形（本票）：蒙皮次数数的"这一拍有没有组出一份新的骨矩阵流"。回车交出去的那一批字节与第二次打字那一批
        #   逐位相同（键复现的正是你看过的那一份姿态），骨矩阵流的版本因此没动 —— 它照样多了一条上传记录
        #   （编辑版本动了），但这一拍没有第二份骨矩阵流要组。于是判的是 [1, 1, 0]，并加判回车那一批的行数为 0。
        skins = [number(cells[tag], "skin_count") for tag in ("typed-1", "typed-2", "commit")]
        self.assertEqual(skins, [1, 1, 0],
                         "the uploaded batches report skin_count=%r for the two typed numbers and the Enter, expected"
                         " 1 / 1 / 0: each typed number is one displayed frame and one beat; the Enter hands over the"
                         " very bytes already on the device, so it composes no second stream" % (skins,))
        rows = [number(cells[tag], "uploaded_bone_matrix_rows") for tag in ("typed-1", "typed-2", "commit")]
        self.assertGreater(rows[0], 0, "the first typed number sent no bone matrix row at all (%r)" % (rows,))
        self.assertGreater(rows[1], 0, "the second typed number sent no bone matrix row at all (%r)" % (rows,))
        self.assertEqual(rows[2], 0,
                         "the Enter re-sent %d bone matrix row(s): the key it writes reproduces the stream that is"
                         " already on the device" % rows[2])
        rest = cells["opened"]["child"]
        first = cells["typed-1"]["child"]
        second = cells["typed-2"]["child"]
        self.assertTrue(moved(rest, first),
                        "the child bone did not move on the first typed number: the number never reached the"
                        " evaluation (child %r -> %r)" % (rest, first))
        self.assertTrue(moved(first, second),
                        "the child bone did not move on the second typed number (child %r -> %r)" % (first, second))
        self.assertTrue(same(second, cells["commit"]["child"]),
                        "the pose after the Enter is not the pose the last typed number showed (child %r -> %r):"
                        " the key written at the transaction does not reproduce what you saw"
                        % (second, cells["commit"]["child"]))
        for tag in ("typed-1", "typed-2", "commit"):
            values = cells[tag]["panel_value"]
            self.assertIsInstance(values, (int, float), "the panel reported no number for %r: %r" % (tag, values))
        self.assertAlmostEqual(float(cells["typed-2"]["panel_value"]), float(SECOND), places=6,
                               msg="the live field does not hold the number that was typed (it reads %r)"
                                   % (cells["typed-2"]["panel_value"],))
        for tag in ("typed-1", "typed-2", "commit"):
            self.assertEqual(number(cells[tag], "frame"), FRAME, cells[tag])
            self.assertEqual(number(cells[tag], "world_frame"), FRAME,
                             "the world moved off the frame the field is being typed on (op %s): a typed number must"
                             " not step or replay the world in the export preview" % tag)
            self.assertEqual(cells[tag]["preview"], "export", cells[tag])
        print("[t197] A: uploads %r, skin_count %r, child %r -> %r -> %r -> %r"
              % (uploaded, skins, rest, first, second, cells["commit"]["child"]))

    def test_the_typed_number_is_not_edit_data(self):
        """二：打字期间撤销栈不涨、编辑数据摘要不动，而子骨照样跟着走；落笔那一下摘要才变一次。"""
        cells = self.cells
        #   开场那几步留下的条数由产品自己报（CELL "opened" 就是它）。
        base = number(cells["opened"], "undo_depth")
        for tag in ("typed-1", "typed-2"):
            self.assertEqual(number(cells[tag], "undo_depth"), base,
                             "a typed number put something on the undo stack (op %s): the candidate pose is not edit"
                             " data" % tag)
        self.assertEqual(cells["typed-1"]["digest"], cells["opened"]["digest"],
                         "typing changed the edit data digest: the candidate pose leaked into the motion")
        self.assertEqual(cells["typed-2"]["digest"], cells["opened"]["digest"])
        self.assertTrue(moved(cells["typed-1"]["child"], cells["typed-2"]["child"]),
                        "this arm judges nothing: the child bone never moved while typing")
        self.assertNotEqual(cells["commit"]["digest"], cells["opened"]["digest"],
                            "the Enter wrote nothing into the motion (the edit data digest did not change)")
        print("[t197] B: undo depth %r / %r / %r, digest %r -> %r -> %r (child still moved: %r -> %r)"
              % (cells["opened"]["undo_depth"], cells["typed-1"]["undo_depth"], cells["typed-2"]["undo_depth"],
                 cells["opened"]["digest"][:8], cells["typed-1"]["digest"][:8], cells["commit"]["digest"][:8],
                 cells["typed-1"]["child"], cells["typed-2"]["child"]))

    def test_one_editing_session_lands_one_undo_entry(self):
        """三：连打几个字 0 条，回车恰 1 条，紧接着失焦不再是第二条；另一次编辑失焦又恰 +1。"""
        cells = self.cells
        base = number(cells["opened"], "undo_depth")
        self.assertEqual(number(cells["typed-3"], "undo_depth"), base + 1,
                         "typing after the first transaction put something on the undo stack (%r, it stood at %r"
                         " after the first Enter)" % (cells["typed-3"]["undo_depth"], base + 1))
        self.assertEqual(number(cells["commit"], "undo_depth"), base + 1,
                         "the Enter did not land exactly one undo entry (depth %r, it was %r)"
                         % (cells["commit"]["undo_depth"], base))
        self.assertEqual(number(cells["blur-after-commit"], "undo_depth"), base + 1,
                         "the blur right after the Enter landed a second undo entry (depth %r): that is +2 for one"
                         " editing session" % cells["blur-after-commit"]["undo_depth"])
        self.assertEqual(number(cells["blur"], "undo_depth"), base + 2,
                         "the blur of the second editing session did not land exactly one undo entry (depth %r)"
                         % cells["blur"]["undo_depth"])
        self.assertEqual(number(cells["stepped"], "undo_depth"), base + 2,
                         "stepping the field put something on the undo stack (depth %r): a step is a candidate pose,"
                         " not edit data" % cells["stepped"]["undo_depth"])
        self.assertEqual(number(cells["commit-step"], "undo_depth"), base + 3,
                         "the Enter after the step did not land exactly one undo entry (depth %r)"
                         % cells["commit-step"]["undo_depth"])
        self.assertEqual(cells["blur-after-commit"]["digest"], cells["commit"]["digest"],
                         "the blur right after the Enter wrote into the motion again")
        steps = (field_steps(self.blob, "typing") + field_steps(self.blob, "step") + field_steps(self.blob, "commit") +
                 field_steps(self.blob, "blur"))
        self.assertTrue(field_steps(self.blob, "typing"), "the script typed into the field not once")
        writes = gizmo_edits(self.blob)
        for index, step in field_steps(self.blob, "typing") + field_steps(self.blob, "step"):
            self.assertEqual(writes.get(index, {}).get("wrote", 0), 0,
                             "a number that was only being edited went through the write-back seam (op %d): a"
                             " candidate pose is not edit data" % index)
        commits = field_steps(self.blob, "commit", ok=1)
        self.assertEqual(len(commits), 2, "the script drove no two successful Enters at all: %r" % (commits,))
        self.assertEqual([writes.get(index, {}).get("wrote", 0) for index, _ in commits], [1, 1],
                         "the Enters went through the write-back seam as %r (expected one write each): %r"
                         % ([writes.get(index, {}) for index, _ in commits], steps))
        blurs = field_steps(self.blob, "blur", ok=1)
        self.assertEqual(len(blurs), 2, "the script drove no two successful blurs at all: %r" % (blurs,))
        self.assertEqual([writes.get(index, {}).get("wrote", 0) for index, _ in blurs], [0, 1],
                         "the blurs went through the write-back seam as %r (expected the one right after the Enter to"
                         " write nothing and the one that ends the second editing session to write once): %r"
                         % ([writes.get(index, {}) for index, _ in blurs], steps))
        print("[t197] C: undo depth typed %r -> Enter %r -> blur %r -> second blur %r -> step %r -> Enter %r; the"
              " seam wrote at ops %r"
              % (cells["typed-3"]["undo_depth"], cells["commit"]["undo_depth"],
                 cells["blur-after-commit"]["undo_depth"], cells["blur"]["undo_depth"], cells["stepped"]["undo_depth"],
                 cells["commit-step"]["undo_depth"], [index for index, _ in commits]))

    def test_a_text_that_is_not_a_number_is_refused_by_name_and_writes_nothing(self):
        """四：非法输入点名拒绝、一个字节都不写；画面回到打这串字之前那一份，撤销栈与摘要一格不动。"""
        cells = self.cells
        before = cells["blur"]
        moved_answer = cells["typed-broken-1"]
        self.assertTrue(moved_answer["answer"].get("ok"), moved_answer)
        self.assertTrue(moved(before["child"], moved_answer["child"]),
                        "this arm judges nothing: the number typed before the broken one did not move the picture"
                        " (%r -> %r)" % (before["child"], moved_answer["child"]))
        refused = cells["commit-broken"]["answer"]
        self.assertFalse(refused.get("ok"), "a text that is not a number was accepted: %r" % (refused,))
        said = str(refused.get("message") or "")
        for wanted in (COMPONENT, BROKEN, "NOTHING"):
            self.assertIn(wanted, said,
                          "the refusal does not name %r (it says %r): a refusal has to point at the field, the text"
                          " and the fact that nothing was written" % (wanted, said))
        self.assertTrue(same(before["child"], cells["commit-broken"]["child"]),
                        "the picture did not go back to the number the motion has after the refusal (child %r -> %r)"
                        % (before["child"], cells["commit-broken"]["child"]))
        self.assertEqual(number(cells["commit-broken"], "undo_depth"), number(before, "undo_depth"),
                         "the refused text changed the undo stack (%r -> %r)"
                         % (before["undo_depth"], cells["commit-broken"]["undo_depth"]))
        self.assertEqual(cells["commit-broken"]["digest"], before["digest"],
                         "the refused text wrote into the motion (the edit data digest changed)")
        self.assertAlmostEqual(float(cells["commit-broken"]["panel_value"]), float(THIRD), places=6,
                               msg="the live field does not read the number the motion has after the refusal (%r)"
                                   % (cells["commit-broken"]["panel_value"],))
        print("[t197] D: refused %r; child %r -> %r -> %r; undo %r -> %r; digest %r -> %r"
              % (said[:120], before["child"], moved_answer["child"], cells["commit-broken"]["child"],
                 before["undo_depth"], cells["commit-broken"]["undo_depth"],
                 before["digest"][:8], cells["commit-broken"]["digest"][:8]))

    def test_a_cancel_writes_nothing_and_puts_the_picture_back(self):
        """五：取消不写任何东西，画面回到编辑数据那一份。"""
        cells = self.cells
        before = cells["commit-broken"]
        dragged = cells["typed-cancel"]
        self.assertTrue(dragged["answer"].get("ok"), dragged)
        self.assertTrue(moved(before["child"], dragged["child"]),
                        "the number typed before the cancel did not move the picture (%r -> %r): this arm judges"
                        " nothing" % (before["child"], dragged["child"]))
        after = cells["cancel"]
        self.assertTrue(same(before["child"], after["child"]),
                        "after the cancel the picture is not back on the number the motion has (%r -> %r): the"
                        " candidate pose outlived the gesture it belonged to" % (before["child"], after["child"]))
        self.assertEqual(number(after, "undo_depth"), number(before, "undo_depth"),
                         "the cancel landed an undo entry (%r -> %r)" % (before["undo_depth"], after["undo_depth"]))
        self.assertEqual(after["digest"], before["digest"], "the cancel wrote into the motion")
        self.assertAlmostEqual(float(after["panel_value"]), float(THIRD), places=6,
                               msg="the live field was left holding the cancelled number (%r)"
                                   % (after["panel_value"],))
        print("[t197] E: cancel child %r -> %r -> %r, undo %r kept"
              % (before["child"], dragged["child"], after["child"], after["undo_depth"]))

    def test_a_step_key_is_the_same_gesture(self):
        """七（第二类：同一条被推翻的期待，步进键那一面）。

        步进也是这一格的一拍预览：这一次调用自己不交画面（交接涨 0、手里那一张不变），画面由紧随其后的
        那一条 flush 带出来 —— 一批上传、恰好蒙一次皮；撤销栈不涨、摘要不动；回车才落一笔。"""
        cells = self.cells
        before = cells["cancel"]
        stepped = cells["stepped"]
        self.assertTrue(stepped["answer"].get("ok"), stepped)
        self.assertEqual(stepped["call_phases"].get(BEAT_HAND_OVER, 0), 0,
                         "the step handed the picture over inside the call itself (%s=%r): a picture has two"
                         " sources and neither of them is an editing call" % (BEAT_HAND_OVER, stepped["call_phases"]))
        self.assertEqual(stepped["call_picture_after"], stepped["call_picture_before"],
                         "the step changed the picture in hand (%r -> %r): only the resident beat and flush may"
                         % (stepped["call_picture_before"], stepped["call_picture_after"]))
        self.assertTrue(moved(before["child"], stepped["child"]),
                        "the step key did not move the picture (%r -> %r): a step is a number typed into this field"
                        % (before["child"], stepped["child"]))
        self.assertEqual(number(stepped, "undo_depth"), number(before, "undo_depth"),
                         "a step landed an undo entry (%r -> %r)"
                         % (before["undo_depth"], stepped["undo_depth"]))
        self.assertEqual(stepped["digest"], before["digest"], "a step wrote into the motion")
        self.assertEqual(number(stepped, "uploads"), number(before, "uploads") + 1,
                         "the flush named after the step did not hand over exactly one batch (uploads %r): the"
                         " picture does not follow the step" % ([before["uploads"], stepped["uploads"]],))
        self.assertEqual(number(stepped, "skin_count"), 1,
                         "the batch a step handed over reports skin_count=%r, expected 1: one step is one beat"
                         % stepped["skin_count"])
        self.assertAlmostEqual(float(stepped["panel_value"]), STEPPED_VALUE, places=5,
                               msg="the live field does not read the stepped number (%r)"
                                   % (stepped["panel_value"],))
        self.assertNotEqual(cells["commit-step"]["digest"], stepped["digest"],
                            "the Enter after the step wrote nothing into the motion")
        self.assertTrue(same(stepped["child"], cells["commit-step"]["child"]),
                        "the Enter after the step does not reproduce the stepped pose (child %r -> %r)"
                        % (stepped["child"], cells["commit-step"]["child"]))
        print("[t197] G: step child %r -> %r, panel %r, undo %r -> %r (Enter) / digest %r -> %r"
              % (before["child"], stepped["child"], stepped["panel_value"], stepped["undo_depth"],
                 cells["commit-step"]["undo_depth"], stepped["digest"][:8], cells["commit-step"]["digest"][:8]))


READ_PHASES = "import mmdm\nresult = mmdm.invoke_operator('phases')['data']\n"


def phase_calls(block):
    calls = {}
    for name, reading in (block or {}).items():
        if not isinstance(reading, dict):
            continue
        value = reading.get("calls")
        if isinstance(value, int) and not isinstance(value, bool):
            calls[name] = value
    return calls


def phase_delta(before, after):
    return {name: after.get(name, 0) - before.get(name, 0) for name in set(before) | set(after)}


class TheTypingCostsNoReplayTest(unittest.TestCase):
    """六：相位表那条读数：打字那几拍不重放，落笔那一拍才重放（整模型摘要就在那一格里算）。"""

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="t197-properties", env={"QT_QPA_PLATFORM": "windows"})
        if cls.port.port is None:
            raise AssertionError("the window opened no control port at all:\n%s"
                                 % "\n".join(cls.port.lines)[-4000:])
        cls.script(door_script(MODEL, MOTION) +
                   "mmdm.invoke_operator('set_preview', name='export')['data']\n"
                   "mmdm.invoke_operator('set_frame', frame=%d)['data']\n"
                   "mmdm.invoke_operator('select_bone', index=%d)['data']\n"
                   "print('OPEN', mmdm.invoke_operator('state')['data'])" % (FRAME, BONE))
        cls.first = cls.bracket("typing-1", cls.typing(FIRST))
        cls.second = cls.bracket("typing-2", cls.typing(SECOND))
        cls.commit = cls.bracket("commit",
                                 "mmdm.invoke_operator('properties_field', component=%r, phase='commit')['ok']"
                                 % COMPONENT)

    @classmethod
    def typing(cls, text):
        return ("mmdm.invoke_operator('properties_field', component=%r, phase='typing', text=%r)['ok']"
                % (COMPONENT, text))

    @classmethod
    def script(cls, code):
        return run_code(cls.port.port, "import mmdm\n" + code)

    @classmethod
    def phases(cls):
        answer = run_code(cls.port.port, READ_PHASES)
        if answer.get("status") != "ok":
            raise AssertionError("the phase table did not run: %s" % answer.get("message"))
        return phase_calls(answer.get("result"))

    @classmethod
    def bracket(cls, label, code):
        before = cls.phases()
        answer = cls.script(code)
        after = cls.phases()
        record = {"label": label, "answer": answer, "delta": phase_delta(before, after)}
        print("[t197] bracket %-9s status=%r replay=%r assembly=%r"
              % (label, answer.get("status"), record["delta"].get(REPLAY_PHASE),
                 record["delta"].get(ASSEMBLY_PHASE)))
        return record

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    def test_typing_never_replays_and_the_transaction_does(self):
        for record in (self.first, self.second):
            self.assertEqual(record["answer"].get("status"), "ok",
                             "the %s bracket did not run: %r"
                             % (record["label"], str(record["answer"].get("message"))[:400]))
            self.assertEqual(record["delta"].get(REPLAY_PHASE, 0), 0,
                             "typing replayed the world (evaluation_replay=%r): a candidate pose must not replay"
                             " anything" % record["delta"].get(REPLAY_PHASE))
            self.assertGreaterEqual(record["delta"].get(ASSEMBLY_PHASE, 0), 1,
                                    "typing did not assemble the frame it shows (viewport_assembly=%r): the picture"
                                    " cannot follow without a beat" % record["delta"].get(ASSEMBLY_PHASE))
        self.assertGreaterEqual(self.commit["delta"].get(REPLAY_PHASE, 0), 1,
                                "the transaction replayed nothing at all (evaluation_replay=%r): the edit never"
                                " reached the world" % self.commit["delta"].get(REPLAY_PHASE))
        print("[t197] F: replay per bracket %r"
              % ({record["label"]: record["delta"].get(REPLAY_PHASE)
                  for record in (self.first, self.second, self.commit)},))


if __name__ == "__main__":
    unittest.main(verbosity=2)
