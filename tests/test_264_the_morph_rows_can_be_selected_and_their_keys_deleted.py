#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起两个窗口进程（一个跑完整串：点形态行、在属性面板改权重并回车、时间视图里选中
#   形态键按删除、撤销；一个只跑反证那一臂），所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS
#   里有一笔预算。
"""票 13：形态行点得中，形态键删得掉。

判的是形态那两处编辑面：结构视图里点一行形态会选中它（与骨同一套"一组加一个主选中"的语义，属性面板
对它给一格权重），时间视图里形态键能被选中、被 Delete 删掉，删除仍是一次事务。写回只有一处：属性面板
那一格落笔时走的与票 12 的回车同一条缝（motion_set_morph_key）。

样机是 assets/fixtures/single-leg-ik.pmx 自带的那一条顶点型形态（名字从资产里读，不写死）；它的动作
single-leg-ik.vmd 一个形态键都没有，所以打开时这一帧采出来的权重是 0，面板那一格就是 0。

六组读数，期望值都来自资产、产品自己的另一条读数或产物的字节：
一、点形态行：state 的 selected_morph / selected_morphs 点名那条形态，骨那一格不再兼任（selected_bone=-1）；
   结构视图读数把 morph:0 报成当前行与主选中那一行；属性面板那一格拿着这一帧的权重（0）。接着点模型行，
   形态那一格又空掉（同一套语义：一次点击只有一个主语）。
二、在面板里打字：那一格拿着打进去的数、画面跟着变，而这一帧一条形态键都没有、撤销栈一格不涨。
三、在面板里回车：这一帧多一条形态键（行模型 key_frames 与导出产物各说一次）、撤销栈 +1（深度与游标），
   候选不再握着，画面与打字时的那一份逐位相同（同一个数，两条路同一张画面）。
四、时间视图选中那条键按 Delete：那条键消失、撤销栈 +1、面板那一格回到 0、编辑数据摘要回到打开时那一份；
   撤销一次那条键回来、权重回到 1、编辑数据摘要逐位回到删除之前，再导出一次的形态键记录（名字 / 帧 / 权重）
   与删除之前那一份逐字段相同，两份产物逐字节相同。
五、骨与形态在同一个动作里都有这一帧的键：选中骨那一支删掉，形态那一支一个字节没动；撤销之后两支都在；
   换选形态那一支删掉，骨那一支一个字节没动；再撤销一次两支都在。
六、点不存在的形态行（morph:9）、或点一份两模型工程里不属于当前模型的那条形态行（model:1/morph:0）：
   具名拒绝，而那一条属于当前模型的 morph:0 照样点得中（正控）。

反证：
- 反证一（产品级）：$MMDM_EDIT_BYPASS=direct-write 之上回车，答案点名 bypassed 而 ok=0，撤销栈一格不涨
  （这一次写绕开了算子，于是"落笔也经过写回缝"这一条必须红）。这是第二个窗口跑，臂很短。
- 反证二（读数）：把删除前后两次的编辑数据摘要当作期望值互相换掉，比较必须红。

判不了什么：
- 形态的类别分组（眼睛、嘴、眉）在行模型里，本模块不判分组是否好看，只判行点得中。
- 哪一条形态被拖了会不会改变画面，由行模型那一格（逐形态）回答，是另一张票。
- 骨与形态不能同时被选中成一组：一次点击只有一个主语（与控制器那一格同形），所以第五条判的是"同一个动作
  里两支都有这一帧的键"。
- 形态键的删除走的写算子名是 motion_restore_morph_record（形态键的"拿掉一条记录"只有那一处实现，与撤销
  共用、区别只在它把这一笔记到撤销栈上），本模块不判那个名字，只判键消失、撤销 +1、撤销之后记录逐位回来。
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

import fixture_bytes  # noqa: E402
import hashing  # noqa: E402
from test_13_gui_shell import gui_environment, text_of  # noqa: E402
from door_support import door  # noqa: E402
from test_248_a_multi_model_project_survives_the_round_trip import (  # noqa: E402
    with_another_identity)

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t264-morph-rows-and-keys")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")
MOTION = os.path.join(FIXTURES, "single-leg-ik.vmd")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
FRAME = 0
BONE = 0
BONE_COMPONENT = "px"
BONE_VALUE = 1.5
WEIGHT = "1.0"
MORPH_WEIGHT = 1.0
SECOND_TRANSLATION = -0.85

INJECTIONS = ("MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
              "MMDM_RESTORE_BYPASS", "MMDM_TAKEOVER_BYPASS", "MMDM_TIMELINE_CACHE_CORRUPT",
              "MMDM_TIMELINE_TIME_BASE", "MMDM_GIZMO_FLIP_AXIS", "MMDM_GIZMO_IGNORE_CONSTRAINT",
              "MMDM_PICK_IGNORE_MARKER", "MMDM_PICK_NEAREST_BONE", "MMDM_GESTURE_IGNORE_MODEL")


def fold(text, limit=2500):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def the_morph_of_the_asset():
    """样机的那一条形态：名字从资产字节里读，不写死一个名字。"""
    with open(MODEL, "rb") as handle:
        morphs = fixture_bytes.pmx(handle.read())["morphs"]
    if len(morphs) != 1:
        raise AssertionError("the sample model carries %d morph(s), and this module's arms are written for the one"
                             " vertex morph: %r" % (len(morphs), morphs))
    if morphs[0]["type"] != fixture_bytes.PMX_MORPH_VERTEX:
        raise AssertionError("the sample model's morph %r is not a vertex morph (type %r)"
                             % (morphs[0]["name"], morphs[0]["type"]))
    return morphs[0]["name"]


def work(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def run_cli(*argv):
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("the command line program %s is missing; add it with: mise run build" % CLI)
    env = dict(os.environ)
    for injection in INJECTIONS:
        env.pop(injection, None)
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=ROOT, env=env)


def model_segments(path):
    """scene.models 数组里每一个模型对象的字节切片（按花括号深度切，字符串里的括号不算）。"""
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    marker = '"models": ['
    at = text.find(marker)
    if at < 0:
        raise AssertionError("the project file %s has no scene.models array" % path)
    out = []
    depth = 0
    start = -1
    in_string = False
    escaped = False
    for pos in range(at + len(marker), len(text)):
        ch = text[pos]
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch == "{":
            if depth == 0:
                start = pos
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                out.append(text[start:pos + 1])
        elif ch == "]" and depth == 0:
            break
    return out


def the_two_model_project():
    """一份两模型工程：用产品自己的存盘造出来，再把 scene.models 那一段复制一份、挪开那份实例。"""
    one = work("one-model.project.json")
    proc = run_cli("timeline_dump", "--output", work("one-model.dump.json"), "--model", MODEL, "--motion", MOTION,
                   "--profile", "none", "--scrub", str(FRAME), "--project-save", one)
    if proc.returncode != 0 or not os.path.isfile(one):
        raise AssertionError("cannot build the one-model project this module's setup needs:\n%s" % text_of(proc))
    segments = model_segments(one)
    if len(segments) != 1:
        raise AssertionError("the setup project %s holds %d model object(s), not 1" % (one, len(segments)))
    with open(one, encoding="utf-8") as handle:
        text = handle.read()
    segment = segments[0]
    second = segment.replace('"translation": [0, 0, 0]', '"translation": [%.9g, 0, 0]' % SECOND_TRANSLATION, 1)
    second = with_another_identity(second, 2)
    if second == segment:
        raise AssertionError("the copied model segment did not change: the two instances would be the same one")
    end = text.index(segment) + len(segment)
    target = work("two-model.project.json")
    with open(target, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text[:end] + ",\n      " + second + text[end:])
    return target


def morph_keys_of(path):
    with open(path, "rb") as handle:
        keys = fixture_bytes.vmd(handle.read()).get("morph_keys") or []
    return [{"name": key["name"], "frame": key["frame"], "weight": key["weight"]} for key in keys]


def bytes_digest(path):
    return hashing.sha256_file(path)

SCRIPT = r"""
import json
import mmdm

