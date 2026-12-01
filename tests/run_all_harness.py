#!/usr/bin/env python3
import ast
import glob
import json
import os
import re
import shutil
import subprocess
import sys

import tmp_root

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RUN_ALL = os.path.join(HERE, "run_all.py")
PYTHON = sys.executable
TMP = tmp_root.tmp_dir("run-all-harness")
FAKE_NINJA = os.path.join(HERE, "fake_ninja_for_tests", "fake_ninja.py")
#: 假 ninja 那一层壳：Windows 上是一份 .cmd，别处是一份可执行的 shell 脚本。
FAKE_NINJA_WRAPPER = "fake-ninja.cmd" if os.name == "nt" else "fake-ninja"
#: 夹具里顶替窗口程序的那一支真程序：起得来、说得出一句话就够（Windows 上是 where.exe，别处是 true）。
FAKE_WINDOW_PROGRAM = (os.path.join(os.environ.get("WINDIR", "C:/Windows"), "System32", "where.exe")
                       if os.name == "nt" else shutil.which("true"))

NOW = 1700000000.0
OLD = NOW - 3600.0
NEW = NOW + 3600.0

MODULE_HEAD = """import os
import unittest


class ProbeTest(unittest.TestCase):
"""


def trivial_module(cases=1, pid=False, sleep=0.0):
    body = []
    for index in range(cases):
        body.append("    def test_case_%d(self):" % index)
        if sleep:
            body.append("        import time")
            body.append("        time.sleep(%s)" % sleep)
        if pid:
            body.append('        print("[PID] %d" % os.getpid())')
        body.append("        self.assertTrue(True)")
    return MODULE_HEAD + "\n".join(body) + "\n"


BLOCK_MARK = "# BLOCK-MODULE: block_partition"

def blocked_module(blocks=((0, 1), (2,)), cases=3, pid=False, sleep=0.0, head="", body_extra="",
                  declaration=None, mark=True, function_name="block_partition", whole=False,
                  imports=()):
    body = [BLOCK_MARK if mark else "", "", "", head, "", "",
            "class ProbeTest(unittest.TestCase):"]
    if pid:
        body.append("    def test_prints_its_pid(self):")
        body.append('        print("[PID] %d" % os.getpid())')
        body.append("        self.assertTrue(True)")
    for index in range(cases):
        body.append("    def test_case_%d(self):" % index)
        if sleep:
            body.append("        import time")
            body.append("        time.sleep(%s)" % sleep)
        body.append("        self.assertTrue(True)")
    if declaration is None:
        declaration = _default_declaration(blocks)
    body.append("")
    body.append("")
    if whole:
        body.extend(declaration)
    else:
        body.append("def %s():" % function_name)
        body.append('    """这三块的产物路径互不相交，也不共享可变状态。"""')
        for line in declaration:
            body.append("    " + line)
    body.append(body_extra)
    header = "import os\nimport unittest\n\nfrom run_all import block\n"
    for extra_import in imports:
        header += extra_import + "\n"
    return header + "\n\n" + "\n".join(line for line in body if line is not None) + "\n"


def _default_declaration(blocks):
    lines = ["return ("]
    entries = []
    for item in blocks:
        name, why = item[0], item[1]
        members = ", ".join("ProbeTest.test_case_%d" % index for index in item[2:]) or "None"
        entries.append('        block(%r, %r, %s),' % (name, why, members))
    lines += entries
    lines.append("    )")
    return lines


def local_imports(text, module_level_only=False):
    names = set()
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return names
    pending = [tree]
    while pending:
        node = pending.pop()
        if module_level_only and isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if isinstance(node, ast.Import):
            for alias in node.names:
                names.add(alias.name.split(".")[-1] if alias.name.startswith("tools.") else alias.name.split(".")[0])
            continue
        if isinstance(node, ast.ImportFrom):
            if node.level == 0 and node.module:
                if node.module == "tools" or node.module.startswith("tools."):
                    names.add(node.module.split(".")[-1])
                    names.update(alias.asname or alias.name for alias in node.names)
                else:
                    names.add(node.module.split(".")[0])
            continue
        pending.extend(ast.iter_child_nodes(node))
    return names


