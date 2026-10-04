#!/usr/bin/env python3
import argparse
import contextlib
import glob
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
            tried.append("$%s（未设）" % NINJA_ENV)
            continue
        resolved = candidate if os.path.isabs(candidate) else shutil.which(candidate)
        tried.append("%s -> %s" % (candidate, resolved or "找不到"))
        if resolved and os.path.isfile(resolved):
            return resolved, tried
    return None, tried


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
            self.ninja, self.ninja_tried = ninja, ["%s（显式给定）" % ninja]
        self.tried = []
        self._inputs = {}
        self._deps = None
        self._deps_note = None
        self._targets = None

    def _run(self, args):
        if not self.ninja:
            self.tried.append("找不到 ninja（试过：%s）" % "; ".join(self.ninja_tried))
            return None
        if not self.build_dir or not os.path.isdir(self.build_dir):
            self.tried.append("构建目录不存在：%r" % (self.build_dir,))
            return None
        command = [self.ninja, "-C", self.build_dir] + list(args)
        self.tried.append(" ".join(command))
        try:
            return self.runner(command, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=self.timeout)
        except (OSError, subprocess.SubprocessError) as exc:
            self.tried.append("跑不动：%s" % exc)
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
                self._deps_note = "ninja -t deps 拿不到（rc=%s %s）" % (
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
                      "跑不动 ninja（%s）" % (self.tried[-1] if self.tried else "未知原因"))
        elif proc.returncode != 0:
            blob = (proc.stdout or "") + (proc.stderr or "")
            if "unknown target" not in blob:
                result = ("unavailable", set(),
                          "ninja rc=%d：%s" % (proc.returncode, self._first_line(blob)))
            elif self.mentions(target):
                result = ("unavailable", set(),
                          "ninja -t inputs 报 unknown target，但图里有同名节点（%s）⇒ 名字对不上，退成保守"
                          % self._first_line(blob))
            elif not self.target_nodes():
                result = ("unavailable", set(),
                          "ninja -t inputs 报 unknown target（%s），而且图里连一个节点都没有"
                          "（build.ninja 是空的 / 被改坏了？）⇒ 退成保守" % self._first_line(blob))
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
                why = deps_note or ("ninja -t deps 一条依赖都没有（例如 .ninja_deps 不在）"
                                    "，%d 个 .obj 的头文件归属未知" % len(objects))
                result = ("unavailable", set(), "ninja -t inputs 能走，但 %s" % why)
            else:
                result = ("ok", nodes, "ninja -t inputs + -t deps = %d 个节点" % len(nodes))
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


FOREIGN_WARNING = ("[WARN] %s **不是当前构建图的 target**（%s）：它多半是**另一次配置**（例如带 Qt 建过一次、"
                   "这次 GUI 是 OFF）留下的产物，本次配置根本不会重建它 ⇒ 它既**不参与陈旧判定**，"
                   "也不作为被测物：哪个模块执行了它，那个模块的结论就作废（记“未跑”，不记“通过”）。"
                   "要让它重新受守卫，就用同一套配置 build 一次；不再需要它就删掉。")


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
        return False, "src 目录不存在，跳过陈旧检查", {"src_dir": src_dir, "checked": False}
    desc_path, desc_mtime = newest_source_file(src_dir, is_build_description)
    conservative_files = sorted(iter_source_files(
        src_dir, lambda path: is_build_input(path) and not is_build_description(path)))
    if not conservative_files and desc_path is None:
        return False, "src 目录里没有构建输入（只剩文档？），跳过陈旧检查", {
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
                how = "构建图：%s" % check["note"]
            else:
                how = ("**构建图不可用 ⇒ 保守判定（src/ 下非文档文件全部算作输入）**："
                       "graph_status=%s %s" % (check["graph_status"], check["note"]))
            parts.append("%s 比它的构建输入还旧（%s）：exe mtime=%s < %s mtime=%s"
                         % (check["binary"], how, fmt_time(check["mtime"]),
                            check["newest"], fmt_time(check["newest_mtime"])))
        reason = "；".join(parts)
        if any(check["mode"] == "conservative" for check in stale_checks):
            reason += "；构建图试过：" + " | ".join(list(graph.ninja_tried) + list(graph.tried))
        return True, reason, detail
    oldest_binary_mtime = min((check["mtime"] for check in guarded), default=None)
    if desc_path is not None:
        if stamp_mtime is None:
            if oldest_binary_mtime is not None and oldest_binary_mtime < desc_mtime:
                reason = ("被测二进制比构建描述还旧，而且没有 build/build.ninja 可比（还没 configure 过）："
                          "exe mtime=%s < %s mtime=%s"
                          % (fmt_time(oldest_binary_mtime), desc_path, fmt_time(desc_mtime)))
                return True, reason, detail
        elif desc_mtime > stamp_mtime:
            reason = ("构建描述比 build/build.ninja 新（改了构建描述但还没 configure+build）："
                      "%s mtime=%s > %s mtime=%s"
                      % (desc_path, fmt_time(desc_mtime), stamp_path, fmt_time(stamp_mtime)))
            return True, reason, detail
    modes = sorted({check["mode"] for check in guarded})
    if not guarded:
        how = "本次没有属于**当前配置**的被测二进制（见上面的 [WARN]：它们都不在这套构建图里）"
    elif modes == ["graph"]:
        how = "构建图（ninja -t inputs + -t deps）"
    elif modes == ["conservative"]:
        how = "**构建图不可用 ⇒ 保守判定**（src/ 下非文档文件全部算作输入）"
    else:
        how = "混合（每个二进制分别记 mode：graph / conservative；见上面）"
    summary = "，".join(
        "%s%s mtime=%s" % (os.path.basename(check["binary"]),
                           "（foreign：不在这套构建图里，**未判**）" if check["mode"] == "foreign" else "",
                           fmt_time(check["mtime"]))
        for check in checks)
    reason = ("每个**受守卫**的被测二进制的构建输入都不比它新（%s；检查了 %s；只对 src/ 下的文件负责；"
              "文档 *.md 不参与判定，构建描述已被 build.ninja 消费）：%s"
              % (how, "、".join(os.path.basename(check["binary"]) for check in checks), summary))
    if any(check["mode"] == "conservative" for check in checks):
        reason += "；构建图试过：" + " | ".join(list(graph.ninja_tried) + list(graph.tried))
    return False, reason, detail
def fmt_time(seconds):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(seconds))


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
        return "不存在"
    if len(value) > ENV_VALUE_PREVIEW:
        return "%r…（共 %d 字符）" % (value[:ENV_VALUE_PREVIEW], len(value))
    return repr(value)


