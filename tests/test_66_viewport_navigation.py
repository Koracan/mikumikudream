#!/usr/bin/env python3
"""票 07：轨道那两条判欧拉角增量的判据删了（yaw 的差等于 dx 乘 0.01、pitch 的差等于 dy 乘 0.01）。它们判不了
"绕哪根轴转"——两次跑（改前与改后）那两条都是绿的，数值只说明 pitch 加了多少，说明不了眼睛怎么动。
换成几何：眼睛到 pivot 的距离、眼睛的位移是否落在垂直于相机右轴的平面里、yaw = 90 度时眼睛是否真的动、
俯仰撞界后那一段是否被读数点名。期望值全部从 [PIXEL-OF] 那一行自报的视图矩阵与 look_at 里算，不读源码。
削过（票 05）：原来这里钉的是1 条英文句子断言（例如「not part of a drag」）；措辞不是产品面（PHILOSOPHY「判据只判事实」、test-disciplines §7/§8），删了的那一半，退出码与答案里的格子留下；产品若把这句话变成答案里的 code 格或标记，理由那一半可以重新立。票 10 削过：删了7 条（四条探针是绿的材料臂、两条与 test_59 / test_87 重复的契约、一条动作表恰好长了一条的新旧对照、一条读走查笔记的措辞）；留下的二十七条判的是轨转 / 平移 / 缩放 / 对齐、像素重算、按键与滚轮、以及导航不写工程。正控的反证今天由注入的坏法给（票面那张表），要重新立一条只做反证的用例，先答它拦住的是哪件真事。
票 07 削过：`accounting_line_problems`、`account_line_of_a_step` 与 `THE_LINE_LANDS_IN_THE_RECORD`（读一次零行账、做一次恰好一行、`move_camera` 落前台记录）—— 前两问对着产品自己的 `a_reading` 判，产品同一份判词已经当场拒绝。这一族今天不再判会话账，留下来的契约数在 test_61 / test_64 的"一次调用恰好一行"。重新立的条件：产品自报这一行落在哪一侧。
票 13 削过：帮助页参数表与入口声明的两向对账（两侧同一份源）、`assert_view_navigation_invariant` 的 `words` needle、`[OK] gui viewport:` 那一行的形状（改成只读 `backend` 一格）—— 措辞与排版不是产品面。重新立的条件：帮助变成机器消费的出口；结论把成因做成答案里的一格。
每一步的判据只读这一步自己的格，控件手里那一张只在点名过 flush 的那一步判。探针那条 [NAV] 行也印控件此刻拿着
那一张的相机（widget_camera），可一条手势调用一张画面都不交：那一格在没点名过 flush 的步上答的是常驻拍那一口钟
按自己的日程排到了哪一下，而钟响在哪两步之间由负载决定 —— 把"这一格等于这一步的装配"当判据，判的就成了钟响
没响（带负载时它落在两步之间，判据红而产品一步没错）。判得住的是具名 flush 那一步：它踢一拍、把会话此刻那一张
交下去，于是 upload / assembly / widget_camera 三格说的是同一件事（控件手里那一张就是会话此刻这一版），而
"控件手里什么都没有"在那一步是红的（没有点名 flush 的步上它只说明钟还没排到）。
"""
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import math
import os
import re
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from door_support import door_calls  # noqa: E402
from test_13_gui_shell import gui_environment  # noqa: E402
import hashing  # noqa: E402
import window_batch  # noqa: E402
import tmp_root

PICK_MODEL = "assets/fixtures/pendulum-free.pmx"
PICK_MOTION = "assets/fixtures/pendulum-free.vmd"
PICK_BONE = 1
PICK_BONE_NAME = "支点"

PITCH_LIMIT = 1.5
MIN_DISTANCE = 5.0
MAX_DISTANCE = 400.0
ZOOM_STEP_RATIO = 1.2

TMP = tmp_root.tmp_dir("t66-viewport-navigation")

INJECTIONS = ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_TIMELINE_TIME_BASE",
              "MMDM_RHI_BACKEND",
              )

# [STEP] 里那一格是"这一次输入怎么写的"：--op 那条路交一个动词串，脚本那条路交算子名加参数（可能带空格）。
STEP = re.compile(
    r"^\[STEP\] window op (?P<index>[0-9]+) (?P<op>.+?) ok=(?P<ok>[01]) status=(?P<status>[^ ]+) "
    r"action=(?P<action>[^ ]+) command=(?P<command>[^ ]+) upload=(?P<upload>[^ ]+) "
    r"viewport=(?P<viewport>[^ ]+) "
    r"upload_vertices=(?P<upload_vertices>[0-9]+) upload_indices=(?P<upload_indices>[0-9]+) "
    r"upload_frame=(?P<upload_frame>-?[0-9]+) state=(?P<state>.*?) "
    r"upload_error=(?P<upload_error>.*?) message=(?P<message>.*)$")
NAV = re.compile(
    r"^\[NAV\] window op (?P<index>[0-9]+) has_session=(?P<has_session>[01]) active=(?P<active>[01]) "
    r"source=(?P<source>[^ ]+) session_source=(?P<session_source>[^ ]+) frame=(?P<frame>-?[0-9]+) "
    r"pivot=\((?P<pivot>[^)]*)\) yaw=(?P<yaw>\S+) pitch=(?P<pitch>\S+) distance=(?P<distance>\S+) "
    r"gesture=(?P<gesture>[^ ]+) phase=(?P<phase>[^ ]+) button=(?P<button>[^ ]+) dx=(?P<dx>\S+) "
    r"dy=(?P<dy>\S+) steps=(?P<steps>-?[0-9]+) clamped=(?P<clamped>[01]) clamp=(?P<clamp>[^ ]+) "
    r"assembly=(?P<assembly>[^ ]+) picking=(?P<picking>[^ ]+) session=(?P<session>[^ ]+) "
    r"cameras_matched=(?P<cameras_matched>[01]) upload=(?P<upload>[^ ]+) "
    r"widget_camera=(?P<widget_camera>[^ ]+) nav_events=(?P<nav_events>-?[0-9]+) "
    r"handled=(?P<handled>-?[0-9]+) fell_through=(?P<fell_through>-?[0-9]+) "
    r"delivery_failures=(?P<delivery_failures>[0-9]+) undo_depth=(?P<undo_depth>[0-9]+) "
    r"undo_cursor=(?P<undo_cursor>[0-9]+) digest=(?P<digest>\S+)$")
PIXEL_OF = re.compile(
    r"^\[PIXEL-OF\] window op (?P<index>[0-9]+) ok=(?P<ok>[01]) bone=(?P<bone>-?[0-9]+) "
    r"name='(?P<name>[^']*)' frame=(?P<frame>-?[0-9]+) size=(?P<width>[0-9]+)x(?P<height>[0-9]+) "
    r"world=\((?P<world>[^)]*)\) pixel=\((?P<px>[^,]+),(?P<py>[^)]*)\) "
    r"look_at=\((?P<look_at>[^)]*)\) look_at_pixel=\((?P<lx>[^,]+),(?P<ly>[^)]*)\) "
    r"camera=(?P<camera>[^ ]+) view=\[(?P<view>[^\]]*)\] projection=\[(?P<projection>[^\]]*)\] "
    r"error=(?P<error>.*)$")
PHYSICS = re.compile(
    r"^\[PHYSICS\] window op (?P<index>[0-9]+) has_session=(?P<has_session>[01]) profile=(?P<profile>[^ ]+) "
    r"origin=(?P<origin>[^ ]+) substeps=(?P<substeps>-?[0-9]+) step_seconds=(?P<step_seconds>[^ ]+) "
    r"stepper=(?P<stepper>[01]) advanced=(?P<advanced>[01]) frame=(?P<frame>-?[0-9]+) "
    r"bones=(?P<bones>[0-9]+) pose=(?P<pose>[^ ]+)$")
SHOT = re.compile(
    r"^\[OK\] gui screenshot: path=(?P<path>.+?) size=(?P<width>[0-9]+)x(?P<height>[0-9]+) "
    r"requested=(?P<req_w>[0-9]+)x(?P<req_h>[0-9]+) bytes=(?P<bytes>[0-9]+) sha256=(?P<sha256>[0-9a-f]{64}) "
    r"colors=(?P<colors>[0-9]+) nonblank=(?P<nonblank>true|false) scaled=(?P<scaled>[01]) "
    r"platform=(?P<platform>[^ ]+) fontdir=(?P<fontdir>.+)$")
PROBE_INFO = re.compile(
    r"^\[INFO\] gui window probe: platform=(?P<platform>[^ ]+) window=(?P<window>[^ ]+) "
    r"viewport=(?P<width>[0-9]+)x(?P<height>[0-9]+) ")
