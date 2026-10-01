#!/usr/bin/env python3
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import verify_python_pin as pin  # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
TMP = os.path.join(ROOT, "build", "test-tmp", "python-pin")
PIN_LINE = re.compile(r'^PIN_VERSION = "[^"]*"', re.M)
REAL_VERSION = "%d.%d.%d" % sys.version_info[:3]


def read(path):
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        return handle.read()


def run(argv, **kwargs):
    return subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=300, **kwargs)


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
    bat = os.path.join(TOOLS, "build.bat")
    if os.path.isfile(bat):
        found = re.search(r'set "MMDM_CMAKE=([^"]+)"', read(bat))
        if found and os.path.isfile(found.group(1)):
            return found.group(1)
    return None


def bat_python_default(name):
    found = re.search(r'if not defined MMDM_PYTHON_ROOT set "MMDM_PYTHON_ROOT=([^"]+)"',
                      read(os.path.join(TOOLS, name)))
    return found.group(1) if found else None


class PinIsASingleExplicitVersionTest(unittest.TestCase):
    def test_the_pin_is_an_exact_version_with_a_patch_number(self):
        self.assertRegex(pin.PIN_VERSION, r"^\d+\.\d+\.\d+$",
                         "pin 必须显式到 patch 号（现在 = %r）" % pin.PIN_VERSION)

    def test_the_checker_can_report_the_pin_without_a_python(self):
        proc = run([sys.executable, os.path.join(TOOLS, "verify_python_pin.py"), "--print-pin"])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(proc.stdout.strip(), pin.PIN_VERSION)


class TheRunningInterpreterIsThePinnedOneTest(unittest.TestCase):
    def test_the_suite_runs_under_the_pinned_interpreter(self):
        rc, lines = pin.check(exe=sys.executable)
        blob = "\n".join(lines)
        self.assertEqual(REAL_VERSION, pin.PIN_VERSION,
                         "本套件跑在 %s 上，而 pin 的是 %s —— 请用 tools\\test.bat（或 pin 的 python.exe）"
                         "跑测试。%s" % (REAL_VERSION, pin.PIN_VERSION, blob))
        self.assertEqual(rc, 0, blob)
        self.assertIn(pin.PIN_VERSION, blob)
        self.assertIn(os.path.abspath(sys.executable), blob)


class FailingPathsTest(unittest.TestCase):
    def test_a_wrong_expectation_is_red_and_names_found_expected_and_path(self):
        rc, lines = pin.check(exe=sys.executable, expect="0.0.0")
        blob = "\n".join(lines)
        self.assertEqual(rc, 1, blob)
        self.assertIn("0.0.0", blob, "要点名**期望**的版本")
        self.assertIn(REAL_VERSION, blob, "要点名**找到**的版本")
        self.assertIn(os.path.abspath(sys.executable), blob, "要点名**从哪个路径来的**")
        self.assertIn("[FAIL]", blob)

    def test_a_prefix_without_a_python_is_red_and_names_the_path(self):
        bogus = os.path.join(TMP, "no-such-prefix")
        shutil.rmtree(bogus, ignore_errors=True)
        rc, lines = pin.check(root=bogus)
        blob = "\n".join(lines)
        self.assertEqual(rc, 1, blob)
        self.assertIn(os.path.join(bogus, "python.exe").replace("\\", "/"), blob.replace("\\", "/"))
        self.assertIn(pin.PIN_VERSION, blob, "连不上的时候也要说明 pin 的是哪个版本")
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
            self.fail("找不到 cmake：$MMDM_CMAKE、build/CMakeCache.txt 的 CMAKE_COMMAND、"
                      "tools/build.bat 的默认值三条路都没命中；本用例要跑真的 configure 期守卫")

    def build_tree(self, name, pin_version):
        tree = os.path.join(TMP, name)
        shutil.rmtree(tree, ignore_errors=True)
        os.makedirs(os.path.join(tree, "cmake"))
        os.makedirs(os.path.join(tree, "tools"))
        shutil.copyfile(os.path.join(ROOT, "cmake", "mmdm_python.cmake"),
                        os.path.join(tree, "cmake", "mmdm_python.cmake"))
        checker = read(os.path.join(TOOLS, "verify_python_pin.py"))
        mutated = PIN_LINE.sub('PIN_VERSION = "%s"' % pin_version, checker, count=1)
        self.assertEqual(mutated != checker, pin_version != pin.PIN_VERSION,
                         "改 PIN_VERSION 这件事本身要和期望一致（改没改到、或误改了别处）")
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

    def test_a_wrong_pin_makes_the_configure_stage_red_by_name(self):
        driver, prefix = self.build_tree("configure-red", "0.0.0")
        proc = run([self.cmake, "-P", driver])
        blob = proc.stdout + proc.stderr
        self.assertNotEqual(proc.returncode, 0, "pin 改错了 configure 却绿了：\n" + blob)
        self.assertIn("0.0.0", blob, "configure 的红要**点名期望的版本**")
        self.assertIn(REAL_VERSION, blob, "configure 的红要**点名找到的版本**")
        self.assertIn(prefix.replace("\\", "/"), blob.replace("\\", "/"),
                      "configure 的红要**点名从哪个路径来的**")
        self.assertIn("嵌入的 CPython 没通过 pin 校验", blob)

    def test_the_same_guard_is_green_when_the_pin_is_right(self):
        driver, _prefix = self.build_tree("configure-green", pin.PIN_VERSION)
        proc = run([self.cmake, "-P", driver])
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("[OK] embedded CPython pin OK", blob)

    def test_the_guard_refuses_to_run_without_a_prefix(self):
        driver, _prefix = self.build_tree("configure-noprefix", pin.PIN_VERSION)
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


