#!/usr/bin/env python3
import fnmatch
import os
import re
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import verify_python_pin as pin  # noqa: E402

import tmp_root

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
TMP = tmp_root.tmp_dir("python-pin")
MISE_TOML = os.path.join(ROOT, "mise.toml")
MISE_TASKS = os.path.join(ROOT, "mise-tasks")
PIN_LINE = re.compile(r'^PIN_SERIES = "[^"]*"', re.M)
PIN_AS_A_LITERAL = re.compile(r"(?<![\d.])" + re.escape(pin.PIN_SERIES) + r"(?![\d.])")
REAL_VERSION = "%d.%d.%d" % sys.version_info[:3]
REAL_SERIES = "%d.%d" % sys.version_info[:2]
WRONG_SERIES = "3.13" if pin.PIN_SERIES != "3.13" else "3.12"

PIN_ENTRY_POINTS = ("build.py", "test.py", "fetch_qt.py", "fetch_python_embed.py",
                   "fetch_vendor_refs.py", "fetch_saba_harness.py", "saba_harness_build.py",
                   "blender_motion_check.py")


PYTHON_ROOT_ENV = "MMDM_PYTHON_ROOT"
MACHINE_PYTHON_PATH = re.compile(rb"Programs[\\/]Python[\\/]Python3\d\d")
HARDCODE_EXCEPTIONS = ("docs/adr/0015-*.md", "third_party/nanoem/README.md")
SRC_PREFIX = "src"


def in_excluded_dir(rel):
    head, _, rest = rel.partition("/")
    return bool(rest) and head.startswith(".")


def read(path):
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        return handle.read()


def tracked_files():
    try:
        proc = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True)
    except OSError as exc:
        raise AssertionError("git ls-files could not run (%s); this criterion cannot prove anything blind" % exc)
    if proc.returncode != 0:
        raise AssertionError("git ls-files failed (rc=%d): %s" % (proc.returncode, proc.stderr))
    return [chunk.decode("utf-8", "surrogateescape") for chunk in proc.stdout.split(b"\0") if chunk]


def machine_python_path_hits():
    """被跟踪的文本文件里不许写出谁那台机器的 Python 安装路径。

    src/ 下的文件不在这条判据的射程里：判据不许打开并读取那里的文本（ADR-0045）。换形后判不了的那一半
    写在这里——源文件里写出这种路径不再被任何判据点名；留在射程里的仍然是文档、构建描述、脚本、配置与
    工具这几类（它们是把这种路径带进别人机器的地方）。嵌入解释器的系列与去处由 BakedPythonHomeTest 判。
    """
    hits = []
    read_count = 0
    skipped = []
    files = tracked_files()
    for rel in files:
        if in_excluded_dir(rel) or rel.startswith(SRC_PREFIX + "/") or any(
                fnmatch.fnmatch(rel, pat) for pat in HARDCODE_EXCEPTIONS):
            skipped.append(rel)
            continue
        with open(os.path.join(ROOT, rel), "rb") as handle:
            blob = handle.read()
        read_count += 1
        for match in MACHINE_PYTHON_PATH.finditer(blob):
            line = blob.count(b"\n", 0, match.start()) + 1
            hits.append((rel, line, blob.splitlines()[line - 1].decode("utf-8", "replace").strip()))
    return len(files), read_count, skipped, hits


def format_hits(hits):
    return "\n".join("  %s:%d: %s" % (rel, line, text) for rel, line, text in hits)


def squash(text):
    return re.sub(r"\s+", " ", text)


def run(argv, **kwargs):
    return subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", **kwargs)


def mise_env(name):
    found = re.search(r"^" + re.escape(name) + r" = .*?:-(.*)}", read(MISE_TOML), re.M)
    return found.group(1).strip() if found else None


def find_cmake():
    declared = os.environ.get("MMDM_CMAKE")
    if declared and os.path.isfile(declared):
        return declared
    cache = os.path.join(ROOT, "build", "CMakeCache.txt")
    if os.path.isfile(cache):
        for line in read(cache).splitlines():
            if line.startswith("CMAKE_COMMAND:INTERNAL="):
                exe = line.split("=", 1)[1].strip()
                if os.path.isfile(exe):
                    return exe
    fallback = mise_env("MMDM_CMAKE")
    return fallback if fallback and os.path.isfile(fallback) else None


