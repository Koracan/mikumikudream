#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
#   冷启的数是 worker 里真的数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。
import hashlib
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_13_gui_shell import gui_environment  # noqa: E402
import ground_truth as gt  # noqa: E402
from test_59_window_wiring import account_line_of  # noqa: E402 —— 那一行账落在哪一列（唯一一张逐 op 表）

import tmp_root

FIXTURE_MODEL = "assets/fixtures/single-joint-pendulum.pmx"
FIXTURE_MOTION = "assets/fixtures/single-joint-pendulum.vmd"
FIXTURE_BONES = 4
BONE_PIVOT = 1
FIXTURE_END = 40

TMP = tmp_root.tmp_dir("t62-viewport-timeline")

INJECTIONS = ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_TIMELINE_SHRINK_LAST_FRAME",
              "MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE",
              "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS", "MMDM_RESTORE_BYPASS",
              "MMDM_TAKEOVER_BYPASS", "MMDM_VIEWPORT_CORRUPT_VERTEX", "MMDM_RHI_BACKEND",
              "MMDM_WINDOW_NO_FRAME_CACHE")

HEX64 = r"[0-9a-f]{64}"

#: 这一批要上传的字节的**身份**（不是内容摘要）：几格数出来的东西，一个字节都不喂给 sha256。
#: 判它的**形状**（而不只是"非空），否则"两次拿到同一个常量"也会是绿的。
BATCH_IDENTITY = re.compile(
    r"^frame:-?\d+/start:-?\d+/preview:[a-z-]+/sequence:\d+/edit:\d+/instances:\d+/vertices:\d+/indices:\d+$")

#: 要"字节一模一样"的判据必须**点名**：探针就是点名要这些字节的那一类入口
#: （它自己付这一遍），它每一条 op 都答一格 conclusion_batch_sha256（内容摘要）。
#: 身份（scene_upload / conclusion_upload）只回答"是不是同一批" —— 不同的字节可以给出同一个身份。


def batch_of(viewport):
    """这一条 op 交出去的那一批字节的**内容摘要**（没交出去就是 "-"）。"""
    value = viewport.get("conclusion_batch_sha256")
    return value if value and value != "-" else "-"


def batches(proc):
    """逐 op 的内容摘要（按 op 序号）。"""
    return {index: batch_of(line) for index, line in viewports(proc).items()}

STEP = re.compile(
    r"^\[STEP\] window op (?P<index>\d+) (?P<op>\S+) ok=(?P<ok>[01]) status=(?P<status>\S+) "
    r"action=(?P<action>\S+) command=(?P<command>\S+) account_delta=(?P<account_delta>-?\d+) "
    r"account_lines=(?P<account_lines>\d+) record_delta=(?P<record_delta>-?\d+) "
    r"record_lines=(?P<record_lines>\d+) upload=(?P<upload>\S+) viewport=(?P<viewport>\S+) "
    r"upload_vertices=(?P<upload_vertices>\d+) upload_indices=(?P<upload_indices>\d+) "
    r"upload_frame=(?P<upload_frame>\d+) state=(?P<state>.*?) "
    r"upload_error=(?P<upload_error>.*?) message=(?P<message>.*)$")
VIEWPORT = re.compile(
    r"^\[VIEWPORT\] window op (?P<index>\d+) viewport=(?P<width>\d+)x(?P<height>\d+) "
    r"session_frame=(?P<session_frame>-?\d+) scene_frame=(?P<scene_frame>-?\d+) "
    r"scene_upload=(?P<scene_upload>\S+) conclusion_frame=(?P<conclusion_frame>-?\d+) "
    r"conclusion_upload=(?P<conclusion_upload>\S+) "
    r"conclusion_batch_sha256=(?P<conclusion_batch_sha256>\S+) aspect=(?P<aspect>\S+) camera=(?P<camera>\S+) "
    r"uploads=(?P<uploads>\d+) upload_identity=(?P<upload_identity>\S+) "
    r"upload_frame=(?P<upload_frame>-?\d+) upload_vertex_bytes=(?P<upload_vertex_bytes>\d+) "
    r"dirty=(?P<dirty>[01]) ledger=(?P<ledger>\S+) flushed=(?P<flushed>[01])$")
TIMELINE = re.compile(
    r"^\[TIMELINE\] window op (?P<index>\d+) slider=(?P<slider>-?\d+) frame=(?P<frame>-?\d+) "
    r"session_frame=(?P<session_frame>-?\d+) matched=(?P<matched>[01]) start=(?P<start>-?\d+) "
    r"end=(?P<end>-?\d+) load_end=(?P<load_end>-?\d+) playing=(?P<playing>[01]) "
    r"has_session=(?P<has_session>[01]) cache=(?P<cache>\S+) error=(?P<error>.*)$")
PROBE_INFO = re.compile(
    r"^\[INFO\] gui window probe: platform=(?P<platform>\S+) window=(?P<window>\S+) "
    r"viewport=(?P<width>\d+)x(?P<height>\d+) ")
SMOKE_VIEWPORT = re.compile(
    r"^\[OK\]\s+mmdm_viewport \[[^\]]*\]: visible=1 size=(?P<width>\d+)x(?P<height>\d+)$")
DUMP_CAMERA = re.compile(
    r"aspect=(?P<aspect>\S+) camera_matrix_sha256=(?P<camera>[0-9a-f]{64})")
