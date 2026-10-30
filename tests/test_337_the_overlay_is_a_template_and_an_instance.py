#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 骨骼叠加层只有 gpu 渲染器画，所以它的读数和画面只能从那个程序的离屏那一帧取；
#   本模块花一次 mmdm_gui 启动（模板加实例那一臂）。
"""票 05：骨骼叠加层是一块模板加每骨一份实例。

叠加层每一拍曾经整条现展开：每根骨几百个三角形、几个标记的每一段都写一遍，镜头一动就全废。这一票换成
一块静态模板（圆环 / 方块 / 菱形 / 叉 / 一段线角）加每骨一份记录：CPU 每拍只写骨数那么多份记录，模板
由 GPU 贴上去。

三条判据（读的都是产品自己报的那几格，来自 render_frame 的答案）：

一、什么都不动的一拍（同一份骨架、同一个镜头）：rebuilds 不涨，而 draws 那一格涨了（那两拍真的各画了
   一次）、两张图逐字节相同。
二、镜头动了一拍：rebuilds 涨（它手上那一份流是上一个镜头的）。
三、两格都读得出来，且 capacity_bytes 是那块动态顶点缓冲的实际字节数：它大于 0、在一动不动的一拍上不涨、
   骨数翻倍时跟着涨。

期望值从哪来：骨数由资产字节回答（tests/fixture_bytes.py）；"这一拍真的画了"由 draws 那一格自己说。
判不了什么：不判 GPU 侧实例绘制的耗时；不判顶点预算与截断语义；capacity 的精确字节数不进判据（那会把
这一版的两块缓冲的布局抄成判据），只判它是一块真的缓冲、不动不涨、骨多了才涨。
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

from test_13_gui_shell import gui_environment  # noqa: E402
import bone_overlay_models as models  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t337-overlay-template-and-instance")
CLI = os.path.join(ROOT, "build", "mmdm_gui.exe")
#: 一份四根骨、一份八根骨的链：同一份模板，骨数不同。两条链都一个刚体都没有，于是静置的那几拍里没有东西
#: 会动（物理驱动的骨每拍都在动，那时"两张图逐字节相同"判的会是物理，不是这一层）。
NARROW_SKELETON = ({"name": "root", "flags": models.PLAIN, "pos": (0.0, 0.0, 0.0), "parent": -1},
                   {"name": "one", "flags": models.STILL, "pos": (-9.0, 6.0, 0.0), "parent": 0},
                   {"name": "two", "flags": models.PLAIN, "pos": (-3.0, 10.0, 0.0), "parent": 1},
                   {"name": "three", "flags": models.STILL, "pos": (3.0, 12.0, 0.0), "parent": 2})
WIDE_SKELETON = tuple({"name": "link%d" % at, "flags": models.PLAIN if at % 2 == 0 else models.STILL,
                       "pos": (-14.0 + 4.0 * at, 2.0 + 1.5 * at, 0.0), "parent": at - 1}
                      for at in range(8))
INJECTIONS = ("MMDM_OVERLAY_SKIP_CROSSES", "MMDM_VIEWPORT_POSE_IDENTITY", "MMDM_RHI_BACKEND")
MARK = "T337 "
TAG = re.compile(r"^" + MARK + r"(?P<tag>[A-Z-]+) (?P<name>\S+) (?P<json>\{.*\})$")

SCRIPT = r"""
import json
import mmdm


def say(tag, name, payload):
    print(@MARK@ + tag + " " + name + " " + json.dumps(payload, sort_keys=True))


def call(the_operator, **params):
    return mmdm.invoke_operator(the_operator, **params)


def opened(path):
    call('new_project')
    answer = call('add_model', path=path)
    return {"ok": bool(answer.get('ok')), "message": " ".join(answer.get('log') or [])[:200]}


def frame(name, path):
    answer = call('render_frame', output=path, device='gpu')
    lines = [one for one in (answer.get('log') or []) if one.startswith('[OK] render_frame')]
    payload = {'ok': bool(answer.get('ok'))}
    if lines:
        payload['line'] = lines[-1]
    else:
        payload['line'] = ""
        payload['log'] = " / ".join(answer.get('log') or [])[:400]
    say('FRAME', name, payload)


