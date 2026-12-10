#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""包内那台窗口：净化环境里真的跑它，再判它交回来的读数。

判四件事：菜单落点、用户走的那条路（导入、擦洗、存读）、控件树、界面文案目录。
所有交给包内程序的代码都从标准输入进去（python -），这一侧不落临时脚本。
"""
import io
import json
import os
import shutil
import subprocess

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.pmx import pmx_strict_parser
from tools.runtime import deploy_pyside6
from tools.portable import portable_common as common
from tools.portable.check_portable_docs import packaged_api_exit
from tools.runtime import verify_pyside6

#: 走 argv[1] 的入口名，不是 flag。
WINDOW_PATH_ENTRY = "python"
WINDOW_PATH_STDIN = "-"
#: 脚本自己的参数只能写在 -- 之后，写在前面的词会被产品拒绝。
WINDOW_PATH_STRAY_ARGUMENT = "an-argument-before-the-dash-dash"
WINDOW_PATH_MODEL = "single-body-drop.pmx"
WINDOW_PATH_MOTION = "single-body-drop.vmd"
WINDOW_PATH_PROJECT = "window-path.project.json"
WINDOW_PATH_TIMEOUT = 900
FIXTURES_DIR = os.path.join(common.REPO_ROOT, "assets", "fixtures")
VMD_HEADER = 50
VMD_BONE_STRIDE = 111
VMD_MORPH_STRIDE = 23
VMD_CAMERA_STRIDE = 61
VMD_LIGHT_STRIDE = 28
VMD_SELF_SHADOW_STRIDE = 9
VMD_IK_HEAD = 9
VMD_IK_ENABLE_STRIDE = 21
VMD_NAME_IN_KEY = 15

#   The window's own Qt face: what one run of the packaged window prints about its own tree, and the primitives the
#   scripts inside the package call to pick rows, keys and frames.
WINDOW_FACE_LINE_PREFIX = "[WINDOW-FACE] "
PRIMITIVE_CALLS = ("row_model", "select_key", "select_keys", "clear_key_selection", "set_frame")
VIEWPORT_ITEM = "mmdm_viewport"


def vmd_end_frame(path):
    """末帧：VMD 各段键帧的最大值，从字节数出来。"""
    with open(path, "rb") as handle:
        data = handle.read()
    off = VMD_HEADER
    frames = []
    for stride in (VMD_BONE_STRIDE, VMD_MORPH_STRIDE):
        count = int.from_bytes(data[off:off + 4], "little")
        off += 4
        for _ in range(count):
            frames.append(int.from_bytes(data[off + VMD_NAME_IN_KEY:off + VMD_NAME_IN_KEY + 4], "little"))
            off += stride
    for stride in (VMD_CAMERA_STRIDE, VMD_LIGHT_STRIDE, VMD_SELF_SHADOW_STRIDE):
        count = int.from_bytes(data[off:off + 4], "little")
        off += 4
        for _ in range(count):
            frames.append(int.from_bytes(data[off:off + 4], "little"))
            off += stride
    count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    for _ in range(count):
        frames.append(int.from_bytes(data[off:off + 4], "little"))
        entries = int.from_bytes(data[off + 5:off + 9], "little")
        off += VMD_IK_HEAD + entries * VMD_IK_ENABLE_STRIDE
    if off != len(data):
        raise ValueError("%s was not read to the last byte (%d of %d)" % (path, off, len(data)))
    return max(frames) if frames else 0


def fixture_facts(fixtures=None):
    """期望值从资产自己读出：sha256 是文件的字节，末帧是 VMD 各段键帧的最大值。-> ({名字: {path, sha256, end_frame}}, [失败行])"""
    fixtures = fixtures or FIXTURES_DIR
    lines = []
    facts = {}
    for name in (WINDOW_PATH_MODEL, WINDOW_PATH_MOTION):
        path = os.path.join(fixtures, name)
        if not os.path.isfile(path):
            lines.append("[FAIL] the input is not there: %s?" % path)
            continue
        try:
            end_frame = vmd_end_frame(path) if name.endswith(".vmd") else 0
        except (OSError, ValueError) as exc:
            lines.append("[FAIL] %s cannot be read: %s" % (path, exc))
            continue
        facts[name] = {"path": path, "sha256": common.sha256_file(path), "end_frame": end_frame}
    if lines:
        return None, lines
    return facts, lines


def model_facts(name=WINDOW_PATH_MODEL, fixtures=None):
    """期望值从资产自己读出（sha256 与骨数）。-> ({path, sha256, bones}, [失败行])"""
    fixtures = fixtures or FIXTURES_DIR
    path = os.path.join(fixtures, name)
    if not os.path.isfile(path):
        return None, ["[FAIL] the input is not there: %s" % path]
    with open(path, "rb") as handle:
        data = handle.read()
    parsed = pmx_strict_parser.parse(data, name)
    if not parsed.ok:
        return None, ["[FAIL] %s does not parse: %s" % (name, parsed.errors[:2])]
    bones = parsed.counts.get("bones")
    if not isinstance(bones, int) or isinstance(bones, bool):
        return None, ["[FAIL] the parse of %s yields no bone count" % name]
    return {"path": path, "sha256": common.sha256_file(path), "bones": bones}, []


def run_in_the_package(root, arguments, cwd=None, timeout=WINDOW_PATH_TIMEOUT, env=None, script=None):
    """跑包内 GUI（净化环境 + cwd 在包外）；script 非空时走标准输入。-> (rc, 原始输出)"""
    root = os.path.abspath(root)
    exe = os.path.join(root, common.GUI_PACKAGE_NAME)
    if not os.path.isfile(exe):
        return 2, "the package carries no %s: %s" % (common.GUI_PACKAGE_NAME, exe)
    argv = [exe] + list(arguments)
    if script is not None:
        argv = [exe, WINDOW_PATH_ENTRY, WINDOW_PATH_STDIN] + list(arguments)
    env = env if env is not None else common.purified_env()
    workdir = cwd or os.path.dirname(exe)
    try:
        proc = subprocess.run(argv, cwd=workdir, env=env, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout, input=script)
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, "cannot run %r: %s" % (argv, exc)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def run_window_script(root, script, arguments=(), cwd=None, timeout=WINDOW_PATH_TIMEOUT, env=None):
    return run_in_the_package(root, list(arguments), cwd=cwd, timeout=timeout, env=env,
                              script="import mmdm\n" + "".join(line + "\n" for line in script))


def window_face_script():
    return """import json
