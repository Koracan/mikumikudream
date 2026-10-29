#!/usr/bin/env python3
"""削过（票 05）：原来这里钉的是2 条英文句子断言（例如「size + visibility checked on 8 of them」）；措辞不是产品面（PHILOSOPHY「判据只判事实」、test-disciplines §7/§8），删了的那一半，退出码与答案里的格子留下；产品若把这句话变成答案里的 code 格或标记，理由那一半可以重新立。
票 18 削过：真窗口那一份的几何（与无头那一份同一事实）、「appearance 那一步点名了它用的像素」（判的是那句话）、三条无会话 / 新工程 / 无会话播放的拒绝（同一件坏事的三个前提）、帮助两向对账的反证臂、真窗口几何与 dump 再判一次、两条窗口契约（15 个控件、23 条动作 —— 计数锚点与旧物已删）、上传账那一条把数字改坏的反证。重新立的条件：控件与动作清单进机读出口，或上传账那几格换成产品自报的形状读数。
票 03 削过：三条读数（[STEP] / [VIEWPORT] / [TIME-VIEW]）与批身份改成按具名格取，产品合法加一格不再让整个模块红；删了帮助与声明两向对账、会话账「读一次零行、做一次一行」的同义反复、以及措辞断言（播放、越界帧、离屏账、真窗口的上传次数那句）。重新立的条件：那些措辞变成答案里的具名格（例如一次拒绝的 cause），或产品自报一次调用该落几行账的形状。
"""
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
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
from door_support import door  # noqa: E402

import tmp_root

FIXTURE_MODEL = "assets/fixtures/single-joint-pendulum.pmx"
FIXTURE_MOTION = "assets/fixtures/single-joint-pendulum.vmd"
BONE_PIVOT = 1
FIXTURE_END = 40

TMP = tmp_root.tmp_dir("t62-viewport-timeline")

INJECTIONS = ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_TIMELINE_SHRINK_LAST_FRAME",
              "MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE",
              "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS", "MMDM_RESTORE_BYPASS",
              "MMDM_TAKEOVER_BYPASS", "MMDM_VIEWPORT_CORRUPT_VERTEX", "MMDM_RHI_BACKEND",
              "MMDM_WINDOW_NO_FRAME_CACHE")

HEX64 = r"[0-9a-f]{64}"

#   批身份是"名字:值"用 / 连起来的一串：这里按名字取域。多一个域是合法加法，不在判据里。
#   票 05 起尾部还有一格逐实例身份（poses:模型号=姿态号,...）：它答的不是"整批一个号"，所以不在 IDENTITY_NUMBERS
#   那几个整数格里，但它是一批身份的一部分 —— 少了它这一串说的就不是这一批字节。
IDENTITY_CELLS = ("frame", "start", "preview", "pose", "edit", "instances", "vertices", "indices", "poses")
IDENTITY_NUMBERS = ("frame", "start", "pose", "edit", "instances", "vertices", "indices")


def batch_of(viewport):
    value = viewport.get("conclusion_batch_sha256")
    return value if value and value != "-" else "-"


def batches(proc):
    return {index: batch_of(line) for index, line in viewports(proc).items()}


def identity_cells(text):
    """批身份那一串里的具名域：名字到值。不认识的域跳过。"""
    cells = {}
    for fragment in (text or "").split("/"):
        name, colon, value = fragment.partition(":")
        if colon and name:
            cells[name] = value
    return cells


def identity_problems(identity):
    """这一串是不是一批的身份：那几个域都在，那几个数是数。多一个域不是问题。"""
    cells = identity_cells(identity)
    problems = ["the batch identity %r carries no %r domain: it does not say which batch this is"
                % (identity, name) for name in IDENTITY_CELLS if name not in cells]
    for name in IDENTITY_NUMBERS:
        if name in cells and re.match(r"^-?\d+$", cells[name]) is None:
            problems.append("the %r domain of the batch identity reads %r, and that is not a whole number (%r)"
                            % (name, cells[name], identity))
    return problems


