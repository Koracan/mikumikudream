#!/usr/bin/env python3
import argparse
import ast
import contextlib
import glob
import hashlib
import importlib
import io
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")


NON_BUILD_SUFFIXES = (".md",)
BUILD_DESCRIPTION_NAMES = ("cmakelists.txt",)
BUILD_DESCRIPTION_SUFFIXES = (".cmake",)
NINJA_STAMP = "build.ninja"

SOURCE_DIR_OWNERS = {
    "bake": ("mmdm.exe", "mmdm_gui.exe"),
    "cli": ("mmdm.exe", "mmdm_gui.exe"),
    "core": ("mmdm.exe", "mmdm_io_selftest.exe", "motion_sampler_key_order_test.exe",
             "motion_edit_invoke_identity_test.exe", "mmdm_gui.exe"),
    "eval": ("mmdm.exe", "motion_sampler_key_order_test.exe", "motion_edit_invoke_identity_test.exe", "mmdm_gui.exe"),
    "export": ("mmdm.exe", "mmdm_gui.exe"),
    "fixtures": ("mmdm.exe", "mmdm_io_selftest.exe", "mmdm_gui.exe"),
    "gui": ("mmdm_gui.exe",),
    "io": ("mmdm.exe", "mmdm_io_selftest.exe", "motion_sampler_key_order_test.exe",
           "motion_edit_invoke_identity_test.exe", "mmdm_gui.exe"),
    "operators": ("mmdm.exe", "mmdm_io_selftest.exe", "motion_sampler_key_order_test.exe",
                  "motion_edit_invoke_identity_test.exe", "mmdm_gui.exe"),
    "physics": ("mmdm.exe", "motion_sampler_key_order_test.exe", "motion_edit_invoke_identity_test.exe",
                "mmdm_gui.exe"),
    "report": ("mmdm.exe", "mmdm_gui.exe"),
    "runtime": ("mmdm.exe", "mmdm_gui.exe"),
}

NINJA_ENV = "MMDM_NINJA"
NINJA_FALLBACKS = (
    r"C:\Program Files\Microsoft Visual Studio\18\Community\Common7\IDE\CommonExtensions\Microsoft\CMake\Ninja\ninja.exe",
    "ninja",
)
GRAPH_TIMEOUT_SECONDS = 120


def find_ninja():
    tried = []
    for candidate in (os.environ.get(NINJA_ENV),) + NINJA_FALLBACKS:
        if not candidate:
            tried.append("$%s (not set)" % NINJA_ENV)
            continue
        resolved = candidate if os.path.isabs(candidate) else shutil.which(candidate)
        tried.append("%s -> %s" % (candidate, resolved or "not found"))
        if resolved and os.path.isfile(resolved):
            return resolved, tried
    return None, tried


def can_be_started(path):
    """这个文件能不能交给系统去起：Windows 只认映像（MZ 头）与 cmd 能读的 .cmd/.bat 脚本。

    为什么要先看这一眼：把一个**不是映像**的文件交给系统加载器，Windows 会弹一个模态框
    （「不支持的 16 位应用程序」，Wow64 Emulation Layer 事件 1109），无人值守的整跑就停在那儿
    等人点确定。与 tools/pinned_python.py 的 is_a_windows_image() 同源的理由，判的对象不同
    （那边是解释器，这里是 ninja）。**脚本不是映像但能起**：Windows 的 CreateProcess 见到
    .cmd/.bat 会拿 cmd 去读它，所以两者都放行。别的平台没有这一步。
    """
    if os.name != "nt":
        return True
    if os.path.splitext(path)[1].lower() in (".cmd", ".bat"):
        return True
    try:
        with open(path, "rb") as handle:
            return handle.read(2) == b"MZ"
    except OSError:
        return False


NINJA_STDOUT_NOISE = ("Active code page:",)


def ninja_stdout_lines(text):
    for line in (text or "").splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith(NINJA_STDOUT_NOISE):
            yield line


def ninja_node_path(build_dir, name):
    return os.path.normcase(os.path.normpath(os.path.join(build_dir, name)))


def is_under(path, directory):
    path = os.path.normcase(os.path.normpath(path))
    directory = os.path.normcase(os.path.normpath(directory))
    return path.startswith(directory + os.sep)


class BuildGraph(object):
    def __init__(self, build_dir, ninja=None, runner=None, timeout=GRAPH_TIMEOUT_SECONDS):
        self.build_dir = os.path.abspath(build_dir) if build_dir else None
        self.runner = runner or subprocess.run
        self.timeout = timeout
        if ninja is None:
            self.ninja, self.ninja_tried = find_ninja()
        else:
            self.ninja, self.ninja_tried = ninja, ["%s (given explicitly)" % ninja]
        self.tried = []
        self._inputs = {}
        self._deps = None
        self._deps_note = None
        self._targets = None

    def _run(self, args):
        if not self.ninja:
            self.tried.append("ninja not found (tried: %s)" % "; ".join(self.ninja_tried))
            return None
        if not self.build_dir or not os.path.isdir(self.build_dir):
            self.tried.append("build directory does not exist: %r" % (self.build_dir,))
            return None
        if not can_be_started(self.ninja):
            self.tried.append(
                "ninja is not a program that can be started: %s (it has neither a Windows image"
                " header nor a .cmd/.bat body; it is refused here instead of being started, because"
                " handing it to the system loader puts a modal dialog in the middle of an unattended"
                " run)" % self.ninja)
            return None
        command = [self.ninja, "-C", self.build_dir] + list(args)
        self.tried.append(" ".join(command))
        try:
            return self.runner(command, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=self.timeout)
        except (OSError, subprocess.SubprocessError) as exc:
            self.tried.append("cannot run it: %s" % exc)
            return None

    @staticmethod
    def _first_line(text):
        for line in ninja_stdout_lines(text):
            if line.strip():
                return line.strip()
        return ""

    def deps_map(self):
        if self._deps is None:
            proc = self._run(["-t", "deps"])
            if proc is None or proc.returncode != 0:
                self._deps = {}
                self._deps_note = "ninja -t deps is unavailable (rc=%s %s)" % (
                    getattr(proc, "returncode", "?"),
                    self._first_line((getattr(proc, "stderr", "") or "")
                                     + (getattr(proc, "stdout", "") or "")))
            else:
                self._deps = self._parse_deps(proc.stdout)
                self._deps_note = None
        return self._deps, self._deps_note

    def _parse_deps(self, text):
        table = {}
        current = None
        for line in ninja_stdout_lines(text):
            if line.startswith("    "):
                if current is not None:
                    table[current].add(ninja_node_path(self.build_dir, line.strip()))
            elif line.strip():
                current = ninja_node_path(self.build_dir, line.split(":", 1)[0].strip())
                table.setdefault(current, set())
        return table

    def target_nodes(self):
        if self._targets is None:
            proc = self._run(["-t", "targets", "all"])
            if proc is None or proc.returncode != 0:
                self._targets = set()
            else:
                self._targets = {line.split(": ", 1)[0].strip()
                                 for line in ninja_stdout_lines(proc.stdout) if line.strip()}
        return self._targets

    def mentions(self, name):
        stem = os.path.splitext(name)[0].lower()
        for node in self.target_nodes():
            tail = node.replace("/", "\\").split("\\")[-1].strip().lower()
            if tail in (name.lower(), stem) or tail == stem + ".dir":
                return True
        return False

    def inputs_for(self, target):
        if target in self._inputs:
            return self._inputs[target]
        proc = self._run(["-t", "inputs", target])
        if proc is None:
            result = ("unavailable", set(),
                      "cannot run ninja (%s)" % (self.tried[-1] if self.tried else "unknown reason"))
        elif proc.returncode != 0:
            blob = (proc.stdout or "") + (proc.stderr or "")
            if "unknown target" not in blob:
                result = ("unavailable", set(),
                          "ninja rc=%d: %s" % (proc.returncode, self._first_line(blob)))
            elif self.mentions(target):
                result = ("unavailable", set(),
                          "ninja -t inputs reports an unknown target, but the graph has a node with that name (%s) => the names do not line up, falling back to the conservative mode"
                          % self._first_line(blob))
            elif not self.target_nodes():
                result = ("unavailable", set(),
                          "ninja -t inputs reports an unknown target (%s), and the graph does not hold a single node"
                          "(is build.ninja empty / corrupted?) => falling back to the conservative mode" % self._first_line(blob))
            else:
                result = ("unknown-target", set(), self._first_line(blob))
        else:
            nodes = {ninja_node_path(self.build_dir, line.strip())
                     for line in ninja_stdout_lines(proc.stdout) if line.strip()}
            objects = [node for node in nodes if node.lower().endswith((".obj", ".o"))]
            deps, deps_note = self.deps_map()
            for node in list(nodes):
                nodes |= deps.get(node, set())
            if deps_note or (objects and not any(deps.get(node) for node in objects)):
                why = deps_note or ("ninja -t deps reports no dependency at all (e.g. .ninja_deps is missing)"
                                    "and the header ownership of %d .obj files is unknown" % len(objects))
                result = ("unavailable", set(), "ninja -t inputs works, but %s" % why)
            else:
                result = ("ok", nodes, "ninja -t inputs + -t deps = %d nodes" % len(nodes))
        self._inputs[target] = result
        return result


def guarded_binaries(mmdm, build_dir):
    candidates = []
    if build_dir and os.path.isdir(build_dir):
        candidates += [os.path.join(build_dir, name) for name in sorted(os.listdir(build_dir))
                       if name.lower().endswith(".exe")]
    candidates.append(os.path.abspath(mmdm))
    found, seen = [], set()
    for path in candidates:
        key = os.path.normcase(os.path.abspath(path))
        if key in seen or not os.path.isfile(path):
            continue
        seen.add(key)
        found.append(os.path.abspath(path))
    return found


def iter_source_files(src_dir, predicate=None):
    for dirpath, _dirnames, filenames in os.walk(src_dir):
        for name in filenames:
            path = os.path.join(dirpath, name)
            if predicate is None or predicate(path):
                yield path


def newest_file(paths):
    newest_path, newest_mtime = None, None
    for path in paths:
        try:
            mtime = os.path.getmtime(path)
        except OSError:
            continue
        if newest_mtime is None or mtime > newest_mtime:
            newest_mtime, newest_path = mtime, path
    return newest_path, newest_mtime


FOREIGN_WARNING = ("[WARN] %s **is not a target of this build graph** (%s): it is most likely a leftover from "
                   "**a different configuration** (e.g. built once with Qt, the GUI is OFF this time), and this "
                   "configuration will never rebuild it => it **does not take part in the staleness verdict** and "
                   "it is not the thing under test: whichever module executed it, that module's verdict is void (recorded as \"not run\", never as \"passed\"). To put it back under the guard, build once with the same configuration; delete it if you no longer need it.")


def check_binary_staleness(binary, graph, src_dir, conservative_files):
    status, nodes, note = graph.inputs_for(os.path.basename(binary))
    mode = {"ok": "graph", "unknown-target": "foreign"}.get(status, "conservative")
    if mode == "graph":
        inputs = [path for path in nodes
                  if is_under(path, src_dir) and os.path.isfile(path) and not is_documentation(path)]
    elif mode == "foreign":
        inputs = []
    else:
        inputs = conservative_files
    newest, newest_mtime = newest_file(inputs)
    exe_mtime = os.path.getmtime(binary)
    return {"binary": binary, "mtime": exe_mtime, "mode": mode, "graph_status": status, "note": note,
            "inputs_under_src": len(inputs), "newest": newest, "newest_mtime": newest_mtime,
            "stale": mode != "foreign" and newest is not None and exe_mtime < newest_mtime}


def is_documentation(path):
    return path.lower().endswith(NON_BUILD_SUFFIXES)


def is_build_description(path):
    low = path.lower()
    return os.path.basename(low) in BUILD_DESCRIPTION_NAMES or low.endswith(BUILD_DESCRIPTION_SUFFIXES)


def is_build_input(path):
    return not is_documentation(path)


def newest_source_file(src_dir, predicate=None):
    if predicate is None:
        predicate = lambda _path: True   # noqa: E731
    newest_path = None
    newest_mtime = None
    for dirpath, _dirnames, filenames in os.walk(src_dir):
        for name in filenames:
            path = os.path.join(dirpath, name)
            if not predicate(path):
                continue
            try:
                mtime = os.path.getmtime(path)
            except OSError:
                continue
            if newest_mtime is None or mtime > newest_mtime:
                newest_mtime, newest_path = mtime, path
    return newest_path, newest_mtime


def check_stale_binary(mmdm, src_dir, build_dir=None, graph=None, binaries=None):
    if not os.path.isdir(src_dir):
        return False, "src directory does not exist, skipping the staleness check", {"src_dir": src_dir, "checked": False}
    desc_path, desc_mtime = newest_source_file(src_dir, is_build_description)
    conservative_files = sorted(iter_source_files(
        src_dir, lambda path: is_build_input(path) and not is_build_description(path)))
    if not conservative_files and desc_path is None:
        return False, "no build inputs in the src directory (only docs left?), skipping the staleness check", {
            "src_dir": src_dir, "checked": False}
    graph = graph if graph is not None else BuildGraph(build_dir)
    if binaries is None:
        binaries = guarded_binaries(mmdm, build_dir)
    checks = [check_binary_staleness(binary, graph, src_dir, conservative_files)
              for binary in binaries]
    newest_src, newest_src_mtime = None, None
    for check in checks:
        if check["newest"] and (newest_src_mtime is None or check["newest_mtime"] > newest_src_mtime):
            newest_src, newest_src_mtime = check["newest"], check["newest_mtime"]
    stamp_path = os.path.join(build_dir, NINJA_STAMP) if build_dir else None
    stamp_mtime = None
    if stamp_path and os.path.isfile(stamp_path):
        try:
            stamp_mtime = os.path.getmtime(stamp_path)
        except OSError:
            stamp_mtime = None
    detail = {
        "src_dir": src_dir,
        "checked": True,
        "binaries": checks,
        "graph_tried": list(graph.tried),
        "graph_candidates": list(graph.ninja_tried),
        "conservative_files": len(conservative_files),
        "newest_src": newest_src,
        "newest_src_mtime": newest_src_mtime,
        "newest_description": desc_path,
        "newest_description_mtime": desc_mtime,
        "ninja_stamp": stamp_path if stamp_mtime is not None else None,
        "ninja_stamp_mtime": stamp_mtime,
        "exe_mtime": checks[0]["mtime"] if checks else None,
    }
    foreign = [check for check in checks if check["mode"] == "foreign"]
    guarded = [check for check in checks if check["mode"] != "foreign"]
    detail["foreign"] = foreign
    detail["warnings"] = [FOREIGN_WARNING % (check["binary"], check["note"]) for check in foreign]
    stale_checks = [check for check in checks if check["stale"]]
    if stale_checks:
        parts = []
        for check in stale_checks:
            if check["mode"] == "graph":
                how = "build graph: %s" % check["note"]
            else:
                how = ("**build graph unavailable => conservative verdict (every non-doc file under src/ counts as an input)**:"
                       "graph_status=%s %s" % (check["graph_status"], check["note"]))
            parts.append("%s is older than its build inputs (%s): exe mtime=%s < %s mtime=%s"
                         % (check["binary"], how, fmt_time(check["mtime"]),
                            check["newest"], fmt_time(check["newest_mtime"])))
        reason = "; ".join(parts)
        if any(check["mode"] == "conservative" for check in stale_checks):
            reason += "; build graph tried: " + " | ".join(list(graph.ninja_tried) + list(graph.tried))
        return True, reason, detail
    oldest_binary_mtime = min((check["mtime"] for check in guarded), default=None)
    if desc_path is not None:
        if stamp_mtime is None:
            if oldest_binary_mtime is not None and oldest_binary_mtime < desc_mtime:
                reason = ("the binary under test is older than the build description, and there is no build/build.ninja to compare against (configure has never run):"
                          "exe mtime=%s < %s mtime=%s"
                          % (fmt_time(oldest_binary_mtime), desc_path, fmt_time(desc_mtime)))
                return True, reason, detail
        elif desc_mtime > stamp_mtime:
            reason = ("the build description is newer than build/build.ninja (the build description changed but configure+build has not run yet):"
                      "%s mtime=%s > %s mtime=%s"
                      % (desc_path, fmt_time(desc_mtime), stamp_path, fmt_time(stamp_mtime)))
            return True, reason, detail
    modes = sorted({check["mode"] for check in guarded})
    if not guarded:
        how = "this run has no binary under test that belongs to the **current configuration** (see the [WARN] above: none of them are in this build graph)"
    elif modes == ["graph"]:
        how = "build graph (ninja -t inputs + -t deps)"
    elif modes == ["conservative"]:
        how = "**build graph unavailable => conservative verdict** (every non-doc file under src/ counts as an input)"
    else:
        how = "mixed (each binary records its own mode: graph / conservative; see above)"
    summary = ", ".join(
        "%s%s mtime=%s" % (os.path.basename(check["binary"]),
                           "(foreign: not in this build graph, **no verdict**)" if check["mode"] == "foreign" else "",
                           fmt_time(check["mtime"]))
        for check in checks)
    reason = ("the build inputs of every **guarded** binary under test are not newer than it (%s; checked %s; only files under src/ are in scope; "
              "doc files *.md take no part in the verdict, the build description is consumed by build.ninja): %s"
              % (how, ", ".join(os.path.basename(check["binary"]) for check in checks), summary))
    if any(check["mode"] == "conservative" for check in checks):
        reason += "; build graph tried: " + " | ".join(list(graph.ninja_tried) + list(graph.tried))
    return False, reason, detail
def fmt_time(seconds):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(seconds))


