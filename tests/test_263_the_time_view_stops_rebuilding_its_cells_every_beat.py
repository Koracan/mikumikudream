#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 这一支判的是窗口里时间视图每一拍做了多少活，一步都离不开真窗口。
"""票 17：时间视图不再每一拍重建每一个格子。

一拍里行集合与可见范围没变时，格子重建 0 次、一份行也不复制；换一次行过滤档、换一次当前模型、
行集合真的变了的时候才各重建一次。格子按身份寻址、按行槽位画，不再每次现造一份字符串。

六组读数，全部来自产品自报的读数与盘上的像素：
一、暂停且不换帧：产品自报的拍数真的走过几拍，那几拍里格子重建 0 次、新造格子 0 个。
二、换一次行过滤档：格子重建恰好 1 次，而可见行真的换了（两次读数的身份不是同一串）。
三、换一次当前模型：格子重建恰好 1 次，重建之后每一行都属于新模型。
四、像素：加键 / 删键 / 换档三种情形各一次往返 —— 改动那一下时间视图的像素真的变了（正控），
   撤销（换档则是换回来）之后裁出来的那一块与改动之前逐字节相同。
五、键总数翻倍：同一台窗口里两臂（每轨 4 键 / 8 键）各跑同样几拍，格子重建次数与新造格子数
   逐格相同、都是 0；两臂的键总数由行模型的 key_frames 数出来，真的是 2 倍。
六、判不了什么：本票不判"顺不顺"，也不判一拍的墙钟时长（时长只进 bench）；行模型自己的排序
   不在每拍路上，不在本票。

期望值来自产品另一条读数（拍数、行模型、状态）与盘上的 PNG 字节，不读 src/ 下的任何文本。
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

from test_13_gui_shell import gui_environment  # noqa: E402
from test_28_gui_screenshot import png_pixels  # noqa: E402
from test_253_the_current_model_is_a_cell_that_already_exists import with_second_model  # noqa: E402
from mmd_harness import scale_motion  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t263-time-view-cells")
SHOTS = os.path.join(TMP, "shots")
MODEL = os.path.join("assets", "fixtures", "structure-groups.pmx")
MOTION = os.path.join("assets", "fixtures", "structure-groups.vmd")
PAIR = os.path.join("assets", "fixtures", "collision-pair.pmx")
PAIR_MOTION = os.path.join("assets", "fixtures", "collision-pair.vmd")

#: 两臂只差这一个旋钮：每轨键数。dense 那一臂正好是 few 的两倍。
ARM_KEYS = (("few", 4), ("many", 8))
#: 两臂共享的帧域（0..SPAN）：键的位置不同，帧域这一项在臂之间不动。
SPAN = 30
#: 每一臂在同一个窗口里走几拍（play 算子的一拍就是一次显示帧推进）。
TICKS = 5
#: 暂停那一档要等到产品自报的拍数走过几拍（等的是可判事件，不是钟）。
PAUSED_BEATS = 3
#: 泵事件循环的次数上限：到了还没等到拍，就是"这一拍根本没来"，由判词点名，不是超时。
PUMP_TRIES = 600
#: 加键那一笔写进去的平移值（与样机里已有的任何一个值都不同，所以它是真的编辑）。
EDIT_VALUE = "1.25"

SCRIPT = """
import json
import os

import mmdm


def say(tag, name, payload):
    print(tag + " " + name + " " + json.dumps(payload, ensure_ascii=False, sort_keys=True))


def said(operator, **params):
    try:
        answer = mmdm.invoke_operator(operator, **params)
    except BaseException as exc:
        return {"ok": False, "refused": True,
                "said": type(exc).__name__ + ": " + str(exc).replace(chr(10), " ")}
    return {"ok": bool(answer.get("ok")), "data": answer.get("data")}


def view():
    return mmdm.invoke_operator("time_view")["data"]


def rows():
    return mmdm.invoke_operator("row_model")["data"]


def cell():
    return mmdm.invoke_operator("state")["data"]


def beats():
    return mmdm.invoke_operator("widgets")["data"]["time_view"]["beat_count"]


def pump_until_beats(how_many):
    start = beats()
    pumps = 0
    while pumps < @PUMP_TRIES@:
        mmdm.invoke_operator("flush")
        pumps += 1
        if beats() - start >= how_many:
            break
    return {"start": start, "end": beats(), "pumps": pumps}