from mmdm import window
from PySide6.QtCore import QObject
from PySide6.QtGui import QGuiApplication

handle = window.window()
if isinstance(handle, str):
    print(%r + json.dumps({"problem": handle}, ensure_ascii=False))
else:
    canvas = None
    for top in QGuiApplication.topLevelWindows():
        canvas = top.findChild(QObject, %r)
        if canvas is not None:
            break
    reading = {
        "widgets": [str(name) for name in handle.widgetNames()],
        "languages": [str(name) for name in handle.languages()],
        "keymap": json.loads(handle.keymapJson()),
        "structure": json.loads(handle.property("structureView").liveReadingJson()),
        "gesture": json.loads(handle.property("timeView").gestureJson()),
        "properties": json.loads(handle.property("propertiesPanel").liveFieldsJson()),
        "console": int(handle.property("consolePanel").property("lineCount")),
        "viewport": json.loads(canvas.ledgerJson()) if canvas is not None else None,
    }
    print(%r + json.dumps(reading, ensure_ascii=False))
""" % (WINDOW_FACE_LINE_PREFIX, VIEWPORT_ITEM, WINDOW_FACE_LINE_PREFIX)


def read_the_window_face(root, timeout=WINDOW_PATH_TIMEOUT, work_root=None):
    """One run reads the packaged window's own Qt face: the widgets it built, the languages it speaks, and what its
    panels answer. -> (reading, [failure lines])"""
    made = work_root is None
    if made:
        work_root, tried = common.work_dir_outside(common.REPO_ROOT, os.path.abspath(root))
        if work_root is None:
            return None, ["[FAIL] cannot create a working directory outside the package and outside the repository"
                          " (reading the window's face means running that exe there): %s" % "; ".join(tried)]
    try:
        rc, blob = run_in_the_package(root, [], cwd=work_root, timeout=timeout, env=common.purified_env(),
                                      script=window_face_script())
    finally:
        if made:
            shutil.rmtree(work_root, ignore_errors=True)
    if rc != 0:
        return None, ["[FAIL] %s python - (reading its own window face) will not run (rc=%d): %s"
                      % (common.GUI_PACKAGE_NAME, rc, one_line(blob)[:400])]
    for line in str(blob).splitlines():
        if not line.startswith(WINDOW_FACE_LINE_PREFIX):
            continue
        text = line[len(WINDOW_FACE_LINE_PREFIX):]
        try:
            return json.loads(text), []
        except ValueError as exc:
            return None, ["[FAIL] the reading of that call is not JSON (%s): %s" % (exc, one_line(text)[:400])]
    return None, ["[FAIL] that run printed no window face (%s<json>): %s"
                  % (WINDOW_FACE_LINE_PREFIX.strip(), one_line(blob)[:400])]


def one_line(text, limit=400):
    joined = " / ".join(line.strip() for line in str(text or "").splitlines() if line.strip())
    return joined[:limit]


def window_path_script(model, motion, project, scrub):
    return """import json
