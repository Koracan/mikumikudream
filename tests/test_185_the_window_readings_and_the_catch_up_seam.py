#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程（一台离屏窗口的控制端口 + 一台真显示窗口的控制端口），所以它在
#   tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""窗口那四条读数有名字了（票 05），活控件那一份读数与"让画面跟上"那条缝（票 06）。

判六件事，六件都读产品自报的读数（机读出口 / 算子答案 / 控制端口的答案），不读 src/ 下的任何文本、
不取时间、也不看这台机器当时有多忙：

一、三条读数在出口里：Internal（不是承诺）、只要 invoke 那条路、要一个窗口、readonly=true，
    参数面与票面一致（pixel_of 一个必填整数，其余两条一个参数都没有）。期望值写在这份文件里，
    不是被测实现自己报的。beat_viewport 不在这一条里：它泵一拍、时间线因此往前走，所以它是带写那一半的算子
    （票 13），它那一格 readonly 的读数在本文件的判读之外；pixel_of 与它同形：投影把世界推到这一帧，
    所以它也不再是只读那一半，它那一格 readonly 的读数同样在本文件的判读之外。
二、"读数「上一次结果」那一格不写"：一台离屏窗口上，三条各调一次，会话的「上一次结果」那一格不动，而且它们都不是被
    "一次调用写一次「上一次结果」"那条判词拒的；viewport_ledger 在没有真窗口时具名拒绝，拒绝里说清为什么空账不是绿。
三、"控件那一侧 vs 状态那一侧"写成两条算子答案的相等：一台真显示窗口上做完一串动作，逐格比
    widgets 那一侧与 state 那一侧；红时点名是哪一格不等。反证：把这一格控件那一侧的读数换成同一扇
    窗口前一步交出来的那一份（控件停在旧批次上），同一串判读必须红，而且必须点名 time_view.frame ——
    这一格就是"把游标报成会话帧"那种自证式答案过不去的地方（控件那一侧与状态那一侧分别读，
    改一处不许两边一起变）。
四、beat_viewport 的答案在真窗口上判得住：dirty / frames / identity / batch_sha256 / uploads 与那一批真上传
    一致（真上传账从 viewport_ledger 那条读数来，不从 beat_viewport 自己那几句话来）。反证：把 beat_viewport 的
    identity 换成这一拍之前那一批（"报成已跟上而画的是旧帧"）喂进同一个判定函数，红并点名 identity。
五、assemble 不再是一个名字：拿它当算子名调用得到"没有这条算子"那一档；同一批装配只剩 appearance。
六、刷新控件那条算子（refresh_widgets）是一段脚本中途那次显式刷新：一条写调用 → 读控件（说不出它比会话
    旧了多少条写调用就红）→ refresh_widgets → 再读（控件就是会话此刻的样子）；被剥掉"读回控件"那一半的
    那几条（time_frame / time_cell / time_display / structure_row / structure_key / structure_display）的答案里
    不再有读数文档的那几格，而它们造成的那几格由随后那次刷新 + 读数算子答出来（动、刷新、读，三行）。
票 09 削过（控件那一半）与票 10 削过（让画面跟上那条缝那一半）：原来控件这一半判十四条，其中
「四条读数的声明」与「声明被改坏时要红」合成一条（反证带在同一条里），「读数不写账」与「它不是被那条
那条判据拒的」合成一条（后者是这条判据自己的材料），"assemble 不再是算子名"是旧物已删的一次性验收，
删了；「端口字段表」与「协议号没换号」合成一条，「七族齐全」与它的反证合成一条。今天控件这一半留八条。

两个窗口进程：一台离屏窗口、一台真显示窗口；两份读数都经同一条模块入口问。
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

from control_port_support import run_code    # noqa: E402
from door_support import door_script  # noqa: E402
from test_13_gui_shell import gui_environment  # noqa: E402

import tmp_root  # noqa: E402
from control_port_support import (  # noqa: E402
    BATCH_IDENTITY, HEX64, MODEL, MOTION, Port, fold)

TMP = tmp_root.tmp_dir("t185-window-readings-and-the-catch-up-seam")

#: 这一票落地的读数，与它们的参数面（期望值：票面那张表，不是被测实现自己报的）。
#: 每一行：(参数名, 类型, 必填, 闭集取值)；空元组 = 这条读数一个参数都没有。
#: beat_viewport 不在这张表里：它推世界（票 13），所以它不再是只读的那一半。
PARAMETER_TABLES = {
    "pixel_of": (("bone", "integer", True, []),),
    "viewport_ledger": (),
    "widgets": (),
}

READINGS = tuple(sorted(PARAMETER_TABLES))

#: 这三条里还把"只读"那一格判成真的那几条：pixel_of 的投影把世界推到这一帧，所以它拿的是带写那一半的
#: 借条，与 beat_viewport 同一形状；它的参数面照旧在 PARAMETER_TABLES 里判。
READONLY_READINGS = ("viewport_ledger", "widgets")

#: 控件那一侧的顶层格：这条答案只许有这几个名字（一张集合，不是黑名单）。画面与拍子的格一个都进不来，
#: 于是"再挂一格进去"必然要动这张表——那时它就得回答它凭什么住在控件那一侧。
THE_WIDGET_SIDE_CELLS = ("console", "help", "properties", "refreshes", "time_view")

#: 画面那一侧的格（beat_viewport 的答案）：拍子的账。控件那一侧一格都不许有。
THE_PICTURE_SIDE_CELLS = ("beat_handovers", "geometry_handovers", "beat_clock")

#: 活控件那条读数答的那几族：刷新过几次、属性面板字段、帮助面板文本、console 执行计数、时间轴游标与区间。
#: 画面那几格（那一批的 identity / 摘要 / 相机 / 尺寸、像素证据、拍子的账）不在这条答案里。
THE_WIDGET_FAMILIES = (
    ("properties", ("has_bone", "bone", "bone_name", "frame", "fields", "pose_line", "visible", "values")),
    ("help", ("bytes", "lines", "sha256", "panel_visible", "display")),
    ("console", ("visible", "executions", "text_sha256")),
    ("time_view", ("frame", "start_frame", "end_frame", "rows", "zoom", "scroll",
                    "filter_all", "line_x", "interval_ms")),
)

#: 画面那几格：beat_viewport 答它们（它自己那一批与它的那一对像素）。
THE_PICTURE_CELLS = ("frame", "identity", "batch_sha256", "instances", "camera_matrix_sha256",
                     "pixel_width", "pixel_height", "assembly_width", "assembly_height", "pixels_matched")


#: 一次 beat_viewport 只推一拍（产品里没有时长界），驱动那一侧循环；这个数是拍的次数，不是秒数。
PUMPS = 600