def environment_boundary_reason(label, changed):
    return ("模块 %s 跑完之后环境没有回到跑之前：%s。改过环境的用例必须在 finally / with 里还原，"
            "原本不存在的键要删回去（否则后面每个模块跑在什么环境里就没人知道）。"
            % (label, "；".join("%s 运行前 %s、运行后 %s"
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
        return "%s（模块边界）" % self.label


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
    "test_63_export_baked_vmd": "逐帧导出烘焙动作：GUI 冷启 × 帧数，这一个模块就把整跑的关键路径拉到分钟量级",
    "test_68_export_progress": "导出进度与响应性：要真的跑完一次长导出并逐点取样进度",
    "test_70_atomic_bake_products": "烘焙产物的原子写：要真的烘一遍（含中途失败那条路）才判得动",
    "test_86_deterministic_relink": "真的把同一个 target 链两次：探针冷构建一遍 + 只删 exe 重链一遍（各含一次完整的"
        " link.exe，分钟量级）；便宜的形状那一半在 test_85_link_determinism_flag.py",
    # ---- 构建/测试入口自己（判的是工具链，不是产品）----------------------------------------
    "test_tools_mise_build": "构建入口自己的契约：拿假仓库真跑一遍那个入口（configure 与 build 两条失败路各一遍），"
        "判的是构建系统；构建系统改动是刻意、低频的动作，不必进提交前的默认动作",
    "test_tools_mise_test": "测试入口与分档编排：同样拿假仓库真跑一遍整跑，判的是 runner 的编排与射程自报",
    "test_run_all_stale_guard": "陈旧二进制守卫：它要跑构建图（ninja -t inputs + -t deps，上千个节点）才判得动",
    "test_run_all_tiers": "分档的名单与射程：与 stale guard 同族，判的是 runner 自己的清单",
    "test_run_all_parallel": "并行不改结论：要真的把同一批用例跑两遍（j=1 与 j=N）再逐条比，才比得出",
    # ---- 便携包（发布时才有意义）----------------------------------------------------------
    "test_03_qt_whitelist": "拿包里的 Qt 文件与 windeployqt 的候选对账：证据是打包产物，发布时才看",
    "test_04_crt_app_local": "包里只能有一份 vcruntime：证据就是打包产物，与上一条同族",
    "test_06_portable_package": "整包验收：解包、清单、跑包内的 exe —— 这条是发布动作的一部分",
    "test_69_strings_point_at_real_things": "关于框点名的东西真的在包里：证据是打包产物",
    "test_84b_packaged_api_doc": "包里那份 Python API 文档与随包文本的白名单：证据是打包产物（还要跑包里那个 exe）",
    # ---- 真窗口里跑长脚本的那几个（窗口路径里最贵的一档）----------------------------------
    "test_60_file_actions": "真窗口里的文件动作：导入/导出/存读工程，每条都要冷启一次窗口再走一串 op",
    "test_61_outliner_and_properties": "大纲与属性的窗口路径：同上，逐条冷启窗口",
    "test_62_viewport_timeline_binding": "视口与时间轴绑定的窗口路径：同上，逐条冷启窗口",
    "test_65_physics_in_the_window": "真窗口里跑物理：一个用例要驱动一串 op 才判得动，窗口路径里最贵的几个之一",
    "test_66_viewport_navigation": "视口导航的窗口路径：同上，逐条冷启窗口",
    # ---- 需要打包产物的那几条（它要读包里的东西，所以它一在快档，整跑就得先打一次包）--------
    "test_93_control_port_notices_in_the_package": "包内 README 的控制端口那一节与包里那个二进制自己的"
        " --help 对账：证据是**打包产物**；它在快档会让整跑每次先打一次包 + 先建一份便携构建，"
        "而这一条判的是发布物，所以它与其余打包判据一起进全量档",
    "test_15_packaged_acceptance_extended": "包验收的新三面：新入口名的窗口路径、包内文档与包里那个 exe 的出口"
        "双向对账、净化环境里真的连得上的控制端口（每一条都要起包里那个 exe，最贵的一档）；"
        "证据是**打包产物**，所以与其余打包判据一起进全量档",
}

#: 需要打包产物的模块：整跑开始时打一次包，之后这些模块只读它（名单与 tests/ 下的调用点要对得上）。
PACKAGE_STAGE_CONSUMERS = {
    "test_03_qt_whitelist": "它拿包里的 Qt 文件与 windeployqt 的候选对账",
    "test_93_control_port_notices_in_the_package": "它判包内 README 的控制端口那一节：证据是"
        "**打包产物**（那一节由包里那个二进制自己的 --help 渲染）",
    "test_04_crt_app_local": "它判包里只能有一份 vcruntime，证据就是打包产物",
    "test_06_portable_package": "它整包验收：解包、清单、跑包内的 exe",
    "test_69_strings_point_at_real_things": "它判关于框点名的东西真的在包里",
    "test_84b_packaged_api_doc": "包里那份 Python API 文档：它判「文档 == 那个二进制 --api-json」"
        "与随包文本的双向白名单，证据就是打包产物（且要跑包里那个 exe 一次）",
    "test_15_packaged_acceptance_extended": "包验收的新三面：新入口名的窗口路径、净化环境里渲染的是包内那份"
        "界面文案目录、控制端口在净化环境里真的连得上 —— 三条都要**起包里那个 exe**（证据是打包产物）",
}

TIER_FAST = "fast"
TIER_FULL = "full"
TIERS = (TIER_FAST, TIER_FULL)

DEFAULT_JOBS_CAP = 8
WORKER_TIMEOUT_ENV = "MMDM_TEST_WORKER_TIMEOUT"
WORKER_TIMEOUT_SECONDS = 1800
LOAD_ENV = "MMDM_TEST_LOAD"
FOREIGN_ENV = "MMDM_TEST_FOREIGN_BINARIES"
PACK_COMMAND_ENV = "MMDM_TEST_PACK"
PACKAGE_ZIP_ENV = "MMDM_TEST_PACKAGE_ZIP"
PACKAGE_STAGE_ENV = "MMDM_TEST_PACKAGE_STAGE"

RESULTS_DIRNAME = os.path.join("build", "test-results")
STAGE_MARK = "[STAGE]"
COMPARE_NOTE = ("除 [HEADER] 段、[RUN] / [MODULE] / [CASE] 行里的耗时字段、每个模块的 [WORKER] / "
                "[SKIP-CENSUS] 行、以及模块转录里的 “Ran N tests in …s” 行之外，两份结果文件"
                "按模块名排序后逐行等价")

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
    "test_13_gui_shell": (7, "冒烟与五个入口各一次：版本 / 冒烟 / 截图 / python 脚本各一，逐字一样的命令行共用"),
    "test_14_viewport": (32, "视口那一族的读数（几何 / 顶点 / 矩阵指纹）逐位对账：每族一次窗口读一串 op"),
    "test_15_timeline": (71, "时间轴那一族的转储与探针：命令逐字一样就共用一次窗口；**落产物的转储**按帧 / 按配置各一次"),
    "test_16_selection": (79, "选中 / 手柄那一族：每一族一次窗口跑完它那串 op，再逐 op 读；手柄导出不共用"),
    "test_17_undo": (28, "撤销 / 重做：命令逐字一样就共用一次窗口"),
    "test_18_keyframing_loop": (26, "关键帧循环：同一条 op 串共用一次窗口"),
    "test_19_ik_grab_key_space": (3, "手柄键空间：三条入口各一次"),
    "test_20_project_file": (62, "工程存读：每族一次窗口读一串 op；每次落一份新工程文件的那几次不共用"),
    "test_28_gui_screenshot": (26, "截图那一族：尺寸 / 字体目录 / 落产物各一次窗口（每次要一张**新**图）"),
    "test_29_silent_flags": (6, "静默开关：每个开关一次"),
    "test_33_write_back": (22, "写回那一族：同一条命令共用一次窗口"),
    "test_34_session_camera": (17, "会话相机：一次窗口读一串 op"),
    "test_36_session_honesty": (11, "会话自报：命令逐字一样就共用一次窗口；带真夹具的探针各一次"),
    "test_38_append_translation_key_space": (4, "只有一个入口：四条命令各一次"),
    "test_40_ik_grab_gui": (23, "IK 手柄抓取：每一族一次窗口跑完它那串 op；手柄导出不共用"),
    "test_59_window_wiring": (25, "窗口接线那一族：每族一次窗口跑一串 op，逐 op 读数（真夹具那几次不共用）"),
    "test_64_window_input_parity": (19, "输入对等：每族一次窗口跑一串 op"),
    "test_67_help_is_visible": (15, "帮助可见性：命令逐字一样就共用一次窗口"),
    "test_77_physics_invariants": (7, "物理不变量：命令逐字一样就共用一次窗口；时间轴转储按变体各一次"),
    "test_82_i18n_catalog": (19, "文案目录：每种语言一次窗口读一串 op"),
    "test_87_gui_entries": (510, "入口清单 / 参数表 / 拒绝三族：18 个入口 × 逐条参数，每一条都是一次**独立**的读数"),
    "test_88_viewport_entries": (28, "视口那一族的入口：每族一次窗口读一串 op"),
    "test_89_session_source_group": (52, "会话来源参数组：命令逐字一样就共用一次窗口；带真夹具的探针各一次"),
    "test_90_help_matches_the_binary": (187, "帮助里起行的每个长名都要**真跑一次二进制**，逐个名字的判决不能共用（判的就是「逐个」）"),
    "test_91_console_and_executor": (29, "控制台与执行器：每族一次窗口读一串 op；控制台输出一条一条来"),
    "test_60_file_actions": (31, "文件动作那一族：导入 / 导出 / 存读工程，命令逐字一样就共用一次窗口"),
    "test_61_outliner_and_properties": (22, "大纲与属性：每族一次窗口跑一串 op，逐 op 读数"),
    "test_62_viewport_timeline_binding": (27, "视口与时间轴的绑定：每族一次窗口跑一串 op"),
    "test_63_export_baked_vmd": (22, "逐帧导出烘焙：每帧一次窗口（那是这一族判的东西本身），其余共用"),
    "test_65_physics_in_the_window": (35, "真窗口里跑物理：每族一次窗口跑一串 op，逐 op 读数"),
    "test_66_viewport_navigation": (26, "视口导航：每族一次窗口跑一串 op"),
    "test_68_export_progress": (7, "导出进度：每族一次窗口跑一串 op，进度逐点取样共用那一次"),
    "test_69_strings_point_at_real_things": (7, "关于框点名的东西：每族一次窗口跑一串 op"),
    "test_70_atomic_bake_products": (4, "烘焙产物原子写：每族一次窗口跑一串 op"),
    "test_92_control_port": (17, "控制端口：每族一次窗口读一串 op；端口每一次都要真的绑一个"),
}#: 「窗口冷启」= 一次窗口二进制的进程启动。数它的钩子按**可执行文件名**认（不依赖 PATH /
#: 环境变量），所以这条判据在任何机器上数的是同一件事。
WINDOW_BINARY_NAME = "mmdm_gui.exe"

#: 报告里最多带多少条窗口命令行样本（超预算时点名用；再多只是噪声，命令本身可以重跑复现）。
COLD_START_COMMAND_SAMPLE = 12

#: 模块源码里那一句「本模块起窗口」的声明（注释形式）。它让「哪些模块该在预算表里」这件事
#: 由**模块自己**写出来，而不是由 runner 猜 —— 猜的那一版会把「import 了 launcher」与「真的起窗口」
#: 混为一谈，而预算要管的是后者。
WINDOW_MODULE_MARK = "WINDOW-MODULE:"


def cpu_count():
    return os.cpu_count() or 1


def default_jobs():
    return max(1, min(cpu_count(), DEFAULT_JOBS_CAP))


def registry_problems(table):
    """名单里每条都要真的对得上一个模块，且理由非空。"""
    problems = []
    for name in sorted(table):
        if not os.path.isfile(os.path.join(HERE, name + ".py")):
            problems.append("%s：tests/%s.py 不存在（名单里的模块必须真实存在）" % (name, name))
        if not str(table[name] or "").strip():
            problems.append("%s：理由为空（每条移出都要写明为什么）" % name)
    return problems


def cold_start_budget_problems():
    """窗口冷启预算表：模块真实存在、预算是非负整数、理由非空。

    「没人维护的清单」是这张表唯一的失败模式，所以形状与那两张名单一样由这里钉住；
    它判的是表（形状），模块自己的冷启次数由 worker 数出来、这里在 summarise 里比。
    """
    problems = []
    for name in sorted(WINDOW_COLD_START_BUDGETS):
        if not os.path.isfile(os.path.join(HERE, name + ".py")):
            problems.append("%s：tests/%s.py 不存在（预算表里的模块必须真实存在）" % (name, name))
        budget, why = WINDOW_COLD_START_BUDGETS[name]
        if not isinstance(budget, int) or isinstance(budget, bool) or budget < 0:
            problems.append("%s：预算必须是非负整数（收到 %r）" % (name, budget))
        if not str(why or "").strip():
            problems.append("%s：预算的理由为空（每个数都要写明为什么是这个数）" % name)
    #   **反向那一半**：某个模块源码里声明了「本模块起窗口」，却没登记预算 ⇒ 它不受任何约束 ⇒
    #   「冷启次数是被判出来的」这句话对它是假的。这是这张表唯一会静默腐烂的方向，所以它要被判。
    for name in declared_window_modules():
        if name not in WINDOW_COLD_START_BUDGETS:
            problems.append("%s：源码里声明了 %s，却没有登记窗口冷启预算（它现在起几次窗口都不红）"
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
    names = module_names(pattern)
    if tier == TIER_FAST:
        return [name for name in names if name not in FULL_TIER_ONLY]
    return names


def full_tier_modules(pattern):
    return [name for name in module_names(pattern) if name in FULL_TIER_ONLY]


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


def reason_first_line(text):
    """一条失败/出错理由的第一行：traceback 里最后一个顶格的“异常头”那一行。"""
    lines = [line for line in (text or "").rstrip().splitlines()]
    for line in reversed(lines):
        if line and not line[0].isspace():
            return line.strip()
    for line in reversed(lines):
        if line.strip():
            return line.strip()
    return "（没有理由文本）"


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
    return ("未声明（cpu_count=%d；跑的人请用 $%s 写清当时有没有别的负载，"
            "否则这个数字不能与别的机器 / 别的时刻比）" % (cpu_count(), LOAD_ENV))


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


def worker_main(args):
    index, total = parse_shard(args._shard)
    if index is None or total is None or index < 1 or total < 1:
        print("[FAIL] --_shard 的形状是 i/n（第 i 个，共 n 个）：%r" % (args._shard,), file=sys.stderr)
        return 2
    base = tier_modules(args.pattern, args.tier)
    if total != len(base):
        # 父进程与子进程的模块表必须一模一样，否则“第 i 个”会指到别的模块上。
        print("[FAIL] 模块表对不上：父进程说共 %d 个，本进程收集到 %d 个"
              "（整跑进行中有人改了 tests/ 里的模块？）" % (total, len(base)), file=sys.stderr)
        return 2
    if index > len(base):
        print("[FAIL] --_shard %d/%d 越界（收集到 %d 个模块）" % (index, total, len(base)),
              file=sys.stderr)
        return 2
    name = base[index - 1]
    foreign = [part for part in os.environ.get(FOREIGN_ENV, "").split(os.pathsep) if part]

    suite = module_suite(name)
    # 用例名要在**跑之前**取：unittest 跑完会把 suite 清成 [None, None, ...]，之后再遍历拿不到名字。
    collected = [case_name(case) for case in iter_cases(suite)]
    payload = {"module": name, "pid": os.getpid(), "status": "running",
               "cases": collected, "foreign": foreign}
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
                                         resultclass=TimedTextResult).run(guarded_suite([suite]))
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
        "case_times": [[case, result.elapsed_of(case)] for case in collected],
        "window_cold_starts": cold.count,
        "window_commands": list(cold.commands),
        "foreign_hits": list(watch.hits),
        "text": stream.getvalue(),
    })
    write_report(args._report, payload)
    return 0