class PinIsASeriesNotAPatchTest(unittest.TestCase):
    def test_the_pin_is_a_series_without_a_patch_number(self):
        self.assertRegex(pin.PIN_SERIES, r"^\d+\.\d+$",
                         "the pin must be a series (major.minor, no patch number; now = %r)" % pin.PIN_SERIES)

    def test_the_checker_can_report_the_pin_without_a_python(self):
        proc = run([sys.executable, os.path.join(TOOLS, "verify_python_pin.py"), "--print-pin"])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(proc.stdout.strip(), pin.PIN_SERIES)


class TheRunningInterpreterIsOfThePinnedSeriesTest(unittest.TestCase):
    def test_the_suite_runs_under_the_pinned_series(self):
        rc, lines = pin.check(exe=sys.executable)
        blob = "\n".join(lines)
        self.assertEqual(REAL_SERIES, pin.PIN_SERIES,
                         "this suite runs on %s (series %s) while the pin series is %s -- run the tests with mise run test"
                         " (or with any python.exe of the pinned series). %s"
                         % (REAL_VERSION, REAL_SERIES, pin.PIN_SERIES, blob))
        self.assertEqual(rc, 0, blob)
        self.assertIn(pin.PIN_SERIES, blob)
        self.assertIn(REAL_VERSION, blob,
                      "the report must print the full version of the actual interpreter truthfully (that is a fact, not a criterion)")
        self.assertIn(os.path.abspath(sys.executable), blob)


class FailingPathsTest(unittest.TestCase):
    def test_a_wrong_series_is_red_and_names_found_expected_and_path(self):
        rc, lines = pin.check(exe=sys.executable, expect=WRONG_SERIES)
        blob = "\n".join(lines)
        self.assertEqual(rc, 1, blob)
        self.assertIn(WRONG_SERIES, blob, "it must name the expected series")
        self.assertIn(REAL_VERSION, blob, "it must name the full version that was found (a fact)")
        self.assertIn("series " + REAL_SERIES, blob, "it must name the series that was found (the criterion side)")
        self.assertIn(os.path.abspath(sys.executable), blob, "it must name which path it came from")
        self.assertIn("[FAIL]", blob)

    def test_a_prefix_without_a_python_is_red_and_names_the_path(self):
        bogus = os.path.join(TMP, "no-such-prefix")
        shutil.rmtree(bogus, ignore_errors=True)
        rc, lines = pin.check(root=bogus)
        blob = "\n".join(lines)
        self.assertEqual(rc, 1, blob)
        self.assertIn(os.path.join(bogus, "python.exe").replace("\\", "/"), blob.replace("\\", "/"))
        self.assertIn(pin.PIN_SERIES, blob, "even when it cannot connect it has to say which series is pinned")
        self.assertIn("[FAIL]", blob)

    def test_no_prefix_at_all_is_red_not_silently_skipped(self):
        saved = os.environ.pop("MMDM_PYTHON_ROOT", None)
        try:
            rc, lines = pin.check()
        finally:
            if saved is not None:
                os.environ["MMDM_PYTHON_ROOT"] = saved
        blob = "\n".join(lines)
        self.assertEqual(rc, 1, blob)
        self.assertIn("MMDM_PYTHON_ROOT", blob)