def uncopied_imports(repo, dirs=("tests", "tools")):
    problems = []
    for folder in dirs:
        base = os.path.join(repo, folder)
        if not os.path.isdir(base):
            continue
        for name in sorted(os.listdir(base)):
            if not name.endswith(".py"):
                continue
            with open(os.path.join(base, name), "r", encoding="utf-8", errors="replace") as handle:
                text = handle.read()
            for module in sorted(local_imports(text, module_level_only=True)):
                real = [os.path.join(HERE, module + ".py")]
                real += glob.glob(os.path.join(ROOT, "tools", "**", module + ".py"), recursive=True)
                if not any(os.path.isfile(item) for item in real):
                    continue
                if not any(glob.glob(os.path.join(repo, other, "**", module + ".py"), recursive=True)
                           for other in dirs):
                    problems.append("%s/%s imports %s, and this fake repo does not hold it"
                                    " (the real one is under tests/ or tools/)" % (folder, name, module))
    return problems


REGISTRY_TABLES = ("FULL_TIER_ONLY", "SELF_TEST_ONLY", "PACKAGE_STAGE_CONSUMERS", "WINDOW_COLD_START_BUDGETS",
                   "WINDOWLESS_HOST_MODULES", "WINDOW_HOST_REASONS", "WINDOW_HOST_CLASSES")


def without_registries(text):
    for name in REGISTRY_TABLES:
        if "%s = {}" % name in text:
            continue
        if not re.search(r"(?m)^%s = \{" % name, text):
            continue
        text = re.sub(r"(?ms)^%s = \{.*?\n\}" % name, "%s = {}" % name, text, count=1)
        assert "%s = {}" % name in text, "%s was not cleared" % name
    return text


def register(text, table, name, reason):
    marker = "%s = {}" % table
    if marker in text:
        return text.replace(marker, '%s = {\n    "%s": "%s",\n}' % (table, name, reason), 1)
    marker = "%s = {" % table
    assert marker in text, "cannot find %s" % table
    return text.replace(marker, '%s = {\n    "%s": "%s",' % (table, name, reason), 1)


def fake_ninja_env_from(repo):
    wrapper = os.path.join(repo, "build", FAKE_NINJA_WRAPPER)
    graph = os.path.join(repo, "build", "fake-graph.json")
    if not os.path.isfile(wrapper):
        return {}
    return {"MMDM_NINJA": wrapper, "FAKE_NINJA_GRAPH": graph}


def fake_ninja_env(repo, targets, deps=None):
    build = os.path.join(repo, "build")
    os.makedirs(build, exist_ok=True)
    graph = os.path.join(build, "fake-graph.json")
    if targets is not None:
        with open(graph, "w", encoding="utf-8", newline="\n") as handle:
            json.dump({"targets": targets, "deps": deps or {}}, handle, ensure_ascii=False, indent=2)
    wrapper = os.path.join(build, FAKE_NINJA_WRAPPER)
    if os.name == "nt":
        with open(wrapper, "w", encoding="utf-8", newline="\r\n") as handle:
            handle.write("@echo off\r\n\"%s\" \"%s\" %%*\r\n" % (PYTHON, FAKE_NINJA))
    else:
        with open(wrapper, "w", encoding="utf-8", newline="\n") as handle:
            handle.write('#!/bin/sh\nexec "%s" "%s" "$@"\n' % (PYTHON, FAKE_NINJA))
        os.chmod(wrapper, 0o755)
    return {"MMDM_NINJA": wrapper, "FAKE_NINJA_GRAPH": graph}


def install_window_program(repo, name):
    """把顶替窗口程序的那一支真程序放进假树的 build/：它得能跑起来，所以那一份是可执行的。"""
    target = os.path.join(repo, "build", name)
    shutil.copyfile(FAKE_WINDOW_PROGRAM, target)
    os.chmod(target, 0o755)
    return target


def render_registry_value(value):
    if isinstance(value, tuple):
        return "(%s)" % ", ".join(repr(item) for item in value)
    return repr(value)


def apply_registry(text, table, mapping):
    body = "%s = {}" % table
    assert body in text, "the copy has no empty %s" % table
    filled = "%s = {\n" % table + "".join('    "%s": %s,\n' % (key, render_registry_value(value))
                                          for key, value in mapping.items()) + "}"
    return text.replace(body, filled, 1)