def perf_target():
    """块的目标时长（秒）：**生效值** = 环境覆盖口子给的值，否则是那个具名常量。

    口子与 WORKER_TIMEOUT_ENV 同类，理由也一样：判据要在几秒内测「超了」与「没超」这两种
    情形，**不许**为了测它真睡 30 秒。写坏的值（不是数 / ≤ 0）当作没给：提示门槛坏掉不许把
    整跑带崩，也绝不许让它悄悄变成「永不超」。
    """
    try:
        given = float(os.environ.get(PERF_TARGET_ENV, PERF_TARGET_SECONDS))
    except (TypeError, ValueError):
        return float(PERF_TARGET_SECONDS)
    return given if given > 0.0 else float(PERF_TARGET_SECONDS)


def perf_target_text():
    """头部那个 perf-target 键的值：**生效值**，以及它从哪来（被口子改过就说清是谁改的）。"""
    override = os.environ.get(PERF_TARGET_ENV)
    if override:
        return "%gs (overridden by $%s)" % (perf_target(), PERF_TARGET_ENV)
    return "%gs" % perf_target()


ENV_VALUE_PREVIEW = 120


def environment_delta(before, after):
    changed = []
    for key in sorted(set(before) | set(after)):
        old, new = before.get(key), after.get(key)
        if old != new:
            changed.append((key, old, new))
    return changed


def environment_value(value):
    if value is None:
        return "missing"
    if len(value) > ENV_VALUE_PREVIEW:
        return "%r... (%d chars in total)" % (value[:ENV_VALUE_PREVIEW], len(value))
    return repr(value)


def environment_boundary_reason(label, changed):
    return ("the environment did not go back to what it was before module %s ran: %s. A case that changed the environment must restore it in a finally / with block, "
            "and keys that did not exist before have to be deleted again (otherwise nobody knows what environment the later modules ran in)."
            % (label, "; ".join("%s was %s before, %s after"
                                % (key, environment_value(old), environment_value(new))
                                for key, old, new in changed)))


class ModuleBoundaryCase(unittest.TestCase):
    # 借一条用例的身分承载判决：这样判词才会和真用例一样被点名打印出来。
    def __init__(self, label):
        super().__init__("runTest")
        self.label = label

    def runTest(self):
        pass

    def id(self):
        return "%s.environment_boundary" % self.label

    def __str__(self):
        return "%s (module boundary)" % self.label


class EnvironmentBoundarySuite(unittest.TestSuite):
    def __init__(self, tests, label):
        super().__init__(list(tests))
        self.label = label

    def run(self, result, debug=False):
        before = dict(os.environ)
        super().run(result, debug)
        changed = environment_delta(before, dict(os.environ))
        if changed:
            try:
                raise AssertionError(environment_boundary_reason(self.label, changed))
            except AssertionError:
                result.addFailure(ModuleBoundaryCase(self.label), sys.exc_info())


