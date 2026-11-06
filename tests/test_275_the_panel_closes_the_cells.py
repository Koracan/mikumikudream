#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起一个窗口进程（一次 python 脚本跑完整串：五根骨各选一次读面板读数，然后在关掉的格子上
#   打字与落笔、在开着的格子上落笔、一次非法输入、一次无头落笔），所以它在 tests/window_ledger.py 的
#   WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""属性面板每一格的开关读"这一门手势成不成立"：位置三格读能平移、旋转四格读能旋转。

样机由 tests/bone_overlay_models.py 写：五根骨除那两个位与固定轴以外同形（同一位置高度、同一父骨）。
"whole" 两个位都为真；"turns" 只能转；"still" 两个位都为假；"fixed" 两个位都为真且写了固定轴；
"moves" 只能平移。期望值来自写进 PMX 的那几个位，不读 src/ 下的文本，不取钟。

一、能平移又能旋转的那根：七格全开（正控），位置与旋转各落一笔，撤销栈各涨一格。
二、不能平移的那根：位置三格关、旋转四格开；在位置格上打字与落笔都被拒绝，答案点名那根骨与"不能平移"，
   撤销栈、编辑数据摘要、盘上的键帧一格不动。
三、不能旋转的那根：旋转四格关；在旋转格上打字与落笔同样被拒绝，答案说"不能旋转"。
四、两个位都为假的那根：七格全关，位置与旋转各试一次都被拒绝。
五、写了固定轴的那根：旋转四格仍然开着，落一笔真的写进运动（投影那一票接管格子里的数，不在这里关格子）。
六、那句话整个删掉：开着的格子上打一串不是数字的字再落笔，答案与读数（[STEP] 的 message）都点名这一格、
   这一串字与 NOTHING，而不再有 "change number"；这一次跑里每一条被拒绝的 properties_field 读数都没有它，
   面板自己的读数（widgets）里也没有它。会话把一次成功的落笔说成 "change number (...) written into the
   motion" 仍留着（那是会话的答案，不是窗口拼的那句拒绝），所以这里不按整句 "change number" 判成功的那些行。
七、无头驱动仍可落笔：在关掉的那根骨上直接 edit_pose，会话按名拒绝并说明是"能平移"那一位说的不成立。
八、反证（跑过的注入，跑完改回去）：把 properties_panel.cpp 里的开关改成 setEnabled(pose.ok)（永远为真），
   第二、三、四条的读数立刻红（"turns" 的 px=1、py=1、pz=1；"moves" 的 rx=1；"still" 七格全 1），
   其余各条仍绿。完整命令与判词抄在票 09 的 Comments 里。

判不了什么：
- 灰不灰、能不能用鼠标点：那是像素与 Qt 的事，本模块判的是产品自报的每格开关（widgets 读数的 enabled），
  不是截图。窗格被关掉之后鼠标点不动是 Qt 的行为，不由这里判。
- 固定轴那格里"投影到哪一根轴、丢掉多少 swing"：那是投影那一票（spec 四·二）；本模块只判那四格还开着、
  落一笔写得进去。
- 关掉的格子上"用户会看到什么提示"：本票不做提示文案与 tooltip，解释只在答案里。
"""
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _extra in (HERE, os.path.join(ROOT, "tools")):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

from door_support import door_script  # noqa: E402
from test_13_gui_shell import gui_environment, text_of  # noqa: E402

import bone_overlay_models as models  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t275-the-panel-closes-the-cells")

#   五根骨：名字 / 两个位与固定轴 / 位置。
WHOLE, TURNS, STILL, FIXED, MOVES = 0, 1, 2, 3, 4
BONES = (
    ("whole", models.PLAIN, -8.0, None),
    ("turns", models.STILL, -4.0, None),
    ("still", models.VISIBLE | models.OPERABLE, 0.0, None),
    ("fixed", models.PLAIN | models.FIXED_AXIS, 4.0, (0.0, 1.0, 0.0)),
    ("moves", models.MOVE | models.VISIBLE | models.OPERABLE, 8.0, None),
)
NAMES = tuple(name for name, _flags, _x, _axis in BONES)
TRANSLATION = ("px", "py", "pz")
ROTATION = ("rx", "ry", "rz", "rw")
MARK = "T275 "
STEP = re.compile(r"^\[STEP\] window op (?P<index>\d+) (?P<label>.*?) ok=(?P<ok>[01]) ")


def model_path():
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    bones = []
    for name, flags, x, axis in BONES:
        one = {"name": name, "flags": flags, "pos": (x, 10.0, 0.0), "parent": -1}
        if axis is not None:
            one["fixed_axis"] = axis
        bones.append(one)
    return models.write(os.path.join(TMP, "five-bones.pmx"), bones)


SCRIPT = r"""
import json
import mmdm