MORPH = @MORPH@
FRAME = @FRAME@
BONE = @BONE@
BONE_COMPONENT = @BONE_COMPONENT@
BONE_VALUE = @BONE_VALUE@
WEIGHT = @WEIGHT@
MODEL = @MODEL@
MOTION = @MOTION@
BAKED_ONE = @BAKED_ONE@
BAKED_TWO = @BAKED_TWO@
TWO_MODEL_PROJECT = @TWO_MODEL_PROJECT@


def named(the_operator, **params):
    answer = mmdm.invoke_operator(the_operator, **params)
    data = answer.get("data")
    return data if isinstance(data, dict) else {}


def trying(the_operator, **params):
    try:
        answer = mmdm.invoke_operator(the_operator, **params)
    except BaseException as exc:
        return {"ok": False, "said": type(exc).__name__ + ": " + str(exc).replace(chr(10), " ")}
    return {"ok": bool(answer.get("ok")), "said": " ".join(str(line) for line in (answer.get("log") or []))}


def say(tag, payload):
    print("T264 " + tag + " " + json.dumps(payload, ensure_ascii=False, sort_keys=True))


def cells():
    state = named("state")
    return dict((name, state.get(name)) for name in
                ("frame", "selected_bone", "selected_bone_name", "selected_bones", "selected_morph",
                 "selected_morphs", "undo_depth", "undo_cursor", "candidate_morphs", "gesture_morphs"))