def count_main(names):
    counts = {}
    for name in names:
        try:
            counts[name] = len(list(iter_cases(module_suite(name))))
        except Exception as exc:      # noqa: BLE001 —— 收集不到也是结论（按名字报）
            counts[name] = None
            print("[WARN] 收集不到 %s：%s" % (name, exc), file=sys.stderr)
    print("[COUNTS] " + json.dumps(counts, ensure_ascii=False))
    return 0


def count_worker(names):
    """在子进程里数“未跑”的模块有多少条用例：这样父进程不用 import 任何测试模块。"""
    argv = [sys.executable, os.path.join(HERE, "run_all.py"), "--_count"] + list(names)
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", cwd=ROOT, timeout=900)
    except (OSError, subprocess.SubprocessError) as exc:
        return {}, "数不出来（%s）" % exc
    for line in (proc.stdout or "").splitlines():
        if line.startswith("[COUNTS] "):
            try:
                return json.loads(line[len("[COUNTS] "):]), None
            except ValueError as exc:
                return {}, "数不出来（%s）" % exc
    return {}, "数不出来（rc=%s）" % proc.returncode


# ==================================== 共享前置阶段：打包只发生一次 ====================================


def pre_stage(modules):
    """返回 {ran, fatal, command, output, why, env}；fatal=True 表示整跑短路。"""
    consumers = [name for name in modules if name in PACKAGE_STAGE_CONSUMERS]
    if not consumers:
        return {"ran": False, "fatal": False, "command": None, "rc": None, "output": "",
                "why": "本次没有需要打包产物的模块", "env": {}}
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
                "why": "拿不到打包实现（%s）" % exc, "env": {}}
    return _run_stage(argv, " ".join(argv), support.package_paths)