class BatAndCmakeShareOneDisciplineTest(unittest.TestCase):
    BATS = ("build.bat", "test.bat", "fetch_vendor_refs.bat")

    def test_every_link_calls_the_one_checker(self):
        for name in self.BATS:
            text = read(os.path.join(TOOLS, name))
            self.assertIn("verify_python_pin.py", text, "%s 没有调用 pin 校验器" % name)
            self.assertIn("PYTHON_PIN_CHECK", text, "%s 没有把校验器当一步来判" % name)
            self.assertIn("python_pin_failed", text, "%s 没有 pin 失败的去处" % name)
        cmake_text = read(os.path.join(ROOT, "cmake", "mmdm_python.cmake"))
        self.assertIn("verify_python_pin.py", cmake_text)
        self.assertIn("FATAL_ERROR", cmake_text)
        self.assertIn("mmdm_assert_python_pin", read(os.path.join(ROOT, "cmake", "mmdm_common.cmake")),
                      "configure 阶段没有接上这条断言")

    def test_the_three_bats_agree_on_the_default_prefix(self):
        defaults = {name: bat_python_default(name) for name in self.BATS}
        for name, value in defaults.items():
            self.assertTrue(value, "%s 里找不到 MMDM_PYTHON_ROOT 的默认值" % name)
        self.assertEqual(len(set(defaults.values())), 1,
                         "三条链路对同一个前缀给了不同的默认值，迟早漂开：%r" % defaults)

    def test_the_pin_is_not_written_anywhere_else(self):
        offenders = []
        for name in self.BATS:
            if pin.PIN_VERSION in read(os.path.join(TOOLS, name)):
                offenders.append(name)
        for name in ("mmdm_python.cmake", "mmdm_common.cmake"):
            if pin.PIN_VERSION in read(os.path.join(ROOT, "cmake", name)):
                offenders.append("cmake/" + name)
        self.assertEqual(offenders, [],
                         "pin 的版本号只许出现在 tools/verify_python_pin.py（唯一来源）：%s" % offenders)


class BakedPythonHomeTest(unittest.TestCase):
    def test_the_embedded_interpreter_reports_the_pinned_version(self):
        os.makedirs(TMP, exist_ok=True)
        script = os.path.join(TMP, "report_version.py")
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("import sys\n"
                         "print('EMBEDDED_VERSION', '%d.%d.%d' % sys.version_info[:3])\n"
                         "print('EMBEDDED_PREFIX', sys.prefix)\n")
        proc = run([MMDM, "-b", "--python", script])
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("EMBEDDED_VERSION %s" % pin.PIN_VERSION, blob,
                      "mmdm 里烘进去的 CPython 不是 pin 的那个版本：\n" + blob)
        self.assertIn("EMBEDDED_PREFIX", blob)


if __name__ == "__main__":
    unittest.main(verbosity=2)