def panel():
    block = named("widgets").get("properties") or {}
    return {"has_morph": block.get("has_morph"), "morph": block.get("morph"),
            "weight": block.get("morph_weight"), "has_bone": block.get("has_bone")}


def rows():
    out = {}
    for row in (named("row_model").get("rows") or []):
        out[str(row.get("identity"))] = {"name": row.get("name"), "kind": row.get("kind"),
                                        "key_frames": list(row.get("key_frames") or ())}
    return out


def view():
    reading = named("structure_view")
    return {"selected_identity": reading.get("selected_identity"),
            "session_selected_identity": reading.get("session_selected_identity"),
            "main_mark_identity": reading.get("main_mark_identity"),
            "matches": reading.get("selection_matches_the_session"),
            "selected_rows": reading.get("selected_rows")}


def the_time_view():
    reading = named("time_view")
    return {"selected_key_present": reading.get("selected_key_present"),
            "selected_key_row": reading.get("selected_key_row"),
            "selected_key_frame": reading.get("selected_key_frame")}


def edit_data():
    return named("digest", scope="edit_data", frame="None", start_frame="None", preview="None").get("digest_value")


def picture():
    return named("digest", scope="viewport_batch", frame=FRAME, start_frame=FRAME, preview="export").get("digest_value")


def scene(tag):
    say("CELL " + tag, cells())
    say("PANEL " + tag, panel())
    say("KEYS " + tag, rows())
    say("DIGEST " + tag, {"edit": edit_data(), "picture": picture()})


for _name, _params in DOOR:
    say("SAID " + _name, trying(_name, **_params))
say("SAID set_frame", trying("set_frame", frame=FRAME))
say("SAID time_display", trying("time_display", filter="all"))
scene("opened")

# 一、结构视图里点一行形态，再点模型行看它被换掉
say("SAID select_morph", trying("structure_row", row="morph:0"))
scene("selected")
say("VIEW selected", view())
say("SAID select_model", trying("structure_row", row="model:0"))
scene("after_model")

# 二、面板里打字：候选，不落键
say("SAID select_again", trying("structure_row", row="morph:0"))
say("SAID type", trying("properties_field", component="morph", phase="typing", text=WEIGHT))
scene("typing")

# 三、面板里回车：这一帧一条形态键、一次事务
say("SAID commit", trying("properties_field", component="morph", phase="commit"))
scene("commit")
say("SAID export_one", trying("export_baked_vmd", path=BAKED_ONE))

# 四、时间视图里选中那条形态键按删除，再撤销
say("SAID cell_morph", trying("time_cell", row="morph:0", frame=FRAME))
say("KEY selected", the_time_view())
say("SAID delete_morph", trying("time_key", key="delete"))
scene("deleted")
say("SAID undo_morph", trying("undo"))
scene("restored")
say("SAID export_two", trying("export_baked_vmd", path=BAKED_TWO))

# 五、骨与形态在同一帧都有键：删除只动被选中的那一支
say("SAID select_bone", trying("select_bone", index=BONE))
say("SAID bone_edit", trying("edit_pose", component=BONE_COMPONENT, value=BONE_VALUE))
say("SAID bone_key", trying("keypose", bone="None", frame=FRAME))
say("SAID morph_key", trying("edit_morph", morph=MORPH, weight=WEIGHT, phase="commit"))
scene("mixed")
say("SAID cell_bone", trying("time_cell", row="bone:%d" % BONE, frame=FRAME))
say("SAID delete_bone_key", trying("time_key", key="delete"))
scene("bone_deleted")
say("SAID undo_bone", trying("undo"))
scene("bone_undone")
say("SAID cell_morph_again", trying("time_cell", row="morph:0", frame=FRAME))
say("SAID delete_morph_key", trying("time_key", key="delete"))
scene("morph_deleted")
say("SAID undo_morph_again", trying("undo"))
scene("morph_undone")

# 六、具名拒绝：不存在的形态行、不属于当前模型的那一条
say("SAID missing_morph", trying("structure_row", row="morph:9"))
say("SAID open_two_models", trying("open_project", path=TWO_MODEL_PROJECT))
scene("two_models")
say("SAID other_model", trying("structure_row", row="model:1/morph:0"))
scene("after_other_model")
say("SAID own_model", trying("structure_row", row="morph:0"))
scene("after_own_model")
"""

BYPASS_SCRIPT = r"""
import json
import mmdm

MORPH = @MORPH@
FRAME = @FRAME@
MODEL = @MODEL@
MOTION = @MOTION@


