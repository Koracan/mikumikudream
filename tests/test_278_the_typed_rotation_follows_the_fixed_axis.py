#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起一个窗口进程（一次脚本跑完整串：固定轴骨与自己轴上的两格、普通骨的两格，每一次打字与
#   落笔之后各读一次面板、画面与账行），所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""固定轴骨上的旋转数值输入投影到它自己写下的那一根轴（票 08）。

PMX 给一根骨写下了"轴固定"与那一根轴时，属性面板四格写下去的旋转一律只绕那一根：留下的那一半（twist）写进键，
丢掉的那一半（swing）报出来。样机由 tests/bone_overlay_models.py 写：三根骨，twist 写下 (0.6, 0, 0.8) 与
"轴固定"，arm 是它的子骨（画面跟不跟手看它），plain 一个字节的固定轴都没写（正控）。那一根既不是世界上的
任何一根轴、也不是坐标轴：于是打一格 rx=0.5 既不等于原样写下去的那一份，又真的留下一个绕它的角、丢掉一个
不为零的 swing（轴取 (0, 0, 1) 时，打 rx 折算之后与原姿态相同、产品会说"什么都没改"——那一格判不出东西来）。

一、在 twist 上打一格不在它轴上的（rx = 0.5）：落笔之后键里的旋转只绕 (0.6, 0, 0.8)，转了多少不为零，且就是
   "样机那一根轴 + 打进去的那个数"该给出的那一份。
二、答案与读数报出被丢掉的 swing 角度：窗口账行（[GIZMO] 那一行的 edit_projection / edit_fixed_axis /
   edit_kept_degrees / edit_dropped_degrees）与那条落笔答案说的是同一组数，而且都等于期望那一组（期望值在
   测试这一侧按四元数自己算，不读产品的数）。
三、面板下一次刷新显示的是投影后的值，不是所打的那个数：rx 那一格不再读 0.5，而是折算之后的那一份。
四、预览与落笔是同一份旋转：打字那一拍与落笔那一拍的账行是同一组数，而且子骨的世界位置在打字之后与落笔之后
   相同（预览看见的就是落笔写下去的那一份）。
五、没写固定轴的骨一字不变：同样的两下落笔之后写下去的就是所打的那一份旋转（求值那一侧按长度归一，与改动之前
   同一条路），而账行说没有投影、丢掉了 0 度。
六、反证：把上面两台判据喂坏读数（面板换回所打的那一份 / 账行说丢掉了 0 度 / 账行说绕的是另一根 / 说没有投影），
   每一条都必须红；真读数那一次必须绿。

期望值来自样机写下的那根轴、脚本自己打进去的数与产品自报的那几格；不读 src/ 下的任何文本，不取钟。

判不了什么：
- 拖动那一门（按 r 起手势）上一批已经判过（test_262），本模块不重判。
- "面板那四格开不开"是票 09 的判据（test_275），这里只读那四格开着时写下去的数。
- 打字途中那一格显示的是用户打的那串字（归用户），所以"投影后的值"读的是落笔之后的下一次刷新。
- 轴外一百八十度那一格（twist 在这里没有定义）没有判据：样机打的数离它很远。
- 写进键里的那四个 float 是否逐字节等于投影值：读数是面板那四格（印到小数点后第六位），不是文件字节。
- 窗口进程自己的退出码：判的是这一跑印出来的读数（少一条就红，红里点名缺哪一条与 rc）。写过键的会话在这台
  机器上退出时会以 0xC0000005 / 0xC00000FD 收场（每一次读都已经印出来了），那是窗口入口那一条判据的事。