def _run_stage(argv, command, paths_call):
    started = time.time()
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", cwd=ROOT, timeout=WORKER_TIMEOUT_SECONDS)
    except (OSError, subprocess.SubprocessError) as exc:
        return {"ran": True, "fatal": True, "command": command, "rc": None,
                "output": "跑不动：%s" % exc, "elapsed": time.time() - started, "env": {}}
    outcome = {"ran": True, "fatal": proc.returncode != 0, "command": command,
               "rc": proc.returncode, "output": (proc.stdout or "") + (proc.stderr or ""),
               "elapsed": time.time() - started, "env": {}}
    if proc.returncode == 0 and paths_call is not None:
        zip_path, stage = paths_call()
        outcome["env"] = {PACKAGE_ZIP_ENV: zip_path, PACKAGE_STAGE_ENV: stage}
        outcome["products"] = [zip_path, stage]
    return outcome


# ==================================== 父进程：领取、点名、汇总、落盘 ====================================


def run_one_module(slot, name, index, total, args, mmdm, report_path, foreign, handoff):
    argv = [sys.executable, os.path.join(HERE, "run_all.py"),
            "--mmdm", mmdm, "--pattern", args.pattern, "--tier", args.tier,
            "--_shard", "%d/%d" % (index, total), "--_report", report_path]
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
        timed_out, rc, tail = True, None, "超时（上限 %s 秒）" % timeout
    except (OSError, subprocess.SubprocessError) as exc:
        rc, tail = None, "跑不动：%s" % exc
    report = read_report(report_path) or {}
    return {"module": name, "slot": slot, "rc": rc, "timed_out": timed_out, "tail": tail,
            "report": report, "elapsed": time.time() - started, "pid": report.get("pid")}