#: 这扇窗里的一段：一条写会话的调用之前与之后各读一次 appearance，beat_viewport 之后再读一次。
#: 每一次调用自己那一对相位读数夹住它 —— 脚本在跑的时候常驻拍那口钟响不了。
APPEARANCE_WALK = '''
import mmdm


def phases():
    return mmdm.invoke_operator('phases')['data']


def look():
    answer = mmdm.invoke_operator('appearance')
    cells = answer.get('data') or {}
    return {"frame": cells.get('upload_frame'), "identity": cells.get('upload_identity'),
            "batch": cells.get('upload_batch_sha256'), "log": ' '.join(answer.get('log') or [])}


p0 = phases()
before = look()
p1 = phases()
mmdm.invoke_operator('set_frame', frame=1)
p2 = phases()
stale = look()
p3 = phases()
mmdm.invoke_operator('beat_viewport')
p4 = phases()
fresh = look()
p5 = phases()
result = {"before": before, "stale": stale, "fresh": fresh, "session": mmdm.invoke_operator('state')['data'],
          "brackets": {"before": [p0, p1], "write": [p1, p2], "stale": [p2, p3], "beat_viewport": [p3, p4],
                       "fresh": [p4, p5]}}
'''

FAR_FRAME = 5
SELECTED_BONE = 1

OPEN_THE_FIXTURE = "import mmdm\n" + door_script(MODEL, MOTION)


_FACE = {}
_PORTS = {}


def text_of(proc):
    return (proc.stdout or "") + (proc.stderr or "")


