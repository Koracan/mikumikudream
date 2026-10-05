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

FIXTURE_MODEL = "assets/fixtures/single-joint-pendulum.pmx"
FIXTURE_MOTION = "assets/fixtures/single-joint-pendulum.vmd"
FIXTURE_BONES = 4
BONE_PIVOT = 1
FIXTURE_END = 40

TMP = os.path.join(ROOT, "build", "test-tmp", "t62-viewport-timeline")

INJECTIONS = ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_TIMELINE_SHRINK_LAST_FRAME",
              "MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE",
              "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS", "MMDM_RESTORE_BYPASS",
              "MMDM_TAKEOVER_BYPASS", "MMDM_VIEWPORT_CORRUPT_VERTEX", "MMDM_RHI_BACKEND",
              "MMDM_WINDOW_NO_FRAME_CACHE")

EMPTY_SCENE_FINGERPRINT = hashlib.sha256(b"").hexdigest()

HEX64 = r"[0-9a-f]{64}"

STEP = re.compile(
    r"^\[STEP\] window op (?P<index>\d+) (?P<op>\S+) ok=(?P<ok>[01]) status=(?P<status>\S+) "
    r"action=(?P<action>\S+) command=(?P<command>\S+) log_delta=(?P<log_delta>-?\d+) "
    r"log_lines=(?P<log_lines>\d+) upload=(?P<upload>\S+) viewport=(?P<viewport>\S+) "
    r"upload_vertices=(?P<upload_vertices>\d+) upload_indices=(?P<upload_indices>\d+) "
    r"upload_frame=(?P<upload_frame>\d+) state=(?P<state>.*?) "
    r"upload_error=(?P<upload_error>.*?) message=(?P<message>.*)$")
