#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起一个窗口进程（那个程序的 python 入口，离屏平台），所以它在 tests/window_ledger.py 的
#   WINDOW_COLD_START_BUDGETS 里有一笔预算。它判的读数是探针的 [PIXEL-OF] / [NAV] 两行，只有那个程序印得出来。
"""两台相机的一条拖、一条推拉：不分家、不夹取。

判的是产品的读数，不是代码：同一个会话、同一处取景，先自由视角再附着视角各做同样的一串手势，读
[PIXEL-OF] 报的两根骨的世界坐标与像素，读 [NAV] 报的装配相机与距离。

* 世界 +Y 在屏幕上的方向不歪：骨 0 与骨 1 的世界坐标是 (0,0,0) 与 (0,1,0)（判据先从产品报的 world 那两格
  核对这件事），所以这两根骨的屏幕位移就是 +Y 的屏幕方向。竖拖之后它仍然立着（横分量 ~0），自由视角与
  附着视角都是。
* 同一条拖、同一处取景，两台相机的像素逐格相同：横拖 100 px、再竖拖 100 px，三个阶段上那两根骨各自的
  像素与自由视角那一份比，差在 0.05 px 以内。这就是"两个拖不分家"本身。
* 拖过顶上翻过去，不是卡住：再竖拖 200 px（越过四分之一圈），+Y 那对骨在屏幕上掉了个头（从朝上变成朝下），
  装配相机跟着换了一架；再拖 200 px 又换一架。两台相机各判一遍。
* 推拉一格走固定的 MMD 单位、距离带符号：从 -45 一路走过注视点（4 格正好落在注视点上时，那一步落到另一
  侧、眼点不停在注视点上），画面跟着翻过去（注视点到了眼睛背后），矩阵每一步都变；两台相机从同一个起点
  走同样格数给出同一个距离。

判不了：
* 世界 +Y 那一对骨在越过注视点之后是否掉头：推拉只写距离、不改朝向，而这一对骨所在的直线正穿过注视点，
  所以越过之后它们在眼睛背后（[PIXEL-OF] 不再给像素）。这条判据用"注视点到了眼睛背后"（[CAMERA] 的
  has_error）判画面翻过去，用距离的符号与矩阵判它一直在走。
* 夹取那一格消失了这件事：答案里已经没有那一格（编译期就没人能读它），判据不读 src/ 下的文本，所以这里
  不立判据；翻过去那一条判的是画面继续在变。
* 真窗口里那几下鼠标事件：本模块走脚本那条 move_view；指针那条路由 test_394 判。
"""
import math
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
import tmp_root  # noqa: E402

MODEL = "assets/fixtures/pendulum-free.pmx"
#: 世界 +Y 上那一对骨：产品在 [PIXEL-OF] 的 world 那一格自己报它们的坐标。
BONE_BASE = 0
BONE_UP = 1
TMP = tmp_root.tmp_dir("t397-the-two-drags")

#: 两次拖的像素数：横 100、竖 100（0.01 弧度/像素 => 1 弧度）。
DRAG = 100.0
#: 越过顶上的那一次：200 px => 2 弧度，越过四分之一圈。
OVER_THE_TOP = 200.0
#: 推拉那四档的格数：从 -45 起，5 格（25 个单位）走到 -20，再 4 格（20 个单位）正好落在注视点上（护栏那一步），
#: 之后两档各 2 格（10 个单位）越过枢轴继续走。
DOLLY_NOTCHES = (5, 4, 2, 2)
#: 轮子一格的固定长度（MMD 单位）：判据的点名值来自设计，不来自被测实现。
DOLLY_STEP = 5.0
#: 距离的护栏必须落在这个数以下：护栏是数学用的，不是观感边界。
GUARD_CEILING = 0.01

#: 两根骨的像素允许的差（float32 走两条不同的欧拉表示，误差量级是 1e-4 px）。
PIXEL_TOLERANCE = 0.05
#: 屏幕方向"立着"的横分量上界（像素）。
TILT_TOLERANCE = 0.05
#: 那一对骨在屏幕上至少要有这么长，否则"它立着"是空判。
PAIR_LEAST = 1.0