def the_operator_face():
    """窗口程序自己那份机读出口（界面层那几条算子只在这个程序里有：这是链接期的事实）。"""
    if "face" in _FACE:
        return _FACE["face"]
    environment = gui_environment()
    environ = dict(os.environ)
    environ["PATH"] = environment.qt_bin + os.pathsep + environ.get("PATH", "")
    environ["QT_QPA_PLATFORM"] = "offscreen"
    environ["MMDM_DATA_DIR"] = os.path.join(TMP, "api-json-data")
    os.makedirs(environ["MMDM_DATA_DIR"], exist_ok=True)
    for name in ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_UI_LANG", "MMDM_UI_LANG_CLICKS"):
        environ.pop(name, None)
    proc = subprocess.run([environment.exe, "--api-json"], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", cwd=ROOT, env=environ)
    if proc.returncode != 0:
        raise AssertionError("%s --api-json answered rc=%s: %s"
                             % (environment.exe, proc.returncode, fold(text_of(proc))))
    payload = json.loads(proc.stdout or "{}")
    operators = payload.get("operators")
    if not isinstance(operators, list) or not operators:
        raise AssertionError("that exit reports %r under 'operators': not one operator means this"
                             " criterion spins on nothing" % type(operators).__name__)
    _FACE["face"] = dict((str(entry.get("name")), entry) for entry in operators)
    return _FACE["face"]


def the_offscreen_port():
    """那一台离屏窗口的控制端口：三条读数在那里各调一次，读数是读，「上一次结果」那一格不写。"""
    if "offscreen" not in _PORTS:
        _PORTS["offscreen"] = Port(label="t185-offscreen")
    return _PORTS["offscreen"]


def tearDownModule():
    for label in list(_PORTS):
        _PORTS.pop(label).close()


def declaration_problems(face, expected=None, readonly_names=READONLY_READINGS):
    """这几条读数对着票面那张表 -> [点名的行]（空 = 一致）。缺一条也点名。

    readonly_names = 其中哪几条还要把"只读"那一格判成真：票 13 把 beat_viewport 挪到带写那一半之后，
    它不在这一格里。"""
    expected = PARAMETER_TABLES if expected is None else expected
    readonly = readonly_names
    problems = []
    if not face:
        return ["the operator face is EMPTY: every row below would be judged against nothing"]
    for name in sorted(expected):
        entry = face.get(name)
        if entry is None:
            problems.append("%s: this version has no operator of that name at all" % name)
            continue
        if entry.get("visible") is not False:
            problems.append("%s: it reports visible=%r, and the four readings of this ticket are"
                            " Internal (a name with parameters and a sheet, but not a promise)"
                            % (name, entry.get("visible")))
        if name in readonly and entry.get("readonly") is not True:
            problems.append("%s: it reports readonly=%r, and this call hands back what is there and changes"
                            " nothing at all" % (name, entry.get("readonly")))
        problems += parameter_problems(name, entry.get("params"), expected[name])
    return problems


def parameter_problems(name, got, wanted):
    if not isinstance(got, list):
        return ["%s: it reports no parameter list at all: %r" % (name, got)]
    mine = tuple((str(param.get("name")), str(param.get("type")), param.get("required"),
                  list(param.get("values") or [])) for param in got)
    if mine != tuple(wanted):
        return ["%s: the params cell says %r, and this ticket's table is %r"
                % (name, list(mine), list(wanted))]
    return []


def asked(port, operator, **params):
    return entry_answer(port, operator, dict((key, str(value)) for key, value in params.items()))


def data_of(answer):
    document = answer.get("data")
    if not isinstance(document, dict):
        raise AssertionError("that call answered no data half: %s"
                             % fold(answer.get("text") or json.dumps(answer))[:900])
    return document


def ran(answer, what):
    if answer.get("exit_code") != 0:
        raise AssertionError("%s did not run on this window: %s"
                             % (what, fold(answer.get("text") or ""))[:900])
    return answer


def open_the_session(port):
    answer = run_code(port.port, OPEN_THE_FIXTURE)
    if answer.get("status") != "ok":
        raise AssertionError("the fixture did not load on this window: %s"
                             % fold(answer.get("stderr") or answer.get("message") or "")[:900])
    return answer


def the_export_preview(port):
    """导出预览：世界不自己走，于是画面只在有人点名时才动 —— beat_viewport 那一条这才判得住。"""
    return ran(asked(port, "set_preview", name="export"), "set_preview(export)")


def the_cells(widgets, state):
    """控件那一侧与状态那一侧要相等的那几张格：(名字, 控件那一侧, 状态那一侧)。"""
    properties = widgets.get("properties") or {}
    time_view = widgets.get("time_view") or {}
    #   画面那一批（viewport.frame / identity）不在下面这张表里：同步那一半只让控件格子跟上，画面那一半
    #   是"GPU 真收下那一批"，由 beat_viewport 与被驱动的那一侧决定（本模块另有三条判据判它）。
    cells = [
        ("properties.bone", properties.get("bone"), state.get("selected_bone")),
        ("time_view.frame", time_view.get("frame"), state.get("frame")),
        ("time_view.start_frame", time_view.get("start_frame"), state.get("start_frame")),
        ("time_view.end_frame", time_view.get("end_frame"), state.get("end_frame")),
    ]
    #   这一格只在"有一根骨被选中"时才是同一件事：没有选中时面板说的是整份会话，
    #   拿它与"选中哪一根骨"比就是拿两件不同的事比。
    if int(state.get("selected_bone", -1)) >= 0:
        cells.append(("properties.bone_name", properties.get("bone_name"),
                      state.get("selected_bone_name")))
    if properties.get("has_bone") is True:
        cells.append(("properties.frame", properties.get("frame"), state.get("frame")))
    return tuple(cells)


def widget_state_problems(widgets, state, label):
    """控件那一侧 vs 状态那一侧 -> [点名的行]，点名是哪一格不等、两边各是什么。"""
    problems = []
    if not isinstance(widgets, dict):
        return ["%s: the widgets answer is not one object: %r" % (label, widgets)]
    if not isinstance(state, dict):
        return ["%s: the state answer is not one object: %r" % (label, state)]
    for name, here, there in the_cells(widgets, state):
        if here is None or there is None:
            problems.append("%s: %s is missing on one side (%r on the widget side, %r on the state"
                            " side)" % (label, name, here, there))
            continue
        if str(here) != str(there):
            problems.append("%s: %s does not agree: the widget side says %r and the state side says"
                            " %r - the widgets are not showing the session as it is now"
                            % (label, name, here, there))
    return problems


def widget_side_problems(label, answer):
    """控件那一侧的答案：顶层格必须正好是那张声明表，一个不多一个不少，而且有它自己那一格计数。"""
    if not isinstance(answer, dict):
        return ["%s: the answer is not one object: %r" % (label, answer)]
    problems = []
    for cell in sorted(answer):
        if cell not in THE_WIDGET_SIDE_CELLS:
            problems.append("%s: it carries the top-level cell %r, and the widget side is exactly %s: a cell"
                            " outside that set belongs to the picture or to the beat, and it lives in beat_viewport's"
                            " answer" % (label, cell, list(THE_WIDGET_SIDE_CELLS)))
    for cell in THE_WIDGET_SIDE_CELLS:
        if cell not in answer:
            problems.append("%s: its answer carries no %r cell, and the widget side declares %s"
                            % (label, cell, list(THE_WIDGET_SIDE_CELLS)))
    refreshes = answer.get("refreshes")
    if isinstance(refreshes, bool) or not isinstance(refreshes, int) or refreshes < 0:
        problems.append("%s: the refreshes cell is %r: the widget side counts its own writes" % (label, refreshes))
    return problems


def picture_side_problems(label, answer):
    """画面那一侧的答案：拍子那几格（交接 / 尺寸 / 钟）在这里，而不在控件那一侧。"""
    if not isinstance(answer, dict):
        return ["%s: the answer is not one object: %r" % (label, answer)]
    problems = []
    for cell in THE_PICTURE_SIDE_CELLS:
        if cell not in answer:
            problems.append("%s: its answer carries no %r cell: the beat's own cells live on the picture's"
                            " side and nowhere else" % (label, cell))
    clock = answer.get("beat_clock")
    if isinstance(clock, dict):
        for name in ("beat_count", "schedule_lag_ms"):
            value = clock.get(name)
            if isinstance(value, bool) or not isinstance(value, int):
                problems.append("%s: the clock's %s cell is %r" % (label, name, value))
    return problems


def beat_the_viewport(port):
    """单拍推进，直到这一批真的被收下；循环的次数是拍的次数，不是秒数。"""
    answers = []
    for _ in range(PUMPS):
        answers.append(data_of(ran(asked(port, "beat_viewport"), "beat_viewport")))
        if answers[-1].get("dirty") is False:
            break
    return answers


def picture_problems(beat_viewports, ledger, before):
    """beat_viewport 的答案对着那一批真上传 -> [点名的行]（空 = 判得住）。"""
    if not beat_viewports:
        return ["beat_viewport answered nothing at all: this criterion would spin on nothing"]
    last = beat_viewports[-1]
    problems = []
    if last.get("dirty") is not False:
        problems.append("beat_viewport: dirty: after %d pump(s) the viewport still reports %r, so this run"
                        " never reached the beat it compares" % (len(beat_viewports), last.get("dirty")))
    for cell in ("frames", "identity", "batch_sha256", "uploads"):
        if cell not in last:
            problems.append("beat_viewport: %s: its answer carries no such cell (the ticket names five:"
                            " dirty / frames / identity / batch_sha256 / uploads)" % cell)
    #   画面那几格只有这一条读数答：那一批身份、摘要、相机、它站在哪一帧、它按哪一对像素装，
    #   以及控件此刻那一对是不是同一对 —— 活控件那条答案里一格都没有。
    for cell in THE_PICTURE_CELLS:
        if cell not in last:
            problems.append("beat_viewport: %s: the picture's own cell is not in its answer, and the live"
                            " widgets answer names no viewport cell at all" % cell)
    if last.get("pixels_matched") is not True:
        problems.append("beat_viewport: pixels_matched: the batch was not assembled for the widget's own"
                        " pixel pair (%rx%r against %rx%r)"
                        % (last.get("pixel_width"), last.get("pixel_height"),
                           last.get("assembly_width"), last.get("assembly_height")))
    if not HEX64.match(str(last.get("batch_sha256") or "")):
        problems.append("beat_viewport: batch_sha256: %r is not a sha256 (64 lowercase hex digits)"
                        % (last.get("batch_sha256"),))
    if not BATCH_IDENTITY.match(str(last.get("identity") or "")):
        problems.append("beat_viewport: identity: %r is not a batch identity" % (last.get("identity"),))
    if int(last.get("uploads") or 0) != int((ledger or {}).get("uploads") or 0):
        problems.append("beat_viewport: uploads: it reports %r upload(s) and the real upload ledger holds"
                        " %r: the accounting of 'the GPU took it' has to be the ledger's own count"
                        % (last.get("uploads"), (ledger or {}).get("uploads")))
    if (ledger or {}).get("last_identity") != last.get("identity"):
        problems.append("beat_viewport: identity: the batch it reports (%r) is not the last batch the GPU"
                        " really took (%r)" % (last.get("identity"), (ledger or {}).get("last_identity")))
    if int(last.get("frames") or 0) < 1:
        problems.append("beat_viewport: frames: it reports %r drawn frame(s), and a window that really"
                        " drew has at least one" % (last.get("frames"),))
    if int((ledger or {}).get("uploads") or 0) < 1:
        problems.append("beat_viewport: uploads: the real ledger holds %r upload(s), so 'the GPU took it' is"
                        " not a fact of this run" % ((ledger or {}).get("uploads"),))
    return problems


def ledger_problems(ledger, real_uploads, label):
    """上传账的答案对着真上传过的次数 -> [点名的行]。"""
    if not isinstance(ledger, dict):
        return ["%s: the ledger answer is not one object: %r" % (label, ledger)]
    problems = []
    if int(ledger.get("uploads") or 0) != int(real_uploads):
        problems.append("%s: uploads: it reports %r upload(s) and the viewport really took %d"
                        " batch(es): an upload ledger that says nothing was uploaded while the"
                        " picture moved is a green light nothing can fail"
                        % (label, ledger.get("uploads"), real_uploads))
    if real_uploads > 0 and not BATCH_IDENTITY.match(str(ledger.get("last_identity") or "")):
        problems.append("%s: last_identity: %r is not the identity of a batch"
                        % (label, ledger.get("last_identity")))
    return problems


def named_refusal_problems(answer, name, needles):
    text = str(answer.get("text") or "")
    if answer.get("refused") is not True:
        return ["%s: it was not refused by name (exit_code=%r, text=%r)"
                % (name, answer.get("exit_code"), text)]
    problems = []
    for needle in needles:
        if needle not in text:
            problems.append("%s: its refusal does not say %r: %s" % (name, needle, fold(text)))
    return problems


def entry_answer(port, name, params=None, entry="invoke_operator", with_state=True):
    """One module entry named once by the script; the cells below are what that script saw."""
    code = ("try:\n"
            "    result['answer'] = mmdm.%s(%r, **%r)\n"
            "except Exception as exc:\n"
            "    result['error'] = type(exc).__name__\n"
            "    result['exit_code'] = getattr(exc, 'exit_code', 1)\n"
            "    result['text'] = str(exc)\n" % (entry, name, dict(params or {})))
    if with_state:
        code += "result['state'] = mmdm.invoke_operator('state')['data']\n"
    seen = (run_code(port.port, "import mmdm\n" + code) or {}).get("result") or {}
    if "answer" in seen:
        log = seen["answer"].get("log") or []
        return {"ok": True, "exit_code": 0, "refused": False, "log": log,
                "text": "\n".join(str(line) for line in log), "data": seen["answer"].get("data"),
                "state": seen.get("state") or {}}
    return {"ok": False, "exit_code": seen.get("exit_code"), "refused": seen.get("exit_code") == 2,
            "error": seen.get("error"), "log": [], "text": str(seen.get("text") or ""),
            "state": seen.get("state") or {}}




#: 刷新控件那条算子与它要证明的那个形状：动一条、刷新一次、读一条。
REFRESH = "refresh_widgets"
THE_REFRESH_SENTENCE = "call refresh_widgets first"

#: 被剥掉读数的那几条：它们只答自己造成的那一下，读数文档里的那几格一个都不该在。
THE_ACTED_CELLS = {
    "time_frame": ("cells", "px_per_frame"),
    "time_cell": ("cells", "px_per_frame"),
    "time_display": ("cells", "px_per_frame"),
    "structure_row": ("columns", "identities"),
    "structure_key": ("columns", "identities"),
    "structure_display": ("columns", "identities"),
}

THREE_LINES = '''
import mmdm


def named(operator, **params):
    answer = mmdm.invoke_operator(operator, **params)
    return {"ok": bool(answer.get("ok")), "data": answer.get("data"), "log": answer.get("log") or []}


named("set_frame", frame=1)
named("set_frame", frame=2)
named("set_frame", frame=3)
_behind = named("widgets")
named("refresh_widgets")
_fresh = named("widgets")
named("time_display", zoom=23, scroll=7)
named("structure_display", object=120, kind=90, keys=50)
named("time_frame", text="2")
_acted = {"time_frame": named("time_frame", text="2"),
          "structure_row": named("structure_row", row="bone:0"),
          "structure_key": named("structure_key", key="delete"),
          "time_display": named("time_display", zoom=31),
          "structure_display": named("structure_display", object=90, kind=70, keys=40)}
named("refresh_widgets")
_shown = {"time_view": named("time_view"), "structure_view": named("structure_view")}
result = {"behind": _behind, "fresh": _fresh, "acted": _acted, "shown": _shown}
'''


class TheRefreshWidgetsOperatorTest(unittest.TestCase):
    """动一条、刷新一次、读一条：刷新控件那条算子在脚本中途显式调用，之后的读数不是上一拍的；
    忘掉它时读数自己那句话说清自己落后了几条写调用；被剥掉读数的那几条只剩动作自己的账。"""

    @classmethod
    def setUpClass(cls):
        cls.port = the_offscreen_port()
        open_the_session(cls.port)
        answer = run_code(cls.port.port, THREE_LINES) or {}
        cls.seen = answer.get("result") or {}

    def test_the_refresh_operator_is_a_reading_with_no_parameters(self):
        entry = the_operator_face().get(REFRESH)
        self.assertIsNotNone(entry, "the operator face this run read carries no %r: the refresh of this window's"
                                    " own cells has no name" % REFRESH)
        self.assertIs(entry.get("visible"), False, "%s: it reports visible=%r" % (REFRESH, entry.get("visible")))
        self.assertIs(entry.get("readonly"), True,
                      "%s: it reports readonly=%r and it touches no session cell" % (REFRESH, entry.get("readonly")))
        self.assertEqual(entry.get("params") or [], [], "%s: it declares parameters" % REFRESH)

    def test_a_script_that_refreshes_mid_way_reads_the_cells_of_that_moment(self):
        seen = self.seen
        self.assertTrue(seen, "the script answered no result at all: this arm judges nothing")
        stale = ((seen.get("behind") or {}).get("data") or {}).get("time_view") or {}
        fresh = ((seen.get("fresh") or {}).get("data") or {}).get("time_view") or {}
        self.assertEqual(stale.get("frame"), 0,
                         "before the refresh the widget side already says %r: nothing was left behind by that"
                         " write, so this arm judges nothing" % (stale.get("frame"),))
        self.assertEqual(fresh.get("frame"), 3,
                         "after refresh_widgets the widget side says %r and the session stands on frame 3"
                         % (fresh.get("frame"),))
        print("[T185] the three lines: three set_frame calls -> widgets(frame=%r) -> refresh_widgets ->"
              " widgets(frame=%r)" % (stale.get("frame"), fresh.get("frame")))

    def test_forgetting_the_refresh_says_so_in_the_reading_itself(self):
        stale = " ".join(str(line) for line in (self.seen.get("behind") or {}).get("log") or [])
        fresh = " ".join(str(line) for line in (self.seen.get("fresh") or {}).get("log") or [])
        self.assertIn(THE_REFRESH_SENTENCE, stale,
                      "the reading taken before the refresh does not say in words that it is behind (%r)"
                      % (stale[:600],))
        #   一串编辑只收敛一次：三次写调用都跑完了，控件还停在第一次之前（那句话数出来的也是三条）。
        self.assertIn("taken 3 writing call(s)", stale,
                      "three writing calls ran in one script and the reading does not count them (%r)"
                      % (stale[:600],))
        self.assertNotIn(THE_REFRESH_SENTENCE, fresh,
                         "the reading taken after the refresh still says it is behind (%r)" % (fresh[:600],))

    def test_the_acted_operators_answer_no_reading_and_the_reading_follows_the_refresh(self):
        acted = self.seen.get("acted") or {}
        shown = self.seen.get("shown") or {}
        for name, cells in sorted(THE_ACTED_CELLS.items()):
            if name not in acted:
                continue
            data = (acted.get(name) or {}).get("data") or {}
            for cell in cells:
                self.assertNotIn(cell, data,
                                 "%s: its answer still carries the %r cell of the live reading: an operator"
                                 " that acts answers what it did, and the reading is a separate call"
                                 % (name, cell))
        time_view = (shown.get("time_view") or {}).get("data") or {}
        structure_view = (shown.get("structure_view") or {}).get("data") or {}
        self.assertEqual(int(time_view.get("px_per_frame") or -1), 31,
                         "after refresh_widgets the live time view reports %r px per frame and the script set 31"
                         % (time_view.get("px_per_frame"),))
        self.assertEqual(int((structure_view.get("columns") or {}).get("object") or -1), 90,
                         "after refresh_widgets the live structure view reports %r and the script set the object"
                         " column to 90" % (structure_view.get("columns"),))
        print("[T185] the three lines after the act: time_view px_per_frame=%r, structure columns=%r"
              % (time_view.get("px_per_frame"), structure_view.get("columns")))


class TheFourReadingsHaveNamesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.face = the_operator_face()
        cls.problems = declaration_problems(cls.face)


class NoLineForAReadingTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.port = the_offscreen_port()
        open_the_session(cls.port)
        cls.answers = {}
        for name in READINGS:
            params = {"bone": 0} if name == "pixel_of" else {}
            cls.answers[name] = asked(cls.port, name, **params)
        #   beat_viewport 是带写那一半的算子（票 13），可它的答案照旧有数据那一半：这一条判的是形状，不是那一格声明。
        cls.answers["beat_viewport"] = asked(cls.port, "beat_viewport")

    def test_a_reading_answers_a_data_half(self):
        for name in ("widgets", "beat_viewport", "pixel_of"):
            self.assertTrue(data_of(self.answers[name]), "%s answered an empty data half" % name)

    def test_viewport_ledger_refuses_by_name_when_there_is_no_real_window(self):
        answer = self.answers["viewport_ledger"]
        problems = named_refusal_problems(answer, "viewport_ledger",
                                          ("REAL WINDOW", "NOT green", "offscreen"))
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T185] viewport_ledger on an offscreen shell: %s"
              % fold(answer.get("text"))[:600])