ACTION_LINE = re.compile(
    r"^\[OK\]\s+window action (?P<name>\S+) found=1 objectName=(?P<objectName>\S+) "
    r"menu=(?P<menu>\S+) command=(?P<command>\S+) ticket=(?P<ticket>\d+) label=(?P<label>.*)$")


# 同一串 op 只起一次进程，这本账只在模块内共享。
# 能共用一次启动的只有两种请求：命令行逐字一样的，以及某一串**显式预热**过的 op 的前缀 ——
# 前缀那几条本来就跑在那一次里，[STEP]/[VIEWPORT] 的序号也一一对上。
# 键里带上注入与平台：注入是判据的自变量，换了就是另一次实验。
# 会落产物的 op 不进账：第二次调用要的是**新产物**，不是上一次那一个。
PRODUCT_OPS = ("save-project:", "export-baked-vmd:", "dump-bones:")
#   那三条读数的名字（timeline_dump / viewport_dump / gizmo_dump）不在这里：它们是命令行那个程序的
#   算子，一次窗口都不起，也走不到下面这本账（run_cli 数不进 window 那一侧）。
PRODUCT_MODES = ("--shot", "--screenshot", "--viewport-dump", "--project-save")
LAUNCHES = {}


def launch_key(program, base, env):
    knobs = tuple(sorted((name, value) for name, value in env.items()
                         if name.startswith("MMDM_")))
    return (program, tuple(base), knobs, env.get("QT_QPA_PLATFORM"))


def reusable(argv, ops):
    if any(op.startswith(PRODUCT_OPS) for op in ops):
        return False
    return not any(arg in PRODUCT_MODES for arg in argv)