import sys

import mmdm

model, motion, project, scrub = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
steps = []


def call(name, **params):
    answer = mmdm.invoke_operator(name, **params)
    steps.append({"name": name, "ok": bool(answer["ok"]),
                  "data": answer.get("data") or {},
                  "said": answer["error"]})
    return answer


try:
    call("new_project")
    call("add_model", path=model)
    call("select_row", row="model:0")
    call("open_motion", path=motion)
    call("set_frame", frame=scrub)
    before = call("digest", scope="edit_data")["data"]["value"]
    call("save_project", path=project)
    call("set_frame", frame=0)
    call("set_frame", frame=scrub)
    back = call("digest", scope="edit_data")["data"]["value"]
    call("new_project")
    call("open_project", path=project)
    # 新建项目把视图重新出生一次，当前模型因此是空的：这份工程回来了不等于有一份模型站在选区里。
    call("select_row", row="model:0")
    opened = call("state")["data"]
    call("set_frame", frame=scrub)
    again = call("digest", scope="edit_data")["data"]["value"]
    print("[WINDOW-PATH] " + json.dumps({"steps": steps, "before": before, "back": back, "again": again,
                                        "opened": opened}, ensure_ascii=False))
except Exception as exc:
    print("[WINDOW-PATH] " + json.dumps({"steps": steps, "stopped": "%s: %s" % (type(exc).__name__, exc)},
                                       ensure_ascii=False))
    raise