_WALKS = {}


def the_walked_run(label):
    """一台真显示窗口上的一串动作只跑一次：两个类读的是同一份读数。"""
    if label not in _WALKS:
        _WALKS[label] = TheWidgetsMatchTheStateTest.the_walk(label)
    return _WALKS[label]


class TheWidgetsMatchTheStateTest(unittest.TestCase):
    """一台真显示窗口上的一串动作：每一步之后读 widget 那一侧与 state 那一侧，然后推进画面。"""

    STEPS = (("set_frame", {"frame": FAR_FRAME}), ("select_bone", {"index": SELECTED_BONE}))

    @classmethod
    def the_walk(cls, label):
        port = Port(label=label, env={"QT_QPA_PLATFORM": "windows"})
        walked = []
        extra = {}
        try:
            open_the_session(port)
            walked.append(("open", data_of(asked(port, "widgets")), data_of(asked(port, "state"))))
            the_export_preview(port)
            beat_the_viewport(port)
            extra["widgets_before"] = data_of(asked(port, "widgets"))
            extra["ledger_before"] = data_of(asked(port, "viewport_ledger"))
            for name, params in cls.STEPS:
                ran(asked(port, name, **params), name)
                walked.append((name, data_of(asked(port, "widgets")), data_of(asked(port, "state"))))
            #   画面那一半是点名要的：写算子收尾只让控件格子跟上，不装配也不交画面。
            ran(asked(port, "appearance"), "appearance")
            extra["beat_viewports"] = beat_the_viewport(port)
            extra["ledger_after"] = data_of(asked(port, "viewport_ledger"))
            extra["widgets_after"] = data_of(asked(port, "widgets"))
            #   同一扇窗里再走一段：appearance 只答手里那一张，要新的那张得先 beat_viewport。
            extra["appearance"] = (run_code(port.port, APPEARANCE_WALK) or {}).get("result") or {}
        finally:
            port.close()
        extra["walked"] = walked
        extra["problems"] = []
        for name, widgets, state in walked:
            extra["problems"] += widget_state_problems(widgets, state, "after %s" % name)
        return extra

    @classmethod
    def setUpClass(cls):
        cls.extra = the_walked_run("t185-widgets-and-state")
        cls.walked = cls.extra["walked"]
        cls.problems = cls.extra["problems"]

    def test_the_two_sides_are_the_same_answers(self):
        self.assertTrue(self.walked, "that window answered nothing at all")
        self.assertEqual(self.problems, [], "\n".join(self.problems))
        for name, widgets, _state in self.walked:
            print("[T185] after %-12s time_view.frame=%r properties.bone=%r"
                  % (name, (widgets.get("time_view") or {}).get("frame"),
                     (widgets.get("properties") or {}).get("bone")))

        frames = [int((widgets.get("time_view") or {}).get("frame") or -1)
                  for _name, widgets, _state in self.walked]
        self.assertEqual(frames[-1], FAR_FRAME,
                         "the time view cursor never followed the frame this run set: %r" % (frames,))

    def test_the_widgets_answer_carries_only_widget_cells(self):
        """控件那一侧的答案只有控件那一侧的格；拍子那几格在同一扇窗口的 beat_viewport 答案里。"""
        answer = self.walked[-1][1] if self.walked else {}
        self.assertTrue(answer, "the walk carried no widget reading at all: this arm judges nothing")
        problems = widget_side_problems("the live widgets", answer)
        self.assertEqual(problems, [], "\n".join(problems))
        picture = self.extra["beat_viewports"][-1] if self.extra.get("beat_viewports") else {}
        problems = picture_side_problems("beat_viewport", picture)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T185] the widget side carries %s; the picture side carries %s"
              % (sorted(answer), sorted(picture)))

    def test_a_beat_cell_hung_on_the_widgets_turns_that_criterion_red(self):
        answer = self.walked[-1][1] if self.walked else {}
        control = widget_side_problems("the live widgets", answer)
        self.assertEqual(control, [], "the arm this counter-proof doctors is red to begin with: %s"
                         % "\n".join(control))
        #   反证：把拍子那几格挂回控件那一侧的答案（这一条法则之前的样子），同一套判定必须红并点名它们。
        doctored = dict(answer)
        doctored["beat_handovers"] = 12
        doctored["beat_clock"] = {"beat_count": 12, "schedule_lag_ms": 0}
        problems = widget_side_problems("a widget reading that took the beat's cells back", doctored)
        self.assertTrue(problems, "a widget reading carrying the beat's own cells went green")
        named = "\n".join(problems)
        for cell in ("beat_handovers", "beat_clock"):
            self.assertIn(cell, named, "the red has to name the cell it judged: %s" % named[:900])
        #   反证：把拍子那几格从 beat_viewport 那一侧拿走（它们就住在控件那一侧了），同一套判定必须红。
        picture = self.extra["beat_viewports"][-1] if self.extra.get("beat_viewports") else {}
        stripped = dict((name, value) for name, value in picture.items() if name not in THE_PICTURE_SIDE_CELLS)
        problems = picture_side_problems("a picture reading without the beat's cells", stripped)
        self.assertTrue(problems, "a picture reading missing the beat's own cells went green")
        self.assertIn("beat_clock", "\n".join(problems), "the red has to name the cell it judged")
        print("[T185] counter-proof arm (the beat's cells back on the widgets): red as it must be -- %s"
              % named[:900])

    def test_a_widget_side_left_on_the_step_before_goes_red_and_names_the_cells(self):
        #   反证：把这一格控件那一侧的读数换成同一扇窗口前一步交出来的那一份（那份读数是产品自己的真读数）,
        #   于是"控件停在旧批次上"这件事由两份读数拼出来，不再由产品的一条分支拼出来。
        control = widget_state_problems(self.walked[-1][1], self.walked[-1][2], "after %s" % self.walked[-1][0])
        self.assertEqual(control, [], "the arm this counter-proof doctors is red to begin with: %s"
                         % "\n".join(control))
        #   抓的是"游标动了那一步"：前一步的控件读数配上那一步之后的状态读数。
        moved = next(index for index, entry in enumerate(self.walked) if entry[0] == "set_frame")
        stale_step, stale_widgets, stale_state = self.walked[moved - 1][0], self.walked[moved - 1][1], self.walked[moved][2]
        self.assertNotEqual((stale_widgets.get("time_view") or {}).get("frame"), stale_state.get("frame"),
                            "the two readings this counter-proof splices carry the same cursor: nothing was"
                            " left behind by that step")
        broken = widget_state_problems(stale_widgets, stale_state, "after %s" % stale_step)
        self.assertTrue(broken, "a widget side left on the step before went green: %s"
                        % json.dumps(stale_widgets, sort_keys=True)[:1200])
        named = "\n".join(broken)
        self.assertIn("time_view.frame", named,
                      "the counter-proof has to name the widget's own cursor (that is where"
                      " 'the cursor is the session frame' would hide): %s"
                      % named[:1200])
        print("[T185] counter-proof arm (the widgets left one step behind): red as it must be -- %s"
              % named[:900])