STEP_LINE = re.compile(
    r"^\[STEP\] window op (?P<index>\d+) (?P<op>.*?) ok=(?P<ok>[01]) status=(?P<status>\S+) "
    r"action=(?P<action>\S+) command=(?P<command>\S+) .*? message=(?P<message>.*)$")
#: [NAV] 那一行的格子按名字取（name=value 一个一个读），不钉这一行有几格、排成什么顺序。
NAV_LINE = re.compile(r"^\[NAV\] window op (?P<index>\d+) ")
NAV_CELL = re.compile(r"(?:^|\s)(?P<key>[a-z_]+)=(?P<value>\S+)")
PIXEL_LINE = re.compile(
    r"^\[PIXEL-OF\] window op (?P<index>\d+) ok=(?P<ok>[01]) bone=(?P<bone>-?\d+) name='(?P<name>[^']*)' "
    r"frame=(?P<frame>-?\d+) size=(?P<width>[0-9]+)x(?P<height>[0-9]+) world=\((?P<world>[^)]*)\) "
    r"pixel=\((?P<px>[^,]+),(?P<py>[^)]*)\) look_at=\((?P<look_at>[^)]*)\) "
    r"look_at_pixel=\((?P<lx>[^,]+),(?P<ly>[^)]*)\) camera=(?P<camera>[^ ]+) view=\[(?P<view>[^\]]*)\] "
    r"projection=\[(?P<projection>[^\]]*)\] error=(?P<error>.*)$")
CAMERA_LINE = re.compile(
    r"^\[CAMERA\] window op (?P<index>\d+) .*? source=(?P<source>\S+) .*? distance=(?P<distance>\S+) "
    r".*? has_error=(?P<has_error>[01])$")


def script_lines():
    """一次窗口跑完整串：自由视角那一串、附着之后同一串、两边各越过顶上两次、最后推拉。"""
    orbit = "'move_view', gesture='orbit'"
    lines = ["mmdm.invoke_operator('add_model', path=%r)" % MODEL]
    lines.append("mmdm.invoke_operator(%s, dx=0.0, dy=0.0)" % orbit)
    pair = ["mmdm.invoke_operator('pixel_of', bone=%d)" % BONE_BASE,
            "mmdm.invoke_operator('pixel_of', bone=%d)" % BONE_UP]

    def drag(dx, dy):
        return "mmdm.invoke_operator(%s, dx=%r, dy=%r)" % (orbit, float(dx), float(dy))

    for _arm in ("free", "attached"):
        if _arm == "attached":
            lines.append("mmdm.invoke_operator('attach_view', attached=True)")
        lines += pair
        lines.append(drag(DRAG, 0.0))
        lines += pair
        lines.append(drag(0.0, DRAG))
        lines += pair
        lines.append(drag(0.0, OVER_THE_TOP))
        lines += pair
        lines.append(drag(0.0, OVER_THE_TOP))
        lines += pair
        for steps in DOLLY_NOTCHES:
            lines.append("mmdm.invoke_operator('move_view', gesture='zoom', steps=%d)" % steps)
    lines.append("mmdm.invoke_operator('attach_view', attached=False)")
    return lines


#: 每一步的名字，位置就是探针报的 op 序号（脚本里每条最外层调用各一步）。
STEPS = ("model", "seed")
for _where in ("free", "attached"):
    STEPS += (_where + "-base", _where + "-base-bone")
    STEPS += (_where + "-h", _where + "-h-bone", _where + "-h-up")
    STEPS += (_where + "-v", _where + "-v-bone", _where + "-v-up")
    STEPS += (_where + "-flip", _where + "-flip-bone", _where + "-flip-up")
    STEPS += (_where + "-flip-again", _where + "-flip-again-bone", _where + "-flip-again-up")
    for _at in range(len(DOLLY_NOTCHES)):
        STEPS += ("%s-dolly-%d" % (_where, _at + 1),)
    STEPS += ("attach" if _where == "free" else "detach",)