#   一行读数里的具名格，按产品印出来的顺序写：读法只认名字，段里有几格不是判据的事实。
#   state / upload_error / message / error 这几格的值里有空格，取到下一个认得的格名为止。
SPACED_CELLS = frozenset(("state", "upload_error", "message", "error"))
STEP_CELLS = ("ok", "status", "action", "command", "account_delta", "account_lines", "record_delta",
              "record_lines", "upload", "viewport", "upload_vertices", "upload_indices", "upload_frame",
              "state", "upload_error", "message")
VIEWPORT_CELLS = ("viewport", "viewport_at", "session_frame", "scene_frame", "scene_upload", "conclusion_frame",
                  "conclusion_upload", "conclusion_batch_sha256", "aspect", "camera", "uploads", "upload_identity",
                  "upload_frame", "upload_vertex_bytes", "upload_bone_matrix_bytes", "upload_bone_matrix_rows",
                  "upload_morph_weight_bytes", "dirty", "ledger", "flushed")
TIME_VIEW_CELLS = ("cursor", "frame", "session_frame", "matched", "start", "end", "load_end", "playing",
                   "has_session", "rows", "zoom", "scroll", "filter_all", "line_x", "cache", "error")
GUI_VIEWPORT_CELLS = ("requested", "backend")

#   [STEP] 那一格是"这一次输入怎么写的"：--op 那条路交一个动词串，脚本那条路交算子名加参数（可能带空格）。
#   头只读到这里为止，后面按具名格读。
STEP_HEAD = re.compile(r"^\[STEP\] window op (?P<index>-?\d+) (?P<op>.*?) (?=ok=)")
VIEWPORT_HEAD = re.compile(r"^\[VIEWPORT\] window op (?P<index>-?\d+) ")
TIME_VIEW_HEAD = re.compile(r"^\[TIME-VIEW\] window op (?P<index>-?\d+) ")
GUI_VIEWPORT_HEAD = re.compile(r"^\[OK\] gui viewport: ")
PROBE_INFO = re.compile(
    r"^\[INFO\] gui window probe: platform=(?P<platform>\S+) window=(?P<window>\S+) "
    r"viewport=(?P<width>\d+)x(?P<height>\d+) ")
SMOKE_VIEWPORT = re.compile(
    r"^\[OK\]\s+mmdm_viewport \[[^\]]*\]: visible=1 size=(?P<width>\d+)x(?P<height>\d+)$")
DUMP_CAMERA = re.compile(
    r"aspect=(?P<aspect>\S+) camera_matrix_sha256=(?P<camera>[0-9a-f]{64})")
#   上传账那条具名读数：从 "this batch " 之后取名字到值的映射。格与格之间是"一个空格 + 下一个格名"，
#   最后一格 skipped 的值是一整句话（里面有空格），所以不按空白硬切；这一段里有几格不是判据的事实。
LEDGER_MARKER = "this batch "
CELL_NAME = re.compile(r"^[a-z_]+$")
#   批身份里的那几个数：这一批带了多少实例、顶点与索引，以及尾部那一格逐实例身份。
BATCH_NUMBERS = re.compile(
    r"^frame:-?\d+/start:-?\d+/preview:[a-z-]+/pose:\d+/edit:\d+/instances:(?P<instances>\d+)/"
    r"vertices:(?P<vertices>\d+)/indices:(?P<indices>\d+)/poses:(?P<poses>-|\d+=\d+(?:,\d+=\d+)*)$")

# 「这一行是不是我这一族」与「这一行长什么样」分开：前者认得出来、后者读不懂的时候要红。
STEP_SIG = re.compile(r"^\[STEP\] ")
VIEWPORT_SIG = re.compile(r"^\[VIEWPORT\] ")
TIME_VIEW_SIG = re.compile(r"^\[TIME-VIEW\] ")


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
    base = ["python"]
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


