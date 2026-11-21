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

import deploy_pyside6
import portable_common as common
import verify_pyside6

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

MENU_CELL = "menu"
WIDGETS_CELL = "widgets"
CAPABILITY_LINE_PREFIX = "[CAPABILITY] "


def fixture_facts(fixtures=None):
    """期望值从资产清单取；末帧是 VMD 所有键帧的最大值。-> ({名字: {path, sha256, end_frame}}, [失败行])"""
    fixtures = fixtures or FIXTURES_DIR
    lines = []
    manifest_path = os.path.join(fixtures, "manifest.json")
    if not os.path.isfile(manifest_path):
        return None, ["[FAIL] the source of the expected values is not there: %s (the asset manifest: both the last frame and the sha256 come from it)" % manifest_path]
    try:
        manifest = common.read_json(manifest_path)
    except (ValueError, OSError) as exc:
        return None, ["[FAIL] %s is unreadable: %s" % (manifest_path, exc)]
    entries = {}
    for entry in manifest.get("fixtures", []):
        entries[os.path.basename(entry.get("path", ""))] = entry
    facts = {}
    for name in (WINDOW_PATH_MODEL, WINDOW_PATH_MOTION):
        path = os.path.join(fixtures, name)
        entry = entries.get(name)
        if entry is None:
            lines.append("[FAIL] the manifest has no entry for %s (an expected value with no source)" % name)
            continue
        if not os.path.isfile(path):
            lines.append("[FAIL] the input is not there: %s?" % path)
            continue
        digest = common.sha256_file(path)
        committed = (entry.get("pollution") or {}).get("frozen_sha256") or entry.get("sha256")
        if committed != digest:
            lines.append("[FAIL] the bytes of %s are not the ones the manifest says (the anchor of the committed bytes %s, on disk %s)"
                         % (path, committed, digest))
            continue
        frames = []
        for value in (entry.get("key_frames") or {}).values():
            frames += [int(frame) for frame in value]
        facts[name] = {"path": path, "sha256": digest,
                       "end_frame": max(frames) if frames else 0}
    if lines:
        return None, lines
    return facts, lines


def model_facts(name=WINDOW_PATH_MODEL, fixtures=None):
    """测试样机的期望值从资产清单取。-> ({path, sha256, bones}, [失败行])"""
    fixtures = fixtures or FIXTURES_DIR
    path = os.path.join(fixtures, name)
    manifest_path = os.path.join(fixtures, "manifest.json")
    if not os.path.isfile(manifest_path):
        return None, ["[FAIL] the source of the expected values is not there: %s (the asset manifest: the bone count and the sha256 both come from it)" % manifest_path]
    try:
        manifest = common.read_json(manifest_path)
    except (ValueError, OSError) as exc:
        return None, ["[FAIL] %s is unreadable: %s" % (manifest_path, exc)]
    entry = None
    for candidate in manifest.get("fixtures", []):
        if os.path.basename(candidate.get("path", "")) == name:
            entry = candidate
            break
    if entry is None:
        return None, ["[FAIL] the manifest has no entry for %s (an expected value with no source)" % name]
    if not os.path.isfile(path):
        return None, ["[FAIL] the input is not there: %s" % path]
    digest = common.sha256_file(path)
    committed = (entry.get("pollution") or {}).get("frozen_sha256") or entry.get("sha256")
    if committed != digest:
        return None, ["[FAIL] the bytes of %s are not the ones the manifest says (the anchor of the committed bytes %s, on disk %s)"
                      % (path, committed, digest)]
    bones = (entry.get("counts") or {}).get("bones")
    if not isinstance(bones, int) or isinstance(bones, bool):
        return None, ["[FAIL] the manifest does not say how many bones %s holds (counts.bones): the loading reading would have no source" % name]
    return {"path": path, "sha256": digest, "bones": bones}, []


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


def a_capability_line(blob):
    found = None
    for line in str(blob).splitlines():
        if line.startswith(CAPABILITY_LINE_PREFIX):
            found = line[len(CAPABILITY_LINE_PREFIX):]
    return found


def capability_tables_script(languages):
    lines = ["import json", "import mmdm"]
    for language in languages:
        if language:
            lines.append("mmdm.invoke_operator('set_language', language=%r)" % language)
        lines.append("print(%r + %r + ' ' + json.dumps(mmdm.invoke_operator('capability_table')['data'],"
                     " ensure_ascii=False))" % (CAPABILITY_LINE_PREFIX, language or ""))
    return "\n".join(lines) + "\n"