#   真窗口那一行视口后端里只读 backend 这一格：前面几格（requested=、adapter=）与后面的排版都不判。
GUI_VIEWPORT_BACKEND = re.compile(r"^\[OK\] gui viewport: .*?\bbackend=(?P<backend>\S+)")
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


SCRIPTS = {}


def call(the_operator, **params):
    """脚本里一条算子调用的实参：算子名加参数，参数照声明点名。"""
    return ", ".join(["%r" % the_operator] + ["%s=%r" % (key, value) for key, value in sorted(params.items())])


def script_file(ops):
    """同一串调用落同一份脚本：同一串调用因此仍只起一次窗口（预算那头也不动）。"""
    key = tuple(ops)
    path = SCRIPTS.get(key)
    if path is None:
        if not os.path.isdir(TMP):
            os.makedirs(TMP)
        path = os.path.join(TMP, "script-%d-%02d.py" % (os.getpid(), len(SCRIPTS)))
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("import mmdm\n" + "".join("mmdm.invoke_operator(%s)\n" % op for op in ops))
        SCRIPTS[key] = path
    return path


def run_probe(*ops, **kwargs):
    platform = kwargs.pop("platform", "offscreen")
    extra = kwargs.pop("env", None) or {}
    shot = kwargs.pop("shot", None)
    if kwargs:
        raise TypeError("run_probe got extra keyword arguments: %r" % (kwargs,))
    argv = ["python"]
    if ops:
        argv += ["--script", script_file(ops)]
    if shot is not None:
        argv += ["--shot", shot]
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = platform
    for name in INJECTIONS:
        env.pop(name, None)
    for name, value in extra.items():
        env[name] = value
    # 这一族判据读像素与几何，布局随文案长度变，所以统一在中文下量。
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env, cwd=ROOT)


def text_of(proc):
    return proc.stdout + proc.stderr


def _line_map(proc, pattern):
    out = {}
    for line in proc.stdout.splitlines():
        match = pattern.match(line.strip())
        if match:
            fields = match.groupdict()
            fields["raw"] = line.strip()
            out[int(fields["index"])] = fields
    return out


def steps(proc):
    return _line_map(proc, STEP)


def navs(proc):
    return _line_map(proc, NAV)


def pixel_ofs(proc):
    return _line_map(proc, PIXEL_OF)


def physics(proc):
    return _line_map(proc, PHYSICS)


def batch_digest(proc, index):
    """这一批字节的内容摘要：身份那几格含只增不减的序号，判不了字节变没变"""
    row = window_batch.parse_batches(text_of(proc)).get(index) or {}
    value = row.get("conclusion_batch_sha256") or "-"
    if value == "-":
        raise AssertionError("the probe printed no content digest for op #%d (the reading is"
                             " conclusion_batch_sha256 on the [VIEWPORT] row):\n%s"
                             % (index, text_of(proc)[-400:]))
    return value


def probe_info(proc):
    for line in proc.stdout.splitlines():
        match = PROBE_INFO.match(line.strip())
        if match:
            return match.groupdict()
    return None


def gui_viewport_backend(proc):
    for line in proc.stdout.splitlines():
        match = GUI_VIEWPORT_BACKEND.match(line.strip())
        if match:
            fields = match.groupdict()
            fields["raw"] = line.strip()
            return fields
    return None


def shot_line_of(proc):
    for line in proc.stdout.splitlines():
        match = SHOT.match(line.strip())
        if match:
            return match.groupdict()
    return None


def png_ihdr(path):
    with open(path, "rb") as handle:
        head = handle.read(33)
    if head[:8] != PNG_MAGIC:
        raise AssertionError("%s is not a PNG (the first 8 bytes = %r)" % (path, head[:8]))
    length, chunk = struct.unpack(">I4s", head[8:16])
    if chunk != b"IHDR" or length != 13:
        raise AssertionError("the first chunk of %s is not IHDR/13 (%r/%d)" % (path, chunk, length))
    return struct.unpack(">IIBB", head[16:26])


def sha256_of(path):
    return hashing.sha256_file(path)


def tmp_path(name):
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    return os.path.join(TMP, name)


def _rm(path):
    try:
        os.remove(path)
    except OSError:
        pass


def numbers(text):
    return tuple(float(piece.strip()) for piece in text.split(","))


def camera_frame(pixel):
    """[PIXEL-OF] 那一行报的视图矩阵里那三样几何：眼睛、右轴、前向。

    视图矩阵是相机世界变换的刚性逆（src/eval/camera.cpp 的 mat4_inverse_rigid），所以它第 i 行就是那个
    旋转的第 i 列：右轴 = 第一列、前向 = 第三列，眼睛由那三列与平移解出来。判据因此只读产品自己报的
    矩阵，不重算相机。
    """
    view = [float(piece) for piece in pixel["view"].split(",")]
    eye = tuple(-(view[i] * view[3] + view[4 + i] * view[7] + view[8 + i] * view[11]) for i in range(3))
    return eye, (view[0], view[1], view[2]), (view[8], view[9], view[10])


def distance_to(a, b):
    return math.sqrt(sum((left - right) ** 2 for left, right in zip(a, b)))


def dot_of(a, b):
    return sum(left * right for left, right in zip(a, b))


#   开场那三次调用（空工程 -> 追加一份模型 -> 在它身上装动作）从 tools/door.py 取；这一族自己写的
#   每一次调用都排在它后面，所以下面的 op 号从 OPENED 起算。
FIXTURE = door_calls(PICK_MODEL, PICK_MOTION)
OPENED = len(FIXTURE)


def the_steps(steps):
    """一串调用与它们每一步的序号：steps 是（名字, 调用, 要不要在它之后点名一张画面）。

    探针不踢拍，要画面的人点名 flush；序号在构造时记下，判据按名字取，不手算位置。"""
    ops, at = [], {}
    for name, op, picture in steps:
        at[name] = len(ops)
        ops.append(op)
        if picture:
            at[name + "_picture"] = len(ops)
            ops.append(call("flush"))
    return ops, at