def trying(the_operator, **params):
    try:
        answer = mmdm.invoke_operator(the_operator, **params)
    except BaseException as exc:
        return {"ok": False, "said": type(exc).__name__ + ": " + str(exc).replace(chr(10), " ")}
    return {"ok": bool(answer.get("ok")), "said": " ".join(str(line) for line in (answer.get("log") or []))}


def say(tag, payload):
    print("T264 " + tag + " " + json.dumps(payload, ensure_ascii=False, sort_keys=True))


def state():
    reading = mmdm.invoke_operator("state").get("data") or {}
    return dict((name, reading.get(name)) for name in ("undo_depth", "undo_cursor", "candidate_morphs"))


def keys():
    rows = (mmdm.invoke_operator("row_model").get("data") or {}).get("rows") or []
    return [list(row.get("key_frames") or ()) for row in rows if row.get("kind") == "morph"]


for _name, _params in DOOR:
    say("SAID " + _name, trying(_name, **_params))
say("SAID set_frame", trying("set_frame", frame=FRAME))
say("SAID select_morph", trying("structure_row", row="morph:0"))
say("CELL before", state())
say("SAID commit", trying("edit_morph", morph=MORPH, weight="1.0", phase="commit"))
say("CELL after", state())
say("KEYS after", keys())
"""


NEEDED = ("SAID new_project", "SAID import_model", "SAID open_motion", "SAID set_frame", "SAID time_display",
          "SAID select_morph",
          "SAID select_model", "SAID select_again", "SAID type", "SAID commit", "SAID export_one", "SAID cell_morph",
          "SAID delete_morph", "SAID undo_morph", "SAID export_two", "SAID select_bone", "SAID bone_edit",
          "SAID bone_key", "SAID morph_key", "SAID cell_bone", "SAID delete_bone_key", "SAID undo_bone",
          "SAID cell_morph_again", "SAID delete_morph_key", "SAID undo_morph_again", "SAID missing_morph",
          "SAID open_two_models", "SAID other_model", "SAID own_model", "CELL opened", "PANEL opened", "KEYS opened",
          "DIGEST opened", "CELL selected", "PANEL selected", "KEYS selected", "DIGEST selected", "VIEW selected",
          "CELL after_model", "CELL typing", "PANEL typing", "KEYS typing", "DIGEST typing", "CELL commit",
          "PANEL commit", "KEYS commit", "DIGEST commit", "KEY selected", "CELL deleted", "PANEL deleted",
          "KEYS deleted", "DIGEST deleted", "CELL restored", "PANEL restored", "KEYS restored", "DIGEST restored",
          "CELL mixed", "KEYS mixed", "CELL bone_deleted", "KEYS bone_deleted", "CELL bone_undone", "KEYS bone_undone",
          "CELL morph_deleted", "KEYS morph_deleted", "CELL morph_undone", "KEYS morph_undone", "CELL two_models",
          "CELL after_other_model", "CELL after_own_model")


def readings(blob):
    found = re.compile(r"^T264 (?P<tag>.*?) (?P<json>[\[{].*[\]}])$")
    out = {}
    for raw in (blob or "").splitlines():
        match = found.match(raw.strip())
        if match is None:
            continue
        out[match.group("tag")] = json.loads(match.group("json"))
    return out


def run_a_window(name, source, extra_env=None):
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    for injection in INJECTIONS:
        env.pop(injection, None)
    for key, value in (extra_env or {}).items():
        env[key] = value
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(source)
    proc = subprocess.run([environment.exe, "python", "--profile", "none", "--script", path],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=ROOT)
    return proc, text_of(proc)


class TheMorphRowsAndTheirKeys(unittest.TestCase):
    """一次窗口的脚本跑完整串：读的是 state / row_model / widgets / structure_view / time_view / 摘要与产物。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.morph = the_morph_of_the_asset()
        cls.two_model_project = the_two_model_project()
        cls.baked_one = work("baked-one.vmd")
        cls.baked_two = work("baked-two.vmd")
        #   数那几格按数写进脚本（它们要在脚本里参与 %d / 比较），名字与路径那几格按字面量写。
        values = (("DOOR", repr(tuple(door(MODEL, MOTION)))), ("@MORPH@", repr(cls.morph)),
                  ("@FRAME@", str(FRAME)), ("@BONE@", str(BONE)),
                  ("@BONE_COMPONENT@", repr(BONE_COMPONENT)), ("@BONE_VALUE@", str(BONE_VALUE)),
                  ("@WEIGHT@", repr(WEIGHT)), ("@MODEL@", repr(MODEL)), ("@MOTION@", repr(MOTION)),
                  ("@BAKED_ONE@", repr(cls.baked_one)), ("@BAKED_TWO@", repr(cls.baked_two)),
                  ("@TWO_MODEL_PROJECT@", repr(cls.two_model_project)))
        source = SCRIPT
        for token, value in values:
            source = source.replace(token, value)
        proc, cls.blob = run_a_window("morph-rows.py", source)
        if proc.returncode != 0:
            raise AssertionError("the window's own Python exit answered rc=%s: %s" % (proc.returncode, fold(cls.blob)))
        cls.cells = readings(cls.blob)
        missing = [tag for tag in NEEDED if tag not in cls.cells]
        if missing:
            raise AssertionError("the window printed no %r line(s): %s" % (missing, fold(cls.blob[-4000:])))
        bypass = BYPASS_SCRIPT
        for token, value in (("DOOR", repr(tuple(door(MODEL, MOTION)))), ("@MORPH@", repr(cls.morph)),
                             ("@FRAME@", str(FRAME)), ("@MODEL@", repr(MODEL)), ("@MOTION@", repr(MOTION))):
            bypass = bypass.replace(token, value)
        bypass_proc, blob = run_a_window("morph-bypass.py", bypass, {"MMDM_EDIT_BYPASS": "direct-write"})
        if bypass_proc.returncode != 0:
            raise AssertionError("the bypass arm's window answered rc=%s: %s" % (bypass_proc.returncode, fold(blob)))
        cls.bypass = readings(blob)
        for tag in ("SAID new_project", "SAID import_model", "SAID open_motion", "SAID set_frame",
                    "SAID select_morph", "CELL before", "SAID commit", "CELL after", "KEYS after"):
            if tag not in cls.bypass:
                raise AssertionError("the bypass arm printed no %r line: %s" % (tag, fold(blob)))

    def said(self, tag):
        return self.cells["SAID " + tag]

    # ---- 一、点形态行：选中它，面板给出它的权重 ------------------------------------------------

    def test_a_morph_row_is_selected_and_the_panel_gives_it_a_weight(self):
        self.assertIs(self.said("select_morph")["ok"], True, self.said("select_morph").get("said"))
        selected = self.cells["CELL selected"]
        self.assertEqual(selected.get("selected_morph"), self.morph,
                         "a click on the row 'morph:0' did not select that morph: %r" % (selected,))
        self.assertEqual(list(selected.get("selected_morphs") or ()), [self.morph],
                         "the selection does not hold that one morph: %r" % (selected,))
        self.assertEqual(selected.get("selected_bone"), -1,
                         "a morph row left a bone selected: a morph is not a bone and one click has one subject (%r)"
                         % (selected,))
        self.assertEqual(list(selected.get("selected_bones") or ()), [], selected)
        self.assertIs(self.cells["PANEL opened"].get("has_morph"), False,
                      "before any click the panel already reports a morph (%r)" % (self.cells["PANEL opened"],))
        shown = self.cells["VIEW selected"]
        for cell in ("selected_identity", "session_selected_identity", "main_mark_identity"):
            self.assertEqual(shown.get(cell), "morph:0",
                             "the structure view does not report the morph row as %s: %r" % (cell, shown))
        self.assertIs(shown.get("matches"), True, shown)
        self.assertEqual(shown.get("selected_rows"), 1, shown)
        panel = self.cells["PANEL selected"]
        self.assertIs(panel.get("has_morph"), True, "the panel does not report a morph field: %r" % (panel,))
        self.assertEqual(panel.get("morph"), self.morph,
                         "the panel's morph field is not on the selected morph (%r)" % (panel,))
        self.assertEqual(float(panel.get("weight")), 0.0,
                         "this motion carries no morph key, so the weight this frame reads is 0 and the panel has to"
                         " show that number (it reads %r)" % (panel.get("weight"),))
        self.assertIs(self.said("select_model")["ok"], True, self.said("select_model").get("said"))
        after = self.cells["CELL after_model"]
        self.assertEqual(after.get("selected_morph"), "",
                         "a click on the model row left the morph selected: one click has one subject (%r)" % (after,))
        print("[t264] A: the row morph:0 selects %r, the panel holds weight %r, the view reports %r"
              % (self.morph, panel.get("weight"), shown.get("selected_identity")))

    # ---- 二 / 三、面板里打字只出候选，回车一条形态键一次事务 --------------------------------------

    def test_typing_holds_the_candidate_and_the_return_writes_one_morph_key(self):
        typing = self.cells["CELL typing"]
        self.assertEqual(typing.get("candidate_morphs"), 1,
                         "typing into the panel's morph field held no candidate weight: %r" % (typing,))
        self.assertEqual(list(typing.get("gesture_morphs") or ()), [self.morph], typing)
        opened = self.cells["CELL opened"]
        for cell in ("undo_depth", "undo_cursor"):
            self.assertEqual(self.cells["CELL typing"].get(cell), opened.get(cell),
                             "typing a weight is not an edit, and the undo stack's %s moved %r -> %r"
                             % (cell, opened.get(cell), typing.get(cell)))
        self.assertEqual(list(self.cells["KEYS typing"]["morph:0"]["key_frames"]), [],
                         "typing a weight wrote a key: %r" % (self.cells["KEYS typing"]["morph:0"],))
        digests = (self.cells["DIGEST opened"], self.cells["DIGEST typing"])
        self.assertEqual(digests[1]["edit"], digests[0]["edit"],
                         "typing a weight changed the edit data digest: the candidate leaked into the motion")
        self.assertNotEqual(digests[1]["picture"], digests[0]["picture"],
                            "the picture did not follow the typed weight (both digests are %s): this arm judges"
                            " nothing" % (digests[1]["picture"],))
        self.assertIs(self.said("commit")["ok"], True, self.said("commit").get("said"))
        commit = self.cells["CELL commit"]
        self.assertEqual(list(self.cells["KEYS commit"]["morph:0"]["key_frames"]), [FRAME],
                         "the Return wrote no morph key on frame %d: %r"
                         % (FRAME, self.cells["KEYS commit"]["morph:0"]))
        self.assertEqual(commit.get("undo_cursor"), typing.get("undo_cursor") + 1,
                         "one Return is one edit: the undo cursor moved %r -> %r"
                         % (typing.get("undo_cursor"), commit.get("undo_cursor")))
        self.assertEqual(commit.get("undo_depth"), typing.get("undo_depth") + 1,
                         "one Return is one undo entry: depth %r -> %r"
                         % (typing.get("undo_depth"), commit.get("undo_depth")))
        self.assertEqual(commit.get("candidate_morphs"), 0,
                         "after the Return the candidate is gone, the answer still holds %r"
                         % (commit.get("candidate_morphs"),))
        self.assertEqual(float(self.cells["PANEL commit"].get("weight")), MORPH_WEIGHT,
                         "the panel's field does not read the weight the key carries: %r"
                         % (self.cells["PANEL commit"],))
        landed = self.cells["DIGEST commit"]
        self.assertEqual(landed["picture"], digests[1]["picture"],
                         "the key carries the number the candidate held, so the picture has to be the same one:"
                         " typing %s, keyed %s" % (digests[1]["picture"], landed["picture"]))
        self.assertNotEqual(landed["edit"], digests[1]["edit"],
                            "the Return wrote nothing into the motion (the edit data digest did not change)")
        keys = morph_keys_of(self.baked_one)
        self.assertEqual(keys, [{"name": self.morph, "frame": FRAME, "weight": MORPH_WEIGHT}],
                         "the baked product carries %r where the panel wrote one key (morph %r, frame %d, weight %r)"
                         % (keys, self.morph, FRAME, MORPH_WEIGHT))
        print("[t264] B: typing held %r (no key, no undo entry), the Return wrote one key (cursor %r -> %r) and the"
              " product carries %r" % (typing.get("gesture_morphs"), typing.get("undo_cursor"),
                                       commit.get("undo_cursor"), keys))

    # ---- 四、时间视图里删掉那条形态键，撤销把记录原样放回来 ----------------------------------------

    def test_the_delete_takes_the_key_and_the_undo_brings_it_back_bit_for_bit(self):
        self.assertIs(self.said("cell_morph")["ok"], True, self.said("cell_morph").get("said"))
        key = self.cells["KEY selected"]
        self.assertIs(key.get("selected_key_present"), True, "the click selected no key: %r" % (key,))
        self.assertEqual((key.get("selected_key_row"), key.get("selected_key_frame")), ("morph:0", FRAME), key)
        self.assertIs(self.said("delete_morph")["ok"], True, self.said("delete_morph").get("said"))
        commit = self.cells["CELL commit"]
        deleted = self.cells["CELL deleted"]
        self.assertEqual(list(self.cells["KEYS deleted"]["morph:0"]["key_frames"]), [],
                         "the Delete left the morph key behind: %r" % (self.cells["KEYS deleted"]["morph:0"],))
        self.assertEqual(deleted.get("undo_cursor"), commit.get("undo_cursor") + 1,
                         "one Delete is one edit: the undo cursor moved %r -> %r"
                         % (commit.get("undo_cursor"), deleted.get("undo_cursor")))
        self.assertEqual(float(self.cells["PANEL deleted"].get("weight")), 0.0,
                         "after the Delete this frame reads weight 0 and the panel has to show that number (%r)"
                         % (self.cells["PANEL deleted"],))
        self.assertEqual(self.cells["DIGEST deleted"]["edit"], self.cells["DIGEST opened"]["edit"],
                         "after the Delete the edit data is not back to the one the motion had before the key was"
                         " written")
        self.assertEqual(self.cells["DIGEST deleted"]["picture"], self.cells["DIGEST opened"]["picture"],
                         "after the Delete the picture is not the one the motion itself makes")
        self.assertIs(self.said("undo_morph")["ok"], True, self.said("undo_morph").get("said"))
        restored = self.cells["CELL restored"]
        self.assertEqual(list(self.cells["KEYS restored"]["morph:0"]["key_frames"]), [FRAME],
                         "the undo did not put the morph key back: %r" % (self.cells["KEYS restored"]["morph:0"],))
        self.assertEqual(restored.get("undo_cursor"), commit.get("undo_cursor"),
                         "the undo did not put the cursor back: %r -> %r"
                         % (deleted.get("undo_cursor"), restored.get("undo_cursor")))
        self.assertEqual(float(self.cells["PANEL restored"].get("weight")), MORPH_WEIGHT,
                         "the key is back but this frame does not read its weight again: %r"
                         % (self.cells["PANEL restored"],))
        self.assertEqual(self.cells["DIGEST restored"], self.cells["DIGEST commit"],
                         "the undone key does not reproduce the edit data and the picture of the key that was"
                         " deleted: %r vs %r" % (self.cells["DIGEST restored"], self.cells["DIGEST commit"]))
        first = morph_keys_of(self.baked_one)
        second = morph_keys_of(self.baked_two)
        self.assertEqual(second, first,
                         "the morph key that came back is not the one that was deleted: %r -> %r" % (first, second))
        self.assertEqual(bytes_digest(self.baked_two), bytes_digest(self.baked_one),
                         "the product of the session after the undo is not the product of the session before the"
                         " Delete, byte for byte")
        print("[t264] C: delete cursor %r -> %r, undo -> %r; the key %r came back and the product is byte for byte"
              " the one before the Delete" % (commit.get("undo_cursor"), deleted.get("undo_cursor"),
                                              restored.get("undo_cursor"), second))

    # ---- 五、骨与形态在同一帧都有键：删除只动被选中的那一支 ----------------------------------------

    def test_the_group_that_holds_both_kinds_loses_only_the_selected_key(self):
        bone = "bone:%d" % BONE
        mixed = self.cells["KEYS mixed"]
        self.assertEqual(list(mixed[bone]["key_frames"]), [FRAME], "the bone key did not land: %r" % (mixed[bone],))
        self.assertEqual(list(mixed["morph:0"]["key_frames"]), [FRAME],
                         "the morph key did not land: %r" % (mixed["morph:0"],))
        cursor = self.cells["CELL mixed"]["undo_cursor"]
        self.assertIs(self.said("cell_bone")["ok"], True, self.said("cell_bone").get("said"))
        self.assertIs(self.said("delete_bone_key")["ok"], True, self.said("delete_bone_key").get("said"))
        after = self.cells["KEYS bone_deleted"]
        self.assertEqual(list(after[bone]["key_frames"]), [], "the Delete left the bone key behind: %r" % (after[bone],))
        self.assertEqual(list(after["morph:0"]["key_frames"]), [FRAME],
                         "deleting the bone key touched the morph key: %r" % (after["morph:0"],))
        self.assertEqual(self.cells["CELL bone_deleted"]["undo_cursor"], cursor + 1,
                         "one Delete is one edit: the undo cursor moved %r -> %r"
                         % (cursor, self.cells["CELL bone_deleted"]["undo_cursor"]))
        self.assertIs(self.said("undo_bone")["ok"], True, self.said("undo_bone").get("said"))
        back = self.cells["KEYS bone_undone"]
        self.assertEqual((list(back[bone]["key_frames"]), list(back["morph:0"]["key_frames"])), ([FRAME], [FRAME]),
                         "one undo did not put both keys back where they were: %r" % (back,))
        self.assertIs(self.said("cell_morph_again")["ok"], True, self.said("cell_morph_again").get("said"))
        self.assertIs(self.said("delete_morph_key")["ok"], True, self.said("delete_morph_key").get("said"))
        other = self.cells["KEYS morph_deleted"]
        self.assertEqual(list(other["morph:0"]["key_frames"]), [],
                         "the Delete left the morph key behind: %r" % (other["morph:0"],))
        self.assertEqual(list(other[bone]["key_frames"]), [FRAME],
                         "deleting the morph key touched the bone key: %r" % (other[bone],))
        self.assertIs(self.said("undo_morph_again")["ok"], True, self.said("undo_morph_again").get("said"))
        again = self.cells["KEYS morph_undone"]
        self.assertEqual((list(again[bone]["key_frames"]), list(again["morph:0"]["key_frames"])), ([FRAME], [FRAME]),
                         "one undo did not put both keys back where they were: %r" % (again,))
        self.assertEqual(self.cells["CELL morph_undone"]["undo_cursor"], cursor,
                         "the two deletes and the two undos do not leave the cursor where they found it: %r -> %r"
                         % (cursor, self.cells["CELL morph_undone"]["undo_cursor"]))
        print("[t264] D: the bone Delete left the morph key alone (%r), the morph Delete left the bone key alone (%r),"
              " and one undo put each back" % (after["morph:0"]["key_frames"], other[bone]["key_frames"]))

    # ---- 六、两条具名拒绝，以及同一个身份属于当前模型时的正控 --------------------------------------

    def test_a_morph_row_that_is_not_there_or_not_in_this_model_is_refused_by_name(self):
        missing = self.said("missing_morph")
        self.assertIs(missing["ok"], False, "a row no row model holds was accepted: %r" % (missing,))
        self.assertIn("morph:9", str(missing.get("said")),
                      "the refusal does not name the row that is not there: %r" % (str(missing.get("said"))[:400],))
        self.assertIs(self.said("open_two_models")["ok"], True, self.said("open_two_models").get("said"))
        other = self.said("other_model")
        self.assertIs(other["ok"], False,
                      "a morph row of another model was accepted as a selection of the current one: %r" % (other,))
        self.assertIn("model:1/morph:0", str(other.get("said")),
                      "the refusal does not name the row it refused: %r" % (str(other.get("said"))[:400],))
        self.assertEqual(self.cells["CELL after_other_model"].get("selected_morph"), "",
                         "the refused row still put something into the selection: %r"
                         % (self.cells["CELL after_other_model"],))
        self.assertIs(self.said("own_model")["ok"], True,
                      "the same identity inside the current model is refused too, so this arm judges nothing: %r"
                      % (self.said("own_model"),))
        self.assertEqual(self.cells["CELL after_own_model"].get("selected_morph"), self.morph,
                         "the morph row of the current model did not become the selection: %r"
                         % (self.cells["CELL after_own_model"],))
        print("[t264] E: %r refused by name, %r refused by name, 'morph:0' of the current model accepted"
              % (str(missing.get("said"))[:80], str(other.get("said"))[:80]))

    # ---- 反证一：写回缝被绕过的落笔要点名 ----------------------------------------------------------

    def test_a_write_that_bypasses_the_seam_is_named(self):
        arm = self.bypass
        for tag in ("SAID new_project", "SAID import_model", "SAID open_motion", "SAID set_frame",
                    "SAID select_morph"):
            self.assertIs(arm[tag]["ok"], True, "the setup step %r was refused: %r" % (tag, arm[tag].get("said")))
        commit = arm["SAID commit"]
        self.assertIs(commit["ok"], False, "a write that bypassed the seam answered ok=1: %r" % (commit,))
        self.assertIn("bypassed", str(commit.get("said")),
                      "the answer does not name the bypass it took: %r" % (str(commit.get("said"))[:400],))
        self.assertEqual(arm["CELL after"]["undo_depth"], arm["CELL before"]["undo_depth"],
                         "a bypassed write went through the operator and landed an undo entry (%r -> %r): %r"
                         % (arm["CELL before"]["undo_depth"], arm["CELL after"]["undo_depth"], arm["CELL after"]))
        self.assertEqual(arm["KEYS after"], [[FRAME]],
                         "the bypassed write did not land the key it wrote directly: %r" % (arm["KEYS after"],))
        print("[t264] F: the bypassed write said %r, undo depth %r, keys %r"
              % (str(commit.get("said"))[:90], arm["CELL after"]["undo_depth"], arm["KEYS after"]))

    # ---- 反证二：两条编辑数据摘要不能被互换 --------------------------------------------------------

    def test_the_two_edit_digests_cannot_be_swapped_for_one_another(self):
        commit = self.cells["DIGEST commit"]["edit"]
        deleted = self.cells["DIGEST deleted"]["edit"]
        self.assertNotEqual(deleted, commit,
                            "the two readings this arm compares are the same digest (%s): it judges nothing" % commit)
        with self.assertRaises(AssertionError):
            self.assertEqual(deleted, commit, "a doctored expectation must be caught")
        with self.assertRaises(AssertionError):
            self.assertEqual(commit + "0", commit, "a doctored digest must be caught")
        print("[t264] G: the keyed edit data %s and the deleted one %s cannot stand for one another"
              % (commit[:12], deleted[:12]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