def read_the_menu_tables(root, languages, timeout=WINDOW_PATH_TIMEOUT, work_root=None):
    """一次进程读完所有语言的菜单表；包验收与 README 都读这一份。-> ({语言: 表}, [失败行])"""
    languages = tuple(languages)
    made = work_root is None
    if made:
        work_root, tried = common.work_dir_outside(common.REPO_ROOT, os.path.abspath(root))
        if work_root is None:
            return None, ["[FAIL] cannot create a working directory outside the package and outside the repository"
                          " (reading the menu table means running that exe there): %s" % "; ".join(tried)]
    named = [language for language in languages if language]
    try:
        env = common.render_env(named[0]) if named else common.purified_env()
        rc, blob = run_in_the_package(root, [], cwd=work_root, timeout=timeout, env=env,
                                      script=capability_tables_script(languages))
    finally:
        if made:
            shutil.rmtree(work_root, ignore_errors=True)
    if rc != 0:
        return None, ["[FAIL] %s python - (reading its capability table) will not run (rc=%d): %s"
                      % (common.GUI_PACKAGE_NAME, rc, one_line(blob)[:400])]
    tables = {}
    lines = []
    for line in str(blob).splitlines():
        if not line.startswith(CAPABILITY_LINE_PREFIX):
            continue
        which, _, text = line[len(CAPABILITY_LINE_PREFIX):].partition(" ")
        try:
            table = json.loads(text)
        except ValueError as exc:
            lines.append("[FAIL] the reading of that call is not JSON (%s): %s" % (exc, one_line(text)[:400]))
            continue
        rows = table.get(MENU_CELL)
        if not isinstance(rows, list) or not rows:
            lines.append("[FAIL] the reading of that call carries no %r list: the menu this window builds cannot be"
                         " judged at all (it reads %r)" % (MENU_CELL, table.get(MENU_CELL)))
            continue
        tables[which or None] = table
    absent = [language for language in languages if language not in tables and not lines]
    if absent and not lines:
        lines.append("[FAIL] that run printed no capability table for %s (%s<json>): %s"
                     % (", ".join(str(one) for one in absent), CAPABILITY_LINE_PREFIX.strip(),
                        one_line(blob)[:400]))
    if lines:
        return None, lines
    return tables, lines


def read_the_menu_table(root, language=None, timeout=WINDOW_PATH_TIMEOUT, work_root=None):
    tables, lines = read_the_menu_tables(root, [language], timeout=timeout, work_root=work_root)
    if tables is None:
        return None, lines
    return tables.get(language), lines


def packaged_actions(root, language, timeout=WINDOW_PATH_TIMEOUT):
    """语言必填：一次渲染只出一种语言，不能跟着构建机区域走。-> (rows, [失败行])"""
    if not str(language or "").strip():
        return [], ["[FAIL] packaged_actions() has to name the language: one render produces one language"]
    table, lines = read_the_menu_table(root, language=language, timeout=timeout)
    if table is None:
        return [], lines
    return table[MENU_CELL], []


def one_line(text, limit=400):
    joined = " / ".join(line.strip() for line in str(text or "").splitlines() if line.strip())
    return joined[:limit]


def the_operators_the_product_declares(root, timeout=WINDOW_PATH_TIMEOUT, work_root=None):
    made = work_root is None
    if made:
        work_root, tried = common.work_dir_outside(common.REPO_ROOT, os.path.abspath(root))
        if work_root is None:
            return None, ["[FAIL] cannot create a working directory outside the package: %s" % "; ".join(tried)]
    try:
        rc, blob = run_in_the_package(root, ["--api-json"], cwd=work_root, timeout=timeout)
    finally:
        if made:
            shutil.rmtree(work_root, ignore_errors=True)
    if rc != 0:
        return None, ["[FAIL] --api-json of %s will not run (rc=%d): %s"
                      % (common.GUI_PACKAGE_NAME, rc, one_line(blob))]
    try:
        document = json.loads(blob)
    except ValueError as exc:
        return None, ["[FAIL] --api-json of %s is not JSON (%s): %s" % (common.GUI_PACKAGE_NAME, exc, one_line(blob))]
    names = [entry.get("name") for entry in document.get("operators") or [] if isinstance(entry, dict)]
    if not names:
        return None, ["[FAIL] --api-json of %s declares no operator: the menu's landing cannot be judged"
                      % common.GUI_PACKAGE_NAME]
    return {"schema": document.get("schema"), "names": names}, []