"""


def check_window_path(root, work_root=None, timeout=WINDOW_PATH_TIMEOUT):
    root = os.path.abspath(root)
    lines = []

    def note(ok, good, bad):
        lines.append(("[OK] " + good) if ok else ("[FAIL] " + bad))
        return ok

    facts, problems = fixture_facts()
    lines += problems
    if facts is None:
        return 2, lines, ""
    model, motion = facts[WINDOW_PATH_MODEL], facts[WINDOW_PATH_MOTION]
    scrub = model["end_frame"] // 2
    made = work_root is None
    if made:
        work_root, tried = common.work_dir_outside(common.REPO_ROOT, root)
        if work_root is None:
            return 2, lines + ["[FAIL] cannot create a working directory outside the package and outside the"
                               " repository: %s" % "; ".join(tried)], ""
    work_root = os.path.abspath(work_root)
    inside = [tree for tree in (common.REPO_ROOT, root) if common.is_inside(work_root, tree)]
    if inside:
        return 2, lines + ["[FAIL] the working directory %s is inside %s" % (work_root, inside[0])], ""
    steps = []
    blob = ""
    try:
        project = os.path.join(work_root, WINDOW_PATH_PROJECT)
        script = window_path_script(model["path"], motion["path"], project, scrub)
        rc, blob = run_window_script(root, script.splitlines(),
                                     arguments=["--", model["path"], motion["path"], project, str(scrub)],
                                     cwd=work_root, timeout=timeout)
        found = None
        for line in blob.splitlines():
            if line.startswith("[WINDOW-PATH] "):
                found = json.loads(line[len("[WINDOW-PATH] "):])
        if found is None:
            return 2, lines + ["[FAIL] the window path ran but printed no report line (rc=%d): %s"
                               % (rc, one_line(blob))], blob
        steps = found.get("steps") or []
        note(rc == 0 and not found.get("stopped"),
             "the script ran on the packaged window (rc=0): %d call(s), each answering ok=%s"
             % (len(steps), sorted({step["ok"] for step in steps})),
             "the window path stopped at %r (rc=%d): %s"
             % (found.get("stopped") or "an unknown call", rc,
                [(step["name"], step["ok"]) for step in steps]))
        refused = [step["name"] for step in steps if not step["ok"]]
        note(not refused,
             "every call of that path answered ok (import the model, import the motion, scrub, save the project,"
             " new, open the project): %d call(s)" % len(steps),
             "these calls did not answer ok (its error is in the report line above): %s" % ", ".join(refused))
        note(os.path.isfile(project),
             "the project the window saved is on disk, outside the package: %s" % project,
             "the save the menu offers left no project on disk: %s" % project)
        opened = found.get("opened") or {}
        note(opened.get("has_model") and opened.get("has_motion")
             and int(opened.get("max_key_frame") or 0) == motion["end_frame"],
             "the project came back holding the model and the motion (max key frame %s, the one the motion's own"
             " keys give: %d)" % (opened.get("max_key_frame"), motion["end_frame"]),
             "the project came back with has_model=%r has_motion=%r max_key_frame=%r, and the motion's keys end"
             " at %d"
             % (opened.get("has_model"), opened.get("has_motion"), opened.get("max_key_frame"), motion["end_frame"]))
        note(found.get("before") and found.get("before") == found.get("back"),
             "the same frame after saving and rewinding digests to the same 64 hex digits (%s)" % found.get("before"),
             "the value changed on the way to disk and back: before=%r back=%r"
             % (found.get("before"), found.get("back")))
        note(found.get("before") and found.get("before") == found.get("again"),
             "the same frame of the project that came back digests to the same 64 hex digits (%s)"
             % found.get("again"),
             "the value the project came back as is another value: saved=%r opened=%r"
             % (found.get("before"), found.get("again")))
    finally:
        if made:
            shutil.rmtree(work_root, ignore_errors=True)
    if any(line.startswith("[FAIL]") for line in lines):
        return 2, lines, blob
    lines.append("[OK] the window path of the package works: python <script> imports the model and the motion, scrubs,"
                 " saves, comes back to the same value, and opens the project it saved")
    return 0, lines, blob


def check_window_path_entry_name(root, work_root=None, timeout=WINDOW_PATH_TIMEOUT):
    root = os.path.abspath(root)
    lines = []
    blob = ""

    def note(ok, good, bad):
        lines.append(("[OK] " + good) if ok else ("[FAIL] " + bad))
        return ok

    made = work_root is None
    if made:
        work_root, tried = common.work_dir_outside(common.REPO_ROOT, root)
        if work_root is None:
            return 2, lines + ["[FAIL] cannot create a working directory outside the package and outside the"
                               " repository: %s" % "; ".join(tried)], ""
    try:
        rc, blob = run_window_script(root, ["mmdm.invoke_operator('state')"], cwd=work_root, timeout=timeout)
        note(rc == 0,
             "the entry name %s works (rc=0; the packaged binary accepts this argv[1])" % WINDOW_PATH_ENTRY,
             "the entry name %s does not work (rc=%s): %s" % (WINDOW_PATH_ENTRY, rc, one_line(blob)))
        note("ok\": true" in blob.replace("'", "\"") or "ok=True" in blob or rc == 0,
             "the call the window path is built on ran there (the reading of that run is above)",
             "that run answered nothing: %s" % one_line(blob))
        rc_extra, blob_extra = run_window_script(root, ["mmdm.invoke_operator('state')"],
                                                 arguments=[WINDOW_PATH_STRAY_ARGUMENT], cwd=work_root,
                                                 timeout=timeout)
        note(rc_extra == 2 and WINDOW_PATH_STRAY_ARGUMENT in blob_extra,
             "a word before -- is refused by name (rc=2, and the sentence carries %r): a script's own arguments go"
             " after --" % WINDOW_PATH_STRAY_ARGUMENT,
             "a word before -- was accepted or silently dropped (rc=%s): %s" % (rc_extra, one_line(blob_extra)))
    finally:
        if made:
            shutil.rmtree(work_root, ignore_errors=True)
    if any(line.startswith("[FAIL]") for line in lines):
        return 2, lines, blob
    lines.append("[OK] the window path goes through the entry name %s, and an argument before -- is refused by name"
                 % WINDOW_PATH_ENTRY)
    return 0, lines, blob


def check_catalog_keys(root, language=None):
    root = os.path.abspath(root)
    lines = []
    catalog_rel = common.I18N_CATALOG_REL
    catalog_path = os.path.join(root, catalog_rel.replace("/", os.sep))
    language = language or (common.package_languages() or ("en",))[0]

    def note(ok, good, bad):
        lines.append(("[OK] " + good) if ok else ("[FAIL] " + bad))
        return ok

    if not os.path.isfile(catalog_path):
        return 2, ["[FAIL] the interface text catalog is not in the package: %s -- without it every menu item in the"
                   " window renders as a key" % catalog_rel]
    try:
        table = catalog_rows(catalog_path)
    except (OSError, ValueError) as exc:
        return 2, ["[FAIL] the interface text catalog inside the package is unreadable (%s): %s" % (catalog_rel, exc)]
    absent = [key for key in CATALOG_MENU_KEYS if not str((table.get(key) or {}).get(language, "")).strip()]
    note(not absent,
         "the four menu titles have %s text in the packaged catalog (%d key(s), the four rows the menu bar reads)"
         % (language, len(CATALOG_MENU_KEYS)),
         "the packaged %s has no %s text for these keys: %s -- the window would show a key where a person reads a"
         " name" % (catalog_rel, language, ", ".join(absent)))
    if any(line.startswith("[FAIL]") for line in lines):
        return 2, lines
    lines.append("[OK] the packaged catalog carries the four menu titles (language %s)" % language)
    return 0, lines


CATALOG_MENU_KEYS = ("menu.file", "menu.edit", "menu.view", "menu.help")


def catalog_rows(path):
    """包内目录 -> {key: {lang: text}}；三列用 TAB 分隔，# 开头是注释。"""
    table = {}
    with io.open(path, encoding="utf-8", errors="strict") as handle:
        for line in handle:
            row = line.rstrip("\n")
            if not row.strip() or row.startswith("#"):
                continue
            fields = row.split("\t")
            if len(fields) != 3:
                raise ValueError("a line of %s does not have three TAB separated fields: %r" % (path, row[:60]))
            table.setdefault(fields[0], {})[fields[1].strip()] = fields[2]
    return table