"""
import json
import math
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

from test_13_gui_shell import gui_environment, text_of  # noqa: E402

import bone_overlay_models as models  # noqa: E402
from door_support import door_script  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t278-the-typed-rotation-follows-the-fixed-axis")

TWIST, ARM, PLAIN = 0, 1, 2
TWIST_AT = (0.0, 0.0, 0.0)
ARM_AT = (0.0, 3.0, 0.0)
PLAIN_AT = (8.0, 0.0, 0.0)
#   样机给 twist 写下的那一根轴（与 test_262 那一份斜轴同一个数）：绕它转，子骨在垂直于它那个平面上挪。
FIXED_AXIS = (0.6, 0.0, 0.8)

FRAME = 0
FIELDS = ("rx", "ry", "rz", "rw")
#   打进去的这一格不在它那一根轴上：于是"留下的 twist"与"丢掉的 swing"都不为零。
TWIST_TYPED = ("rx", "0.5")
#   正控那一臂：plain 没有写固定轴，同样的两下落笔之后写下去的就是所打的数（只由求值按长度归一）。
PLAIN_FIRST = ("ry", "0.7")
PLAIN_TYPED = ("rz", "0.25")

MARK = "T278 "
#   读数与期望值比时的容差：面板那四格印到小数点后第六位，账行印九位；坏读数那几台差的是几十度。
ZERO = 1.0e-3
ALONG = 2.0e-3
CLOSE = 2.0e-3
ROUNDED = 1.0e-5

STEP = re.compile(r"^\[STEP\] window op (?P<index>\d+) (?P<label>.*?) ok=(?P<ok>[01]) ")
GIZMO = re.compile(r"^\[GIZMO\] window op (?P<index>\d+) .*?"
                   r"edit_projection=(?P<projection>[01]) edit_fixed_axis=(?P<axis>[^ ]+) "
                   r"edit_kept_degrees=(?P<kept>\S+) edit_dropped_degrees=(?P<dropped>\S+)")
NUMBER = re.compile(r"[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?")


def model_path():
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    bones = [
        {"name": "twist", "flags": models.PLAIN | models.FIXED_AXIS, "pos": TWIST_AT, "parent": -1,
         "fixed_axis": FIXED_AXIS},
        {"name": "arm", "flags": models.PLAIN, "pos": ARM_AT, "parent": TWIST},
        {"name": "plain", "flags": models.PLAIN, "pos": PLAIN_AT, "parent": -1},
    ]
    return models.write(os.path.join(TMP, "fixed-axis-and-plain.pmx"), bones)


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
    print("T278 " + tag + " " + json.dumps(payload, ensure_ascii=False, sort_keys=True), flush=True)


def panel():
    properties = named("widgets").get("properties") or {}
    rows = properties.get("values") or []
    return {"bone": properties.get("bone"), "bone_name": properties.get("bone_name"),
            "values": dict((one.get("component"), one.get("value")) for one in rows),
            "enabled": dict((one.get("component"), one.get("enabled")) for one in rows)}


def world(bone):
    read = named("pixel_of", bone=bone)
    return [read.get("world_x"), read.get("world_y"), read.get("world_z")]


def field(component, phase, text=None):
    params = {"component": component, "phase": phase}
    if text is not None:
        params["text"] = text
    return trying("properties_field", **params)


@DOOR@named("set_preview", name="export")
named("set_frame", frame=@FRAME@)

# 一至四：固定轴骨上打一格不在它那一根轴上的
say("SAID select_twist", trying("select_row", row="bone:@TWIST@", mode="replace"))
say("PANEL twist_rest", panel())
say("WORLD twist_rest", {"arm": world(@ARM@)})
say("SAID type_twist_typed", field(@TT_COMPONENT@, "typing", @TT_TEXT@))
say("PANEL twist_typed", panel())
say("WORLD twist_typed", {"arm": world(@ARM@)})
say("SAID commit_twist_typed", field(@TT_COMPONENT@, "commit"))
say("PANEL twist_after", panel())
say("WORLD twist_after", {"arm": world(@ARM@)})

# 五：没有写固定轴的那一根，同样的两下落笔之后写下去的就是所打的数
say("SAID select_plain", trying("select_row", row="bone:@PLAIN@", mode="replace"))
say("PANEL plain_rest", panel())
say("SAID type_plain_first", field(@PF_COMPONENT@, "typing", @PF_TEXT@))
say("SAID commit_plain_first", field(@PF_COMPONENT@, "commit"))
say("PANEL plain_first", panel())
say("SAID type_plain_typed", field(@PT_COMPONENT@, "typing", @PT_TEXT@))
say("SAID commit_plain_typed", field(@PT_COMPONENT@, "commit"))
say("PANEL plain_after", panel())
"""

SCRIPT_VALUES = (
    ("@FRAME@", str(FRAME)),
    ("@TWIST@", str(TWIST)),
    ("@ARM@", str(ARM)),
    ("@PLAIN@", str(PLAIN)),
    ("@TT_COMPONENT@", repr(TWIST_TYPED[0])),
    ("@TT_TEXT@", repr(TWIST_TYPED[1])),
    ("@PF_COMPONENT@", repr(PLAIN_FIRST[0])),
    ("@PF_TEXT@", repr(PLAIN_FIRST[1])),
    ("@PT_COMPONENT@", repr(PLAIN_TYPED[0])),
    ("@PT_TEXT@", repr(PLAIN_TYPED[1])),
    ("@DOOR@", door_script(model_path())),
)