RUNNER_PARTS = ("run_all.py", "run_all_graph.py", "run_all_collect.py", "run_all_plan.py",
                "run_all_worker.py", "run_all_report.py", "run_all_lock.py", "tmp_root.py",
                "not_judged.py", "run_all_subtree.py", "window_ledger.py", "src_read_audit.py")


#: runner 那一族自己 import 的 tools 模块：假树里没有它，一个 import 就让整块红。
RUNNER_TOOL_PARTS = ("package_docs/package_names.py",)


def runner_family_texts():
    texts = {}
    for name in RUNNER_PARTS:
        with open(os.path.join(HERE, name), "r", encoding="utf-8") as handle:
            texts[name] = handle.read()
    return texts


def touch(path):
    with open(path, "w", encoding="utf-8", newline="\n"):
        pass


def copy_tools(repo, rels):
    """把这些工具模块按仓库里的包路径搬进假仓库，连同两级 __init__.py。"""
    tools_dir = os.path.join(repo, "tools")
    os.makedirs(tools_dir, exist_ok=True)
    touch(os.path.join(tools_dir, "__init__.py"))
    for rel in rels:
        target = os.path.join(tools_dir, rel.replace("/", os.sep))
        folder = os.path.dirname(target)
        os.makedirs(folder, exist_ok=True)
        touch(os.path.join(folder, "__init__.py"))
        shutil.copyfile(os.path.join(ROOT, "tools", rel.replace("/", os.sep)), target)


def write_runner_tools(repo):
    copy_tools(repo, RUNNER_TOOL_PARTS)


def write_runner_family(tests_dir, texts):
    for name, text in texts.items():
        with open(os.path.join(tests_dir, name), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)


def clear_registries(texts):
    for name, text in list(texts.items()):
        texts[name] = without_registries(text)
    emptied = set()
    for text in texts.values():
        for table in REGISTRY_TABLES:
            if "%s = {}" % table in text:
                emptied.add(table)
    missing = sorted(set(REGISTRY_TABLES) - emptied)
    assert not missing, "these tables were cleared in no runner part at all: %s" % missing
    return texts


def apply_registries(texts, registries):
    for table, mapping in (registries or {}).items():
        for name, text in list(texts.items()):
            if "%s = {}" % table in text:
                texts[name] = apply_registry(text, table, mapping)
                break
        else:
            raise AssertionError("no runner part holds an empty %s" % table)
    return texts


def apply_edits(texts, edits):
    for old, new in edits:
        hits = [name for name, text in texts.items() if old in text]
        assert len(hits) == 1, "cannot patch it (found in %d runner part(s)): %r" % (len(hits), old)
        texts[hits[0]] = texts[hits[0]].replace(old, new, 1)
    return texts


def patch_repo(repo, edits):
    tests_dir = os.path.join(repo, "tests")
    texts = {}
    for name in RUNNER_PARTS:
        with open(os.path.join(tests_dir, name), "r", encoding="utf-8") as handle:
            texts[name] = handle.read()
    write_runner_family(tests_dir, apply_edits(texts, edits))
    write_runner_tools(repo)


PORTABLE_STUB = '''# the fake tree's packaging implementation: the artifact verdict asks it where the
# delivered binaries live, and nothing else in a fake tree may reach the real one
import os
import types

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
PORTABLE_EXE_DIR = os.path.join(REPO, "build", "portable-build")
PACKAGE_ZIP_ENV = "MMDM_TEST_PACK_ZIP"
PACKAGE_STAGE_ENV = "MMDM_TEST_PACK_STAGE"
common = types.SimpleNamespace(CLI_BUILD_NAME="mmdm.exe")
'''

