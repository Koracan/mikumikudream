#!/usr/bin/env python3
"""窗口输入对账。

原来 shot-without-script 那条还判拒绝里没有旧 --op，是旧物已删；
今天只判拒绝点名 python / --script 且不落文件。重新立旧输入缺席的判据：产品把入口参数表作为一格读数。

票 05 削过：原来这里钉的是3 条英文句子断言（例如「no session yet」）；措辞不是产品面（PHILOSOPHY「判据只判事实」、test-disciplines §7/§8），删了的那一半，退出码与答案里的格子留下；产品若把这句话变成答案里的 code 格或标记，理由那一半可以重新立。
削过（票 11）：原来还判每次跑都要绿、视口不是 1280x800 这两个前提，new_project 之后的三处控件（时间轴那一条两向判过）、真窗口那一臂的 platform 前提（截图那一条判 platform）、截图不是基线（判的是本仓自己的落点）、零视口截图（注入缝那一臂已判）、没有 --shot 值、菜单 15/15 与四个菜单名（14 个模块各判一遍，跨模块重复）。重新立：那条事实只在这条入口上存在。
票 07 削过：`accounting_line_problems` 与 `account_line_of_a_step` 那一条（对着产品自己的 `a_reading` 判，产品同一份判词已经当场拒绝）以及"这一行落在会话账还是前台记录"。留下的是一句契约数：一次调用恰好一行账。重新立的条件：产品自报这一行落在哪一侧。
票 13 削过：`assert_window_input_invariant` 的 `words` needle（拒绝里那几句话）—— 措辞不是产品面，拒绝的退出码、`ok`/`status` 与被点名的具名格留下。重新立的条件：结论把成因做成答案里的一格。
票 14（文本 / i18n）：new_project 之后那句 pose 行 needle（no session yet）改成同一跑内对账：[PROPS] 自报的
pose_line 必须等于 i18n 报告里面板渲染出来的 properties_pose 那一格。重新立的条件：产品给 pose 行一格 code。
改形（票 16）：原来判"空工程的 --shot 按名拒绝且不落文件"，理由是"一张空场景的图不算产品"。0 份模型的会话就是
一份会话，那张图是真的，所以这一臂改成判它落得下（自报的字节/摘要/宽高与盘上那一份对得上），像素仍然不判。
"""
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import json
import os
import re
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _extra in (HERE, TOOLS):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

import hashing  # noqa: E402
from test_13_gui_shell import gui_environment  # noqa: E402
from door_support import door_calls  # noqa: E402
from api_json_support import entry_page_text  # noqa: E402

import tmp_root

FIXTURE_MODEL = "assets/fixtures/single-joint-pendulum.pmx"
FIXTURE_MOTION = "assets/fixtures/single-joint-pendulum.vmd"
BONE_PIVOT = 1

PICK_MODEL = "assets/fixtures/pendulum-free.pmx"
PICK_MOTION = "assets/fixtures/pendulum-free.vmd"
PICK_BONE = 1
PICK_BONE_NAME = "支点"
# 这份样机里唯一那根物理骨骼：它挂在一个「物理演算 + 骨位置合わせ」的刚体上，于是视口不画它也不点它。
FILTERED_BONE = 2
OTHER_BONE_NAME = "棒"

TMP = tmp_root.tmp_dir("t64-window-input-parity")

INJECTIONS = ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_TIMELINE_SHRINK_LAST_FRAME",
              "MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE",
              "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS", "MMDM_RESTORE_BYPASS",
              "MMDM_TAKEOVER_BYPASS", "MMDM_VIEWPORT_CORRUPT_VERTEX", "MMDM_RHI_BACKEND",
              "MMDM_WINDOW_NO_FRAME_CACHE", "MMDM_WINDOW_ZERO_VIEWPORT")