def _tail_line(text):
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    return lines[-1] if lines else ""


def schedule(plan, base, args, mmdm, tmp_dir, foreign, jobs, handoff):
    if not plan:
        return []
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        futures = []
        for slot, name in enumerate(plan, start=1):
            index = base.index(name) + 1
            report_path = os.path.join(tmp_dir, "%03d.json" % index)
            futures.append((pool.submit(run_one_module, slot, name, index, len(base), args,
                                        mmdm, report_path, foreign, handoff), name))
        return [future.result() for future, _name in futures]


def classify(results):
    """每个模块的结论：ran / foreign（执行了异配置产物）/ unknown（worker 崩、超时、跑错模块）。"""
    modules = {}
    for result in results:
        report = result["report"] or {}
        entry = {"module": result["module"], "slot": result["slot"], "rc": result["rc"],
                 "timed_out": result["timed_out"], "tail": result["tail"],
                 "elapsed": result["elapsed"], "pid": result["pid"],
                 "cases": list(report.get("cases") or []),
                 "text": report.get("text") or "",
                 "skipped": list(report.get("skipped") or []),
                 "failures": list(report.get("failures") or []),
                 "errors": list(report.get("errors") or []),
                 "run": report.get("run") or 0,
                 "given": report.get("module"),
                 "cold_starts": report.get("window_cold_starts") or 0,
                 "cold_commands": list(report.get("window_commands") or []),
                 "case_times": {name: seconds for name, seconds
                                in (report.get("case_times") or []) if seconds is not None},
                 "hits": list(report.get("foreign_hits") or [])}
        if entry["given"] not in (None, result["module"]):
            entry["status"] = "mismatch"
        elif report.get("status") != "done" or result["rc"] != 0:
            entry["status"] = "unknown"
        elif entry["hits"]:
            entry["status"] = "foreign"
        else:
            entry["status"] = "ran"
        modules[result["module"]] = entry
    return modules


def worker_death_line(entry):
    if entry["timed_out"]:
        how = "超时（上限 %s 秒）" % os.environ.get(WORKER_TIMEOUT_ENV, WORKER_TIMEOUT_SECONDS)
    elif entry["rc"] is None:
        how = "起不来"
    else:
        how = "死于 rc=%s" % entry["rc"]
    if entry["tail"]:
        how += "（最后一行：%s）" % entry["tail"]
    return how