class ProbeCase(unittest.TestCase):
    """一步的判据读这一步自己的格；控件手里那一张由 assert_the_widget_caught_up 在点名过 flush 的那一步判。"""

    def assert_view_navigation_invariant(self, proc, index, *, ok=True, status=None,
                                        gesture=None, active=None, source=None, phase=None, button=None,
                                        cameras_matched=True, cameras_differ_from_session=None,
                                        nav_events=None, handled=None, fell_through=None,
                                        delivery_failures="0", camera_changed=None, distance=None,
                                        clamped=None, clamp=None, digest=None, pixel_bone=None):
        blob = text_of(proc)
        step = steps(proc).get(index)
        self.assertIsNotNone(step, "the probe printed no [STEP] line for op %d:\n%s" % (index, blob))
        nav = navs(proc).get(index)
        self.assertIsNotNone(nav, "op %d has no [NAV] line (the ticket 10 evidence):\n%s" % (index, blob))
        self.assertEqual(step["ok"], "1" if ok else "0", step["raw"])
        if status is not None:
            self.assertEqual(step["status"], status, step["raw"])
        assembly = nav["assembly"]
        picking = nav["picking"]
        session = nav["session"]
        if cameras_matched:
            self.assertEqual(nav["cameras_matched"], "1",
                             "the camera used for assembly (%s) and the camera used for picking (%s) are not the same one "
                             "(session camera %s): the picture that gets drawn and the ray that gets clicked are not from the "
                             "same camera — the headline criterion of ticket 10.\n%s"
                             % (assembly, picking, session, nav["raw"]))
            self.assertNotEqual(assembly, "-", nav["raw"])
            self.assertNotEqual(picking, "-", nav["raw"])
            self.assertEqual(assembly, picking, nav["raw"])
            if cameras_differ_from_session:
                self.assertNotEqual(assembly, session,
                                    "the editor camera is not the one that wins (assembly == session == %s) => the "
                                    "'one camera' criterion would **run vacuously** (the two were the same to begin with): %s" % (assembly, nav["raw"]))
        else:
            self.assertEqual(nav["cameras_matched"], "0",
                             "when the cameras used for assembly and for picking are **not** the same one, cameras_matched must be 0 "
                             "(treating the two as green is the worst kind of false green):\n%s" % nav["raw"])
        #   控件手里那一张不在这里判：这一格在没点名过 flush 的步上说，是常驻拍那一口钟排到了哪一下，而钟响在哪
        #   两步之间由负载决定。这一步做了什么，上面那几格已经说完了。
        if gesture is not None:
            self.assertEqual(nav["gesture"], gesture,
                             "the gesture of op '%s' is %s (expected %s) — there is exactly one truth table for which key is "
                             "which gesture (session/editor_camera.h)\n%s" % (step["op"], nav["gesture"], gesture, nav["raw"]))
        if active is not None:
            self.assertEqual(nav["active"], "1" if active else "0", nav["raw"])
        if source is not None:
            self.assertEqual(nav["source"], source, nav["raw"])
        if phase is not None:
            self.assertEqual(nav["phase"], phase, nav["raw"])
        if button is not None:
            self.assertEqual(nav["button"], button, nav["raw"])
        if nav_events is not None:
            self.assertEqual(nav["nav_events"], str(nav_events),
                             "the number of events the widget handed over this time is wrong (expected %s):\n%s" % (nav_events, nav["raw"]))
        if handled is not None:
            self.assertEqual(nav["handled"], str(handled),
                             "the number of events navigation consumed is wrong (expected %s) — 'the left button is not orbit' / "
                             "'the middle button is navigation' grow out of exactly this cell:\n%s" % (handled, nav["raw"]))
        if fell_through is not None:
            self.assertEqual(nav["fell_through"], str(fell_through), nav["raw"])
        self.assertEqual(nav["delivery_failures"], delivery_failures,
                         "Qt delivered the synthesised mouse events to the widget %s times (expected %s) — the delivery path "
                         "must not fall back silently:\n%s"
                         % (nav["delivery_failures"], delivery_failures, nav["raw"]))
        #   导航不是编辑：栈那两格与开场站住那一刻相同（开场那几步留下的条数由产品自己报）。
        #   开场那几步自己会动栈，所以只对它们之后的调用判。
        if index > OPENED:
            opened = navs(proc).get(OPENED)
            if opened is None:
                self.fail("this run printed no [NAV] line for op %d (the last call of the door), so 'navigation "
                          "did not touch the undo stack' has nothing to be compared with:\n%s" % (OPENED, blob))
            self.assertEqual((nav["undo_depth"], nav["undo_cursor"]),
                             (opened["undo_depth"], opened["undo_cursor"]),
                             "op %d moved the undo stack (%s/%s) while it was standing at %s/%s before:"
                             " navigation is **not** an edit\n%s"
                             % (index, nav["undo_depth"], nav["undo_cursor"], opened["undo_depth"],
                                opened["undo_cursor"], nav["raw"]))
        if digest is not None:
            self.assertEqual(nav["digest"], digest,
                             "navigation changed the session's edit digest (it is **not** an edit): %s" % nav["raw"])
        if distance is not None:
            self.assertAlmostEqual(float(nav["distance"]), distance, delta=1e-4, msg=nav["raw"])
        if clamped is not None:
            self.assertEqual(nav["clamped"], "1" if clamped else "0", nav["raw"])
            self.assertEqual(nav["clamp"], clamp if clamped else "-", nav["raw"])
        if pixel_bone is not None:
            pixel = pixel_ofs(proc).get(index)
            self.assertIsNotNone(pixel, "op %d has no [PIXEL-OF] line:\n%s" % (index, blob))
            self.assertEqual(pixel["ok"], "1", pixel["raw"])
            self.assertEqual(int(pixel["bone"]), pixel_bone, pixel["raw"])
            self.assertEqual(pixel["camera"], assembly,
                             "the camera the bone pixel used (%s) and the one used for assembly (%s) are not the same one:\n%s"
                             % (pixel["camera"], assembly, pixel["raw"]))
        return step, nav

    def assert_the_widget_caught_up(self, proc, index):
        """点名过 flush 的那一步：控件手里那一张就是会话此刻这一版。

        一条具名 flush 踢一拍（画面由拍子装、拍子交），所以这一行的三格说的是同一件事：会话此刻那一张的相机
        （upload）、这一步的装配相机（assembly）、控件手里那一张的相机（widget_camera）。控件手里"什么都没有"
        在这一步是红的 —— 在没有点名过 flush 的步上那一格只说明钟还没排到，不是"画面没跟上"。
        """
        step, nav = self.assert_view_navigation_invariant(proc, index)
        self.assertEqual(step["op"], "flush",
                         "op %d is %r and not the flush a picture may be read on: only a step that names a flush"
                         " pumps one beat and hands the session's picture over, so only there the widget's held"
                         " picture is a fact about the product\n%s" % (index, step["op"], step["raw"]))
        self.assertNotEqual(nav["widget_camera"], "-",
                            "after the flush of op %d the widget holds no picture at all (widget_camera is empty):"
                            " that call handed nothing over\n%s" % (index, nav["raw"]))
        self.assertEqual(nav["widget_camera"], nav["assembly"],
                         "after the flush of op %d the widget holds the camera %s while this step assembled with %s:"
                         " the picture the flush handed over is not the one this step names\n%s"
                         % (index, nav["widget_camera"], nav["assembly"], nav["raw"]))
        self.assertEqual(nav["upload"], nav["widget_camera"],
                         "after the flush of op %d the session's own picture is %s while the widget holds %s: the"
                         " widget does not hold what the session took\n%s"
                         % (index, nav["upload"], nav["widget_camera"], nav["raw"]))
        return nav

    def assert_camera_changed(self, proc, index, previous_index, *, changed):
        current = navs(proc).get(index)
        previous = navs(proc).get(previous_index)
        self.assertIsNotNone(current, "entry %d has no [NAV] line" % index)
        self.assertIsNotNone(previous, "entry %d has no [NAV] line" % previous_index)
        if changed:
            self.assertNotEqual(current["assembly"], previous["assembly"],
                                "after op %d not one byte of the camera matrix changed (it was expected to change) — is navigation not wired up?\n%s\n%s"
                                % (index, previous["raw"], current["raw"]))
        else:
            self.assertEqual(current["assembly"], previous["assembly"],
                             "after op %d the camera matrix changed (not one byte was expected to change):\n%s\n%s"
                             % (index, previous["raw"], current["raw"]))