class TheCatchUpSeamTest(unittest.TestCase):
    """让画面跟上那条缝（票 10 判这一半）：控件手里那一批、真上传账的最后一批、beat_viewport 报的那一批是同一批；
    beat_viewport 的答案与那本账逐格对得上；账本身是真的（真上传过）。
    末尾是同一条判定函数的反证：报一批 GPU 从未收过的字节、或让账本答 0（图却真的动过），都必须红并点名。"""

    @classmethod
    def setUpClass(cls):
        cls.extra = the_walked_run("t185-widgets-and-state")
        cls.problems = picture_problems(cls.extra["beat_viewports"], cls.extra["ledger_after"],
                                      cls.extra["ledger_before"])

    def test_the_batch_the_window_holds_is_the_batch_the_gpu_took_and_the_beat_names_it(self):
        ledger = self.extra["ledger_after"]
        uploads = int(ledger.get("uploads") or 0)
        self.assertGreater(uploads, 0,
                           "this real display never uploaded once, so 'the picture follows' has nothing to be"
                           " judged against: %s" % fold(json.dumps(ledger)))
        problems = ledger_problems(ledger, uploads, "the ledger this run really read")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T185] the real upload ledger: %s" % json.dumps(ledger, sort_keys=True)[:600])
        held = self.extra["beat_viewports"][-1].get("identity")
        self.assertTrue(held, "the window holds no batch at all after naming the appearance: %s"
                        % fold(json.dumps(self.extra["beat_viewports"][-1])))
        self.assertEqual(held, ledger.get("last_identity"),
                         "the batch the window holds is not the last batch the GPU really took (the picture"
                         " never reached the device): held %r, the ledger's last batch %r"
                         % (held, ledger.get("last_identity")))
        self.assertEqual(held, self.extra["beat_viewports"][-1].get("identity"),
                         "beat_viewport reports another batch than the one the window holds: beat_viewport %r, held %r"
                         % (self.extra["beat_viewports"][-1].get("identity"), held))
        #   反证：beat_viewport 报一批 GPU 从未收过的字节（还声称 dirty=false），这条判定必须红并点名 identity。
        real = dict(self.extra["beat_viewports"][-1])
        stale = dict(real)
        stale["identity"] = "frame:999/" + str(real.get("identity"))
        stale["batch_sha256"] = "0" * 64
        self.assertNotEqual(stale["identity"], real.get("identity"),
                            "the doctored reading is the very same reading: nothing was filled wrong")
        counter = picture_problems([stale], ledger, self.extra["ledger_before"])
        self.assertTrue(counter, "beat_viewport reporting a batch the GPU never took, while claiming dirty=false,"
                                 " went green")
        named = "\n".join(counter)
        self.assertIn("identity", named, "the red has to name the identity cell: %s" % named[:800])
        print("[T185] counter-proof arm (a stale beat_viewport): red as it must be -- %s" % named[:900])

    def test_the_beat_answers_where_the_picture_stopped_and_the_ledger_answers_the_truth(self):
        self.assertEqual(self.problems, [], "\n".join(self.problems))
        print("[T185] beat_viewport after %d pump(s): %s"
              % (len(self.extra["beat_viewports"]),
                 json.dumps(self.extra["beat_viewports"][-1], sort_keys=True)[:700]))
        #   反证：让那本账答 0（图却真的动过），同一族判定必须红并点名它期望的那个数。
        real = int(self.extra["ledger_after"].get("uploads") or 0)
        lying = dict(self.extra["ledger_after"])
        lying["uploads"] = 0
        lying["last_identity"] = ""
        counter = ledger_problems(lying, real, "a ledger that says nothing was uploaded")
        self.assertTrue(counter, "an upload ledger that answers 0 while the picture really moved went green")
        named = "\n".join(counter)
        self.assertIn(str(real), named, "the red has to name the count it expected: %s" % named[:800])
        print("[T185] counter-proof arm (a lying ledger): red as it must be -- %s" % named[:900])