#   properties_field 那几行在这一跑里的先后：固定轴骨两格在前，普通骨两格在后。下标是"这一跑里的第几次"，
#   不是产品的算子号：答案与账行按先后对起来，脚本改了顺序这里就点名。
FIELD_CALLS = (
    "properties_field component=%s phase=typing text=%s" % (TWIST_TYPED[0], TWIST_TYPED[1]),
    "properties_field component=%s phase=commit" % (TWIST_TYPED[0],),
    "properties_field component=%s phase=typing text=%s" % (PLAIN_FIRST[0], PLAIN_FIRST[1]),
    "properties_field component=%s phase=commit" % (PLAIN_FIRST[0],),
    "properties_field component=%s phase=typing text=%s" % (PLAIN_TYPED[0], PLAIN_TYPED[1]),
    "properties_field component=%s phase=commit" % (PLAIN_TYPED[0],),
)
TWIST_TYPED_PREVIEW, TWIST_TYPED_COMMIT = 0, 1
PLAIN_TYPED_COMMIT = 5

TAGS = ("SAID select_twist", "PANEL twist_rest", "WORLD twist_rest", "SAID type_twist_typed",
        "PANEL twist_typed", "WORLD twist_typed", "SAID commit_twist_typed", "PANEL twist_after",
        "WORLD twist_after", "SAID select_plain", "PANEL plain_rest", "SAID type_plain_first",
        "SAID commit_plain_first", "PANEL plain_first", "SAID type_plain_typed", "SAID commit_plain_typed",
        "PANEL plain_after")


def script_file(name, source):
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    path = os.path.join(TMP, name)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(source)
    return path


def filled():
    text = SCRIPT
    for name, value in SCRIPT_VALUES:
        text = text.replace(name, value)
    return text


def probe_environment():
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    return environment.exe, env


def run_the_window():
    program, env = probe_environment()
    argv = [program, "python", "--profile", "none", "--script", script_file("typed-rotation.py", filled())]
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env,
                          cwd=ROOT)
    return proc, text_of(proc)


def readings(blob):
    out = {}
    for raw in (blob or "").splitlines():
        if not raw.startswith(MARK):
            continue
        body = raw[len(MARK):]
        brace = body.find("{")
        tag, payload = (body[:brace].strip(), body[brace:]) if brace >= 0 else (body.strip(), "")
        try:
            out[tag] = json.loads(payload)
        except ValueError:
            raise AssertionError("the script's own line for %r does not parse: %r" % (tag, raw))
    return out


def field_rows(blob):
    """properties_field 那几步，按发生的先后：每步的标签、结论与它那一行 [GIZMO] 的投影几格。"""
    ledger = {}
    for raw in (blob or "").splitlines():
        found = GIZMO.match(raw)
        if found is None:
            continue
        ledger[int(found.group("index"))] = {
            "projection": int(found.group("projection")),
            "axis": [float(one) for one in found.group("axis").split(",")],
            "kept": float(found.group("kept")),
            "dropped": float(found.group("dropped")),
            "line": raw,
        }
    rows = []
    for raw in (blob or "").splitlines():
        found = STEP.match(raw)
        if found is None or not found.group("label").startswith("properties_field "):
            continue
        index = int(found.group("index"))
        rows.append({"index": index, "label": found.group("label"), "ledger": ledger.get(index)})
    return rows


def numbers_in(text):
    return [float(one) for one in NUMBER.findall(text or "")]


def unit(axis):
    scale = math.sqrt(sum(float(value) * float(value) for value in axis))
    if scale <= 0.0:
        raise AssertionError("a zero axis was handed to this criterion (%r)" % (axis,))
    return tuple(float(value) / scale for value in axis)


def normalize(rotation):
    scale = math.sqrt(sum(float(value) * float(value) for value in rotation))
    if scale <= 0.0:
        raise AssertionError("a zero quaternion was handed to this criterion (%r)" % (rotation,))
    return tuple(float(value) / scale for value in rotation)