class GestureTest(ProbeCase):
    #   轨道的几何那几条在同一个窗口里跑（同一个会话、同一串调用，冷启预算不动）：先在平视下竖直拖两次，
    #   再把 yaw 转到四分之一圈、转到 124 度各竖直拖一次，最后两次撞俯仰的界。每一对竖拖都夹在两次
    #   pixel_of 中间，所以几何是这条会话自己前后两步的读数。
    #
    #   画面那一族（手里那一张的相机、要传的字节）只认点名：这一跑点名两次 —— 开场之后一张（opened），
    #   转视角之后一张（orbit_picture），这两步判"控件手里那一张就是会话此刻这一版"。中间那些手势的
    #   widget_camera 一格不判：它由常驻拍那一口钟决定（见模块头）。
    _STEPS = (
        ("orbit", call("move_camera", gesture="orbit", dx=40.0, dy=-20.0), True),
        ("pan", call("move_camera", gesture="pan", dx=30.0, dy=-10.0), False),
        ("zoom", call("move_camera", gesture="zoom", steps=3), False),
        ("align", call("move_camera", gesture="align"), False),
        ("pixel_after_align", call("pixel_of", bone=1), False),
        ("turn_once", call("move_camera", gesture="orbit", dx=0.0, dy=20.0), False),
        ("pixel_after_turn_once", call("pixel_of", bone=1), False),
        ("vertical_at_yaw_zero", call("move_camera", gesture="orbit", dx=0.0, dy=45.0), False),
        ("pixel_after_yaw_zero", call("pixel_of", bone=1), False),
        ("turn_a_quarter", call("move_camera", gesture="orbit", dx=157.0, dy=0.0), False),
        ("pixel_after_quarter", call("pixel_of", bone=1), False),
        ("vertical_at_a_quarter_turn", call("move_camera", gesture="orbit", dx=0.0, dy=45.0), False),
        ("pixel_after_vertical_at_quarter", call("pixel_of", bone=1), False),
        ("turn_wide", call("move_camera", gesture="orbit", dx=60.0, dy=0.0), False),
        ("pixel_after_wide", call("pixel_of", bone=1), False),
        ("vertical_at_a_wide_yaw", call("move_camera", gesture="orbit", dx=0.0, dy=-30.0), False),
        ("pixel_after_wide_drag", call("pixel_of", bone=1), False),
        ("pitch_to_the_bound", call("move_camera", gesture="orbit", dx=0.0, dy=1000.0), False),
        ("pixel_at_the_bound", call("pixel_of", bone=1), False),
        ("pitch_to_the_bound_again", call("move_camera", gesture="orbit", dx=0.0, dy=100.0), False),
        ("pixel_after_the_bound", call("pixel_of", bone=1), False),
    )

    @classmethod
    def setUpClass(cls):
        door = tuple(("door_%d" % index, line, False) for index, line in enumerate(FIXTURE))
        cls.ops, cls.AT = the_steps(door + (("opened", call("flush"), False),) + cls._STEPS)
        cls.proc = run_probe(*cls.ops)
        cls.blob = text_of(cls.proc)
        if cls.proc.returncode != 0:
            raise AssertionError("the gesture run did not run (rc=%d):\n%s" % (cls.proc.returncode, cls.blob))
        cls.opened_picture = navs(cls.proc)[cls.AT["opened"]]["widget_camera"]
        cls.orbit_picture = navs(cls.proc)[cls.AT["orbit_picture"]]["widget_camera"]
        cls.VERTICAL_AT_YAW_ZERO = cls.AT["vertical_at_yaw_zero"]
        cls.VERTICAL_AT_A_QUARTER_TURN = cls.AT["vertical_at_a_quarter_turn"]
        cls.VERTICAL_AT_A_WIDE_YAW = cls.AT["vertical_at_a_wide_yaw"]
        cls.PITCH_TO_THE_BOUND = cls.AT["pitch_to_the_bound"]
        cls.PITCH_TO_THE_BOUND_AGAIN = cls.AT["pitch_to_the_bound_again"]

    def test_the_default_is_the_session_camera(self):
        for index in range(1, OPENED):
            step, nav = self.assert_view_navigation_invariant(
                self.proc, index, active=False, cameras_matched=True, nav_events=0, handled=0,
                fell_through=0)
            self.assertEqual(nav["source"], nav["session_source"], nav["raw"])
            self.assertNotEqual(nav["source"], "editor-camera", nav["raw"])
            self.assertEqual(nav["gesture"], "-", nav["raw"])

    def test_orbit_turns_the_camera_and_keeps_the_object_still(self):
        """转视角那一步转的是相机：这一条读它自己的格，然后读它之后点名的那条 flush 交下去的那一张。

        转视角那一步判它自己的格（手势、谁是画面来源、装配相机变了、姿态与要传的字节没变）；隔一步点名的那条
        flush 判"控件手里那一张就是会话此刻这一版"，而它交的相机不是开场那一张的 —— 于是"这一次转的是相机"
        有两条读数，一条是这一步自己说的，一条是点名之后控件手里那一张说的。"""
        step, nav = self.assert_view_navigation_invariant(
            self.proc, self.AT["orbit"], gesture="orbit", active=True, source="editor-camera",
            cameras_matched=True, cameras_differ_from_session=False, nav_events=0, handled=0)
        self.assertAlmostEqual(float(nav["distance"]), float(navs(self.proc)[self.AT["opened"]]["distance"]),
                               delta=1e-4, msg="orbiting must not change the distance: %s" % nav["raw"])
        self.assert_camera_changed(self.proc, self.AT["orbit"], self.AT["opened"], changed=True)
        #   帧的全模型内容摘要退出默认路径之后，这一条由姿态水印（廉价水印，仍然在默认路径上）与下一行的
        #   上传批字节一起判：姿态没动 + 要传的字节没动 = 相机只管相机。
        self.assertEqual(physics(self.proc)[self.AT["orbit"]]["pose"],
                         physics(self.proc)[self.AT["opened"]]["pose"],
                         "the camera was turned yet the pose of the frame changed (is the object moving?): %s" % self.blob)
        for name in ("opened", "orbit_picture"):
            self.assertRegex(steps(self.proc)[self.AT[name]]["upload"], window_batch.IDENTITY_RE,
                             "the batch cell is not an identity: %s" % steps(self.proc)[self.AT[name]]["raw"])
        self.assert_the_widget_caught_up(self.proc, self.AT["opened"])
        caught_up = self.assert_the_widget_caught_up(self.proc, self.AT["orbit_picture"])
        self.assertEqual(caught_up["widget_camera"], nav["assembly"], caught_up["raw"])
        self.assertNotEqual(self.opened_picture, self.orbit_picture,
                            "the flush after the orbit did not bring out a new camera (both read %s): that flush"
                            " hands over the picture of the camera the orbit left" % self.opened_picture)
        self.assertEqual(batch_digest(self.proc, self.AT["orbit_picture"]), batch_digest(self.proc, self.AT["opened"]),
                         "the camera was turned yet the bytes to be uploaded changed (the camera is not part of"
                         " the batch): %s" % self.blob)

    def assert_a_vertical_drag_turns_about_the_cameras_own_right_axis(self, drag_index, where):
        """一次竖直拖前后的几何：距离、右轴、眼睛的位移与俯仰的方向，判的是绕哪根轴，不是 pitch 加了多少。"""
        before_index, after_index = drag_index - 1, drag_index + 1
        dy = float(navs(self.proc)[drag_index]["dy"])
        pixels = pixel_ofs(self.proc)
        before = pixels.get(before_index)
        after = pixels.get(after_index)
        for index, pixel in ((before_index, before), (after_index, after)):
            self.assertIsNotNone(pixel, "op %d has no [PIXEL-OF] line (the geometry of the orbit is read off it):\n%s"
                                        % (index, self.blob))
            self.assertEqual(pixel["ok"], "1", pixel["raw"])
        eye_before, right_before, forward_before = camera_frame(before)
        eye_after, right_after, forward_after = camera_frame(after)
        pivot = numbers(before["look_at"])
        print("[T66-orbit] %s: eye %r -> %r, right %r -> %r, forward %r -> %r, pivot %r"
              % (where, eye_before, eye_after, right_before, right_after, forward_before, forward_after, pivot))
        self.assertAlmostEqual(distance_to(eye_before, pivot), distance_to(eye_after, pivot), delta=1e-3,
                               msg="the distance from the eye to the pivot changed (%s): a vertical drag must turn"
                                   " the camera around its pivot, never move it closer or further\n%s\n%s"
                                   % (where, before["raw"], after["raw"]))
        self.assertLess(distance_to(right_before, right_after), 1e-3,
                        msg="the camera's own right axis moved (%s): a vertical drag has to turn about that axis, and"
                            " a rotation leaves its own axis where it was\n%s\n%s"
                            % (where, before["raw"], after["raw"]))
        travelled = distance_to(eye_after, eye_before)
        self.assertGreater(travelled, 1e-3,
                           msg="the eye did not move at all (%s), so 'it travels in the plane perpendicular to the"
                               " right axis' would hold vacuously\n%s\n%s" % (where, before["raw"], after["raw"]))
        along_right = dot_of(tuple(a - b for a, b in zip(eye_after, eye_before)), right_before)
        self.assertLess(abs(along_right), 1e-3 * travelled,
                        msg="the eye travelled %.4f of its %.4f units of travel along the camera's own right axis"
                            " (%s): a vertical drag that rotates about the world x axis instead shoves the eye out of"
                            " that plane\n%s\n%s"
                            % (along_right, travelled, where, before["raw"], after["raw"]))
        self.assertNotEqual(dy, 0.0, navs(self.proc)[drag_index]["raw"])
        self.assertLess((forward_after[1] - forward_before[1]) * dy, 0.0,
                        msg="a drag of dy=%r did not tilt the camera that way (%s): dragging down has to look"
                            " further down, dragging up further up\n%s\n%s"
                            % (dy, where, before["raw"], after["raw"]))

    def test_a_vertical_drag_keeps_the_distance_and_goes_round_the_cameras_own_right_axis(self):
        for drag_index, where in ((self.VERTICAL_AT_YAW_ZERO, "at yaw 0"),
                                  (self.VERTICAL_AT_A_QUARTER_TURN, "at yaw = a quarter turn"),
                                  (self.VERTICAL_AT_A_WIDE_YAW, "at yaw = 124 degrees")):
            self.assert_a_vertical_drag_turns_about_the_cameras_own_right_axis(drag_index, where)

    def test_at_yaw_90_a_vertical_drag_really_moves_the_eye(self):
        drag = navs(self.proc)[self.VERTICAL_AT_A_QUARTER_TURN]
        yaw = float(drag["yaw"])
        self.assertAlmostEqual(yaw, math.pi / 2.0, delta=0.05,
                               msg="this criterion stands where the old orbit degenerated into a spin in place,"
                                   " yaw = 90 degrees; the yaw this run reads is %r: %s" % (yaw, drag["raw"]))
        before = pixel_ofs(self.proc)[self.VERTICAL_AT_A_QUARTER_TURN - 1]
        after = pixel_ofs(self.proc)[self.VERTICAL_AT_A_QUARTER_TURN + 1]
        moved = distance_to(camera_frame(after)[0], camera_frame(before)[0])
        print("[T66-orbit] yaw=%r: a vertical drag of %s pixels moved the eye %.4f MMD units"
              % (yaw, drag["dy"], moved))
        self.assertGreater(moved, 5.0,
                           msg="at yaw = 90 degrees a vertical drag moved the eye only %.4f MMD units (of the %s"
                               " MMD units between the eye and its pivot): that is the camera spinning in place"
                               " instead of going round its own right axis\n%s\n%s"
                               % (moved, drag["distance"], before["raw"], after["raw"]))

    def test_the_pitch_bound_is_named_and_the_part_beyond_it_is_readable(self):
        at_the_bound = self.assert_view_navigation_invariant(
            self.proc, self.PITCH_TO_THE_BOUND, gesture="orbit", clamped=True, clamp="pitch")[1]
        again = self.assert_view_navigation_invariant(
            self.proc, self.PITCH_TO_THE_BOUND_AGAIN, gesture="orbit", clamped=True, clamp="pitch")[1]
        for nav in (at_the_bound, again):
            self.assertAlmostEqual(float(nav["pitch"]), PITCH_LIMIT, delta=1e-4,
                                   msg="the pitch is not held on its bound: %s" % nav["raw"])
        print("[T66-orbit] the bound: pitch %r, the drag past it reads clamp=%r clamped=%r, and the camera matrix"
              " after it is %s"
              % (again["pitch"], again["clamp"], again["clamped"], again["assembly"]))
        self.assert_camera_changed(self.proc, self.PITCH_TO_THE_BOUND_AGAIN + 1, self.PITCH_TO_THE_BOUND + 1,
                                   changed=False)
        for index in (self.PITCH_TO_THE_BOUND, self.PITCH_TO_THE_BOUND_AGAIN):
            pixel = pixel_ofs(self.proc)[index + 1]
            forward = camera_frame(pixel)[2]
            self.assertGreater(forward[1], -0.999,
                               msg="the camera looked straight up or down (forward.y = %r) after op %d: the bound has"
                                   " to keep it from flipping over\n%s" % (forward[1], index, pixel["raw"]))

    def test_pan_moves_the_pivot_and_keeps_the_angles(self):
        before = navs(self.proc)[self.AT["orbit"]]
        step, nav = self.assert_view_navigation_invariant(
            self.proc, self.AT["pan"], gesture="pan", active=True, source="editor-camera", cameras_matched=True,
            cameras_differ_from_session=True)
        self.assertNotEqual(nav["pivot"], before["pivot"],
                            "after the pan not one number of the pivot moved: %s" % nav["raw"])
        self.assertAlmostEqual(float(nav["yaw"]), float(before["yaw"]), delta=1e-6, msg=nav["raw"])
        self.assertAlmostEqual(float(nav["pitch"]), float(before["pitch"]), delta=1e-6, msg=nav["raw"])
        self.assertAlmostEqual(float(nav["distance"]), float(before["distance"]), delta=1e-6, msg=nav["raw"])
        self.assert_camera_changed(self.proc, self.AT["pan"], self.AT["orbit"], changed=True)
        self.assertEqual(physics(self.proc)[self.AT["pan"]]["pose"], physics(self.proc)[self.AT["orbit"]]["pose"],
                         self.blob)

    def test_pan_moves_the_projected_pixel_by_exactly_the_mouse_delta(self):
        ops = FIXTURE + [call("pixel_of", bone=1), call("move_camera", gesture="pan", dx=30.0, dy=-10.0),
                         call("pixel_of", bone=1)]
        proc = run_probe(*ops)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        first = pixel_ofs(proc)[OPENED]
        second = pixel_ofs(proc)[OPENED + 2]
        self.assertEqual(first["ok"], "1", first["raw"])
        self.assertEqual(second["ok"], "1", second["raw"])
        dx = float(second["px"]) - float(first["px"])
        dy = float(second["py"]) - float(first["py"])
        self.assertAlmostEqual(dx, 30.0, delta=0.5,
                              msg="after panning 30 pixels, the pixel that bone projects to moved only %.3f pixels:\n%s\n%s"
                                  % (dx, first["raw"], second["raw"]))
        self.assertAlmostEqual(dy, -10.0, delta=0.5,
                              msg="after panning -10 pixels, the pixel that bone projects to moved only %.3f pixels:\n%s\n%s"
                                  % (dy, first["raw"], second["raw"]))

    def test_zoom_changes_only_the_distance(self):
        before = navs(self.proc)[self.AT["pan"]]
        step, nav = self.assert_view_navigation_invariant(
            self.proc, self.AT["zoom"], gesture="zoom", active=True, source="editor-camera", cameras_matched=True,
            cameras_differ_from_session=True, clamped=False)
        expected = float(before["distance"]) / (ZOOM_STEP_RATIO ** 3)
        self.assertAlmostEqual(float(nav["distance"]), expected, delta=1e-4,
                              msg="after zoom:3 the distance is not distance/1.2^3:\n%s" % nav["raw"])
        self.assertGreater(float(nav["distance"]), 0.0, nav["raw"])
        self.assertEqual(nav["pivot"], before["pivot"], nav["raw"])
        self.assertAlmostEqual(float(nav["yaw"]), float(before["yaw"]), delta=1e-6, msg=nav["raw"])
        self.assert_camera_changed(self.proc, self.AT["zoom"], self.AT["pan"], changed=True)
        self.assertEqual(physics(self.proc)[self.AT["zoom"]]["pose"], physics(self.proc)[self.AT["pan"]]["pose"],
                         self.blob)

    def test_align_camera_goes_back_to_the_session_camera_byte_for_byte(self):
        before = navs(self.proc)[OPENED - 1]
        after = navs(self.proc)[self.AT["zoom"]]
        step, nav = self.assert_view_navigation_invariant(
            self.proc, self.AT["align"], gesture="align", active=False, cameras_matched=True)
        self.assertNotEqual(before["assembly"], after["assembly"], self.blob)
        self.assertEqual(nav["assembly"], before["assembly"],
                         "after 'align to the session camera' the camera matrix is **not** identical to the one before navigation:\n%s\n%s"
                         % (before["raw"], nav["raw"]))
        self.assertEqual(nav["source"], nav["session_source"], nav["raw"])
        seeded = pixel_ofs(self.proc)[self.AT["pixel_after_align"]]
        self.assertEqual(seeded["ok"], "1", seeded["raw"])
        self.assertEqual(numbers(nav["pivot"]), numbers(seeded["look_at"]),
                         "after the alignment the pivot was not seeded with the session camera's look-at point:\n%s\n%s" % (nav["raw"], seeded["raw"]))
        for name in ("orbit", "pan", "zoom", "align"):
            index = self.AT[name]
            self.assertEqual(navs(self.proc)[index]["session"], before["session"],
                             "the session camera (the export-contract end of it) was polluted by the editor camera:\n%s"
                             % navs(self.proc)[index]["raw"])

    def test_zoom_hits_the_limits_by_name_and_never_crosses_them(self):
        """三条撞界的放大缩小判它们自己的格（名字、距离、被谁停住），之后点名一条 flush 判控件跟上了。

        撞界那三步的 widget_camera 不判：一条手势不交画面，那一格由常驻拍那一口钟决定（见模块头）。"""
        ops = FIXTURE + [call("move_camera", gesture="zoom", steps=100),
                         call("move_camera", gesture="zoom", steps=-100),
                         call("move_camera", gesture="zoom", steps=100),
                         call("flush")]
        proc = run_probe(*ops)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        near = self.assert_view_navigation_invariant(proc, OPENED, gesture="zoom", clamped=True,
                                                    clamp="distance-near", distance=MIN_DISTANCE)[1]
        self.assertIn("at the limit", steps(proc)[OPENED]["message"], steps(proc)[OPENED]["raw"])
        far = self.assert_view_navigation_invariant(proc, OPENED + 1, gesture="zoom", clamped=True,
                                                    clamp="distance-far", distance=MAX_DISTANCE)[1]
        self.assertIn("at the limit", steps(proc)[OPENED + 1]["message"], steps(proc)[OPENED + 1]["raw"])
        again = self.assert_view_navigation_invariant(proc, OPENED + 2, gesture="zoom", clamped=True,
                                                     clamp="distance-near", distance=MIN_DISTANCE)[1]
        self.assertGreater(float(near["distance"]), 0.0, near["raw"])
        self.assertEqual(again["distance"], near["distance"], again["raw"])
        self.assert_camera_changed(proc, OPENED + 2, OPENED, changed=False)
        #   点名之后的那一张：控件手里那一张的相机就是被界停住的那一架，而不是开场那一架。
        caught_up = self.assert_the_widget_caught_up(proc, OPENED + 3)
        self.assertEqual(caught_up["widget_camera"], near["assembly"], caught_up["raw"])
        self.assert_camera_changed(proc, OPENED + 3, OPENED - 1, changed=True)