def _cell_start(row, name, cursor):
    """格名前面得是一个空格（或者就从这里起）：这样 upload= 不会认领 upload_identity= 里那一段。"""
    marker = name + "="
    at = row.find(marker, cursor)
    while at >= 0:
        if at == cursor or row[at - 1] == " ":
            return at
        at = row.find(marker, at + 1)
    return -1


def named_cells(row, start, names):
    """这一行里认得的具名格：名字到值。不认识的格跳过；缺一个认得的格就是读不懂这一行。"""
    found = []
    cursor = start
    for name in names:
        at = _cell_start(row, name, cursor)
        if at < 0:
            continue
        found.append((name, at + len(name) + 1))
        cursor = found[-1][1]
    cells = {}
    for position, (name, value_start) in enumerate(found):
        if name in SPACED_CELLS:
            end = len(row) if position + 1 == len(found) else \
                found[position + 1][1] - len(found[position + 1][0]) - 1
            cells[name] = row[value_start:end].strip()
        else:
            end = row.find(" ", value_start)
            cells[name] = row[value_start:len(row) if end < 0 else end]
    missing = [name for name in names if name not in cells]
    if missing:
        raise AssertionError(
            "a line of this kind exists but it carries no %s: the INSTRUMENT is broken (a cell this module reads was"
            " renamed or dropped on the product's side), not the product; the line is:\n%s"
            % (", ".join(repr(name) for name in missing), row))
    return cells


#   行在、读法读不懂 = 仪器坏了，不是这一格没有：读不懂的那一行原文必须出现在红里。
def _line_map(proc, signature, head, names, key="index"):
    out = {}
    for line in proc.stdout.splitlines():
        row = line.strip()
        if not signature.match(row):
            continue
        opening = head.match(row)
        if opening is None:
            raise AssertionError(
                "a line of this kind exists but this module cannot read even its first cells - the INSTRUMENT is"
                " broken, not the product; the line is:\n%s" % row)
        fields = named_cells(row, opening.end(), names)
        fields.update(opening.groupdict())
        fields["raw"] = row
        out[int(fields[key]) if fields[key].isdigit() else fields[key]] = fields
    return out


def steps(proc):
    return _line_map(proc, STEP_SIG, STEP_HEAD, STEP_CELLS)


def viewports(proc):
    out = _line_map(proc, VIEWPORT_SIG, VIEWPORT_HEAD, VIEWPORT_CELLS)
    for line in out.values():
        width, separator, height = line["viewport"].partition("x")
        if not separator or not width.isdigit() or not height.isdigit():
            raise AssertionError(
                "the 'viewport' cell of this row reads %r and that is not WIDTHxHEIGHT - the INSTRUMENT is broken,"
                " not the product; the line is:\n%s" % (line["viewport"], line["raw"]))
        line["width"] = width
        line["height"] = height
    return out


def batch_digest(proc, index):
    value = (viewports(proc).get(index) or {}).get("conclusion_batch_sha256") or "-"
    if value == "-":
        raise AssertionError("the probe printed no content digest for op #%d (the reading is"
                             " conclusion_batch_sha256 on the [VIEWPORT] row):\n%s"
                             % (index, text_of(proc)[-400:]))
    return value


def timelines(proc):
    return _line_map(proc, TIME_VIEW_SIG, TIME_VIEW_HEAD, TIME_VIEW_CELLS)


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


def gui_viewport_cells(proc):
    """真窗口自报的那一行视口后端：requested= 与 backend= 两格。"""
    for line in proc.stdout.splitlines():
        row = line.strip()
        opening = GUI_VIEWPORT_HEAD.match(row)
        if opening is not None:
            cells = named_cells(row, opening.end(), GUI_VIEWPORT_CELLS)
            cells["raw"] = row
            return cells
    return None