def named(the_operator, **params):
    answer = mmdm.invoke_operator(the_operator, **params)
    data = answer.get("data")
    return data if isinstance(data, dict) else {}

def trying(the_operator, **params):
    try:
        answer = mmdm.invoke_operator(the_operator, **params)
    except BaseException as exc:
        return {"ok": False, "said": type(exc).__name__ + ": " + str(exc).replace(chr(10), " "), "data": {}}
    data = answer.get("data")
    return {"ok": bool(answer.get("ok")),
            "said": " ".join(str(line) for line in (answer.get("log") or [])),
            "message": answer.get("message"), "data": data if isinstance(data, dict) else {}}

def say(tag, payload):
    print("T275 " + json.dumps({"tag": tag, "payload": payload}, ensure_ascii=False, sort_keys=True), flush=True)

def cells():
    state = named("state")
    return dict((name, state.get(name)) for name in
                ("frame", "candidate_poses", "gesture_bones", "selected_bone", "selected_bones",
                 "undo_depth", "undo_cursor", "dirty"))

def digest():
    return named("digest", scope="edit_data", frame="None", start_frame="None", preview="None").get("digest_value")

def keys():
    rows = named("row_model").get("rows") or []
    return dict((row.get("identity"), list(row.get("key_frames") or ())) for row in rows if row.get("kind") == "bone")

def panel():
    properties = named("widgets").get("properties") or {}
    rows = properties.get("values") or []
    return {"bone": properties.get("bone"), "bone_name": properties.get("bone_name"),
            "has_bone": properties.get("has_bone"),
            "enabled": dict((one.get("component"), one.get("enabled")) for one in rows),
            "values": dict((one.get("component"), one.get("value")) for one in rows)}

def read(tag):
    say("SAID select_" + tag, trying("select_row", row="bone:%d" % BONE, mode="replace"))
    say("PANEL " + tag, panel())

def select(bone):
    return trying("select_row", row="bone:%d" % bone, mode="replace")

def field(component, phase, text=None):
    params = {"component": component, "phase": phase}
    if text is not None:
        params["text"] = text
    return trying("properties_field", **params)

def snapshot(tag):
    say("CELL " + tag, cells())
    say("DIGEST " + tag, {"value": digest()})
    say("KEYS " + tag, keys())

@DOOR@

# 一至五：五根骨各读一次面板的开关
for BONE in range(5):
    read(NAMES[BONE])

# 二至四：关掉的格子上打字与落笔都拒绝，答案点名骨与那一位，会话的「上一次结果」那一格不动
for BONE, NAME, component in ((TURNS, "turns", "px"),
                             (MOVES, "moves", "rx"),
                             (STILL, "still", "px"),
                             (STILL, "still", "rx")):
    tag = "%s_%s" % (NAME, component)
    say("SAID select_" + tag, select(BONE))
    snapshot("before_" + tag)
    say("SAID type_" + tag, field(component, "typing", "1.5"))
    say("SAID commit_" + tag, field(component, "commit"))
    snapshot("after_" + tag)
    say("PANEL after_" + tag, panel())

# 一：两个位都为真的那根，位置与旋转各落一笔
BONE = WHOLE
say("SAID select_whole_for_commit", select(WHOLE))
snapshot("before_whole")
say("SAID type_whole_px", field("px", "typing", "1.5"))
say("SAID commit_whole_px", field("px", "commit"))
snapshot("after_whole_px")
say("SAID type_whole_rx", field("rx", "typing", "0.5"))
say("SAID commit_whole_rx", field("rx", "commit"))
snapshot("after_whole_rx")

# 五：写了固定轴的那根，旋转那一格仍然落得进去
BONE = FIXED
say("SAID select_fixed_for_commit", select(FIXED))
snapshot("before_fixed")
say("SAID type_fixed_rx", field("rx", "typing", "0.5"))
say("SAID commit_fixed_rx", field("rx", "commit"))
snapshot("after_fixed_rx")
say("PANEL after_fixed_rx", panel())