def make_repo(name, modules, edits=(), ninja=("mmdm.exe",), gui_exe=False, src="// fake\n",
              registries=None, portable=True):
    repo = os.path.join(TMP, name)
    # Windows 上被杀的块会留下暂时被占的假树；把它挪开而不是等待，判据不睡。
    for attempt in range(20):
        shutil.rmtree(repo, ignore_errors=True)
        if not os.path.exists(repo):
            break
        aside = "%s-stale-%d-%d" % (repo, os.getpid(), attempt)
        try:
            os.replace(repo, aside)
        except OSError:
            continue
        shutil.rmtree(aside, ignore_errors=True)
    if os.path.exists(repo):
        raise AssertionError("the fake tree %s is still there: a file in it is held by another process" % repo)
    for part in ("tests", "build", "src"):
        os.makedirs(os.path.join(repo, part))
    texts = apply_edits(apply_registries(clear_registries(runner_family_texts()), registries), edits)
    write_runner_family(os.path.join(repo, "tests"), texts)
    write_runner_tools(repo)
    for filename, text in modules.items():
        with open(os.path.join(repo, "tests", filename), "w",
                  encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    src_path = os.path.join(repo, "src", "main.cpp")
    with open(src_path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(src)
    os.utime(src_path, (OLD, OLD))
    exe = os.path.join(repo, "build", "mmdm.exe")
    with open(exe, "wb") as handle:
        handle.write(b"not a real exe\n")
    os.utime(exe, (NEW, NEW))
    if portable:
        with open(os.path.join(repo, "tests", "portable_support.py"), "w",
                  encoding="utf-8", newline="\n") as handle:
            handle.write(PORTABLE_STUB)
        exe_dir = os.path.join(repo, "build", "portable-build")
        os.makedirs(exe_dir, exist_ok=True)
        portable_exe = os.path.join(exe_dir, "mmdm.exe")
        with open(portable_exe, "wb") as handle:
            handle.write(b"not a real portable exe\n")
        os.utime(portable_exe, (NEW, NEW))
    if gui_exe:
        leftover = os.path.join(repo, "build", "mmdm_gui.exe")
        with open(leftover, "wb") as handle:
            handle.write(b"left over from another configuration\n")
        os.utime(leftover, (OLD, OLD))
    targets = None
    if ninja is not None:
        targets = {name: ["../src/main.cpp"] for name in ninja}
    fake_ninja_env(repo, targets)
    return repo


def runner_argv(repo, *args):
    return [PYTHON, os.path.join(repo, "tests", "run_all.py"),
            "--mmdm", os.path.join(repo, "build", "mmdm.exe"), *args]


def run(repo, *args, **kwargs):
    env = dict(os.environ)
    env.update(fake_ninja_env_from(repo))
    env.update(kwargs.pop("env", None) or {})
    return subprocess.run(runner_argv(repo, *args), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", cwd=repo, env=env)


def start(repo, *args, **kwargs):
    env = dict(os.environ)
    env.update(fake_ninja_env_from(repo))
    env.update(kwargs.pop("env", None) or {})
    return subprocess.Popen(runner_argv(repo, *args), stdin=kwargs.pop("stdin", None),
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            encoding="utf-8", errors="replace", cwd=repo, env=env)


def finish(proc):
    stdout, stderr = proc.communicate()
    return proc.returncode, stdout or "", stderr or ""


def result_path(proc):
    for line in (proc.stdout or "").splitlines():
        if line.startswith("[FILE] "):
            return line[len("[FILE] "):].split(" (")[0].strip()
    return None


def result_body(proc):
    path = result_path(proc)
    if not path or not os.path.isfile(path):
        return ""
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def reading_from_path(path):
    """一份已经写在盘上的读数：header 的格子 + 逐条记录（机读孪生）。没有就是空的那一份。"""
    empty = {"path": path, "header": {}, "records": []}
    if not path:
        return empty
    jsonl = os.path.splitext(path)[0] + ".jsonl"
    if not os.path.isfile(jsonl):
        return empty
    with open(jsonl, "r", encoding="utf-8") as handle:
        rows = [json.loads(line) for line in handle.read().splitlines() if line.strip()]
    header = next((row["fields"] for row in rows if row.get("kind") == "header"), {})
    return {"path": path, "header": header,
            "records": [row for row in rows if row.get("kind") != "header"]}


def reading(proc):
    return reading_from_path(result_path(proc))


def reading_from_text(text):
    """一段 stdout 里只借 [FILE] 那个指针找到读数，不读它的句子。"""
    for line in (text or "").splitlines():
        if line.startswith("[FILE] "):
            return reading_from_path(line[len("[FILE] "):].split(" (")[0].strip())
    return {"path": None, "header": {}, "records": []}


def header_cell(proc, key):
    return reading(proc)["header"].get(key)


def records(proc, kind):
    return [row for row in reading(proc)["records"] if row.get("kind") == kind]


def run_record(proc):
    rows = records(proc, "run")
    return rows[0] if rows else {}


def case_records(proc, module=None):
    rows = records(proc, "case")
    return [row for row in rows if module is None or row.get("module") == module]


def stdout_lines(proc):
    return [line for line in (proc.stdout or "").splitlines() if line.strip()]


def result_line_text(text):
    for line in (text or "").splitlines():
        if line.startswith("[RESULT] "):
            return line
    return ""


def result_line(proc):
    return result_line_text(proc.stdout if hasattr(proc, "stdout") else proc)


def section_names(body):
    return re.findall(r"(?m)^===== (.*) =====$", body)


def module_text(body, name):
    parts = re.split(r"(?m)^===== (.*) =====$", body)
    for index in range(1, len(parts), 2):
        if parts[index] == name:
            return parts[index + 1]
    return ""


ELAPSED_FIELD = re.compile(r"(?<==)\s*[0-9.]+s\b")
JOBS_FIELD = re.compile(r"(?<=jobs=)\d+")
#   块场景的落点带着这一趟整跑自己的 run token（同名的就是同一件事）：它是身份，不是判词的一部分。
SCENE_RUN_FIELD = re.compile(r"-[0-9]+-[0-9a-f]{8}(?=\.(?:json|transcript\.txt))")

CASE_FIELD = re.compile(r"^\[CASE\] module=(?P<module>\S+) case=(?P<case>\S+) status=(?P<status>\S+) "
                        r"elapsed=(?P<elapsed>\S*)(?: reason=(?P<reason>.*))?$")
RUN_FIELDS = re.compile(r"cases=(?P<cases>\d+) pass=(?P<pass>\d+) fail=(?P<fail>\d+) "
                        r"error=(?P<error>\d+) skip=(?P<skip>\d+) unknown=(?P<unknown>\d+)$")
NOT_COUNTED_STATUSES = ("not-run",)


def case_rows(body):
    rows = []
    for line in body.splitlines():
        if not line.startswith("[CASE] "):
            continue
        match = CASE_FIELD.match(line)
        rows.append(match.groupdict() if match else {"raw": line})
    return rows


def account(body):
    rows = case_rows(body)
    run = [line for line in body.splitlines() if line.startswith("[RUN] ")]
    match = RUN_FIELDS.search(run[0]) if run else None
    counts = match.groupdict() if match else None
    problems = []
    if counts is None:
        return {"rows": rows, "counts": None,
                "problems": ["there is no [RUN] line to check the [CASE] rows against"]}
    have = {}
    for row in rows:
        if "raw" in row:
            problems.append("this line is not shaped like a [CASE] row: %s" % row["raw"])
            continue
        have[row["status"]] = have.get(row["status"], 0) + 1
    if len(rows) != int(counts["cases"]):
        problems.append("the [RUN] line says cases=%s while the file holds %d [CASE] line(s)"
                        " (every case has exactly one line)" % (counts["cases"], len(rows)))
    for status, wanted in sorted(counts.items()):
        if status == "cases":
            continue
        if have.get(status, 0) != int(wanted):
            problems.append("[RUN] says %s=%s while %d [CASE] line(s) say status=%s"
                            % (status, wanted, have.get(status, 0), status))
    for status in sorted(have):
        if status not in counts and status not in NOT_COUNTED_STATUSES:
            problems.append("%d [CASE] line(s) say status=%s, which is neither one of the five counts"
                            " on [RUN] nor a declared not-counted status" % (have[status], status))
    return {"rows": rows, "counts": counts, "problems": problems}


def normalise(body):
    lines = []
    in_header = True
    for line in body.splitlines():
        if in_header:
            if line == "[RESULT-BEGIN]":
                in_header = False
            continue
        if line.startswith("[BLOCK] ") or line.startswith("[STAGE] ") or line.startswith("[PERF] "):
            continue
        if re.match(r"^Ran \d+ tests? in ", line):
            continue
        lines.append(JOBS_FIELD.sub("<jobs>", ELAPSED_FIELD.sub("<elapsed>", SCENE_RUN_FIELD.sub("-<run>", line))))
    return lines