class OneCameraTest(ProbeCase):
    @classmethod
    def setUpClass(cls):
        cls.prelude = FIXTURE + [call("move_camera", gesture="orbit", dx=60.0, dy=30.0),
                                 call("move_camera", gesture="pan", dx=20.0, dy=10.0),
                                 call("pixel_of", bone=PICK_BONE)]
        cls.first = run_probe(*cls.prelude)
        cls.blob = text_of(cls.first)
        if cls.first.returncode != 0:
            raise AssertionError("the probe went red on the run that took the bone projection pixel:\n%s" % cls.blob)
        pixel = pixel_ofs(cls.first)[OPENED + 2]
        cls.pixel = (int(round(float(pixel["px"]))), int(round(float(pixel["py"]))))
        cls.size = (int(pixel["width"]), int(pixel["height"]))
        cls.ops = cls.prelude + [call("pick", x=cls.pixel[0], y=cls.pixel[1])]
        cls.proc = run_probe(*cls.ops)
        cls.blob = text_of(cls.proc)

    def test_the_assembly_camera_and_the_picking_camera_are_one_and_the_same(self):
        for index in range(1, len(self.ops)):
            nav = self.assert_view_navigation_invariant(self.proc, index, cameras_matched=True)[1]
            if index >= OPENED:
                self.assertEqual(nav["source"], "editor-camera", nav["raw"])
        nav = navs(self.proc)[OPENED + 2]
        self.assertNotEqual(nav["assembly"], nav["session"],
                            "the editor camera is not the one that wins (assembly == session) => this criterion would run vacuously: %s" % nav["raw"])

    def test_the_known_bone_is_picked_at_the_pixel_it_projects_to(self):
        step, nav = self.assert_view_navigation_invariant(
            self.proc, OPENED + 3, cameras_matched=True, cameras_differ_from_session=True)
        self.assertEqual(step["command"], "pick", step["raw"])
        selected = step["state"].split("selected_bone=")[1].split(" ")[0]
        selected_name = step["state"].split("selected_name=")[1].split(" ")[0]
        self.assertEqual(selected, str(PICK_BONE),
                         "picking at the pixel bone #%d '%s' **projects to**, %s, hit #%s %s — "
                         "the camera used for picking is not the one used for assembly (the two cameras drifted apart after navigation):\n%s\n%s"
                         % (PICK_BONE, PICK_BONE_NAME, self.pixel, selected, selected_name,
                            nav["raw"], step["raw"]))
        self.assertIn(PICK_BONE_NAME, step["message"], step["raw"])
        self.assertIn("bones / hit", step["message"], step["raw"])
        width, height = self.size
        self.assertTrue(0 <= self.pixel[0] < width and 0 <= self.pixel[1] < height,
                        "the pixel this criterion uses, %r, is not inside the %dx%d viewport — it is not 'the point that is visible'"
                        % (self.pixel, width, height))

    def test_the_pixel_comes_from_the_projection_and_can_be_recomputed(self):
        pixel = pixel_ofs(self.first)[OPENED + 2]
        view = [float(x) for x in pixel["view"].split(",")]
        projection = [float(x) for x in pixel["projection"].split(",")]
        world = numbers(pixel["world"])
        self.assertEqual(len(view), 16, pixel["raw"])
        self.assertEqual(len(projection), 16, pixel["raw"])
        width, height = int(pixel["width"]), int(pixel["height"])
        def transform(m, p):
            return tuple(m[r * 4 + 0] * p[0] + m[r * 4 + 1] * p[1] + m[r * 4 + 2] * p[2] + m[r * 4 + 3]
                         for r in range(3))
        camera = transform(view, world)
        p00, p11, p15 = projection[0], projection[5], projection[15]
        if p15 != 0.0:
            ndc_x, ndc_y = p00 * camera[0], p11 * camera[1]
        else:
            ndc_x, ndc_y = p00 * camera[0] / camera[2], p11 * camera[1] / camera[2]
        px = (ndc_x + 1.0) * 0.5 * width
        py = (1.0 - ndc_y) * 0.5 * height
        self.assertAlmostEqual(px, float(pixel["px"]), delta=0.01, msg=pixel["raw"])
        self.assertAlmostEqual(py, float(pixel["py"]), delta=0.01, msg=pixel["raw"])
        self.assertAlmostEqual(float(pixel["lx"]), width / 2.0, delta=0.5, msg=pixel["raw"])
        self.assertAlmostEqual(float(pixel["ly"]), height / 2.0, delta=0.5, msg=pixel["raw"])