#   The five panels answer their own reading: the structure view's rows, the time view's gesture, the properties
#   panel's fields, the viewport item's ledger and the window's keyboard table. Each of them is the writer the call
#   behind it answered with, so a panel that answers nothing is a half of the window that did not come up.
PANEL_READINGS = (("structure", "the structure view"), ("gesture", "the time view"),
                  ("properties", "the properties panel"), ("viewport", "the viewport item"))


def check_the_window_face(root, timeout=WINDOW_PATH_TIMEOUT):
    root = os.path.abspath(root)
    lines = []
    reading, problems = read_the_window_face(root, timeout=timeout)
    lines += problems
    if reading is None:
        return 2, lines
    refused = reading.get("problem")
    if refused:
        return 2, lines + ["[FAIL] the packaged window handed no window to a script: mmdm.window.window() said %r" % refused]
    widgets = [name for name in (reading.get("widgets") or []) if isinstance(name, str) and name]
    if not widgets:
        return 2, lines + ["[FAIL] the packaged window names no widget at all: the tree it builds cannot be judged"]
    lines.append("[OK] the packaged window builds its item tree and names %d widget(s) of it" % len(widgets))
    spoken = [str(name) for name in (reading.get("languages") or [])]
    declared = list(common.package_languages())
    if spoken != declared:
        return 2, lines + ["[FAIL] the packaged window speaks %s and the catalog the package carries declares %s: one"
                           " of the two moved without the other" % (spoken, declared)]
    lines.append("[OK] the packaged window speaks exactly the languages its own catalog declares (%s)"
                 % ", ".join(spoken))
    for cell, what in PANEL_READINGS:
        answered = reading.get(cell)
        if not isinstance(answered, dict) or not answered:
            return 2, lines + ["[FAIL] %s answers no reading of its own (%r): its half of the window did not come up"
                               % (what, answered)]
    lines.append("[OK] %s answer their own readings" % ", ".join(what for _cell, what in PANEL_READINGS))
    console = reading.get("console")
    if not isinstance(console, int) or isinstance(console, bool):
        return 2, lines + ["[FAIL] the console panel answers no line count (%r)" % (console,)]
    keyboard = reading.get("keymap") if isinstance(reading.get("keymap"), dict) else {}
    rows = keyboard.get("rows")
    if not isinstance(rows, list) or not rows:
        return 2, lines + ["[FAIL] the keyboard table of the packaged window names no row at all: the keys a person"
                           " presses and the keys a script presses are one table, so an empty one answers nothing"]
    lines.append("[OK] the packaged window's own keyboard table names %d row(s) and its console %d line(s)"
                 % (len(rows), console))
    return 0, lines


