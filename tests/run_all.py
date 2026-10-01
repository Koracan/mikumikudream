#!/usr/bin/env python3
import argparse
import os
import shutil
import subprocess
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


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
                   "这次 GUI 是 OFF）留下的产物，本次配置根本不会重建它 ⇒ **不参与陈旧判定**。"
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
                newest_mtime = mtime
                newest_path = path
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


def skip_census(result):
    skipped = list(getattr(result, "skipped", []) or [])
    lines = ["[SKIP-CENSUS] 跳过 %d 条（skip 不是失败；rc 仍只由失败/出错决定）" % len(skipped)]
    if not skipped:
        lines.append("[SKIP-CENSUS]   0 条：本机所有用例都真的跑了")
    for case, reason in skipped:
        flat = " ".join(str(reason).split())
        lines.append("[SKIP-CENSUS]   %s :: %s" % (case, flat))
    return lines


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--mmdm", default=os.path.join(ROOT, "build", "mmdm.exe"),
                    help="被测 mmdm 可执行文件（默认 <repo>/build/mmdm.exe）")
    ap.add_argument("--pattern", default="test_*.py", help="收集哪些测试模块")
    ap.add_argument("--list", action="store_true", help="只列出收集到的用例，不运行")
    ap.add_argument("--allow-stale-binary", action="store_true",
                    help="显式放行陈旧二进制（默认拒绝；只给明确知道自己在做什么的场景用）")
    args = ap.parse_args(argv)

    if not os.path.isdir(HERE):
        print("[FAIL] tests 目录不存在: %s" % HERE, file=sys.stderr)
        return 2

    mmdm = os.path.abspath(args.mmdm)
    if not args.list:
        if not os.path.isfile(mmdm):
            print("[FAIL] 找不到 mmdm: %s（先跑 tools\\build.bat）" % mmdm, file=sys.stderr)
            return 2
        stale, reason, detail = check_stale_binary(mmdm, os.path.join(ROOT, "src"),
                                                    os.path.join(ROOT, "build"))
        for warning in detail.get("warnings", []):
            print(warning, file=sys.stderr)
        if stale:
            if args.allow_stale_binary:
                print("[WARN] 陈旧二进制：%s" % reason, file=sys.stderr)
                print("[WARN] --allow-stale-binary 已显式放行；下面的结论**不是**当前源码的结论。",
                      file=sys.stderr)
            else:
                print("[FAIL] 拒绝在陈旧二进制上跑测试：%s" % reason, file=sys.stderr)
                print("[FAIL] 请跑 tools\\test.bat（它先 build.bat 再跑本脚本；构建失败时一行 "
                      "Ran N tests 都不会有）。", file=sys.stderr)
                print("[INFO] 确有必要时才用 --allow-stale-binary 显式放行。", file=sys.stderr)
                return 2
        else:
            print("[INFO] 陈旧检查通过：%s" % reason)
    os.environ["MMDM_EXE"] = mmdm

    sys.path.insert(0, HERE)
    suite = unittest.defaultTestLoader.discover(HERE, pattern=args.pattern, top_level_dir=HERE)

    if args.list:
        names = []
        for group in suite:
            for case in group:
                names.append(str(case))
        print("\n".join(names))
        print("[INFO] %d 个用例" % len(names))
        return 0

    print("[INFO] mmdm = %s" % mmdm)
    result = unittest.TextTestRunner(verbosity=2, stream=sys.stdout).run(guarded_suite(suite))
    n_run = result.testsRun
    n_bad = len(result.failures) + len(result.errors)
    for line in skip_census(result):
        print(line)
    if result.wasSuccessful():
        print("[OK] %d 个用例全部通过" % n_run)
        return 0
    print("[FAIL] %d 个用例，%d 个失败/出错" % (n_run, n_bad))
    return 1


if __name__ == "__main__":
    sys.exit(main())
