#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 骨骼叠加层只有 gpu 渲染器画，所以它的读数和画面只能从那个程序的离屏那一帧取；
#   本模块花两次 mmdm_gui 启动（模板加实例那一臂，与注入"每 draw 现展开"的那一臂）。
"""票 05：骨骼叠加层是一块模板加每骨一份实例。

叠加层每一拍曾经整条现展开：每根骨几百个三角形、几个标记的每一段都写一遍，镜头一动就全废。这一票换成
一块静态模板（圆环 / 方块 / 菱形 / 叉 / 一段线角）加每骨一份记录：CPU 每拍只写骨数那么多份记录，模板
由 GPU 贴上去。

四条判据（读的都是产品自己报的那几格，来自 render_frame 的答案）：

一、什么都不动的一拍（同一份骨架、同一个镜头）：rebuilds 不涨、expanded_vertices 不涨，而 draws 那一格
   涨了（那两拍真的各画了一次）、两张图逐字节相同。
二、镜头动了一拍：rebuilds 涨，而这一拍展开的顶点数不超过 c 乘骨数。c 写在下面：每一根骨最多三份记录
   （一枚标记 + 骨线的两条边），与标记那一圈有几段无关。
三、三格都读得出来，且 capacity_bytes 是那块动态顶点缓冲的实际字节数：它大于 0、在一动不动的一拍上不涨、
   骨数翻倍时跟着涨。
四、反证：产品级注入 $MMDM_OVERLAY_EXPAND_EVERY_DRAW=1 把"模板加实例"退回成每 draw 现展开，第一条必红
   （rebuilds 与 expanded_vertices 每一拍都涨），而两臂的画面逐字节相同 —— 注入换的是谁来展开，不是三角形。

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
#: 会动（物理驱动的骨每拍都在动，那时"两臂的图逐字节相同"判的会是物理，不是这一层）。
NARROW_SKELETON = ({"name": "root", "flags": models.PLAIN, "pos": (0.0, 0.0, 0.0), "parent": -1},
                   {"name": "one", "flags": models.STILL, "pos": (-9.0, 6.0, 0.0), "parent": 0},
                   {"name": "two", "flags": models.PLAIN, "pos": (-3.0, 10.0, 0.0), "parent": 1},
                   {"name": "three", "flags": models.STILL, "pos": (3.0, 12.0, 0.0), "parent": 2})
WIDE_SKELETON = tuple({"name": "link%d" % at, "flags": models.PLAIN if at % 2 == 0 else models.STILL,
                       "pos": (-14.0 + 4.0 * at, 2.0 + 1.5 * at, 0.0), "parent": at - 1}
                      for at in range(8))
#: 一根骨最多带走几份记录：一枚标记的记录 + 骨线两条边各一份。
RECORDS_PER_BONE = 3
INJECTION = "MMDM_OVERLAY_EXPAND_EVERY_DRAW"
INJECTIONS = ("MMDM_OVERLAY_SKIP_CROSSES", "MMDM_VIEWPORT_POSE_IDENTITY", "MMDM_RHI_BACKEND",
              "MMDM_OFFSCREEN_NEW_DEVICE_PER_FRAME", "MMDM_OVERLAY_EXPAND_EVERY_DRAW")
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
frame('moved-again', @MOVED_AGAIN@)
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


def picture(name, injected):
    directory = os.path.join(TMP, "injected" if injected else "plain")
    os.makedirs(directory, exist_ok=True)
    return os.path.join(directory, name + ".png")


def write_script():
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "the-overlay-is-a-template.py")
    body = (SCRIPT.replace("@MARK@", repr(MARK))
            .replace("@NARROW@", repr(narrow_model())).replace("@WIDE@", repr(wide_model()))
            .replace("@FIRST@", repr(picture("first", False)))
            .replace("@AGAIN@", repr(picture("again", False)))
            .replace("@MOVED@", repr(picture("moved", False)))
            .replace("@MOVED_AGAIN@", repr(picture("moved-again", False)))
            .replace("@WIDE_SHOT@", repr(picture("wide", False))))
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)
    return path


def write_injected_script():
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "the-overlay-expanded-every-draw.py")
    body = (SCRIPT.replace("@MARK@", repr(MARK))
            .replace("@NARROW@", repr(narrow_model())).replace("@WIDE@", repr(wide_model()))
            .replace("@FIRST@", repr(picture("first", True)))
            .replace("@AGAIN@", repr(picture("again", True)))
            .replace("@MOVED@", repr(picture("moved", True)))
            .replace("@MOVED_AGAIN@", repr(picture("moved-again", True)))
            .replace("@WIDE_SHOT@", repr(picture("wide", True))))
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)
    return path


def run(script, injected):
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "windows"
    env["MMDM_DATA_DIR"] = os.path.join(TMP, "data-injected" if injected else "data-plain")
    for name in INJECTIONS:
        env.pop(name, None)
    if injected:
        env[INJECTION] = "1"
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


_RUNS = {}


def the_run(injected=False):
    key = "injected" if injected else "plain"
    if key not in _RUNS:
        script = write_injected_script() if injected else write_script()
        _RUNS[key] = run(script, injected)
    return _RUNS[key]


def said(name, injected=False):
    text = fold((the_run(injected)["proc"].stdout or "") + (the_run(injected)["proc"].stderr or ""))
    found = the_run(injected)["readings"].get(("SAID", name))
    if found is None:
        raise AssertionError("the run printed no %r reading for %r: %s" % ("SAID", name, text))
    return found


def cells_of(beat, injected=False):
    found = the_run(injected)["readings"].get(("FRAME", beat))
    if found is None:
        raise AssertionError("the run printed no %r reading for the %r beat: %s"
                             % ("FRAME", beat, fold((the_run(injected)["proc"].stdout or "")
                                                    + (the_run(injected)["proc"].stderr or ""))))
    return found


CELL = re.compile(r"\bbone_overlay_(?P<name>beats|rebuilds|expanded_vertices|capacity_bytes)=(?P<value>\d+)\b")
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


def premise_problems(injected=False):
    problems = []
    for name in ("narrow", "wide"):
        if not said(name, injected).get("ok"):
            problems.append("the %r opening of this run was refused (%s): the skeleton under the layer never arrived"
                            % (name, fold(said(name, injected).get("message"), 300)))
    return problems


def shape(name, injected=False):
    reading = cells_of(name, injected)
    if not reading.get("ok"):
        raise AssertionError("the %r beat drew no picture (%s): %s"
                             % (name, reading.get("refused"), fold((the_run(injected)["proc"].stdout or "")
                                                                   + (the_run(injected)["proc"].stderr or ""))))
    cells = dict((key, number(reading, key, "the %r beat" % name))
                 for key in ("bone_overlay_beats", "bone_overlay_rebuilds", "bone_overlay_expanded_vertices",
                             "bone_overlay_capacity_bytes"))
    picture = PICTURE.search(reading.get("line") or "")
    if picture is None:
        raise AssertionError("the %r beat's answer line carries no picture digest, so 'the same triangles on both"
                             " sides' has nothing to compare: %r" % (name, (reading.get("line") or "")[-300:]))
    cells["sha256"] = picture.group("sha")
    return cells


def still_problems(injected=False):
    """一：什么都不动的那一拍不重建，两张图逐字节相同。"""
    problems = []
    first = shape("first", injected)
    again = shape("again", injected)
    if again["bone_overlay_beats"] <= first["bone_overlay_beats"]:
        problems.append("the beats cell did not grow from the first picture to the second one (%d -> %d): the second"
                        " picture is not a second draw, so 'it rebuilt nothing' would be judged on a beat that never"
                        " happened" % (first["bone_overlay_beats"], again["bone_overlay_beats"]))
    if again["bone_overlay_rebuilds"] != first["bone_overlay_rebuilds"]:
        problems.append("nothing changed between the two pictures, and the layer rebuilt its stream %d time(s) more"
                        " (bone_overlay_rebuilds %d -> %d, bone_overlay_expanded_vertices %d -> %d): a beat whose inputs"
                        " are the ones the layer already holds rebuilds nothing"
                        % (again["bone_overlay_rebuilds"] - first["bone_overlay_rebuilds"],
                           first["bone_overlay_rebuilds"], again["bone_overlay_rebuilds"],
                           first["bone_overlay_expanded_vertices"], again["bone_overlay_expanded_vertices"]))
    if again["bone_overlay_expanded_vertices"] != first["bone_overlay_expanded_vertices"]:
        problems.append("nothing changed between the two pictures, and bone_overlay_expanded_vertices grew from %d to"
                        " %d: that count has to stay the one the layer already holds"
                        % (first["bone_overlay_expanded_vertices"], again["bone_overlay_expanded_vertices"]))
    if first["sha256"] != again["sha256"]:
        problems.append("the two pictures of one unchanged beat are not the same bytes (%s and %s): the same inputs"
                        " have to draw the same picture" % (first["sha256"], again["sha256"]))
    return problems


def moved_problems(injected=False):
    """二：镜头动了一拍，重建涨，而展开的顶点数与骨数成正比。"""
    problems = []
    again = shape("again", injected)
    moved = shape("moved", injected)
    bones = len(NARROW_SKELETON)
    if moved["bone_overlay_rebuilds"] <= again["bone_overlay_rebuilds"]:
        problems.append("the camera moved and the layer rebuilt nothing (rebuilds %d -> %d): the stream it holds is"
                        " the previous camera's" % (again["bone_overlay_rebuilds"], moved["bone_overlay_rebuilds"]))
    limit = RECORDS_PER_BONE * bones
    if moved["bone_overlay_expanded_vertices"] > limit:
        problems.append("the camera moved and that beat expanded %d vertex/vertices for %d bone(s), expected at most"
                        " %d (%d per bone: a marker's one record and the two edges of a bone line - a budget that does"
                        " not depend on how many segments the marker's ring has)"
                        % (moved["bone_overlay_expanded_vertices"], bones, limit, RECORDS_PER_BONE))
    if moved["bone_overlay_expanded_vertices"] <= 0:
        problems.append("the camera moved and that beat expanded 0 vertices for %d bone(s): the reading cannot tell"
                        " 'nothing to draw' from 'the expansion did not happen'" % bones)
    return problems


def capacity_problems(injected=False):
    """三：容量那一格是一块真的动态缓冲，不动不涨、骨多了才涨。"""
    problems = []
    first = shape("first", injected)
    again = shape("again", injected)
    moved = shape("moved", injected)
    wide = shape("wide", injected)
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
    if wide["bone_overlay_expanded_vertices"] > RECORDS_PER_BONE * len(WIDE_SKELETON):
        problems.append("the second skeleton's beat expanded %d vertex/vertices for %d bone(s), expected at most %d"
                        % (wide["bone_overlay_expanded_vertices"], len(WIDE_SKELETON),
                           RECORDS_PER_BONE * len(WIDE_SKELETON)))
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
        print("[T337] A: beats %d -> %d, rebuilds %d -> %d, expanded %d -> %d, one picture %s"
              % (first["bone_overlay_beats"], shape("again")["bone_overlay_beats"],
                 first["bone_overlay_rebuilds"], shape("again")["bone_overlay_rebuilds"],
                 first["bone_overlay_expanded_vertices"], shape("again")["bone_overlay_expanded_vertices"],
                 first["sha256"][:16]))

    def test_a_camera_move_expands_at_most_three_records_per_bone(self):
        problems = moved_problems()
        self.assertEqual(problems, [], "\n".join(problems))
        moved = shape("moved")
        print("[T337] B: the moved beat rebuilt %d -> %d time(s) and expanded %d vertex/vertices for %d bone(s)"
              " (budget %d)"
              % (shape("again")["bone_overlay_rebuilds"], moved["bone_overlay_rebuilds"],
                 moved["bone_overlay_expanded_vertices"], len(NARROW_SKELETON),
                 RECORDS_PER_BONE * len(NARROW_SKELETON)))

    def test_the_capacity_cell_is_the_buffer_the_layer_holds(self):
        problems = capacity_problems()
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T337] C: capacity %d -> %d bytes (%d bones -> %d bones), expanded %d -> %d"
              % (shape("first")["bone_overlay_capacity_bytes"], shape("wide")["bone_overlay_capacity_bytes"],
                 len(NARROW_SKELETON), len(WIDE_SKELETON),
                 shape("first")["bone_overlay_expanded_vertices"], shape("wide")["bone_overlay_expanded_vertices"]))


class TheSameTrianglesOnBothSidesTest(unittest.TestCase):
    """四的前半：注入换的是谁来展开，不是三角形 —— 两臂每一张图逐字节相同。"""

    def test_every_picture_is_the_same_on_the_injected_arm(self):
        problems = premise_problems(True)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(still_problems(), [], "the control arm is not green: the counter-proof would spin on nothing")
        red = []
        for beat in ("first", "again", "moved", "moved-again", "wide"):
            left = shape(beat)["sha256"]
            right = shape(beat, True)["sha256"]
            if left != right:
                red.append("the %r picture of the two arms is not the same bytes (%s and %s): the injection is only"
                           " allowed to change who expands the template, not one triangle" % (beat, left, right))
        self.assertEqual(red, [], "\n".join(red))
        print("[T337] D: 5 picture(s) identical across the two arms (%s)" % shape("first")["sha256"][:16])

    def test_the_expansion_injection_is_red(self):
        injected = the_run(True)
        warnings = [line for line in (injected["proc"].stderr or "").splitlines() if "TEST INJECTION" in line]
        self.assertTrue(warnings,
                        "the injected run never printed its own warning line (the whole stderr is %d byte(s)): %s"
                        % (len(injected["proc"].stderr or ""), fold(injected["proc"].stderr, 600)))
        self.assertIn("MMDM_OVERLAY_EXPAND_EVERY_DRAW", warnings[0])
        red = still_problems(injected)
        self.assertTrue(red, "one expanded stream per draw and the still beat is still judged as 'rebuilt nothing'")
        joined = " ".join(red)
        self.assertIn("bone_overlay_rebuilds", joined,
                      "the red does not name the cell it judged (rebuilds): %s" % joined[:400])
        first = shape("first", True)
        again = shape("again", True)
        self.assertGreater(again["bone_overlay_expanded_vertices"], RECORDS_PER_BONE * len(NARROW_SKELETON),
                           "the injected arm expanded %d vertex/vertices for %d bone(s): 'one expansion per draw' has"
                           " to cost more than the per-bone budget this criterion names"
                           % (again["bone_overlay_expanded_vertices"], len(NARROW_SKELETON)))
        self.assertGreater(again["bone_overlay_rebuilds"], first["bone_overlay_rebuilds"])
        print("[T337] E: %s" % red[0][:400])


if __name__ == "__main__":
    unittest.main(verbosity=2)