#: 画面那三格：装配、交接、跳过。它们只在常驻拍那一拍与 beat_viewport 那一泵里涨。
PICTURE_PHASES = ("viewport_assembly", "viewport_beat_hand_over", "viewport_beat_skipped")

#: 那条法则点名的两个例外：一个取画面（beat_viewport），一个写控件（refresh_widgets）。
THE_TWO_EXCEPTIONS = ("beat_viewport", "refresh_widgets")

#: 名单之外的具名跳过：一类会结束或换掉这条宿主读的那份会话，一类要在盘上写文件。
THE_NAMED_SKIPS = {
    "close_window": "it ends the window every later call of this sweep reads through",
    "new_project": "it replaces the session under the rest of the sweep",
    "open_project": "it replaces the session under the rest of the sweep",
    "open_motion": "it replaces the motion the sweep reads",
    "open_camera": "it replaces the camera the sweep reads",
    "add_model": "it changes the model set the sweep reads",
    "delete_model": "it drops the model the sweep reads",
    "play_pause": "it is one switch, and one call leaves the clock walking the cursor over the rest of the sweep",
    "save_project": "it writes the project file (a sweep is a reading, not a writer)",
    "export_baked_vmd": "it writes a VMD file",
    "export_camera": "it writes a VMD file",
    "render_frame": "it renders a whole frame into a file on disk",
    "dump_bones": "it writes a bone dump into a file on disk",
    "generate_fixtures": "it writes fixture files into a directory",
}

#: screenshot 那一条只要一个落点：这一条判据给它本模块的 scratch 目录。
SWEEP_SHOT = os.path.join(TMP, "swept-screenshot.png")


def phase_calls(block, name):
    """相位账里那一格的次数：一格不在、或者那一格不是整数，就答 -1（拿 0 顶上会把"读不到"判成"没动"）。"""
    cell = (block or {}).get(name) if isinstance(block, dict) else None
    value = cell.get("calls") if isinstance(cell, dict) else None
    if isinstance(value, bool) or not isinstance(value, int):
        return -1
    return value


def the_swept_operators(face):
    """算子表里凡是这条宿主跑得起来的那一批：不带必填参数的，加上 screenshot（它只要一个落点）。"""
    swept, skipped = [], {}
    for name in sorted(face):
        if name in THE_TWO_EXCEPTIONS:
            skipped[name] = "it is one of the two named exceptions (the picture / the widgets)"
            continue
        if name in THE_NAMED_SKIPS:
            skipped[name] = THE_NAMED_SKIPS[name]
            continue
        entry = face.get(name) or {}
        required = [str(param.get("name")) for param in (entry.get("params") or []) if param.get("required")]
        if required and name != "screenshot":
            skipped[name] = "it declares the required parameter(s) %s, and a sweep invents no argument" % required
            continue
        swept.append(name)
    return swept, skipped