def ledger_cells_of(message):
    """上传账那条具名读数里的格：名字到值。这一段之前那几句（传了几次、身份是哪一批）不读。

    键就是产品印出来的名字（created_vertex_buffers / uploaded_vertex_bytes ...），这里不做重命名：
    判据读的是产品自己的读数，不是本模块给它起的别名。"""
    text = message or ""
    start = text.find(LEDGER_MARKER)
    if start < 0:
        return None
    cells = {}
    for fragment in re.split(r" (?=[a-z_]+=)", text[start + len(LEDGER_MARKER):].strip()):
        name, equals, value = fragment.partition("=")
        if equals and CELL_NAME.match(name):
            cells[name] = value
    return cells


def ledger_expectations(viewport):
    """这一拍该答什么：这一批是哪一批，以及没变的那几族不重建、不重传。"""
    identity = viewport["upload_identity"]
    if identity_problems(identity):
        return None
    return {
        "identity": identity,
        #   这一拍是"几何没变的那一拍"：索引流、材质段与世界线都不重建、不重传（身份没变就留着
        #   上一拍那一份），顶点流每拍照旧上传而容量不变就复用那一份缓冲（Direct3D11 那一格）。
        "created_vertex_buffers": 0,
        "created_index_buffers": 0,
        "created_material_buffers": 0,
        "created_world_line_buffers": 0,
        #   索引流一个字节也没有再传。
        "uploaded_index_bytes": 0,
    }


#   这一条读的是这几格各自的值。名单是"我要读哪几格"，不是"这一段该有几格"：
#   这一拍多答一格（合法的加法）不在这里判。
#   这一条不读 uploaded_vertex_bytes：上传账答的是最后一拍，而一次重画可以合法地再记一拍缓存命中
#   （身份没变、字节已经在设备上，那一格就是 0）。最后一拍是不是带几何那一拍不由产品说出来，所以
#   这一格在这里没有确定的期望值；整条流的字节由 test_177 在它自己那一拍上判。
NAMED_LEDGER_CELLS = (
    ("created vertex buffers", "created_vertex_buffers"),
    ("created index buffers", "created_index_buffers"),
    ("created material buffers", "created_material_buffers"),
    ("created world-line buffers", "created_world_line_buffers"),
    ("uploaded index bytes", "uploaded_index_bytes"),
)


def ledger_cell_problems(cells, expected):
    problems = []
    if cells is None:
        return ["the upload ledger's answer carries no 'this batch ' reading at all: it does not say what this"
                " beat rebuilt (the created vertex / index / material / world-line buffers, the uploaded vertex"
                " and index bytes, and why something was skipped)"]
    if "identity" not in cells:
        problems.append("the upload ledger's answer carries no 'identity' cell: the answer does not say which"
                        " batch these cells belong to")
    elif cells["identity"] != expected["identity"]:
        problems.append("the cells name the batch %r while the ledger's last identity is %r: the answer does"
                        " not say which batch these cells belong to"
                        % (cells["identity"], expected["identity"]))
    for label, key in NAMED_LEDGER_CELLS:
        if key not in cells:
            problems.append("the upload ledger's answer carries no %r cell (%s): the reading does not say"
                            " what this beat rebuilt" % (key, label))
        elif not cells[key].isdigit():
            problems.append("the %s cell reads %r, and that is not a whole number (%s)"
                            % (label, cells[key], key))
        elif int(cells[key]) != expected[key]:
            problems.append("the %s cell reads %s, expected %d" % (label, cells[key], expected[key]))
    if "skipped" not in cells:
        problems.append("the upload ledger's answer carries no 'skipped' cell: the reading does not say why"
                        " something was skipped")
    elif not cells["skipped"].strip():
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


def state_cells(text):
    """会话状态那一串里的具名格：名字到值。引号里的空格不算分隔（模型名与工程路径里可以有空格）。"""
    cells = {}
    field = ""
    quoted = False
    for character in text + " ":
        if character == "'":
            quoted = not quoted
        if character == " " and not quoted:
            name, equals, value = field.partition("=")
            if equals:
                cells[name] = value
            field = ""
            continue
        field += character
    return cells


FIXTURE = [call(name, **params) for name, params in door(FIXTURE_MODEL, FIXTURE_MOTION)]
FIRST_OP = len(FIXTURE)
SCRUB = FIXTURE + [call("set_frame", frame=5), call("set_frame", frame=9), call("set_frame", frame=0)]