def check_menu_wiring(root, timeout=WINDOW_PATH_TIMEOUT, work_root=None):
    root = os.path.abspath(root)
    lines = []

    def note(ok, good, bad):
        lines.append(("[OK] " + good) if ok else ("[FAIL] " + bad))
        return ok

    table, problems = read_the_menu_table(root, timeout=timeout, work_root=work_root)
    lines += problems
    if table is None:
        return 2, lines
    declared, problems = the_operators_the_product_declares(root, timeout=timeout, work_root=work_root)
    lines += problems
    if declared is None:
        return 2, lines
    rows = table[MENU_CELL]
    names = set(declared["names"])
    unlanded, missing_script, unlabelled = [], [], []
    for row in rows:
        command = row.get("command") or ""
        landing = row.get("landing")
        if not landing:
            continue
        if landing == "call":
            if command not in names:
                unlanded.append((row.get("name"), command))
        elif landing == "script":
            path = os.path.join(root, command.replace("/", os.sep))
            if not os.path.isfile(path):
                missing_script.append((row.get("name"), command))
        else:
            unlanded.append((row.get("name"), "%s (not a landing this window knows)" % landing))
        if not str(row.get("label") or "").strip():
            unlabelled.append(row.get("name"))
    scene_rows = sum(1 for row in rows if not row.get("landing"))
    note(not unlanded,
         "every menu row that lands on a call names an operator this build registers (%d row(s): %d the scene writes"
         " itself, %d of the rest calls, schema %s)"
         % (len(rows), scene_rows, sum(1 for row in rows if row.get("landing") == "call"), declared["schema"]),
         "these menu rows land on a call this build does not register (a dead menu entry): %s"
         % "; ".join("%s -> %r" % (name, command) for name, command in unlanded))
    note(not missing_script,
         "every menu row that lands on a script carries that script (the file is in the package)",
         "these menu rows land on a script the package does not carry: %s"
         % "; ".join("%s -> %r" % (name, command) for name, command in missing_script))
    note(not unlabelled,
         "every menu row carries the text it shows (%d row(s))" % len(rows),
         "these menu rows show no text at all: %s" % ", ".join(unlabelled))
    if any(line.startswith("[FAIL]") for line in lines):
        return 2, lines
    lines.append("[OK] the menu of %s is wired: %d row(s), %d of them written by the scene itself and every landing of"
                 " the rest an operator of this build or a script the package carries"
                 % (common.GUI_PACKAGE_NAME, len(rows), scene_rows))
    return 0, lines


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


def check_catalog_keys(root, language=None, timeout=WINDOW_PATH_TIMEOUT):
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
    rows, problems = read_the_menu_table(root, language=language, timeout=timeout)
    lines += problems
    if rows is None:
        return 2, lines
    wanted = []
    for key in CATALOG_MENU_KEYS:
        wanted.append(key)
    for row in rows[MENU_CELL]:
        wanted.append("action." + the_suffix_of(row.get("name") or ""))
    absent = [key for key in wanted if not str((table.get(key) or {}).get(language, "")).strip()]
    note(not absent,
         "every key this window needs has %s text in the packaged catalog (%d key(s): the four menu titles and one"
         " text per menu row)" % (language, len(wanted)),
         "the packaged %s has no %s text for these keys: %s -- the window would show a key where a person reads a"
         " name" % (catalog_rel, language, ", ".join(absent)))
    known = set(wanted)
    orphans = sorted(key for key in table
                     if (key.startswith("action.") or key in CATALOG_MENU_KEYS) and key not in known)
    note(not orphans,
         "the catalog declares no text for a row this window does not build (no orphan action key)",
         "these action keys have no row in the menu this window builds: %s" % ", ".join(orphans))
    if any(line.startswith("[FAIL]") for line in lines):
        return 2, lines
    lines.append("[OK] the packaged catalog carries the text of every row of this menu (language %s, %d key(s))"
                 % (language, len(wanted)))
    return 0, lines


CATALOG_MENU_KEYS = ("menu.file", "menu.edit", "menu.view", "menu.help")


def the_suffix_of(name):
    prefix = "mmdm_action_"
    return name[len(prefix):] if name.startswith(prefix) else name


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


def check_the_capability_table(root, timeout=WINDOW_PATH_TIMEOUT):
    root = os.path.abspath(root)
    lines = []
    languages = common.package_languages()
    tables, problems = read_the_menu_tables(root, languages, timeout=timeout)
    lines += problems
    for language in languages:
        table = (tables or {}).get(language)
        if table is None:
            continue
        widgets = [one for one in (table.get(WIDGETS_CELL) or []) if isinstance(one, dict)]
        rows = [one for one in (table.get(MENU_CELL) or []) if isinstance(one, dict)]
        absent = [one.get("name") for one in widgets if not one.get("present")]
        unlabelled = [one.get("name") for one in rows if not str(one.get("label") or "").strip()]
        if not widgets:
            lines.append("[FAIL] the capability table of the packaged window lists no widget at all (%s): the tree it"
                         " builds cannot be judged" % language)
            continue
        if not rows:
            lines.append("[FAIL] the capability table of the packaged window lists no menu row at all (%s)" % language)
            continue
        if absent:
            lines.append("[FAIL] these key widgets are not in the tree the packaged window builds (%s, %d of %d"
                         " missing): %s" % (language, len(absent), len(widgets), ", ".join(absent)))
            continue
        if unlabelled:
            lines.append("[FAIL] these menu rows show no text in the package's %s catalog (a person would read the"
                         " key itself): %s" % (language, ", ".join(unlabelled)))
            continue
        lines.append("[OK] the packaged window builds its widget tree and every menu row carries its text"
                     " (%d of %d key widgets present, %d menu row(s), language %s)"
                     % (len(widgets), len(widgets), len(rows), language))
    if not languages:
        lines.append("[FAIL] the package names no language at all: the capability table cannot be read in one")
    return (2 if any(line.startswith("[FAIL]") for line in lines) else 0), lines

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
    if not common.IS_WINDOWS:
        return 0, ["[INFO] the bindings are not part of the package on this platform (see deploy_pyside6.collect), so "
                   "there is nothing to import"]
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
        lines.append("[FAIL] the package imports PySide6 %s / shiboken6 %s and the pin is %s (tools/verify_qt.py "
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