# 六：开着的格子上打一串不是数字的字，落笔点名这一格与这串字，不再有那句话
BONE = WHOLE
say("SAID select_whole_for_text", select(WHOLE))
snapshot("before_broken")
say("SAID type_broken_prefix", field("px", "typing", "2"))
say("SAID type_broken", field("px", "typing", "2x"))
say("SAID commit_broken", field("px", "commit"))
snapshot("after_broken")
say("PANEL after_broken", panel())

# 七：无头驱动在那根不能平移的骨上直接落笔，会话按名拒绝
say("SAID select_turns_for_edit", select(TURNS))
snapshot("before_edit")
say("SAID edit_turns_px", trying("edit_pose", component="px", value=1.0))
snapshot("after_edit")
"""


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
    env["QT_QPA_PLATFORM"] = "offscreen"
    return environment.exe, env


def the_script():
    text = SCRIPT.replace("@DOOR@", door_script(model_path())).replace("NAMES", repr(NAMES)) \
        .replace("MODEL", repr(model_path()))
    for name, value in (("WHOLE", WHOLE), ("TURNS", TURNS), ("STILL", STILL), ("FIXED", FIXED), ("MOVES", MOVES)):
        text = text.replace(name, str(value))
    return text


def run_the_window():
    program, env = probe_environment()
    argv = [program, "python", "--profile", "none", "--script", script_file("panel-cells.py", the_script())]
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=env, cwd=ROOT)
    return proc, text_of(proc)


def readings(blob):
    out = {}
    for raw in (blob or "").splitlines():
        if not raw.startswith(MARK):
            continue
        try:
            record = json.loads(raw[len(MARK):])
        except ValueError:
            raise AssertionError("the script's own line does not parse: %r" % (raw,))
        out[record["tag"]] = record["payload"]
    return out


def steps(blob):
    """[STEP] 那一行是产品的读数：每一条最外层调用的结论与它自己那句话都印在这一行上。"""
    out = {}
    for raw in (blob or "").splitlines():
        if not raw.startswith("[STEP] window op "):
            continue
        head, separator, message = raw.rpartition(" message=")
        if not separator:
            continue
        found = STEP.match(head)
        if found is None:
            continue
        out[int(found.group("index"))] = {"label": found.group("label"), "ok": found.group("ok"),
                                        "message": message}
    return out


def said_of(answer):
    text = str(answer.get("said") or "")
    message = answer.get("message")
    if message:
        text += " " + str(message)
    return text


def enabled_of(cells, tag):
    panel = cells[tag]
    enabled = panel.get("enabled") or {}
    missing = [name for name in TRANSLATION + ROTATION if not isinstance(enabled.get(name), bool)]
    if missing:
        raise AssertionError("the panel's reading %r carries no enabled flag for %s (it says %r): a cell's"
                             " enabled state has to be a product-reported cell, not a screenshot"
                             % (tag, missing, sorted(enabled)))
    return enabled


def open_cells(enabled):
    return tuple(name for name in TRANSLATION + ROTATION if enabled[name])


def number(cells, tag, cell):
    value = cells[tag].get(cell)
    if not isinstance(value, int) or isinstance(value, bool):
        raise AssertionError("the reading %r carries no integer in %r: %r" % (cell, tag, cells[tag]))
    return value


TAGS = tuple(["PANEL " + name for name in NAMES] +
             ["SAID type_%s_%s" % (name, component) for name, component in
              (("turns", "px"), ("moves", "rx"), ("still", "px"), ("still", "rx"))] +
             ["SAID commit_%s_%s" % (name, component) for name, component in
              (("turns", "px"), ("moves", "rx"), ("still", "px"), ("still", "rx"))] +
             ["CELL before_turns_px", "CELL after_turns_px", "KEYS before_turns_px", "KEYS after_turns_px",
              "DIGEST before_turns_px", "DIGEST after_turns_px",
              "CELL before_moves_rx", "CELL after_moves_rx", "KEYS before_moves_rx", "KEYS after_moves_rx",
              "CELL before_still_px", "CELL after_still_px", "CELL before_still_rx", "CELL after_still_rx",
              "SAID commit_whole_px", "CELL before_whole", "CELL after_whole_px", "CELL after_whole_rx",
              "KEYS before_whole", "KEYS after_whole_rx", "DIGEST before_whole", "DIGEST after_whole_rx",
              "SAID commit_fixed_rx", "CELL before_fixed", "CELL after_fixed_rx",
              "KEYS after_fixed_rx", "DIGEST after_fixed_rx",
              "SAID type_broken_prefix", "SAID commit_broken", "CELL before_broken", "CELL after_broken", "DIGEST before_broken",
              "DIGEST after_broken", "PANEL after_broken", "PANEL after_turns_px",
              "SAID edit_turns_px", "CELL before_edit", "CELL after_edit",
              "KEYS before_edit", "KEYS after_edit"])


class TheCellsTheBoneCanHoldTest(unittest.TestCase):
    """一次真窗口的脚本跑：读的是面板自报的每格开关、产品的答案、[STEP] 读数、撤销栈与键帧。"""

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.blob = run_the_window()
        cls.cells = readings(cls.blob)
        cls.steps = steps(cls.blob)
        missing = [tag for tag in TAGS if tag not in cls.cells]
        if missing:
            raise AssertionError("the script printed no %r line(s):\n%s" % (missing, cls.blob[-4000:]))

    def test_a_bone_that_can_do_both_keeps_all_seven_cells_open(self):
        """正控：两个位都为真的那根，七格全开，位置与旋转各落一笔。"""
        enabled = enabled_of(self.cells, "PANEL whole")
        self.assertEqual(open_cells(enabled), TRANSLATION + ROTATION,
                         "a bone that can be moved and rotated does not have all seven cells open: %r" % (enabled,))
        before = number(self.cells, "CELL before_whole", "undo_depth")
        px = self.cells["SAID commit_whole_px"]
        self.assertIs(px.get("ok"), True, "the position cell of a bone that can be moved refused the commit: %r"
                                           % (said_of(px)[:400],))
        self.assertEqual(number(self.cells, "CELL after_whole_px", "undo_depth"), before + 1,
                         "the position commit did not land exactly one undo entry (%r -> %r)"
                         % (before, self.cells["CELL after_whole_px"].get("undo_depth")))
        rx = self.cells["SAID commit_whole_rx"]
        self.assertIs(rx.get("ok"), True, "the rotation cell of a bone that can be rotated refused the commit: %r"
                                           % (said_of(rx)[:400],))
        self.assertEqual(number(self.cells, "CELL after_whole_rx", "undo_depth"), before + 2,
                         "the rotation commit did not land exactly one more undo entry (%r -> %r)"
                         % (before, self.cells["CELL after_whole_rx"].get("undo_depth")))
        keys = self.cells["KEYS after_whole_rx"]
        self.assertIn(0, keys.get("bone:%d" % WHOLE) or (),
                      "the two commits wrote no key on the bone that can do both: %r" % (keys,))
        print("[t275] whole: enabled %r, undo %r -> %r -> %r, keys %r"
              % (open_cells(enabled), before, self.cells["CELL after_whole_px"].get("undo_depth"),
                 self.cells["CELL after_whole_rx"].get("undo_depth"), keys.get("bone:%d" % WHOLE)))

    def test_a_bone_that_cannot_move_closes_the_three_position_cells(self):
        """一：不能平移的那根，位置三格关、旋转四格开（第一条判据）。"""
        enabled = enabled_of(self.cells, "PANEL turns")
        self.assertEqual(open_cells(enabled), ROTATION,
                         "a bone that cannot be moved does not have exactly the four rotation cells open: %r"
                         % (enabled,))
        print("[t275] turns: enabled %r" % (open_cells(enabled),))

    def test_a_closed_position_cell_refuses_a_hand_drive_without_the_sentence(self):
        """一（续）：关掉的位置格上打字与落笔都被拒绝、点名那一位，且不再答那句 change number。"""
        for answer_tag in ("SAID type_turns_px", "SAID commit_turns_px"):
            answer = self.cells[answer_tag]
            self.assertIs(answer.get("ok"), False,
                          "%s was accepted on a cell whose bone says it cannot be moved: %r"
                          % (answer_tag, said_of(answer)[:400]))
            said = said_of(answer)
            for wanted in ("turns", "cannot be moved", "NOTHING"):
                self.assertIn(wanted, said,
                              "%s does not name %r (it says %r): a refusal has to point at the bone, the bit and"
                              " the fact that nothing was written" % (answer_tag, wanted, said[:400]))
        self.assertEqual(said_of(self.cells["SAID commit_turns_px"]).count("change number"), 0,
                         "the closed cell still answers with the sentence the window used to assemble: %r"
                         % (said_of(self.cells["SAID commit_turns_px"])[:400],))
        for cell in ("undo_depth", "undo_cursor", "candidate_poses"):
            self.assertEqual(number(self.cells, "CELL after_turns_px", cell),
                             number(self.cells, "CELL before_turns_px", cell),
                             "the refused typing/commit moved the session's %s (%r -> %r)"
                             % (cell, self.cells["CELL before_turns_px"].get(cell),
                                self.cells["CELL after_turns_px"].get(cell)))
        self.assertEqual(self.cells["DIGEST after_turns_px"], self.cells["DIGEST before_turns_px"],
                         "the refused typing/commit wrote into the motion (the edit-data digest changed)")
        self.assertEqual(self.cells["KEYS after_turns_px"], self.cells["KEYS before_turns_px"],
                         "the refused typing/commit wrote a key: %r -> %r"
                         % (self.cells["KEYS before_turns_px"], self.cells["KEYS after_turns_px"]))
        print("[t275] turns closed cell: answer %r" % (said_of(self.cells["SAID commit_turns_px"])[:240],))

    def test_a_bone_that_cannot_rotate_closes_the_four_rotation_cells(self):
        """三：不能旋转的那根，旋转四格关，位置三格开；旋转格上的打字与落笔都被拒绝并说"不能旋转"。"""
        enabled = enabled_of(self.cells, "PANEL moves")
        self.assertEqual(open_cells(enabled), TRANSLATION,
                         "a bone that cannot be rotated does not have exactly the three position cells open: %r"
                         % (enabled,))
        for answer_tag in ("SAID type_moves_rx", "SAID commit_moves_rx"):
            answer = self.cells[answer_tag]
            self.assertIs(answer.get("ok"), False,
                          "%s was accepted on a cell whose bone says it cannot be rotated: %r"
                          % (answer_tag, said_of(answer)[:400]))
            said = said_of(answer)
            for wanted in ("moves", "cannot be rotated", "NOTHING"):
                self.assertIn(wanted, said,
                              "%s does not name %r (it says %r)" % (answer_tag, wanted, said[:400]))
        self.assertEqual(number(self.cells, "CELL after_moves_rx", "undo_depth"),
                         number(self.cells, "CELL before_moves_rx", "undo_depth"),
                         "the refused rotation moved the undo stack")
        self.assertEqual(self.cells["KEYS after_moves_rx"], self.cells["KEYS before_moves_rx"],
                         "the refused rotation wrote a key")
        print("[t275] moves: enabled %r, answer %r" % (open_cells(enabled),
                                                       said_of(self.cells["SAID commit_moves_rx"])[:240]))

    def test_a_bone_with_neither_bit_closes_all_seven_cells(self):
        """四：两个位都为假的那根，七格全关，位置与旋转各试一次都拒绝。"""
        enabled = enabled_of(self.cells, "PANEL still")
        self.assertEqual(open_cells(enabled), (),
                         "a bone with both bits false still has cells open: %r" % (enabled,))
        for component in ("px", "rx"):
            tag = "SAID commit_still_%s" % component
            answer = self.cells[tag]
            self.assertIs(answer.get("ok"), False, "%s was accepted on a closed cell: %r"
                                                   % (tag, said_of(answer)[:400]))
            self.assertIn("still", said_of(answer),
                          "%s does not name the bone (it says %r)" % (tag, said_of(answer)[:400]))
        print("[t275] still: enabled %r" % (open_cells(enabled),))

    def test_a_fixed_axis_bone_keeps_its_rotation_cells_open(self):
        """五：写了固定轴的那根，旋转四格仍然开着，而且落一笔真的写进运动。"""
        enabled = enabled_of(self.cells, "PANEL fixed")
        self.assertEqual(open_cells(enabled), TRANSLATION + ROTATION,
                         "the fixed-axis bone does not have its four rotation cells open (the projection ticket"
                         " owns what happens in them, not whether they are open): %r" % (enabled,))
        answer = self.cells["SAID commit_fixed_rx"]
        self.assertIs(answer.get("ok"), True, "the rotation cell of the fixed-axis bone refused the commit: %r"
                                               % (said_of(answer)[:400],))
        self.assertEqual(number(self.cells, "CELL after_fixed_rx", "undo_depth"),
                         number(self.cells, "CELL before_fixed", "undo_depth") + 1,
                         "the rotation commit on the fixed-axis bone did not land exactly one undo entry")
        self.assertIn(0, (self.cells["KEYS after_fixed_rx"].get("bone:%d" % FIXED) or ()),
                      "the rotation commit on the fixed-axis bone wrote no key: %r"
                      % (self.cells["KEYS after_fixed_rx"],))
        print("[t275] fixed: enabled %r, undo %r -> %r"
              % (open_cells(enabled), self.cells["CELL before_fixed"].get("undo_depth"),
                 self.cells["CELL after_fixed_rx"].get("undo_depth")))

    def test_the_window_no_longer_assembles_the_change_number_sentence(self):
        """六：开着的格子上一串不是数字的字，答案与读数都点名这一格、这串字与 NOTHING，没有那句话。"""
        answer = self.cells["SAID commit_broken"]
        self.assertIs(answer.get("ok"), False, "a text that is not a number was accepted: %r" % (answer,))
        said = said_of(answer)
        for wanted in ("px", "2x", "NOTHING"):
            self.assertIn(wanted, said,
                          "the refusal does not name %r (it says %r): a refusal has to point at the field, the"
                          " text and the fact that nothing was written" % (wanted, said[:400]))
        self.assertNotIn("change number", said,
                         "the window still assembles the sentence it is supposed to drop: %r" % (said[:400],))
        carrying = {index: step["message"] for index, step in self.steps.items()
                    if step["label"].startswith("properties_field ") and step["ok"] == "0" and
                    "change number" in step["message"]}
        self.assertEqual(carrying, {},
                         "these refused properties_field readings still carry the sentence: %r"
                         % (dict((index, message[:200]) for index, message in carrying.items()),))
        for tag in ("PANEL after_broken", "PANEL after_turns_px"):
            reading = json.dumps(self.cells[tag], ensure_ascii=False)
            self.assertNotIn("change number", reading,
                             "the panel's own reading %r carries the sentence: %r" % (tag, reading[:400]))
        self.assertEqual(number(self.cells, "CELL after_broken", "undo_depth"),
                         number(self.cells, "CELL before_broken", "undo_depth"),
                         "the refused text changed the undo stack (%r -> %r)"
                         % (self.cells["CELL before_broken"].get("undo_depth"),
                            self.cells["CELL after_broken"].get("undo_depth")))
        self.assertEqual(self.cells["DIGEST after_broken"], self.cells["DIGEST before_broken"],
                         "the refused text wrote into the motion (the edit-data digest changed)")
        self.assertEqual(self.cells["PANEL after_broken"].get("bone"), WHOLE,
                         "the panel left the bone whose cell was being typed into: %r"
                         % (self.cells["PANEL after_broken"],))
        print("[t275] broken: %r" % (said[:300],))

    def test_a_headless_drive_is_refused_by_the_session_naming_the_bit(self):
        """七：无头驱动在关掉的那根骨上直接落笔，会话按名拒绝并说明是那一位说的不成立。"""
        answer = self.cells["SAID edit_turns_px"]
        self.assertIs(answer.get("ok"), False, "the session accepted a translation on a bone that cannot be"
                                               " moved: %r" % (said_of(answer)[:400],))
        said = said_of(answer)
        for wanted in ("turns", "cannot be moved", "NOTHING"):
            self.assertIn(wanted, said,
                          "the session's refusal does not name %r (it says %r): the headless answer has to say"
                          " which bit said it does not hold" % (wanted, said[:400]))
        for cell in ("undo_depth", "undo_cursor", "candidate_poses"):
            self.assertEqual(number(self.cells, "CELL after_edit", cell),
                             number(self.cells, "CELL before_edit", cell),
                             "the refused headless commit moved the session's %s" % (cell,))
        self.assertEqual(self.cells["KEYS after_edit"], self.cells["KEYS before_edit"],
                         "the refused headless commit wrote a key")
        print("[t275] headless: %r" % (said[:300],))


if __name__ == "__main__":
    unittest.main(verbosity=2)