def run_probe():
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "two-drags.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("import mmdm\n" + "".join(line + "\n" for line in script_lines()))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name in ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_UI_LANG", "MMDM_UI_LANG_CLICKS"):
        env.pop(name, None)
    return subprocess.run([environment.exe, "python", "--profile", "none", "--script", path],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=env, cwd=ROOT)


def fold(text, limit=1200):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def numbers(text):
    return tuple(float(piece.strip()) for piece in (text or "").split(","))


def readings(proc):
    """探针印出来的四族格：每一步的 [STEP]、[NAV]、[CAMERA]，以及 [PIXEL-OF]。"""
    out = {"step": {}, "nav": {}, "camera": {}, "pixel": {}}
    for line in (proc.stdout or "").splitlines():
        text = line.strip()
        match = STEP_LINE.match(text)
        if match is not None:
            out["step"][int(match.group("index"))] = match.groupdict()
            continue
        match = NAV_LINE.match(text)
        if match is not None:
            cells = dict((cell.group("key"), cell.group("value")) for cell in NAV_CELL.finditer(text))
            cells["index"] = match.group("index")
            out["nav"][int(match.group("index"))] = cells
            continue
        match = CAMERA_LINE.match(text)
        if match is not None:
            out["camera"][int(match.group("index"))] = match.groupdict()
            continue
        match = PIXEL_LINE.match(text)
        if match is not None:
            fields = match.groupdict()
            fields["px_value"] = float(fields["px"])
            fields["py_value"] = float(fields["py"])
            fields["world_tuple"] = numbers(fields["world"])
            out["pixel"][int(fields["index"])] = fields
    return out


def pair_of(read, index):
    """op #index 与 op #index+1 各自报一根骨：返回 (骨 0, 骨 1) 两格像素读数。"""
    return read["pixel"].get(index), read["pixel"].get(index + 1)


# ---------------------------------------------------------------- 判定函数（正控与反证共用）

def pair_problems(base, up, where):
    """这一对骨真的落在世界 +Y 上（从产品自己报的 world 那两格读），否则下面每一条都是空判。"""
    if base is None or up is None:
        return ["%s: the probe printed no [PIXEL-OF] lines for the two bones" % where]
    if base.get("ok") != "1" or up.get("ok") != "1":
        return ["%s: one of the two bones has no pixel (ok=%s/%s): %s"
                % (where, base.get("ok"), up.get("ok"), fold(base.get("error")))]
    delta = tuple(up["world_tuple"][axis] - base["world_tuple"][axis] for axis in range(3))
    if abs(delta[0]) > 1e-5 or abs(delta[2]) > 1e-5 or delta[1] <= 1e-5:
        return ["%s: the two bones the +Y direction is read from are not on the world +Y line: their world"
                " positions differ by %r (expected (0, +, 0)) - every judgement below would be about another"
                " direction" % (where, delta)]
    return []


def screen_direction(base, up):
    return (up["px_value"] - base["px_value"], up["py_value"] - base["py_value"])


def tilt_problems(base, up, where):
    """世界 +Y 在屏幕上仍然立着：横分量 ~0，而且这一对至少有 PAIR_LEAST 像素长（不空判）。"""
    problems = pair_problems(base, up, where)
    if problems:
        return problems
    dx, dy = screen_direction(base, up)
    if abs(dy) < PAIR_LEAST:
        problems.append("%s: the +Y pair spans only %.3f pixels on screen, so 'it stands upright' would hold"
                        " vacuously (the two bones are on top of each other)" % (where, dy))
    if abs(dx) > TILT_TOLERANCE:
        degrees = math.degrees(math.atan2(dx, -dy))
        problems.append("%s: the world +Y direction on screen is tilted %.3f pixels sideways over a %.3f pixel"
                        " run (%.2f degrees from upright; expected 0): the two cameras are not turning about the"
                        " same axis" % (where, dx, dy, degrees))
    return problems