def setUpModule():
    warm_probe(*SCRUB)


class ProbeCase(unittest.TestCase):
    def assert_viewport_and_timeline_invariant(self, proc, index, *, previous=None, ok=True,
                                               status=None,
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
        self.assertIsNotNone(timeline, "op #%d is missing its [TIME-VIEW] line:\n%s" % (index, blob))

        self.assertEqual(step["ok"], "1" if ok else "0", step["raw"])
        if status is not None:
            self.assertEqual(step["status"], status, step["raw"])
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
            problems = identity_problems(viewport["conclusion_upload"])
            self.assertEqual(problems, [], "\n".join(problems) + "\n" + viewport["raw"])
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
                problems = identity_problems(viewport["upload_identity"])
                self.assertEqual(problems, [], "\n".join(problems) + "\n" + viewport["raw"])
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
        #   这一条比的是"两边装配出同一台相机"：命令行那条入口（viewport_dump --model --motion）把这份文件的两半都装上，
        #   所以探针这边也要走镜头门装一次镜头轨 —— 一个场景的镜头轨只有 open_camera 写它，门自己不会顺手带。
        proc = run_probe(*(FIXTURE + [call("open_camera", path=FIXTURE_MOTION), call("set_frame", frame=5)]))
        self.assertEqual(proc.returncode, 0, text_of(proc))
        line = viewports(proc)[FIRST_OP + 1]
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


class ScrubbingTest(ProbeCase):
    def test_scrubbing_moves_the_bytes_and_the_widget_follows(self):
        proc = run_probe(*SCRUB)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        previous = None
        seen = []
        for index in range(len(SCRUB)):
            _, viewport, _ = self.assert_viewport_and_timeline_invariant(
                proc, index, previous=previous)
            if batch_of(viewport) != "-":
                seen.append(batch_of(viewport))
            previous = viewport
        self.assertGreaterEqual(len(set(seen)), 3,
                                "not a single scrub changed the upload batch (the image does not follow): %s" % seen)
        self.assertNotEqual(batch_of(viewports(proc)[FIRST_OP]),
                            batch_of(viewports(proc)[FIRST_OP + 1]), "the bytes of frame 5 and frame 9 are the same?")

    def test_scrubbing_to_n_equals_running_from_the_start_to_n(self):
        direct = run_probe(*(FIXTURE + [call("set_frame", frame=5)]))
        walked = run_probe(*(FIXTURE + [call("set_frame", frame=frame) for frame in (1, 2, 3, 4, 5)]))
        self.assertEqual(direct.returncode, 0, text_of(direct))
        self.assertEqual(walked.returncode, 0, text_of(walked))
        straight = batch_of(viewports(direct)[FIRST_OP])
        self.assertRegex(straight, "^%s$" % HEX64, viewports(direct)[FIRST_OP]["raw"])
        self.assertEqual(straight, batch_of(viewports(walked)[FIRST_OP + 4]),
                         "scrubbing straight to frame 5 and walking there yield different bytes:\n%s\n%s"
                         % (viewports(direct)[FIRST_OP]["raw"], viewports(walked)[FIRST_OP + 4]["raw"]))
        rewound = run_probe(*(FIXTURE + [call("set_frame", frame=5), call("set_frame", frame=8),
                                          call("set_frame", frame=5)]))
        self.assertEqual(rewound.returncode, 0, text_of(rewound))
        self.assertEqual(batch_of(viewports(rewound)[FIRST_OP + 2]), straight,
                         "after 5 -> 8 -> 5 what was handed over is not the bytes of frame 5 (on a frame-cache hit the evaluator is still sitting on frame 8 "
                         "-- this is exactly the false green this ticket measured on the window path):\n%s" % viewports(rewound)[FIRST_OP + 2]["raw"])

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
        _, play_view, play_time = self.assert_viewport_and_timeline_invariant(proc, FIRST_OP + 1,
                                                                            previous=viewports(proc)[FIRST_OP],
                                                                            advanced_by=3)
        self.assertEqual(play_view["conclusion_frame"], "8", play_view["raw"])
        self.assertEqual(play_time["frame"], "8", play_time["raw"])
        self.assertEqual(play_time["playing"], "0", play_time["raw"])
        self.assertNotEqual(batch_digest(proc, FIRST_OP + 1), batch_digest(proc, FIRST_OP),
                            "playing on from frame 5 to frame 8 has to hand over other bytes: %s"
                            % play_view["raw"])

    def test_playback_pauses_at_the_live_end(self):
        proc = run_probe(*(FIXTURE + [call("set_frame", frame=FIXTURE_END), call("play", ticks=3)]))
        self.assertEqual(proc.returncode, 0, text_of(proc))
        _, view, time = self.assert_viewport_and_timeline_invariant(proc, 4,
                                                                  previous=viewports(proc)[3])
        self.assertEqual(view["conclusion_frame"], str(FIXTURE_END), view["raw"])
        self.assertEqual(time["frame"], str(FIXTURE_END), time["raw"])
        self.assertEqual(time["playing"], "0", time["raw"])

    def test_the_live_end_follows_the_edit(self):
        model = os.path.relpath(gt.require_miku(), ROOT)
        tail = "assets/fixtures/shrinkable-tail.vmd"
        opened = [call(name, **params) for name, params in door(model, tail)]
        clean = run_probe(*(opened + [call("set_frame", frame=0)]))
        self.assertEqual(clean.returncode, 0, text_of(clean))
        shrunk = run_probe(*(opened + [call("set_frame", frame=0)]),
                           env={"MMDM_TIMELINE_SHRINK_LAST_FRAME": "1"})
        self.assertEqual(shrunk.returncode, 0, text_of(shrunk))
        before = timelines(clean)[3]
        after = timelines(shrunk)[3]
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
        opened = [call(name, **params) for name, params in door(model, motion)]
        proc = run_probe(*(opened + [call("set_frame", frame=0), call("set_frame", frame=10)]))
        self.assertEqual(proc.returncode, 0, text_of(proc))
        previous = None
        for index in range(5):
            _, viewport, _ = self.assert_viewport_and_timeline_invariant(proc, index, previous=previous)
            previous = viewport
        bones = state_cells(steps(proc)[1]["state"]).get("bones")
        self.assertEqual(bones, "206",
                         "the real character's state says bones=%s (206 expected: the asset's own bone count),"
                         " the state is:\n%s" % (bones, steps(proc)[1]["state"]))
        self.assertNotEqual(batch_of(viewports(proc)[3]), batch_of(viewports(proc)[4]),
                            "the bytes of frame 0 and frame 10 of the real asset are the same?")


class EditReassemblyTest(ProbeCase):
    def test_an_edit_and_its_undo_reassemble_at_the_same_frame(self):
        proc = run_probe(*(FIXTURE + [call("select_bone", index=BONE_PIVOT), call("set_frame", frame=0),
                                      call("edit_pose", component="pz", value=2), call("undo"), call("redo")]))
        self.assertEqual(proc.returncode, 0, text_of(proc))
        previous = None
        for index in range(3, 8):
            _, viewport, _ = self.assert_viewport_and_timeline_invariant(proc, index, previous=previous)
            previous = viewport
        seen = batches(proc)
        before = seen[4]
        edited = seen[5]
        undone = seen[6]
        redone = seen[7]
        self.assertNotEqual(before, edited,
                            "after changing a number the upload batch did not change (the edit did not invalidate the cache and the world => "
                            "the image still shows the pre-edit copy):\n%s" % viewports(proc)[5]["raw"])
        self.assertEqual(before, undone,
                         "after the undo it did not return byte-for-byte to the copy from before the change:\n%s" % viewports(proc)[6]["raw"])
        self.assertEqual(edited, redone, viewports(proc)[7]["raw"])
        self.assertEqual(viewports(proc)[5]["conclusion_frame"], viewports(proc)[6]["conclusion_frame"],
                         "after the edit the frame number must not drift (the same frame recomputed):\n%s" % viewports(proc)[6]["raw"])


class FailurePathTest(ProbeCase):
    def test_a_frame_out_of_range_is_refused_by_name(self):
        proc = run_probe(*(FIXTURE + [call("set_frame", frame=FIXTURE_END + 1)]))
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assert_viewport_and_timeline_invariant(
            proc, 3, ok=False, status="refused", previous=viewports(proc)[2])
        self.assertEqual(viewports(proc)[3]["session_frame"], "0", viewports(proc)[3]["raw"])

    def test_asking_for_the_real_upload_ledger_offscreen_is_refused_by_name(self):
        proc = run_probe(*(FIXTURE + [call("set_frame", frame=5), call("viewport_ledger")]))
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        step, viewport, _ = self.assert_viewport_and_timeline_invariant(
            proc, 4, ok=False, status="refused",
            previous=viewports(proc)[3], ledger="unavailable(offscreen)")
        self.assertEqual(viewport["uploads"], "0", viewport["raw"])
        self.assertEqual(step["command"], "viewport_ledger", step["raw"])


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
        backend = gui_viewport_cells(proc)
        self.assertIsNotNone(backend, "the real window printed no '[OK] gui viewport:' line:\n%s" % blob)
        self.assertEqual(backend["backend"], "D3D11",
                         "the real window drew on backend=%s and this arm asks the D3D11 one: %s"
                         % (backend["backend"], backend["raw"]))
        uploads = []
        for index in range(7):
            _, viewport, _ = self.assert_viewport_and_timeline_invariant(proc, index, ledger="real")
            uploads.append(int(viewport["uploads"]))
        for left, right in zip(uploads, uploads[1:]):
            self.assertLessEqual(left, right, "in the real window the upload count must not go backwards: %s" % uploads)
        self.assertGreater(uploads[3], uploads[2],
                           "in the real window from open-motion to frame:5 it **did not upload even once** more: %s" % uploads)
        self.assertNotEqual(batch_digest(proc, 3), batch_digest(proc, 2),
                            "after scrubbing to frame 5 the bytes to upload did not change (the image did not"
                            " follow):\n%s" % viewports(proc)[3]["raw"])
        ledger_step = steps(proc)[4]
        self.assertEqual(ledger_step["ok"], "1", ledger_step["raw"])
        #   新建工程之后窗口手里那一批是**空工程自己那一帧**（实例 0、0 顶点）：这一批把"一起来就是一份
        #   空工程"立成规矩之后，新建工程不再丢掉会话语义，所以"手里什么都没有"不再是产品会处的状态。
        self.assert_viewport_and_timeline_invariant(proc, 6, ledger="real")
        identity = viewports(proc)[6]["upload_identity"]
        self.assertIn("instances:0", identity,
                      "after new project the widget does not hold the empty project's own batch: %s"
                      % viewports(proc)[6]["raw"])
        self.assertEqual(viewports(proc)[6]["upload_vertex_bytes"], "0", viewports(proc)[6]["raw"])


class UploadLedgerCellsTest(ProbeCase):
    """上传账那条具名读数答出这一拍重建了什么（真窗口那一半：无头那一份照旧具名拒绝）。"""

    LEDGER_OPS = FIXTURE + [call("set_frame", frame=5), call("viewport_ledger"),
                            call("trigger_action", action="mmdm_action_new_project"),
                            call("viewport_ledger")]

    def the_real_ledger(self):
        proc = run_probe(*self.LEDGER_OPS, platform="windows")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        step = steps(proc).get(4)
        viewport = viewports(proc).get(4)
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
        problems = ledger_cell_problems(ledger_cells_of(step["message"]), expected)
        self.assertEqual(problems, [], "\n".join(problems) + "\n" + step["raw"])

if __name__ == "__main__":
    unittest.main(verbosity=2)