def turn_axis_of(rotation):
    """这一份四元数转的那一根轴（单位向量）与它转了多少（sin(半角) 那一格）。"""
    x, y, z, w = [float(value) for value in rotation]
    amount = math.sqrt(x * x + y * y + z * z)
    if amount <= 0.0:
        return (0.0, 0.0, 0.0), 0.0
    return (x / amount, y / amount, z / amount), amount


def projected(rotation, axis):
    """把这一份旋转折到 axis 那一根上：留下的 twist（写下去的那一份）、留下的角、丢掉的 swing 角（度）。

    期望值从样机写下的那根轴与打进去的那个数在测试这一侧算：q = swing * twist，twist 只留标量与沿轴那一半。
    """
    q = normalize(rotation)
    one = unit(axis)
    along = q[0] * one[0] + q[1] * one[1] + q[2] * one[2]
    twist = (along * one[0], along * one[1], along * one[2], q[3])
    scale = math.sqrt(sum(value * value for value in twist))
    if scale <= 1.0e-9:
        return (0.0, 0.0, 0.0, 1.0), 0.0, 180.0
    twist = tuple(value / scale for value in twist)
    kept = 2.0 * math.acos(min(1.0, abs(twist[3]))) * 180.0 / math.pi
    cosine = min(1.0, abs(sum(one_ * other for one_, other in zip(q, twist))))
    dropped = 2.0 * math.acos(cosine) * 180.0 / math.pi
    return twist, kept, dropped


def replaced(rotation, component, value):
    """所打的那一份四元数：这一帧原来那一份只换掉这一格。"""
    values = list(float(one) for one in rotation)
    values[FIELDS.index(component)] = float(value)
    return tuple(values)


def rotation_of(panel):
    values = panel.get("values") or {}
    return tuple(values.get(name) for name in FIELDS)


def crafted(panel_before, component, value, axis):
    """一臂的期望值：底是落笔之前面板那一份，打进去的是这一格，轴是样机写下的那一根。"""
    typed = replaced(rotation_of(panel_before), component, value)
    written, kept, dropped = projected(typed, axis)
    return {"typed": typed, "written": written, "kept": kept, "dropped": dropped + 0.0, "axis": tuple(axis)}


def along_problems(rotation, wanted, what):
    """这一份旋转是不是只绕 wanted 那一根转的，且真的转了。"""
    problems = []
    if rotation is None or any(value is None for value in rotation):
        problems.append("%s: no rotation was read at all (%r)" % (what, rotation))
        return problems
    axis, amount = turn_axis_of(rotation)
    if amount <= ZERO:
        problems.append("%s: the rotation %r turns nothing, so 'only around its own axis' judges nothing"
                        % (what, list(rotation)))
        return problems
    if abs(sum(one * other for one, other in zip(axis, unit(wanted)))) < 1.0 - ALONG:
        problems.append("%s: the rotation %r turns around %r and the axis the asset wrote down is %r"
                        % (what, list(rotation), axis, unit(wanted)))
    return problems


def written_problems(rotation, expected, what):
    """面板那四个数：写下去的是投影之后的那一份（只绕资产那一根，且就是期望的那一份）。"""
    problems = along_problems(rotation, expected["axis"], what)
    if rotation is None or any(value is None for value in rotation):
        return problems
    if any(abs(float(one) - other) > CLOSE for one, other in zip(rotation, expected["written"])):
        problems.append("%s: the four numbers read %r where the asset's axis %r and the typed rotation %r give"
                        " %r" % (what, list(rotation), list(expected["axis"]), list(expected["typed"]),
                                 list(expected["written"])))
    return problems


def reading_problems(ledger, expected, what):
    """账行那几格：说投影了、轴是样机那一根、留下的角与丢掉的 swing 角都是期望的那一份。"""
    problems = []
    if ledger is None:
        return ["%s: the window's own ledger line carries no projection reading at all" % what]
    if ledger.get("projection") != 1:
        problems.append("%s: the reading says the typed rotation was NOT projected (edit_projection=%r) on a bone"
                        " whose asset writes down the axis %r" % (what, ledger.get("projection"),
                                                                  list(expected["axis"])))
    if abs(sum(one * other for one, other in zip(unit(ledger.get("axis") or (0.0, 0.0, 0.0)),
                                                 unit(expected["axis"])))) < 1.0 - ALONG:
        problems.append("%s: the reading says the axis written is %r where the asset wrote down %r"
                        % (what, list(ledger.get("axis") or ()), list(expected["axis"])))
    for cell, wanted in (("kept", expected["kept"]), ("dropped", expected["dropped"])):
        got = ledger.get(cell)
        if got is None or abs(float(got) - wanted) > CLOSE:
            problems.append("%s: the reading says %s=%r where the asset's axis and the typed rotation give %r"
                            % (what, cell, got, wanted))
    return problems