def the_call_expression(name):
    if name == "screenshot":
        return "mmdm.invoke_operator('screenshot', path=%r)" % SWEEP_SHOT
    return "mmdm.invoke_operator(%r)" % name


def the_sweep_script(names):
    """一条脚本把每条算子各叫一次，每次调用自己那一对相位读数夹住它：脚本在跑时钟响不了。"""
    lines = ["import mmdm", "", "rows = []", "before = mmdm.invoke_operator('phases')['data']"]
    for name in names:
        lines.append("try:")
        lines.append("    _answer = %s" % the_call_expression(name))
        lines.append("    _ran = bool(_answer.get('ok'))")
        lines.append("    _log = ' '.join(str(line) for line in (_answer.get('log') or []))")
        lines.append("except Exception as _exc:")
        lines.append("    _ran = False")
        lines.append("    _log = type(_exc).__name__")
        lines.append("after = mmdm.invoke_operator('phases')['data']")
        lines.append("rows.append({'name': %r, 'ran': _ran, 'log': _log[:160], 'before': before,"
                     " 'after': after})" % name)
        lines.append("before = after")
    lines.append("result = {'rows': rows}")
    return "\n".join(lines) + "\n"


def the_picture_delta(row):
    """这一条调用自己那一对相位读数给出的画面三格，以及那一段里账本有没有被重启过。

    换步进器那几条会把账本重启（它数的是这一次装载之后的事）：那时这一条调用做了几件事，读它留下的绝对值。
    """
    past = dict((cell, phase_calls(row.get("before"), cell)) for cell in PICTURE_PHASES)
    now = dict((cell, phase_calls(row.get("after"), cell)) for cell in PICTURE_PHASES)
    if min(past.values()) < 0 or min(now.values()) < 0:
        return past, now, None, [cell for cell in PICTURE_PHASES if past[cell] < 0 or now[cell] < 0]
    restarted = any(now[cell] < past[cell] for cell in PICTURE_PHASES)
    walked = dict((cell, now[cell] if restarted else now[cell] - past[cell]) for cell in PICTURE_PHASES)
    return past, now, walked, []


def appearance_walk_problems(seen):
    """一段脚本里的三读：写调用之前、写调用之后、beat_viewport 之后 -> [点名的行]（空 = 判得住）。

    appearance 答的是手里那一张（最近一次装配/交接的那一份）：它一格都不重新装配，所以它自己那一对相位读数
    里装配一格都不许涨；写调用之后它答的是写之前那一张，并且说"不是会话此刻这一版"；beat_viewport 之后它答的是新
    的那一张（身份跟着换了），并且说"就是此刻这一版"。
    """
    if not isinstance(seen, dict) or not seen.get("before"):
        return ["the walk in this window answered no appearance reading at all: %r" % (seen,)]
    problems = []
    brackets = seen.get("brackets") or {}
    for label in ("before", "write", "stale", "fresh"):
        pair = brackets.get(label) or []
        if len(pair) != 2:
            problems.append("%s: that step carries no pair of phase readings (%r)" % (label, pair))
            continue
        for cell in PICTURE_PHASES:
            past = phase_calls(pair[0], cell)
            now = phase_calls(pair[1], cell)
            if min(past, now) < 0:
                problems.append("%s: the phase table carries no %s cell inside that step's bracket" % (label, cell))
                continue
            if now != past:
                problems.append("%s: %s grew by %+d inside that call's bracket: a reading answers the picture in"
                                " hand and a writing call writes no picture" % (label, cell, now - past))
    before = seen.get("before") or {}
    stale = seen.get("stale") or {}
    fresh = seen.get("fresh") or {}
    session = seen.get("session") or {}
    if str(before.get("log") or "").find("it is the session's current version") < 0:
        problems.append("the appearance taken before the write does not say it is the session's current version:"
                        " %r" % (str(before.get("log") or "")[:600],))
    if str(stale.get("log") or "").find("it is NOT the session's current version") < 0:
        problems.append("the appearance taken after the write does not say it is not the session's current"
                        " version: %r" % (str(stale.get("log") or "")[:600],))
    if str(fresh.get("log") or "").find("it is the session's current version") < 0:
        problems.append("the appearance taken after beat_viewport does not say it is the session's current version:"
                        " %r" % (str(fresh.get("log") or "")[:600],))
    if int(stale.get("frame") if stale.get("frame") is not None else -1) != int(
            before.get("frame") if before.get("frame") is not None else -2):
        problems.append("after the writing call appearance answered frame %r and before it answered frame %r:"
                        " this reading assembles nothing, so only beat_viewport can make the new picture answerable"
                        % (stale.get("frame"), before.get("frame")))
    if str(stale.get("identity") or "") != str(before.get("identity") or ""):
        problems.append("after the writing call appearance answered the batch %r, and before it answered %r:"
                        " the picture in hand did not change, and this reading assembles nothing"
                        % (stale.get("identity"), before.get("identity")))
    if int(fresh.get("frame") if fresh.get("frame") is not None else -1) != 1:
        problems.append("after beat_viewport appearance answered frame %r, and the session stands on frame 1"
                        % (fresh.get("frame"),))
    if str(fresh.get("identity") or "") == str(before.get("identity") or ""):
        problems.append("after beat_viewport appearance answered the very same batch %r: the beat_viewport took no new picture"
                        % (fresh.get("identity"),))
    if int(session.get("frame") if session.get("frame") is not None else -1) != 1:
        problems.append("the script's writing call left the session on frame %r" % (session.get("frame"),))
    return problems


def sweep_problems(label, rows):
    """每一条算子的调用括号里，画面那三格涨了多少：一条算子都不许让它们涨（beat_viewport 与 refresh_widgets 本来就不在名单里）。"""
    if not rows:
        return ["%s: the sweep answered no row at all" % label]
    problems = []
    for row in rows:
        name = row.get("name")
        past, now, walked, missing = the_picture_delta(row)
        if walked is None:
            problems.append("%s: %r: the phase table carries no %s cell inside that call's bracket (the two"
                            " readings carry %r and %r, and that call answered %r)"
                            % (label, name, missing, sorted(row.get("before") or {}),
                               sorted(row.get("after") or {}), row.get("log")))
            continue
        if walked["viewport_assembly"] != 0:
            problems.append("%s: %r grew viewport_assembly by %+d: no operator takes the picture - the resident"
                            " beat and beat_viewport are the only two, and neither of them is in this sweep"
                            % (label, name, walked["viewport_assembly"]))
        for cell in ("viewport_beat_hand_over", "viewport_beat_skipped"):
            if walked[cell] != 0:
                problems.append("%s: %r grew %s by %+d: only beat_viewport walks a beat"
                                % (label, name, cell, walked[cell]))
    return problems