def check_the_primitive_calls(root, timeout=WINDOW_PATH_TIMEOUT):
    """The operator table the package reports names every primitive the scripts inside it call. -> (rc, lines)"""
    payload, problems = packaged_api_exit(root, timeout=timeout)
    if payload is None:
        return 2, problems
    named = sorted({str(one.get("name")) for one in payload.get("operators") or [] if isinstance(one, dict)})
    absent = [name for name in PRIMITIVE_CALLS if name not in named]
    if absent:
        return 2, ["[FAIL] the operator table of the packaged program does not name %s, and the scripts inside it call"
                   " exactly those to pick the rows, the keys and the frame (the table names %d operator(s))"
                   % (", ".join(absent), len(named))]
    return 0, ["[OK] the operator table the package reports names every primitive its own scripts call (%s; %d"
               " operator(s) in all)" % (", ".join(PRIMITIVE_CALLS), len(named))]


BINDINGS_LINE_PREFIX = "[BINDINGS] "
BINDINGS_IMPORT = ("PySide6", "shiboken6")


def bindings_script():
    """包内解释器跑的一段：报两个版本、Qt 的 qVersion 与 QLibraryInfo 的三条路径。"""
    return "\n".join([
        "import PySide6",
        "import shiboken6",
        "from PySide6 import QtCore",
        "info = QtCore.QLibraryInfo",
        "print(%r + 'versions ' + PySide6.__version__ + ' ' + shiboken6.__version__ + ' ' + QtCore.qVersion())"
        % BINDINGS_LINE_PREFIX,
        "print(%r + 'prefix ' + info.path(info.LibraryPath.PrefixPath))" % BINDINGS_LINE_PREFIX,
        "print(%r + 'plugins ' + info.path(info.LibraryPath.PluginsPath))" % BINDINGS_LINE_PREFIX,
        "print(%r + 'module ' + PySide6.__file__)" % BINDINGS_LINE_PREFIX,
    ]) + "\n"