class TimedTextResult(unittest.TextTestResult):
    """除了 unittest 本来给的东西，再记下**每一条用例的耗时**。

    结果文件今天答不了「这次哪 10 条用例最慢」，因为逐用例耗时哪儿都没有：unittest 的 verbose
    行只有用例名（还重复三遍）与 `... ok`。这里在 `startTest` / `stopTest` 之间掐表，于是
    「一条用例一行 + 稳定前缀 + 带耗时」有了一个真的来源 —— 不是从模块耗时里摊出来的。

    **跳过也要掐**：skip 是一条用例，它同样花掉的那点时间属于它。
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.case_times = {}
        self.order = []
        self._started = None

    def startTest(self, test):
        self._started = time.time()
        name = case_name(test)
        if name not in self.case_times:
            self.order.append(name)
        super().startTest(test)

    def stopTest(self, test):
        if self._started is not None:
            self.case_times[case_name(test)] = time.time() - self._started
        self._started = None
        super().stopTest(test)

    def elapsed_of(self, name):
        return self.case_times.get(name)


def first_case(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            found = first_case(item)
            if found is not None:
                return found
        else:
            return item
    return None


def module_label(suite):
    case = first_case(suite)
    if case is None:
        return str(suite)
    return getattr(type(case), "__module__", None) or str(case)


def guarded_suite(suite):
    guarded = []
    for group in suite:
        if isinstance(group, unittest.TestSuite):
            guarded.append(EnvironmentBoundarySuite(group, module_label(group)))
        else:
            guarded.append(EnvironmentBoundarySuite([group], module_label([group])))
    return unittest.TestSuite(guarded)


# ==================================== 档：快档默认，全量档显式声明 ====================================

#: 快档**不收集**的模块：模块名 -> 为什么它不能进快档。默认一切在快档，重的被点名移出；
#: 理由非空 + 模块真实存在由 registry_problems() 钉住。
FULL_TIER_ONLY = {
    "test_63_export_baked_vmd": "per-frame export of the baked motion: GUI cold starts x frame count, this one module puts the critical path of the whole run into the minutes",
    "test_68_export_progress": "export progress and responsiveness: it needs one long export really finished, with progress sampled point by point",
    "test_70_atomic_bake_products": "atomic write of bake products: it needs one real bake (including the mid-way failure path) before it can judge anything",
    "test_86_deterministic_relink": "really link the same target twice: a cold build of the probe + a relink after deleting only the exe (each one contains a full"
        " link.exe, minutes each); the cheap half of the shape is in test_85_link_determinism_flag.py",
    # ---- 便携包（发布时才有意义）----------------------------------------------------------
    "test_03_qt_whitelist": "reconciles the Qt files in the package against the windeployqt candidates: the evidence is the packaged artifact, which only matters at release time",
    "test_04_crt_app_local": "the package may hold exactly one vcruntime: the evidence is the packaged artifact, same family as the one above",
    "test_06_portable_package": "whole-package acceptance: unpack, manifest, run the exe inside the package -- this one is part of the release action",
    "test_69_strings_point_at_real_things": "the things the box names really are in the package: the evidence is the packaged artifact",
    "test_84b_packaged_api_doc": "the Python API document in the package and the whitelist of the text shipped with it: the evidence is the packaged artifact (and the exe inside it has to be run once)",
    # ---- 真窗口里跑长脚本的那几个（窗口路径里最贵的一档）----------------------------------
    "test_60_file_actions": "file actions in a real window: import/export/save-load project, each one cold starts a window and then drives a string of ops",
    "test_61_outliner_and_properties": "the window path of the outliner and the properties panel: same, one window cold start per case",
    "test_62_viewport_timeline_binding": "the window path of the viewport/timeline binding: same, one window cold start per case",
    "test_65_physics_in_the_window": "physics in a real window: one case has to drive a string of ops before it can judge anything, one of the most expensive window paths",
    "test_66_viewport_navigation": "the window path of viewport navigation: same, one window cold start per case",
    # ---- 需要打包产物的那几条（它要读包里的东西，所以它一在快档，整跑就得先打一次包）--------
    "test_93_control_port_notices_in_the_package": "the control-port section of the README inside the package against that binary's own"
        " --help: the evidence is the **packaged artifact**; in the fast tier it would make the whole run package first and build the portable binary first, every single time, "
        "while this one judges the release artifact, so it goes into the full tier together with the other packaging criteria",
    "test_15_packaged_acceptance_extended": "the three new faces of package acceptance: the window path of the new entry name, the document inside the package and that exe's exit codes, "
        "reconciled both ways, and a control port that really connects in a sanitized environment (each one starts the exe inside the package, the most expensive tier); "
        "the evidence is the **packaged artifact**, so it goes into the full tier together with the other packaging criteria",
}

#: 自检档**只收集**的模块：模块名 -> 它判什么 + 为什么贵。被测对象是测试/构建入口机器本身
#: （runner、mise 入口点），不是产品；它们**既不进快档也不进全量档**（三档集合并集恰好覆盖
#: tests/test_*.py，双向判）。每条的模块真实存在、理由非空由 registry_problems() 钉住
#: （它跟着 TIER_SCOPE 走，本表进了 TIER_SCOPE 就自动被覆盖）；「哪些模块算自检」另由模块
#: 源码里那句 SELF-TEST-MODULE: 标记自报，与本表**双向**判（漏登记 / 多登记 / 被测入口为空
#: 都红并点名，见 self_test_registry_problems()）。
SELF_TEST_ONLY = {
    "test_run_all_blocks": "tests/run_all.py's own block mechanism: the adversarial half of ADR-0027 -- 31 criteria that each really run the"
        " whole runner on a fake repo (bad declarations, drift, crash / timeout inside one block, cross-block budget); measured at -j 8 on"
        " 2026-10-05 it held the critical path (188.2 s / 189.6 s with it in the fast tier vs 152.2 s / 150.9 s without). The happy path"
        " stays judged in the fast tier by the modules that really declare blocks",
    "test_run_all_cold_start_budget": "tests/run_all.py's window cold-start budget: the count is really counted in the worker (on the"
        " subprocess.Popen seam) and compared against the table, so judging it needs real window processes (mmdm_gui.exe) launched and"
        " counted -- and the budget table itself is two-way judged",
    "test_run_all_foreign_binary": "tests/run_all.py's foreign-binary watch: a module that executes a binary which is not a target of this"
        " configuration has its verdict voided, so judging it needs a leftover exe from another configuration and real runs that execute it",
    "test_run_all_lock": "tests/run_all.py's whole-run lock: two whole runs in one checkout share build/test-tmp/<module>/, so judging the"
        " lock needs a second whole run started (and not finished) in the same checkout",
    "test_run_all_parallel": "tests/run_all.py's parallelism: the same batch of cases has to really run twice (j=1 and j=N) and be compared"
        " case by case before anything can be compared",
    "test_run_all_perf": "tests/run_all.py's PERF channel: blocks over the target duration are only recorded when they really exceed it, so"
        " judging the channel needs blocks that really run long (the target is overridable by an env knob so the criterion does not have to"
        " sleep for real)",
    "test_run_all_prestage": "tests/run_all.py's shared packaging prestage: the package is built exactly once and the consumers only read it,"
        " so judging it needs a real pack (mise run pack, minutes)",
    "test_run_all_result_file": "tests/run_all.py's result file shape: one line per case with a stable prefix and a really measured elapsed,"
        " plus a machine-readable twin from the same recorder -- each criterion really runs the whole runner on a fake repo and reads the"
        " file it wrote",
    "test_run_all_skip_path": "tests/run_all.py's skip contract: a missing thing has to skip loudly with every path it searched and the"
        " fetch-back command, so judging it needs a real checkout with a missing portable build (and a nested runner in the same checkout"
        " for the skip-path family)",
    "test_run_all_stale_guard": "tests/run_all.py's stale-binary guard: it has to walk the build graph (ninja -t inputs + -t deps, thousands"
        " of nodes) before it can judge anything",
    "test_run_all_tiers": "tests/run_all.py's own tier registry and the scope it reports: same family as the stale guard -- it really runs"
        " the whole runner on fake repos and on the real one (--list), and the registry is two-way judged against the markers in the module"
        " sources",
    "test_tools_mise_build": "mise run build's own contract: really run that entry point on a fake repo (one configure failure path and one"
        " build failure path); build-system changes are deliberate and low frequency, so they do not belong in the default pre-commit action",
    "test_tools_mise_test": "mise run test's own contract and its tier orchestration: really run the whole run on a fake repo, judging the"
        " runner's orchestration and its self-reported scope",
    "test_71_environment_boundary": "tests/run_all.py's worker environment boundary: a case that changes the environment must restore it, so"
        " judging it needs real runs that change the environment inside a worker and the boundary check that catches it",
}

#: 需要打包产物的模块：整跑开始时打一次包，之后这些模块只读它（名单与 tests/ 下的调用点要对得上）。
PACKAGE_STAGE_CONSUMERS = {
    "test_03_qt_whitelist": "it reconciles the Qt files in the package against the windeployqt candidates",
    "test_93_control_port_notices_in_the_package": "it judges the control-port section of the README inside the package: the evidence is the "
        "**packaged artifact** (that section is rendered by the packaged binary's own --help)",
    "test_04_crt_app_local": "it judges that the package may hold exactly one vcruntime; the evidence is the packaged artifact",
    "test_06_portable_package": "it accepts the whole package: unpack, manifest, run the exe inside the package",
    "test_69_strings_point_at_real_things": "it judges that the things the box names really are in the package",
    "test_84b_packaged_api_doc": "the Python API document inside the package: it judges \"document == that binary's --api-json\""
        "plus the two-way whitelist of the text shipped with it; the evidence is the packaged artifact (and the packaged exe has to run once)",
    "test_15_packaged_acceptance_extended": "the three new faces of package acceptance: the window path of the new entry name, the rendering in a sanitized environment using the packaged "
        "UI catalog, and a control port that really connects in a sanitized environment -- all three have to **start the packaged exe** (the evidence is the packaged artifact)",
}

TIER_FAST = "fast"
TIER_FULL = "full"
TIER_SELF = "self-test"

#: 「怎么跑到它」那一句里的命令（**唯一一份**；文档与判据引用的就是这几条）。
FAST_TIER_HINT = "mise run test"
FULL_TIER_HINT = "mise run test --tier full"
SELF_TIER_HINT = "mise run test --tier self-test"

#: 档的**声明**（唯一一份）。顺序 = 射程自报的顺序（fast → full → self-test）。
#: 每一项 = (档名, 这一档收集的**组**（组是表对象本身，不是表名字符串；REST_GROUP 是那个例外）, 跑到它的命令)。
#: REST_GROUP = 「不属于**任何**一张具名表里的那些模块」——只有写在某一档的组表里，那一档才收它们。
#: 三档因此是：快档 = rest、全量档 = rest + 重的、自检档 = 自检那一张表（**不收 rest**）。
#: 每一项写成**一行完整字面量**：假仓库夹具往这张表里插一个假档就靠替换这一整行（见判据）。
REST_GROUP = "rest"
TIER_SCOPE = (
    (TIER_FAST, (REST_GROUP,), FAST_TIER_HINT),
    (TIER_FULL, (REST_GROUP, FULL_TIER_ONLY), FULL_TIER_HINT),
    (TIER_SELF, (SELF_TEST_ONLY,), SELF_TIER_HINT),
)
TIERS = tuple(name for name, _tables, _hint in TIER_SCOPE)

#: 默认 pattern：用户没给 --pattern 时收集集由档位决定；显式写出这个串会被拒（见 whole_run
#: 开头那句判词，与入口点 mise-tasks/test.py 的 DEFAULT_PATTERN 两边不漂由判据钉住）。
DEFAULT_PATTERN = "test_*.py"

DEFAULT_JOBS_CAP = 8
WORKER_TIMEOUT_ENV = "MMDM_TEST_WORKER_TIMEOUT"
WORKER_TIMEOUT_SECONDS = 1800

#: 块的**目标时长**（秒，票 06）与它的**环境覆盖口子**（与 WORKER_TIMEOUT_ENV 同类：判据要把它
#: 调小才测得了 PERF，**不许**为了测它真睡 30 秒）。生效值回显在结果文件头（perf-target 键）。
#:
#: 超目标的块在结果文件里出一行 [PERF]（**提示**：不改退出码、不改判决、不改冷启预算，也不给
#: 任何模块开口子）；stdout 只在既有的 [INFO] 行报数量 —— 明细不能上 stdout（有一条判据钉着
#: 「除汇总行外只允许 [FAIL] / [ERROR] / [UNKNOWN] 行」），而计数也进不了 [RESULT]：那一行必须
#: 与并行度逐字相同，而 PERF 的条数随负载浮动。
#:
#: 这个数只是**提示门槛**：选它的实测分布写在票 06 票面（快档 125 块里 4 块 ≥ 30s），docs 里
#: 不写秒数。
PERF_TARGET_ENV = "MMDM_TEST_PERF_TARGET"
PERF_TARGET_SECONDS = 30.0

LOAD_ENV = "MMDM_TEST_LOAD"
FOREIGN_ENV = "MMDM_TEST_FOREIGN_BINARIES"
PACK_COMMAND_ENV = "MMDM_TEST_PACK"
PACKAGE_ZIP_ENV = "MMDM_TEST_PACKAGE_ZIP"
PACKAGE_STAGE_ENV = "MMDM_TEST_PACKAGE_STAGE"

#: 整跑锁（票 05）：同一 checkout 里两份整跑共用 `build/test-tmp/<module>/`，实测第二份会把第一份
#: 的产物删掉（一条判据假红 + 冷启计数少一次）。锁住在临时目录里，所以**每个 checkout 一把**：
#: 跨 worktree 各自的 build 目录互不影响（那不是这把锁要管的事）。
RUN_LOCK_PATH = os.path.join(ROOT, "build", "test-tmp", "run-all.lock")
#: 持锁者把自己那把锁的 token 写进**自己的 os.environ**，子进程按例继承 —— 于是「我是持锁者的
#: 后代」这件事有了一个不依赖进程拓扑、也不依赖 pid 的判法（见 RunLock 的注释）。
RUN_LOCK_ENV = "MMDM_TEST_RUN_LOCK"

RESULTS_DIRNAME = os.path.join("build", "test-results")
STAGE_MARK = "[STAGE]"
COMPARE_NOTE = ("apart from the [HEADER] section, the elapsed fields on the [RUN] / [BLOCK] / [CASE] lines, each module's [BLOCK] / "
                "[SKIP-CENSUS] lines, and the \"Ran N tests in ...s\" lines inside the module transcripts, the two result files are"
                "line-for-line equivalent once sorted by module name")

#: 窗口冷启**预算**：模块名 -> (这个模块允许起几次窗口进程, 为什么是这个数)。
#:
#: 一次「窗口调用」= 一次窗口二进制（mmdm_gui.exe）的进程启动。它不是按耗时估的：worker 进程
#: 里数的是**真的** launch 次数（数 launch 的那个钩子就在窗口二进制被 spawn 的那条缝上），
#: 父进程拿这个数与这里的预算比。超过 ⇒ **这个模块的结论作废**（记未判定，点名模块与两个数）。
#: 名单的完整性由 registry_problems() 钉住（模块真实存在 + 预算与理由都非空）。
#:
#: 为什么要有预算：争用来自反复起**短命窗口进程**（进程创建 + 映像加载），不是 CPU 核数。
#: 「一次窗口调用跑一串 op，断言读那一串的逐 op 读数」是省掉它的办法，而判据就是这张表 ——
#: 把某个模块改回「每条断言起一次窗口」，它自己的那笔账立刻超过预算 ⇒ 整跑红并点名它。
WINDOW_COLD_START_BUDGETS = {
    "test_13_gui_shell": (7, "smoke plus five entry points, one each: version / smoke / screenshot / python script; byte-identical command lines share one launch"),
    "test_14_viewport": (32, "the readings of the viewport family (geometry / vertices / matrix fingerprints) reconciled bit for bit: one window per family reads a string of ops"),
    "test_15_timeline": (71, "the dumps and probes of the timeline family: byte-identical commands share one window; **the dumps that write products** get one each per frame / per configuration"),
    "test_16_selection": (79, "the selection / gizmo family: one window per family runs that family's whole string of ops, read back op by op; the gizmo export does not share"),
    "test_17_undo": (28, "undo / redo: byte-identical commands share one window"),
    "test_18_keyframing_loop": (26, "the keyframing loop: the same op string shares one window"),
    "test_19_ik_grab_key_space": (3, "gizmo key space: one each for the three entry points"),
    "test_20_project_file": (62, "project save/load: one window per family reads a string of ops; the runs that write a new project file each do not share"),
    "test_28_gui_screenshot": (26, "the screenshot family: one window each for size / font catalogue / written product (each run needs a **new** image)"),
    "test_29_silent_flags": (6, "silent flags: one per flag"),
    "test_33_write_back": (22, "the write-back family: the same command shares one window"),
    "test_34_session_camera": (17, "session camera: one window reads a string of ops"),
    "test_36_session_honesty": (11, "session self-report: byte-identical commands share one window; the probes with real fixtures get one each"),
    "test_38_append_translation_key_space": (4, "only one entry point: one per each of the four commands"),
    "test_40_ik_grab_gui": (23, "IK gizmo grabbing: one window per family runs that family's whole string of ops; the gizmo export does not share"),
    "test_59_window_wiring": (25, "the window-wiring family: one window per family drives a string of ops and reads them op by op (the runs with real fixtures do not share)"),
    "test_64_window_input_parity": (19, "input parity: one window per family drives a string of ops"),
    "test_67_help_is_visible": (15, "help visibility: byte-identical commands share one window"),
    "test_77_physics_invariants": (7, "physics invariants: byte-identical commands share one window; timeline dumps get one per variant"),
    "test_82_i18n_catalog": (19, "the text catalog: one window per language reads a string of ops"),
    "test_87_gui_entries": (524, "the entry list / the parameter table / the refusals, three families: 18 entries x one run per parameter, and every single one is an **independent** reading. 524 = 508 (what this module really starts as one process, after 02 merged the one duplicated verdict) + 16, and the 16 is one thing only: 'byte-identical command lines share one launch' is a **per-process** ledger (test_13_gui_shell.SAME_COMMAND), and the four declared blocks are four processes -- 17 command lines are launched by two blocks each, of which 16 used to start once (the 17th carries --op, so it never entered the memo anyway). Measured per block: refusals 425 + declared-runs 13 + real-window-no-products 2 + everything-else 84"),
    "test_88_viewport_entries": (28, "the entry points of the viewport family: one window per family reads a string of ops"),
    "test_89_session_source_group": (52, "the session source parameter group: byte-identical commands share one window; the probes with real fixtures get one each"),
    "test_90_help_matches_the_binary": (187, "every long name that starts a line in the help has to **really run the binary once**; per-name verdicts cannot be shared (that per-name-ness is exactly what is being judged)"),
    "test_91_console_and_executor": (29, "the console and the executor: one window per family reads a string of ops; the console output is fed one line at a time"),
    "test_60_file_actions": (31, "the file-action family: import / export / save-load project; byte-identical commands share one window"),
    "test_61_outliner_and_properties": (22, "outliner and properties: one window per family drives a string of ops and reads them op by op"),
    "test_62_viewport_timeline_binding": (27, "the viewport/timeline binding: one window per family drives a string of ops"),
    "test_63_export_baked_vmd": (22, "per-frame export of the bake: one window per frame (that is precisely what this family judges), the rest share"),
    "test_65_physics_in_the_window": (35, "physics in a real window: one window per family drives a string of ops and reads them op by op"),
    "test_66_viewport_navigation": (26, "viewport navigation: one window per family drives a string of ops"),
    "test_68_export_progress": (7, "export progress: one window per family drives a string of ops; the point-by-point progress sampling shares that one launch"),
    "test_69_strings_point_at_real_things": (7, "the things the box names: one window per family drives a string of ops"),
    "test_70_atomic_bake_products": (4, "atomic write of bake products: one window per family drives a string of ops"),
    "test_92_control_port": (17, "the control port: one window per family reads a string of ops; every single port run really has to bind a port"),
}#: 「窗口冷启」= 一次窗口二进制的进程启动。数它的钩子按**可执行文件名**认（不依赖 PATH /
#: 环境变量），所以这条判据在任何机器上数的是同一件事。
WINDOW_BINARY_NAME = "mmdm_gui.exe"

#: 报告里最多带多少条窗口命令行样本（超预算时点名用；再多只是噪声，命令本身可以重跑复现）。
COLD_START_COMMAND_SAMPLE = 12

#: 模块源码里那一句「本模块起窗口」的声明（注释形式）。它让「哪些模块该在预算表里」这件事
#: 由**模块自己**写出来，而不是由 runner 猜 —— 猜的那一版会把「import 了 launcher」与「真的起窗口」
#: 混为一谈，而预算要管的是后者。
WINDOW_MODULE_MARK = "WINDOW-MODULE:"

#: 模块源码里那一句「本模块把自己的用例划成块」的标记（注释形式，与 WINDOW-MODULE: 同族）。
#:
#: marker **只**用来知道「该问谁」，所以 runner 不带任何名单表：缺这一句 = 不并行 = 永远安全的
#: 方向（执行行为与今天逐字一样）；有一句却没有那个函数、或者有那个函数却没有这一句，
#: 两半都能被判（见 declaration_scan 与 partition_problems）。
BLOCK_MODULE_MARK = "BLOCK-MODULE:"

#: 模块源码里那一句「本模块判的是测试/构建入口机器本身」的标记（注释形式，与上面两句同族）。
#: 形状：`# SELF-TEST-MODULE: <被测入口> -- <它判哪一面>`，被测入口是 tests/run_all.py /
#: mise run test / mise run build 三者之一。它与 SELF_TEST_ONLY 那张表**双向**判
#: （漏登记 / 多登记 / 被测入口为空都红并点名，见 self_test_registry_problems()）。
SELF_TEST_MODULE_MARK = "SELF-TEST-MODULE:"

#: 声明函数的约定名字（marker 指向它）。约定名是「有函数没 marker」那一半能被判的前提。
BLOCK_PLAN_FUNCTION = "block_partition"

#: 规划子进程的超时。声明函数跑在规划阶段：它崩了 / 挂住 / 不纯都必须被点名，
#: **不许把整跑的父进程带崩** —— 所以规划发生在一个子进程里，父进程只读它交回的东西。
PLAN_TIMEOUT_ENV = "MMDM_TEST_PLAN_TIMEOUT"
PLAN_TIMEOUT_SECONDS = 300


def cpu_count():
    return os.cpu_count() or 1


def default_jobs():
    return max(1, min(cpu_count(), DEFAULT_JOBS_CAP))


def registry_problems(table):
    """名单里每条都要真的对得上一个模块，且理由非空。"""
    problems = []
    for name in sorted(table):
        if not os.path.isfile(os.path.join(HERE, name + ".py")):
            problems.append("%s: tests/%s.py does not exist (every module in the registry has to really exist)" % (name, name))
        if not str(table[name] or "").strip():
            problems.append("%s: the reason is empty (every exclusion has to say why it is excluded)" % name)
    return problems


def cold_start_budget_problems():
    """窗口冷启预算表：模块真实存在、预算是非负整数、理由非空。

    「没人维护的清单」是这张表唯一的失败模式，所以形状与那两张名单一样由这里钉住；
    它判的是表（形状），模块自己的冷启次数由 worker 数出来、这里在 summarise 里比。
    """
    problems = []
    for name in sorted(WINDOW_COLD_START_BUDGETS):
        if not os.path.isfile(os.path.join(HERE, name + ".py")):
            problems.append("%s: tests/%s.py does not exist (every module in the budget table has to really exist)" % (name, name))
        budget, why = WINDOW_COLD_START_BUDGETS[name]
        if not isinstance(budget, int) or isinstance(budget, bool) or budget < 0:
            problems.append("%s: the budget must be a non-negative integer (got %r)" % (name, budget))
        if not str(why or "").strip():
            problems.append("%s: the reason is empty (every number has to say why it is that number)" % name)
    #   **反向那一半**：某个模块源码里声明了「本模块起窗口」，却没登记预算 ⇒ 它不受任何约束 ⇒
    #   「冷启次数是被判出来的」这句话对它是假的。这是这张表唯一会静默腐烂的方向，所以它要被判。
    for name in declared_window_modules():
        if name not in WINDOW_COLD_START_BUDGETS:
            problems.append("%s: its source declares %s but it registers no window cold-start budget (however many windows it starts now, it will not go red)"
                            % (name, WINDOW_MODULE_MARK))
    return problems


def declared_window_modules():
    """哪些模块声明自己起窗口 —— 读的是各模块源码里那一句**结构化**声明，不猜它 import 了什么。

    这份名单是预算表的**反向那一半**：某个模块开始起窗口却没登记预算 ⇒ 它不受任何约束 ⇒
    「冷启次数是被判出来的」这句话对它是假的。
    """
    found = []
    for name in module_names("test_*.py"):
        try:
            with open(os.path.join(HERE, name + ".py"), "r", encoding="utf-8") as handle:
                text = handle.read()
        except OSError:
            continue
        if WINDOW_MODULE_MARK in text:
            found.append(name)
    return found


def self_test_marker_comment_line(text):
    """那一句 SELF-TEST-MODULE: marker 在不在**注释**里 —— 与 marker_comment_line 同族。

    先按子串预筛再 tokenize：正文里出现 "SELF-TEST-MODULE:" 这个**字符串**（判据自己就有一份，
    夹具与文档里也有）不算 marker。marker 的形状就是一句注释，所以只有 COMMENT token 算数 ——
    用 grep 的话，一份**谈论**这套声明的模块会被当成自检模块，判据把自己判红了。
    """
    import io as _io
    import tokenize
    if SELF_TEST_MODULE_MARK not in text:
        return None
    try:
        tokens = list(tokenize.generate_tokens(_io.StringIO(text).readline))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return None
    for token in tokens:
        if token.type == tokenize.COMMENT and SELF_TEST_MODULE_MARK in token.string:
            return token.string.strip()
    return None


def self_test_marker_entry(text):
    """那一句 marker 里的**被测入口**（`--` 前面那一段）；没有 marker => None。"""
    comment = self_test_marker_comment_line(text)
    if comment is None:
        return None
    body = comment.split(SELF_TEST_MODULE_MARK, 1)[1].strip()
    return body.split("--", 1)[0].strip()


def declared_self_test_modules():
    """哪些模块源码里写了 SELF-TEST-MODULE: 那一句标记（读的是**注释** token，不猜）。

    这份名单是 SELF_TEST_ONLY 那张表的**反向那一半**：某个模块写了标记却没登记 ⇒ 它会静默
    落进快档（判测试机器的那批从此读不出覆盖了什么）。
    """
    found = []
    for name in module_names("test_*.py"):
        try:
            with open(os.path.join(HERE, name + ".py"), "r", encoding="utf-8") as handle:
                text = handle.read()
        except OSError:
            continue
        if self_test_marker_comment_line(text) is not None:
            found.append(name)
    return found


def self_test_marker_entry_of(name):
    """这个模块源码里那句 marker 的被测入口；没有 marker => None。"""
    try:
        with open(os.path.join(HERE, name + ".py"), "r", encoding="utf-8") as handle:
            text = handle.read()
    except OSError:
        return None
    return self_test_marker_entry(text)


def self_test_registry_problems():
    """自检登记表与模块源码里的标记**双向**判：漏登记 / 多登记 / 被测入口为空，三者都红并点名。

    与 registry_problems() 并列（那张判的是「模块真实存在 + 理由非空」），这一张判的是
    「哪些模块算自检」这件事本身：带标记的集合 == SELF_TEST_ONLY 的键集，且每个标记里的
    被测入口非空。它进 whole_run() 开头（任何模块跑之前，rc=2），façade 也能直接调。
    """
    problems = []
    for name in sorted(SELF_TEST_ONLY):
        if not os.path.isfile(os.path.join(HERE, name + ".py")):
            problems.append("%s: tests/%s.py does not exist (every module in the registry has to really exist)"
                            % (name, name))
        if not str(SELF_TEST_ONLY[name] or "").strip():
            problems.append("%s: the reason is empty (every self-test module has to say what it judges and why it is expensive)"
                            % name)
    entries = dict((name, self_test_marker_entry_of(name)) for name in declared_self_test_modules())
    for name in sorted(entries):
        if name not in SELF_TEST_ONLY:
            problems.append("%s: its source carries the %s marker but the registry does not name it (a self-test"
                            " module that is not registered would silently land in the fast tier)"
                            % (name, SELF_TEST_MODULE_MARK))
    for name in sorted(SELF_TEST_ONLY):
        if name not in entries:
            problems.append("%s: the registry names it but its source carries no %s marker (the marker is what"
                            " makes it self-declare; without it the registry entry rots silently)"
                            % (name, SELF_TEST_MODULE_MARK))
        elif not str(entries[name] or "").strip():
            problems.append("%s: its %s marker names no entry under test (it has to say tests/run_all.py /"
                            " mise run test / mise run build)" % (name, SELF_TEST_MODULE_MARK))
    return problems


def module_names(pattern):
    names = []
    for path in glob.glob(os.path.join(HERE, pattern)):
        if not os.path.isfile(path) or not path.lower().endswith(".py"):
            continue
        name = os.path.splitext(os.path.basename(path))[0]
        if name.startswith("_"):
            continue
        names.append(name)
    return sorted(names)


def tier_modules(pattern, tier):
    """这一档收集哪些模块：档声明里那几张组表的并集。

    REST_GROUP 是其中一个**组**（不是表）：它 = 「不属于 TIER_SCOPE 里出现过的任何一张具名表
    里的那些模块」——只有把 REST_GROUP 写进某一档的组表里，那一档才收它们。于是三档是：
    快档 = rest、全量档 = rest + 重的、自检档 = 自检那一张表（**不收 rest**，它不是「另外几档的
    补集」，而是自己那一小撮）；往表里加东西时那些模块自动从 rest 里移出去。
    """
    names = module_names(pattern)
    named = set()
    for _name, groups, _hint in TIER_SCOPE:
        for group in groups:
            if group != REST_GROUP:
                named.update(group)
    wanted = ()
    for name, groups, _hint in TIER_SCOPE:
        if name == tier:
            wanted = groups
            break
    picked = set()
    for group in wanted:
        if group == REST_GROUP:
            picked.update(name for name in names if name not in named)
        else:
            picked.update(name for name in names if name in group)
    return [name for name in names if name in picked]


def uncollected_buckets(pattern, tier):
    """-> [(档名, [模块名...], 命令)]：排在 tier 之后的档里、本次没收集到的那些模块。

    桶 = 那个档收集的（按 pattern 过滤）减去本次收集的（按 pattern 过滤）；空桶不进结果
    （它不是一句空话）。顺序 = TIER_SCOPE 的顺序，也就是射程自报的顺序。

    自检档**不报射程**（显式窄跑）：它没有「没收集的声明过的档」可报，返回空表。
    """
    if tier == TIER_SELF:
        return []
    collected = set(tier_modules(pattern, tier))
    buckets = []
    seen = False
    for name, _tables, hint in TIER_SCOPE:
        if name == tier:
            seen = True
            continue
        if not seen:
            continue
        bucket = [module for module in tier_modules(pattern, name) if module not in collected]
        if bucket:
            buckets.append((name, bucket, hint))
    return buckets


def buckets_text(pattern, tier, counts, with_modules=False):
    """桶句的拼字符串**只有一处**（三个使用点都读它，不再各自硬编码档名）。

    用例数由调用点用 count_worker() 数好交进来（今天的 hidden_cases 就是这么来的）——
    三个使用点各数一遍就一定会漂。
    """
    parts = []
    for name, modules, hint in uncollected_buckets(pattern, tier):
        where = " (modules: %s)" % ", ".join(modules) if with_modules and modules else ""
        cases = sum(counts.get(module) or 0 for module in modules)
        parts.append("%s tier %s%s (run them with: %s)" % (name, case_count(cases), where, hint))
    return "; ".join(parts)


def run_label(args):
    """跑标签：pattern 覆盖时是 "pattern"，否则是档名。

    同一个标签用在结果文件名、[RUN] tier=、[INFO] tier=、record_run(tier=) 与短路路径
    的同名键 —— 读结果文件与 stdout 的人要看得出这次收集集是档跑还是 pattern 跑。
    """
    return "pattern" if args.pattern is not None else args.tier


def reports_scope(args):
    """射程自报按模式分：档跑（fast / full）报未跑句；自检档与 pattern 覆盖是显式窄跑，不报。

    理由（ADR-0028）：全量档的绿会被读成「产品验过了」，所以它必须报射程；自检档与
    pattern 的绿只被读成「这一小撮过了」，报射程是噪声。
    """
    return args.pattern is None and args.tier != TIER_SELF


def module_suite(name):
    return unittest.defaultTestLoader.discover(HERE, pattern=name + ".py", top_level_dir=HERE)


def iter_cases(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            for case in iter_cases(item):
                yield case
        else:
            yield item


def case_name(case):
    ident = getattr(case, "id", None)
    if callable(ident):
        try:
            return ident()
        except Exception:      # noqa: BLE001 —— 判据自己的 id() 不该把整跑带崩
            pass
    return str(case)


# ==================================== 块：模块声明自己的划分，runner 只调度它 ================


class BlockDeclarationError(Exception):
    """声明本身不成立（引用解析不到 / 形状不对 / 崩了 / 不纯）。

    它跑在规划阶段，所以它出的每一样东西都必须**被点名**，不许把整跑的父进程带崩。
    """


class DeclaredMember(object):
    """块成员：模块源码里写的**方法对象**引用（例如 ATests.test_x），不是手打的用例名。

    为什么是方法对象而不是字符串名册：改名 / 删用例会立刻在这里炸（取不到属性），
    而手打的字符串名册只会静默腐烂 —— 腐烂之后「并集 = 全部用例」那条校验才会迟到地红，
    而那时已经没人知道是哪里写错了。
    """

    __slots__ = ("reference", "error", "_case_name")

    def __init__(self, reference):
        self.reference = reference
        self.error = None
        self._case_name = None
        try:
            qualname = getattr(reference, "__qualname__", "")
            owner_name, _, method_name = qualname.rpartition(".")
            owner = method_owner(reference, owner_name)
            if owner is None or not method_name:
                raise AttributeError("a block member has to be a method object of a test class, got %r"
                                     % (reference,))
            getattr(owner, method_name)
            self._case_name = "%s.%s" % (getattr(reference, "__module__", ""), qualname)
        except Exception as exc:      # noqa: BLE001 —— 解析不到也是一条结论（点名它，不崩掉）
            self.error = "%s: %s" % (type(exc).__name__, exc)

    def case_name(self):
        """方法对象 -> 用例 id。

        这一份 id 与 unittest 自己给一条用例的 id 是**同一件事的同一处拼法**：
        strclass(cls) + "." + 方法名 == 模块名 + "." + 方法对象的 qualname（qualname 本身就
        是「类名.方法名」）。所以两条路必然落在同一个字符串上，这里不另立一套拼法 ——
        而「并集 = 全部用例」那条校验正是靠这个等式成立，它把两边当不同的字符串时立刻红。
        """
        return self._case_name

    def __str__(self):
        return getattr(self.reference, "__qualname__", None) or repr(self.reference)


def method_owner(reference, owner_name):
    """方法对象的主人（那个 TestCase 类）：按方法所在模块去找，不引入任何猜测。"""
    module_name = getattr(reference, "__module__", None)
    module = sys.modules.get(module_name) if module_name else None
    return getattr(module, owner_name, None) if module is not None else None


def block(name, why, *members):
    """模块源码里的一块：短名 + 非空理由 + 成员（**方法对象**引用）。

    这是模块作者唯一要写的东西。runner 不带名单表：缺了 marker 就照旧整块跑，永远安全。

    这里**原样**收下引用、不做翻译：模块是另一个模块对象（测试模块 import 的是 run_all，
    而 runner 自己跑在 __main__ 下），所以「这个成员是不是 DeclaredMember」不能靠 isinstance
    判 —— 翻译一律由 normalise_block 在规划进程里做，那里的形状是数据而不是对象身份。
    """
    return {"name": name, "why": why, "members": list(members)}


def marker_comment_line(text):
    """那一句 marker 在不在**注释**里 —— 「有 marker 没函数」那一半靠它被看见。

    这里扫的是 token 而不是 grep：正文里出现 "BLOCK-MODULE:" 这个**字符串**（判据自己就有一份，
    夹具与文档里也有）不算 marker。marker 的形状就是一句注释（`# BLOCK-MODULE: block_partition`），
    所以只有 COMMENT token 算数 —— 用 grep 的话，一份**谈论**这套声明的模块会被当成声明了块
    却没有函数，判据把自己判红了。
    """
    import io as _io
    import tokenize
    try:
        tokens = list(tokenize.generate_tokens(_io.StringIO(text).readline))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return None
    for token in tokens:
        if token.type == tokenize.COMMENT and BLOCK_MODULE_MARK in token.string:
            return token.string.strip()
    return None

def declaration_scan(name):
    """模块声明的**两半**从这里读（读源码文本，不 import 任何测试模块）。

    * BLOCK-MODULE: 这句 marker 说「该问谁」；
    * 约定的函数名 block_partition() 是那份声明。

    返回两半各自在不在：两半都能被判，才谈得上「有 marker 没函数」与「有函数没 marker」。
    """
    try:
        with open(os.path.join(HERE, name + ".py"), "r", encoding="utf-8") as handle:
            text = handle.read()
    except OSError:
        return {"marker": False, "function": False, "where": None}
    marker = marker_comment_line(text)
    function = declared_function_line(text)
    return {"marker": marker is not None, "function": function is not None,
            "where": marker or function}


def declared_function_line(text):
    """模块**真的**在模块层定义了那个声明函数 —— 「有函数没 marker」那一半靠它被看见。

    这里**解析**而不是 grep：正文里出现 "def block_partition(" 这个**字符串**（夹具、文档、注释
    里都会出现）不算数，只有模块层真的有一个同名函数才算。用 grep 的话，判据自己那份写着坏样子
    的模块就会被误判成「声明了块却没写 marker」—— 判据把自己判红了。
    """
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return None
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == BLOCK_PLAN_FUNCTION:
            return "def %s(...)" % BLOCK_PLAN_FUNCTION
    return None


def collected_case_names(name):
    """这个模块**真的**有哪些用例（收集到的那一份，不是谁写下来的）。"""
    suite = module_suite(name)
    return [case_name(case) for case in iter_cases(suite)]


def declaration_of(name):
    """在这个进程里读一个模块的块声明，并把形状与引用翻好。

    这个函数只在**子进程**里被调用（规划子进程 / 每条块的 worker）：父进程因此仍然
    「不 import 任何测试模块」，而声明崩了 / 挂住 / 不纯也只毁掉那一个子进程。
    """
    outcome = {"module": name, "problems": [], "blocks": [], "cases": []}
    scan = declaration_scan(name)
    if not scan["marker"] and not scan["function"]:
        return outcome
    if scan["marker"] and not scan["function"]:
        outcome["problems"].append(
            "%s: its source carries the %s marker but there is no %s() to ask (the marker names a"
            " declaration function that is not there)" % (name, BLOCK_MODULE_MARK, BLOCK_PLAN_FUNCTION))
        return outcome
    if scan["function"] and not scan["marker"]:
        outcome["problems"].append(
            "%s: its source defines %s() but it carries no %s marker, so nothing would ever ask it"
            " (the marker is what tells the runner to look)"
            % (name, BLOCK_PLAN_FUNCTION, BLOCK_MODULE_MARK))
        return outcome
    try:
        outcome["cases"] = collected_case_names(name)
    except Exception as exc:      # noqa: BLE001 —— 收集不到也是结论（点名它）
        outcome["problems"].append("%s: cannot collect its cases (%s: %s)"
                                   % (name, type(exc).__name__, exc))
        return outcome
    try:
        module = importlib.import_module(name)
    except Exception as exc:      # noqa: BLE001 —— import 不到也是结论（点名它）
        outcome["problems"].append("%s: cannot import it (%s: %s)" % (name, type(exc).__name__, exc))
        return outcome
    declared = getattr(module, BLOCK_PLAN_FUNCTION, None)
    if not callable(declared):
        outcome["problems"].append("%s: it declares a block partition but %s is not a callable there"
                                   % (name, BLOCK_PLAN_FUNCTION))
        return outcome
    watch = DeclarationWatch()
    watch.install()
    try:
        raw = declared()
    except Exception as exc:      # noqa: BLE001 —— 声明崩了也是结论（点名它，不带崩父进程）
        outcome["problems"].append("%s: its %s() raised %s: %s (a declaration has to be pure and cheap)"
                                   % (name, BLOCK_PLAN_FUNCTION, type(exc).__name__, exc))
        raw = None
    finally:
        watch.uninstall()
    outcome["problems"].extend("%s: its %s() %s" % (name, BLOCK_PLAN_FUNCTION, note)
                               for note in watch.notes())
    if raw is None:
        return outcome
    blocks = []
    for index, item in enumerate(raw):
        try:
            blocks.append(normalise_block(item, index, name))
        except BlockDeclarationError as exc:
            outcome["blocks"] = []
            outcome["problems"].append(str(exc))
            return outcome
    outcome["blocks"] = blocks
    return outcome


def normalise_block(item, index, module_name):
    """把声明函数返回的一块翻成 {name, why, cases}：短名 + 理由 + 用例 id 列表。

    引用解析不到、形状不对、理由不是字符串 —— 都是这一层的结论，逐条点名，不抛给上层。
    """
    if not isinstance(item, dict):
        raise BlockDeclarationError(
            "%s: block %d is a %s, not a block() value (a short name + a reason + method references)"
            % (module_name, index + 1, type(item).__name__))
    name, why, members = item.get("name"), item.get("why"), item.get("members")
    if not isinstance(name, str):
        raise BlockDeclarationError("%s: block %d has a %s as its name, not a short string"
                                    % (module_name, index + 1, type(name).__name__))
    label = "%s: block %r" % (module_name, name)
    if not isinstance(why, str):
        raise BlockDeclarationError("%s: its reason is a %s, not a sentence"
                                    % (label, type(why).__name__))
    if not isinstance(members, (list, tuple)):
        raise BlockDeclarationError("%s: its members are a %s, not a list of method references"
                                    % (label, type(members).__name__))
    cases = []
    for member in members:
        declared = as_declared_member(member)
        if declared is None:
            raise BlockDeclarationError(
                "%s: %r is not a method object reference (write ATests.test_x, not the string \"test_x\":"
                " a hand-written roster rots silently)" % (label, member))
        if declared.error is not None:
            raise BlockDeclarationError("%s: its member %s does not resolve (%s)"
                                        % (label, declared, declared.error))
        cases.append(declared.case_name())
    return {"name": name, "why": why, "cases": cases}


def as_declared_member(reference):
    """把一个块成员引用认成 DeclaredMember —— **按形状**，不按对象身份。

    模块源码 import 的是 run_all 这个模块，而 runner 自己跑在 __main__ 下：同一个文件的两份
    副本，类对象不相同。所以 isinstance 会永远说「不是」，这里只问「它有没有 qualname /
    __module__」这个真正要紧的形状。
    """
    if isinstance(reference, DeclaredMember):
        return reference
    if hasattr(reference, "__qualname__") and hasattr(reference, "__module__"):
        return DeclaredMember(reference)
    return None


def partition_problems(module_name, blocks, cases):
    """**父进程**校验并点名：这份划分成立吗？

    逐条：每个引用都解析得到（normalise_block 已经把不解析的点名了）/ 并集 = 该模块的全部用例 /
    两两不相交 / 每块理由非空 / 块名非空且唯一。任何一条不满足 ⇒ 这个模块记未判定，
    并点名**是哪一条**。
    """
    problems = []
    if not blocks:
        return ["%s: its %s() returned no block at all (a declaration is the **complete** partition, so at"
                " least one block has to come back)" % (module_name, BLOCK_PLAN_FUNCTION)]
    for item in blocks:
        label = "%s: block %r" % (module_name, item["name"])
        if not item["name"].strip():
            problems.append("%s: its name is empty (a block name is the public subject of the result file,"
                            " of the reason line and of \"who is the new tail\")" % label)
        if not item["why"].strip():
            problems.append("%s: its reason is empty (every block has to say why its cases may overlap:"
                            " their product paths do not intersect and they share no mutable state)" % label)
    seen_names = {}
    for item in blocks:
        if not item["name"].strip():
            continue
        if item["name"] in seen_names:
            problems.append("%s: that block name is used twice: %r (block names have to be unique:"
                            " they are the public subject of the result file)"
                            % (module_name, item["name"]))
        seen_names[item["name"]] = True
    holder = {}
    for item in blocks:
        for case in item["cases"]:
            if case in holder:
                problems.append("%s: %s is in block %r and in block %r (blocks have to be pairwise disjoint)"
                                % (module_name, case, holder[case], item["name"]))
            holder[case] = item["name"]
    for case in cases:
        if case not in holder:
            problems.append("%s: no block holds %s (the declared partition is not the complete one:"
                            " every case has to be in exactly one block)" % (module_name, case))
    for case, name in sorted(holder.items()):
        if case not in cases:
            problems.append("%s: block %r holds %s, which is not a case of this module"
                            % (module_name, name, case))
    return problems


def partition_fingerprint(module_name, blocks):
    """一份划分的指纹：块序、块名、理由、**块内用例的集合**。

    父进程调一次、每条块的 worker 各调一次，三处必须给出同一个指纹 —— 漂移就是指纹不同。

    块内用例**排序后**进去：契约是成员集合而不是成员顺序，所以一份「同一批用例、顺序写得
    不同」的声明不算漂移。它若不排序，一个只是每次返回顺序不同的声明（迭代一个 set 就会这样）
    会被误判成漂移 —— 而那份顺序对「这一块跑哪些用例」没有任何影响。
    """
    shape = [[item["name"], item["why"], sorted(item["cases"])] for item in blocks]
    return hashlib.sha256(json.dumps([module_name, shape], ensure_ascii=False).encode("utf-8")).hexdigest()


class DeclarationWatch(object):
    """「声明函数必须纯且廉价」是**数**出来的，不是被相信的。

    两条缝：起进程（subprocess.Popen）与写文件（open 的写模式 / os.remove / os.rename /
    os.mkdir / Path.write_text）。它跑在规划阶段 —— 它一不纯，规划阶段就污染现场。
    """

    def __init__(self):
        self._notes = []
        self._saved = {}

    def install(self):
        import builtins
        import pathlib
        watch = self
        self._saved = {"popen": subprocess.Popen, "open": builtins.open, "remove": os.remove,
                       "rename": os.rename, "mkdir": os.mkdir, "write_text": pathlib.Path.write_text}
        real = self._saved

        def watched_popen(*args, **kwargs):
            argv = args[0] if args else kwargs.get("args")
            shown = " ".join(str(a) for a in argv) if isinstance(argv, (list, tuple)) else str(argv)
            watch._notes.append("started a process (%s); a declaration has to be pure: it runs in the"
                                " planning phase, before anything is measured" % shown)
            return real["popen"](*args, **kwargs)

        def watched_open(file, mode="r", *args, **kwargs):
            if any(flag in str(mode) for flag in "wxa+"):
                watch._notes.append("opened %r for writing; a declaration has to be pure: it runs in the"
                                    " planning phase, before anything is measured" % (file,))
            return real["open"](file, mode, *args, **kwargs)

        def watched_remove(path, *args, **kwargs):
            watch._notes.append("removed %r; a declaration has to be pure: it runs in the planning phase"
                                % (path,))
            return real["remove"](path, *args, **kwargs)

        def watched_rename(src, dst, *args, **kwargs):
            watch._notes.append("renamed %r -> %r; a declaration has to be pure: it runs in the planning"
                                " phase" % (src, dst))
            return real["rename"](src, dst, *args, **kwargs)

        def watched_mkdir(path, *args, **kwargs):
            watch._notes.append("created the directory %r; a declaration has to be pure: it runs in the"
                                " planning phase" % (path,))
            return real["mkdir"](path, *args, **kwargs)

        def watched_write_text(self, *args, **kwargs):
            watch._notes.append("wrote %r; a declaration has to be pure: it runs in the planning phase"
                                % (self,))
            return real["write_text"](self, *args, **kwargs)

        subprocess.Popen = watched_popen
        builtins.open = watched_open
        os.remove, os.rename, os.mkdir = watched_remove, watched_rename, watched_mkdir
        pathlib.Path.write_text = watched_write_text

    def uninstall(self):
        import builtins
        import pathlib
        if not self._saved:
            return
        real = self._saved
        subprocess.Popen = real["popen"]
        builtins.open = real["open"]
        os.remove, os.rename, os.mkdir = real["remove"], real["rename"], real["mkdir"]
        pathlib.Path.write_text = real["write_text"]
        self._saved = {}

    def notes(self):
        return list(self._notes)


def plan_main(names):
    """规划子进程：把这些模块的块声明算出来，逐字交给父进程。

    父进程**不 import 任何测试模块**（与 --_count 同一条纪律）：它只读这里交回的 [PLAN] 行。
    """
    payload = []
    for name in names:
        outcome = declaration_of(name)
        outcome["fingerprint"] = partition_fingerprint(name, outcome["blocks"])
        payload.append(outcome)
    print("[PLAN] " + json.dumps(payload, ensure_ascii=False))
    return 0


def plan_worker(names):
    """在**子进程**里问声明：崩了 / 挂住 / 不纯都只毁掉那一个子进程，父进程点名它。"""
    argv = [sys.executable, os.path.join(HERE, "run_all.py"), "--_plan"] + list(names)
    timeout = int(os.environ.get(PLAN_TIMEOUT_ENV, PLAN_TIMEOUT_SECONDS))
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", cwd=ROOT, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {}, ("the block declaration of %s did not come back within %d seconds (it hangs: a"
                    " declaration has to be pure and cheap)" % (", ".join(names), timeout))
    except (OSError, subprocess.SubprocessError) as exc:
        return {}, "the block declaration of %s cannot be asked (%s)" % (", ".join(names), exc)
    for line in (proc.stdout or "").splitlines():
        if line.startswith("[PLAN] "):
            try:
                payload = json.loads(line[len("[PLAN] "):])
            except ValueError as exc:
                return {}, "the planning child did not hand back a readable plan (%s)" % exc
            return {item["module"]: item for item in payload}, None
    return {}, ("the planning child said nothing useful (rc=%s, last line: %s)"
                % (proc.returncode, _tail_line(proc.stderr)))


def declared_block_modules(names):
    """哪些模块**说了**要划块（marker 与约定函数任一半在源码里）。

    读的是源码文本 —— 不 import 任何测试模块，所以这一步永远便宜。
    """
    asked = []
    for name in names:
        scan = declaration_scan(name)
        if scan["marker"] or scan["function"]:
            asked.append(name)
    return asked


def plan_blocks(names):
    """**父进程**这一步：算出每个模块的块计划。声明坏了 = 整模块一块 = 今天的行为。

    返回 {模块: {"items": [...], "problems": [...], "cases": [...], "fingerprint": str,
    "declared": bool}}。任何一条校验不满足 ⇒ problems 非空 ⇒ 这个模块照旧整块跑
    （它的用例一条不少），但它的结论记未判定并点名是哪一条。
    """
    asked = declared_block_modules(names)
    answers, error = ({}, None) if not asked else plan_worker(asked)
    plans = {}
    for name in names:
        outcome = answers.get(name)
        problems = list(outcome.get("problems") or []) if outcome else []
        if outcome is None and name in asked:
            problems = [error] if error else ["%s: the planning child did not answer for it" % name]
        blocks = list(outcome.get("blocks") or []) if outcome else []
        cases = list(outcome.get("cases") or []) if outcome else []
        if outcome is not None and not problems:
            try:
                problems = partition_problems(name, blocks, cases)
            except Exception as exc:      # noqa: BLE001 —— 校验自己崩了也是结论，**不许带崩父进程**
                problems = ["%s: the block partition could not be checked (%s: %s)"
                            % (name, type(exc).__name__, exc)]
        usable = not problems and bool(blocks)
        plans[name] = {"items": blocks if usable else [], "problems": problems, "cases": cases,
                       "fingerprint": (outcome or {}).get("fingerprint") or "",
                       "declared": usable}
    return plans


def reason_first_line(text):
    """一条失败/出错理由的第一行：traceback 里最后一个顶格的“异常头”那一行。"""
    lines = [line for line in (text or "").rstrip().splitlines()]
    for line in reversed(lines):
        if line and not line[0].isspace():
            return line.strip()
    for line in reversed(lines):
        if line.strip():
            return line.strip()
    return "(no reason text)"


def flat_reason(text):
    return " ".join(str(text or "").split())


def utc_stamp():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def result_path(tier, jobs):
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    return os.path.abspath(os.path.join(ROOT, RESULTS_DIRNAME,
                                        "%s-%s-j%d.txt" % (stamp, tier, jobs)))


def jsonl_path(path):
    """机器可读的那一份：与人读的那份**同一个记录器**产出，只是换一种渲染（一条记录一行）。

    文件名只换后缀 ⇒ 两份一定指的是同一次运行（同一个 UTC 戳 / 同一档 / 同一个并发度）。
    """
    return os.path.splitext(path)[0] + ".jsonl"


def load_premise():
    explicit = os.environ.get(LOAD_ENV)
    if explicit:
        return explicit
    return ("not declared (cpu_count=%d; whoever ran this should use $%s to state whether there was other load at the time, "
            "otherwise this number cannot be compared with another machine or another moment)" % (cpu_count(), LOAD_ENV))


# ==================================== 子进程：一个模块一个进程 ====================================


class ForeignBinaryWatch(object):
    """被测物不是本次配置的产物时，跑它的结论不算数 —— 这里只记“谁被执行了”。"""

    def __init__(self, binaries):
        self.binaries = [os.path.normcase(os.path.abspath(path)) for path in binaries]
        self.hits = []

    def note(self, argv):
        if isinstance(argv, (list, tuple)):
            if not argv or not isinstance(argv[0], str):
                return
            squashed = os.path.normcase(os.path.abspath(argv[0]))
        else:
            squashed = os.path.normcase(str(argv).strip().strip('"'))
        for path in self.binaries:
            if path not in self.hits and (squashed == path or path in squashed):
                self.hits.append(path)

    def install(self):
        # 换上的必须还是个**类**：标准库里有人 subclass subprocess.Popen（例如 asyncio 那条链），
        # 换成函数会让那些 import 直接 TypeError。只在真的有异配置产物时才装。
        real = subprocess.Popen
        watch = self

        class Watched(real):
            def __init__(self, *args, **kwargs):
                watch.note(args[0] if args else kwargs.get("args"))
                super().__init__(*args, **kwargs)

        subprocess.Popen = Watched


class WindowColdStartCounter(object):
    """窗口冷启的账：**真的**数进程启动，不是按耗时估的。

    数的那条缝就是窗口二进制被 spawn 的那一刻（`subprocess.Popen`），所以「一次窗口调用 =
    一次冷启」在结构上成立，而不是靠约定。认的是**可执行文件名**，因此不依赖跑它那台机器的
    PATH / 环境变量 —— 这条判据在任何机器上数的是同一件事。
    """

    def __init__(self):
        self.count = 0
        self.commands = []

    def note(self, argv):
        if not isinstance(argv, (list, tuple)) or not argv or not isinstance(argv[0], str):
            return
        if os.path.basename(argv[0]) != WINDOW_BINARY_NAME:
            return
        self.count += 1
        if len(self.commands) < COLD_START_COMMAND_SAMPLE:
            self.commands.append(" ".join(str(a) for a in argv))

    def install(self):
        real = subprocess.Popen
        watch = self

        class Counted(real):
            def __init__(self, *args, **kwargs):
                watch.note(args[0] if args else kwargs.get("args"))
                super().__init__(*args, **kwargs)

        subprocess.Popen = Counted


def write_report(path, payload):
    if not path:
        return
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, ensure_ascii=False)
    os.replace(tmp, path)


def read_report(path):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return None


def parse_shard(text):
    parts = (text or "").split("/")
    if len(parts) != 2:
        return None, None
    try:
        return int(parts[0]), int(parts[1])
    except ValueError:
        return None, None


WHOLE_MODULE_BLOCK = "whole-module"


def plan_items(base, plans):
    """**计划项 = (模块, 块)**。未声明的模块 = 一块（块名 whole-module），执行行为逐字不变。

    块数由**声明**固定，不跟随 -j：-j 只决定工作池有多大，而块是同一个池子里的任务。
    声明坏了的模块也照旧整块跑（它的用例一条不少），只是它的结论记未判定。
    """
    items = []
    for name in base:
        plan = plans.get(name) or {"items": [], "problems": [], "declared": False}
        if plan["declared"]:
            for entry in plan["items"]:
                items.append({"module": name, "block": entry["name"], "cases": list(entry["cases"]),
                              "declared": True})
        else:
            items.append({"module": name, "block": WHOLE_MODULE_BLOCK, "cases": None,
                          "declared": False})
    return items


def partition_drift(module_name, expected, outcome):
    """worker 自己再算一遍分块，与父进程交给它的那一份逐字核对（指纹不同 = 漂移）。

    漂移要红并点名：一份划分在规划阶段算两次而两次不同，说明它依赖了运行时状态
    （文件、环境变量、时钟……），于是「这一块跑哪些用例」这件事本身是随机的。
    """
    mine = partition_fingerprint(module_name, outcome["blocks"])
    if expected and mine != expected:
        return ["%s: the parent and this worker disagree about the block partition"
                " (parent fingerprint %s, this worker %s): the declaration has to be pure and"
                " independent of run order, otherwise \"which cases this block runs\" is a coin flip"
                % (module_name, expected[:12], mine[:12])]
    problems = partition_problems(module_name, outcome["blocks"], outcome["cases"])
    return ["%s: this worker computed an unusable partition (%s)" % (module_name, problem)
            for problem in problems]


def worker_main(args):
    index, total = parse_shard(args._shard)
    if index is None or total is None or index < 1 or total < 1:
        print("[FAIL] --_shard has the shape i/n (i-th of n): %r" % (args._shard,), file=sys.stderr)
        return 2
    #   pattern 覆盖时父子算的是**同一份**收集集：worker 走 pattern 收集，否则走档位收集。
    #   否则块数会不一致，既有代码会当场报 the plans do not line up。
    pattern = args.pattern or DEFAULT_PATTERN
    base = module_names(pattern) if args._pattern_override else tier_modules(pattern, args.tier)
    #   块数由声明固定：worker 走的是**父进程同一条**规划路径，所以它算出来的项数必须一样。
    plans = plan_blocks(base)
    items = plan_items(base, plans)
    if total != len(items):
        # 父进程与子进程的模块表必须一模一样，否则“第 i 个”会指到别的模块上。
        print("[FAIL] the plans do not line up: the parent says %d block(s) in total, this process"
              " computed %d (did somebody change the modules in tests/ while the run was in progress?)"
              % (total, len(items)), file=sys.stderr)
        return 2
    if index > len(items):
        print("[FAIL] --_shard %d/%d is out of range (computed %d block(s))" % (index, total, len(items)),
              file=sys.stderr)
        return 2
    item = items[index - 1]
    name, block_name = item["module"], item["block"]
    if args._block and args._block != block_name:
        print("[FAIL] --_block %s is not the block this process computed for item %d (%s / %s)"
              % (args._block, index, name, block_name), file=sys.stderr)
        return 2
    drift = []
    if item["declared"]:
        # worker 自己再算一遍分块，与父进程核对：漂移 ⇒ 红并点名，不许静默跑错的那一块。
        drift = partition_drift(name, args._fp, declaration_of(name))
    foreign = [part for part in os.environ.get(FOREIGN_ENV, "").split(os.pathsep) if part]

    suite = module_suite(name)
    # 用例名要在**跑之前**取：unittest 跑完会把 suite 清成 [None, None, ...]，之后再遍历拿不到名字。
    collected = [case_name(case) for case in iter_cases(suite)]
    if item["declared"]:
        wanted = set(item["cases"])
        ran = [case for case in collected if case in wanted]
    else:
        ran = collected
    payload = {"module": name, "block": block_name, "pid": os.getpid(), "status": "running",
               "cases": list(ran), "foreign": foreign}
    if drift:
        payload.update({"status": "drift", "drift": drift})
        write_report(args._report, payload)
        for problem in drift:
            print("[FAIL] %s" % problem, file=sys.stderr)
        return 2
    write_report(args._report, payload)

    watch = ForeignBinaryWatch(foreign)
    if foreign:
        watch.install()
    # 窗口冷启的账：数的是真的进程启动，与 foreign 那个钩子各管一件事，可以叠加。
    cold = WindowColdStartCounter()
    cold.install()
    stream = io.StringIO()
    # 转录要等于“今天那一条 stdout”：用例自己打的东西也算证据，所以连它们一起收进来。
    with contextlib.redirect_stdout(stream), contextlib.redirect_stderr(stream):
        result = unittest.TextTestRunner(verbosity=2, stream=stream,
                                         resultclass=TimedTextResult).run(guarded_suite([suite_of(ran, suite)]))
    payload.update({
        "status": "done",
        "run": result.testsRun,
        "ok": result.wasSuccessful(),
        "failures": [{"case": case_name(case), "reason": reason_first_line(text)}
                     for case, text in result.failures],
        "errors": [{"case": case_name(case), "reason": reason_first_line(text)}
                   for case, text in result.errors],
        "skipped": [{"case": case_name(case), "reason": flat_reason(reason)}
                    for case, reason in result.skipped],
        "case_times": [[case, result.elapsed_of(case)] for case in ran],
        "window_cold_starts": cold.count,
        "window_commands": list(cold.commands),
        "foreign_hits": list(watch.hits),
        "text": stream.getvalue(),
    })
    write_report(args._report, payload)
    return 0


def suite_of(case_names, suite):
    """只留下这些用例，结构（类 -> 方法）保持原样：块的用例不该被摊平成一张列表。"""
    wanted = set(case_names)
    kept = unittest.TestSuite()
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            inner = suite_of(case_names, item)
            if inner.countTestCases():
                kept.addTest(inner)
        elif case_name(item) in wanted:
            kept.addTest(item)
    return kept


def count_main(names):
    counts = {}
    for name in names:
        try:
            counts[name] = len(list(iter_cases(module_suite(name))))
        except Exception as exc:      # noqa: BLE001 —— 收集不到也是结论（按名字报）
            counts[name] = None
            print("[WARN] cannot collect %s: %s" % (name, exc), file=sys.stderr)
    print("[COUNTS] " + json.dumps(counts, ensure_ascii=False))
    return 0


def count_worker(names):
    """在子进程里数“未跑”的模块有多少条用例：这样父进程不用 import 任何测试模块。"""
    argv = [sys.executable, os.path.join(HERE, "run_all.py"), "--_count"] + list(names)
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", cwd=ROOT, timeout=900)
    except (OSError, subprocess.SubprocessError) as exc:
        return {}, "cannot be counted (%s)" % exc
    for line in (proc.stdout or "").splitlines():
        if line.startswith("[COUNTS] "):
            try:
                return json.loads(line[len("[COUNTS] "):]), None
            except ValueError as exc:
                return {}, "cannot be counted (%s)" % exc
    return {}, "cannot be counted (rc=%s)" % proc.returncode


# ==================================== 共享前置阶段：打包只发生一次 ====================================


def pre_stage(modules):
    """返回 {ran, fatal, command, output, why, env}；fatal=True 表示整跑短路。"""
    consumers = [name for name in modules if name in PACKAGE_STAGE_CONSUMERS]
    if not consumers:
        return {"ran": False, "fatal": False, "command": None, "rc": None, "output": "",
                "why": "this run has no module that needs packaged artifacts", "env": {}}
    override = os.environ.get(PACK_COMMAND_ENV)
    if override:
        return _run_stage(shlex.split(override), override, None)
    try:
        sys.path.insert(0, TOOLS)
        sys.path.insert(0, HERE)
        import portable_support as support      # noqa: E402
        ok, why = support.package_prerequisites()
        if not ok:
            return {"ran": False, "fatal": False, "command": None, "rc": None, "output": "",
                    "why": why, "env": {}}
        argv = support.pack_argv()
    except Exception as exc:      # noqa: BLE001 —— 拿不到打包实现也是结论（按名报）
        return {"ran": False, "fatal": False, "command": None, "rc": None, "output": "",
                "why": "cannot reach the packaging implementation (%s)" % exc, "env": {}}
    return _run_stage(argv, " ".join(argv), support.package_paths)


def _run_stage(argv, command, paths_call):
    started = time.time()
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", cwd=ROOT, timeout=WORKER_TIMEOUT_SECONDS)
    except (OSError, subprocess.SubprocessError) as exc:
        return {"ran": True, "fatal": True, "command": command, "rc": None,
                "output": "cannot run it: %s" % exc, "elapsed": time.time() - started, "env": {}}
    outcome = {"ran": True, "fatal": proc.returncode != 0, "command": command,
               "rc": proc.returncode, "output": (proc.stdout or "") + (proc.stderr or ""),
               "elapsed": time.time() - started, "env": {}}
    if proc.returncode == 0 and paths_call is not None:
        zip_path, stage = paths_call()
        outcome["env"] = {PACKAGE_ZIP_ENV: zip_path, PACKAGE_STAGE_ENV: stage}
        outcome["products"] = [zip_path, stage]
    return outcome


# ==================================== 父进程：领取、点名、汇总、落盘 ====================================


def run_one_block(slot, item, index, total, plans, args, mmdm, report_path, foreign, handoff):
    """派发**一个块**：一个块 = 一个进程（未声明的模块 = 一块，所以执行行为逐字不变）。"""
    name = item["module"]
    #   --pattern 传**解析后的**那个（用户没给就是默认串），pattern 覆盖时多传一个隐藏参数：
    #   父子算出来的块数必须一致，否则既有代码会当场报 the plans do not line up。
    argv = [sys.executable, os.path.join(HERE, "run_all.py"),
            "--mmdm", mmdm, "--pattern", args.pattern or DEFAULT_PATTERN, "--tier", args.tier,
            "--_shard", "%d/%d" % (index, total),
            "--_block", item["block"],
            "--_fp", (plans.get(name) or {}).get("fingerprint") or "",
            "--_report", report_path]
    if args.pattern is not None:
        argv.append("--_pattern-override")
    env = dict(os.environ)
    env["MMDM_EXE"] = mmdm
    # 前置阶段打好的包就这样交给子进程：子进程只读它，不再各打一份。
    env.update(handoff or {})
    if foreign:
        env[FOREIGN_ENV] = os.pathsep.join(foreign)
    timeout = int(os.environ.get(WORKER_TIMEOUT_ENV, WORKER_TIMEOUT_SECONDS))
    started = time.time()
    timed_out = False
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", cwd=ROOT, env=env, timeout=timeout)
        rc, tail = proc.returncode, _tail_line(proc.stderr)
    except subprocess.TimeoutExpired:
        timed_out, rc, tail = True, None, "timed out (limit %s seconds)" % timeout
    except (OSError, subprocess.SubprocessError) as exc:
        rc, tail = None, "cannot run it: %s" % exc
    report = read_report(report_path) or {}
    return {"module": name, "block": item["block"], "slot": slot, "rc": rc, "timed_out": timed_out,
            "tail": tail, "report": report, "elapsed": time.time() - started, "pid": report.get("pid"),
            "planned_cases": list(item["cases"]) if item["cases"] is not None else None}


def _tail_line(text):
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    return lines[-1] if lines else ""


def schedule(items, plans, args, mmdm, tmp_dir, foreign, jobs, handoff):
    """块是同一个工作池里的任务：峰值并发仍然 <= -j，而块数由**声明**固定、不跟随 -j。

    动态领取（谁空谁领下一个）：提交次序 = 模块名 + 块序，结果按提交次序收，
    所以「完成次序」不会漏进任何产物。
    """
    if not items:
        return []
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        futures = []
        for index, item in enumerate(items, start=1):
            report_path = os.path.join(tmp_dir, "%03d.json" % index)
            futures.append((pool.submit(run_one_block, index, item, index, len(items), plans, args,
                                        mmdm, report_path, foreign, handoff), item))
        return [future.result() for future, _item in futures]


def block_membership_diff(ran, planned):
    """这一块**实际跑过**的用例与**父进程计划给它**的那些，差在哪（只看集合，不看顺序）。

    一个块的契约是它的**成员集合**，不是成员的书写顺序：worker 跑的是 unittest 的收集顺序，
    而声明里写的顺序只是作者读起来顺不顺。于是

      * 完全一致（顺序可能不同）⇒ 不是问题，不记 diff；
      * 多出来的那几条 = 它跑了**别人块**的用例；
      * 少掉的那几条 = 它**漏跑**了自己块的用例。

    两种都记进 entry["wrong_cases"]，由 wrong_cases_note() 逐条点名。
    """
    planned_set = set(planned)
    ran_set = set(ran)
    extra = [case for case in ran if case not in planned_set]
    missing = [case for case in planned if case not in ran_set]
    return extra, missing


def classify(results, plans):
    """每个**块**的结论，再聚成每个模块的结论（一个模块 = 它声明的块）。

    ran / foreign（执行了异配置产物）/ unknown（worker 崩、超时、跑错模块、划分漂移）。
    """
    blocks = {}
    for result in results:
        report = result["report"] or {}
        entry = {"module": result["module"], "block": result["block"], "slot": result["slot"],
                 "rc": result["rc"], "timed_out": result["timed_out"], "tail": result["tail"],
                 "elapsed": result["elapsed"], "pid": result["pid"],
                 # 崩在收集之前的 worker 交不回用例名，这时用**父进程计划里**那一块的名单点名。
                 "cases": list(report.get("cases") or result["planned_cases"] or []),
                 "text": report.get("text") or "",
                 "skipped": list(report.get("skipped") or []),
                 "failures": list(report.get("failures") or []),
                 "errors": list(report.get("errors") or []),
                 "run": report.get("run") or 0,
                 "given": report.get("module"),
                 "given_block": report.get("block"),
                 "drift": list(report.get("drift") or []),
                 "cold_starts": report.get("window_cold_starts") or 0,
                 "cold_commands": list(report.get("window_commands") or []),
                 "case_times": {name: seconds for name, seconds
                                in (report.get("case_times") or []) if seconds is not None},
                 "hits": list(report.get("foreign_hits") or [])}
        #   这一块**实际跑过**的用例与父进程计划给它的那些差在哪：只看集合，不看顺序
        #   （未声明的模块 = 一块，没有「计划给它的那一份」，那就不比）。
        extra, missing = (((), ()) if result["planned_cases"] is None
                          else block_membership_diff(entry["cases"], result["planned_cases"]))
        if entry["drift"]:
            entry["status"] = "drift"
        elif (entry["given"] not in (None, result["module"])
              or (entry["given_block"] or result["block"]) != result["block"]):
            #   worker 交回的**块**名不是父进程点的那一块 ⇒ 这一块的名字就不能当它跑过的那些
            #   用例的名字用：mismatch。
            entry["status"] = "mismatch"
        elif extra or missing:
            #   一块只跑**自己**那一块的用例：不一致的是**成员集合**，不是成员的**书写顺序**。
            #   worker 跑的是 unittest 的收集顺序，而顺序不归声明管 —— 所以这里比集合，
            #   并且只在真的多了一条（跑了别人块的用例）/ 少了一条（漏跑）时才判 mismatch。
            #   两条都逐条点名：否则「跑错了块」这件事在文件里读不出来。
            entry["wrong_cases"] = (list(extra), list(missing))
            entry["status"] = "mismatch"
        elif report.get("status") != "done" or result["rc"] != 0:
            entry["status"] = "unknown"
        elif entry["hits"]:
            entry["status"] = "foreign"
        else:
            entry["status"] = "ran"
        blocks.setdefault(result["module"], []).append(entry)

    modules = {}
    for name, entries in blocks.items():
        problems = list((plans.get(name) or {}).get("problems") or [])
        first = entries[0]
        merged = {"module": name, "slot": first["slot"], "blocks": entries,
                  "pid": first["pid"], "rc": first["rc"], "timed_out": first["timed_out"],
                  "tail": first["tail"], "given": first["given"], "drift": first["drift"],
                  "status": first["status"],
                  "cases": [], "text": "", "skipped": [], "failures": [], "errors": [],
                  "run": 0, "case_times": {}, "hits": [],
                  "cold_starts": 0, "cold_commands": [],
                  # 冷启预算按**模块跨块求和**：块数不影响预算的语义，模块才是被预算管的那一层。
                  "elapsed": max(entry["elapsed"] for entry in entries)}
        for entry in entries:
            merged["cases"].extend(entry["cases"])
            merged["text"] += entry["text"]
            merged["skipped"].extend(entry["skipped"])
            merged["failures"].extend(entry["failures"])
            merged["errors"].extend(entry["errors"])
            merged["run"] += entry["run"]
            merged["case_times"].update(entry["case_times"])
            merged["hits"].extend(entry["hits"])
            merged["cold_starts"] += entry["cold_starts"]
            merged["cold_commands"].extend(entry["cold_commands"])
            if entry["status"] == "ran":
                merged["status"] = "ran"
            elif entry["status"] == "foreign":
                merged["status"] = "foreign"
        #   声明坏了 ⇒ 整个模块记未判定：它的用例一条不少地跑了，但结论不作废**不行**，作废。
        if problems:
            merged["status"] = "undeclared"
            merged["declaration_problems"] = problems
        else:
            merged["declaration_problems"] = []
        modules[name] = merged
    return modules


def worker_death_line(entry):
    if entry["timed_out"]:
        how = "timed out (limit %s seconds)" % os.environ.get(WORKER_TIMEOUT_ENV, WORKER_TIMEOUT_SECONDS)
    elif entry["rc"] is None:
        how = "would not start"
    else:
        how = "died with rc=%s" % entry["rc"]
    if entry["tail"]:
        how += " (last line: %s)" % entry["tail"]
    return how


def skip_census(skipped):
    lines = ["[SKIP-CENSUS] skipped %d (a skip is not a failure; rc is decided only by failures / errors / unknowns)" % len(skipped)]
    if not skipped:
        lines.append("[SKIP-CENSUS]   0: every case in this module really ran")
    for item in skipped:
        lines.append("[SKIP-CENSUS]   %s :: %s" % (item["case"], item["reason"]))
    return lines


class ResultRecorder(object):
    """一次运行的一份记录器。

    **两份产物由同一个记录器产出**：给人看的那份文本与机器可读的那份 JSONL，都是这里同一批
    `record()` 调用的两种渲染。不许两处各拼一份字符串 —— 两处一定会漂，而「最慢的若干条用例」
    「失败/跳过在哪一行」这两个问题正是靠两份一致才答得出来。

    形状（这是**用户看得见的契约**，钉在 tests/test_run_all_result_file.py 里）：

        [RUN]    … 整跑自己的耗时、用例总数、五个计数
        [STAGE]  … 前置阶段：**不管它跑没跑**都有一行（ran=0 时耗时记 0.0s，理由写清为什么没跑）
        [MODULE] … 逐模块：条数、耗时、窗口冷启次数与预算
        [BLOCK]  … **逐块一行**：模块 / 块名 / pid / rc / 耗时 / 用例数
        [PERF]   … **超目标时长的块一行**（提示，不是判据：它不参与任何判决，JSONL 走 kind:"perf"）
        [CASE]   … **一条用例一行**：稳定前缀 + 模块 + 用例名 + 判决 + 耗时

    一条用例为什么值得独占一行：今天那一行是 unittest 的 verbose 行（用例名重复三遍、没有耗时，
    而且与用例自己打印的东西混在一起），所以「这次哪 10 条最慢」只能靠写正则啃散文。
    """

    def __init__(self, header):
        self.header = list(header)
        self.run_row = None
        self.stages = []
        self.modules = []
        self.blocks = []
        self.perfs = []
        self.cases = []
        self.transcripts = []

    def attach_transcripts(self, prologue, blocks):
        """逐模块的转录块（traceback、skip 逐条理由、用例自己的 stdout）挂在**人读**那份后面。

        它们只在文本那份里：JSONL 那份是「一条记录一行」，转录是自由文本，混进去就既不好读
        也不好 grep。要取证走 `--verbose`（stdout）或人读那份。
        """
        self.transcripts = [list(prologue), list(blocks)]

    # ---- 记录：只有这一个入口，两份产物都从它长出来 ----

    def record_run(self, **fields):
        self.run_row = fields

    def record_stage(self, **fields):
        self.stages.append(fields)

    def record_module(self, **fields):
        self.modules.append(fields)

    def record_block(self, **fields):
        self.blocks.append(fields)

    def record_perf(self, **fields):
        self.perfs.append(fields)

    def record_case(self, **fields):
        self.cases.append(fields)

    # ---- 渲染 ----

    def text_lines(self):
        lines = ["[HEADER]"]
        lines += ["%s = %s" % (key, value) for key, value in self.header]
        lines.append("[RESULT-BEGIN]")
        if self.run_row is not None:
            lines.append(format_run_row(self.run_row))
        lines += [format_stage_row(item) for item in self.stages]
        by_module = {}
        for row in self.cases:
            by_module.setdefault(row["module"], []).append(row)
        blocks_by_module = {}
        for row in self.blocks:
            blocks_by_module.setdefault(row["module"], []).append(row)
        perfs_by_module = {}
        for row in self.perfs:
            perfs_by_module.setdefault(row["module"], []).append(row)
        for module in self.modules:
            name = module["module"]
            lines.append(format_module_row(module))
            for row in blocks_by_module.get(name, []):
                lines.append(format_block_row(row))
            #   超目标的那几块紧跟在它们自己的 [BLOCK] 行后面：那一行说「它花了多久」，这一行
            #   说「它超了没有」，两块挨在一起才读得出「超的是哪一块」。
            for row in perfs_by_module.get(name, []):
                lines.append(format_perf_row(row))
            for row in by_module.get(name, []):
                lines.append(format_case_row(row))
        for block in self.transcripts:
            for chunk in block:
                lines.extend(chunk)
        lines.append("[RESULT-END]")
        return lines

    def jsonl_lines(self):
        lines = [json.dumps({"kind": "header",
                             "fields": {key: value for key, value in self.header}},
                            ensure_ascii=False)]
        if self.run_row is not None:
            lines.append(json.dumps({"kind": "run", **self.run_row}, ensure_ascii=False))
        for item in self.stages:
            lines.append(json.dumps({"kind": "stage", **item}, ensure_ascii=False))
        for module in self.modules:
            lines.append(json.dumps({"kind": "module", **module}, ensure_ascii=False))
        for row in self.blocks:
            lines.append(json.dumps({"kind": "block", **row}, ensure_ascii=False))
        for row in self.perfs:
            lines.append(json.dumps({"kind": "perf", **row}, ensure_ascii=False))
        for row in self.cases:
            lines.append(json.dumps({"kind": "case", **row}, ensure_ascii=False))
        return lines


def format_run_row(row):
    return ("[RUN] tier=%s jobs=%s elapsed=%.1fs cases=%d pass=%d fail=%d error=%d skip=%d unknown=%d"
            % (row["tier"], row["jobs"], row["elapsed"], row["cases"], row["passed"],
               row["failed"], row["errored"], row["skipped"], row["unknown"]))


def format_stage_row(item):
    elapsed = "%.1fs" % item["elapsed"] if item["ran"] else "0.0s"
    return ("[STAGE] name=%s ran=%d rc=%s elapsed=%s command=%s why=%s"
            % (item["name"], 1 if item["ran"] else 0, item["rc"], elapsed,
               item["command"] or "(none)", flat_reason(item["why"])))


def format_module_row(module):
    budget = module["cold_start_budget"]
    budget_text = "-" if budget is None else str(budget)
    #   模块行**不带耗时**：块并发之后「模块耗时」不再是一个时长（是 max？是 span？是求和？
    #   都没有意义）。耗时归到每块那一行 —— 那是真正跑过的那一段时间。
    return ("[MODULE] module=%s cases=%d blocks=%d window_cold_starts=%d window_cold_start_budget=%s"
            % (module["module"], module["cases"], module["blocks"],
               module["window_cold_starts"], budget_text))


def format_block_row(row):
    """每块一行：模块 / 块名 / pid / rc / 耗时 / 用例数。**取代**今天的 [WORKER] 行
    （一个进程就是一个块，[WORKER] 的信息是它的子集）。"""
    return ("[BLOCK] module=%s block=%s pid=%s rc=%s elapsed=%.1fs cases=%d"
            % (row["module"], row["block"], row["pid"], row["rc"], row["elapsed"], row["cases"]))


def format_perf_row(row):
    """超目标时长的那一块，一行（[PERF] 通道的第一个生产者）。

    一行就要能定位：**谁**（模块 + 块名）、**多久**（这一块自己的墙钟）、**门槛**（生效目标）、
    以及**它是什么**（不参与任何判决）。rc 与用例数一并带上：超目标的那一块常常正是崩了或者
    超时的那一块，那才是最该被点名的一笔。

    这一行**只在结果文件里**：stdout 除汇总行外只允许 [FAIL] / [ERROR] / [UNKNOWN]（有判据钉着），
    而计数也不能进 [RESULT]（那一行必须与并行度逐字相同）。
    """
    return ("[PERF] module=%s block=%s elapsed=%.1fs target=%.1fs rc=%s cases=%d (a hint, not a verdict)"
            % (row["module"], row["block"], row["elapsed"], row["target"], row["rc"], row["cases"]))


def format_case_row(row):
    # 耗时真的来自 TimedTextResult 掐的表。没掐到（worker 崩了 / 超时）时写 unknown 而不是编一个数。
    elapsed = "unknown" if row["elapsed"] is None else "%.3fs" % row["elapsed"]
    reason = ""
    if row.get("reason"):
        reason = " reason=%s" % flat_reason(row["reason"])
    return ("[CASE] module=%s case=%s status=%s elapsed=%s%s"
            % (row["module"], row["case"], row["status"], elapsed, reason))


def wrong_cases_note(entry):
    """块名对得上但**用例名单**对不上时，把多跑 / 漏跑的那几条点名。

    「一块跑了别人块的用例」这件事在结果文件里必须读得到：只写一句「跑错了块」不够，
    要写清是哪几条。
    """
    pair = entry.get("wrong_cases")
    if not pair:
        return ""
    extra, missing = pair
    parts = []
    if extra:
        parts.append("it also ran %d case(s) that are not this block's: %s" % (len(extra), ", ".join(extra)))
    if missing:
        parts.append("it did not run %d case(s) of this block: %s" % (len(missing), ", ".join(missing)))
    return "; " + "; ".join(parts)


def block_lines(entry):
    lines = ["----- %s / %s -----" % (entry["module"], entry["block"])]
    if entry["status"] == "foreign":
        lines.append("[NOT-RUN] not run: it executed %s, and that is not a target of this configuration => this block's verdict is void"
                     "(rebuild: mise run build, the GUI needs MMDM_QT_ROOT)"
                     % ", ".join(entry["hits"]))
    elif entry["status"] == "drift":
        note = "; ".join(entry["drift"])
        lines.append("[DRIFT] %s: the block partition this process computed is not the one the parent planned"
                     " => %d cases unknown in this block" % (note, max(1, len(entry["cases"]))))
        for case in entry["cases"] or ["%s (the case list was not handed back)" % entry["block"]]:
            lines.append("[DRIFT]   %s: %s" % (case, note))
    elif entry["status"] in ("unknown", "mismatch"):
        note = ("worker %d did not run the block it was supposed to (the parent asked for %s / %s,"
                " the child handed back %s / %s%s)"
                % (entry["slot"], entry["module"], entry["block"], entry["given"], entry["given_block"],
                   wrong_cases_note(entry))
                if entry["status"] == "mismatch"
                else "worker %d %s" % (entry["slot"], worker_death_line(entry)))
        lines.append("[UNKNOWN] %s, %d cases unknown in this block"
                     % (note, max(1, len(entry["cases"]))))
        for case in entry["cases"] or ["%s (the case list was not handed back)" % entry["block"]]:
            lines.append("[UNKNOWN]   %s: %s" % (case, note))
    lines.extend(skip_census(entry["skipped"]))
    for item in entry["failures"]:
        lines.append("[FAIL] %s: %s" % (item["case"], item["reason"]))
    for item in entry["errors"]:
        lines.append("[ERROR] %s: %s" % (item["case"], item["reason"]))
    lines.append(entry["text"].rstrip("\n"))
    return lines


def module_lines(name, entry):
    lines = ["===== %s =====" % name]
    if entry is None:
        lines.append("[BLOCK] module %s has no result (was it never claimed?)" % name)
        return lines
    if entry.get("declaration_problems"):
        note = "; ".join(entry["declaration_problems"])
        lines.append("[UNDECLARED] %d cases unknown in this module: its block declaration is not usable"
                     % max(1, len(entry["cases"])))
        for problem in entry["declaration_problems"]:
            lines.append("[UNDECLARED]   %s" % problem)
        lines.append("[UNDECLARED]   it ran as ONE block, exactly like a module that declares nothing;"
                     " the verdict is void, not the run")
    if entry.get("cold_start_problems"):
        note = "; ".join(entry["cold_start_problems"])
        lines.append("[OVER-BUDGET] %d cases unknown in this slice" % max(1, len(entry["cases"])))
        for problem in entry["cold_start_problems"]:
            lines.append("[OVER-BUDGET]   %s" % problem)
        if entry["cold_commands"]:
            lines.append("[OVER-BUDGET]   window command samples (first %d): %s"
                         % (len(entry["cold_commands"]), " | ".join(entry["cold_commands"])))
        for case in entry["cases"]:
            lines.append("[OVER-BUDGET]   %s: %s" % (case, note))
    for block in entry["blocks"]:
        lines.extend(block_lines(block))
    return lines


def stage_lines(prestage, fatal):
    if not prestage.get("ran"):
        return []
    head = ("%s prestage failed => short-circuiting the whole run: rc=%s command=%s" if fatal
            else "%s packaging happens exactly once: rc=%s command=%s")
    lines = [head % (STAGE_MARK, prestage.get("rc"), prestage.get("command")),
             "%s elapsed=%.1fs" % (STAGE_MARK, prestage.get("elapsed") or 0.0)]
    lines += [STAGE_MARK + " " + line for line in (prestage.get("output") or "").rstrip().splitlines()]
    return lines


def cold_start_budget(module):
    """这个模块允许起几次窗口进程；不在名单里 = 没有预算（不许它偷偷起窗口）。"""
    entry = WINDOW_COLD_START_BUDGETS.get(module)
    return None if entry is None else entry[0]


def cold_start_over_budget(entry):
    """超过窗口冷启预算 ⇒ 这个模块的结论作废（判据：冷启次数是被判出来的，不是被写的）。

    超预算时逐条点名，让「哪个模块比上一轮更贵」在结果文件里直接读得到。
    """
    name = entry["module"]
    budget = cold_start_budget(name)
    if budget is None or entry["cold_starts"] <= budget:
        return []
    why = WINDOW_COLD_START_BUDGETS[name][1]
    return ["%s started %d windows (budget %d) => this module's verdict is void: the window cold-start count grew from writing "
            "one window launch per assertion; write it as one window call driving a string of ops, with the assertions reading that string's per-op readings; the budget's reason: %s"
            % (name, entry["cold_starts"], budget, why)]


def case_rows(name, entry):
    """这个模块**逐条**用例的判决与耗时（一条一行）。判决优先：失败 > 出错 > 跳过 > 通过。"""
    verdict = {}
    for item in entry["failures"]:
        verdict[item["case"]] = ("fail", item["reason"])
    for item in entry["errors"]:
        verdict.setdefault(item["case"], ("error", item["reason"]))
    for item in entry["skipped"]:
        verdict.setdefault(item["case"], ("skip", item["reason"]))
    times = entry["case_times"]
    rows = []
    for case in entry["cases"]:
        status, reason = verdict.get(case, ("pass", ""))
        rows.append({"module": name, "case": case, "status": status,
                     "elapsed": times.get(case), "reason": reason})
    return rows


def perf_rows(entries, order, target):
    """超目标时长的块，一块一行（PERF 通道的第一个生产者，票 06）。

    判据只有一条：**这一块自己掐的墙钟 > 生效目标**。不给任何模块开口子 —— 崩了的、超时的、
    未判定的那几块同样按它们**真的**那笔耗时算，因为它们恰恰是最该被点名的几块；已知例外
    （单次不可再分的固定成本）也照样出这一行，理由写在块的声明里。
    """
    rows = []
    for name in order:
        entry = entries.get(name)
        if entry is None:
            continue
        for block in entry["blocks"]:
            if block["elapsed"] > target:
                rows.append({"module": block["module"], "block": block["block"],
                             "elapsed": block["elapsed"], "target": target,
                             "rc": block["rc"], "cases": len(block["cases"])})
    return rows


def record_into(recorder, entries, order, prestage, args, jobs, counts, elapsed, perf):
    """把一次运行的结论**喂给记录器**（不渲染 —— 渲染是记录器自己的事，两份产物同源）。"""
    recorder.record_run(tier=run_label(args), jobs=jobs, elapsed=float(elapsed), cases=counts["cases"],
                        passed=counts["pass"], failed=counts["fail"], errored=counts["error"],
                        skipped=counts["skip"], unknown=counts["unknown"])
    recorder.record_stage(name="package", ran=bool(prestage.get("ran")),
                          rc=prestage.get("rc"), elapsed=float(prestage.get("elapsed") or 0.0),
                          command=prestage.get("command"),
                          why=None if prestage.get("ran") else prestage.get("why"))
    for row in perf:
        recorder.record_perf(**row)
    for name in order:
        entry = entries.get(name)
        if entry is None:
            continue
        recorder.record_module(module=name, cases=len(entry["cases"]),
                               blocks=len(entry["blocks"]),
                               window_cold_starts=entry["cold_starts"],
                               cold_start_budget=cold_start_budget(name),
                               status=entry["status"])
        for block in entry["blocks"]:
            recorder.record_block(module=name, block=block["block"], pid=block["pid"], rc=block["rc"],
                                  elapsed=block["elapsed"], cases=len(block["cases"]),
                                  status=block["status"])
        for row in case_rows(name, entry):
            recorder.record_case(**row)
    return recorder


def case_count(n):
    """The count word: 1 case is singular, everything else is plural (the report lines are an
    English contract, so the count has to read back correctly)."""
    return "1 case" if n == 1 else "%d cases" % n


def not_run_text(entries, order, pattern, tier, counts, prestage_why, with_modules=False):
    """未跑射程那一句：桶句 + foreign build + prestage 三段，用 "; " 串起来。

    桶句来自 buckets_text()（三个使用点同源）；桶列表为空时**只有桶句消失** ——
    foreign / prestage 两段照旧（那不是射程，是缺件与前置阶段的报告）。
    「怎么跑到它们」给的是**推荐用法**那条命令（文档与判据引用的就是那几条）；
    以前这里打的是裸的 python 绝对路径 + 脚本路径：既长又与文档里的推荐用法不符
    （用户 2026-10-05 指出），但**这一句本身是契约**（快档必须自报射程 + 怎么跑到
    剩下的那部分），所以换命令、不删这一句。
    """
    parts = [buckets_text(pattern, tier, counts, with_modules=with_modules)]
    foreign = {}
    for name in order:
        entry = entries.get(name)
        if entry is None or entry["status"] != "foreign":
            continue
        for hit in entry["hits"]:
            bucket = foreign.setdefault(os.path.basename(hit), {"cases": 0, "modules": []})
            bucket["cases"] += max(1, len(entry["cases"]))
            bucket["modules"].append(name)
    if foreign:
        hits = []
        for binary in sorted(foreign):
            bucket = foreign[binary]
            hits.append("%s is not a target of this configuration => not run %s (%s); rebuild: mise run build"
                        % (binary, case_count(bucket["cases"]), ", ".join(sorted(bucket["modules"]))))
        parts.append("foreign build " + ", ".join(hits))
    else:
        parts.append("foreign build 0 cases")
    if prestage_why:
        parts.append("prestage not run (%s)" % flat_reason(prestage_why))
    return "; ".join(part for part in parts if part)


def build_header(args, mmdm, stale_reason, jobs, actual_jobs, collected, not_run_header, prestage):
    #   跑标签：pattern 覆盖时是 "pattern"，否则是档名（结果文件名 / [RUN] / [INFO] 共用）。
    header = [("tier", run_label(args))]
    #   pattern 覆盖时**紧跟其后**多一行 tier-requested：读头部的人要看得出「收集集是 pattern
    #   决定的，而建什么是按这一档」。不覆盖时那一行不出现。
    if args.pattern is not None:
        header.append(("tier-requested", args.tier))
    header += [
        ("jobs", "%d (planned concurrency %d)" % (jobs, actual_jobs)),
        ("pattern", args.pattern or DEFAULT_PATTERN),
        ("exe", mmdm),
        ("exe-mtime", fmt_time(os.path.getmtime(mmdm))),
        ("stale", stale_reason),
        ("utc", utc_stamp()),
        ("load", load_premise()),
        #   生效值，不是常量：被人用口子改过的那一次也要能看出来（值后面就写着是谁改的）。
        ("perf-target", perf_target_text()),
        ("prestage", "ran once: %s" % prestage.get("command") if prestage.get("ran")
         else "not run (%s)" % flat_reason(prestage.get("why"))),
        ("prestage-command", prestage.get("command") or "(not run)"),
        ("collected", collected),
    ]
    #   射程自报按模式分：自检档与 pattern 覆盖不报 ⇒ 那一行**不出现**（不是空值）。
    if not_run_header:
        header.append(("not-run", not_run_header))
    header.append(("compare", COMPARE_NOTE))
    return header


def stdout_summary(args, jobs, requested, work_items, modules, counts, elapsed, path, not_run,
                   failures, errors, unknowns, perf):
    #   夹子数的是**工作项**（块），判词也必须说工作项：块引入之后 len(items) 是块数，
    #   而这一行原来印的是 "there are only %d modules" —— 计数与判词看的是两份不同的数据。
    #   两个数都印出来（块数 / 模块数），任何一种 pattern 下都不会自相矛盾。
    #   perf=N 是 **PERF 通道的数量**（几条 [PERF] 行），明细只在结果文件里。两个变体都要带
    #   这个后缀：既有判据是子串式的，漏掉一个变体不会被它们抓到 —— 这一行由 tests/test_run_all_perf.py
    #   逐变体钉住。**不进 [RESULT]**：那一行必须与并行度逐字相同，而 PERF 的条数随负载浮动。
    lines = ["[INFO] tier=%s jobs=%d pattern=%s elapsed=%.1fs perf=%d"
             % (run_label(args), jobs, args.pattern or DEFAULT_PATTERN, elapsed, perf) if jobs == requested else
             "[INFO] tier=%s jobs=%d (asked for %d, there are only %d blocks to hand out, in %d modules)"
             " pattern=%s elapsed=%.1fs perf=%d"
             % (run_label(args), jobs, requested, work_items, modules, args.pattern or DEFAULT_PATTERN, elapsed, perf),
             #   射程自报按模式分：不报的模式下**整个从句**不出现（不能留一个悬空的 "; not run "）。
             "[RESULT] passed %d, failed %d, errored %d, skipped %d, unknown %d (per-item reasons are in the result file)%s"
             % (counts["pass"], counts["fail"], counts["error"], counts["skip"], counts["unknown"],
                "; not run " + not_run if not_run else ""),
             "[FILE] %s (full result: one line per case [CASE] (stable prefix + verdict + elapsed), per-module [MODULE], "
             "per-block [BLOCK] (the elapsed of a module is no longer one number: its blocks run in parallel), "
             "whole-run [RUN], prestage [STAGE], and the tracebacks plus the per-item skip reasons (with the paths that were searched and the fetch-back command), "
             "sorted by module name)" % path,
             "[FILE] %s (machine readable: produced by the same recorder as the one above, one record per line; "
             "the three questions -- slowest cases / failures and skips / per-block elapsed -- are answered by reading it directly)" % jsonl_path(path)]
    for case, reason in failures:
        lines.append("[FAIL] %s: %s" % (case, reason))
    for case, reason in errors:
        lines.append("[ERROR] %s: %s" % (case, reason))
    for case, note in unknowns:
        lines.append("[UNKNOWN] %s: %s" % (case, note))
    return lines


def list_main(args):
    #   pattern 覆盖时收集所有匹配的模块（跨三档），否则按档位收集。
    pattern = args.pattern or DEFAULT_PATTERN
    modules = module_names(pattern) if args.pattern is not None else tier_modules(pattern, args.tier)
    names = []
    total = 0
    for name in modules:
        suite = module_suite(name)
        total += suite.countTestCases()
        for case in iter_cases(suite):
            names.append(str(case))
    for name in names:
        print(name)
    print("[INFO] %d cases (tier=%s; %d modules)" % (len(names), run_label(args), len(modules)))
    if len(names) != total:
        print("[FAIL] the --list count and countTestCases() disagree: listed %d lines, countTestCases()=%d"
              % (len(names), total), file=sys.stderr)
        return 2
    #   射程自报按模式分：自检档与 pattern 覆盖不报 ⇒ 一行桶都不打。
    if reports_scope(args):
        for name, bucket, hint in uncollected_buckets(pattern, args.tier):
            print("[INFO] %d more modules belong to the %s tier (not collected this time): %s;"
                  " run them with: %s"
                  % (len(bucket), name, ", ".join(bucket) or "(the registry is empty)", hint))
    return 0


def parse_args(argv):
    ap = argparse.ArgumentParser(description="the entry point that runs tests/test_*.py as a whole: one result, three tiers, parallel")
    ap.add_argument("--mmdm", default=os.path.join(ROOT, "build", "mmdm.exe"),
                    help="the mmdm executable under test (default <repo>/build/mmdm.exe)")
    ap.add_argument("--pattern", default=None,
                    help="which test modules to collect (default: the tier decides; writing out the default"
                         " pattern test_*.py is refused)")
    ap.add_argument("--list", action="store_true", help="only list the collected cases, do not run them")
    ap.add_argument("--allow-stale-binary", action="store_true",
                    help="let a stale binary through explicitly (refused by default; only for the cases where you clearly know what you are doing)")
    ap.add_argument("--tier", choices=TIERS, default=TIER_FAST,
                    help="fast = fast tier (the default); full = full tier (release / wrap-up);"
                         " self-test = the criteria that judge the test/build entry machine itself")
    ap.add_argument("-j", "--jobs", type=int, default=None,
                    help="number of concurrent processes (default min(cpu_count, %d)); -j 1 is the serial escape hatch" % DEFAULT_JOBS_CAP)
    ap.add_argument("--verbose", action="store_true",
                    help="also print each module's verbosity=2 transcript on stdout (the evidence channel)")
    ap.add_argument("--_shard", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--_report", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--_count", nargs="*", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--_plan", nargs="*", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--_block", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--_fp", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--_pattern-override", action="store_true", help=argparse.SUPPRESS)
    return ap.parse_args(argv)


# ==================================== 整跑锁：同一 checkout 只允许一份整跑 ====================================


def process_alive(pid):
    """那个 pid 上**现在**还有没有进程在跑（锁上写的就是别人的 pid，判据里还会手动放几把）。

    Windows 上不能用 os.kill(pid, 0)：那里的 os.kill 是 TerminateProcess，会**把那个进程杀掉**
    —— 而我们正要问的是「它是不是还活着」。所以走 OpenProcess + GetExitCodeProcess：
    一个已经退出的进程（哪怕句柄还被别人攥着）返回的退出码不是 STILL_ACTIVE(259)。

    「查不到」一律当**不在**：宁可接管一把陈旧锁，也不把整个 checkout 永久卡住。
    """
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        process_query_limited_information = 0x1000
        still_active = 259
        kernel32 = ctypes.windll.kernel32
        #   句柄在 64 位上是 64 位宽：ctypes 的默认 restype 是 c_int，不显式说就会把高 32 位截掉。
        kernel32.OpenProcess.restype = ctypes.c_void_p
        kernel32.OpenProcess.argtypes = (ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong)
        kernel32.GetExitCodeProcess.restype = ctypes.c_int
        kernel32.GetExitCodeProcess.argtypes = (ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong))
        kernel32.CloseHandle.restype = ctypes.c_int
        kernel32.CloseHandle.argtypes = (ctypes.c_void_p,)
        handle = kernel32.OpenProcess(process_query_limited_information, False, pid)
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return False
            return code.value == still_active
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True                          # 存在，只是不是我们的人
    except OSError:
        return False
    return True


class RunLock(object):
    """同一 checkout 里一份整跑一把锁：锁文件是 `<checkout>/build/test-tmp/run-all.lock`。

    为什么要有它：两份整跑共用 `build/test-tmp/<module>/`，实测第二份会把第一份的产物删掉
    （一条判据假红 + 那个模块的冷启计数少一次）。跨 worktree 各自的 build 目录互不影响，
    所以这把锁只管「同一个 checkout 里的并发」。

    四种情形，落成三种动作：

    * 锁不存在 ⇒ 放一把进去（整跑正常往下走）。
    * 锁在、持锁 pid **已经不在** ⇒ 接管（陈旧锁不许把 checkout 永久卡住）。
    * 锁在、pid 还活着、而**我是持锁者的后代** ⇒ 放行，且**不拿**这把锁（持锁者自己起的
      嵌套整跑：`tests/test_run_all_skip_path.py` 就是这么在同一个 checkout 里起第二份
      run_all.py 的，它必须绿）。
    * 锁在、pid 还活着、而我不是它的后代 ⇒ 点名拒绝（rc=2，消息里有锁文件路径与那个 pid）。

    「后代」怎么认：持锁者把自己那把锁的 token 写进**自己的 os.environ**，子进程按例继承
    （`run_one_block` 传下去的 env 就是 `dict(os.environ)`），于是它的所有后代都带着同一把
    token，而 token 只对得上**它自己那把**锁的锁文件。这么判的理由有两条：

    1. 不查进程拓扑。Windows 上没有不额外依赖（WMI / psutil）就能一节一节问的 ppid 链，
       `os.getppid()` 只给直接父亲；从「我」往上问到「持锁者」要自己一节节问，而中间那一节
       可能已经退出（那时候这条链就断了，认不出后代）。
    2. pid 不是身份。pid 会被回收复用，判据里那几把**手动放的**锁就是这件事的证据；token
       每次运行都是新的（pid + 毫秒时间戳），复用的 pid 认不出「上次那次整跑」。

    拿不到锁的时候只拒绝、**不动**别人的锁文件（除非要接管）；正常结束（或者任何一条退出的
    路径，包括 Ctrl-C 打断）由 `release()` 删掉自己那把。
    """

    def __init__(self, path=RUN_LOCK_PATH):
        self.path = path
        self.token = None
        self.owned = False

    # ---- 锁文件本身 ----------------------------------------------------------

    def payload(self, token):
        return json.dumps({"pid": os.getpid(), "token": token, "started": utc_stamp(),
                           "argv": list(sys.argv)}, ensure_ascii=False)

    def holder(self):
        """-> 锁里的内容（dict）；没有锁 / 读不出来 / 内容是空的 => None（还不存在或读不了）。"""
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                text = handle.read()
        except (OSError, ValueError):
            return None
        if not text.strip():
            return None
        try:
            payload = json.loads(text)
        except ValueError:
            return {}                      # 内容坏了：陈旧，接管（它不该把 checkout 永久卡住）
        return payload if isinstance(payload, dict) else {}

    def create_exclusive(self, token):
        """抢锁：O_CREAT|O_EXCL 是唯一的原子动作（两个人同时来，只有一个建得出来）。"""
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        try:
            handle = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        except FileExistsError:
            return False
        except OSError:
            return False
        try:
            os.write(handle, self.payload(token).encode("utf-8"))
        finally:
            os.close(handle)
        return True

    def overwrite(self, token):
        """接管一把陈旧锁：先写进旁边的临时文件，再 os.replace 过去（发布是原子的）。"""
        staging = self.path + ".%d.tmp" % os.getpid()
        try:
            with open(staging, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(self.payload(token))
            os.replace(staging, self.path)
        except OSError:
            try:
                os.remove(staging)
            except OSError:
                pass

    # ---- 拿 / 放 ------------------------------------------------------------

    def acquire(self):
        """-> True 继续跑（要么拿到了锁，要么是持锁者的后代）；False 已经点名拒绝了。"""
        mine = "%d-%d" % (os.getpid(), int(time.time() * 1000))
        for _round in range(4):
            if self.create_exclusive(mine):
                self.claim(mine)
                return True
            holder = self.holder()
            if holder is not None:
                if process_alive(holder.get("pid")):
                    if holder.get("token") == os.environ.get(RUN_LOCK_ENV):
                        return True         # 持锁者的后代：放行，且不拿这把锁（结束时不删它）
                    self.refuse(holder)
                    return False
                self.overwrite(mine)         # 陈旧锁（pid 已经不在）：接管
                if self.holder().get("token") == mine:
                    self.claim(mine)
                    return True
                continue                    # 有人跟我同时接管：按现在锁里那一把重新判
            if os.path.exists(self.path):
                time.sleep(0.05)            # 刚被别人建出来、内容还没写进去：等一下再读
            #   锁不在了（被别人释放了）：下一轮再抢一次
        #   四轮都没定下来（一直有人跟我抢）：按现在锁里那一把给一个说法。
        holder = self.holder()
        if holder is not None and process_alive(holder.get("pid")):
            self.refuse(holder)
            return False
        self.overwrite(mine)
        self.claim(mine)
        return True

    def claim(self, token):
        self.token = token
        self.owned = True
        os.environ[RUN_LOCK_ENV] = token   # 后面 fork 出去的进程据此认出「我是后代」

    def refuse(self, holder):
        pid = holder.get("pid")
        print("[FAIL] another whole run already holds this checkout: pid %s holds %s (since %s)."
              % (pid, self.path, holder.get("started") or "an unknown time"), file=sys.stderr)
        print("[FAIL] this run is pid %d and it ran not one module: two whole runs in one checkout"
              " share build/test-tmp/<module>/, so the second one deletes the first one's products"
              % os.getpid(), file=sys.stderr)
        print("[INFO] wait for pid %s to finish. A lock whose pid is not running is taken over"
              " automatically; if that pid was recycled after its run died, delete %s by hand."
              % (pid, self.path), file=sys.stderr)

    def release(self):
        if not self.owned:
            return
        self.owned = False
        #   只删自己那把：中途被人接管了（陈旧锁 + 并发接管）就别把别人的锁删掉。
        if self.holder().get("token") == self.token:
            try:
                os.remove(self.path)
            except OSError:
                pass
        if os.environ.get(RUN_LOCK_ENV) == self.token:
            del os.environ[RUN_LOCK_ENV]


def main(argv=None):
    args = parse_args(argv)
    if args._count is not None:
        return count_main(args._count)
    if args._plan is not None:
        return plan_main(args._plan)
    if args._shard:
        return worker_main(args)
    #   锁在这里放，也就是**任何模块都没跑之前**：第二份整跑要在跑第一个模块之前就被点名拒绝
    #   （跑了一半才停 = 两份已经在踩同一个 build/test-tmp/<module>/ 了）。
    lock = RunLock()
    if not lock.acquire():
        return 2
    try:
        return whole_run(args)
    finally:
        lock.release()


def whole_run(args):
    #   参数问题先判：显式写出默认那个 pattern 串等于一条隐蔽的「跑一切」（收集集由档位决定），
    #   在**任何模块跑之前**就拒掉（连 --list 与名单检查都在它之后）—— 与入口点
    #   mise-tasks/test.py 的 refuse_default_pattern() 同一口气（那边 rc=6，这里 rc=2）。
    if args.pattern is not None and args.pattern == DEFAULT_PATTERN:
        print("[FAIL] --pattern %s is the default pattern: the collected set is decided by the tier"
              " (fast / full / self-test), so writing it out would silently turn this run into"
              " a run-everything" % args.pattern, file=sys.stderr)
        print("[FAIL]   to run a narrow set, write a narrower pattern (e.g. --pattern test_run_all_*.py)",
              file=sys.stderr)
        print("[FAIL]   the pattern is checked here, before any module runs", file=sys.stderr)
        return 2
    #   自检登记表与模块源码里那句 SELF-TEST-MODULE: 标记**双向**判（漏登记 / 多登记 / 被测入口为空
    #   都红并点名）：它管的是「哪些模块算自检」这件事本身，所以也在任何模块跑之前。
    problems = self_test_registry_problems()
    #   名单判据跟着 TIER_SCOPE 走：表里出现过的每一张**不重复**的表都跑一次，
    #   FULL_TIER_ONLY 于是被自动覆盖；票 02 往表里加东西时也自动进判据。
    seen_tables = []
    for _name, groups, _hint in TIER_SCOPE:
        for group in groups:
            if group == REST_GROUP:
                continue          # rest 不是一张表：它是「不在任何具名表里」那些模块的补集
            if all(group is not seen for seen in seen_tables):
                seen_tables.append(group)
                problems.extend(registry_problems(group))
    problems.extend(registry_problems(PACKAGE_STAGE_CONSUMERS))
    problems.extend(cold_start_budget_problems())
    if problems:
        for problem in problems:
            print("[FAIL] the registry is broken: %s" % problem, file=sys.stderr)
        return 2
    if args.jobs is not None and args.jobs < 1:
        print("[FAIL] --jobs has to be at least 1 (-j 1 is the serial escape hatch): %r" % (args.jobs,), file=sys.stderr)
        return 2
    if not os.path.isdir(HERE):
        print("[FAIL] the tests directory does not exist: %s" % HERE, file=sys.stderr)
        return 2
    if args.list:
        return list_main(args)

    mmdm = os.path.abspath(args.mmdm)
    if not os.path.isfile(mmdm):
        print("[FAIL] mmdm not found: %s (run mise run build first)" % mmdm, file=sys.stderr)
        return 2
    stale, stale_reason, detail = check_stale_binary(mmdm, os.path.join(ROOT, "src"),
                                                     os.path.join(ROOT, "build"))
    for warning in detail.get("warnings", []):
        print(warning, file=sys.stderr)
    foreign = [os.path.abspath(check["binary"]) for check in detail.get("foreign", [])]
    if stale:
        if args.allow_stale_binary:
            print("[WARN] stale binary: %s" % stale_reason, file=sys.stderr)
            print("[WARN] --allow-stale-binary was given, so a stale binary was let through; the verdicts below are **not** the verdicts of the current sources.",
                  file=sys.stderr)
        else:
            print("[FAIL] refusing to run the tests on a stale binary: %s" % stale_reason, file=sys.stderr)
            print("[FAIL] run mise run test (it runs mise run build first and then this script; if the build fails you will not get even one "
                  "Ran N tests line at all).", file=sys.stderr)
            print("[INFO] reach for --allow-stale-binary only when you really mean to.", file=sys.stderr)
            return 2

    os.environ["MMDM_EXE"] = mmdm
    #   pattern 覆盖：显式给出 pattern 时档位机制被取消（收集所有匹配的模块，跨三档），档位退化成
    #   「建什么的旋钮」；没给就是默认串，收集集由档位决定。
    pattern = args.pattern or DEFAULT_PATTERN
    explicit = args.pattern is not None
    base = module_names(pattern) if explicit else tier_modules(pattern, args.tier)
    plan = list(base)
    #   规划：问那些**说了**要划块的模块（规划在子进程里做，父进程不 import 任何测试模块）。
    #   块数由声明固定，**不跟随 -j**：-j 只决定工作池有多大。
    plans = plan_blocks(base)
    items = plan_items(base, plans)
    jobs = default_jobs() if args.jobs is None else args.jobs
    actual_jobs = max(1, min(jobs, len(items) or 1))

    #   射程自报按模式分：自检档与 pattern 覆盖是显式窄跑，一个桶都不报（也就不必去数）。
    buckets = uncollected_buckets(pattern, args.tier) if reports_scope(args) else []
    bucket_counts, _bucket_error = ({}, None) if not buckets else count_worker(
        [module for _name, modules, _hint in buckets for module in modules])

    prestage = pre_stage(plan)
    if prestage.get("fatal"):
        return short_circuit(args, mmdm, stale_reason, prestage, plan, jobs, actual_jobs)

    started = time.time()
    tmp_dir = tempfile.mkdtemp(prefix="mmdm-run-all-")
    try:
        results = schedule(items, plans, args, mmdm, tmp_dir, foreign, actual_jobs,
                           prestage.get("env") or {})
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
    elapsed = time.time() - started

    entries = classify(results, plans)
    order = sorted(plan)
    counts = summarise(entries, order)
    collected = sum(len(entries[name]["cases"]) for name in order if name in entries)
    prestage_why = None if prestage.get("ran") else prestage.get("why")
    not_run = (not_run_text(entries, order, pattern, args.tier, bucket_counts, prestage_why)
               if reports_scope(args) else "")
    not_run_header = (not_run_text(entries, order, pattern, args.tier, bucket_counts, prestage_why,
                                   with_modules=True) if reports_scope(args) else "")
    path = result_path(run_label(args), jobs)
    header = build_header(args, mmdm, stale_reason, jobs, actual_jobs,
                          "%d cases (tier=%s; %d modules)" % (collected, run_label(args), len(plan)),
                          not_run_header, prestage)
    #   PERF 只是**记一笔**：这个列表不进 summarise()、不进 counts、不进退出码的任何一个分支。
    perf = perf_rows(entries, order, perf_target())
    recorder = record_into(ResultRecorder(header), entries, order, prestage, args,
                           actual_jobs, dict(counts, cases=collected), elapsed, perf)
    # 给人看的那份与机器可读的那份都出自这一个记录器 —— 两处各拼一份字符串一定会漂。
    # 人读的那份 = 记录器的前几段（[HEADER] / [RUN] / [STAGE] / [MODULE] / [CASE]）+ 逐模块转录块。
    recorder.attach_transcripts([stage_lines(prestage, False)],
                                [module_lines(name, entries.get(name)) for name in order])
    write_result(path, "\n".join(recorder.text_lines()) + "\n")
    write_result(jsonl_path(path), "\n".join(recorder.jsonl_lines()) + "\n")

    failures, errors, unknowns = [], [], []
    for name in order:
        entry = entries.get(name)
        if entry is None:
            unknowns.append(("%s (whole module)" % name, "no block handed back a result"))
            continue
        if entry.get("cold_start_problems"):
            for problem in entry["cold_start_problems"]:
                unknowns.append(("%s (whole module)" % name, problem))
            continue
        if entry["status"] == "undeclared":
            #   声明坏了 => 整个模块记未判定：用例照跑（一条不少），但结论作废并点名是哪一条。
            for problem in entry["declaration_problems"]:
                unknowns.append(("%s (whole module)" % name, problem))
            continue
        for block in entry["blocks"]:
            if block["status"] == "drift":
                for problem in block["drift"]:
                    unknowns.append(("%s (block %s)" % (name, block["block"]), problem))
                continue
            if block["status"] in ("unknown", "mismatch"):
                note = "worker %d %s" % (block["slot"], worker_death_line(block))
                if block["status"] == "mismatch":
                    note = ("worker %d did not run the block it was supposed to"
                            " (the parent asked for %s / %s, the child handed back %s / %s%s)"
                            % (block["slot"], block["module"], block["block"],
                               block["given"], block["given_block"], wrong_cases_note(block)))
                for case in block["cases"]:
                    unknowns.append((case, note))
                continue
            if block["status"] == "foreign":
                continue
            failures.extend((item["case"], item["reason"]) for item in block["failures"])
            errors.extend((item["case"], item["reason"]) for item in block["errors"])

    out = stdout_summary(args, actual_jobs, jobs, len(items), len(base), counts, elapsed, path,
                         not_run, failures, errors, unknowns, len(perf))
    if args.verbose:
        for name in order:
            entry = entries.get(name)
            if entry is None:
                continue
            print("===== %s =====" % name)
            print(entry["text"].rstrip("\n"))
            for line in skip_census(entry["skipped"]):
                print(line)
    for line in out:
        print(line)
    if counts["fail"] or counts["error"] or counts["unknown"]:
        return 1
    return 0


def summarise(entries, order):
    counts = {"pass": 0, "fail": 0, "error": 0, "skip": 0, "unknown": 0}
    for name in order:
        entry = entries.get(name)
        if entry is None:
            counts["unknown"] += 1
            continue
        if entry["status"] in ("foreign",):
            continue
        over = cold_start_over_budget(entry)
        if over:
            #   冷启次数是被判出来的：超预算 ⇒ 这一模块的结论**作废**（整片记未判定），不是「记一笔」。
            entry["cold_start_problems"] = over
            counts["unknown"] += max(1, len(entry["cases"]))
            continue
        if entry["status"] == "undeclared":
            #   声明坏了 => 整模块记未判定（用例照跑，一条不少），并点名是哪一条。
            counts["unknown"] += max(1, len(entry["cases"]))
            continue
        for block in entry["blocks"]:
            if block["status"] == "ran":
                bad = len(block["failures"]) + len(block["errors"])
                counts["fail"] += len(block["failures"])
                counts["error"] += len(block["errors"])
                counts["skip"] += len(block["skipped"])
                counts["pass"] += max(0, block["run"] - bad - len(block["skipped"]))
            else:
                #   一块崩了只毁掉这一块：块内用例逐条 unknown，其它块照常计入。
                counts["unknown"] += max(1, len(block["cases"]))
    return counts


def short_circuit(args, mmdm, stale_reason, prestage, plan, jobs, actual_jobs):
    print("[FAIL] the shared packaging prestage failed (rc=%s): short-circuiting the whole run, not a single module ran"
          % prestage.get("rc"), file=sys.stderr)
    print("[FAIL] the stage command is: %s" % prestage.get("command"), file=sys.stderr)
    for line in (prestage.get("output") or "").rstrip().splitlines()[-5:]:
        print("[FAIL]   %s" % line, file=sys.stderr)
    path = result_path(run_label(args), jobs)
    header = [("tier", run_label(args))]
    if args.pattern is not None:
        header.append(("tier-requested", args.tier))
    header += [("jobs", "%d (planned concurrency %d)" % (jobs, actual_jobs)),
               ("pattern", args.pattern or DEFAULT_PATTERN), ("exe", mmdm),
               ("exe-mtime", fmt_time(os.path.getmtime(mmdm))), ("stale", stale_reason),
               ("utc", utc_stamp()), ("load", load_premise()),
               ("perf-target", perf_target_text()),
               ("prestage", "failed => short-circuiting the whole run"), ("prestage-command", prestage.get("command")),
               ("collected", "0 cases (tier=%s; none of the %d modules ran)" % (run_label(args), len(plan)))]
    #   射程自报按模式分：不报的模式下连这一格也不出现（短路的「全都没跑」不是射程自报，但也一样别留）。
    if reports_scope(args):
        header.append(("not-run", "everything not run (the packaging prestage failed): %s" % prestage.get("command")))
    header.append(("compare", "nothing to compare this time: the prestage failed, not a single module ran"))
    # 短路的那一次也要有**同样的形状**：整跑耗时、前置阶段耗时（它跑了，且失败了）都进文件。
    recorder = ResultRecorder(header)
    recorder.record_run(tier=run_label(args), jobs=actual_jobs,
                        elapsed=float(prestage.get("elapsed") or 0.0), cases=0,
                        passed=0, failed=0, errored=0, skipped=0, unknown=0)
    recorder.record_stage(name="package", ran=True, rc=prestage.get("rc"),
                          elapsed=float(prestage.get("elapsed") or 0.0),
                          command=prestage.get("command"), why=None)
    recorder.attach_transcripts([stage_lines(prestage, True)], [])
    write_result(path, "\n".join(recorder.text_lines()) + "\n")
    write_result(jsonl_path(path), "\n".join(recorder.jsonl_lines()) + "\n")
    print("[INFO] tier=%s jobs=%d pattern=%s elapsed=%.1fs perf=%d"
          % (run_label(args), actual_jobs, args.pattern or DEFAULT_PATTERN, prestage.get("elapsed") or 0.0, 0))
    print("[RESULT] passed 0, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file);"
          " not run everything (the packaging prestage failed: rc=%s)" % prestage.get("rc"))
    print("[FILE] %s (full result: one line per case [CASE], per-module [MODULE], whole-run [RUN], "
          "prestage [STAGE], and the tracebacks plus the per-item skip reasons, sorted by module name)" % path)
    print("[FILE] %s (machine readable: produced by the same recorder as the one above, one record per line)" % jsonl_path(path))
    print("[ERROR] packaging prestage: rc=%s, command %s" % (prestage.get("rc"), prestage.get("command")))
    return 1


def write_result(path, body):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)


if __name__ == "__main__":
    sys.exit(main())