class ConfigureStageGuardTest(unittest.TestCase):
    def setUp(self):
        os.makedirs(TMP, exist_ok=True)
        self.cmake = find_cmake()
        if not self.cmake:
            self.fail("cmake not found: none of the three paths ($MMDM_CMAKE, CMAKE_COMMAND in build/CMakeCache.txt,"
                      "the default in mise.toml) hit; this case has to run the real configure-time guard")

    def build_tree(self, name, pin_series):
        tree = os.path.join(TMP, name)
        shutil.rmtree(tree, ignore_errors=True)
        os.makedirs(os.path.join(tree, "cmake"))
        os.makedirs(os.path.join(tree, "tools"))
        shutil.copyfile(os.path.join(ROOT, "cmake", "mmdm_python.cmake"),
                        os.path.join(tree, "cmake", "mmdm_python.cmake"))
        checker = read(os.path.join(TOOLS, "verify_python_pin.py"))
        mutated = PIN_LINE.sub('PIN_SERIES = "%s"' % pin_series, checker, count=1)
        self.assertEqual(mutated != checker, pin_series != pin.PIN_SERIES,
                         "the change of PIN_SERIES itself has to be the expected one (whether it reached it, or it hit something else by mistake)")
        with open(os.path.join(tree, "tools", "verify_python_pin.py"), "w",
                  encoding="utf-8", newline="\n") as handle:
            handle.write(mutated)
        driver = os.path.join(tree, "probe.cmake")
        prefix = os.path.dirname(os.path.abspath(sys.executable))
        with open(driver, "w", encoding="utf-8", newline="\n") as handle:
            handle.write('set(MMDM_PYTHON_ROOT "%s")\n' % prefix.replace("\\", "/"))
            handle.write('include("%s")\n' % os.path.join(tree, "cmake", "mmdm_python.cmake")
                         .replace("\\", "/"))
            handle.write("mmdm_assert_python_pin()\n")
        return driver, prefix

    def test_a_wrong_series_makes_the_configure_stage_red_by_name(self):
        driver, prefix = self.build_tree("configure-red", WRONG_SERIES)
        proc = run([self.cmake, "-P", driver])
        blob = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0, "the pin was changed wrongly but configure stayed green:\n" + blob)
        squashed = squash(blob)
        self.assertIn(WRONG_SERIES, squashed, "the red of configure must name the expected series")
        self.assertIn(REAL_VERSION, squashed, "the red of configure must name the full version that was found")
        self.assertIn("series " + REAL_SERIES, squashed, "the red of configure must name the series that was found")
        self.assertIn(prefix.replace("\\", "/"), blob.replace("\\", "/"),
                      "the red of configure must name which path it came from")
        self.assertIn("嵌入的 CPython 没通过 pin 校验", blob)

    def test_the_same_guard_is_green_when_the_pin_is_right(self):
        driver, _prefix = self.build_tree("configure-green", pin.PIN_SERIES)
        proc = run([self.cmake, "-P", driver])
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("[OK] embedded CPython pin OK", blob)
        self.assertIn(REAL_VERSION, blob, "the green line must print the full version of the actual interpreter truthfully as well")

    def test_the_guard_refuses_to_run_without_a_prefix(self):
        driver, _prefix = self.build_tree("configure-noprefix", pin.PIN_SERIES)
        with open(driver, "w", encoding="utf-8", newline="\n") as handle:
            handle.write('include("%s")\n' % os.path.join(TMP, "configure-noprefix", "cmake",
                                                          "mmdm_python.cmake").replace("\\", "/"))
            handle.write("mmdm_assert_python_pin()\n")
        cleaned = dict(os.environ)
        cleaned.pop("MMDM_PYTHON_ROOT", None)
        proc = run([self.cmake, "-P", driver], env=cleaned)
        blob = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assertIn("找不到要校验的 CPython 前缀", blob)
        self.assertIn("MMDM_PYTHON_ROOT", blob)


class EntriesAndCmakeShareOneDisciplineTest(unittest.TestCase):
    def test_every_entry_point_calls_the_one_checker(self):
        for name in PIN_ENTRY_POINTS:
            text = read(os.path.join(MISE_TASKS, name))
            self.assertIn("pinned_python", text, "%s does not go through that one pin prerequisite" % name)
        cmake_text = read(os.path.join(ROOT, "cmake", "mmdm_python.cmake"))
        self.assertIn("verify_python_pin.py", cmake_text)
        self.assertIn("FATAL_ERROR", cmake_text)
        self.assertIn("mmdm_assert_python_pin", read(os.path.join(ROOT, "cmake", "mmdm_common.cmake")),
                      "the configure stage does not wire this assertion up")

    def test_the_default_prefix_is_declared_exactly_once(self):
        toml = read(MISE_TOML)
        self.assertRegex(toml, r"(?m)^MMDM_PYTHON_ROOT = ",
                         "there is no MMDM_PYTHON_ROOT declaration in the [env] of mise.toml")
        # mise 的 tools = true 让模板在工具解析之后求值：少了它只能看到启动前的环境，会解析到 PATH 里另一份同系列安装
        declared = re.search(r"(?m)^MMDM_PYTHON_ROOT = .*$", toml).group(0)
        self.assertIn("{{ tools.python.path }}", declared,
                      "the default prefix has to be derived from the python mise resolved, not written down: %s" % declared)
        self.assertIn("tools = true", declared,
                      "that template may only be evaluated after the tools are resolved: %s" % declared)
        self.assertNotRegex(declared, r"[A-Za-z]:[\\/]",
                            "the default prefix must not be a machine + user path of whoever committed it: %s" % declared)
        tools_dir = os.path.join(ROOT, "tools")
        literal = re.compile(r'^\s*MMDM_PYTHON_ROOT\s*=[^ ]', re.M)
        offenders = [name for name in os.listdir(tools_dir)
                     if name.endswith(".py")
                     and literal.search(read(os.path.join(tools_dir, name)))]
        self.assertEqual(offenders, [], "these places copied the default value and each of them will drift: %s" % offenders)

    def test_the_host_interpreter_is_of_the_pinned_series(self):
        spec = re.search(r'^python = "([^"]+)"', read(MISE_TOML), re.M)
        self.assertTrue(spec, "there is no python spec in the [tools] of mise.toml")
        self.assertEqual(pin.series_of(spec.group(1)), pin.PIN_SERIES,
                         "the task host interpreter is %s while the pin series is %s" % (spec.group(1), pin.PIN_SERIES))

    def test_the_pin_series_is_not_written_anywhere_else(self):
        offenders = [
            "mise-tasks/" + name for name in os.listdir(MISE_TASKS)
            if name.endswith(".py")
            and PIN_AS_A_LITERAL.search(read(os.path.join(MISE_TASKS, name)))] 
        for name in ("mmdm_python.cmake", "mmdm_common.cmake"):
            if PIN_AS_A_LITERAL.search(read(os.path.join(ROOT, "cmake", name))):
                offenders.append("cmake/" + name)
        self.assertEqual(offenders, [],
                         "the pin series may only appear in tools/verify_python_pin.py (the one source): %s" % offenders)