def fork_problems(free, attached, where):
    """同一条拖、同一处取景：两台相机把同一根骨放到同一个像素上（差在 PIXEL_TOLERANCE 以内）。"""
    problems = []
    for name, (left, right) in (("bone %d" % BONE_BASE, (free[0], attached[0])),
                                ("bone %d" % BONE_UP, (free[1], attached[1]))):
        if left is None or right is None:
            problems.append("%s: one of the two camera runs printed no [PIXEL-OF] line for %s" % (where, name))
            continue
        for axis, cell in (("x", "px_value"), ("y", "py_value")):
            if abs(left[cell] - right[cell]) > PIXEL_TOLERANCE:
                problems.append("%s: %s lands on a different pixel in the free view (%.3f) and in the attached"
                                " view (%.3f) after the same drag from the same framing - the two drags fork"
                                % (where, name, left[cell], right[cell]))
    return problems


def flip_problems(before, after, before_assembly, after_assembly, where):
    """越过顶上：+Y 那一对在屏幕上掉头（上下换了边），而且画面换了一架相机。"""
    problems = []
    if before[0] is None or before[1] is None or after[0] is None or after[1] is None:
        problems.append("%s: the probe printed no [PIXEL-OF] lines for the two bones (before or after the drag)"
                        % where)
        return problems
    problems.extend(pair_problems(before[0], before[1], where + ", before the drag"))
    problems.extend(pair_problems(after[0], after[1], where))
    if before[0].get("ok") != "1" or after[0].get("ok") != "1":
        return problems
    _dx, dy_before = screen_direction(before[0], before[1])
    _dx, dy_after = screen_direction(after[0], after[1])
    if abs(dy_before) < PAIR_LEAST:
        problems.append("%s: before the drag the +Y pair spans only %.3f pixels, so 'it flipped' would hold"
                        " vacuously" % (where, dy_before))
    if dy_before * dy_after >= 0.0:
        problems.append("%s: dragging past the top did not flip the picture - the world +Y pair still runs the"
                        " same way (%.3f px before, %.3f px after): the drag sticks at a bound instead of going"
                        " over" % (where, dy_before, dy_after))
    if before_assembly == after_assembly:
        problems.append("%s: the assembly camera is the same one as before the drag (%s): the picture did not"
                        " keep changing" % (where, before_assembly))
    return problems


def dolly_problems(start, rows, where):
    """一格固定 DOLLY_STEP 个 MMD 单位、距离带符号、穿过注视点：落在护栏里的那一步踏到行进的那一侧，眼点不停
    在注视点上；越过之后注视点到了眼睛背后（画面翻过去），矩阵每一步都变。

    rows：每一档之后 (notches, distance, assembly, look_at_behind)。"""
    problems = []
    expected = start
    crossed = False
    for at, (notches, distance, assembly, behind) in enumerate(rows):
        plain = expected + notches * DOLLY_STEP
        if abs(plain) >= GUARD_CEILING:
            if abs(distance - plain) > 1e-4:
                problems.append("%s: %d notch(es) from %.6f landed at %.6f, not %.6f - the dolly is not the fixed"
                                " %.1f MMD units per notch" % (where, notches, expected, distance, plain, DOLLY_STEP))
        elif not 0.0 < abs(distance) < GUARD_CEILING:
            problems.append("%s: a step that lands on the look-at (%.6f) ended at %.6f - it has to step over to the"
                            " side it was travelling to" % (where, plain, distance))
        elif (distance > 0.0) != (notches > 0):
            problems.append("%s: the guard put the eye back on the side it came from (%.6f): the crossing keeps"
                            " going the same way, it does not bounce back" % (where, distance))
        if distance == 0.0:
            problems.append("%s: a notch left the eye exactly on the look-at" % where)
        if bool(behind) != (distance > 0.0):
            problems.append("%s: at distance %.6f the [CAMERA] line says has_error=%d - the look-at is in front"
                            " while the eye is in front of it and behind once the dolly crossed it (that is the"
                            " picture turning over)" % (where, distance, behind))
        if at > 0 and assembly == rows[at - 1][2]:
            problems.append("%s: notch %d left the assembly camera where it was (%s): the picture did not keep"
                            " changing" % (where, at + 1, assembly))
        if not crossed and distance > 0.0:
            crossed = True
        expected = distance
    if start >= 0.0 or not crossed:
        problems.append("%s: the dolly never crossed the look-at (start %.6f, readings %r)"
                        % (where, start, [row[1] for row in rows]))
    return problems