def launch(program, base, ops, env, serves_prefixes=False):
    argv = list(base)
    for op in ops:
        argv += ["--op", op]
    key = launch_key(program, base, env)
    for recorded, proc, prefixes in LAUNCHES.get(key, ()):
        if recorded == ops or (prefixes and recorded[:len(ops)] == ops):
            return proc
    proc = subprocess.run([program, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, cwd=ROOT)
    if reusable(argv, ops):
        LAUNCHES.setdefault(key, []).append((ops, proc, serves_prefixes))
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
    # 界面语言**在这里点名**：这一族判据读的是像素与几何，而窗口的布局会随文案长度不同而不同
    # （中文一句、英文一句，面板宽度与首次布局落点都不一样）。判据不许跟着跑它那台机器的区域走，
    # 所以这一族统一在中文下量；文案本身由 tests/test_82_i18n_catalog.py 那一族按语言分别判。
    env["MMDM_UI_LANG"] = extra.get("MMDM_UI_LANG", "zh")
    return environment.exe, env


def probe_launch(serves_prefixes, *ops, **kwargs):
    platform = kwargs.pop("platform", "offscreen")
    extra = kwargs.pop("env", None) or {}
    profile = kwargs.pop("profile", "none")
    if kwargs:
        raise TypeError("run_probe got an unexpected keyword argument: %r" % (kwargs,))
    base = ["window_probe"]
    if profile is not None:
        base += ["--profile", profile]
    program, env = probe_env(platform, extra)
    return launch(program, base, tuple(ops), env, serves_prefixes)


def run_probe(*ops, **kwargs):
    return probe_launch(False, *ops, **kwargs)


def warm_probe(*ops, **kwargs):
    """先把一串长的跑掉：之后同一段前缀的短请求直接拿这一次的输出，不再起进程。"""
    return probe_launch(True, *ops, **kwargs)


def run_gui(*argv, **kwargs):
    platform = kwargs.pop("platform", "offscreen")
    if kwargs:
        raise TypeError("run_gui got an unexpected keyword argument: %r" % (kwargs,))
    program, env = probe_env(platform, {})
    return launch(program, argv, (), env)


def run_cli(*argv, **kwargs):
    """命令行那个程序（不链 Qt）：这一族里那些**读数**（视口那一批字节）走它，一次窗口冷启都不占。"""
    if kwargs:
        raise TypeError("run_cli got an unexpected keyword argument: %r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["MMDM_UI_LANG"] = "zh"
    for name in INJECTIONS:
        env.pop(name, None)
    program = os.path.join(ROOT, "build", "mmdm.exe")
    if not os.path.isfile(program):
        raise unittest.SkipTest("missing %s (the viewport reading is an operator of the command line program now);"
                                " build it with: mise run build" % program)
    return subprocess.run([program, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, cwd=ROOT)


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


def viewports(proc):
    return _line_map(proc, VIEWPORT)


def batch_digest(proc, index):
    """那一条 op 的**内容摘要**（探针自己点名算出来的那 64 位），按 op 序号取。


    为什么不是这一行上的 conclusion_upload / upload_identity：那是这一批字节的**身份**
    （帧号 / 起始帧 / 预览态 / 会话侧序号 / 编辑版本号 / 条数），两个只增的序号在里面 —— 拿它判
    "字节是不是同一批"会恒真或恒假。读不到那一格就是一个失败：缺格不许读成"通过"。
    """
    value = (viewports(proc).get(index) or {}).get("conclusion_batch_sha256") or "-"
    if value == "-":
        raise AssertionError("the probe printed no content digest for op #%d (the reading is"
                             " conclusion_batch_sha256 on the [VIEWPORT] row):\n%s"
                             % (index, text_of(proc)[-400:]))
    return value


def timelines(proc):
    return _line_map(proc, TIMELINE)


def probe_info(proc):
    for line in proc.stdout.splitlines():
        match = PROBE_INFO.match(line.strip())
        if match:
            return match.groupdict()
    return None


def smoke_viewport_size(proc):
    for line in proc.stdout.splitlines():
        match = SMOKE_VIEWPORT.match(line.strip())
        if match:
            return int(match.group("width")), int(match.group("height"))
    return None


def actions(proc):
    out = {}
    for line in proc.stdout.splitlines():
        match = ACTION_LINE.match(line.strip())
        if match:
            out[match.group("name")] = match.groupdict()
    return out


def dump_camera(proc):
    text = text_of(proc)
    match = DUMP_CAMERA.search(text)
    return (match.group("aspect"), match.group("camera")) if match else (None, None)


def dump_path(name):
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    return os.path.join(TMP, name)


FIXTURE = ["open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION]
SCRUB = FIXTURE + ["frame:5", "frame:9", "frame:0"]


def setUpModule():
    # 本模块有三条只读那一批基准字节的用例要的正是这条前缀，先起一次最长的那个。
    warm_probe(*SCRUB)


class ProbeCase(unittest.TestCase):
    def assert_viewport_and_timeline_invariant(self, proc, index, *, previous=None, ok=True,
                                               status=None, account_delta=None, words=(),
                                               scene_upload=None, upload=None, ledger=None,
                                               timeline_matched=None, timeline_has_session=None,
                                               uploads_after=None, expect_bytes_changed=None,
                                               advanced_by=None):
        blob = text_of(proc)
        step = steps(proc).get(index)
        viewport = viewports(proc).get(index)
        timeline = timelines(proc).get(index)
        self.assertIsNotNone(step, "the probe printed no [STEP] line for op #%d:\n%s" % (index, blob))
        self.assertIsNotNone(viewport, "op #%d is missing its [VIEWPORT] line:\n%s" % (index, blob))
        self.assertIsNotNone(timeline, "op #%d is missing its [TIMELINE] line:\n%s" % (index, blob))

        #   这一条 op 的那一行账落在哪一列（**计数差**，不读行文本）：会话账那一列说的是会话真的发生过
        #   什么，窗口自己的事进前端记录；期望值来自 test_59 那张逐 op 的表，不来自实现。
        expected = account_line_of(step["op"], step["ok"] == "1") if account_delta is None else account_delta
        self.assertEqual(int(step["account_delta"]) + int(step["record_delta"]), 1,
                         "op '%s' wrote %s session-account line(s) and %s front-end-record line(s) (expected"
                         " exactly ONE line altogether) - was this one not wired to the session?:\n%s"
                         % (step["op"], step["account_delta"], step["record_delta"], step["raw"]))
        self.assertEqual(step["account_delta"], str(expected),
                         "op '%s' grew the session account by %s lines (expected %s; the front-end record took"
                         " %s) - the account is what the session records about itself\n%s"
                         % (step["op"], step["account_delta"], expected, step["record_delta"], step["raw"]))
        self.assertEqual(step["ok"], "1" if ok else "0", step["raw"])
        if status is not None:
            self.assertEqual(step["status"], status, step["raw"])
        for word in words:
            self.assertIn(word, step["message"],
                          "the naming of op '%s' does not carry '%s' (the failure path must name it):\n%s"
                          % (step["op"], word, step["raw"]))
        session_frame = viewport["session_frame"]
        #   这一段问的是"字节变了没有"⇒ 读**内容摘要**（探针逐 op 点名要的那一格）；
        #   身份只回答"是不是同一批"，拿它判"一个字节都没变"会把旧读数当成新的。
        if previous is not None and batch_of(previous) != "-" and batch_of(viewport) != "-":
            changed = previous["session_frame"] != session_frame
            if expect_bytes_changed is not None:
                changed = expect_bytes_changed
            if changed:
                self.assertNotEqual(batch_of(previous), batch_of(viewport),
                                    "the session moved from frame %s to frame %s, yet not a single byte of the upload batch changed -- "
                                    "what was handed over is the bytes of the **previous** frame (does set_scene run before the frame number is updated?)\nprevious: %s\n"
                                    "current: %s"
                                    % (previous["session_frame"], session_frame,
                                       previous["raw"], viewport["raw"]))
            elif expect_bytes_changed is False:
                self.assertEqual(batch_of(previous), batch_of(viewport), viewport["raw"])
        if step["ok"] == "1" and session_frame != "-1":
            self.assertEqual(viewport["conclusion_frame"], session_frame,
                             "the frame in the conclusion (%s) is not the session's frame right now (%s) -- were the bytes of the **old** frame handed over?\n%s"
                             % (viewport["conclusion_frame"], session_frame, viewport["raw"]))
            if viewport["scene_upload"] != "-":
                self.assertEqual(viewport["scene_frame"], session_frame,
                                 "the copy the viewport widget holds is frame %s while the session is at frame %s right now:\n%s"
                                 % (viewport["scene_frame"], session_frame, viewport["raw"]))
                if int(viewport["uploads"]) > 0:
                    self.assertEqual(viewport["upload_frame"], session_frame,
                                     "the last entry of the upload ledger is frame %s while the session is at frame %s right now:\n%s"
                                     % (viewport["upload_frame"], session_frame, viewport["raw"]))
            self.assertEqual(timeline["session_frame"], session_frame, timeline["raw"])
            if timeline["has_session"] == "1":
                self.assertEqual(timeline["matched"], "1",
                                 "the cursor of the timeline widget (%s) and the session's frame (%s) are not the same -- "
                                 "**is the widget counting frames on its own**?\n%s"
                                 % (timeline["frame"], session_frame, timeline["raw"]))
        if viewport["conclusion_upload"] != "-" and viewport["aspect"] != "-":
            width = int(viewport["width"])
            height = int(viewport["height"])
            self.assertAlmostEqual(float(viewport["aspect"]), width / float(height), delta=1e-6,
                                   msg="the assembly aspect=%s and the viewport widget's pixels %dx%d are not the same pair "
                                       "(is that constant from ticket 01 back?)\n%s"
                                       % (viewport["aspect"], width, height, viewport["raw"]))
        if advanced_by is not None and previous is not None:
            expected = int(previous["session_frame"]) + advanced_by
            self.assertEqual(int(session_frame), expected,
                             "the %d ticks of the timeline widget did not **really** drive the session: the session went from frame %s to frame %s "
                             "(frame %d expected) -- is the widget counting frames on its own instead of following the session?\nprevious: %s\ncurrent: %s"
                             % (advanced_by, previous["session_frame"], session_frame, expected,
                                previous["raw"], viewport["raw"]))
        self.assertEqual(viewport["scene_upload"], viewport["conclusion_upload"],
                         "the copy the viewport widget holds (%s) and the copy in the conclusion (%s) are not the same batch -- "
                         "the widget and the probe must read the **same** assembly.\n%s"
                         % (viewport["scene_upload"], viewport["conclusion_upload"], viewport["raw"]))
        self.assertEqual(step["upload"] != "-", viewport["conclusion_upload"] != "-", step["raw"])
        if viewport["conclusion_upload"] != "-":
            #   conclusion_upload 是那一批的**身份**；它与内容摘要是两格，
            #   所以两格各自判各自的形状（"两者一样"不会再是绿的）；
            #   没有字节的那一拍（新建工程）两格都是**缺席**。
            if viewport["conclusion_upload"] == "-":
                self.assertEqual(viewport["conclusion_frame"], "0", viewport["raw"])
            else:
                self.assertRegex(viewport["conclusion_upload"], BATCH_IDENTITY, viewport["raw"])
            if batch_of(viewport) != "-":
                self.assertRegex(batch_of(viewport), "^%s$" % HEX64, viewport["raw"])
            self.assertEqual(viewport["conclusion_upload"], step["upload"], viewport["raw"])
        if ledger is not None:
            self.assertEqual(viewport["ledger"], ledger, viewport["raw"])
        if ledger == "real":
            self.assertEqual(viewport["dirty"], "0", viewport["raw"])
            self.assertGreaterEqual(int(viewport["uploads"]), 1, viewport["raw"])
            #   从前这里判的是"算出来的那 64 位"；现在它是那一批的**身份**（装配不再哈希）——
            #   判据改判它的形状：帧 / 起始帧 / 预览态 / 会话侧序号 / 编辑版本号 / 条数 一格不能少，
            #   而"两次都是同一个常量"不会再是绿的；没有字节的那一拍（新建工程）它是**缺席**。
            if viewport["upload_identity"] == "-":
                self.assertEqual(viewport["upload_vertex_bytes"], "0", viewport["raw"])
            else:
                self.assertRegex(viewport["upload_identity"], BATCH_IDENTITY, viewport["raw"])
        if scene_upload is not None:
            self.assertEqual(viewport["scene_upload"], scene_upload, viewport["raw"])
        if upload is not None:
            self.assertEqual(viewport["conclusion_upload"], upload, viewport["raw"])
        if timeline_matched is not None:
            self.assertEqual(timeline["matched"], "1" if timeline_matched else "0", timeline["raw"])
        if timeline_has_session is not None:
            self.assertEqual(timeline["has_session"], "1" if timeline_has_session else "0",
                             timeline["raw"])
        if uploads_after is not None:
            self.assertGreaterEqual(int(viewport["uploads"]), uploads_after, viewport["raw"])
        return step, viewport, timeline


class ViewportPixelTest(ProbeCase):
    def test_the_offscreen_probe_uses_the_widget_geometry(self):
        smoke = run_gui("--smoke-test")
        self.assertEqual(smoke.returncode, 0, text_of(smoke))
        size = smoke_viewport_size(smoke)
        self.assertIsNotNone(size, "the smoke output has no size line for mmdm_viewport:\n%s" % text_of(smoke))
        proc = run_probe(*(FIXTURE + ["frame:5"]))
        self.assertEqual(proc.returncode, 0, text_of(proc))
        info = probe_info(proc)
        self.assertEqual((int(info["width"]), int(info["height"])), size,
                         "the viewport pixels %sx%s the probe reports != the widget's size=%dx%d in the smoke output (the **real widget pixels** line is broken):\n%s"
                         % (info["width"], info["height"], size[0], size[1], info))
        for line in viewports(proc).values():
            self.assertEqual((int(line["width"]), int(line["height"])), size, line["raw"])
        self.assertNotEqual(size, (1280, 800),
                            "the viewport widget happens to be exactly 1280x800 in offscreen mode: the criterion of this case becomes vacuous (try another window size)")

    def test_the_assembly_agrees_with_the_viewport_dump_on_the_same_pixels(self):
        smoke = run_gui("--smoke-test")
        size = smoke_viewport_size(smoke)
        self.assertIsNotNone(size, text_of(smoke))
        proc = run_probe(*(FIXTURE + ["frame:5"]))
        self.assertEqual(proc.returncode, 0, text_of(proc))
        line = viewports(proc)[2]
        dump = run_cli("viewport_dump", "--output", dump_path("dump-5.json"),
                       "--model", FIXTURE_MODEL, "--motion", FIXTURE_MOTION,
                       "--frame", "5", "--viewport-size", "%dx%d" % size)
        self.assertEqual(dump.returncode, 0, text_of(dump))
        aspect, camera = dump_camera(dump)
        self.assertEqual(line["aspect"], aspect,
                         "the probe's aspect=%s disagrees with viewport_dump --viewport-size %dx%d, whose aspect is %s -- "
                         "the assembly did not use the real widget pixels (is that constant from ticket 01 back?)\n%s"
                         % (line["aspect"], size[0], size[1], aspect, line["raw"]))
        self.assertEqual(line["camera"], camera,
                         "the session camera matrix on the two sides is not the same one (%s vs %s)\n%s"
                         % (line["camera"], camera, line["raw"]))
        self.assertAlmostEqual(float(aspect), size[0] / float(size[1]), delta=1e-6, msg=line["raw"])

    def test_a_real_window_probe_also_uses_its_own_widget_geometry(self):
        smoke = run_gui("--smoke-test", platform="windows")
        self.assertEqual(smoke.returncode, 0, text_of(smoke))
        size = smoke_viewport_size(smoke)
        self.assertIsNotNone(size, text_of(smoke))
        proc = run_probe(*(FIXTURE + ["frame:5"]), platform="windows")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        info = probe_info(proc)
        self.assertEqual(info["platform"], "windows", info)
        self.assertEqual((int(info["width"]), int(info["height"])), size,
                         "in the real window the probe reports %sx%s != the widget's size=%dx%d in the smoke output:\n%s"
                         % (info["width"], info["height"], size[0], size[1], info))


class ScrubbingTest(ProbeCase):
    def test_scrubbing_moves_the_bytes_and_the_widget_follows(self):
        proc = run_probe(*SCRUB)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        previous = None
        seen = []
        for index in range(5):
            _, viewport, _ = self.assert_viewport_and_timeline_invariant(
                proc, index, previous=previous)
            if batch_of(viewport) != "-":
                seen.append(batch_of(viewport))
            previous = viewport
        self.assertGreaterEqual(len(set(seen)), 3,
                                "not a single scrub changed the upload batch (the image does not follow): %s" % seen)
        self.assertNotEqual(batch_of(viewports(proc)[2]),
                            batch_of(viewports(proc)[3]), "the bytes of frame 5 and frame 9 are the same?")

    def test_scrubbing_to_n_equals_running_from_the_start_to_n(self):
        direct = run_probe(*(FIXTURE + ["frame:5"]))
        walked = run_probe(*(FIXTURE + ["frame:1", "frame:2", "frame:3", "frame:4", "frame:5"]))
        self.assertEqual(direct.returncode, 0, text_of(direct))
        self.assertEqual(walked.returncode, 0, text_of(walked))
        straight = batch_of(viewports(direct)[2])
        self.assertRegex(straight, "^%s$" % HEX64, viewports(direct)[2]["raw"])
        self.assertEqual(straight, batch_of(viewports(walked)[6]),
                         "scrubbing straight to frame 5 and walking there yield different bytes:\n%s\n%s"
                         % (viewports(direct)[2]["raw"], viewports(walked)[6]["raw"]))
        rewound = run_probe(*(FIXTURE + ["frame:5", "frame:8", "frame:5"]))
        self.assertEqual(rewound.returncode, 0, text_of(rewound))
        self.assertEqual(batch_of(viewports(rewound)[4]), straight,
                         "after 5 -> 8 -> 5 what was handed over is not the bytes of frame 5 (on a frame-cache hit the evaluator is still sitting on frame 8 "
                         "-- this is exactly the false green this ticket measured on the window path):\n%s" % viewports(rewound)[4]["raw"])

    def test_the_frame_cache_only_accelerates_bit_for_bit(self):
        ops = ["frame:5", "frame:8", "frame:2", "frame:5"]
        cached = run_probe(*(FIXTURE + ops))
        uncached = run_probe(*(FIXTURE + ops), env={"MMDM_WINDOW_NO_FRAME_CACHE": "1"})
        self.assertEqual(cached.returncode, 0, text_of(cached))
        self.assertEqual(uncached.returncode, 0, text_of(uncached))
        left = [batch_of(viewports(cached)[i]) for i in sorted(viewports(cached))]
        right = [batch_of(viewports(uncached)[i]) for i in sorted(viewports(uncached))]
        self.assertEqual(len(left), len(right), text_of(uncached))
        self.assertEqual(left, right,
                         "the upload batch changed after turning the frame cache off (it is only an accelerator):\n%s\n%s"
                         % (left, right))

    def test_playback_advances_the_session_and_the_viewport_follows(self):
        proc = run_probe(*(FIXTURE + ["frame:5", "play:3"]))
        self.assertEqual(proc.returncode, 0, text_of(proc))
        _, play_view, play_time = self.assert_viewport_and_timeline_invariant(proc, 3,
                                                                            previous=viewports(proc)[2],
                                                                            advanced_by=3)
        self.assertEqual(play_view["conclusion_frame"], "8", play_view["raw"])
        self.assertEqual(play_time["frame"], "8", play_time["raw"])
        self.assertEqual(play_time["playing"], "0", play_time["raw"])
        step = steps(proc)[3]
        self.assertIn("3 ticks", step["message"], step["raw"])
        self.assertIn("5 -> 8", step["message"], step["raw"])
        self.assertNotEqual(batch_digest(proc, 3), batch_digest(proc, 2),
                            "playing on from frame 5 to frame 8 has to hand over other bytes: %s"
                            % play_view["raw"])

    def test_playback_pauses_at_the_live_end(self):
        proc = run_probe(*(FIXTURE + ["frame:%d" % FIXTURE_END, "play:3"]))
        self.assertEqual(proc.returncode, 0, text_of(proc))
        _, view, time = self.assert_viewport_and_timeline_invariant(proc, 3,
                                                                  previous=viewports(proc)[2])
        self.assertEqual(view["conclusion_frame"], str(FIXTURE_END), view["raw"])
        self.assertEqual(time["frame"], str(FIXTURE_END), time["raw"])
        self.assertEqual(time["playing"], "0", time["raw"])

    def test_the_live_end_follows_the_edit(self):
        model = os.path.relpath(gt.require_miku(), ROOT)
        tail = "assets/fixtures/shrinkable-tail.vmd"
        clean = run_probe("open-model:" + model, "open-motion:" + tail, "frame:0")
        self.assertEqual(clean.returncode, 0, text_of(clean))
        shrunk = run_probe("open-model:" + model, "open-motion:" + tail, "frame:0",
                           env={"MMDM_TIMELINE_SHRINK_LAST_FRAME": "1"})
        self.assertEqual(shrunk.returncode, 0, text_of(shrunk))
        before = timelines(clean)[2]
        after = timelines(shrunk)[2]
        self.assertEqual(before["end"], before["load_end"],
                         "with no edit the two last frames must be identical (the old semantics did not change on the 'no edit' side): %s" % before["raw"])
        self.assertEqual(before["end"], "620", before["raw"])
        self.assertEqual(after["end"], "615",
                         "after the edit deletes the last frame's keys, the widget's visible range must follow the **live** range (615): %s" % after["raw"])
        self.assertEqual(after["load_end"], "615", after["raw"])
        self.assertLess(int(after["end"]), int(before["end"]),
                        "after the edit deletes the last frame's keys the range did not change at all: %s" % after["raw"])

    def test_a_real_character_and_a_real_motion_follow_the_scrub(self):
        model = os.path.relpath(gt.require_miku(), ROOT)
        motion = os.path.relpath(gt.require_lamb(), ROOT)
        proc = run_probe("open-model:" + model, "open-motion:" + motion, "frame:0", "frame:10")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        previous = None
        for index in range(4):
            _, viewport, _ = self.assert_viewport_and_timeline_invariant(proc, index, previous=previous)
            previous = viewport
        self.assertIn("bones=206", steps(proc)[0]["state"], steps(proc)[0]["raw"])
        self.assertNotEqual(batch_of(viewports(proc)[2]), batch_of(viewports(proc)[3]),
                            "the bytes of frame 0 and frame 10 of the real asset are the same?")


class EditReassemblyTest(ProbeCase):
    def test_an_edit_and_its_undo_reassemble_at_the_same_frame(self):
        #   这一条读的是**内容摘要**（探针逐 op 点名要的那一格）："撤销之后逐位回到编辑前
        #   那一份"只能由内容回答 —— 身份里有编辑版本号，它本来就该在编辑前后不一样。
        proc = run_probe(*(FIXTURE + ["select:%d" % BONE_PIVOT, "frame:0", "pose:pz:2", "undo", "redo"]))
        self.assertEqual(proc.returncode, 0, text_of(proc))
        previous = None
        for index in range(2, 7):
            _, viewport, _ = self.assert_viewport_and_timeline_invariant(proc, index, previous=previous)
            previous = viewport
        seen = batches(proc)
        before = seen[3]
        edited = seen[4]
        undone = seen[5]
        redone = seen[6]
        self.assertNotEqual(before, edited,
                            "after changing a number the upload batch did not change (the edit did not invalidate the cache and the world => "
                            "the image still shows the pre-edit copy):\n%s" % viewports(proc)[4]["raw"])
        self.assertEqual(before, undone,
                         "after the undo it did not return byte-for-byte to the copy from before the change:\n%s" % viewports(proc)[5]["raw"])
        self.assertEqual(edited, redone, viewports(proc)[6]["raw"])
        self.assertEqual(viewports(proc)[4]["conclusion_frame"], viewports(proc)[5]["conclusion_frame"],
                         "after the edit the frame number must not drift (the same frame recomputed):\n%s" % viewports(proc)[5]["raw"])

    def test_the_assemble_op_names_the_pixels_it_used(self):
        proc = run_probe(*(FIXTURE + ["frame:6", "assemble"]))
        self.assertEqual(proc.returncode, 0, text_of(proc))
        step, viewport, _ = self.assert_viewport_and_timeline_invariant(
            proc, 3, previous=viewports(proc)[2])
        self.assertIn("assembly: session frame 6", step["message"], step["raw"])
        self.assertIn("viewport %sx%s" % (viewport["width"], viewport["height"]), step["message"],
                      step["raw"])
        #   同一帧，两条 op 都交出去一批 ⇒ 两条都点名要了它的内容摘要，必须一样。
        self.assertEqual(batch_of(viewport), batch_of(viewports(proc)[2]), viewport["raw"])


class FailurePathTest(ProbeCase):
    def test_assembling_without_a_session_is_refused_by_name(self):
        proc = run_probe("assemble")
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        step, viewport, _ = self.assert_viewport_and_timeline_invariant(
            proc, 0, ok=False, status="refused", words=("assembly", "no session yet"),
            scene_upload="-", timeline_has_session=False)
        self.assertEqual(step["command"], "assemble_viewport", step["raw"])
        self.assertEqual(viewport["conclusion_upload"], "-", viewport["raw"])

    def test_assembling_after_a_new_project_does_not_leave_a_scene(self):
        proc = run_probe("open-model:" + FIXTURE_MODEL, "trigger:mmdm_action_new_project", "assemble")
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assert_viewport_and_timeline_invariant(
            proc, 2, ok=False, status="refused", words=("no session yet",), previous=viewports(proc)[1],
            scene_upload="-", timeline_has_session=False)

    def test_a_frame_out_of_range_is_refused_by_name(self):
        proc = run_probe(*(FIXTURE + ["frame:%d" % (FIXTURE_END + 1)]))
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assert_viewport_and_timeline_invariant(
            proc, 2, ok=False, status="refused",
            words=("frame %d is not in" % (FIXTURE_END + 1), "[0, %d]" % FIXTURE_END),
            previous=viewports(proc)[1])
        self.assertEqual(viewports(proc)[2]["session_frame"], "0", viewports(proc)[2]["raw"])

    def test_playing_without_a_session_is_refused_by_name(self):
        proc = run_probe("play:3")
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assert_viewport_and_timeline_invariant(
            proc, 0, ok=False, status="refused", words=("play", "no session yet"))

    def test_asking_for_the_real_upload_ledger_offscreen_is_refused_by_name(self):
        proc = run_probe(*(FIXTURE + ["frame:5", "ledger"]))
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        step, viewport, _ = self.assert_viewport_and_timeline_invariant(
            proc, 3, ok=False, status="refused",
            words=("needs a REAL WINDOW", "offscreen", "NOT ONE upload happens",
                             "An empty ledger is NOT green"),
            previous=viewports(proc)[2], ledger="unavailable(offscreen)")
        self.assertEqual(viewport["uploads"], "0", viewport["raw"])
        self.assertEqual(step["command"], "upload_ledger", step["raw"])

    def test_a_bad_op_is_refused_at_parse_time(self):
        proc = run_probe(*(FIXTURE + ["play:0"]))
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("play:<n>", blob, blob)
        self.assertIn("assemble", blob, blob)
        self.assertIn("ledger", blob, blob)


class RealWindowUploadTest(ProbeCase):
    def test_the_uploads_follow_the_scrub_and_clear_on_new_project(self):
        proc = run_probe(*(FIXTURE + ["frame:5", "ledger",
                                     "trigger:mmdm_action_new_project", "ledger"]),
                         platform="windows")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        info = probe_info(proc)
        self.assertEqual(info["platform"], "windows", info)
        self.assertIn("[OK] gui viewport: requested=d3d11 backend=D3D11", blob, blob)
        uploads = []
        for index in range(6):
            _, viewport, _ = self.assert_viewport_and_timeline_invariant(proc, index, ledger="real")
            uploads.append(int(viewport["uploads"]))
        for left, right in zip(uploads, uploads[1:]):
            self.assertLessEqual(left, right, "in the real window the upload count must not go backwards: %s" % uploads)
        self.assertGreater(uploads[2], uploads[1],
                           "in the real window from open-motion to frame:5 it **did not upload even once** more: %s" % uploads)
        #   这一格判的是"字节跟着帧走"：读的是探针自己点名算出来的那 64 位**内容摘要**。不能读
        #   upload_identity / conclusion_upload：那是那一批的**身份**（帧号 / 起始帧 / 预览态 /
        #   会话侧序号 / 编辑版本号 / 条数），里面两个序号只增不减 —— 同一帧读两次它也会不一样，
        #   拿它判"变没变"永远为真。
        self.assertNotEqual(batch_digest(proc, 2), batch_digest(proc, 1),
                            "after scrubbing to frame 5 the bytes to upload did not change (the image did not"
                            " follow):\n%s" % viewports(proc)[2]["raw"])
        ledger_step = steps(proc)[3]
        self.assertEqual(ledger_step["ok"], "1", ledger_step["raw"])
        self.assertIn("really uploaded", ledger_step["message"], ledger_step["raw"])
        self.assertIn("platform=windows", ledger_step["message"], ledger_step["raw"])
        self.assertEqual(ledger_step["message"].split("really uploaded ")[1].split(" times")[0],
                         viewports(proc)[3]["uploads"], ledger_step["raw"])
        self.assert_viewport_and_timeline_invariant(proc, 5, ledger="real", scene_upload="-",
                                                    timeline_has_session=False)
        #   新工程之后那一批是**空**的 ⇒ 身份那一格也**缺席**：身份不是哈希，
        #   没有字节就没有身份（从前那一格是 sha256(空) 那个常量：一个真值，却是一份不存在的批次的）。
        self.assertEqual(viewports(proc)[5]["upload_identity"], "-", viewports(proc)[5]["raw"])
        self.assertEqual(viewports(proc)[5]["upload_vertex_bytes"], "0", viewports(proc)[5]["raw"])
        self.assertNotRegex(steps(proc)[5]["message"], HEX64, steps(proc)[5]["raw"])

    def test_the_real_window_geometry_is_the_widgets_and_the_dump_agrees(self):
        proc = run_probe(*(FIXTURE + ["frame:5"]), platform="windows")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        line = viewports(proc)[2]
        # 视口的尺寸取**同一次探针**里的读数（[VIEWPORT] 与 [PIXELS] 报的是同一批控件）：
        # 面板的宽度会跟着界面文案走（中文一句、英文一句长度不同），拿另一次进程量的尺寸来比，
        # 判的就不是「视口与控件同源」而是「两次启动的布局一样」—— 后者不是产品的承诺。
        size = (int(line["width"]), int(line["height"]))
        pixels = [row for row in proc.stdout.splitlines() if row.startswith("[PIXELS]")][2].strip()
        self.assertIn("widget=%dx%d" % size, pixels, pixels)
        dump = run_cli("viewport_dump", "--output", dump_path("dump-real.json"),
                       "--model", FIXTURE_MODEL, "--motion", FIXTURE_MOTION,
                       "--frame", "5", "--viewport-size", "%dx%d" % size)
        self.assertEqual(dump.returncode, 0, text_of(dump))
        aspect, camera = dump_camera(dump)
        self.assertEqual(line["aspect"], aspect, line["raw"])
        self.assertEqual(line["camera"], camera, line["raw"])


class ContractTest(ProbeCase):
    def test_the_key_widget_contract_is_untouched(self):
        proc = run_gui("--smoke-test")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("key widgets=15/15", blob)
        self.assertIn("size + visibility checked on 8 of them", blob)
        self.assertTrue(all(n in blob for n in ("mmdm_menu_file", "mmdm_menu_edit", "mmdm_menu_view", "mmdm_menu_help")), "all four menus are present by objectName (the UI text goes through the language catalog, this criterion does not judge wording): %s" % blob)

    def test_the_action_list_is_untouched(self):
        proc = run_probe("trigger:mmdm_action_new_project")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        found = actions(proc)
        #   20 = 19 + 1，两截来历都是逐个 commit 量出来的（git log -G 在本文件上，逐条带短 sha）：
        #     * 19：14（本模块建起来，gui-wiring 04 的 af136cf9）-> 15（物理预览那一行，gui-wiring 09 的
        #       48b721b7）-> 16（对齐会话相机那一行，gui-wiring 10 的 51b73c2e）-> 18（预览那两格，
        #       real-time-preview 04 的 cff1a9be）-> 19（重置物理，real-time-preview 05 的 64cb775a）；
        #     * +1：菜单改接线那一票把"导入 PMX · VMD"一项拆成**两项**（open_model / open_motion，
        #       session-command-layer-removal 06 的 cbc15fd0）。那一票改齐了 test_59 / test_60 / test_64 /
        #       test_82，本模块（与 test_61 / test_63）漏了 —— test_66 由同一 feature 的票 08（66cabea9）
        #       补齐，这三条在 green/full-tier 上补齐。这一条判的是"名单还是那一份"，所以它当时就该红。
        #   这一格数的不是"改了没有"，而是"名单还是那一份"：多一条少一条都要在这里现出来。
        self.assertEqual(len(found), 20, sorted(found))
        self.assertIn("mmdm_action_view_align_camera", found, sorted(found))
        self.assertEqual(found["mmdm_action_export_baked_vmd"]["ticket"], "0",
                         found["mmdm_action_export_baked_vmd"])
        self.assertNotIn("this is not implemented yet (ticket 05)", blob, blob)
        names = [action["objectName"] for action in found.values()]
        for op_name in ("assemble", "ledger", "play"):
            self.assertNotIn(op_name, names, names)

    def test_the_refusal_lists_the_new_ops_and_the_help_does_not(self):
        #   窗口 op 语法不再印在面向用户的那一面（协议注入动词只作为**内部**入口存在），
        #   所以"新 op 登记了没有"这条判据改读**解析期的点名拒绝**：那里给的是完整语法。
        refused = run_gui("window_probe", "--op", "no-such-op:text")
        blob = text_of(refused)
        self.assertEqual(refused.returncode, 2, blob)
        for word in ("assemble", "ledger", "play:<tick count>"):
            self.assertIn(word, blob, "the error for an unknown op must give the **complete** syntax: %s" % blob)
        helped = run_gui("--help")
        self.assertEqual(helped.returncode, 0, text_of(helped))
        self.assertNotIn("window_probe", helped.stdout, helped.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