# [STEP] 里那一格是"这一次输入怎么写的"：--op 那条路交一个动词串，脚本那条路交算子名加参数（可能带空格）。
STEP = re.compile(
    r"^\[STEP\] window op (?P<index>[0-9]+) (?P<op>.+?) ok=(?P<ok>[01]) status=(?P<status>[^ ]+) "
    r"action=(?P<action>[^ ]+) command=(?P<command>[^ ]+) account_delta=(?P<account_delta>-?[0-9]+) "
    r"account_lines=(?P<account_lines>[0-9]+) record_delta=(?P<record_delta>-?[0-9]+) "
    r"record_lines=(?P<record_lines>[0-9]+) upload=(?P<upload>[^ ]+) viewport=(?P<viewport>[^ ]+) "
    r"upload_vertices=(?P<upload_vertices>[0-9]+) upload_indices=(?P<upload_indices>[0-9]+) "
    r"upload_frame=(?P<upload_frame>-?[0-9]+) state=(?P<state>.*?) "
    r"upload_error=(?P<upload_error>.*?) message=(?P<message>.*)$")
PIXELS = re.compile(
    r"^\[PIXELS\] window op (?P<index>[0-9]+) widget=(?P<widget_w>[0-9]+)x(?P<widget_h>[0-9]+) "
    r"assembly=(?P<assembly_w>[0-9]+)x(?P<assembly_h>[0-9]+) "
    r"picking=(?P<picking_w>[0-9]+)x(?P<picking_h>[0-9]+) matched=(?P<matched>[01]) "
    r"assembly_aspect=(?P<assembly_aspect>[^ ]+) picking_aspect=(?P<picking_aspect>[^ ]+)$")
TIME_VIEW = re.compile(
    r"^\[TIME-VIEW\] window op (?P<index>[0-9]+) cursor=(?P<cursor>-?[0-9]+) frame=(?P<frame>-?[0-9]+) "
    r"session_frame=(?P<session_frame>-?[0-9]+) matched=(?P<matched>[01]) start=(?P<start>-?[0-9]+) "
    r"end=(?P<end>-?[0-9]+) load_end=(?P<load_end>-?[0-9]+) playing=(?P<playing>[01]) "
    r"has_session=(?P<has_session>[01]) rows=(?P<rows>[0-9]+) zoom=(?P<zoom>[0-9]+) "
    r"scroll=(?P<scroll>-?[0-9]+) filter_all=(?P<filter_all>[01]) line_x=(?P<line_x>-?[0-9]+) "
    r"cache=(?P<cache>[^ ]+) error=(?P<error>.*)$")
TIME_VIEW_LIVE = re.compile(
    r"^\[TIME-VIEW-LIVE\] window op (?P<index>[0-9]+) no_session=(?P<no_session>[01]) "
    r"range_label=(?P<range_label>.*?) time_label=(?P<time_label>.*?) "
    r"data_label=(?P<data_label>.*?) cursor=(?P<cursor>-?[0-9]+) "
    r"range=(?P<range_start>-?[0-9]+)[.][.](?P<range_end>-?[0-9]+)$")
PROPS = re.compile(
    r"^\[PROPS\] window op (?P<index>[0-9]+) bone=(?P<bone>-?[0-9]+) name='(?P<name>[^']*)' "
    r"frame=(?P<frame>-?[0-9]+) has_bone=(?P<has_bone>[01]) fields=(?P<fields>[0-9]+) "
    r"matched=(?P<matched>[01]) live=\[(?P<live>[^\]]*)\] conclusion=\[(?P<conclusion>[^\]]*)\] "
    r"pose_line=(?P<pose_line>.*)$")
I18N_POSE = re.compile(r'^\[I18N\] (?P<tag>.+?) titles: .*properties_pose="(?P<pose>[^"]*)"')
STRUCTURE = re.compile(
    r"^\[STRUCTURE\] window op (?P<index>[0-9]+) rows=(?P<rows>[0-9]+) "
    r"row_model_rows=(?P<row_model_rows>[0-9]+) identities_match=(?P<identities_match>[01]) "
    r"has_selection=(?P<has_selection>[01]) selected_identity='(?P<selected_identity>[^']*)' "
    r"session_identity='(?P<session_identity>[^']*)' selection_matches=(?P<selection_matches>[01])$")
SHOT = re.compile(
    r"^\[OK\] gui screenshot: path=(?P<path>.+?) size=(?P<width>[0-9]+)x(?P<height>[0-9]+) "
    r"requested=(?P<req_w>[0-9]+)x(?P<req_h>[0-9]+) bytes=(?P<bytes>[0-9]+) sha256=(?P<sha256>[0-9a-f]{64}) "
    r"colors=(?P<colors>[0-9]+) nonblank=(?P<nonblank>true|false) scaled=(?P<scaled>[01]) "
    r"platform=(?P<platform>[^ ]+) fontdir=(?P<fontdir>.+)$")
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def call(the_operator, **params):
    """脚本里一条算子调用的实参：算子名加参数，参数照声明点名。"""
    return ", ".join(["%r" % the_operator] + ["%s=%r" % (key, value) for key, value in sorted(params.items())])