class TheAppearanceAnswersThePictureInHandTest(unittest.TestCase):
    """读画面的那条读数答手里那一张：同一扇窗里，写调用之前 / 之后 / beat_viewport 之后各读一次。

    期望值写在这份文件里：写调用之后它答的是写之前那一张并说"不是此刻这一版"，beat_viewport 之后答的是新的那一张并说
    "就是此刻这一版"，两次装配都涨 0。反证在源码上做：把这条读数改回"现场装一张"，这一条与扫描那条同时红。
    """

    @classmethod
    def setUpClass(cls):
        cls.extra = the_walked_run("t185-widgets-and-state")
        cls.seen = cls.extra.get("appearance") or {}

    def test_the_reading_answers_the_picture_in_hand_and_assembles_nothing(self):
        self.assertTrue(self.seen, "the walk in that window answered no appearance reading at all")
        problems = appearance_walk_problems(self.seen)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T185] appearance in one window: before frame=%r identity=%r -> after the write frame=%r"
              " identity=%r -> after beat_viewport frame=%r identity=%r"
              % ((self.seen.get("before") or {}).get("frame"), (self.seen.get("before") or {}).get("identity"),
                 (self.seen.get("stale") or {}).get("frame"), (self.seen.get("stale") or {}).get("identity"),
                 (self.seen.get("fresh") or {}).get("frame"), (self.seen.get("fresh") or {}).get("identity")))

    def test_a_reading_that_answers_the_new_picture_turns_that_criterion_red(self):
        control = appearance_walk_problems(self.seen)
        self.assertEqual(control, [], "the arm this counter-proof doctors is red to begin with: %s"
                         % "\n".join(control))
        #   反证：把写调用之后那一次 apperance 的答案换成 beat_viewport 之后那一张（"现场装了一张"的样子），
        #   同一套判定必须红并点名那一格。
        doctored = dict(self.seen)
        doctored["stale"] = dict(self.seen.get("fresh") or {})
        problems = appearance_walk_problems(doctored)
        self.assertTrue(problems, "an appearance that answered the freshly assembled picture went green")
        named = "\n".join(problems)
        self.assertIn("assembles nothing", named, "the red has to name the cell it judged: %s" % named[:900])
        print("[T185] counter-proof arm (a reading that assembled on the spot): red as it must be -- %s"
              % named[:900])


class TheOneDoorToThePictureTest(unittest.TestCase):
    """除 beat_viewport 外没有算子取画面：算子表里跑得起来的那一批各调一次，画面那三格一格都不许涨。"""

    @classmethod
    def setUpClass(cls):
        cls.port = the_offscreen_port()
        open_the_session(cls.port)
        cls.face = the_operator_face()
        cls.names, cls.skipped = the_swept_operators(cls.face)
        answer = run_code(cls.port.port, the_sweep_script(cls.names)) or {}
        cls.rows = (answer.get("result") or {}).get("rows") or []

    def test_no_operator_but_the_beat_takes_the_picture(self):
        self.assertGreater(len(self.names), 10,
                           "the sweep would call %d operator(s): that is too few to judge 'no other door'"
                           % len(self.names))
        problems = sweep_problems("the operator table of this build", self.rows)
        self.assertEqual(problems, [], "\n".join(problems))
        judged = dict((row.get("name"), the_picture_delta(row)) for row in self.rows)
        moved = sorted(name for name, (_past, _now, walked, _missing) in judged.items()
                       if walked and walked["viewport_assembly"])
        restarted = sorted(name for name, (past, now, _walked, _missing) in judged.items()
                           if now and any(now[cell] < past[cell] for cell in PICTURE_PHASES))
        print("[T185] swept %d operator(s) of this table, each called once (%d named skipped); the assembly cell"
              " moved for %s only (and the ledger restarted inside %s)"
              % (len(self.names), len(self.skipped), moved, restarted))
        for name in sorted(self.skipped):
            print("[T185]   skipped %-20s %s" % (name, self.skipped[name]))

    def test_a_reading_that_takes_the_picture_turns_that_criterion_red(self):
        control = sweep_problems("the operator table of this build", self.rows)
        self.assertEqual(control, [], "the arm this counter-proof doctors is red to begin with: %s"
                         % "\n".join(control))
        #   反证：把 widgets 那一行写成"它调一次也装了一张"（这一条法则之前的样子），同一套判定必须红并点名。
        doctored = []
        for row in self.rows:
            if row.get("name") == "widgets":
                after = dict(row.get("after") or {})
                cell = dict(after.get("viewport_assembly") or {})
                cell["calls"] = phase_calls(row.get("before"), "viewport_assembly") + 1
                after["viewport_assembly"] = cell
                doctored.append(dict(row, after=after))
            else:
                doctored.append(row)
        problems = sweep_problems("a widget reading that pumped the beat", doctored)
        self.assertTrue(problems, "a reading that assembled the picture went green")
        named = "\n".join(problems)
        self.assertIn("viewport_assembly", named, "the red has to name the cell it judged: %s" % named[:900])
        self.assertIn("'widgets'", named, "the red has to name the operator it judged: %s" % named[:900])
        print("[T185] counter-proof arm (a reading that took the picture): red as it must be -- %s" % named[:900])


class TheTwoExceptionsStayOutOfReachTest(unittest.TestCase):
    """那两个例外只有一面能调：Internal（脚本可调），不是承诺给别的面的名字。"""

    #   这一条判的是"这两条只有脚本能调"，不是"它们都不改会话"：beat_viewport 从那以后是带写那一半的算子
    #   （票 13），refresh_widgets 仍旧一格都不碰会话。只读那一格因此只判后者。
    def test_they_are_internal_and_a_script_is_their_only_surface(self):
        face = the_operator_face()
        problems = declaration_problems(face, {"beat_viewport": (), "refresh_widgets": ()}, ("refresh_widgets",))
        self.assertEqual(problems, [], "\n".join(problems))
        #   脚本可调那一半由本模块另外几条臂说着：它们在脚本里叫过这两条，而且拿到了答案。
        for name in THE_TWO_EXCEPTIONS:
            self.assertIs(face.get(name, {}).get("visible"), False,
                          "%s: it reports visible=%r, and the only surface that reaches it is a script"
                          % (name, face.get(name, {}).get("visible")))
        print("[T185] beat_viewport and refresh_widgets: Internal, no parameters, a script is their only surface")

    def test_a_promised_name_turns_that_criterion_red(self):
        face = the_operator_face()
        control = declaration_problems(face, {"beat_viewport": (), "refresh_widgets": ()}, ("refresh_widgets",))
        self.assertEqual(control, [], "the arm this counter-proof doctors is red to begin with: %s"
                         % "\n".join(control))
        promised = dict(face)
        promised["beat_viewport"] = dict(face["beat_viewport"], visible=True)
        problems = declaration_problems(promised, {"beat_viewport": (), "refresh_widgets": ()}, ("refresh_widgets",))
        self.assertTrue(problems, "a beat_viewport promised to every surface went green")
        named = "\n".join(problems)
        self.assertIn("beat_viewport", named, "the red has to name the operator: %s" % named[:900])
        print("[T185] counter-proof arm (beat_viewport promised to every surface): red as it must be -- %s" % named[:900])


if __name__ == "__main__":
    unittest.main(verbosity=2)