# ---------------------------------------------------------------- 判据

class TheTwoDragsDoNotForkTest(unittest.TestCase):
    """一次窗口跑：自由视角与附着视角各一串同样的手势，读它们自己的格。"""

    @classmethod
    def setUpClass(cls):
        cls.proc = run_probe()
        cls.blob = (cls.proc.stdout or "") + "\n" + (cls.proc.stderr or "")
        if cls.proc.returncode != 0:
            raise AssertionError("the window run did not end green:\n%s" % fold(cls.blob, 4000))
        cls.read = readings(cls.proc)

    def op(self, name):
        try:
            index = STEPS.index(name)
        except ValueError:
            raise AssertionError("no step is named %r" % name)
        if index not in self.read["step"]:
            raise AssertionError("the probe printed no [STEP] line for %r (op %d):\n%s"
                                 % (name, index, fold(self.blob)))
        return index

    def pair(self, name):
        return pair_of(self.read, self.op(name))

    def assembly(self, name):
        index = self.op(name)
        nav = self.read["nav"].get(index)
        self.assertIsNotNone(nav, "op %d has no [NAV] line:\n%s" % (index, fold(self.blob)))
        return nav

    def test_the_run_is_a_session_with_two_views(self):
        for name in ("free-base", "attached-base"):
            nav = self.assembly(name)
            if name.startswith("free"):
                self.assertEqual(nav["attached"], "0", nav)
                self.assertEqual(nav["source"], "editor-camera", nav)
            else:
                self.assertEqual(nav["attached"], "1", nav)
                self.assertNotEqual(nav["source"], "editor-camera", nav)
        for name in ("free-base", "free-h-bone", "free-v-bone", "free-flip-bone", "free-flip-again-bone",
                     "attached-base", "attached-h-bone", "attached-v-bone", "attached-flip-bone",
                     "attached-flip-again-bone"):
            base, up = self.pair(name)
            self.assertEqual(pair_problems(base, up, name), [], name)

    def test_the_world_up_direction_does_not_tilt_after_a_vertical_drag_in_either_view(self):
        problems = []
        for names in (("free-base", "free-h-bone", "free-v-bone"),
                      ("attached-base", "attached-h-bone", "attached-v-bone")):
            for name in names:
                base, up = self.pair(name)
                problems.extend(tilt_problems(base, up, name))
                if base is not None and up is not None:
                    dx, dy = screen_direction(base, up)
                    print("[T399-tilt] %s: the +Y pair runs (%+.4f, %+.4f) px on screen" % (name, dx, dy))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_same_drag_from_the_same_framing_lands_on_the_same_pixels(self):
        problems = []
        for stage, bone in (("base", "base"), ("h", "h-bone"), ("v", "v-bone")):
            free = self.pair("free-" + bone)
            attached = self.pair("attached-" + bone)
            problems.extend(fork_problems(free, attached, stage))
            print("[T399-fork] %s: free  %r / attached %r"
                  % (stage, tuple((item["px_value"], item["py_value"]) for item in free if item),
                     tuple((item["px_value"], item["py_value"]) for item in attached if item)))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_dragging_past_the_top_flips_the_picture_instead_of_sticking(self):
        problems = []
        for where, before_name, flip_name, again_name in (
                ("free", "free-v-bone", "free-flip-bone", "free-flip-again-bone"),
                ("attached", "attached-v-bone", "attached-flip-bone", "attached-flip-again-bone")):
            before = self.pair(before_name)
            flipped = self.pair(flip_name)
            again = self.pair(again_name)
            problems.extend(flip_problems(before, flipped, self.assembly(before_name)["assembly"],
                                          self.assembly(flip_name)["assembly"], where))
            problems.extend(flip_problems(flipped, again, self.assembly(flip_name)["assembly"],
                                          self.assembly(again_name)["assembly"], where + " again"))
            print("[T399-flip] %s: before %r, past the top %r, once more %r (assemblies %s / %s / %s)"
                  % (where,
                     tuple((item["px_value"], item["py_value"]) for item in before if item),
                     tuple((item["px_value"], item["py_value"]) for item in flipped if item),
                     tuple((item["px_value"], item["py_value"]) for item in again if item),
                     self.assembly(before_name)["assembly"][:8],
                     self.assembly(flip_name)["assembly"][:8],
                     self.assembly(again_name)["assembly"][:8]))
        self.assertEqual(problems, [], "\n".join(problems))

    def dolly_start(self, where):
        nav = self.assembly(where + "-flip-again")
        camera = self.read["camera"].get(self.op(where + "-flip-again"))
        self.assertIsNotNone(camera, "op %d has no [CAMERA] line" % self.op(where + "-flip-again"))
        return float(camera["distance"]) if where == "attached" else float(nav["distance"])

    def dolly_rows(self, where):
        rows = []
        for at, notches in enumerate(DOLLY_NOTCHES):
            name = "%s-dolly-%d" % (where, at + 1)
            index = self.op(name)
            nav = self.assembly(name)
            camera = self.read["camera"].get(index)
            self.assertIsNotNone(camera, "op %d (%s) has no [CAMERA] line:\n%s" % (index, name, fold(self.blob)))
            distance = float(camera["distance"]) if where == "attached" else float(nav["distance"])
            rows.append((notches, distance, nav["assembly"], int(camera["has_error"])))
        return rows

    def test_the_dolly_crosses_the_look_at_as_a_fixed_step_in_both_views(self):
        problems = []
        rows = {}
        for where in ("free", "attached"):
            start = self.dolly_start(where)
            rows[where] = self.dolly_rows(where)
            problems.extend(dolly_problems(start, rows[where], where + " view"))
            print("[T399-dolly] %s: %.6f -> %r (assemblies %r, look-at behind %r)"
                  % (where, start, [row[1] for row in rows[where]], [row[2][:8] for row in rows[where]],
                     [row[3] for row in rows[where]]))
        free = [row[1] for row in rows["free"]]
        attached = [row[1] for row in rows["attached"]]
        for at in range(len(free)):
            if abs(free[at] - attached[at]) > 1e-6:
                problems.append("the same notches from the same framing gave %.6f in the free view and %.6f in the"
                                " attached view (notch step %d)" % (free[at], attached[at], at + 1))
        self.assertEqual(problems, [], "\n".join(problems))


