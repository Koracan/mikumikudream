#!/usr/bin/env python3
"""视口那一侧的画面跟着会话走，而画面只有两个人取：常驻拍那一口钟，与脚本里点名的 beat_viewport。

探针是口的监听者，它自己既不踢拍、也不替任何人取画面。于是脚本里一条改会话的调用之后，画面仍是
"手里那一张"（上一次装配交下来的那一份），要这一次的结果得在脚本里点名一条 beat_viewport。这个模块因此
判两面：

一，一条写调用 + 一次 beat_viewport 之后，画面就是这次编辑的样子：那一批的帧号、身份与摘要、装配的像素对、
   时间轴游标都跟着这一次编辑。
二，一条写调用自己不装配、不交接：它自己那一行仍带着上一步手里那一张（同一个帧、同一份身份、同一份
   摘要），而被驳回的调用连这一张都不许动。这一面拦的是"调用替人取画面"那条路回来。
三、一条读数为它的答案装配之后，控件仍要拿到那一张：写调用 → 视口批次摘要那条读数（它为答案装了一张，
   控件没有收到它）→ 点名 beat_viewport，控件手里那一批必须换成此刻这一版。"手里这一张"只指控件收到的那一张，
   那一格记账跟着交接走；记在装配那一刻，beat_viewport 那一拍就判"手里已经是这一版"而整拍跳过交接，画面便停在
   这次读数之前那一批（把这个记账挪回装配处，这一条红：控件手里仍是读数之前那一批）。

beat_viewport 自己会跑一遍事件循环，版式可能在这一次里再排一格，于是它自己那一行 [PIXELS] 的 matched 会是 0、
aspect 与控件此刻那一对不等。所以要点 name 一张画面就在同一处点名两条 beat_viewport：第一条把版式跑完、第二条
装的才是控件此刻那一对；第一条那一步不进"这是一张画面"的名单。

判不了什么：探针不打印相位账（viewport_assembly / viewport_beat_hand_over 各自的调用计数），所以
"这一次调用装配涨 0"这一面读的是手里那一张的三格（帧号、身份、批摘要）在调用之后没动 —— 调用改过会话
而它们没动，就是它没有装配、没有交接。不 sleep，不取钟，不等超时，不看这台机器有多忙。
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

INJECTIONS = ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_TIMELINE_TIME_BASE",
              "MMDM_RHI_BACKEND",
              )

HEX64 = r"[0-9a-f]{64}"

#   批身份是"名字:值"用 / 连起来的一串：这里按名字取域。多一个域是合法加法，不在判据里。
#   票 05 起尾部还有一格逐实例身份（poses:模型号=姿态号,...）：它答的不是"整批一个号"，所以不在 IDENTITY_NUMBERS
#   那几个整数格里，但它是一批身份的一部分 —— 少了它这一串说的就不是这一批字节。
IDENTITY_CELLS = ("frame", "start", "preview", "pose", "edit", "instances", "vertices", "indices", "poses")
IDENTITY_NUMBERS = ("frame", "start", "pose", "instances", "vertices", "indices")
#   edit 那一格是那份编辑数据的身份：64 位小写十六进制。
EDIT_IDENTITY = re.compile(r"^[0-9a-f]{64}$")


def batch_of(viewport):
    value = viewport.get("conclusion_batch_sha256")
    return value if value and value != "-" else "-"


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
    if "edit" in cells and EDIT_IDENTITY.match(cells["edit"]) is None:
        problems.append("the 'edit' domain of the batch identity reads %r, and that is not the identity of an"
                        " edit data (%r)" % (cells["edit"], identity))
    return problems


#   一行读数里的具名格，按产品印出来的顺序写：读法只认名字，段里有几格不是判据的事实。
#   state / upload_error / message / error 这几格的值里有空格，取到下一个认得的格名为止。
SPACED_CELLS = frozenset(("state", "upload_error", "message", "error"))
STEP_CELLS = ("ok", "status", "action", "command", "upload", "viewport", "upload_vertices", "upload_indices",
              "upload_frame", "state", "upload_error", "message")
VIEWPORT_CELLS = ("viewport", "viewport_at", "session_frame", "scene_frame", "scene_upload", "conclusion_frame",
                  "conclusion_upload", "conclusion_batch_sha256", "aspect", "camera", "uploads", "upload_identity",
                  "upload_frame", "upload_vertex_bytes", "upload_bone_matrix_bytes", "upload_bone_matrix_rows",
                  "upload_morph_weight_bytes", "dirty", "ledger", "flushed")
TIME_VIEW_CELLS = ("cursor", "frame", "session_frame", "matched", "start", "end", "load_end", "playing",
                   "rows", "zoom", "scroll", "filter_all", "line_x", "cache", "error")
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
#   上传账那条具名读数：从 "this batch " 之后取名字到值的映射。格与格之间是"一个空格 + 下一个格名"，
#   最后一格 skipped 的值是一整句话（里面有空格），所以不按空白硬切；这一段里有几格不是判据的事实。
LEDGER_MARKER = "this batch "
CELL_NAME = re.compile(r"^[a-z_]+$")
#   批身份里的那几个数：这一批带了多少实例、顶点与索引，以及尾部那一格逐实例身份。
BATCH_NUMBERS = re.compile(
    r"^frame:-?\d+/start:-?\d+/preview:[a-z-]+/pose:\d+/edit:[0-9a-f]{64}/instances:(?P<instances>\d+)/"
    r"vertices:(?P<vertices>\d+)/indices:(?P<indices>\d+)/poses:(?P<poses>-|\d+=\d+(?:,\d+=\d+)*)$")

# 「这一行是不是我这一族」与「这一行长什么样」分开：前者认得出来、后者读不懂的时候要红。
STEP_SIG = re.compile(r"^\[STEP\] ")
PIXELS_LINE = re.compile(
    r"^\[PIXELS\] window op (?P<index>\d+) widget=(?P<widget>\S+) assembly=(?P<assembly>\S+)"
    r" matched=(?P<matched>\d) assembly_aspect=(?P<assembly_aspect>\S+)$")
VIEWPORT_SIG = re.compile(r"^\[VIEWPORT\] ")
TIME_VIEW_SIG = re.compile(r"^\[TIME-VIEW\] ")


# 会落产物的 op 不进账：第二次调用要的是新产物。
PRODUCT_OPS = ("'save_project'", "'export_baked_vmd'", "'dump_bones'")
# 落产物的模式不进账：第二次调用要的是新产物。
PRODUCT_MODES = ("--viewport-dump", "--project-save")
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


def pixels_of(proc):
    """每一步那一行 [PIXELS]：控件那一刻那一对像素、装配是按哪一对装的，以及两者是不是同一对。"""
    out = {}
    for line in (proc.stdout or "").splitlines():
        match = PIXELS_LINE.match(line.strip())
        if match:
            fields = match.groupdict()
            fields["raw"] = line
            out[int(fields["index"])] = fields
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


#   脚本里的每一步都从这份表里取名：一条写调用自己一格，它之后那张画面两格（两条 beat_viewport）。
#   开场有几条调用由 door() 说，这里按它说的写，不数它有几条 —— 手算下标正是上一版整体错位的地方。
class Script:
    """一份脚本与它每一步的名字：写调用与画面分开点名，索引在构造时记下来。"""

    def __init__(self):
        self.ops = []
        self.where = {}
        self.pictures = []

    def step(self, name, op):
        """一条调用：它的名字对它的号。"""
        self.where[name] = len(self.ops)
        self.ops.append(op)
        return self.where[name]

    def picture(self, name):
        """同一处点名两条 beat_viewport：第一条把这一次调用排下的版式跑完，第二条装的才是控件此刻那一对。

        两条都有名字，但只有第二条进"这是一张画面"的名单：第一条那一行 [PIXELS] 的 matched 会是 0，
        它读的是版式排完之前的那一对，aspect 与控件此刻那一对也不是同一个数。
        """
        self.step(name + "_relayout", call("beat_viewport"))
        self.pictures.append(name + "_picture")
        return self.step(name + "_picture", call("beat_viewport"))

    def write(self, name, op):
        """一条改会话的调用：它自己不取画面（探针不踢拍），要画面就得在它后面点名。"""
        self.step(name, op)
        self.picture(name)
        return self.where[name]

    def read(self, name, op):
        """一条只读的调用：它也不取画面。"""
        return self.step(name, op)

    def door(self, model, motion=None):
        """开场那几条调用：每条后面点名一张画面（夹具那几条写调用也一样，它们也改会话）。"""
        for operator, params in door(model, motion):
            self.write("door_" + operator, call(operator, **params))

    def previous_picture(self, name):
        """这条调用之前的那一张画面：同一份脚本里它之前最后点名的那一张。"""
        at = self.where[name]
        earlier = [self.where[each] for each in self.pictures if self.where[each] < at]
        return max(earlier) if earlier else None


def the_door_script(model, motion=None):
    """一份从 door() 开始的脚本：开场那几条调用各点名一张画面。"""
    script = Script()
    script.door(model, motion)
    return script


def picture_names(script):
    return [script.where[name] for name in script.pictures]


SCRUB = the_door_script(FIXTURE_MODEL, FIXTURE_MOTION)
for _frame in (5, 9, 0):
    SCRUB.write("frame_%d" % _frame, call("set_frame", frame=_frame))

#   一条读数为它的答案装配了一张，而控件没有收到它：写调用（世界走到第 5 帧）→ 视口批次摘要那条读数
#   （它为答案装了一张）→ 点名 beat_viewport。控件手里那一批必须换成这一张 —— "手里这一张"只指控件收到的那一张，
#   记账跟着交接走；记在装配那一刻，beat_viewport 那一拍就会判"手里已经是这一版"而整拍跳过交接。
READING = the_door_script(FIXTURE_MODEL, FIXTURE_MOTION)
READING.step("frame_5", call("set_frame", frame=5))
READING.step("batch_digest", call("content_digest", scope="viewport_batch"))
READING.step("picture_after_the_reading", call("beat_viewport"))

#   真窗口那一趟：一条写调用之后点名一张画面，账在那之后读。两条臂读同一趟（同一串调用因此仍只起一次窗口）。
WINDOWS = the_door_script(FIXTURE_MODEL, FIXTURE_MOTION)
WINDOWS.write("frame_5", call("set_frame", frame=5))
WINDOWS.read("scrub_ledger", call("viewport_ledger"))
WINDOWS.write("new_project", call("trigger_action", action="mmdm_action_new_project"))
WINDOWS.read("empty_ledger", call("viewport_ledger"))


def setUpModule():
    warm_probe(*SCRUB.ops)


class ProbeCase(unittest.TestCase):
    """这一族共用的两条判词：一步的画面，与一步"没有取画面"。

    "没有取画面"这一面读的是手里那一张的三格（帧号、上传身份、批摘要）：调用改过会话而它们没动，就是
    这一次调用没有装配、没有交接。探针不打印相位账那几格，所以这里读的是同一个事实在探针上的那一面。
    """

    def the_picture_at(self, proc, index, *, previous=None, advanced_by=None, ledger=None):
        """一条 beat_viewport 之后的那一张：它就是会话此刻那一帧，装配按控件自己那一对装，时间轴跟着同一个帧号。"""
        blob = text_of(proc)
        step = steps(proc).get(index)
        viewport = viewports(proc).get(index)
        timeline = timelines(proc).get(index)
        pixels = pixels_of(proc).get(index) or {}
        self.assertIsNotNone(step, "the probe printed no [STEP] line for op #%d:\n%s" % (index, blob))
        self.assertIsNotNone(viewport, "op #%d is missing its [VIEWPORT] line:\n%s" % (index, blob))
        self.assertIsNotNone(timeline, "op #%d is missing its [TIME-VIEW] line:\n%s" % (index, blob))
        self.assertEqual(step["command"], "beat_viewport", step["raw"])
        self.assertEqual(step["ok"], "1", step["raw"])
        session_frame = viewport["session_frame"]
        self.assertEqual(viewport["conclusion_frame"], session_frame,
                         "the frame in the conclusion (%s) is not the session's frame right now (%s) -- were the"
                         " bytes of the **old** frame handed over?\n%s"
                         % (viewport["conclusion_frame"], session_frame, viewport["raw"]))
        self.assertEqual(viewport["scene_frame"], session_frame,
                         "the copy the viewport widget holds is frame %s while the session is at frame %s right"
                         " now:\n%s" % (viewport["scene_frame"], session_frame, viewport["raw"]))
        if int(viewport["uploads"]) > 0:
            self.assertEqual(viewport["upload_frame"], session_frame,
                             "the last entry of the upload ledger is frame %s while the session is at frame %s right"
                             " now:\n%s" % (viewport["upload_frame"], session_frame, viewport["raw"]))
        #   装配那一对与控件此刻那一对是同一对：beat_viewport 里版式再排一格时，它自己那一行会说 matched=0。
        pair = "%sx%s" % (viewport["width"], viewport["height"])
        self.assertEqual(pixels.get("matched"), "1",
                         "the assembly of op #%d was not made for the widget's own pair: this is not the picture the"
                         " widget holds\n%s" % (index, (pixels or {}).get("raw", viewport["raw"])))
        self.assertAlmostEqual(float(viewport["aspect"]), int(viewport["width"]) / float(viewport["height"]),
                               delta=1e-6,
                               msg="the assembly aspect=%s and the viewport widget's pixels %s are not the same"
                                   " pair\n%s" % (viewport["aspect"], pair, viewport["raw"]))
        self.assertEqual(timeline["matched"], "1",
                         "the cursor of the timeline widget (%s) and the session's frame (%s) are not the same --"
                         " **is the widget counting frames on its own**?\n%s"
                         % (timeline["frame"], session_frame, timeline["raw"]))
        self.assertEqual(viewport["scene_upload"], viewport["conclusion_upload"],
                         "the copy the viewport widget holds (%s) and the copy in the conclusion (%s) are not the"
                         " same batch -- the widget and the probe must read the **same** assembly.\n%s"
                         % (viewport["scene_upload"], viewport["conclusion_upload"], viewport["raw"]))
        self.assertEqual(viewport["conclusion_upload"], step["upload"],
                         "the batch the probe's own step row names (%s) and the one the widget holds (%s) are not the"
                         " same:\n%s" % (step["upload"], viewport["conclusion_upload"], viewport["raw"]))
        problems = identity_problems(viewport["conclusion_upload"])
        self.assertEqual(problems, [], "\n".join(problems) + "\n" + viewport["raw"])
        self.assertRegex(batch_of(viewport), "^%s$" % HEX64,
                         "the content digest of this picture is not a sha256:\n%s" % viewport["raw"])
        #   判"字节变没变"只能读内容摘要；身份只答"是不是同一批"，它含只增不减的序号。
        if previous is not None and batch_of(previous) != "-" and batch_of(viewport) != "-":
            if previous["session_frame"] != session_frame:
                self.assertNotEqual(batch_of(previous), batch_of(viewport),
                                    "the session moved from frame %s to frame %s, yet not a single byte of the upload"
                                    " batch changed -- what was handed over is the bytes of the **previous** frame"
                                    " (does set_scene run before the frame number is updated?)\nprevious: %s\n"
                                    "current: %s"
                                    % (previous["session_frame"], session_frame, previous["raw"], viewport["raw"]))
        if advanced_by is not None and previous is not None:
            expected = int(previous["session_frame"]) + advanced_by
            self.assertEqual(int(session_frame), expected,
                             "the %d ticks of the timeline widget did not **really** drive the session: the session"
                             " went from frame %s to frame %s (frame %d expected) -- is the widget counting frames on"
                             " its own instead of following the session?\nprevious: %s\ncurrent: %s"
                             % (advanced_by, previous["session_frame"], session_frame, expected,
                                previous["raw"], viewport["raw"]))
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
        return step, viewport, timeline

    def the_swap_took_the_picture_with_the_old_layer(self, proc, index, before_index):
        """换人那一条调用：会话那一侧手里那一张随旧层走掉，控件手里仍是上一批（这一步自己不装、不交）。

        前提：before_index 那一步真的有一张画面（没有它这条判词就是空的，所以它红）。
        """
        blob = text_of(proc)
        before = viewports(proc).get(before_index)
        viewport = viewports(proc).get(index)
        self.assertIsNotNone(before, "op #%d is missing the [VIEWPORT] line this arm reads the picture before the"
                                     " swap from:\n%s" % (before_index, blob))
        self.assertRegex(batch_of(before), "^%s$" % HEX64,
                         "this arm reads 'the swap took the picture with the old layer' and there was no picture"
                         " before it: nothing was handed over, so nothing could go away\n%s" % before["raw"])
        self.assertIsNotNone(viewport, "op #%d is missing the [VIEWPORT] line this arm reads after the swap:\n%s"
                             % (index, blob))
        self.assertEqual(batch_of(viewport), "-",
                         "after the swap the session still answers the picture the old project assembled (%s): that"
                         " picture belonged to the layer that was destroyed, so it may not be answered any more"
                         "\nnow: %s" % (batch_of(viewport), viewport["raw"]))
        self.assertEqual(viewport["upload_identity"], before["upload_identity"],
                         "the call at op #%d handed a batch over to the widget: the batch it holds moved from %r to"
                         " %r -- a project swap assembles nothing, and a caller that wants a picture names beat_viewport"
                         "\nbefore: %s\nnow: %s"
                         % (index, before["upload_identity"], viewport["upload_identity"], before["raw"],
                            viewport["raw"]))

    def the_call_took_no_picture(self, proc, index, before_index):
        """这条调用自己不装配、不交接：它那一行仍带着上一步手里那一张。

        前提：before_index 那一步真的有一张画面。没有它这条判词就是空的，所以它红，而不是悄悄通过。
        """
        blob = text_of(proc)
        before = viewports(proc).get(before_index)
        viewport = viewports(proc).get(index)
        self.assertIsNotNone(before, "op #%d is missing the [VIEWPORT] line this arm reads the picture before the"
                                     " call from:\n%s" % (before_index, blob))
        self.assertRegex(batch_of(before), "^%s$" % HEX64,
                         "this arm reads 'the call took no picture of its own' and there was no picture before it:"
                         " nothing was handed over, so nothing could stay unmoved\n%s" % before["raw"])
        self.assertIsNotNone(viewport, "op #%d is missing its [VIEWPORT] line:\n%s" % (index, blob))
        self.assertEqual(batch_of(viewport), batch_of(before),
                         "the call at op #%d assembled a picture of its own: the picture in hand moved from %s to %s"
                         " -- the probe must not ask anybody for a picture (a caller that wants one names beat_viewport)\n"
                         "before: %s\nnow: %s"
                         % (index, batch_of(before), batch_of(viewport), before["raw"], viewport["raw"]))
        self.assertEqual(viewport["conclusion_frame"], before["conclusion_frame"],
                         "the picture in hand says frame %s while it said frame %s before the call: this call took a"
                         " picture of its own\nbefore: %s\nnow: %s"
                         % (viewport["conclusion_frame"], before["conclusion_frame"], before["raw"], viewport["raw"]))
        self.assertEqual(viewport["conclusion_upload"], before["conclusion_upload"],
                         "the batch in hand changed while the session moved to frame %s and nobody named a picture:"
                         " %s -> %s\n%s" % (viewport["session_frame"], before["conclusion_upload"],
                                            viewport["conclusion_upload"], viewport["raw"]))
        return viewport


class ViewportPixelTest(ProbeCase):
    def test_the_offscreen_probe_uses_the_widget_geometry(self):
        smoke = run_gui("--smoke-test")
        self.assertEqual(smoke.returncode, 0, text_of(smoke))
        size = smoke_viewport_size(smoke)
        self.assertIsNotNone(size, "the smoke output has no size line for mmdm_viewport:\n%s" % text_of(smoke))
        self.assertNotEqual(size, (1280, 800),
                            "the viewport widget happens to be exactly 1280x800 in offscreen mode: the criterion of"
                            " this case becomes vacuous (try another window size)")
        proc = run_probe(*SCRUB.ops)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        info = probe_info(proc)
        self.assertIsNotNone(info, "the probe printed no window line before the session was open:\n%s"
                             % text_of(proc))
        self.assertEqual((int(info["width"]), int(info["height"])), size,
                         "the viewport pixels %sx%s the probe reports before the session is open != the widget's"
                         " size=%dx%d in the smoke output (the **real widget pixels** line is broken):\n%s"
                         % (info["width"], info["height"], size[0], size[1], info))
        #   开了会话之后面板里的内容会让版式再排一格：判的不是"与空会话那一扇相同"，而是每一张画面报的
        #   那一对就是那一刻控件自己那一对，而且装配是按那一对装的（[PIXELS] 那一行是同一刻的读数）。
        pairs = []
        for index in picture_names(SCRUB):
            viewport = viewports(proc)[index]
            pixels = pixels_of(proc).get(index) or {}
            pair = (int(viewport["width"]), int(viewport["height"]))
            pairs.append(pair)
            self.assertEqual(pixels.get("matched"), "1",
                             "the assembly of op %d was not made for the widget's own pair:\n%s"
                             % (index, (pixels or {}).get("raw", viewport["raw"])))
            self.assertAlmostEqual(float(viewport["aspect"]), pair[0] / float(pair[1]), delta=1e-6,
                                   msg="the assembly of op %d answers aspect=%s and the widget's pair is %dx%d\n%s"
                                       % (index, viewport["aspect"], pair[0], pair[1], viewport["raw"]))
        self.assertGreaterEqual(len(set(pairs)), 1,
                                "the probe reported no viewport pair at all:\n%s" % text_of(proc))


class ScrubbingTest(ProbeCase):
    def test_scrubbing_moves_the_bytes_and_the_widget_follows(self):
        """一条写调用 + 一次 beat_viewport 之后画面是这一次编辑的样子；而那条写调用自己不取画面。

        改判（这一票）：原来这里逐步判"调用之后画面就是新的"（探针以前在每一条写调用之后都替人踢一拍）。
        现在两面分开：写调用那一行仍带着上一步手里那一张（拦的是"调用替人取画面"那条路回来），点名的
        那一条 beat_viewport 之后画面才是这一帧的。"""
        proc = run_probe(*SCRUB.ops)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        seen = []
        for frame in (5, 9, 0):
            name = "frame_%d" % frame
            before = SCRUB.previous_picture(name)
            self.the_call_took_no_picture(proc, SCRUB.where[name], before)
            _, viewport, _ = self.the_picture_at(proc, SCRUB.where[name + "_picture"],
                                                 previous=viewports(proc)[before])
            self.assertEqual(viewport["session_frame"], str(frame), viewport["raw"])
            seen.append(batch_of(viewport))
        self.assertGreaterEqual(len(set(seen)), 3,
                                "not a single scrub changed the upload batch (the image does not follow): %s" % seen)
        self.assertNotEqual(seen[0], seen[1], "the bytes of frame 5 and frame 9 are the same?")

    def test_scrubbing_to_n_equals_running_from_the_start_to_n(self):
        direct = the_door_script(FIXTURE_MODEL, FIXTURE_MOTION)
        direct.write("frame_5", call("set_frame", frame=5))
        walked = the_door_script(FIXTURE_MODEL, FIXTURE_MOTION)
        for frame in (1, 2, 3, 4, 5):
            walked.write("frame_%d" % frame, call("set_frame", frame=frame))
        rewound = the_door_script(FIXTURE_MODEL, FIXTURE_MOTION)
        rewound.write("frame_5", call("set_frame", frame=5))
        rewound.write("frame_8", call("set_frame", frame=8))
        rewound.write("back_to_5", call("set_frame", frame=5))
        straight_run = run_probe(*direct.ops)
        walking_run = run_probe(*walked.ops)
        rewind_run = run_probe(*rewound.ops)
        for proc in (straight_run, walking_run, rewind_run):
            self.assertEqual(proc.returncode, 0, text_of(proc))
        straight = batch_of(viewports(straight_run)[direct.where["frame_5_picture"]])
        self.assertRegex(straight, "^%s$" % HEX64,
                         viewports(straight_run)[direct.where["frame_5_picture"]]["raw"])
        self.assertEqual(straight, batch_of(viewports(walking_run)[walked.where["frame_5_picture"]]),
                         "scrubbing straight to frame 5 and walking there yield different bytes:\n%s\n%s"
                         % (viewports(straight_run)[direct.where["frame_5_picture"]]["raw"],
                            viewports(walking_run)[walked.where["frame_5_picture"]]["raw"]))
        self.assertEqual(straight, batch_of(viewports(rewind_run)[rewound.where["back_to_5_picture"]]),
                         "after 5 -> 8 -> 5 what was handed over is not the bytes of frame 5 (on a frame-cache hit"
                         " the evaluator is still sitting on frame 8):\n%s"
                         % viewports(rewind_run)[rewound.where["back_to_5_picture"]]["raw"])

    def test_playback_advances_the_session_and_the_viewport_follows(self):
        script = the_door_script(FIXTURE_MODEL, FIXTURE_MOTION)
        script.write("frame_5", call("set_frame", frame=5))
        script.write("play", call("play", ticks=3))
        proc = run_probe(*script.ops)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        #   播放那条调用自己不取画面：它之后手里仍是第 5 帧那一张，要新的那张得点名 beat_viewport。
        self.the_call_took_no_picture(proc, script.where["play"], script.where["frame_5_picture"])
        _, play_view, play_time = self.the_picture_at(
            proc, script.where["play_picture"],
            previous=viewports(proc)[script.where["frame_5_picture"]], advanced_by=3)
        self.assertEqual(play_view["conclusion_frame"], "8", play_view["raw"])
        self.assertEqual(play_time["frame"], "8", play_time["raw"])
        self.assertEqual(play_time["playing"], "0", play_time["raw"])
        self.assertNotEqual(batch_digest(proc, script.where["play_picture"]),
                            batch_digest(proc, script.where["frame_5_picture"]),
                            "playing on from frame 5 to frame 8 has to hand over other bytes: %s"
                            % play_view["raw"])

    def test_playback_pauses_at_the_live_end(self):
        script = the_door_script(FIXTURE_MODEL, FIXTURE_MOTION)
        script.write("frame_end", call("set_frame", frame=FIXTURE_END))
        script.write("play", call("play", ticks=3))
        proc = run_probe(*script.ops)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.the_call_took_no_picture(proc, script.where["play"], script.where["frame_end_picture"])
        _, view, timeline = self.the_picture_at(proc, script.where["play_picture"],
                                               previous=viewports(proc)[script.where["frame_end_picture"]])
        self.assertEqual(view["conclusion_frame"], str(FIXTURE_END), view["raw"])
        self.assertEqual(timeline["frame"], str(FIXTURE_END), timeline["raw"])
        self.assertEqual(timeline["playing"], "0", timeline["raw"])

    def test_a_real_character_and_a_real_motion_follow_the_scrub(self):
        model = os.path.relpath(gt.require_miku(), ROOT)
        motion = os.path.relpath(gt.require_lamb(), ROOT)
        script = the_door_script(model, motion)
        script.write("frame_0", call("set_frame", frame=0))
        script.write("frame_10", call("set_frame", frame=10))
        proc = run_probe(*script.ops)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        previous = None
        for index in picture_names(script):
            _, viewport, _ = self.the_picture_at(proc, index, previous=previous)
            previous = viewport
        for name in ("frame_0", "frame_10"):
            self.the_call_took_no_picture(proc, script.where[name], script.previous_picture(name))
        bones = state_cells(steps(proc)[script.where["door_add_model"]]["state"]).get("bones")
        self.assertEqual(bones, "206",
                         "the real character's state says bones=%s (206 expected: the asset's own bone count),"
                         " the state is:\n%s" % (bones, steps(proc)[script.where["door_add_model"]]["state"]))
        self.assertNotEqual(batch_of(viewports(proc)[script.where["frame_0_picture"]]),
                            batch_of(viewports(proc)[script.where["frame_10_picture"]]),
                            "the bytes of frame 0 and frame 10 of the real asset are the same?")


class EditReassemblyTest(ProbeCase):
    def test_an_edit_and_its_undo_reassemble_at_the_same_frame(self):
        script = the_door_script(FIXTURE_MODEL, FIXTURE_MOTION)
        script.write("select", call("select_bone", index=BONE_PIVOT))
        script.write("frame_0", call("set_frame", frame=0))
        script.write("edit", call("edit_pose", component="pz", value=2))
        script.write("undo", call("undo"))
        script.write("redo", call("redo"))
        proc = run_probe(*script.ops)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        seen = {}
        for name in ("frame_0", "edit", "undo", "redo"):
            before = script.previous_picture(name)
            self.the_call_took_no_picture(proc, script.where[name], before)
            _, viewport, _ = self.the_picture_at(proc, script.where[name + "_picture"],
                                                 previous=viewports(proc)[before])
            seen[name] = viewport
        before, edited, undone, redone = seen["frame_0"], seen["edit"], seen["undo"], seen["redo"]
        self.assertNotEqual(batch_of(before), batch_of(edited),
                            "after changing a number the upload batch did not change (the edit did not invalidate the"
                            " cache and the world => the image still shows the pre-edit copy):\n%s"
                            % edited["raw"])
        self.assertEqual(batch_of(before), batch_of(undone),
                         "after the undo it did not return byte-for-byte to the copy from before the change:\n%s"
                         % undone["raw"])
        self.assertEqual(batch_of(edited), batch_of(redone), redone["raw"])
        self.assertEqual(edited["conclusion_frame"], undone["conclusion_frame"],
                         "after the edit the frame number must not drift (the same frame recomputed):\n%s"
                         % undone["raw"])


class ReadingForItsAnswerTest(ProbeCase):
    """一条读数为它的答案装配之后，控件仍要拿到那一张。

    这条读数（视口批次摘要）为它的答案装配了一张：会话手里那一张换成了写调用之后那一版，而控件手里仍是
    上一次交接来的那一批 —— 读数不交接。随后点名的那一条 beat_viewport 换批，控件拿到的必须是此刻这一版：
    "手里这一张"只指控件收到的那一张，那一格记账跟着交接走，不跟着装配走。
    """

    def test_a_reading_assembles_for_its_answer_and_the_widget_still_gets_that_picture(self):
        proc = run_probe(*READING.ops)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        before = viewports(proc).get(READING.previous_picture("batch_digest"))
        reading = viewports(proc).get(READING.where["batch_digest"])
        picture = viewports(proc).get(READING.where["picture_after_the_reading"])
        for label, row in (("the picture before the reading", before), ("the reading", reading),
                           ("the beat_viewport after it", picture)):
            self.assertIsNotNone(row, "the probe printed no [VIEWPORT] line for %s:\n%s" % (label, blob))
            self.assertRegex(batch_of(row), "^%s$" % HEX64,
                             "the %s carries no content digest of its own:\n%s" % (label, row["raw"]))
        #   这条读数真的装了，而且它没有把这一张交给控件（交出去的是那条点名 beat_viewport 的事）。
        self.assertNotEqual(batch_of(reading), batch_of(before),
                            "this reading assembled nothing: the session's picture is still the one from before it"
                            " (%s), so 'the reading did not take the picture in hand' would be empty\nbefore: %s\n"
                            "now: %s" % (batch_of(before), before["raw"], reading["raw"]))
        self.assertEqual(reading["scene_upload"], before["scene_upload"],
                         "the reading handed its picture to the widget: a reading answers a batch, and the picture"
                         " in the widget's hands changes on a hand-over only\nbefore: %s\nnow: %s"
                         % (before["raw"], reading["raw"]))
        #   点名 beat_viewport 之后控件拿到的就是此刻这一版，而不是这次读数之前那一批。
        problems = []
        if picture["scene_upload"] == "-":
            problems.append("after the beat_viewport this window named, the widget holds no picture at all")
        if picture["scene_upload"] == before["scene_upload"]:
            problems.append("after the beat_viewport the widget still holds the batch from before the reading (%s): the"
                            " picture the reading assembled never reached it" % (before["scene_upload"],))
        if picture["scene_upload"] != picture["conclusion_upload"]:
            problems.append("after the beat_viewport the widget holds %s while the batch this session assembled is %s: the"
                            " beat took 'the picture is the one already in hand' for an answer and skipped the"
                            " hand-over whole (a picture assembled for a reading is not in the widget's hands)"
                            % (picture["scene_upload"], picture["conclusion_upload"]))
        if batch_of(picture) in ("-", batch_of(before)):
            problems.append("the batch the widget holds after the beat_viewport carries no content digest of its own (%s,"
                            " against %s before the reading)" % (batch_of(picture), batch_of(before)))
        if picture["conclusion_frame"] != picture["session_frame"]:
            problems.append("the picture the widget holds is frame %s while the session stands on frame %s"
                            % (picture["conclusion_frame"], picture["session_frame"]))
        self.assertEqual(problems, [], "\n".join(problems) + "\n" + picture["raw"])


class FailurePathTest(ProbeCase):
    def test_a_frame_out_of_range_is_refused_by_name(self):
        script = the_door_script(FIXTURE_MODEL, FIXTURE_MOTION)
        script.step("beyond_the_end", call("set_frame", frame=FIXTURE_END + 1))
        proc = run_probe(*script.ops)
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        step = steps(proc)[script.where["beyond_the_end"]]
        self.assertEqual(step["ok"], "0", step["raw"])
        self.assertEqual(step["status"], "refused", step["raw"])
        #   驳回的那一次调用连手里那一张都不动：它没有装配、没有交接，会话也停在原来那一帧。
        viewport = self.the_call_took_no_picture(proc, script.where["beyond_the_end"],
                                                 script.previous_picture("beyond_the_end"))
        self.assertEqual(viewport["session_frame"], "0", viewport["raw"])
        self.assertEqual(viewport["conclusion_upload"], step["upload"], viewport["raw"])

    def test_asking_for_the_real_upload_ledger_offscreen_is_refused_by_name(self):
        script = the_door_script(FIXTURE_MODEL, FIXTURE_MOTION)
        script.write("frame_5", call("set_frame", frame=5))
        script.read("ledger", call("viewport_ledger"))
        proc = run_probe(*script.ops)
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        step = steps(proc)[script.where["ledger"]]
        viewport = viewports(proc)[script.where["ledger"]]
        self.assertEqual(step["ok"], "0", step["raw"])
        self.assertEqual(step["status"], "refused", step["raw"])
        self.assertEqual(step["command"], "viewport_ledger", step["raw"])
        self.assertEqual(viewport["ledger"], "unavailable(offscreen)", viewport["raw"])
        self.assertEqual(viewport["uploads"], "0", viewport["raw"])
        #   读账那条也是纯读：它之后手里那一张仍是点名 beat_viewport 取来的那一张。
        self.the_call_took_no_picture(proc, script.where["ledger"], script.where["frame_5_picture"])


def the_windows_run():
    """真窗口那一趟：两条臂读同一趟的账，同一串调用因此仍只起一次窗口。"""
    proc = run_probe(*WINDOWS.ops, platform="windows")
    if proc.returncode != 0:
        raise AssertionError("the real window probe did not run (rc=%d):\n%s" % (proc.returncode, text_of(proc)))
    return proc


class RealWindowUploadTest(ProbeCase):
    def test_the_uploads_follow_the_scrub_and_clear_on_new_project(self):
        proc = the_windows_run()
        blob = text_of(proc)
        info = probe_info(proc)
        self.assertIsNotNone(info, "the probe printed no window line:\n%s" % blob)
        self.assertEqual(info["platform"], "windows", info)
        backend = gui_viewport_cells(proc)
        self.assertIsNotNone(backend, "the real window printed no '[OK] gui viewport:' line:\n%s" % blob)
        self.assertEqual(backend["backend"], "D3D11",
                         "the real window drew on backend=%s and this arm asks the D3D11 one: %s"
                         % (backend["backend"], backend["raw"]))
        uploads = []
        for index in picture_names(WINDOWS):
            _, viewport, _ = self.the_picture_at(proc, index, ledger="real")
            uploads.append(int(viewport["uploads"]))
        for left, right in zip(uploads, uploads[1:]):
            self.assertLessEqual(left, right,
                                 "in the real window the upload count must not go backwards: %s" % uploads)
        #   一次换帧 + 一次点名 beat_viewport 之后，真窗口多收了一批：画面上传跟着这一次编辑走。
        self.assertGreater(int(viewports(proc)[WINDOWS.where["frame_5_picture"]]["uploads"]),
                           int(viewports(proc)[WINDOWS.where["door_open_motion_picture"]]["uploads"]),
                           "in the real window from the beat that carried the geometry to frame:5 it **did not"
                           " upload even once** more: %s" % uploads)
        self.assertNotEqual(batch_digest(proc, WINDOWS.where["frame_5_picture"]),
                            batch_digest(proc, WINDOWS.where["door_open_motion_picture"]),
                            "after scrubbing to frame 5 the bytes to upload did not change (the image did not"
                            " follow):\n%s" % viewports(proc)[WINDOWS.where["frame_5_picture"]]["raw"])
        for name in ("scrub_ledger", "empty_ledger"):
            self.assertEqual(steps(proc)[WINDOWS.where[name]]["ok"], "1",
                             steps(proc)[WINDOWS.where[name]]["raw"])
        #   新建工程换掉的是项目层：会话那一侧"手里那一张"跟着旧层走掉了（这一格读作没有），而控件手里仍是
        #   上一批 —— 这一次调用自己没有装配、没有交接；空工程自己那一批由下一拍交下去。
        self.the_swap_took_the_picture_with_the_old_layer(proc, WINDOWS.where["new_project"],
                                                          WINDOWS.previous_picture("new_project"))
        _, empty, _ = self.the_picture_at(proc, WINDOWS.where["new_project_picture"],
                                         previous=viewports(proc)[WINDOWS.previous_picture("new_project")],
                                         ledger="real")
        self.assertIn("instances:0", empty["upload_identity"],
                      "after new project the widget does not hold the empty project's own batch: %s" % empty["raw"])
        self.assertEqual(empty["upload_vertex_bytes"], "0", empty["raw"])


class UploadLedgerCellsTest(ProbeCase):
    """上传账那条具名读数答出这一拍重建了什么（真窗口那一半：无头那一份照旧具名拒绝）。"""

    def the_real_ledger(self):
        proc = the_windows_run()
        step = steps(proc).get(WINDOWS.where["scrub_ledger"])
        viewport = viewports(proc).get(WINDOWS.where["scrub_ledger"])
        self.assertIsNotNone(step, "the probe printed no [STEP] line for the ledger op:\n%s" % text_of(proc))
        self.assertIsNotNone(viewport, "the probe printed no [VIEWPORT] line for the ledger op:\n%s"
                             % text_of(proc))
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