class OrbitKeepsThePivotCentredTest(ProbeCase):
    @classmethod
    def setUpClass(cls):
        cls.ops = FIXTURE + [call("pixel_of", bone=1),
                             call("move_camera", gesture="orbit", dx=0.0, dy=60.0),
                             call("pixel_of", bone=1)]
        cls.proc = run_probe(*cls.ops)
        cls.blob = text_of(cls.proc)

    def test_the_probe_is_green(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)

    def test_the_pivot_stays_centred_and_the_bone_moves(self):
        before = pixel_ofs(self.proc)[OPENED]
        after = pixel_ofs(self.proc)[OPENED + 2]
        for pixel in (before, after):
            width, height = int(pixel["width"]), int(pixel["height"])
            self.assertAlmostEqual(float(pixel["lx"]), width / 2.0, delta=0.5, msg=pixel["raw"])
            self.assertAlmostEqual(float(pixel["ly"]), height / 2.0, delta=0.5, msg=pixel["raw"])
        moved = abs(float(after["px"]) - float(before["px"])) + abs(float(after["py"]) - float(before["py"]))
        self.assertGreater(moved, 5.0,
                           "after turning 80 pixels around the pivot, the projected pixel of that bone barely moved (%.3f pixels) — "
                           "this is not an orbit:\n%s\n%s" % (moved, before["raw"], after["raw"]))
        self.assertEqual(navs(self.proc)[OPENED]["session"], navs(self.proc)[OPENED - 1]["session"], self.blob)


class LeftButtonIsNotNavigationTest(ProbeCase):
    @classmethod
    def setUpClass(cls):
        cls.ops = FIXTURE + [call("view_mouse", phase="press", button="middle", x=300, y=250),
                             call("view_mouse", phase="move", x=400, y=300),
                             call("view_mouse", phase="release", button="middle"),
                             call("view_mouse", phase="press", button="left", x=300, y=250)]
        cls.proc = run_probe(*cls.ops)
        cls.blob = text_of(cls.proc)

    def test_the_middle_button_is_navigation_and_it_really_turns_the_camera(self):
        press = self.assert_view_navigation_invariant(
            self.proc, OPENED, gesture="orbit", phase="press", button="middle", active=True,
            source="editor-camera", nav_events=1, handled=1, fell_through=0)[1]
        moved = self.assert_view_navigation_invariant(
            self.proc, OPENED + 1, gesture="orbit", phase="drag", button="middle", nav_events=1, handled=1,
            fell_through=0)[1]
        released = self.assert_view_navigation_invariant(
            self.proc, OPENED + 2, gesture="orbit", phase="release", button="middle", nav_events=1, handled=1,
            fell_through=0)[1]
        self.assert_camera_changed(self.proc, OPENED + 1, OPENED, changed=True)
        self.assert_camera_changed(self.proc, OPENED + 2, OPENED + 1, changed=False)
        self.assertNotEqual(moved["assembly"], press["assembly"], moved["raw"])
        self.assertEqual(released["distance"], moved["distance"], released["raw"])

    def test_the_left_button_is_not_orbit(self):
        step, nav = self.assert_view_navigation_invariant(
            self.proc, OPENED + 3, gesture="select", phase="press", button="left", nav_events=1, handled=0,
            fell_through=1, cameras_matched=True)
        self.assertIn("is NOT navigation", step["message"], step["raw"])
        self.assertIn("left button", step["message"], step["raw"])
        self.assert_camera_changed(self.proc, OPENED + 3, OPENED + 2, changed=False)
        self.assertEqual(nav["active"], "1",
                         "the left button **switched the editor camera off** (it must not change anything): %s" % nav["raw"])

    def test_a_plain_wheel_event_is_navigation_too(self):
        proc = run_probe(*(FIXTURE + [call("view_mouse", phase="wheel", steps=2, x=359, y=332)]))
        self.assertEqual(proc.returncode, 0, text_of(proc))
        step, nav = self.assert_view_navigation_invariant(
            proc, OPENED, gesture="zoom", phase="wheel", button="other", nav_events=1, handled=1,
            fell_through=0, distance=None)
        self.assertAlmostEqual(float(nav["distance"]),
                               float(navs(proc)[OPENED - 1]["distance"]) / (ZOOM_STEP_RATIO ** 2),
                               delta=1e-4, msg=nav["raw"])
        self.assertIn("wheel", step["message"], step["raw"])

    def test_shift_middle_is_pan(self):
        proc = run_probe(*(FIXTURE + [call("view_mouse", phase="press", button="middle", shift="on", x=300, y=250),
                                      call("view_mouse", phase="move", x=420, y=280),
                                      call("view_mouse", phase="release", button="middle")]))
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assert_view_navigation_invariant(proc, OPENED, gesture="pan", phase="press", button="middle",
                                              handled=1)[1]
        moved = self.assert_view_navigation_invariant(proc, OPENED + 1, gesture="pan", phase="drag",
                                                     handled=1)[1]
        self.assertNotEqual(moved["pivot"], navs(proc)[OPENED]["pivot"], moved["raw"])
        self.assert_camera_changed(proc, OPENED + 1, OPENED, changed=True)


