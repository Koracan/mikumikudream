#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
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
from account_declaration_support import accounting_line_problems, declared_a_reading  # noqa: E402

import gui_entries_support as gui_entries  # noqa: E402
from api_json_support import entry_page_text  # noqa: E402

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

BATCH_IDENTITY = re.compile(
    r"^frame:-?\d+/start:-?\d+/preview:[a-z-]+/sequence:\d+/edit:\d+/instances:\d+/vertices:\d+/indices:\d+$")



def batch_of(viewport):
    value = viewport.get("conclusion_batch_sha256")
    return value if value and value != "-" else "-"


def batches(proc):
    return {index: batch_of(line) for index, line in viewports(proc).items()}

# [STEP] 里那一格是"这一次输入怎么写的"：--op 那条路交一个动词串，脚本那条路交算子名加参数（可能带空格）。
STEP = re.compile(
    r"^\[STEP\] window op (?P<index>\d+) (?P<op>.+?) ok=(?P<ok>[01]) status=(?P<status>\S+) "
    r"action=(?P<action>\S+) command=(?P<command>\S+) account_delta=(?P<account_delta>-?\d+) "
    r"account_lines=(?P<account_lines>\d+) record_delta=(?P<record_delta>-?\d+) "
    r"record_lines=(?P<record_lines>\d+) upload=(?P<upload>\S+) viewport=(?P<viewport>\S+) "
    r"upload_vertices=(?P<upload_vertices>\d+) upload_indices=(?P<upload_indices>\d+) "
    r"upload_frame=(?P<upload_frame>\d+) state=(?P<state>.*?) "
    r"upload_error=(?P<upload_error>.*?) message=(?P<message>.*)$")