def grab(label, name):
    path = os.path.join(@SHOTDIR@, name + ".png")
    if os.path.isfile(path):
        os.remove(path)
    before = view().get("grid")
    answer = said("screenshot", path=path)
    after = view().get("grid")
    say("SHOT", label, {"path": path, "box_before": before, "box_after": after, "answer": answer})
    return path


mmdm.invoke_operator("open_model", path=@MODEL@)
mmdm.invoke_operator("open_motion", path=@MOTION@)

say("SAID", "preview", said("set_preview", name="real-time"))
say("SAID", "appearance", said("appearance"))
say("VIEW", "paused-before", view())
say("BEAT", "paused", pump_until_beats(@PAUSED_BEATS@))
say("VIEW", "paused-after", view())

say("VIEW", "filter-before", view())
say("SAID", "filter-all", said("time_display", filter="all"))
say("VIEW", "filter-after", view())
say("SAID", "filter-selected", said("time_display", filter="selected"))
say("VIEW", "filter-back", view())

model_rows = rows()
bone = None
for one in model_rows["rows"]:
    if one["identity"].startswith("bone:") and one["key_frames"]:
        bone = one
        break
say("PICK", "bone", bone)
say("SAID", "select", said("select_bone", index=int(bone["identity"].split(":")[1])))
picked = view()
cursor = picked["frame"]
columns = max(1, picked["columns_on_screen"])
first = max(picked["start_frame"], picked["scroll_frame"] + 1)
last = min(picked["end_frame"], picked["scroll_frame"] + columns - 1, picked["end_frame"] - 1)
on_bone = set(entry["frame"] for entry in picked["cells"] if entry["identity"] == bone["identity"])
free = None
for frame in range(first, last + 1):
    if frame not in on_bone:
        free = frame
        break
say("PICK", "frames", {"free": free, "cursor": cursor, "first": first, "last": last,
                       "bone": bone["identity"], "keys": sorted(on_bone)})

grab("add-before", "add-before")
say("SAID", "stand", said("set_frame", frame=free))
say("SAID", "add", said("edit_pose", component="py", value=@EDIT_VALUE@))
grab("add-changed", "add-changed")
say("SAID", "add-undo", said("undo"))
say("SAID", "add-back", said("set_frame", frame=cursor))
grab("add-restored", "add-restored")

target = None
for entry in picked["cells"]:
    if entry["identity"] == bone["identity"] and first <= entry["frame"] <= last:
        target = entry
        break
say("PICK", "target", target)
grab("delete-before", "delete-before")
say("SAID", "pick-key", said("time_cell", row=target["identity"], frame=target["frame"]))
say("SAID", "delete", said("delete_key"))
grab("delete-changed", "delete-changed")
say("SAID", "delete-undo", said("undo"))
say("SAID", "delete-back", said("set_frame", frame=cursor))
grab("delete-restored", "delete-restored")

grab("filter-before-pixels", "filter-before")
say("SAID", "filter-all-again", said("time_display", filter="all"))
grab("filter-changed", "filter-changed")
say("SAID", "filter-selected-again", said("time_display", filter="selected"))
grab("filter-restored", "filter-restored")

for arm, motion in (("few", @FEW@), ("many", @MANY@)):
    say("SAID", arm + "-motion", said("open_motion", path=motion))
    say("ROWS", arm, rows())
    say("VIEW", arm + "-before", view())
    say("SAID", arm + "-play", said("play", ticks=@TICKS@))
    say("VIEW", arm + "-after", view())