class NavigationIsNotAnEditTest(ProbeCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.plain = tmp_path("no-navigation.project.json")
        cls.navigated = tmp_path("with-navigation.project.json")
        for path in (cls.plain, cls.navigated):
            _rm(path)
        cls.before = run_probe(*(FIXTURE + [call("save_project", path=_rel(cls.plain))]))
        cls.after = run_probe(*(FIXTURE + [call("move_camera", gesture="orbit", dx=40.0, dy=-20.0),
                                          call("move_camera", gesture="pan", dx=12.0, dy=7.0),
                                          call("move_camera", gesture="zoom", steps=2),
                                          call("move_camera", gesture="align"),
                                          call("move_camera", gesture="orbit", dx=5.0, dy=5.0),
                                          call("save_project", path=_rel(cls.navigated))]))
        cls.blob = text_of(cls.after)

    def test_the_project_file_is_byte_identical_with_and_without_navigation(self):
        self.assertTrue(os.path.isfile(self.plain), text_of(self.before))
        self.assertTrue(os.path.isfile(self.navigated), self.blob)
        self.assertEqual(sha256_of(self.plain), sha256_of(self.navigated),
                         "the project file saved after navigating is **not** the same as the one saved without navigating — "
                         "the editor camera got into the project file (it is 'a way of looking', it must not get in):\n%s\n%s"
                         % (self.plain, self.navigated))

    def test_the_undo_stack_and_the_edit_digest_never_move(self):
        digest = navs(self.before)[OPENED - 1]["digest"]
        self.assertNotEqual(digest, "-", navs(self.before)[OPENED - 1]["raw"])
        #   开场留下的条数由产品自己报（见 FIXTURE），这里判的是导航一格都没让它动。
        stack = (navs(self.before)[OPENED - 1]["undo_depth"], navs(self.before)[OPENED - 1]["undo_cursor"])
        for index in range(OPENED - 1, OPENED + 4):
            nav = self.assert_view_navigation_invariant(self.after, index, digest=digest)[1]
            self.assertEqual((nav["undo_depth"], nav["undo_cursor"]), stack,
                             "navigating moved the undo stack: %s" % nav["raw"])

    def test_a_new_session_starts_on_the_session_camera_again(self):
        proc = run_probe(*(FIXTURE + [call("move_camera", gesture="orbit", dx=40.0, dy=-20.0),
                                      call("trigger_action", action="mmdm_action_new_project")]
                           + FIXTURE))
        self.assertEqual(proc.returncode, 0, text_of(proc))
        relaid = 2 * len(FIXTURE) + 1
        self.assertEqual(navs(proc)[OPENED]["active"], "1", navs(proc)[OPENED]["raw"])
        self.assertEqual(navs(proc)[relaid]["active"], "0", navs(proc)[relaid]["raw"])
        self.assertEqual(navs(proc)[relaid]["source"], navs(proc)[relaid]["session_source"],
                         navs(proc)[relaid]["raw"])


class FailurePathTest(ProbeCase):
    #   空工程里相机那一条边：它转得动。
    EMPTY_BEFORE, EMPTY_AFTER = "empty-project-before.project.json", "empty-project-after.project.json"

    def test_a_camera_gesture_on_an_empty_project_is_a_real_command(self):
        """本意（旧次序）：没有会话时一条相机手势要按名拒绝，而不是悄悄当没发生 —— 相机是会话上的一条算子。
        今天空工程里相机转得动（相机属于会话，不属于某一份模型），于是同一件坏事的另一半：
        这一下必须是一条真命令 —— 编辑器相机真的转了，会话相机与它编出来的相机键一个字节没动，
        它不是一次编辑（撤销栈、脏标记、编辑摘要都不动）。

        票 13 改形：原来这里读的是 cameras_matched=0（空工程没有拾取会话，装配与拾取两格都是空的）。
        0 份模型的会话也有拾取会话之后，空工程里的装配与拾取同样出自那一对像素与那个相机，所以
        这一格反过来判 cameras_matched=1 且两格同一份（空工程不再是"两格读不到"的借口）。
        重立的条件：产品让空工程重新没有拾取会话。"""
        before, after = tmp_path(self.EMPTY_BEFORE), tmp_path(self.EMPTY_AFTER)
        for path in (before, after):
            _rm(path)
        ops = [call("save_project", path=before),
               call("move_camera", gesture="orbit", dx=10.0, dy=0.0),
               call("move_camera", gesture="pan", dx=10.0, dy=0.0),
               call("move_camera", gesture="zoom", steps=2),
               call("move_camera", gesture="align"),
               call("save_project", path=after)]
        proc = run_probe(*ops)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0,
                         "a camera gesture on an empty project is a real command, not a refusal:\n%s" % blob)
        self.assertNotIn("[FAIL]", blob)

        #   起跑线：这一跑真的是空工程（会话站得住、0 份模型），否则下面读的就不是"空工程里的相机"。
        reference_step = steps(proc)[0]
        self.assertIn("has_session=1", reference_step["state"], reference_step["raw"])
        self.assertIn("instances=0", reference_step["state"], reference_step["raw"])
        reference = navs(proc)[0]
        self.assertEqual(reference["has_session"], "1", reference["raw"])
        self.assertEqual(reference["active"], "0",
                         "the empty project starts on the session camera: %s" % reference["raw"])
        self.assertNotEqual(reference["session"], "-", reference["raw"])

        moved = []
        for index, gesture in ((1, "orbit"), (2, "pan"), (3, "zoom")):
            step, nav = self.assert_view_navigation_invariant(
                proc, index, gesture=gesture, active=True, source="editor-camera",
                cameras_matched=True, digest=reference["digest"])
            self.assertEqual(nav["session"], reference["session"],
                             "the %s moved the SESSION camera (its matrix is not the one the empty project"
                             " started with): %s" % (gesture, nav["raw"]))
            self.assertNotEqual(nav["assembly"], reference["assembly"],
                                "the %s did not move the editor camera by a single byte: %s"
                                % (gesture, nav["raw"]))
            self.assertIn("dirty=0", step["state"],
                          "a camera gesture is not an edit, yet it moved the save point: %s" % step["raw"])
            moved.append(nav["assembly"])
        self.assertEqual(len(set(moved)), len(moved),
                         "two of the three gestures left the editor camera on the very same matrix: %r" % moved)

        #   对齐会话相机那一条把编辑器相机交还回去，所以它读的是会话相机那一侧。
        step, nav = self.assert_view_navigation_invariant(
            proc, 4, gesture="align", active=False, cameras_matched=True, digest=reference["digest"])
        self.assertEqual(nav["source"], nav["session_source"], nav["raw"])
        self.assertEqual(nav["assembly"], reference["assembly"],
                         "after aligning, the editor camera is not the session camera the empty project"
                         " started with: %s" % nav["raw"])
        self.assertEqual(nav["session"], reference["session"], nav["raw"])
        self.assertIn("dirty=0", step["state"], step["raw"])

        #   会话相机那一侧的证据落在盘上：两次存盘之间只发生了这四次手势，两份工程逐字节相同。
        for path in (before, after):
            self.assertTrue(os.path.isfile(path), "the project was not written to %s:\n%s" % (path, blob))
        with open(before, "rb") as handle:
            written_before = handle.read()
        with open(after, "rb") as handle:
            written_after = handle.read()
        self.assertTrue(written_before, "the empty project saved zero bytes")
        self.assertEqual(written_before, written_after,
                         "four camera gestures changed the project file (%d bytes vs %d): a gesture is not"
                         " part of the data" % (len(written_before), len(written_after)))

    def test_a_drag_without_a_press_is_refused_by_name(self):
        proc = run_probe(*(FIXTURE + [call("view_mouse", phase="move", x=400, y=300)]))
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assertIn("drag:middle", blob, blob)
        nav = navs(proc)[OPENED]
        self.assertIsNotNone(nav, blob)
        self.assertEqual(nav["assembly"], navs(proc)[OPENED - 1]["assembly"],
                         "a refused move nevertheless changed the camera: %s" % nav["raw"])