class TheCriterionCanGoRedTest(unittest.TestCase):
    """每一条正控的反证：同一份判定函数喂进从外面改坏的读数（不碰产品，也不起窗口）。"""

    @staticmethod
    def pixel(px, py, world, ok="1", index=0):
        return {"index": str(index), "ok": ok, "px_value": px, "py_value": py, "world_tuple": world,
                "error": "-"}

    def setUp(self):
        self.base = self.pixel(378.0, 496.66, (0.0, 0.0, 0.0))
        self.up = self.pixel(378.0, 474.15, (0.0, 1.0, 0.0))

    def test_a_tilted_world_up_is_red(self):
        tilted = self.pixel(391.27, 485.02, (0.0, 1.0, 0.0))  # 13.27 px sideways: the defect this ticket removes
        problems = tilt_problems(self.base, tilted, "the doctored reading")
        self.assertNotEqual(problems, [], "a world +Y that leans 13.27 px sideways was accepted as upright")
        flat = self.pixel(378.0, 496.5, (0.0, 1.0, 0.0))
        self.assertNotEqual(tilt_problems(self.base, flat, "the doctored reading"), [],
                            "a pair 0.16 px long was accepted as 'the direction does not tilt'")

    def test_a_pair_that_is_not_on_the_world_up_line_is_red(self):
        off_axis = self.pixel(400.0, 474.15, (1.0, 1.0, 0.0))
        self.assertNotEqual(pair_problems(self.base, off_axis, "the doctored reading"), [],
                            "two bones one pixel apart in x were accepted as the world +Y pair")
        self.assertNotEqual(pair_problems(self.base, self.pixel(378.0, 474.15, (0.0, 1.0, 0.0), ok="0"),
                                          "the doctored reading"), [],
                            "a bone with no pixel was accepted into the pair")

    def test_two_views_that_fork_are_red(self):
        free = (self.base, self.up)
        attached = (self.pixel(378.0, 496.66, (0.0, 0.0, 0.0)), self.pixel(404.5, 470.0, (0.0, 1.0, 0.0)))
        self.assertNotEqual(fork_problems(free, attached, "the doctored reading"), [],
                            "a bone 26.5 px away from where the free view puts it was accepted as the same drag")
        self.assertEqual(fork_problems(free, (self.pixel(378.0001, 496.6601, (0.0, 0.0, 0.0)), self.up),
                                       "the doctored reading"), [],
                         "two readings 1e-4 px apart were called a fork")

    def test_a_drag_that_sticks_past_the_top_is_red(self):
        stuck = (self.base, self.up)
        self.assertNotEqual(flip_problems((self.base, self.up), stuck, "aa", "bb", "the doctored reading"), [],
                            "the picture was accepted as flipped while the +Y pair still points up")
        flipped = (self.pixel(378.0, 55.36, (0.0, 0.0, 0.0)), self.pixel(378.0, 76.38, (0.0, 1.0, 0.0)))
        before = (self.pixel(378.0, 373.99, (0.0, 0.0, 0.0)), self.pixel(378.0, 365.22, (0.0, 1.0, 0.0)))
        self.assertNotEqual(flip_problems(before, flipped, "aa", "aa", "the doctored reading"), [],
                            "an unchanged assembly camera was accepted as 'the picture kept changing'")

    def test_a_dolly_that_stops_or_sits_on_the_look_at_is_red(self):
        start = -45.0
        crossing = [(5, -20.0, "aa", 0), (4, 0.001, "bb", 1), (2, 10.001, "cc", 1), (2, 20.001, "dd", 1)]
        self.assertEqual(dolly_problems(start, crossing, "the doctored reading"), [],
                         "the shape the dolly was designed to have was rejected")
        stuck = [(5, -20.0, "aa", 0), (4, -20.0, "bb", 0), (2, -20.0, "cc", 0), (2, -20.0, "dd", 0)]
        self.assertNotEqual(dolly_problems(start, stuck, "the doctored reading"), [],
                            "a dolly stuck at -20 was accepted as the fixed step")
        on_the_pivot = [(5, -20.0, "aa", 0), (4, 0.0, "bb", 0), (2, 10.0, "cc", 1), (2, 20.0, "dd", 1)]
        self.assertNotEqual(dolly_problems(start, on_the_pivot, "the doctored reading"), [],
                            "a notch that left the eye exactly on the look-at was accepted")
        bounced = [(5, -20.0, "aa", 0), (4, -0.001, "bb", 0), (2, -10.001, "cc", 0), (2, -20.001, "dd", 0)]
        self.assertNotEqual(dolly_problems(start, bounced, "the doctored reading"), [],
                            "a guard that put the eye back on the side it came from was accepted")
        no_turn = [(5, -20.0, "aa", 0), (4, 0.001, "bb", 0), (2, 10.001, "cc", 0), (2, 20.001, "dd", 0)]
        self.assertNotEqual(dolly_problems(start, no_turn, "the doctored reading"), [],
                            "a crossing that never turned the picture was accepted")
        same_picture = [(5, -20.0, "aa", 0), (4, 0.001, "aa", 1), (2, 10.001, "aa", 1), (2, 20.001, "aa", 1)]
        self.assertNotEqual(dolly_problems(start, same_picture, "the doctored reading"), [],
                            "an unchanged assembly camera was accepted as 'the picture kept changing'")


if __name__ == "__main__":
    unittest.main(verbosity=2)
