#!/usr/bin/env python3
import os
import shutil
import subprocess
import time


NON_BUILD_SUFFIXES = (".md",)
BUILD_DESCRIPTION_NAMES = ("cmakelists.txt",)
BUILD_DESCRIPTION_SUFFIXES = (".cmake",)
NINJA_STAMP = "build.ninja"

#  cjk_literals_test.exe（票 04 的器械）与 window_entries_report.exe（票 08 的器械）出现在每一个目录下：
#  前者扫整棵 src/ 的 .cpp 与 .h，后者编译 src/gui 的两份声明并链产品模块库 —— 任何一处源码改动都让
#  它们的读数变旧。只有 registration 那一行没有后者：它不链组合根。
SOURCE_DIR_OWNERS = {
    "bake": (
        "window_entries_report.exe", "mmdm.exe", "mmdm_gui.exe",
        "motion_edit_invoke_identity_test.exe", "operator_answer_carries_data_test.exe",
        "operators_install_test.exe", "cjk_literals_test.exe",
    ),
    "cli": (
        "window_entries_report.exe", "mmdm.exe", "mmdm_gui.exe",
        "motion_edit_invoke_identity_test.exe", "operator_answer_carries_data_test.exe",
        "operators_install_test.exe", "cjk_literals_test.exe",
    ),
    "control": (
        "window_entries_report.exe", "mmdm.exe", "mmdm_gui.exe",
        "motion_edit_invoke_identity_test.exe", "operator_answer_carries_data_test.exe",
        "operators_install_test.exe", "cjk_literals_test.exe",
    ),
    "core": (
        "window_entries_report.exe", "mmdm.exe", "mmdm_io_selftest.exe",
        "motion_sampler_key_order_test.exe", "motion_edit_invoke_identity_test.exe", "mmdm_gui.exe",
        "operator_answer_carries_data_test.exe", "session_state_shape_test.exe",
        "operators_install_test.exe", "cjk_literals_test.exe",
        "same_frame_beat_test.exe",
    ),
    "eval": (
        "window_entries_report.exe", "mmdm.exe", "motion_sampler_key_order_test.exe",
        "motion_edit_invoke_identity_test.exe", "mmdm_gui.exe",
        "operator_answer_carries_data_test.exe", "session_state_shape_test.exe",
        "operators_install_test.exe", "cjk_literals_test.exe",
        "same_frame_beat_test.exe",
    ),
    "export": (
        "window_entries_report.exe", "mmdm.exe", "mmdm_gui.exe",
        "motion_edit_invoke_identity_test.exe", "operator_answer_carries_data_test.exe",
        "operators_install_test.exe", "cjk_literals_test.exe",
    ),
    "fixtures": (
        "window_entries_report.exe", "mmdm.exe", "mmdm_io_selftest.exe", "mmdm_gui.exe",
        "motion_edit_invoke_identity_test.exe", "operator_answer_carries_data_test.exe",
        "operators_install_test.exe", "cjk_literals_test.exe",
    ),
    "gui": (
        "window_entries_report.exe", "mmdm_gui.exe", "cjk_literals_test.exe",
    ),
    "io": (
        "window_entries_report.exe", "mmdm.exe", "mmdm_io_selftest.exe",
        "motion_sampler_key_order_test.exe", "motion_edit_invoke_identity_test.exe", "mmdm_gui.exe",
        "operator_answer_carries_data_test.exe", "session_state_shape_test.exe",
        "operators_install_test.exe", "cjk_literals_test.exe",
        "same_frame_beat_test.exe",
    ),
    "operators": (
        "window_entries_report.exe", "mmdm.exe", "mmdm_io_selftest.exe",
        "motion_sampler_key_order_test.exe", "motion_edit_invoke_identity_test.exe", "mmdm_gui.exe",
        "operator_answer_carries_data_test.exe", "session_state_shape_test.exe",
        "operators_install_test.exe", "cjk_literals_test.exe",
        "same_frame_beat_test.exe",
    ),
    "physics": (
        "window_entries_report.exe", "mmdm.exe", "motion_sampler_key_order_test.exe",
        "motion_edit_invoke_identity_test.exe", "mmdm_gui.exe",
        "operator_answer_carries_data_test.exe", "session_state_shape_test.exe",
        "operators_install_test.exe", "cjk_literals_test.exe",
        "same_frame_beat_test.exe",
    ),
    "registration": (
        "mmdm.exe", "mmdm_gui.exe", "motion_edit_invoke_identity_test.exe",
        "operator_answer_carries_data_test.exe", "operators_install_test.exe",
        "cjk_literals_test.exe",
    ),
    "report": (
        "window_entries_report.exe", "mmdm.exe", "mmdm_gui.exe",
        "operator_answer_carries_data_test.exe", "motion_edit_invoke_identity_test.exe",
        "operators_install_test.exe", "session_state_shape_test.exe", "cjk_literals_test.exe",
        "same_frame_beat_test.exe",
    ),
    "runtime": (
        "window_entries_report.exe", "mmdm.exe", "mmdm_gui.exe",
        "motion_edit_invoke_identity_test.exe", "operator_answer_carries_data_test.exe",
        "operators_install_test.exe", "cjk_literals_test.exe",
    ),
    "session": (
        "window_entries_report.exe", "mmdm.exe", "mmdm_gui.exe",
        "operator_answer_carries_data_test.exe", "motion_edit_invoke_identity_test.exe",
        "operators_install_test.exe", "session_state_shape_test.exe", "cjk_literals_test.exe",
        "same_frame_beat_test.exe",
    ),
    "cpu_render": (
        "window_entries_report.exe", "mmdm.exe", "mmdm_gui.exe",
        "motion_edit_invoke_identity_test.exe", "operator_answer_carries_data_test.exe",
        "operators_install_test.exe", "session_state_shape_test.exe", "cjk_literals_test.exe",
        "same_frame_beat_test.exe",
    ),
    "render": (
        "window_entries_report.exe", "mmdm.exe", "mmdm_gui.exe",
        "motion_edit_invoke_identity_test.exe", "operator_answer_carries_data_test.exe",
        "operators_install_test.exe", "cjk_literals_test.exe",
    ),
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
    """Windows 只认 MZ 映像与 cmd 读的 .cmd/.bat：不是映像的交给加载器会弹模态框（Wow64 1109），整跑停在那儿等人点确定"""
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
        self.attempt_failures = []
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
        except subprocess.TimeoutExpired as exc:
            self.note_attempt_failure("%s did not answer within %gs" % (" ".join(command), self.timeout),
                                      exc)
            return None
        except OSError as exc:
            self.note_attempt_failure("%s could not be started" % " ".join(command), exc)
            return None
        except subprocess.SubprocessError as exc:
            self.note_attempt_failure("%s could not be run" % " ".join(command), exc)
            return None

    def note_attempt_failure(self, what, exc):
        reason = "%s (%s: %s)" % (what, type(exc).__name__, exc)
        self.attempt_failures.append(reason)
        self.tried.append(reason)

    def unproven(self):
        return "; ".join(self.attempt_failures)

    def tried_text(self):
        return " | ".join(list(self.ninja_tried) + list(self.tried))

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
    unproven = graph.unproven()
    if unproven:
        detail["unproven"] = (
            "this run did not prove that the binary under test is a product of the current configuration"
            " and is not older than its build inputs: the build graph could not be asked (%s); the graph"
            " was asked through: %s" % (unproven, graph.tried_text()))
        return False, detail["unproven"], detail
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