class NoMachinePythonPathTest(unittest.TestCase):

    def test_no_tracked_file_hardcodes_someones_python_install(self):
        tracked, read, skipped, hits = machine_python_path_hits()
        self.assertEqual(read + len(skipped), tracked,
                         "%d tracked files, but %d read + %d skipped -- a file falls through without"
                         " being scanned or named" % (tracked, read, len(skipped)))
        self.assertGreater(read, 500,
                           "only %d of %d tracked files were read; this criterion is looking at a"
                           " sliver of the tree, so a green verdict would mean nothing" % (read, tracked))
        self.assertEqual(
            hits, [],
            "the repo's python has one source (%s, declared once in the [env] of mise.toml, and resolved from"
            " mise's [tools] python). A hardcoded install of whoever committed a line is dead on every other"
            " machine -- or, worse, silently *working* on one of them. Read the prefix from %s instead of"
            " writing it down. Named exceptions: %s.\n%s"
            % (PYTHON_ROOT_ENV, PYTHON_ROOT_ENV, ", ".join(HARDCODE_EXCEPTIONS), format_hits(hits)))

    def test_the_named_exceptions_are_still_real_exceptions(self):
        for pattern in HARDCODE_EXCEPTIONS:
            files = [rel for rel in tracked_files() if fnmatch.fnmatch(rel, pattern)]
            self.assertTrue(files, "the named exception %s matches no tracked file any more: delete it"
                            % pattern)
            with_examples = []
            for rel in files:
                with open(os.path.join(ROOT, rel), "rb") as handle:
                    if MACHINE_PYTHON_PATH.search(handle.read()):
                        with_examples.append(rel)
            self.assertTrue(with_examples,
                            "%s carries no example of that path shape any more (%s): delete the exception"
                            % (pattern, files))


class BakedPythonHomeTest(unittest.TestCase):
    def test_the_embedded_interpreter_is_of_the_pinned_series(self):
        os.makedirs(TMP, exist_ok=True)
        script = os.path.join(TMP, "report_version.py")
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("import sys\n"
                         "print('EMBEDDED_VERSION', '%d.%d.%d' % sys.version_info[:3])\n"
                         "print('EMBEDDED_PREFIX', sys.prefix)\n")
        proc = run([MMDM, "-b", "--python", script])
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("EMBEDDED_PREFIX", blob)
        found = re.search(r"EMBEDDED_VERSION (\d+\.\d+(?:\.\d+)?)", blob)
        self.assertIsNotNone(found, "mmdm did not report the baked-in CPython version:\n" + blob)
        self.assertEqual(pin.series_of(found.group(1)), pin.PIN_SERIES,
                         "the CPython baked into mmdm is %s (series %s) while the pin series is %s:\n%s"
                         % (found.group(1), pin.series_of(found.group(1)), pin.PIN_SERIES, blob))


if __name__ == "__main__":
    unittest.main(verbosity=2)