def script_file(ops):
    """同一串调用落同一份脚本：同一串调用因此仍只起一次窗口（预算那头也不动）。"""
    key = tuple(ops)
    path = SCRIPTS.get(key)
    if ops and path is None:
        if not os.path.isdir(TMP):
            os.makedirs(TMP)
        path = os.path.join(TMP, "script-%d-%02d.py" % (os.getpid(), len(SCRIPTS)))
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("import mmdm\n" + "".join("mmdm.invoke_operator(%s)\n" % op for op in ops))
        SCRIPTS[key] = path
    return path


PRODUCT_OPS = ("'save_project'", "'export_baked_vmd'", "'dump_bones'")
PRODUCT_MODES = ("--shot", "--screenshot", "--viewport-dump", "--project-save")
LAUNCHES = {}
SCRIPTS = {}


def launch_key(program, argv, env):
    knobs = tuple(sorted((name, value) for name, value in env.items()
                         if name.startswith("MMDM_")))
    return (program, tuple(argv), knobs, env.get("QT_QPA_PLATFORM"))


def reusable(argv, ops):
    if any(op.startswith(PRODUCT_OPS) for op in ops):
        return False
    return not any(arg in PRODUCT_MODES for arg in argv)


def launch(program, argv, env, ops):
    key = launch_key(program, argv, env)
    for recorded, proc in LAUNCHES.get(key, ()):
        if recorded == ops:
            return proc
    proc = subprocess.run([program, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, cwd=ROOT)
    if reusable(argv, ops):
        LAUNCHES.setdefault(key, []).append((ops, proc))
    return proc


def probe_env(platform, extra):
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = platform
    for name in INJECTIONS:
        env.pop(name, None)
    for name, value in extra.items():
        env[name] = value
    return environment.exe, env


def run_probe(*ops, **kwargs):
    platform = kwargs.pop("platform", "offscreen")
    extra = kwargs.pop("env", None) or {}
    shot = kwargs.pop("shot", None)
    profile = kwargs.pop("profile", None)
    if kwargs:
        raise TypeError("run_probe got surplus keyword arguments: %r" % (kwargs,))
    argv = ["python"]
    if profile is not None:
        argv += ["--profile", profile]
    if ops:
        argv += ["--script", script_file(ops)]
    if shot is not None:
        argv += ["--shot", shot]
    program, env = probe_env(platform, extra)
    return launch(program, argv, env, tuple(ops))


def run_cli(*argv, **kwargs):
    if kwargs:
        raise TypeError("run_cli got an unexpected keyword argument: %r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    for name in INJECTIONS:
        env.pop(name, None)
    return subprocess.run([os.path.join(ROOT, "build", "mmdm.exe"), *argv], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", env=env, cwd=ROOT)


def run_gui(*argv, **kwargs):
    platform = kwargs.pop("platform", "offscreen")
    if kwargs:
        raise TypeError("run_gui got surplus keyword arguments: %r" % (kwargs,))
    program, env = probe_env(platform, {})
    return launch(program, argv, env, ())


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


def pixels_lines(proc):
    return _line_map(proc, PIXELS)


def timelines(proc):
    return _line_map(proc, TIME_VIEW)


def timeline_live(proc):
    return _line_map(proc, TIME_VIEW_LIVE)


def props(proc):
    return _line_map(proc, PROPS)


def structures(proc):
    return _line_map(proc, STRUCTURE)


def pose_cells(proc):
    """面板那一格渲染出来的文本：i18n 报告里 properties_pose= 的值，按块名分组。"""
    cells = {}
    for line in proc.stdout.splitlines():
        match = I18N_POSE.match(line.strip())
        if match:
            cells[match.group("tag")] = match.group("pose")
    return cells


def pose_line_problems(proc, reported):
    """[PROPS] 自报的 pose_line 与面板渲染出来的那一格对账：这一格退化成界面文案时红。"""
    cells = pose_cells(proc)
    if not cells:
        return ["the probe printed no [I18N] ... properties_pose= reading: the panel cell has nothing to be"
                " compared with"]
    rendered = cells.get("window i18n after-ops") or list(cells.values())[-1]
    if rendered == reported:
        return []
    return ["[PROPS] reports pose_line=%r while the properties panel renders %r: the panel is not showing the"
            " product's own pose line" % (reported, rendered)]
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
    if chunk != b"IHDR":
        raise AssertionError("the first chunk of %s is not IHDR (%r)" % (path, chunk))
    if length != 13:
        raise AssertionError("the IHDR length of %s is not 13 (%d)" % (path, length))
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


NO_WORLD = "none"


def viewport_size_of(platform, profile=None):
    proc = run_probe(*(FIXTURE + [call("set_frame", frame=5)]), platform=platform, profile=profile)
    if proc.returncode != 0:
        raise AssertionError("the probe that measures the viewport went red:\n%s" % text_of(proc))
    boxes = re.findall(r"viewport=(\d+)x(\d+)", proc.stdout)
    if not boxes:
        raise AssertionError("the probe has no viewport=WxH on its [VIEWPORT] line:\n%s" % text_of(proc))
    width, height = boxes[-1]
    return (int(width), int(height))


def pick_pixel(platform, profile=None, bone=PICK_BONE):
    width, height = viewport_size_of(platform, profile=profile)
    dump = tmp_path("pick-pixel-%d-%dx%d.json" % (bone, width, height))
    argv = ["gizmo_dump", "--output", dump, "--model", PICK_MODEL, "--motion", PICK_MOTION]
    if profile is not None:
        argv += ["--profile", profile]
    proc = run_cli(*(argv + ["--viewport-size", "%dx%d" % (width, height),
                             "--op", "select:%d" % bone, "--op", "hit:translate:0,0"]))
    if proc.returncode != 0:
        raise AssertionError("gizmo_dump went red (no projected pixel for that bone):\n%s" % text_of(proc))
    with open(dump, encoding="utf-8") as handle:
        data = json.load(handle)
    hit = data["results"][1]["handle_hit"]
    px, py = hit["pivot_screen"]
    return (int(round(px)), int(round(py))), (width, height)


def field_map(text):
    out = {}
    for piece in text.split(","):
        if ":" not in piece:
            continue
        key, value = piece.split(":", 1)
        out[key.strip()] = value.strip()
    return out


def selected_bone_of(step):
    """[STEP] 行里那份会话状态文档的这一格："selected_bone=N"。"""
    return int((step["state"].split("selected_bone=")[1]).split(" ")[0])


def not_picked_problems(label, state):
    """点在被滤掉的那根骨自己的像素上之后：视口不许把它选上。"""
    selected = int((state.split("selected_bone=")[1]).split(" ")[0])
    if selected == FILTERED_BONE:
        return ["%s: picking on the pixel bone #%d projects to selected it (its own state reads"
                " selected_bone=%d) - the viewport has to be blind to the bones this layer leaves out"
                % (label, FILTERED_BONE, selected)]
    return []


def row_selected_problems(label, state, name=OTHER_BONE_NAME):
    """结构视图那一行仍然选得中它：过滤只进视口那条拾取。"""
    problems = []
    selected = int((state.split("selected_bone=")[1]).split(" ")[0])
    if selected != FILTERED_BONE:
        problems.append("%s: clicking the structure view's row for bone #%d selected %d instead (its own state"
                        " reads selected_bone=%d)" % (label, FILTERED_BONE, selected, selected))
    if name not in state:
        problems.append("%s: the selected bone's own name is not the one that row names (%r): %s"
                        % (label, name, state))
    return problems


#   开场那三次调用（空工程 -> 追加一份模型 -> 在它身上装动作）从 tools/door.py 取。
FIXTURE = door_calls(FIXTURE_MODEL, FIXTURE_MOTION)


class ProbeCase(unittest.TestCase):
    def assert_window_input_invariant(self, proc, index, *, ok=True, status=None,
                                      expected_pick=None, pick_pixel_used=None,
                                      timeline_matched=None, timeline_has_session=None,
                                      pixels_pair=None, pixels_matched=True, empty_project_labels=False):
        blob = text_of(proc)
        step = steps(proc).get(index)
        self.assertIsNotNone(step, "the probe printed no [STEP] line for op #%d:\n%s" % (index, blob))
        px = pixels_lines(proc).get(index)
        self.assertIsNotNone(px, "op #%d is missing its [PIXELS] line (one of the two newer evidence lines):\n%s"
                             % (index, blob))
        self.assertEqual(int(step["account_delta"]) + int(step["record_delta"]), 1,
                         "op '%s' wrote %s session-account line(s) and %s front-end-record line(s) (expected"
                         " exactly ONE line altogether) - was this one not wired to the session?:\n%s"
                         % (step["op"], step["account_delta"], step["record_delta"], step["raw"]))
        self.assertEqual(step["ok"], "1" if ok else "0", step["raw"])
        if status is not None:
            self.assertEqual(step["status"], status, step["raw"])
        if expected_pick is not None:
            selected = step["state"].split("selected_bone=")[1].split(" ")[0]
            selected_name = step["state"].split("selected_name=")[1].split(" ")[0]
            actual = int(selected)
            where = ("%d, %d" % pick_pixel_used) if pick_pixel_used is not None else "?"
            if actual != expected_pick:
                self.fail("picking on the **projected pixel** (%s) of bone #%d '%s' hit #%d %s instead - "
                          "the pixel used for picking is not the pair used for assembly (the painted image and the ray "
                          "that was clicked do not come from the same camera).\n%s\n%s"
                          % (where, expected_pick, PICK_BONE_NAME, actual, selected_name,
                             px["raw"], step["raw"]))
            self.assertIn(PICK_BONE_NAME, step["message"], step["raw"])
            self.assertIn("bones / hit", step["message"], step["raw"])
        widget = (px["widget_w"], px["widget_h"])
        assembly = (px["assembly_w"], px["assembly_h"])
        picking = (px["picking_w"], px["picking_h"])
        if pixels_matched:
            self.assertEqual(px["matched"], "1",
                             "the pixel used for assembly (%s) and the pixel used for picking (%s) are not the same pair (widget=%s): "
                             "is that constant back again?\n%s"
                             % ("x".join(assembly), "x".join(picking), "x".join(widget), px["raw"]))
            self.assertEqual(assembly, widget, px["raw"])
            self.assertEqual(picking, widget,
                             "the pixel used for **picking** (%s) is not the pair of the viewport widget (%s) - the ray that was "
                             "clicked and the painted image do not come from the same camera:\n%s"
                             % ("x".join(picking), "x".join(widget), px["raw"]))
            self.assertNotEqual(widget, ("0", "0"), px["raw"])
            if pixels_pair is not None:
                self.assertEqual(widget, ("%d" % pixels_pair[0], "%d" % pixels_pair[1]), px["raw"])
        else:
            self.assertEqual(px["matched"], "0",
                             "when the size is zero matched must not be 1 (that would take 'no pixel' for green):\n%s" % px["raw"])
            self.assertEqual(picking, ("0", "0"), px["raw"])
        timeline = timelines(proc).get(index)
        self.assertIsNotNone(timeline, "op #%d is missing its [TIME-VIEW] line:\n%s" % (index, blob))
        if timeline_matched is not None:
            self.assertEqual(timeline["matched"], "1" if timeline_matched else "0", timeline["raw"])
        if timeline_has_session is not None:
            self.assertEqual(timeline["has_session"], "1" if timeline_has_session else "0",
                             timeline["raw"])
        if empty_project_labels:
            #   空工程仍然是会话（has_session=1），只是 0 份模型：控件读的是那几格，不是"没有会话"。
            live = timeline_live(proc).get(index)
            self.assertIsNotNone(live, "op #%d is missing its [TIME-VIEW-LIVE] line:\n%s" % (index, blob))
            self.assertEqual(live["no_session"], "0",
                             "this session is an empty project (it holds no model), so the time view may not say"
                             " 'no session': %s" % live["raw"])
            self.assertTrue(live["range_label"].strip(),
                            "the empty project left the frame readout blank: %s" % live["raw"])
            self.assertEqual(live["cursor"], "0",
                             "the empty project left the cursor line parked at the old position: %s" % live["raw"])
            self.assertEqual((live["range_start"], live["range_end"]), ("0", "0"), live["raw"])
            self.assertEqual(timeline["has_session"], "1",
                             "an empty project is still a session, so the time view has to read has_session=1: %s"
                             % timeline["raw"])
            self.assertEqual(timeline["rows"], "0",
                             "the previous motion's row is still on the timeline: %s" % timeline["raw"])
            self.assertEqual(timeline["matched"], "1", timeline["raw"])
        return step, px, timeline


class PixelsOneSourceTest(ProbeCase):
    @classmethod
    def setUpClass(cls):
        cls.pixel, cls.size = pick_pixel("offscreen")
        cls.filtered_pixel, cls.filtered_size = pick_pixel("offscreen", bone=FILTERED_BONE)
        cls.ops = door_calls(PICK_MODEL, PICK_MOTION) + [
            call("pick", x=cls.pixel[0], y=cls.pixel[1]),
            call("select_bone", index=PICK_BONE),
            call("pick", x=cls.filtered_pixel[0], y=cls.filtered_pixel[1]),
            call("structure_row", row="bone:%d" % FILTERED_BONE)]
        cls.proc = run_probe(*cls.ops)
        cls.blob = text_of(cls.proc)

    def test_every_op_keeps_the_assembly_and_the_picking_pixels_identical(self):
        for index in range(len(self.ops)):
            self.assert_window_input_invariant(self.proc, index, pixels_pair=self.size)

    def test_the_known_bone_is_picked_at_the_pixel_it_projects_to(self):
        step, px, _ = self.assert_window_input_invariant(
            self.proc, len(FIXTURE), expected_pick=PICK_BONE, pick_pixel_used=self.pixel,
            timeline_matched=True, timeline_has_session=True)
        self.assertIn("pixel (%d, %d)" % self.pixel, step["message"], step["raw"])
        self.assertEqual(px["matched"], "1", px["raw"])

    def test_the_bone_the_overlay_leaves_out_is_not_picked(self):
        """点在物理骨骼自己投出来的那个像素上：视口不会把它选上。"""
        step, px, _ = self.assert_window_input_invariant(self.proc, len(FIXTURE) + 2,
                                                           pixels_pair=self.filtered_size)
        print("[T64-filtered-pick] selected_bone after the pick on bone #%d's pixel: %d"
              % (FILTERED_BONE, selected_bone_of(step)))
        problems = not_picked_problems("the pick on the physics bone's own pixel", step["state"])
        problems += ["%s" % px["raw"]] if problems else []
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_structure_view_still_selects_that_bone(self):
        """同一根骨从结构视图那一行仍然选得中：过滤只进视口那条拾取。"""
        step, _px, _ = self.assert_window_input_invariant(self.proc, len(FIXTURE) + 3)
        print("[T64-filtered-pick] selected_bone after the structure view's row for bone #%d: %d"
              % (FILTERED_BONE, selected_bone_of(step)))
        problems = row_selected_problems("the structure view's row", step["state"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_reading_that_selected_it_is_caught(self):
        """反证：把那一格改成被滤掉的那根骨，同一份判据必须红（两半各一条）。"""
        picked = steps(self.proc)[len(FIXTURE) + 2]
        row = steps(self.proc)[len(FIXTURE) + 3]
        broken = re.sub(r"selected_bone=-?\d+", "selected_bone=%d" % FILTERED_BONE, picked["state"], count=1)
        self.assertNotEqual(broken, picked["state"], "the criterion could not even build the counter-proof")
        self.assertTrue(not_picked_problems("the doctored state", broken),
                        "the pick criterion stayed green on a state that named the physics bone")
        away = re.sub(r"selected_bone=-?\d+", "selected_bone=%d" % PICK_BONE, row["state"], count=1)
        self.assertTrue(row_selected_problems("the doctored state", away),
                        "the structure-view criterion stayed green on a state that named another bone")


class NewProjectResetTest(ProbeCase):
    @classmethod
    def setUpClass(cls):
        cls.ops = FIXTURE + [call("select_bone", index=BONE_PIVOT), call("set_frame", frame=5),
                             call("trigger_action", action="mmdm_action_new_project")]
        cls.proc = run_probe(*cls.ops)
        cls.blob = text_of(cls.proc)

    def test_the_timeline_control_shows_the_empty_project_after_new_project(self):
        """本意：新工程之后时间视图不保留上一个模型的那一段（游标回 0、区间 0..0、那条动作行不见了）。
        今天"新工程之后"是空工程（会话站得住、0 份模型），不是"没有会话"：读数从 has_session=0 换成那几格。"""
        step, px, timeline = self.assert_window_input_invariant(
            self.proc, len(FIXTURE) + 2, timeline_matched=True, timeline_has_session=True,
            empty_project_labels=True, pixels_pair=None)
        self.assertEqual(step["command"], "new_project", step["raw"])
        self.assertEqual(timeline["frame"], "0", timeline["raw"])
        self.assertEqual(timeline["cursor"], "0", timeline["raw"])
        self.assertIn("has_session=1", step["state"], step["raw"])
        self.assertIn("instances=0", step["state"], step["raw"])
        before = timelines(self.proc)[len(FIXTURE) + 1]
        self.assertEqual((before["matched"], before["has_session"], before["frame"]),
                         ("1", "1", "5"), before["raw"])

    def test_the_panels_go_back_to_the_empty_project(self):
        """本意：新工程之后属性面板与结构视图不再挂着上一个模型（没有骨、没有选择、那一行也没了）。
        今天它们读的是空工程：结构视图只剩工程那一行，与 0 份模型会话自己的行模型逐行相同。"""
        panel = props(self.proc)[len(FIXTURE) + 2]
        structure = structures(self.proc)[len(FIXTURE) + 2]
        self.assertEqual(panel["has_bone"], "0", panel["raw"])
        problems = pose_line_problems(self.proc, panel["pose_line"])
        self.assertEqual([], problems, "\n".join(problems))
        for key, value in field_map(panel["live"]).items():
            self.assertEqual(float(value), 0.0,
                             "the panel is still repeating the numbers of the previous bone (%s=%s): %s" % (key, value, panel["raw"]))
        self.assertEqual(structure["has_selection"], "0", structure["raw"])
        self.assertEqual(structure["identities_match"], "1",
                         "the structure view and the row model of the empty project do not hold the same rows: %s"
                         % structure["raw"])
        self.assertEqual(structure["rows"], structure["row_model_rows"], structure["raw"])


class RealWindowPickTest(ProbeCase):
    @classmethod
    def setUpClass(cls):
        cls.pixel, cls.size = pick_pixel("windows", profile=NO_WORLD)
        cls.ops = door_calls(PICK_MODEL, PICK_MOTION) + [call("pick", x=cls.pixel[0], y=cls.pixel[1])]
        cls.proc = run_probe(*cls.ops, platform="windows", profile=NO_WORLD)
        cls.blob = text_of(cls.proc)


class WindowShotTest(ProbeCase):
    @classmethod
    def setUpClass(cls):
        cls.out = tmp_path("window-shot-frame5.png")
        _rm(cls.out)
        cls.ops = FIXTURE + [call("set_frame", frame=5)]
        cls.proc = run_probe(*cls.ops, platform="windows", profile=NO_WORLD, shot=cls.out)
        cls.blob = text_of(cls.proc)

    def test_the_real_window_shot_is_written_and_the_report_matches_the_file(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)
        fields = shot_line_of(self.proc)
        self.assertIsNotNone(fields, "there is no [OK] gui screenshot: ... line:\n%s" % self.blob)
        self.assertIn("[SHOT] --shot", self.blob, self.blob)
        self.assertTrue(os.path.isfile(self.out), "the PNG never landed on disk:\n%s" % self.blob)
        self.assertEqual(os.path.normcase(os.path.normpath(fields["path"])),
                         os.path.normcase(os.path.normpath(self.out)), fields)
        self.assertEqual(int(fields["bytes"]), os.path.getsize(self.out), fields)
        self.assertEqual(fields["sha256"], sha256_of(self.out), fields)
        width, height, _depth, _color = png_ihdr(self.out)
        self.assertEqual((width, height), (int(fields["width"]), int(fields["height"])), fields)
        self.assertEqual(fields["platform"], "windows", fields)
        self.assertGreater(int(fields["colors"]), 1, fields)
        self.assertEqual(fields["nonblank"], "true", fields)

    def test_the_shot_of_an_empty_project_is_a_picture_like_any_other(self):
        """一条 0 份模型的会话也是一份会话，所以它拍得下：落一张 PNG，自报的字节、摘要与宽高就是盘上那一份。
        像素不判（空场景画的是"什么都没有"，与"有模型但没画出来"在像素上分不开），判的是"这张图真的落了"。"""
        out = tmp_path("empty-project.png")
        _rm(out)
        proc = run_probe(call("trigger_action", action="mmdm_action_new_project"), platform="windows", shot=out)
        blob = text_of(proc)
        step = steps(proc)[0]
        self.assertIn("instances=0", step["state"],
                      "this arm is about a project that holds no model: %s" % step["raw"])
        self.assertEqual(step["command"], "new_project", step["raw"])
        self.assertEqual(proc.returncode, 0, blob)
        fields = shot_line_of(proc)
        self.assertIsNotNone(fields, "there is no [OK] gui screenshot: ... line:\n%s" % blob)
        self.assertTrue(os.path.isfile(out), "the PNG of a project that holds no model never landed:\n%s" % blob)
        self.assertEqual(int(fields["bytes"]), os.path.getsize(out), fields)
        self.assertEqual(fields["sha256"], sha256_of(out), fields)
        width, height, _depth, _color = png_ihdr(out)
        self.assertEqual((width, height), (int(fields["width"]), int(fields["height"])), fields)

    def test_the_shot_offscreen_is_refused_by_name(self):
        out = tmp_path("must-not-exist-offscreen.png")
        _rm(out)
        proc = run_probe(*(FIXTURE + [call("set_frame", frame=5)]), shot=out)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 1, blob)
        self.assertIn("offscreen", blob, blob)
        self.assertFalse(os.path.exists(out), "a refusal still wrote a file: %s" % out)


class FailurePathTest(ProbeCase):
    def test_picking_with_no_model_is_refused_by_name(self):
        """本意：场景里没有可拾取的东西时，pick 按名拒绝（它不是"蒙一个最近的"）。
        今天那件事是空工程（0 份模型），不是"没有会话"：时间视图读 has_session=1。"""
        proc = run_probe(call("pick", x=10, y=10))
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        step, px, _ = self.assert_window_input_invariant(
            proc, 0, ok=False, status="refused", timeline_has_session=True)
        self.assertEqual(step["command"], "pick", step["raw"])
        self.assertIn("pick", step["message"], step["raw"])
        self.assertEqual(px["matched"], "1", px["raw"])
        state = step["state"]
        self.assertIn("has_model=0", state, state)
        self.assertIn("instances=0", state, state)

    def test_a_zero_viewport_size_is_refused_by_name_and_never_silently_greened(self):
        """票 13 改形：原来这一格判的是"把一份模型装进 0 份模型的工程要视口像素，所以 0x0 时那一步按名拒绝"。
        那条前提已经不成立：0 份模型的会话也有拾取会话，它只是拾取不到任何东西，装一份模型因此不再是像素操作。
        留下的两半是同一件坏事：装的那一步照装（像素缺席不许把它变成假失败），而要像素的那一步（装配那一读）
        按名拒绝并点名 0x0，这一跑因此不是绿的。重立的条件：产品又有一步不带像素就能装配。
        """
        proc = run_probe(call("add_model", path=PICK_MODEL), call("appearance"),
                         env={"MMDM_WINDOW_ZERO_VIEWPORT": "1"})
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assertIn("[WARN] $MMDM_WINDOW_ZERO_VIEWPORT=1 is injected", blob, blob)
        step, px, _ = self.assert_window_input_invariant(
            proc, 0, ok=True, status="ok", pixels_matched=False)
        self.assertEqual(step["command"], "add_model", step["raw"])
        self.assertEqual((px["picking_w"], px["picking_h"]), ("0", "0"), px["raw"])
        refused = steps(proc)[1]
        self.assertEqual((refused["ok"], refused["status"]), ("0", "refused"), refused["raw"])
        self.assertIn("0x0", refused["message"], refused["raw"])

    def test_the_shot_without_a_script_is_refused_by_name(self):
        alone = tmp_path("alone.png")
        proc = run_gui("python", "--shot", alone)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("python", blob, blob)
        self.assertIn("--script", blob,
                      "the refusal of a run with no input has to name the one input this entry takes: %s" % blob)
        self.assertFalse(os.path.exists(alone), "a refusal still wrote a file: %s" % alone)


class ContractTest(ProbeCase):

    def test_the_entry_help_names_the_shot_it_takes(self):
        proc = run_gui("--help", "python")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        page = entry_page_text(proc, "python")
        self.assertIn("--shot", page, blob)


if __name__ == "__main__":
    unittest.main(verbosity=2)