def moved(before, after, tolerance=1.0e-4):
    if before is None or after is None:
        return False
    return any(abs(float(a) - float(b)) > tolerance for a, b in zip(before, after))


def same(before, after, tolerance=1.0e-4):
    if before is None or after is None:
        return False
    return all(abs(float(a) - float(b)) <= tolerance for a, b in zip(before, after))


def reported(answer):
    return str(answer.get("said") or "") + " " + str(answer.get("message") or "")


class TheTypedRotationFollowsTheFixedAxisTest(unittest.TestCase):
    """一次真窗口的脚本跑：读的是面板自报的那四个数、子骨的世界位置、答案与 [GIZMO] 那一行读数。"""

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.blob = run_the_window()
        cls.cells = readings(cls.blob)
        cls.fields = field_rows(cls.blob)
        #   红的是"这一跑没把判据要的读数印出来"，退出码只跟着写进那句话里当现场：窗口在最后一次读之后倒下
        #   （这台机器上写过键的会话退出时会以 0xC0000005 / 0xC00000FD 收场）是窗口入口那一条判据的事。
        missing = [tag for tag in TAGS if tag not in cls.cells]
        if missing:
            raise AssertionError("the script printed no %r line(s) (the window's own Python exit answered rc=%s):"
                                 "\n%s" % (missing, cls.proc.returncode, (cls.blob or "")[-4000:]))
        print("[t278] the window's own exit: rc=%s (the arms below judge the readings this run printed)"
              % (cls.proc.returncode,))
        labels = [row["label"] for row in cls.fields]
        if labels != list(FIELD_CALLS):
            raise AssertionError("this run drove the properties field as %r, not as the script says it does: the"
                                 " arms below would read another op's reading" % (labels,))

    def reading(self, tag):
        self.assertIn(tag, self.cells, "the script printed no %r line" % tag)
        return self.cells[tag]

    def said(self, name):
        return self.reading("SAID " + name)

    def row(self, position):
        """第 position 次 properties_field：它的结论与那一行 [GIZMO] 的投影几格。"""
        row = self.fields[position]
        if row["ledger"] is None:
            raise AssertionError("window op %d (%s) printed no [GIZMO] line carrying the projection cells: the"
                                 " reading a typed rotation lands is not reported at all"
                                 % (row["index"], row["label"]))
        return row

    def expected(self):
        return crafted(self.reading("PANEL twist_rest"), TWIST_TYPED[0], TWIST_TYPED[1], FIXED_AXIS)

    # 一、落笔之后键里的旋转只绕它自己写下的那一根（面板那四个数给出轴与角）
    def test_the_written_rotation_turns_only_around_the_axis_the_asset_wrote(self):
        expected = self.expected()
        printed = str(self.said("commit_twist_typed").get("said") or "")
        if self.said("commit_twist_typed").get("ok") is not True:
            self.fail("the rotation committed on the fixed-axis bone was refused (%r)" % (printed[:400],))
        rotation = rotation_of(self.reading("PANEL twist_after"))
        problems = written_problems(rotation, expected,
                                    "the rotation a fixed-axis bone was given through the panel")
        self.assertFalse(problems, "\n".join(problems))
        print("[t278] A: the panel reads %r; the asset's axis %r, the typed rotation %r"
              % (rotation_of(self.reading("PANEL twist_after")), list(FIXED_AXIS), list(expected["typed"])))

    # 二、答案与读数报出被丢掉的 swing 角度
    def test_the_answer_and_the_reading_report_the_swing_that_was_dropped(self):
        expected = self.expected()
        problems = reading_problems(self.row(TWIST_TYPED_COMMIT)["ledger"], expected,
                                    "the reading of the commit on the fixed-axis bone")
        if expected["dropped"] <= 1.0:
            problems.append("this arm judges nothing: the typed rotation keeps a swing of only %r deg"
                            % (expected["dropped"],))
        said = numbers_in(reported(self.said("commit_twist_typed")))
        for cell, wanted in (("kept", expected["kept"]), ("dropped", expected["dropped"])):
            if not any(abs(one - wanted) <= CLOSE for one in said):
                problems.append("the answer does not say the %s angle %r (the numbers it carries are %r): the drop"
                                " has to be reported, not silently rewritten" % (cell, wanted, said))
        self.assertFalse(problems, "\n".join(problems))
        print("[t278] B: the reading %r; the answer %r"
              % ({cell: self.row(TWIST_TYPED_COMMIT)["ledger"][cell]
                  for cell in ("projection", "axis", "kept", "dropped")},
                 str(self.said("commit_twist_typed").get("said"))[:280]))

    # 三、面板下一次刷新显示投影后的值，不是所打的数
    def test_the_next_refresh_shows_the_projected_value_and_not_the_typed_one(self):
        expected = self.expected()
        typed_before = rotation_of(self.reading("PANEL twist_typed"))
        after = rotation_of(self.reading("PANEL twist_after"))
        field = self.reading("SAID commit_twist_typed").get("data") or {}
        index = FIELDS.index(TWIST_TYPED[0])
        problems = []
        if typed_before is None or typed_before[index] is None or \
                abs(float(typed_before[index]) - float(TWIST_TYPED[1])) > ZERO:
            problems.append("this arm judges nothing: the cell being typed into did not hold the typed number before"
                            " the commit (%r, typed %s=%s)" % (typed_before, TWIST_TYPED[0], TWIST_TYPED[1]))
        if after is None or after[index] is None:
            problems.append("the panel reports no rotation after the commit (%r)" % (after,))
        else:
            if abs(float(after[index]) - float(TWIST_TYPED[1])) <= ZERO:
                problems.append("the panel's next refresh still reads %s=%r, the number that was typed: the typed"
                                " rotation was silently rewritten instead of the projected one being shown"
                                % (TWIST_TYPED[0], after[index]))
            #   票 05 改过这一格：落笔那条算子的答案写在窗口跟上之前，所以它手里那一格的字还是打进去的那
            #   一个数 —— 两个读数说的是两个时刻，不是两处事实。判"面板的下一次刷新是投影后的值"落在上面那
            #   一格（after）上；这一格判的是"答案带的就是那一刻控件里的字"。
            if abs(float(field.get("text") or "nan") - float(TWIST_TYPED[1])) > CLOSE:
                problems.append("the commit's own answer reads %r for the cell that was typed into, and it has to"
                                " carry what that widget held when the answer was written (%r): the window"
                                " catches up after the answer is written"
                                % (field.get("text"), TWIST_TYPED[1]))
        problems += written_problems(after, expected, "the panel's next refresh")
        self.assertFalse(problems, "\n".join(problems))
        print("[t278] C: typed %s=%s, the cell read %r, the next refresh reads %r (expected %r)"
              % (TWIST_TYPED[0], TWIST_TYPED[1], None if typed_before is None else typed_before[index], after,
                 list(expected["written"])))

    # 四、预览与落笔给出同一个结果
    def test_the_preview_is_the_rotation_the_commit_writes(self):
        expected = self.expected()
        commit = self.row(TWIST_TYPED_COMMIT)["ledger"]
        problems = reading_problems(commit, expected, "the commit of the typed rotation")
        #  打字那一拍没有写回（账行上没有它），它的答案是那一拍自己的那句话：预览说的是同一组数。
        preview = numbers_in(reported(self.said("type_twist_typed")))
        for cell, wanted in (("kept", expected["kept"]), ("dropped", expected["dropped"])):
            if not any(abs(one - wanted) <= CLOSE for one in preview):
                problems.append("the preview's answer does not say the %s angle %r (the numbers it carries are %r):"
                                " the panel showed one rotation and the key gets another" % (cell, wanted, preview))
        if commit is not None:
            for cell, wanted in (("kept", expected["kept"]), ("dropped", expected["dropped"])):
                if not any(abs(one - float(commit[cell])) <= CLOSE for one in preview):
                    problems.append("the preview answers %r where the commit's own reading says %s=%r"
                                    % (preview, cell, commit[cell]))
        during = (self.reading("WORLD twist_typed").get("arm") or [])
        after = (self.reading("WORLD twist_after").get("arm") or [])
        rest = (self.reading("WORLD twist_rest").get("arm") or [])
        if not moved(rest, during):
            problems.append("this arm judges nothing: the preview never moved the child bone (%r -> %r)"
                            % (rest, during))
        if not same(during, after, 1.0e-4):
            problems.append("the pose the preview showed (%r) is not the pose the commit writes (%r): the picture the"
                            " panel showed and the key disagree" % (during, after))
        self.assertFalse(problems, "\n".join(problems))
        print("[t278] D: the child stood at %r while typing and %r after the Enter; the preview's answer said %r,"
              " the commit's reading %r"
              % (during, after, preview, None if commit is None else
                 {cell: commit[cell] for cell in ("projection", "axis", "kept", "dropped")}))

    # 五、没写固定轴的骨一字不变（正控）
    def test_a_bone_without_a_fixed_axis_writes_the_numbers_as_typed(self):
        problems = []
        arms = ((PLAIN_FIRST, "PANEL plain_rest", "PANEL plain_first"),
                (PLAIN_TYPED, "PANEL plain_first", "PANEL plain_after"))
        for (component, value), base_tag, shown_tag in arms:
            base = rotation_of(self.reading(base_tag))
            shown = rotation_of(self.reading(shown_tag))
            if base is None or any(one is None for one in base):
                problems.append("the panel reports no rotation before the %s cell of the bone without a fixed axis:"
                                " this arm judges nothing" % (component,))
                continue
            wanted = normalize(replaced(base, component, value))
            if shown is None or any(one is None for one in shown):
                problems.append("the panel reports no rotation after the %s cell of the bone without a fixed axis"
                                " (%r)" % (component, shown))
                continue
            if any(abs(float(one) - other) > ROUNDED for one, other in zip(shown, wanted)):
                problems.append("a bone whose asset writes down no fixed axis wrote %r where the typed %s=%s is %r:"
                                " nothing may be projected on it" % (list(shown), component, value, list(wanted)))
        ledger = self.row(PLAIN_TYPED_COMMIT)["ledger"]
        if ledger is None:
            problems.append("the commit on the bone without a fixed axis carries no projection reading at all")
        else:
            if ledger["projection"] != 0:
                problems.append("the reading says a bone that wrote down no fixed axis had its rotation projected"
                                " (edit_projection=%r, axis %r)" % (ledger["projection"], ledger["axis"]))
            if abs(ledger["dropped"]) > CLOSE or abs(ledger["kept"]) > CLOSE:
                problems.append("the reading says a bone that wrote down no fixed axis kept %r deg and dropped %r deg"
                                % (ledger["kept"], ledger["dropped"]))
        self.assertFalse(problems, "\n".join(problems))
        print("[t278] E: the plain bone reads %r after %s=%s (the reading %r)"
              % (rotation_of(self.reading("PANEL plain_after")), PLAIN_TYPED[0], PLAIN_TYPED[1],
                 None if ledger is None else {cell: ledger[cell]
                                              for cell in ("projection", "axis", "kept", "dropped")}))

    # 六、反证：坏读数必须红
    def test_the_judgements_turn_red_on_bad_readings(self):
        expected = self.expected()
        ledger = self.row(TWIST_TYPED_COMMIT)["ledger"]
        self.assertEqual(written_problems(expected["written"], expected, "good"), [],
                         "the control reading is judged red to begin with")
        self.assertEqual(reading_problems(ledger, expected, "good"), [],
                         "the control ledger is judged red to begin with")
        self.assertTrue(written_problems(expected["typed"], expected, "the number that was typed"),
                        "a rotation that was never projected was accepted as 'only around its own axis'")
        self.assertTrue(written_problems((0.0, 0.0, 0.0, 1.0), expected, "a rotation that turns nothing"),
                        "a rotation that turns nothing was accepted")
        self.assertTrue(reading_problems(dict(ledger, projection=0), expected, "a reading that says it did not")
                        , "a reading that says the rotation was not projected was accepted")
        self.assertTrue(reading_problems(dict(ledger, dropped=0.0), expected, "a reading that dropped nothing"),
                        "a reading that reports no dropped swing was accepted")
        self.assertTrue(reading_problems(dict(ledger, kept=0.0), expected, "a reading that kept nothing"),
                        "a reading that reports no kept angle was accepted")
        self.assertTrue(reading_problems(dict(ledger, axis=[0.0, 1.0, 0.0]), expected, "a reading of another axis"),
                        "a reading that names another axis was accepted")
        self.assertTrue(reading_problems(None, expected, "no reading at all"),
                        "a commit with no projection reading at all was accepted")


if __name__ == "__main__":
    unittest.main(verbosity=2)