say('SAID', 'narrow', opened(@NARROW@))
call('render_display', bones='on', grid='off', axes='off', gizmo='off')
call('set_frame', frame=0)
frame('first', @FIRST@)
frame('again', @AGAIN@)
call('move_camera', gesture='orbit', dx=30, dy=0)
frame('moved', @MOVED@)
say('SAID', 'wide', opened(@WIDE@))
call('render_display', bones='on', grid='off', axes='off', gizmo='off')
call('set_frame', frame=0)
frame('wide', @WIDE_SHOT@)
"""


def fold(text, limit=1800):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def narrow_model():
    os.makedirs(TMP, exist_ok=True)
    return models.write(os.path.join(TMP, "narrow.pmx"), list(NARROW_SKELETON))


def wide_model():
    os.makedirs(TMP, exist_ok=True)
    return models.write(os.path.join(TMP, "wide.pmx"), list(WIDE_SKELETON))


def picture(name):
    directory = os.path.join(TMP, "plain")
    os.makedirs(directory, exist_ok=True)
    return os.path.join(directory, name + ".png")


def write_script():
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "the-overlay-is-a-template.py")
    body = (SCRIPT.replace("@MARK@", repr(MARK))
            .replace("@NARROW@", repr(narrow_model())).replace("@WIDE@", repr(wide_model()))
            .replace("@FIRST@", repr(picture("first")))
            .replace("@AGAIN@", repr(picture("again")))
            .replace("@MOVED@", repr(picture("moved")))
            .replace("@WIDE_SHOT@", repr(picture("wide"))))
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)
    return path


def run(script):
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "windows"
    env["MMDM_DATA_DIR"] = os.path.join(TMP, "data-plain")
    for name in INJECTIONS:
        env.pop(name, None)
    proc = subprocess.run([environment.exe, "python", "--script", script], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env, cwd=ROOT)
    if proc.returncode != 0:
        raise AssertionError("the window program ended rc=%d, so the beats this module judges never ran: %s"
                             % (proc.returncode, fold((proc.stdout or "") + (proc.stderr or ""))))
    readings = {}
    for line in (proc.stdout or "").splitlines():
        found = TAG.match(line.strip())
        if found is not None:
            readings[(found.group("tag"), found.group("name"))] = json.loads(found.group("json"))
    return {"proc": proc, "readings": readings}


_RUNS = []


def the_run():
    if not _RUNS:
        _RUNS.append(run(write_script()))
    return _RUNS[0]


def said(name):
    text = fold((the_run()["proc"].stdout or "") + (the_run()["proc"].stderr or ""))
    found = the_run()["readings"].get(("SAID", name))
    if found is None:
        raise AssertionError("the run printed no %r reading for %r: %s" % ("SAID", name, text))
    return found


def cells_of(beat):
    found = the_run()["readings"].get(("FRAME", beat))
    if found is None:
        raise AssertionError("the run printed no %r reading for the %r beat: %s"
                             % ("FRAME", beat, fold((the_run()["proc"].stdout or "")
                                                    + (the_run()["proc"].stderr or ""))))
    return found


CELL = re.compile(r"\bbone_overlay_(?P<name>beats|rebuilds|capacity_bytes)=(?P<value>\d+)\b")
PICTURE = re.compile(r"\bsha256=(?P<sha>[0-9a-f]{64})\b")


def number(reading, key, where):
    line = reading.get("line") or ""
    found = None
    for one in CELL.finditer(line):
        if "bone_overlay_" + one.group("name") == key:
            found = int(one.group("value"))
    if found is None:
        raise AssertionError("%s: the render_frame answer line carries no whole number in %r (it reads %r): the"
                             " layer's own cells are what this criterion is about"
                             % (where, key, line[-300:] if line else reading.get("log")))
    return found


def premise_problems():
    problems = []
    for name in ("narrow", "wide"):
        if not said(name).get("ok"):
            problems.append("the %r opening of this run was refused (%s): the skeleton under the layer never arrived"
                            % (name, fold(said(name).get("message"), 300)))
    return problems


def shape(name):
    reading = cells_of(name)
    if not reading.get("ok"):
        raise AssertionError("the %r beat drew no picture (%s): %s"
                             % (name, reading.get("refused"), fold((the_run()["proc"].stdout or "")
                                                                   + (the_run()["proc"].stderr or ""))))
    cells = dict((key, number(reading, key, "the %r beat" % name))
                 for key in ("bone_overlay_beats", "bone_overlay_rebuilds", "bone_overlay_capacity_bytes"))
    picture = PICTURE.search(reading.get("line") or "")
    if picture is None:
        raise AssertionError("the %r beat's answer line carries no picture digest, so 'the same triangles on one"
                             " unchanged beat' has nothing to compare: %r" % (name, (reading.get("line") or "")[-300:]))
    cells["sha256"] = picture.group("sha")
    return cells


def still_problems():
    """一：什么都不动的那一拍不重建，两张图逐字节相同。"""
    problems = []
    first = shape("first")
    again = shape("again")
    if again["bone_overlay_beats"] <= first["bone_overlay_beats"]:
        problems.append("the beats cell did not grow from the first picture to the second one (%d -> %d): the second"
                        " picture is not a second draw, so 'it rebuilt nothing' would be judged on a beat that never"
                        " happened" % (first["bone_overlay_beats"], again["bone_overlay_beats"]))
    if again["bone_overlay_rebuilds"] != first["bone_overlay_rebuilds"]:
        problems.append("nothing changed between the two pictures, and the layer rebuilt its stream %d time(s) more"
                        " (bone_overlay_rebuilds %d -> %d): a beat whose inputs are the ones the layer already holds"
                        " rebuilds nothing"
                        % (again["bone_overlay_rebuilds"] - first["bone_overlay_rebuilds"],
                           first["bone_overlay_rebuilds"], again["bone_overlay_rebuilds"]))
    if first["sha256"] != again["sha256"]:
        problems.append("the two pictures of one unchanged beat are not the same bytes (%s and %s): the same inputs"
                        " have to draw the same picture" % (first["sha256"], again["sha256"]))
    return problems


def moved_problems():
    """二：镜头动了一拍，重建涨（它手上那一份流是上一个镜头的）。"""
    problems = []
    again = shape("again")
    moved = shape("moved")
    if moved["bone_overlay_rebuilds"] <= again["bone_overlay_rebuilds"]:
        problems.append("the camera moved and the layer rebuilt nothing (rebuilds %d -> %d): the stream it holds is"
                        " the previous camera's" % (again["bone_overlay_rebuilds"], moved["bone_overlay_rebuilds"]))
    return problems


def capacity_problems():
    """三：容量那一格是一块真的动态缓冲，不动不涨、骨多了才涨。"""
    problems = []
    first = shape("first")
    again = shape("again")
    moved = shape("moved")
    wide = shape("wide")
    if first["bone_overlay_capacity_bytes"] <= 0:
        problems.append("the first beat reports bone_overlay_capacity_bytes=0: the layer drew from no dynamic vertex"
                        " buffer at all, so that cell is not a capacity")
    if again["bone_overlay_capacity_bytes"] != first["bone_overlay_capacity_bytes"]:
        problems.append("nothing changed between the two pictures and the capacity moved %d -> %d bytes: a beat that"
                        " rebuilt nothing cannot grow the buffer"
                        % (first["bone_overlay_capacity_bytes"], again["bone_overlay_capacity_bytes"]))
    if moved["bone_overlay_capacity_bytes"] < first["bone_overlay_capacity_bytes"]:
        problems.append("the capacity shrank %d -> %d bytes across one camera move: the buffer it names is the same"
                        " buffer" % (first["bone_overlay_capacity_bytes"], moved["bone_overlay_capacity_bytes"]))
    if wide["bone_overlay_capacity_bytes"] <= first["bone_overlay_capacity_bytes"]:
        problems.append("the second skeleton has %d bones and the first one %d, and the capacity did not grow"
                        " (%d -> %d bytes): that cell has to follow what the layer really holds"
                        % (len(WIDE_SKELETON), len(NARROW_SKELETON),
                           first["bone_overlay_capacity_bytes"], wide["bone_overlay_capacity_bytes"]))
    return problems


class TheOverlayIsATemplateAndAnInstanceTest(unittest.TestCase):
    """一、二、三：不动不重建、镜头动了才重建、容量跟着骨数。"""

    @classmethod
    def setUpClass(cls):
        problems = premise_problems()
        if problems:
            raise AssertionError("\n".join(problems))
        cls.measured = the_run()

    def test_an_unchanged_beat_rebuilds_nothing(self):
        problems = still_problems()
        self.assertEqual(problems, [], "\n".join(problems))
        first = shape("first")
        print("[T337] A: beats %d -> %d, rebuilds %d -> %d, one picture %s"
              % (first["bone_overlay_beats"], shape("again")["bone_overlay_beats"],
                 first["bone_overlay_rebuilds"], shape("again")["bone_overlay_rebuilds"],
                 first["sha256"][:16]))

    def test_a_camera_move_rebuilds_the_stream(self):
        problems = moved_problems()
        self.assertEqual(problems, [], "\n".join(problems))
        moved = shape("moved")
        print("[T337] B: the moved beat rebuilt %d -> %d time(s) for %d bone(s)"
              % (shape("again")["bone_overlay_rebuilds"], moved["bone_overlay_rebuilds"], len(NARROW_SKELETON)))

    def test_the_capacity_cell_is_the_buffer_the_layer_holds(self):
        problems = capacity_problems()
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T337] C: capacity %d -> %d bytes (%d bones -> %d bones)"
              % (shape("first")["bone_overlay_capacity_bytes"], shape("wide")["bone_overlay_capacity_bytes"],
                 len(NARROW_SKELETON), len(WIDE_SKELETON)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