VIEWPORT = re.compile(
    r"^\[VIEWPORT\] window op (?P<index>\d+) viewport=(?P<width>\d+)x(?P<height>\d+) "
    r"session_frame=(?P<session_frame>-?\d+) scene_frame=(?P<scene_frame>-?\d+) "
    r"scene_upload=(?P<scene_upload>\S+) conclusion_frame=(?P<conclusion_frame>-?\d+) "
    r"conclusion_upload=(?P<conclusion_upload>\S+) aspect=(?P<aspect>\S+) camera=(?P<camera>\S+) "
    r"uploads=(?P<uploads>\d+) upload_fingerprint=(?P<upload_fingerprint>\S+) "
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
PRODUCT_MODES = ("--shot", "--screenshot", "--viewport-dump", "viewport_dump",
                 "timeline_dump", "gizmo_dump", "--project-save")
LAUNCHES = {}


def launch_key(program, base, env):
    knobs = tuple(sorted((name, value) for name, value in env.items()
                         if name.startswith("MMDM_")))
    return (program, tuple(base), knobs, env.get("QT_QPA_PLATFORM"))


def reusable(argv, ops):
    if any(op.startswith(PRODUCT_OPS) for op in ops):
        return False
    return not any(arg in PRODUCT_MODES for arg in argv)


def launch(program, base, ops, env, timeout, serves_prefixes=False):
    argv = list(base)
    for op in ops:
        argv += ["--op", op]
    key = launch_key(program, base, env)
    for recorded, proc, prefixes in LAUNCHES.get(key, ()):
        if recorded == ops or (prefixes and recorded[:len(ops)] == ops):
            return proc
    proc = subprocess.run([program, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, env=env, cwd=ROOT)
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
    timeout = kwargs.pop("timeout", 900)
    platform = kwargs.pop("platform", "offscreen")
    extra = kwargs.pop("env", None) or {}
    profile = kwargs.pop("profile", "none")
    if kwargs:
        raise TypeError("run_probe 收到多余的关键字参数：%r" % (kwargs,))
    base = ["window_probe"]
    if profile is not None:
        base += ["--profile", profile]
    program, env = probe_env(platform, extra)
    return launch(program, base, tuple(ops), env, timeout, serves_prefixes)


def run_probe(*ops, **kwargs):
    return probe_launch(False, *ops, **kwargs)


def warm_probe(*ops, **kwargs):
    """先把一串长的跑掉：之后同一段前缀的短请求直接拿这一次的输出，不再起进程。"""
    return probe_launch(True, *ops, **kwargs)


def run_gui(*argv, **kwargs):
    timeout = kwargs.pop("timeout", 600)
    platform = kwargs.pop("platform", "offscreen")
    if kwargs:
        raise TypeError("run_gui 收到多余的关键字参数：%r" % (kwargs,))
    program, env = probe_env(platform, {})
    return launch(program, argv, (), env, timeout)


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
                                               status=None, log_delta="1", words=(),
                                               scene_upload=None, upload=None, ledger=None,
                                               timeline_matched=None, timeline_has_session=None,
                                               uploads_after=None, expect_bytes_changed=None,
                                               advanced_by=None):
        blob = text_of(proc)
        step = steps(proc).get(index)
        viewport = viewports(proc).get(index)
        timeline = timelines(proc).get(index)
        self.assertIsNotNone(step, "探针没有打出第 %d 条 op 的 [STEP] 行：\n%s" % (index, blob))
        self.assertIsNotNone(viewport, "第 %d 条 op 少了 [VIEWPORT] 行：\n%s" % (index, blob))
        self.assertIsNotNone(timeline, "第 %d 条 op 少了 [TIMELINE] 行：\n%s" % (index, blob))

        self.assertEqual(step["log_delta"], log_delta,
                         "op '%s' 让命令日志长了 %s 行（期望 %s 行）—— 这一条没接到会话上？：\n%s"
                         % (step["op"], step["log_delta"], log_delta, step["raw"]))
        self.assertEqual(step["ok"], "1" if ok else "0", step["raw"])
        if status is not None:
            self.assertEqual(step["status"], status, step["raw"])
        for word in words:
            self.assertIn(word, step["message"],
                          "op '%s' 的点名里没有 '%s'（失败路径必须点名）：\n%s"
                          % (step["op"], word, step["raw"]))
        session_frame = viewport["session_frame"]
        if previous is not None and previous["conclusion_upload"] != "-" and \
                viewport["conclusion_upload"] != "-":
            changed = previous["session_frame"] != session_frame
            if expect_bytes_changed is not None:
                changed = expect_bytes_changed
            if changed:
                self.assertNotEqual(previous["conclusion_upload"], viewport["conclusion_upload"],
                                    "会话从第 %s 帧换到第 %s 帧，要上传的那批字节却一个字节都没变 —— "
                                    "交出去的是**上一帧**的字节（set_scene 早于帧号更新？）\n上一条：%s\n"
                                    "这一条：%s"
                                    % (previous["session_frame"], session_frame,
                                       previous["raw"], viewport["raw"]))
            elif expect_bytes_changed is False:
                self.assertEqual(previous["conclusion_upload"], viewport["conclusion_upload"],
                                 viewport["raw"])
        if step["ok"] == "1" and session_frame != "-1":
            self.assertEqual(viewport["conclusion_frame"], session_frame,
                             "结论里的帧（%s）不是会话此刻那一帧（%s）—— 交出去的是**旧帧**的字节？\n%s"
                             % (viewport["conclusion_frame"], session_frame, viewport["raw"]))
            if viewport["scene_upload"] != "-":
                self.assertEqual(viewport["scene_frame"], session_frame,
                                 "视口控件手里那一份是第 %s 帧的，会话此刻在第 %s 帧：\n%s"
                                 % (viewport["scene_frame"], session_frame, viewport["raw"]))
                if int(viewport["uploads"]) > 0:
                    self.assertEqual(viewport["upload_frame"], session_frame,
                                     "上传账本里最后一次是第 %s 帧的，会话此刻在第 %s 帧：\n%s"
                                     % (viewport["upload_frame"], session_frame, viewport["raw"]))
            self.assertEqual(timeline["session_frame"], session_frame, timeline["raw"])
            if timeline["has_session"] == "1":
                self.assertEqual(timeline["matched"], "1",
                                 "时间轴控件的游标（%s）与会话那一帧（%s）不是同一个——"
                                 "**控件自己数帧**？\n%s"
                                 % (timeline["frame"], session_frame, timeline["raw"]))
        if viewport["conclusion_upload"] != "-" and viewport["aspect"] != "-":
            width = int(viewport["width"])
            height = int(viewport["height"])
            self.assertAlmostEqual(float(viewport["aspect"]), width / float(height), delta=1e-6,
                                   msg="装配用的 aspect=%s 与视口控件的像素 %dx%d 不是同一对"
                                       "（票 01 那个常数又回来了？）\n%s"
                                       % (viewport["aspect"], width, height, viewport["raw"]))
        if advanced_by is not None and previous is not None:
            expected = int(previous["session_frame"]) + advanced_by
            self.assertEqual(int(session_frame), expected,
                             "时间轴控件的 %d 个滴答没有**真的**推着会话走：会话从第 %s 帧到了第 %s 帧"
                             "（期望第 %d 帧）—— 控件在自己数帧（不同步会话）？\n上一条：%s\n这一条：%s"
                             % (advanced_by, previous["session_frame"], session_frame, expected,
                                previous["raw"], viewport["raw"]))
        self.assertEqual(viewport["scene_upload"], viewport["conclusion_upload"],
                         "视口控件手里那份（%s）与结论里那份（%s）不是同一批 —— "
                         "控件与探针读的必须是**同一份**装配。\n%s"
                         % (viewport["scene_upload"], viewport["conclusion_upload"], viewport["raw"]))
        self.assertEqual(step["upload"] != "-", viewport["conclusion_upload"] != "-", step["raw"])
        if viewport["conclusion_upload"] != "-":
            self.assertRegex(viewport["conclusion_upload"], "^%s$" % HEX64, viewport["raw"])
            self.assertEqual(viewport["conclusion_upload"], step["upload"], viewport["raw"])
        if ledger is not None:
            self.assertEqual(viewport["ledger"], ledger, viewport["raw"])
        if ledger == "real":
            self.assertEqual(viewport["dirty"], "0", viewport["raw"])
            self.assertRegex(viewport["upload_fingerprint"], "^%s$" % HEX64, viewport["raw"])
            self.assertGreaterEqual(int(viewport["uploads"]), 1, viewport["raw"])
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
        self.assertIsNotNone(size, "冒烟里没有 mmdm_viewport 的尺寸行：\n%s" % text_of(smoke))
        proc = run_probe(*(FIXTURE + ["frame:5"]))
        self.assertEqual(proc.returncode, 0, text_of(proc))
        info = probe_info(proc)
        self.assertEqual((int(info["width"]), int(info["height"])), size,
                         "探针报的视口像素 %sx%s != 冒烟里控件的 size=%dx%d（**真控件像素**那条线断了）：\n%s"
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
        dump = run_gui("viewport_dump", "--output", dump_path("dump-5.json"),
                       "--model", FIXTURE_MODEL, "--motion", FIXTURE_MOTION,
                       "--frame", "5", "--viewport-size", "%dx%d" % size)
        self.assertEqual(dump.returncode, 0, text_of(dump))
        aspect, camera = dump_camera(dump)
        self.assertEqual(line["aspect"], aspect,
                         "探针的 aspect=%s 与 viewport_dump --viewport-size %dx%d 的 %s 不同 —— "
                         "装配没有用真控件像素（票 01 那个常数又回来了？）\n%s"
                         % (line["aspect"], size[0], size[1], aspect, line["raw"]))
        self.assertEqual(line["camera"], camera,
                         "两边的会话相机矩阵不是同一份（%s vs %s）\n%s"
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
                         "真窗口里探针报的 %sx%s != 冒烟里控件的 size=%dx%d：\n%s"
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
            if viewport["conclusion_upload"] != "-":
                seen.append(viewport["conclusion_upload"])
            previous = viewport
        self.assertGreaterEqual(len(set(seen)), 3,
                                "一次擦洗都没让要上传的那批字节变过（画面不跟着动）：%s" % seen)
        self.assertNotEqual(viewports(proc)[2]["conclusion_upload"],
                            viewports(proc)[3]["conclusion_upload"], "the bytes of frame 5 and frame 9 are the same?")

    def test_scrubbing_to_n_equals_running_from_the_start_to_n(self):
        direct = run_probe(*(FIXTURE + ["frame:5"]))
        walked = run_probe(*(FIXTURE + ["frame:1", "frame:2", "frame:3", "frame:4", "frame:5"]))
        self.assertEqual(direct.returncode, 0, text_of(direct))
        self.assertEqual(walked.returncode, 0, text_of(walked))
        self.assertEqual(viewports(direct)[2]["conclusion_upload"],
                         viewports(walked)[6]["conclusion_upload"],
                         "直接擦到第 5 帧与连续跑到第 5 帧的字节不同：\n%s\n%s"
                         % (viewports(direct)[2]["raw"], viewports(walked)[6]["raw"]))
        rewound = run_probe(*(FIXTURE + ["frame:5", "frame:8", "frame:5"]))
        self.assertEqual(rewound.returncode, 0, text_of(rewound))
        self.assertEqual(viewports(rewound)[4]["conclusion_upload"],
                         viewports(direct)[2]["conclusion_upload"],
                         "5 -> 8 -> 5 之后交出去的不是第 5 帧的字节（帧缓存命中时求值器还停在第 8 帧上"
                         "—— 这就是本票在窗口那条路实测到的那个假绿）：\n%s" % viewports(rewound)[4]["raw"])

    def test_the_frame_cache_only_accelerates_bit_for_bit(self):
        ops = ["frame:5", "frame:8", "frame:2", "frame:5"]
        cached = run_probe(*(FIXTURE + ops))
        uncached = run_probe(*(FIXTURE + ops), env={"MMDM_WINDOW_NO_FRAME_CACHE": "1"})
        self.assertEqual(cached.returncode, 0, text_of(cached))
        self.assertEqual(uncached.returncode, 0, text_of(uncached))
        left = [viewports(cached)[i]["conclusion_upload"] for i in sorted(viewports(cached))]
        right = [viewports(uncached)[i]["conclusion_upload"] for i in sorted(viewports(uncached))]
        self.assertEqual(len(left), len(right), text_of(uncached))
        self.assertEqual(left, right,
                         "帧缓存关掉之后要上传的那批字节变了（它只是加速器）：\n%s\n%s"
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
        self.assertNotEqual(viewports(proc)[2]["conclusion_upload"], play_view["conclusion_upload"],
                            play_view["raw"])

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
                         "没有编辑时两个末帧必须相同（旧语义在「没有编辑」这一侧没变）：%s" % before["raw"])
        self.assertEqual(before["end"], "620", before["raw"])
        self.assertEqual(after["end"], "615",
                         "编辑删掉末帧的键之后，控件的可见范围必须跟着**活**范围（615）：%s" % after["raw"])
        self.assertEqual(after["load_end"], "615", after["raw"])
        self.assertLess(int(after["end"]), int(before["end"]),
                        "编辑删掉末帧的键之后范围一点都没变：%s" % after["raw"])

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
        self.assertNotEqual(viewports(proc)[2]["conclusion_upload"],
                            viewports(proc)[3]["conclusion_upload"],
                            "the bytes of frame 0 and frame 10 of the real asset are the same?")


class EditReassemblyTest(ProbeCase):
    def test_an_edit_and_its_undo_reassemble_at_the_same_frame(self):
        proc = run_probe(*(FIXTURE + ["select:%d" % BONE_PIVOT, "frame:0", "pose:pz:2", "undo", "redo"]))
        self.assertEqual(proc.returncode, 0, text_of(proc))
        previous = None
        for index in range(2, 7):
            _, viewport, _ = self.assert_viewport_and_timeline_invariant(proc, index, previous=previous)
            previous = viewport
        before = viewports(proc)[3]["conclusion_upload"]
        edited = viewports(proc)[4]["conclusion_upload"]
        undone = viewports(proc)[5]["conclusion_upload"]
        redone = viewports(proc)[6]["conclusion_upload"]
        self.assertNotEqual(before, edited,
                            "改一个数之后要上传的那批字节没变（编辑没有让缓存与世界作废 ⇒ "
                            "画面上还是编辑前那一份）：\n%s" % viewports(proc)[4]["raw"])
        self.assertEqual(before, undone,
                         "撤销之后没有逐字节回到改之前那一份：\n%s" % viewports(proc)[5]["raw"])
        self.assertEqual(edited, redone, viewports(proc)[6]["raw"])
        self.assertEqual(viewports(proc)[4]["conclusion_frame"], viewports(proc)[5]["conclusion_frame"],
                         "编辑之后帧号不许漂（同一帧重算）：\n%s" % viewports(proc)[5]["raw"])

    def test_the_assemble_op_names_the_pixels_it_used(self):
        proc = run_probe(*(FIXTURE + ["frame:6", "assemble"]))
        self.assertEqual(proc.returncode, 0, text_of(proc))
        step, viewport, _ = self.assert_viewport_and_timeline_invariant(
            proc, 3, previous=viewports(proc)[2])
        self.assertIn("assembly: session frame 6", step["message"], step["raw"])
        self.assertIn("viewport %sx%s" % (viewport["width"], viewport["height"]), step["message"],
                      step["raw"])
        self.assertEqual(viewport["conclusion_upload"], viewports(proc)[2]["conclusion_upload"],
                         viewport["raw"])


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
                         platform="windows", timeout=900)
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
            self.assertLessEqual(left, right, "真窗口下上传次数不许倒退：%s" % uploads)
        self.assertGreater(uploads[2], uploads[1],
                           "真窗口里从 open-motion 到 frame:5 之间**一次都没多传**：%s" % uploads)
        self.assertNotEqual(viewports(proc)[2]["upload_fingerprint"],
                            viewports(proc)[1]["upload_fingerprint"],
                            "擦到第 5 帧之后 Viewport::uploads() 的指纹没变（画面没跟着动）：\n%s"
                            % viewports(proc)[2]["raw"])
        ledger_step = steps(proc)[3]
        self.assertEqual(ledger_step["ok"], "1", ledger_step["raw"])
        self.assertIn("really uploaded", ledger_step["message"], ledger_step["raw"])
        self.assertIn("platform=windows", ledger_step["message"], ledger_step["raw"])
        self.assertEqual(ledger_step["message"].split("really uploaded ")[1].split(" times")[0],
                         viewports(proc)[3]["uploads"], ledger_step["raw"])
        self.assert_viewport_and_timeline_invariant(proc, 5, ledger="real", scene_upload="-",
                                                    timeline_has_session=False)
        self.assertEqual(viewports(proc)[5]["upload_fingerprint"], EMPTY_SCENE_FINGERPRINT,
                         "新建工程之后上传的那批字节不是空的（旧几何还在）：\n%s"
                         % viewports(proc)[5]["raw"])
        self.assertEqual(viewports(proc)[5]["upload_vertex_bytes"], "0", viewports(proc)[5]["raw"])
        self.assertIn(EMPTY_SCENE_FINGERPRINT, steps(proc)[5]["message"], steps(proc)[5]["raw"])

    def test_the_real_window_geometry_is_the_widgets_and_the_dump_agrees(self):
        proc = run_probe(*(FIXTURE + ["frame:5"]), platform="windows", timeout=900)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        line = viewports(proc)[2]
        # 视口的尺寸取**同一次探针**里的读数（[VIEWPORT] 与 [PIXELS] 报的是同一批控件）：
        # 面板的宽度会跟着界面文案走（中文一句、英文一句长度不同），拿另一次进程量的尺寸来比，
        # 判的就不是「视口与控件同源」而是「两次启动的布局一样」—— 后者不是产品的承诺。
        size = (int(line["width"]), int(line["height"]))
        pixels = [row for row in proc.stdout.splitlines() if row.startswith("[PIXELS]")][2].strip()
        self.assertIn("widget=%dx%d" % size, pixels, pixels)
        dump = run_gui("viewport_dump", "--output", dump_path("dump-real.json"),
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
        self.assertTrue(all(n in blob for n in ("mmdm_menu_file", "mmdm_menu_edit", "mmdm_menu_view", "mmdm_menu_help")), "四个菜单按 objectName 都在（界面文案走语言目录，判据不判措辞）：%s" % blob)

    def test_the_action_list_is_untouched(self):
        proc = run_probe("trigger:mmdm_action_new_project")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        found = actions(proc)
        self.assertEqual(len(found), 16, sorted(found))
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
            self.assertIn(word, blob, "未知 op 的报错里要给出**完整**语法：%s" % blob)
        helped = run_gui("--help")
        self.assertEqual(helped.returncode, 0, text_of(helped))
        self.assertNotIn("window_probe", helped.stdout, helped.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