VIEWPORT = re.compile(
    r"^\[VIEWPORT\] window op (?P<index>\d+) viewport=(?P<width>\d+)x(?P<height>\d+) "
    # 票 07 给这一行加了视口在整窗图里的位置：这一格本身由 test_156 判，这里只要求它还在、形状没变。
    r"viewport_at=(?P<viewport_at>-?\d+,-?\d+) "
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
#   上传账那条具名读数里新添的几格：这一拍新建了几个缓冲、传了多少字节、凭什么跳过。
CELLS = re.compile(
    r"this batch identity=(?P<identity>.*?) "
    r"created_vertex_buffers=(?P<vertex_buffers>\d+) "
    r"created_index_buffers=(?P<index_buffers>\d+) "
    r"created_material_buffers=(?P<material_buffers>\d+) "
    r"created_world_line_buffers=(?P<world_line_buffers>\d+) "
    r"uploaded_vertex_bytes=(?P<vertex_bytes>\d+) "
    r"uploaded_index_bytes=(?P<index_bytes>\d+) "
    r"skipped=(?P<skipped>.*)$")
#   批身份里的那几个数：这一批带了多少实例、顶点与索引。
BATCH_NUMBERS = re.compile(
    r"^frame:-?\d+/start:-?\d+/preview:[a-z-]+/sequence:\d+/edit:\d+/instances:(?P<instances>\d+)/"
    r"vertices:(?P<vertices>\d+)/indices:(?P<indices>\d+)$")
#   顶点流是八格 float（位置 / 法线 / uv），索引是四字节一个的整数：顶点流的步长与索引的步长。
VERTEX_STRIDE = 32
INDEX_STRIDE = 4
ACTION_LINE = re.compile(
    r"^\[OK\]\s+window action (?P<name>\S+) found=1 objectName=(?P<objectName>\S+) "
    r"menu=(?P<menu>\S+) command=(?P<command>\S+) ticket=(?P<ticket>\d+) label=(?P<label>.*)$")

# 「这一行是不是我这一族」与「这一行长什么样」分开：前者认得出来、后者读不懂的时候要红。
STEP_SIG = re.compile(r"^\[STEP\] ")
VIEWPORT_SIG = re.compile(r"^\[VIEWPORT\] ")
TIMELINE_SIG = re.compile(r"^\[TIMELINE\] ")
ACTION_SIG = re.compile(r"^\[OK\]\s+window action ")


# 会落产物的 op 不进账：第二次调用要的是新产物。
PRODUCT_OPS = ("'save_project'", "'export_baked_vmd'", "'dump_bones'")
# timeline_dump / viewport_dump / gizmo_dump 是命令行算子，不起窗口，走不到这本账。
PRODUCT_MODES = ("--shot", "--screenshot", "--viewport-dump", "--project-save")
LAUNCHES = {}
SCRIPTS = {}


def launch_key(program, base, env):
    knobs = tuple(sorted((name, value) for name, value in env.items()
                         if name.startswith("MMDM_")))
    return (program, tuple(base), knobs, env.get("QT_QPA_PLATFORM"))


def reusable(argv, ops):
    if any(op.startswith(PRODUCT_OPS) for op in ops):
        return False
    return not any(arg in PRODUCT_MODES for arg in argv)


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


def launch(program, base, ops, env, serves_prefixes=False):
    argv = list(base)
    if ops:
        argv += ["--script", script_file(ops)]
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
    # 这一族读像素与几何，布局随文案长度变，所以统一在中文下量。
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
    return probe_launch(True, *ops, **kwargs)


def run_gui(*argv, **kwargs):
    platform = kwargs.pop("platform", "offscreen")
    if kwargs:
        raise TypeError("run_gui got an unexpected keyword argument: %r" % (kwargs,))
    program, env = probe_env(platform, {})
    return launch(program, argv, (), env)


def run_cli(*argv, **kwargs):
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


#   行在、模式读不懂 = 仪器坏了，不是这一格没有：读不懂的那一行原文必须出现在红里。
def _line_map(proc, signature, pattern, key="index"):
    out = {}
    for line in proc.stdout.splitlines():
        row = line.strip()
        if not signature.match(row):
            continue
        match = pattern.match(row)
        if match is None:
            raise AssertionError(
                "a line of this kind exists but this module's pattern cannot read it - the INSTRUMENT is broken"
                " (a cell was added, renamed or moved on the product's side), not the product; the line is:\n%s" % row)
        fields = match.groupdict()
        fields["raw"] = row
        out[int(fields[key]) if fields[key].isdigit() else fields[key]] = fields
    return out


def steps(proc):
    return _line_map(proc, STEP_SIG, STEP)


def viewports(proc):
    return _line_map(proc, VIEWPORT_SIG, VIEWPORT)


def batch_digest(proc, index):
    value = (viewports(proc).get(index) or {}).get("conclusion_batch_sha256") or "-"
    if value == "-":
        raise AssertionError("the probe printed no content digest for op #%d (the reading is"
                             " conclusion_batch_sha256 on the [VIEWPORT] row):\n%s"
                             % (index, text_of(proc)[-400:]))
    return value


def timelines(proc):
    return _line_map(proc, TIMELINE_SIG, TIMELINE)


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
    return _line_map(proc, ACTION_SIG, ACTION_LINE, key="name")


def ledger_cells_of(message):
    """上传账那条具名读数里的新格：这一拍新建了几个缓冲、传了多少字节、凭什么跳过。"""
    match = CELLS.search(message or "")
    return match.groupdict() if match else None


def ledger_expectations(viewport):
    """这一格该答什么：批身份里的那几个数，加上这一批整条顶点流与索引流的字节。"""
    identity = viewport["upload_identity"]
    match = BATCH_NUMBERS.match(identity)
    if match is None:
        return None
    numbers = match.groupdict()
    vertices = int(numbers["vertices"])
    indices = int(numbers["indices"])
    return {
        "identity": identity,
        #   这一拍是"几何没变的那一拍"：索引流、材质段与世界线都不重建、不重传（身份没变就留着
        #   上一拍那一份），顶点流每拍照旧上传而容量不变就复用那一份缓冲（Direct3D11 那一格）。
        "vertex_buffers": 0,
        "index_buffers": 0,
        "material_buffers": 0,
        "world_line_buffers": 0,
        #   顶点流传的是整条流（不是被更新的那一段）；索引流一个字节也没有再传。
        "vertex_bytes": vertices * VERTEX_STRIDE,
        "index_bytes": 0,
    }


def ledger_cell_problems(cells, expected):
    problems = []
    if cells is None:
        return ["the upload ledger's answer carries none of the cells that say what this beat rebuilt"
                " (the created vertex / index / material / world-line buffers, the uploaded vertex and"
                " index bytes, and why something was skipped)"]
    if cells["identity"] != expected["identity"]:
        problems.append("the cells name the batch %r while the ledger's last identity is %r: the answer does"
                        " not say which batch these cells belong to"
                        % (cells["identity"], expected["identity"]))
    for name, key in (("created vertex buffers", "vertex_buffers"),
                      ("created index buffers", "index_buffers"),
                      ("created material buffers", "material_buffers"),
                      ("created world-line buffers", "world_line_buffers"),
                      ("uploaded vertex bytes", "vertex_bytes"),
                      ("uploaded index bytes", "index_bytes")):
        got = int(cells[key])
        want = expected[key]
        if got != want:
            problems.append("the %s cell reads %d, expected %d" % (name, got, want))
    if not cells["skipped"].strip():
        problems.append("the skipped cell is empty: the reading does not say why something was skipped")
    return problems


def dump_camera(proc):
    text = text_of(proc)
    match = DUMP_CAMERA.search(text)
    return (match.group("aspect"), match.group("camera")) if match else (None, None)


def dump_path(name):
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    return os.path.join(TMP, name)


PROBE_ENTRY = "window_probe"
#: 帮助页里那一行"这里开始一个长名字"的形状（只读产品打印的文本）
A_PARAMETER_ROW = re.compile(r"^[ \t]+(?P<name>--[a-z][a-z0-9-]*)\b")


def rendered_parameters(entry):
    page = entry_page_text(run_gui("--help", entry), entry)
    return [match.group("name")[2:] for match in
            (A_PARAMETER_ROW.match(line) for line in page.split("\n")) if match is not None]


def help_versus_declaration_problems(entry, declared=None, helped=None):
    """帮助报的参数集合与入口声明 —— 两向对账，多一个少一个都要点名。"""
    wanted = gui_entries.declared_params_of(entry) if declared is None else declared
    shown = rendered_parameters(entry) if helped is None else helped
    problems = []
    for name in sorted(set(wanted) - set(shown)):
        problems.append("the entry %r declares --%s and its help starts no line with it: the rendering did not"
                        " keep up with the declaration" % (entry, name))
    for name in sorted(set(shown) - set(wanted)):
        problems.append("the help of %r prints --%s and the declaration gives that entry no such name: the help"
                        " says something the binary does not have" % (entry, name))
    return problems


def account_line_of_a_step(step):
    """这一次调用该落几行会话账：读的是产品那条算子的声明（读一次一行都不写，做一次恰好一行）；
    名字不是一条算子（窗口自己的 playback_ticks 那一条）就只动前台记录，会话账不动。"""
    if step["ok"] != "1":
        return 0
    name = step["command"]
    reading = declared_a_reading(name)
    if reading is None or reading:
        return 0
    return 1


FIXTURE = [call("open_model", path=FIXTURE_MODEL), call("open_motion", path=FIXTURE_MOTION)]
SCRUB = FIXTURE + [call("set_frame", frame=5), call("set_frame", frame=9), call("set_frame", frame=0)]


def setUpModule():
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

        expected = account_line_of_a_step(step) if account_delta is None else account_delta
        #   几行账读的是产品自己那条算子的声明（a_reading）：读一次一行都不写，做一次恰好一行；被框架在
        #   算子跑起来之前就拒掉的那一次仍留一行，那是拒绝记在窗口那一侧。
        problems = accounting_line_problems(step)
        self.assertEqual(problems, [], "\n".join(problems))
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
        # 判「字节变没变」只能读内容摘要；身份只答「是不是同一批」，它含只增不减的序号。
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
        proc = run_probe(*(FIXTURE + [call("set_frame", frame=5)]))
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
        proc = run_probe(*(FIXTURE + [call("set_frame", frame=5)]))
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
        proc = run_probe(*(FIXTURE + [call("set_frame", frame=5)]), platform="windows")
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
        direct = run_probe(*(FIXTURE + [call("set_frame", frame=5)]))
        walked = run_probe(*(FIXTURE + [call("set_frame", frame=frame) for frame in (1, 2, 3, 4, 5)]))
        self.assertEqual(direct.returncode, 0, text_of(direct))
        self.assertEqual(walked.returncode, 0, text_of(walked))
        straight = batch_of(viewports(direct)[2])
        self.assertRegex(straight, "^%s$" % HEX64, viewports(direct)[2]["raw"])
        self.assertEqual(straight, batch_of(viewports(walked)[6]),
                         "scrubbing straight to frame 5 and walking there yield different bytes:\n%s\n%s"
                         % (viewports(direct)[2]["raw"], viewports(walked)[6]["raw"]))
        rewound = run_probe(*(FIXTURE + [call("set_frame", frame=5), call("set_frame", frame=8),
                                          call("set_frame", frame=5)]))
        self.assertEqual(rewound.returncode, 0, text_of(rewound))
        self.assertEqual(batch_of(viewports(rewound)[4]), straight,
                         "after 5 -> 8 -> 5 what was handed over is not the bytes of frame 5 (on a frame-cache hit the evaluator is still sitting on frame 8 "
                         "-- this is exactly the false green this ticket measured on the window path):\n%s" % viewports(rewound)[4]["raw"])

    def test_the_frame_cache_only_accelerates_bit_for_bit(self):
        ops = [call("set_frame", frame=frame) for frame in (5, 8, 2, 5)]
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
        proc = run_probe(*(FIXTURE + [call("set_frame", frame=5), call("play", ticks=3)]))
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
        proc = run_probe(*(FIXTURE + [call("set_frame", frame=FIXTURE_END), call("play", ticks=3)]))
        self.assertEqual(proc.returncode, 0, text_of(proc))
        _, view, time = self.assert_viewport_and_timeline_invariant(proc, 3,
                                                                  previous=viewports(proc)[2])
        self.assertEqual(view["conclusion_frame"], str(FIXTURE_END), view["raw"])
        self.assertEqual(time["frame"], str(FIXTURE_END), time["raw"])
        self.assertEqual(time["playing"], "0", time["raw"])

    def test_the_live_end_follows_the_edit(self):
        model = os.path.relpath(gt.require_miku(), ROOT)
        tail = "assets/fixtures/shrinkable-tail.vmd"
        clean = run_probe(call("open_model", path=model), call("open_motion", path=tail), call("set_frame", frame=0))
        self.assertEqual(clean.returncode, 0, text_of(clean))
        shrunk = run_probe(call("open_model", path=model), call("open_motion", path=tail), call("set_frame", frame=0),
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
        proc = run_probe(call("open_model", path=model), call("open_motion", path=motion),
                         call("set_frame", frame=0), call("set_frame", frame=10))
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
        proc = run_probe(*(FIXTURE + [call("select_bone", index=BONE_PIVOT), call("set_frame", frame=0),
                                      call("edit_pose", component="pz", value=2), call("undo"), call("redo")]))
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
        proc = run_probe(*(FIXTURE + [call("set_frame", frame=6), call("appearance")]))
        self.assertEqual(proc.returncode, 0, text_of(proc))
        step, viewport, _ = self.assert_viewport_and_timeline_invariant(
            proc, 3, previous=viewports(proc)[2])
        #   票 05：同一批装配只剩 appearance 一个答案，所以这一条读它的那一句。
        self.assertIn("appearance: frame 6", step["message"], step["raw"])
        self.assertEqual(step["command"], "appearance", step["raw"])
        pixels = [row for row in proc.stdout.splitlines() if row.startswith("[PIXELS]")][3]
        self.assertIn("widget=%sx%s" % (viewport["width"], viewport["height"]), pixels, pixels)
        self.assertIn("matched=1", pixels,
                      "the pixels this assembly used are not the widget's own pair:\n%s" % pixels)
        self.assertEqual(batch_of(viewport), batch_of(viewports(proc)[2]), viewport["raw"])


class FailurePathTest(ProbeCase):
    def test_assembling_without_a_session_is_refused_by_name(self):
        proc = run_probe(call("appearance"))
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        step, viewport, _ = self.assert_viewport_and_timeline_invariant(
            proc, 0, ok=False, status="refused", words=("appearance", "no scene"),
            scene_upload="-", timeline_has_session=False)
        self.assertEqual(step["command"], "appearance", step["raw"])
        self.assertEqual(viewport["conclusion_upload"], "-", viewport["raw"])

    def test_assembling_after_a_new_project_does_not_leave_a_scene(self):
        proc = run_probe(call("open_model", path=FIXTURE_MODEL), call("trigger_action", action="mmdm_action_new_project"),
                         call("appearance"))
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assert_viewport_and_timeline_invariant(
            proc, 2, ok=False, status="refused", words=("no scene",), previous=viewports(proc)[1],
            scene_upload="-", timeline_has_session=False)

    def test_a_frame_out_of_range_is_refused_by_name(self):
        proc = run_probe(*(FIXTURE + [call("set_frame", frame=FIXTURE_END + 1)]))
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assert_viewport_and_timeline_invariant(
            proc, 2, ok=False, status="refused",
            words=("frame %d is not in" % (FIXTURE_END + 1), "[0, %d]" % FIXTURE_END),
            previous=viewports(proc)[1])
        self.assertEqual(viewports(proc)[2]["session_frame"], "0", viewports(proc)[2]["raw"])

    def test_playing_without_a_session_is_refused_by_name(self):
        proc = run_probe(call("play", ticks=3))
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assert_viewport_and_timeline_invariant(
            proc, 0, ok=False, status="refused", words=("play", "no session yet"))

    def test_asking_for_the_real_upload_ledger_offscreen_is_refused_by_name(self):
        proc = run_probe(*(FIXTURE + [call("set_frame", frame=5), call("viewport_ledger")]))
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        step, viewport, _ = self.assert_viewport_and_timeline_invariant(
            proc, 3, ok=False, status="refused",
            words=("needs a REAL WINDOW", "offscreen", "NOT ONE upload happens",
                             "An empty ledger is NOT green"),
            previous=viewports(proc)[2], ledger="unavailable(offscreen)")
        self.assertEqual(viewport["uploads"], "0", viewport["raw"])
        self.assertEqual(step["command"], "viewport_ledger", step["raw"])

    def test_the_help_reports_exactly_the_parameters_the_entry_declares(self):
        #   票 10：这一条原先判的是"拒绝文本给出完整语法"（那套动词的语法随 --op 一起退役）。换成同一处
        #   参数面的另一头：帮助报的参数集合 == 入口声明，两向都判。
        problems = help_versus_declaration_problems(PROBE_ENTRY)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_name_only_one_side_knows_turns_that_comparison_red(self):
        declared = gui_entries.declared_params_of(PROBE_ENTRY) + ["zz-not-declared"]
        shown = rendered_parameters(PROBE_ENTRY) + ["zz-not-rendered"]
        problems = help_versus_declaration_problems(PROBE_ENTRY, declared=declared, helped=shown)
        joined = "\n".join(problems)
        self.assertEqual(len(problems), 2, joined)
        self.assertIn("zz-not-declared", joined, joined)
        self.assertIn("zz-not-rendered", joined, joined)


class RealWindowUploadTest(ProbeCase):
    def test_the_uploads_follow_the_scrub_and_clear_on_new_project(self):
        proc = run_probe(*(FIXTURE + [call("set_frame", frame=5), call("viewport_ledger"),
                                     call("trigger_action", action="mmdm_action_new_project"),
                                     call("viewport_ledger")]),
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
        self.assertEqual(viewports(proc)[5]["upload_identity"], "-", viewports(proc)[5]["raw"])
        self.assertEqual(viewports(proc)[5]["upload_vertex_bytes"], "0", viewports(proc)[5]["raw"])
        self.assertNotRegex(steps(proc)[5]["message"], HEX64, steps(proc)[5]["raw"])

    def test_the_real_window_geometry_is_the_widgets_and_the_dump_agrees(self):
        proc = run_probe(*(FIXTURE + [call("set_frame", frame=5)]), platform="windows")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        line = viewports(proc)[2]
        # 尺寸取同一次探针的读数：面板宽度跟着文案走，跨进程比就变成比两次布局。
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
        proc = run_probe(call("trigger_action", action="mmdm_action_new_project"))
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        found = actions(proc)
        self.assertEqual(len(found), 23, sorted(found))
        self.assertIn("mmdm_action_view_gizmo", found, sorted(found))
        self.assertIn("mmdm_action_view_grid", found, sorted(found))
        self.assertIn("mmdm_action_view_axes", found, sorted(found))
        self.assertIn("mmdm_action_view_align_camera", found, sorted(found))
        self.assertEqual(found["mmdm_action_export_baked_vmd"]["ticket"], "0",
                         found["mmdm_action_export_baked_vmd"])
        self.assertNotIn("this is not implemented yet (ticket 05)", blob, blob)
        names = [action["objectName"] for action in found.values()]
        for op_name in ("assemble", "ledger", "play"):
            self.assertNotIn(op_name, names, names)

    def test_the_entry_stays_internal_and_out_of_the_user_facing_help(self):
        helped = run_gui("--help")
        self.assertEqual(helped.returncode, 0, text_of(helped))
        self.assertNotIn("window_probe", helped.stdout, helped.stdout)




class UploadLedgerCellsTest(ProbeCase):
    """上传账那条具名读数答出这一拍重建了什么（真窗口那一半：无头那一份照旧具名拒绝）。"""

    LEDGER_OPS = FIXTURE + [call("set_frame", frame=5), call("viewport_ledger"),
                            call("trigger_action", action="mmdm_action_new_project"),
                            call("viewport_ledger")]

    def the_real_ledger(self):
        proc = run_probe(*self.LEDGER_OPS, platform="windows")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        step = steps(proc).get(3)
        viewport = viewports(proc).get(3)
        self.assertIsNotNone(step, "the probe printed no [STEP] line for the ledger op:\n%s" % text_of(proc))
        self.assertIsNotNone(viewport, "the probe printed no [VIEWPORT] line for the ledger op:\n%s" % text_of(proc))
        return step, viewport

    def test_the_ledger_answers_what_this_beat_rebuilt(self):
        step, viewport = self.the_real_ledger()
        expected = ledger_expectations(viewport)
        self.assertIsNotNone(expected, "the ledger's last identity is not a batch identity: %s" % viewport["raw"])
        #   前提（判据自报射程）：这一拍得是"拿到几何之后的那一拍"，不是第一次拿到几何的那一拍。
        self.assertGreaterEqual(int(viewport["uploads"]), 3,
                                "this run uploaded %s time(s): the record the ledger answers has to be a beat"
                                " AFTER the first one that carried the geometry, otherwise those cells would"
                                " answer that first beat and not the beat after it" % viewport["uploads"])
        #   旧格没改义：这一批的顶点字节仍然是整条流（顶点个数 × 顶点流的步长），不是被上传的那一段。
        self.assertEqual(int(viewport["upload_vertex_bytes"]), expected["vertex_bytes"],
                         "the vertex bytes of this batch are %s, expected the whole stream (%d bytes):\n%s"
                         % (viewport["upload_vertex_bytes"], expected["vertex_bytes"], viewport["raw"]))
        problems = ledger_cell_problems(ledger_cells_of(step["message"]), expected)
        self.assertEqual(problems, [], "\n".join(problems) + "\n" + step["raw"])

    def test_a_wrong_cell_is_red_and_names_the_number_it_read(self):
        step, viewport = self.the_real_ledger()
        expected = ledger_expectations(viewport)
        doctored = re.sub(r"created_vertex_buffers=\d+", "created_vertex_buffers=99", step["message"])
        self.assertNotEqual(doctored, step["message"],
                            "the doctored reading is the very same reading: nothing was filled wrong")
        problems = ledger_cell_problems(ledger_cells_of(doctored), expected)
        self.assertTrue(problems, "a cell that reads 99 instead of the number of buffers this beat really"
                              " created is green: this criterion cannot see a wrong number")
        self.assertIn("99", " ".join(problems), "\n".join(problems))
        #   索引流那一格是同一件事：这一拍它该是 0（没变就不重建），填错要红。
        doctored_index = re.sub(r"created_index_buffers=\d+", "created_index_buffers=5", step["message"])
        self.assertNotEqual(doctored_index, step["message"],
                            "the doctored reading is the very same reading: nothing was filled wrong")
        problems = ledger_cell_problems(ledger_cells_of(doctored_index), expected)
        self.assertTrue(problems, "a cell that reads 5 instead of the 0 index buffers this beat really created"
                              " is green: this criterion cannot see a wrong number")
        self.assertIn("5", " ".join(problems), "\n".join(problems))

if __name__ == "__main__":
    unittest.main(verbosity=2)