def bindings_facts(blob):
    """-> ({键: 值}, [缺的键])；一行一个 "<键> <值>"，第一个词是键。"""
    facts = {}
    for line in str(blob).splitlines():
        if not line.startswith(BINDINGS_LINE_PREFIX):
            continue
        key, _, value = line[len(BINDINGS_LINE_PREFIX):].partition(" ")
        facts[key] = value.strip()
    wanted = ("versions", "prefix", "plugins", "module")
    return facts, [key for key in wanted if not facts.get(key)]


def check_the_bindings(root, timeout=WINDOW_PATH_TIMEOUT):
    """包内的解释器真的 import PySide6：版本、qVersion、QLibraryInfo 指哪，一次读完。"""
    root = os.path.abspath(root)
    rc, blob = run_window_script(root, [bindings_script()], timeout=timeout)
    if rc != 0:
        return 2, ["[FAIL] the packaged window would not run the import of %s (rc=%d): %s"
                   % (" and ".join(BINDINGS_IMPORT), rc, one_line(blob)[:400])]
    facts, missing = bindings_facts(blob)
    if missing:
        return 2, ["[FAIL] the packaged window did not report %s from inside the package (the run said: %s)"
                   % (", ".join(missing), one_line(blob)[:400])]
    lines = []
    versions = facts["versions"].split()
    if len(versions) != 3:
        return 2, ["[FAIL] the packaged window reported the versions in another shape: %r" % facts["versions"]]
    pyside, shiboken, qt = versions
    if pyside != verify_pyside6.PIN or shiboken != verify_pyside6.PIN:
        lines.append("[FAIL] the package imports PySide6 %s / shiboken6 %s and the pin is %s (tools/runtime/verify_qt.py "
                     "QT_VERSION): the wheels that were shipped are not the pinned ones" % (pyside, shiboken,
                                                                                          verify_pyside6.PIN))
    if qt != verify_pyside6.PIN:
        lines.append("[FAIL] the Qt inside the package answers qVersion() = %s and the pin is %s: the bindings and the "
                     "shipped Qt are two different builds" % (qt, verify_pyside6.PIN))
    prefix = facts["prefix"]
    if not common.is_inside(prefix, root):
        lines.append("[FAIL] the QLibraryInfo prefix of the package is %s, which is not inside the package %s: the "
                     "bindings came up on another Qt than the one this package ships" % (prefix, root))
    module = facts["module"]
    if not common.is_inside(module, os.path.join(root, deploy_pyside6.SITE_IN_PACKAGE)):
        lines.append("[FAIL] the imported PySide6 lives at %s, which is not inside %s: the package imported a binding "
                     "that is not its own" % (module, deploy_pyside6.SITE_IN_PACKAGE))
    if lines:
        return 2, lines
    lines.append("[OK] the package imports its own bindings: PySide6 %s / shiboken6 %s, Qt qVersion %s, QLibraryInfo "
                 "prefix %s (inside the package), plugins %s" % (pyside, shiboken, qt, prefix, facts["plugins"]))
    return 0, lines