def skip_census(skipped):
    lines = ["[SKIP-CENSUS] 跳过 %d 条（skip 不是失败；rc 只由失败/出错/未判定决定）" % len(skipped)]
    if not skipped:
        lines.append("[SKIP-CENSUS]   0 条：本模块所有用例都真的跑了")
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
        [CASE]   … **一条用例一行**：稳定前缀 + 模块 + 用例名 + 判决 + 耗时

    一条用例为什么值得独占一行：今天那一行是 unittest 的 verbose 行（用例名重复三遍、没有耗时，
    而且与用例自己打印的东西混在一起），所以「这次哪 10 条最慢」只能靠写正则啃散文。
    """

    def __init__(self, header):
        self.header = list(header)
        self.run_row = None
        self.stages = []
        self.modules = []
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
        for module in self.modules:
            name = module["module"]
            lines.append(format_module_row(module))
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
    return ("[MODULE] module=%s cases=%d elapsed=%.1fs window_cold_starts=%d window_cold_start_budget=%s"
            % (module["module"], module["cases"], module["elapsed"],
               module["window_cold_starts"], budget_text))


def format_case_row(row):
    # 耗时真的来自 TimedTextResult 掐的表。没掐到（worker 崩了 / 超时）时写 unknown 而不是编一个数。
    elapsed = "unknown" if row["elapsed"] is None else "%.3fs" % row["elapsed"]
    reason = ""
    if row.get("reason"):
        reason = " reason=%s" % flat_reason(row["reason"])
    return ("[CASE] module=%s case=%s status=%s elapsed=%s%s"
            % (row["module"], row["case"], row["status"], elapsed, reason))


def module_lines(name, entry):
    lines = ["===== %s =====" % name]
    if entry is None:
        lines.append("[WORKER] 模块 %s 没有结果（没被领取？）" % name)
        return lines
    lines.append("[WORKER] module=%s pid=%s rc=%s 耗时=%.1fs"
                 % (name, entry["pid"], entry["rc"], entry["elapsed"]))
    if entry["status"] == "foreign":
        lines.append("[NOT-RUN] 未跑：它执行了 %s，而它不是本次配置的 target ⇒ 这个模块的结论作废"
                     "（重建：mise run build，GUI 要带 MMDM_QT_ROOT）"
                     % "、".join(entry["hits"]))
    elif entry.get("cold_start_problems"):
        note = "；".join(entry["cold_start_problems"])
        lines.append("[OVER-BUDGET] 本片 %d 条未判定" % max(1, len(entry["cases"])))
        for problem in entry["cold_start_problems"]:
            lines.append("[OVER-BUDGET]   %s" % problem)
        if entry["cold_commands"]:
            lines.append("[OVER-BUDGET]   窗口命令样本（前 %d 条）：%s"
                         % (len(entry["cold_commands"]), " ｜ ".join(entry["cold_commands"])))
        for case in entry["cases"]:
            lines.append("[OVER-BUDGET]   %s：%s" % (case, note))
    elif entry["status"] in ("unknown", "mismatch"):
        note = ("worker %d 跑的不是它该跑的模块（父进程要 %s，子进程交出 %s）"
                % (entry["slot"], name, entry["given"]) if entry["status"] == "mismatch"
                else "worker %d %s" % (entry["slot"], worker_death_line(entry)))
        lines.append("[UNKNOWN] %s，本片 %d 条未判定"
                     % (note, max(1, len(entry["cases"]))))
        for case in entry["cases"] or ["%s（整块：用例清单没交出来）" % name]:
            lines.append("[UNKNOWN]   %s：%s" % (case, note))
    lines.extend(skip_census(entry["skipped"]))
    for item in entry["failures"]:
        lines.append("[FAIL] %s：%s" % (item["case"], item["reason"]))
    for item in entry["errors"]:
        lines.append("[ERROR] %s：%s" % (item["case"], item["reason"]))
    lines.append(entry["text"].rstrip("\n"))
    return lines


def stage_lines(prestage, fatal):
    if not prestage.get("ran"):
        return []
    head = ("%s 前置阶段失败 ⇒ 整跑短路：rc=%s 命令=%s" if fatal
            else "%s 打包只发生在这一次：rc=%s 命令=%s")
    lines = [head % (STAGE_MARK, prestage.get("rc"), prestage.get("command")),
             "%s 耗时=%.1fs" % (STAGE_MARK, prestage.get("elapsed") or 0.0)]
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
    return ["%s 起了 %d 次窗口（预算 %d 次）⇒ 这一模块的结论作废：窗口冷启是按「每条断言起一次窗口」"
            "的写法涨上来的，改成「一次窗口调用跑一串 op，断言读那一串的逐 op 读数」；预算的理由：%s"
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


def record_into(recorder, entries, order, prestage, args, jobs, counts, elapsed):
    """把一次运行的结论**喂给记录器**（不渲染 —— 渲染是记录器自己的事，两份产物同源）。"""
    recorder.record_run(tier=args.tier, jobs=jobs, elapsed=float(elapsed), cases=counts["cases"],
                        passed=counts["pass"], failed=counts["fail"], errored=counts["error"],
                        skipped=counts["skip"], unknown=counts["unknown"])
    recorder.record_stage(name="package", ran=bool(prestage.get("ran")),
                          rc=prestage.get("rc"), elapsed=float(prestage.get("elapsed") or 0.0),
                          command=prestage.get("command"),
                          why=None if prestage.get("ran") else prestage.get("why"))
    for name in order:
        entry = entries.get(name)
        if entry is None:
            continue
        recorder.record_module(module=name, cases=len(entry["cases"]), elapsed=entry["elapsed"],
                               window_cold_starts=entry["cold_starts"],
                               cold_start_budget=cold_start_budget(name),
                               status=entry["status"])
        for row in case_rows(name, entry):
            recorder.record_case(**row)
    return recorder


def full_tier_command():
    return "\"%s\" \"%s\" --tier %s" % (sys.executable, os.path.join(HERE, "run_all.py"), TIER_FULL)


def not_run_text(entries, order, hidden_cases, hidden_modules, prestage_why, with_modules=False):
    where = "（模块：%s）" % "、".join(hidden_modules) if with_modules and hidden_modules else ""
    text = "全量档 %d 条%s（怎么跑到：%s）" % (hidden_cases, where, full_tier_command())
    buckets = {}
    for name in order:
        entry = entries.get(name)
        if entry is None or entry["status"] != "foreign":
            continue
        for hit in entry["hits"]:
            bucket = buckets.setdefault(os.path.basename(hit), {"cases": 0, "modules": []})
            bucket["cases"] += max(1, len(entry["cases"]))
            bucket["modules"].append(name)
    if buckets:
        parts = []
        for binary in sorted(buckets):
            bucket = buckets[binary]
            parts.append("%s 不是本次配置的 target ⇒ 未跑 %d 条（%s）；重建：mise run build"
                         % (binary, bucket["cases"], "、".join(sorted(bucket["modules"]))))
        text += "；异配置 " + "，".join(parts)
    else:
        text += "；异配置 0 条"
    if prestage_why:
        text += "；前置阶段未跑（%s）" % flat_reason(prestage_why)
    return text


def build_header(args, mmdm, stale_reason, jobs, actual_jobs, collected, not_run_header, prestage):
    return [
        ("tier", args.tier),
        ("jobs", "%d（计划并发 %d）" % (jobs, actual_jobs)),
        ("pattern", args.pattern),
        ("exe", mmdm),
        ("exe-mtime", fmt_time(os.path.getmtime(mmdm))),
        ("stale", stale_reason),
        ("utc", utc_stamp()),
        ("load", load_premise()),
        ("prestage", "已跑一次：%s" % prestage.get("command") if prestage.get("ran")
         else "未跑（%s）" % flat_reason(prestage.get("why"))),
        ("prestage-command", prestage.get("command") or "（未跑）"),
        ("collected", collected),
        ("not-run", not_run_header),
        ("compare", COMPARE_NOTE),
    ]


def stdout_summary(args, jobs, requested, counts, elapsed, path, not_run, failures, errors,
                   unknowns):
    lines = ["[INFO] tier=%s jobs=%d pattern=%s 耗时=%.1fs"
             % (args.tier, jobs, args.pattern, elapsed) if jobs == requested else
             "[INFO] tier=%s jobs=%d（请求 %d，只有 %d 个模块）pattern=%s 耗时=%.1fs"
             % (args.tier, jobs, requested, jobs, args.pattern, elapsed),
             "[RESULT] 通过 %d，失败 %d，出错 %d，跳过 %d，未判定 %d（逐条理由在结果文件里）；未跑 %s"
             % (counts["pass"], counts["fail"], counts["error"], counts["skip"], counts["unknown"],
                not_run),
             "[FILE] %s（完整结果：一条用例一行 [CASE]（稳定前缀 + 判决 + 耗时）、逐模块 [MODULE]、"
             "整跑 [RUN]、前置阶段 [STAGE]、traceback 与 skip 逐条理由（含找过的路径与取回命令），"
             "按模块名排序）" % path,
             "[FILE] %s（机器可读：与上面那一份同一个记录器产出，一条记录一行；"
             "最慢的用例 / 失败跳过 / 逐模块耗时这三问直接读它）" % jsonl_path(path)]
    for case, reason in failures:
        lines.append("[FAIL] %s：%s" % (case, reason))
    for case, reason in errors:
        lines.append("[ERROR] %s：%s" % (case, reason))
    for case, note in unknowns:
        lines.append("[UNKNOWN] %s：%s" % (case, note))
    return lines


def list_main(args):
    modules = tier_modules(args.pattern, args.tier)
    names = []
    total = 0
    for name in modules:
        suite = module_suite(name)
        total += suite.countTestCases()
        for case in iter_cases(suite):
            names.append(str(case))
    for name in names:
        print(name)
    print("[INFO] %d 个用例（tier=%s；%d 个模块）" % (len(names), args.tier, len(modules)))
    if len(names) != total:
        print("[FAIL] --list 的条数与 countTestCases() 不一致：列出 %d 行，countTestCases()=%d"
              % (len(names), total), file=sys.stderr)
        return 2
    if args.tier == TIER_FAST:
        hidden = full_tier_modules(args.pattern)
        print("[INFO] 另有 %d 个模块属于全量档（本次不收集）：%s；跑到它们：%s"
              % (len(hidden), "、".join(hidden) or "（名单是空的）", full_tier_command()))
    return 0


def parse_args(argv):
    ap = argparse.ArgumentParser(description="跑 tests/test_*.py 的整跑入口：一份结果、两档、并行")
    ap.add_argument("--mmdm", default=os.path.join(ROOT, "build", "mmdm.exe"),
                    help="被测 mmdm 可执行文件（默认 <repo>/build/mmdm.exe）")
    ap.add_argument("--pattern", default="test_*.py", help="收集哪些测试模块")
    ap.add_argument("--list", action="store_true", help="只列出收集到的用例，不运行")
    ap.add_argument("--allow-stale-binary", action="store_true",
                    help="显式放行陈旧二进制（默认拒绝；只给明确知道自己在做什么的场景用）")
    ap.add_argument("--tier", choices=TIERS, default=TIER_FAST,
                    help="fast = 快档（默认，不收集重的模块）；full = 全量档（显式声明，贵）")
    ap.add_argument("-j", "--jobs", type=int, default=None,
                    help="并发进程数（默认 min(cpu_count, %d)）；-j 1 是串行逃生门" % DEFAULT_JOBS_CAP)
    ap.add_argument("--verbose", action="store_true",
                    help="把每个模块的 verbosity=2 转录也打到 stdout（取证通道）")
    ap.add_argument("--_shard", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--_report", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--_count", nargs="*", default=None, help=argparse.SUPPRESS)
    return ap.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    if args._count is not None:
        return count_main(args._count)
    if args._shard:
        return worker_main(args)

    problems = (registry_problems(FULL_TIER_ONLY) + registry_problems(PACKAGE_STAGE_CONSUMERS)
                + cold_start_budget_problems())
    if problems:
        for problem in problems:
            print("[FAIL] 名单坏了：%s" % problem, file=sys.stderr)
        return 2
    if args.jobs is not None and args.jobs < 1:
        print("[FAIL] --jobs 至少要 1（-j 1 是串行逃生门）：%r" % (args.jobs,), file=sys.stderr)
        return 2
    if not os.path.isdir(HERE):
        print("[FAIL] tests 目录不存在: %s" % HERE, file=sys.stderr)
        return 2
    if args.list:
        return list_main(args)

    mmdm = os.path.abspath(args.mmdm)
    if not os.path.isfile(mmdm):
        print("[FAIL] 找不到 mmdm: %s（先跑 mise run build）" % mmdm, file=sys.stderr)
        return 2
    stale, stale_reason, detail = check_stale_binary(mmdm, os.path.join(ROOT, "src"),
                                                     os.path.join(ROOT, "build"))
    for warning in detail.get("warnings", []):
        print(warning, file=sys.stderr)
    foreign = [os.path.abspath(check["binary"]) for check in detail.get("foreign", [])]
    if stale:
        if args.allow_stale_binary:
            print("[WARN] 陈旧二进制：%s" % stale_reason, file=sys.stderr)
            print("[WARN] --allow-stale-binary 已显式放行；下面的结论**不是**当前源码的结论。",
                  file=sys.stderr)
        else:
            print("[FAIL] 拒绝在陈旧二进制上跑测试：%s" % stale_reason, file=sys.stderr)
            print("[FAIL] 请跑 mise run test（它先 mise run build 再跑本脚本；构建失败时一行 "
                  "Ran N tests 都不会有）。", file=sys.stderr)
            print("[INFO] 确有必要时才用 --allow-stale-binary 显式放行。", file=sys.stderr)
            return 2

    os.environ["MMDM_EXE"] = mmdm
    base = tier_modules(args.pattern, args.tier)
    plan = list(base)
    jobs = default_jobs() if args.jobs is None else args.jobs
    actual_jobs = max(1, min(jobs, len(plan) or 1))

    hidden = full_tier_modules(args.pattern) if args.tier == TIER_FAST else []
    hidden_counts, hidden_error = ({}, None) if not hidden else count_worker(hidden)
    hidden_cases = sum(count for count in hidden_counts.values() if count)

    prestage = pre_stage(plan)
    if prestage.get("fatal"):
        return short_circuit(args, mmdm, stale_reason, prestage, plan, jobs, actual_jobs,
                             hidden)

    started = time.time()
    tmp_dir = tempfile.mkdtemp(prefix="mmdm-run-all-")
    try:
        results = schedule(plan, base, args, mmdm, tmp_dir, foreign, actual_jobs,
                           prestage.get("env") or {})
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
    elapsed = time.time() - started

    entries = classify(results)
    order = sorted(plan)
    counts = summarise(entries, order)
    collected = sum(len(entries[name]["cases"]) for name in order if name in entries)
    prestage_why = None if prestage.get("ran") else prestage.get("why")
    not_run = not_run_text(entries, order, hidden_cases, hidden, prestage_why)
    not_run_header = not_run_text(entries, order, hidden_cases, hidden, prestage_why,
                                  with_modules=True)
    path = result_path(args.tier, jobs)
    header = build_header(args, mmdm, stale_reason, jobs, actual_jobs,
                          "%d 条（tier=%s；模块 %d 个）" % (collected, args.tier, len(plan)),
                          not_run_header, prestage)
    recorder = record_into(ResultRecorder(header), entries, order, prestage, args,
                           actual_jobs, dict(counts, cases=collected), elapsed)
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
            unknowns.append(("%s（整块）" % name, "worker 没有交出结果"))
            continue
        if entry.get("cold_start_problems"):
            for problem in entry["cold_start_problems"]:
                unknowns.append(("%s（整块）" % name, problem))
            continue
        if entry["status"] in ("unknown", "mismatch"):
            note = "worker %d %s" % (entry["slot"], worker_death_line(entry))
            if entry["status"] == "mismatch":
                note = "worker %d 跑的不是它该跑的模块（交出 %s）" % (entry["slot"], entry["given"])
            if entry["cases"]:
                for case in entry["cases"]:
                    unknowns.append((case, note))
            else:
                unknowns.append(("%s（整块）" % name, note))
            continue
        if entry["status"] == "foreign":
            continue
        failures.extend((item["case"], item["reason"]) for item in entry["failures"])
        errors.extend((item["case"], item["reason"]) for item in entry["errors"])

    out = stdout_summary(args, actual_jobs, jobs, counts, elapsed, path, not_run, failures,
                         errors, unknowns)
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
        if entry["status"] in ("unknown", "mismatch"):
            counts["unknown"] += max(1, len(entry["cases"]))
            continue
        bad = len(entry["failures"]) + len(entry["errors"])
        counts["fail"] += len(entry["failures"])
        counts["error"] += len(entry["errors"])
        counts["skip"] += len(entry["skipped"])
        counts["pass"] += max(0, entry["run"] - bad - len(entry["skipped"]))
    return counts


def short_circuit(args, mmdm, stale_reason, prestage, plan, jobs, actual_jobs, hidden):
    print("[FAIL] 共享打包前置阶段失败（rc=%s）：短路整跑，一个模块都没跑"
          % prestage.get("rc"), file=sys.stderr)
    print("[FAIL] 阶段的命令是：%s" % prestage.get("command"), file=sys.stderr)
    for line in (prestage.get("output") or "").rstrip().splitlines()[-5:]:
        print("[FAIL]   %s" % line, file=sys.stderr)
    path = result_path(args.tier, jobs)
    header = [("tier", args.tier), ("jobs", "%d（计划并发 %d）" % (jobs, actual_jobs)),
              ("pattern", args.pattern), ("exe", mmdm),
              ("exe-mtime", fmt_time(os.path.getmtime(mmdm))), ("stale", stale_reason),
              ("utc", utc_stamp()), ("load", load_premise()),
              ("prestage", "失败 ⇒ 短路整跑"), ("prestage-command", prestage.get("command")),
              ("collected", "0 条（tier=%s；模块 %d 个都没跑）" % (args.tier, len(plan))),
              ("not-run", "全部未跑（打包前置阶段失败）：%s" % prestage.get("command")),
              ("compare", "本次没有可比的转录：前置阶段失败，一个模块都没跑")]
    # 短路的那一次也要有**同样的形状**：整跑耗时、前置阶段耗时（它跑了，且失败了）都进文件。
    recorder = ResultRecorder(header)
    recorder.record_run(tier=args.tier, jobs=actual_jobs,
                        elapsed=float(prestage.get("elapsed") or 0.0), cases=0,
                        passed=0, failed=0, errored=0, skipped=0, unknown=0)
    recorder.record_stage(name="package", ran=True, rc=prestage.get("rc"),
                          elapsed=float(prestage.get("elapsed") or 0.0),
                          command=prestage.get("command"), why=None)
    recorder.attach_transcripts([stage_lines(prestage, True)], [])
    write_result(path, "\n".join(recorder.text_lines()) + "\n")
    write_result(jsonl_path(path), "\n".join(recorder.jsonl_lines()) + "\n")
    print("[INFO] tier=%s jobs=%d pattern=%s 耗时=%.1fs"
          % (args.tier, actual_jobs, args.pattern, prestage.get("elapsed") or 0.0))
    print("[RESULT] 通过 0，失败 0，出错 0，跳过 0，未判定 0（逐条理由在结果文件里）；"
          "未跑 全部（打包前置阶段失败：rc=%s）" % prestage.get("rc"))
    print("[FILE] %s（完整结果：一条用例一行 [CASE]、逐模块 [MODULE]、整跑 [RUN]、"
          "前置阶段 [STAGE]、traceback 与 skip 逐条理由，按模块名排序）" % path)
    print("[FILE] %s（机器可读：与上面那一份同一个记录器产出，一条记录一行）" % jsonl_path(path))
    print("[ERROR] 打包前置阶段：rc=%s，命令 %s" % (prestage.get("rc"), prestage.get("command")))
    return 1


def write_result(path, body):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)


if __name__ == "__main__":
    sys.exit(main())