class RealWindowTest(ProbeCase):
    #   真鼠标事件那几下都不交画面（一次事件里头没有地方点名 flush），所以每一次事件之后点名一条：
    #   事件那一步判它自己的格（"事件真的到了控件"），紧随其后的 flush 那一步判"控件手里那一张就是会话
    #   此刻这一版"。事件那一步的 widget_camera 不判：那一格由常驻拍那一口钟决定（见模块头）。
    _STEPS = (
        ("declare", call("set_preview", name="export"), True),
        ("press", call("view_mouse", phase="press", button="middle", x=320, y=260), True),
        ("move", call("view_mouse", phase="move", x=430, y=290), True),
        ("release", call("view_mouse", phase="release", button="middle"), True),
        ("wheel", call("view_mouse", phase="wheel", steps=3, x=400, y=330), True),
        ("left_press", call("view_mouse", phase="press", button="left", x=320, y=260), True),
    )
    @classmethod
    def setUpClass(cls):
        cls.out = tmp_path("navigation-frame.png")
        _rm(cls.out)
        # 实时预览下世界每拍交给窗口，这一串 op 会稳定红；声明要排在装载之后（每次装载把那格翻回缺省）
        #   这一格原先借控制台跑一段 Python（方言里没有 set_preview 这个动词）；它本身就是一条算子。
        door = tuple(("door_%d" % index, line, False) for index, line in enumerate(FIXTURE))
        cls.ops, cls.AT = the_steps(door + cls._STEPS)
        cls.proc = run_probe(*cls.ops, platform="windows", shot=cls.out)
        cls.blob = text_of(cls.proc)
        if cls.proc.returncode != 0:
            raise AssertionError("the real-window run did not run (rc=%d):\n%s"
                                 % (cls.proc.returncode, cls.blob[-4000:]))
        cls.OPEN_MOTION = OPENED - 1
        cls.DECLARE = cls.AT["declare"]
        cls.PRESS = cls.AT["press"]
        cls.MOVE = cls.AT["move"]
        cls.RELEASE = cls.AT["release"]
        cls.WHEEL = cls.AT["wheel"]
        cls.LEFT_PRESS = cls.AT["left_press"]
        cls.opened_picture = navs(cls.proc)[cls.AT["declare_picture"]]["widget_camera"]

    def test_the_real_window_python_entry_is_green_and_it_is_a_real_window(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)
        info = probe_info(self.proc)
        self.assertIsNotNone(info, self.blob)
        self.assertEqual(info["platform"], "windows", info)
        backend = gui_viewport_backend(self.proc)
        self.assertIsNotNone(backend, "the real window printed no '[OK] gui viewport:' line that carries a"
                                      " backend cell:\n%s" % self.blob)
        self.assertEqual(backend["backend"], "D3D11",
                         "this arm asks the d3d11 backend and the viewport came up on backend=%s (another"
                         " backend drew these pixels): %s" % (backend["backend"], backend["raw"]))

    def test_the_real_mouse_events_really_reach_the_widget(self):
        """每一下真鼠标事件都到了控件，而它之后点名的那条 flush 交下去的是这一次手势的那一张。

        两件事分开判：事件那几步判它们自己的格（手势、相位、按钮、吃掉了几个事件、有几下没送到）；紧随其后的
        那一条 flush 判"控件手里那一张就是会话此刻这一版"。哪一步动了相机由装配那一格说清 —— 中间键按下与
        松开一格不动，拖那一格才转；滚轮转；左键按下不转。事件那几步的 widget_camera 一格不判：一次事件里头
        没有地方点名 flush，而常驻拍那一口钟在探针跑事件循环时照走，它换批是它的日程，不是这一下事件的事。"""
        self.assertIn("ledger=real", self.blob, self.blob)
        press = self.assert_view_navigation_invariant(
            self.proc, self.PRESS, gesture="orbit", phase="press", button="middle", handled=1,
            delivery_failures="0", cameras_matched=True)[1]
        moved = self.assert_view_navigation_invariant(
            self.proc, self.MOVE, gesture="orbit", phase="drag", button="middle", handled=1,
            delivery_failures="0", cameras_matched=True)[1]
        self.assert_view_navigation_invariant(self.proc, self.RELEASE, gesture="orbit", phase="release",
                                             handled=1, delivery_failures="0")
        wheeled = self.assert_view_navigation_invariant(self.proc, self.WHEEL, gesture="zoom", phase="wheel",
                                                      handled=1, delivery_failures="0", cameras_matched=True)[1]
        left = self.assert_view_navigation_invariant(self.proc, self.LEFT_PRESS, gesture="select", phase="press",
                                                   button="left", handled=0, fell_through=1)[1]
        self.assertEqual(press["assembly"], navs(self.proc)[self.DECLARE]["assembly"],
                         "a middle press alone turned the camera: %s" % press["raw"])
        self.assertNotEqual(press["assembly"], moved["assembly"], moved["raw"])
        self.assertNotEqual(moved["assembly"], wheeled["assembly"], wheeled["raw"])
        self.assertEqual(wheeled["assembly"], left["assembly"], left["raw"])
        self.assertEqual(navs(self.proc)[self.PRESS]["session_source"], navs(self.proc)[self.DECLARE]["source"],
                         navs(self.proc)[self.PRESS]["raw"])
        #   每一次事件之后点名的那一条：控件手里那一张就是会话此刻这一版（画面跟上了这一次手势）。
        after = {}
        for name in ("press", "move", "release", "wheel", "left_press"):
            after[name] = self.assert_the_widget_caught_up(self.proc, self.AT[name + "_picture"])
        self.assertEqual(after["press"]["widget_camera"], self.opened_picture,
                         "a middle press alone moved the picture: %s" % after["press"]["raw"])
        self.assertNotEqual(after["move"]["widget_camera"], after["press"]["widget_camera"],
                            "the drag left the picture where the press put it: %s" % after["move"]["raw"])
        self.assertEqual(after["release"]["widget_camera"], after["move"]["widget_camera"],
                         "the release moved the picture of its own (it only ends the drag): %s"
                            % after["release"]["raw"])
        self.assertNotEqual(after["wheel"]["widget_camera"], after["release"]["widget_camera"],
                            "the wheel left the picture where the drag put it: %s" % after["wheel"]["raw"])
        self.assertEqual(after["left_press"]["widget_camera"], after["wheel"]["widget_camera"],
                         "a left press is not navigation, yet it changed the picture: %s"
                         % after["left_press"]["raw"])
        print("[T66-window] pictures named after the events: %r"
              % ({name: nav["widget_camera"][:8] for name, nav in after.items()},))

    def test_the_shot_is_written_and_the_report_matches_the_file(self):
        fields = shot_line_of(self.proc)
        self.assertIsNotNone(fields, "there is no [OK] gui screenshot: ... line:\n%s" % self.blob)
        self.assertIn("[SHOT] --shot", self.blob, self.blob)
        self.assertTrue(os.path.isfile(self.out), "the PNG did not land on disk:\n%s" % self.blob)
        self.assertEqual(int(fields["bytes"]), os.path.getsize(self.out), fields)
        self.assertEqual(fields["sha256"], sha256_of(self.out), fields)
        width, height, _depth, _color = png_ihdr(self.out)
        self.assertEqual((width, height), (int(fields["width"]), int(fields["height"])), fields)
        self.assertEqual(fields["platform"], "windows", fields)
        self.assertGreater(int(fields["colors"]), 1, fields)
        self.assertEqual(fields["nonblank"], "true", fields)
        tracked = subprocess.run(["git", "ls-files", "--error-unmatch",
                                  os.path.relpath(self.out, ROOT)],
                                 capture_output=True, text=True, encoding="utf-8", cwd=ROOT)
        self.assertNotEqual(tracked.returncode, 0,
                            "the artifact is tracked by git after all (then it is the baseline): %s" % self.out)


def _rel(path):
    try:
        return os.path.relpath(path, ROOT)
    except ValueError:
        return path


if __name__ == "__main__":
    unittest.main(verbosity=2)