say("SAID", "project", said("open_project", path=@PROJECT@))
say("VIEW", "model0", view())
say("STATE", "model0", cell())
say("SAID", "model-one", said("select_bone", index=@BONE@, model="#2"))
say("VIEW", "model1", view())
say("STATE", "model1", cell())
"""

TAG = re.compile(r"^(?P<tag>[A-Z][A-Z ]*[A-Z]) (?P<name>\S+) (?P<json>\{.*\})$")


def fold(text, limit=1600):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def work(name):
    os.makedirs(TMP, exist_ok=True)
    return os.path.join(TMP, name)


def run_cli(*argv):
    """产品自己的命令行那一半（造两模型工程、读骨名）：一条窗口都不起。"""
    exe = os.path.join(ROOT, "build", "mmdm.exe")
    if not os.path.isfile(exe):
        raise unittest.SkipTest("the command line program %s is missing; add it with: mise run build" % exe)
    env = dict(os.environ)
    for name in ("MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
                 "MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_WINDOW_SYNC_HALF", "MMDM_OPERATOR_READING_ARM"):
        env.pop(name, None)
    return subprocess.run([exe, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)


def inspect_model(relative_path):
    """模型的骨名与模型名（样本的轨道就是它们）：与 bench 同一个读者。"""
    proc = run_cli("inspect", "--model", relative_path, "--format", "json")
    if proc.returncode != 0:
        raise AssertionError("inspecting %s failed (rc=%d): %s"
                             % (relative_path, proc.returncode, fold(proc.stderr or proc.stdout)))
    entry = json.loads(proc.stdout)["models"][0]
    return {"model_name": entry["name"], "names": [bone["name"] for bone in entry["bones"]],
            "bones": len(entry["bones"])}


def build_arms(model):
    """两臂的动作样本：同一个生成器、同一个模型、同一条帧域，只有每轨键数不同。"""
    os.makedirs(SHOTS, exist_ok=True)
    arms = {}
    for label, keys_per_track in ARM_KEYS:
        path = os.path.join(TMP, "%s.vmd" % label)
        record = scale_motion.build_sample(path, model["names"], keys_per_track, span=SPAN,
                                           model_name=model["model_name"])
        record["label"] = label
        arms[label] = record
    return arms


def two_model_project():
    """两模型工程：产品自己的 timeline_dump 存一份，再把第二段模型并进去（唯一的拼接实现）。"""
    one = work("one-model.project.json")
    two = work("two-model.project.json")
    proc = run_cli("timeline_dump", "--model", PAIR, "--motion", PAIR_MOTION, "--profile", "none",
                   "--scrub", "10", "--output", work("one-model.json"), "--project-save", one)
    if proc.returncode != 0 or not os.path.isfile(one):
        raise AssertionError("the one-model project this module's setup needs cannot be built (%d):\n%s"
                             % (proc.returncode, fold(proc.stderr or proc.stdout)))
    with_second_model(one, two)
    return two


def write_script(body):
    os.makedirs(SHOTS, exist_ok=True)
    path = os.path.join(TMP, "the-time-view-cells.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)
    return path


def script_text(arms, project):
    return (SCRIPT.replace("@MODEL@", repr(MODEL)).replace("@MOTION@", repr(MOTION))
            .replace("@FEW@", repr(arms["few"]["path"])).replace("@MANY@", repr(arms["many"]["path"]))
            .replace("@PROJECT@", repr(project)).replace("@SHOTDIR@", repr(SHOTS))
            .replace("@EDIT_VALUE@", repr(EDIT_VALUE)).replace("@TICKS@", str(TICKS))
            .replace("@PAUSED_BEATS@", str(PAUSED_BEATS)).replace("@PUMP_TRIES@", str(PUMP_TRIES))
            .replace("@BONE@", "1"))


def run_window(arms, project):
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    # 截图与真像素只有真窗口才有：离屏的空壳没有像素，那条算子会按缺窗口具名拒绝
    env["QT_QPA_PLATFORM"] = "windows"
    for name in ("MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
                 "MMDM_WINDOW_SYNC_HALF", "MMDM_OPERATOR_NO_ACCOUNTING", "MMDM_OPERATOR_READING_ARM",
                 "MMDM_RHI_BACKEND", "QT_WIDGETS_RHI_BACKEND"):
        env.pop(name, None)
    script = write_script(script_text(arms, project))
    #   不点名 --profile：驻留节拍要的正是真的物理步进器（null-stepper 的会话里世界不站在游标上，
    #   那台窗口一拍都不会走，暂停那一格就没有可判的事件）
    return subprocess.run([environment.exe, "python", "--script", script],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=env, cwd=ROOT)


_RUN = []


def the_run():
    """整支模块共用一扇窗口：这一跑就是整串动作，每个用例只读它自己那一段读数。"""
    if not _RUN:
        model = inspect_model(MODEL)
        arms = build_arms(model)
        project = two_model_project()
        proc = run_window(arms, project)
        _RUN.append({"model": model, "arms": arms, "project": project, "proc": proc,
                     "readings": readings(proc)})
    return _RUN[0]


def readings(proc):
    out = []
    for line in (proc.stdout or "").splitlines():
        match = TAG.match(line.strip())
        if match is None:
            continue
        out.append((match.group("tag"), match.group("name"), json.loads(match.group("json"))))
    return out


def the_run_text():
    return fold((the_run()["proc"].stdout or "") + (the_run()["proc"].stderr or ""))


def payload(tag, name):
    for found_tag, found_name, data in the_run()["readings"]:
        if found_tag == tag and found_name == name:
            return data
    raise AssertionError("the window script printed no %r reading for %r: %s"
                         % (tag, name, the_run_text()))


def view(name):
    return payload("VIEW", name)


def said(name):
    record = payload("SAID", name)
    if not record.get("ok"):
        raise AssertionError("the operator call %r did not run: %s" % (name, json.dumps(record)))
    return record.get("data")


def counter(reading, key, where):
    value = reading.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise AssertionError("%s: the time view reading carries no %r counter (it reads %r); the two"
                             " counters this criterion needs are cell_rebuilds (how many times the cell"
                             " list was rebuilt) and cells_built (how many cells those rebuilds built): %s"
                             % (where, key, value, json.dumps(reading.get(key))))
    return value


def delta(before, after, key, where):
    return counter(after, key, where) - counter(before, key, where)


def crop(picture, box, where):
    """整窗图里的那一块：按读数自报的格子矩形裁，越界就点名（不猜）。"""
    width, height, channels, data = picture
    if not isinstance(box, dict):
        raise AssertionError("%s: the time view reading carries no grid rectangle at all (%r): the pixels"
                             " of that panel cannot be cut out of the window picture without it"
                             % (where, box))
    x, y = int(box.get("x", -1)), int(box.get("y", -1))
    wide, high = int(box.get("width", 0)), int(box.get("height", 0))
    if x < 0 or y < 0 or wide <= 0 or high <= 0 or x + wide > width or y + high > height:
        raise AssertionError("%s: the grid rectangle %r does not fit inside the %dx%d window picture"
                             % (where, box, width, height))
    out = bytearray()
    for row in range(y, y + high):
        at = (row * width + x) * channels
        out += data[at:at + wide * channels]
    return bytes(out)


def shot(name, where):
    """一次抓图的原始读数与它盘上的像素、它裁出来的那一块。"""
    record = payload("SHOT", name)
    answer = record.get("answer") or {}
    if not answer.get("ok"):
        raise AssertionError("%s: the screenshot did not run: %s" % (where, json.dumps(answer)))
    path = record.get("path") or ""
    if not os.path.isfile(path):
        raise AssertionError("%s: the screenshot answered ok but wrote no file at %r" % (where, path))
    picture = png_pixels(path)
    box = record.get("box_after")
    if record.get("box_before") != box:
        raise AssertionError("%s: the grid rectangle moved between the two readings around the shot"
                             " (%r -> %r): the two pictures would not share a ruler"
                             % (where, record.get("box_before"), box))
    return {"name": name, "path": path, "box": box, "picture": picture,
            "crop": crop(picture, box, where), "answer": answer}


def key_total(model_rows):
    """行模型自己数出来的键总数：骨那一行的 key_frames 加起来（聚合行会重复数，这里只数骨）。"""
    total = 0
    for one in model_rows.get("rows") or []:
        if str(one.get("kind")) == "bone":
            total += len(one.get("key_frames") or [])
    return total


class TheTimeViewStopsRebuildingItsCells(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        run = the_run()
        proc = run["proc"]
        if proc.returncode != 0:
            raise AssertionError("the window run this module reads ended rc=%d: %s"
                                 % (proc.returncode, fold((proc.stdout or "") + (proc.stderr or ""))))
        print("[T263] the premise: %d bone(s) in %s, arms few=%d keys many=%d keys (per track %d / %d)"
              % (run["model"]["bones"], run["model"]["model_name"], run["arms"]["few"]["keys"],
                 run["arms"]["many"]["keys"], ARM_KEYS[0][1], ARM_KEYS[1][1]))

    def test_a_paused_beat_rebuilds_no_cell_at_all(self):
        beat = payload("BEAT", "paused")
        walked = int(beat.get("end") or 0) - int(beat.get("start") or 0)
        before, after = view("paused-before"), view("paused-after")
        print("[T263] paused: %d beat(s) walked in %s pump(s) (%s -> %s); cell_rebuilds %s -> %s,"
              " cells_built %s -> %s"
              % (walked, beat.get("pumps"), beat.get("start"), beat.get("end"),
                 before.get("cell_rebuilds"), after.get("cell_rebuilds"),
                 before.get("cells_built"), after.get("cells_built")))
        self.assertGreaterEqual(walked, PAUSED_BEATS,
                                "the resident beat did not walk the %d beat(s) this criterion brackets"
                                " (it walked %d in %s pump(s)): a criterion about what one paused beat does"
                                " is not answered by zero beats" % (PAUSED_BEATS, walked, beat.get("pumps")))
        rebuilds = delta(before, after, "cell_rebuilds", "the paused beat")
        built = delta(before, after, "cells_built", "the paused beat")
        self.assertEqual(rebuilds, 0,
                         "a paused beat that changes no frame rebuilt the cell list %d time(s)" % rebuilds)
        self.assertEqual(built, 0,
                         "a paused beat that changes no frame built %d cell(s)" % built)

    def test_one_filter_switch_rebuilds_the_cells_exactly_once(self):
        before, after = view("filter-before"), view("filter-after")
        print("[T263] the filter switch: rows %d -> %d, cell_rebuilds %s -> %s, cells_built %s -> %s"
              % (len(before.get("identities") or []), len(after.get("identities") or []),
                 before.get("cell_rebuilds"), after.get("cell_rebuilds"),
                 before.get("cells_built"), after.get("cells_built")))
        self.assertNotEqual(before.get("identities"), after.get("identities"),
                            "the row filter switch changed no visible row at all: this criterion would be"
                            " about a switch that does nothing (%s vs %s)"
                            % (before.get("filter"), after.get("filter")))
        rebuilds = delta(before, after, "cell_rebuilds", "one filter switch")
        built = delta(before, after, "cells_built", "one filter switch")
        self.assertEqual(rebuilds, 1,
                         "one row filter switch rebuilt the cell list %d time(s), and one switch that"
                         " really changes the visible rows is one rebuild" % rebuilds)
        self.assertGreater(built, 0,
                           "the row filter switch rebuilt the cell list once and built no cell: that is"
                           " not the rebuild this criterion is about")
        back = view("filter-back")
        back_rebuilds = delta(after, back, "cell_rebuilds", "the filter switch back")
        self.assertEqual(back_rebuilds, 1,
                         "switching the row filter back rebuilt the cell list %d time(s), not 1"
                         % back_rebuilds)

    def test_one_current_model_switch_rebuilds_the_cells_exactly_once(self):
        said("model-one")
        before, after = view("model0"), view("model1")
        print("[T263] the model switch: %d row(s) on %r -> %d row(s) on %r, cell_rebuilds %s -> %s,"
              " cells_built %s -> %s"
              % (len(before.get("identities") or []), (payload("STATE", "model0") or {}).get("model_index"),
                 len(after.get("identities") or []), (payload("STATE", "model1") or {}).get("model_index"),
                 before.get("cell_rebuilds"), after.get("cell_rebuilds"),
                 before.get("cells_built"), after.get("cells_built")))
        self.assertTrue(before.get("identities"),
                        "the time view shows no row at all before the model switch: there is nothing to"
                        " tell the two models apart")
        self.assertEqual([one for one in before.get("identities") if one.startswith("model:1")], [],
                         "the time view already showed rows of model 1 before the current model moved: %s"
                         % json.dumps(before.get("identities")))
        rebuilds = delta(before, after, "cell_rebuilds", "one current model switch")
        self.assertEqual(rebuilds, 1,
                         "moving the current model to model 1 rebuilt the cell list %d time(s), and one"
                         " switch is one rebuild" % rebuilds)
        self.assertEqual([one for one in after.get("identities") if not one.startswith("model:1")], [],
                         "after the current model moved to model 1 the time view still shows rows that are"
                         " not model 1's: %s" % json.dumps(after.get("identities")))

    def the_picture_round_trip(self, what, before, changed, restored):
        problems = []
        if before["box"] != changed["box"] or before["box"] != restored["box"]:
            problems.append("%s: the three pictures were cut with different rectangles (%r / %r / %r)"
                            % (what, before["box"], changed["box"], restored["box"]))
        if changed["crop"] == before["crop"]:
            problems.append("%s: the change moved not one pixel of the time view's grid (%r): the positive"
                            " control of this round trip is empty, so 'the same picture afterwards' would"
                            " follow from a crop of nothing" % (what, before["box"]))
        if restored["crop"] != before["crop"]:
            problems.append("%s: undoing the change did not bring the time view's pixels back: the grid"
                            " block %r is %d byte(s) before and %d byte(s) after, and they differ"
                            % (what, before["box"], len(before["crop"]), len(restored["crop"])))
        print("[T263] %s: %d byte(s) of grid pixels; the change moved %s, the way back is %s"
              % (what, len(before["crop"]), "yes" if changed["crop"] != before["crop"] else "nothing",
                 "byte for byte the same" if restored["crop"] == before["crop"] else "different"))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_key_added_and_undone_leaves_the_same_picture(self):
        self.the_picture_round_trip("a key added and undone", shot("add-before", "the picture before the add"),
                                    shot("add-changed", "the picture after the add"),
                                    shot("add-restored", "the picture after undoing the add"))

    def test_a_key_deleted_and_undone_leaves_the_same_picture(self):
        self.the_picture_round_trip("a key deleted and undone",
                                    shot("delete-before", "the picture before the delete"),
                                    shot("delete-changed", "the picture after the delete"),
                                    shot("delete-restored", "the picture after undoing the delete"))

    def test_a_filter_change_and_back_leaves_the_same_picture(self):
        self.the_picture_round_trip("the row filter changed and changed back",
                                    shot("filter-before-pixels", "the picture before the filter change"),
                                    shot("filter-changed", "the picture with the filter changed"),
                                    shot("filter-restored", "the picture with the filter back"))

    def test_doubling_the_keys_does_not_grow_one_beats_cell_builds(self):
        few_rows, many_rows = payload("ROWS", "few"), payload("ROWS", "many")
        few_total, many_total = key_total(few_rows), key_total(many_rows)
        few_before, few_after = view("few-before"), view("few-after")
        many_before, many_after = view("many-before"), view("many-after")
        few_rebuilds = delta(few_before, few_after, "cell_rebuilds", "the few-key arm")
        many_rebuilds = delta(many_before, many_after, "cell_rebuilds", "the many-key arm")
        few_built = delta(few_before, few_after, "cells_built", "the few-key arm")
        many_built = delta(many_before, many_after, "cells_built", "the many-key arm")
        print("[T263] one beat, two arms in one window: keys %d -> %d (x%.2f); cell_rebuilds/beat %d vs %d,"
              " cells_built/beat %d vs %d; the visible cells stand at %s vs %s"
              % (few_total, many_total, (many_total / float(few_total) if few_total else 0.0),
                 few_rebuilds, many_rebuilds, few_built, many_built,
                 few_after.get("cells_total"), many_after.get("cells_total")))
        self.assertGreater(few_total, 0, "the few-key arm's row model carries no bone key at all: the two"
                                         " arms cannot be told apart: %s" % json.dumps(few_rows)[:400])
        self.assertEqual(many_total, 2 * few_total,
                         "the two arms the sample builder wrote do not stand at double the keys: the row"
                         " model counts %d and %d key frame(s) over the bone rows"
                         % (few_total, many_total))
        self.assertGreater(int(many_after.get("cells_total") or 0),
                           int(few_after.get("cells_total") or 0),
                           "the time view holds %r cell(s) on the many-key arm and %r on the few-key arm:"
                           " the k-times arm never reached the widget, so 'one beat does not grow with the"
                           " keys' would be a comparison between two identical arms"
                           % (many_after.get("cells_total"), few_after.get("cells_total")))
        self.assertEqual([few_rebuilds, many_rebuilds], [0, 0],
                         "one beat rebuilt the cell list %d time(s) on the arm with %d key(s) and %d time(s)"
                         " on the arm with %d key(s): the work one beat does follows the motion's size"
                         % (few_rebuilds, few_total, many_rebuilds, many_total))
        self.assertEqual([few_built, many_built], [0, 0],
                         "one beat built %d cell(s) on the arm with %d key(s) and %d cell(s) on the arm with"
                         " %d key(s): the picture's size is paid every beat"
                         % (few_built, few_total, many_built, many_total))
        self.assertEqual(many_built - few_built, 0,
                         "the two arms' per-beat cell builds differ by %d (few %d, many %d)"
                         % (many_built - few_built, few_built, many_built))


if __name__ == "__main__":
    unittest.main()
