#!/usr/bin/env python3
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
import verify_qt  # noqa: E402 —— 钉死的 Qt 版本 / 目录名（假的 .dsh 照它造，不抄第二份）
BUILD_BAT = os.path.join(ROOT, "tools", "build.bat")
PIN_CHECK = os.path.join(ROOT, "tools", "verify_python_pin.py")
GUI_GUARD = os.path.join(ROOT, "tools", "gui_cache_guard.py")
PYTHON_PREFIX = os.path.dirname(os.path.abspath(sys.executable))
BUILD_OK_LINE = re.compile(r"\[OK\].*mmdm\.exe")
TMP = os.path.join(ROOT, "build", "test-tmp", "tools-build-bat")
CMD = os.environ.get("COMSPEC", "cmd.exe")


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="ascii", newline="\r\n") as handle:
        handle.write(text)


def make_fake_repo(name, build_rc="0", configure_rc="0", delete_exe_on_build=False,
                   stale_exe=True, build_exit_style=None, base=None):
    # base 只给「仓库外」的用例外用：祖先链碰不到真仓库的 .dsh 时，「自动候选里一个都没有」才测得到。
    repo = os.path.join(base or TMP, name)
    shutil.rmtree(repo, ignore_errors=True)
    os.makedirs(os.path.join(repo, "build"), exist_ok=True)
    os.makedirs(os.path.join(repo, "bin"), exist_ok=True)
    os.makedirs(os.path.join(repo, "tools"), exist_ok=True)
    shutil.copyfile(BUILD_BAT, os.path.join(repo, "tools", "build.bat"))
    shutil.copyfile(PIN_CHECK, os.path.join(repo, "tools", "verify_python_pin.py"))
    shutil.copyfile(GUI_GUARD, os.path.join(repo, "tools", "gui_cache_guard.py"))
    exe = os.path.join(repo, "build", "mmdm.exe")
    if stale_exe:
        with open(exe, "w", encoding="ascii") as handle:
            handle.write("stale exe from a previous build\n")

    exit_code = build_exit_style if build_exit_style is not None else build_rc
    lines = ["@echo off",
             'if "%1"=="--build" goto :fake_build',
             'if "%1"=="-S" goto :fake_configure',
             "exit /b 0",
             ":fake_build",
             "echo [fake cmake] build"]
    if delete_exe_on_build:
        lines.append('del /q "' + exe + '"')
    lines.append("exit /b " + exit_code)
    lines += [":fake_configure", "echo [fake cmake] configure",
              "echo [fake cmake] args=%*", "exit /b " + configure_rc]
    _write(os.path.join(repo, "bin", "cmake.bat"), "\n".join(lines) + "\n")
    for dummy in ("ninja.exe", "cl.exe"):
        _write(os.path.join(repo, "bin", dummy), "fake\n")
    _write(os.path.join(repo, "vcvars64.bat"),
           "@echo off\nset \"PATH=%~dp0bin;%PATH%\"\n")
    return repo


def break_pin_check(repo, series="3.13"):
    path = os.path.join(repo, "tools", "verify_python_pin.py")
    with open(path, "r", encoding="utf-8") as handle:
        text = handle.read()
    replaced = re.sub(r'^PIN_SERIES = "[^"]*"', 'PIN_SERIES = "%s"' % series, text,
                      count=1, flags=re.M)
    assert replaced != text, "没改到 PIN_SERIES"
    with open(path, "w", encoding="utf-8", newline=chr(10)) as handle:
        handle.write(replaced)
    return path


def run_build(repo, extra_env=None):
    env = dict(os.environ)
    # 这几个开关的结论由用例自己说了算：外面按文档推荐设着 MMDM_QT_ROOT / 跑在 MMDM_QT_AUTO=1 的 mise 任务里，
    # 都不许把用例的结论弄漂（None = 删掉）。$MMDM_DSH_ROOT 是测试专用注入，一样不能漏进来。
    env.pop("MMDM_QT_ROOT", None)
    env.pop("MMDM_GUI_OFF", None)
    env.pop("MMDM_QT_AUTO", None)
    env.pop("MMDM_DSH_ROOT", None)
    env["MMDM_VCVARS"] = os.path.join(repo, "vcvars64.bat")
    env["MMDM_CMAKE"] = os.path.join(repo, "bin", "cmake.bat")
    env["MMDM_NINJA"] = os.path.join(repo, "bin", "ninja.exe")
    env["MMDM_PYTHON_ROOT"] = PYTHON_PREFIX
    for key, value in (extra_env or {}).items():
        if value is None:
            env.pop(key, None)
        else:
            env[key] = value
    proc = subprocess.run([CMD, "/c", os.path.join("tools", "build.bat")], cwd=repo,
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=120, env=env)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


@unittest.skipUnless(os.name == "nt", "tools/build.bat 只在 Windows 上有意义")
class BuildBatExitCodeTest(unittest.TestCase):
    def test_build_failure_with_stale_exe_must_not_report_ok(self):
        rc, out = run_build(make_fake_repo("build-fail", build_rc="7"))
        self.assertNotEqual(rc, 0, "构建失败却返回 0 了：\n%s" % out)
        self.assertNotRegex(out, BUILD_OK_LINE, "构建失败却打印了构建成功那行 [OK] ...mmdm.exe：\n%s" % out)
        self.assertIn("[FAIL]", out)
        self.assertIn("rc=7", out, "失败信息里要带真实的 cmake 退出码")
        self.assertIn("[INFO] build", out, "configure 是成功的，应该真的走到 build 这一步")
        self.assertEqual(rc, 3, "build 失败应走 :build_failed（rc=3）")

    def test_negative_errorlevel_from_cmake_is_still_a_failure(self):
        rc, out = run_build(make_fake_repo("build-neg", build_exit_style="-1"))
        self.assertNotEqual(rc, 0, "rc=-1 被当成成功了：\n%s" % out)
        self.assertNotRegex(out, BUILD_OK_LINE, "构建失败却打印了构建成功那行 [OK] ...mmdm.exe")
        self.assertIn("rc=-1", out)

    def test_successful_build_still_reports_ok(self):
        rc, out = run_build(make_fake_repo("build-ok", build_rc="0"))
        self.assertEqual(rc, 0, out)
        self.assertRegex(out, BUILD_OK_LINE)
        self.assertNotIn("[FAIL]", out)

    def test_success_without_exe_is_a_failure(self):
        rc, out = run_build(make_fake_repo("no-exe", build_rc="0", delete_exe_on_build=True))
        self.assertNotEqual(rc, 0, out)
        self.assertNotRegex(out, BUILD_OK_LINE, "构建失败却打印了构建成功那行 [OK] ...mmdm.exe")
        self.assertEqual(rc, 4, "exe 不在应走 :no_exe（rc=4）")

    def test_configure_failure_never_reaches_the_build_step(self):
        rc, out = run_build(make_fake_repo("configure-fail", configure_rc="5"))
        self.assertNotEqual(rc, 0, out)
        self.assertNotRegex(out, BUILD_OK_LINE, "构建失败却打印了构建成功那行 [OK] ...mmdm.exe")
        self.assertIn("rc=5", out)
        self.assertEqual(rc, 2, "configure 失败应走 :configure_failed（rc=2）")
        self.assertNotIn("[INFO] build", out, "configure 就失败了，不该再去 build")

    def test_a_prefix_without_python_is_red_before_configure(self):
        empty = os.path.join(TMP, "no-python-here")
        shutil.rmtree(empty, ignore_errors=True)
        os.makedirs(empty)
        rc, out = run_build(make_fake_repo("py-pin-missing"), extra_env={"MMDM_PYTHON_ROOT": empty})
        self.assertNotEqual(rc, 0, out)
        self.assertNotRegex(out, BUILD_OK_LINE, "构建失败却打印了构建成功那行 [OK] ...mmdm.exe")
        self.assertIn("[FAIL]", out)
        self.assertIn(os.path.join(empty, "python.exe"), out)
        self.assertEqual(rc, 5, "python 不在应走 :no_python（rc=5）")
        self.assertNotIn("[INFO] configure", out, "pin 没过就不该去 configure")

    def test_a_python_that_cannot_run_is_red_by_name(self):
        broken = os.path.join(TMP, "broken-python")
        shutil.rmtree(broken, ignore_errors=True)
        os.makedirs(broken)
        with open(os.path.join(broken, "python.exe"), "w", encoding="ascii") as handle:
            handle.write("this is not an interpreter")
        rc, out = run_build(make_fake_repo("py-pin-broken"), extra_env={"MMDM_PYTHON_ROOT": broken})
        self.assertNotEqual(rc, 0, out)
        self.assertNotRegex(out, BUILD_OK_LINE, "构建失败却打印了构建成功那行 [OK] ...mmdm.exe")
        self.assertEqual(rc, 6, "pin 失败应走 :python_pin_failed（rc=6）")
        self.assertIn("python.exe", out)
        self.assertIn("pin check failed (rc=", out, "构建脚本要把校验器的 rc 带出来")
        self.assertIn("not of the pinned series", out, "判词要点名「这不属于 pin 的系列」")
        self.assertNotIn("[INFO] configure", out)

    def test_a_wrong_pin_series_is_red_by_name(self):
        repo = make_fake_repo("py-pin-version")
        break_pin_check(repo)
        rc, out = run_build(repo)
        self.assertNotEqual(rc, 0, out)
        self.assertEqual(rc, 6, "系列不符应走 :python_pin_failed（rc=6）")
        self.assertIn("3.13", out, "要点名期望的系列")
        self.assertIn("%d.%d.%d" % sys.version_info[:3], out, "要点名找到的版本")
        self.assertNotIn("[INFO] configure", out, "pin 没过就不该去 configure")
        self.assertNotRegex(out, BUILD_OK_LINE)

    def test_the_script_checks_the_exe_after_a_successful_build(self):
        rc, out = run_build(make_fake_repo("no-exe-2", build_rc="0", stale_exe=False))
        self.assertNotEqual(rc, 0, out)
        self.assertNotRegex(out, BUILD_OK_LINE, "构建失败却打印了构建成功那行 [OK] ...mmdm.exe")


#: 假构建目录里「上一次配置带 Qt」的样子：缓存里那两条真记号（MMDM_QT_ROOT 空串时第二条还在）。
QT_IN_CACHE = "D:/fake-qt/6.11.2/msvc2022_64"


def write_cache(repo, entries):
    """在假构建目录里写一份 CMakeCache.txt（真格式：KEY:TYPE=VALUE）。"""
    path = os.path.join(repo, "build", "CMakeCache.txt")
    with open(path, "w", encoding="utf-8", newline="\r\n") as handle:
        handle.write("//上一次 configure 写下的缓存\n" + "\n".join(entries) + "\n")
    return path


def cache_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


@unittest.skipUnless(os.name == "nt", "tools/build.bat 只在 Windows 上有意义")
class BuildDirGuiSwitchTest(unittest.TestCase):
    """构建目录里 GUI 是开的、而这次没有 MMDM_QT_ROOT ⇒ 拒绝，不许静默把它关掉。

    静默重配的代价：mmdm_gui 不再是本次构建图的 target，而上一枚 mmdm_gui.exe 留在原地 ——
    谁跑那枚 exe，判的就是树外的代码。rc=7 只有「拒绝」那条路能产生，所以它同时钉住了判词。
    """

    def test_a_gui_configured_build_dir_is_refused_by_name(self):
        repo = make_fake_repo("gui-on")
        cache = write_cache(repo, ["MMDM_QT_ROOT:PATH=" + QT_IN_CACHE,
                                   "Qt6_DIR:PATH=" + QT_IN_CACHE + "/lib/cmake/Qt6"])
        before = cache_bytes(cache)
        rc, out = run_build(repo)
        self.assertEqual(rc, 7, "构建目录里 GUI 是开的、这次又没给 MMDM_QT_ROOT，必须拒绝：\n%s" % out)
        self.assertIn("[FAIL]", out)
        self.assertIn("CMakeCache.txt", out, "判词要点名它判的是哪份缓存")
        self.assertIn("MMDM_QT_ROOT", out)
        self.assertIn("MMDM_GUI_OFF", out, "判词要给出「显式声明关掉」那条出路")
        self.assertEqual(cache_bytes(cache), before, "拒绝时缓存一个字节都不许改")
        self.assertNotIn("[INFO] configure", out, "拒绝了就不该再 configure")
        self.assertNotIn("[fake cmake] configure", out)
        self.assertNotRegex(out, BUILD_OK_LINE)

    def test_the_qt_marker_that_survives_an_empty_knob_is_enough(self):
        # 事故之后的形状：空串 -D 把 MMDM_QT_ROOT:PATH 清成空，而 Qt6*_DIR 还在（本机实测过）。
        repo = make_fake_repo("gui-on-empty-knob")
        cache = write_cache(repo, ["MMDM_QT_ROOT:PATH=",
                                   "Qt6Core_DIR:PATH=" + QT_IN_CACHE + "/lib/cmake/Qt6Core"])
        before = cache_bytes(cache)
        rc, out = run_build(repo)
        self.assertEqual(rc, 7, out)
        self.assertIn("Qt6Core_DIR", out, "判词要点名缓存里真正的那条记号")
        self.assertEqual(cache_bytes(cache), before, "拒绝时缓存一个字节都不许改")
        self.assertNotIn("[INFO] configure", out)
        self.assertNotRegex(out, BUILD_OK_LINE)

    def test_giving_the_qt_root_back_lets_the_build_go_on(self):
        repo = make_fake_repo("gui-on-qt-given")
        write_cache(repo, ["MMDM_QT_ROOT:PATH=" + QT_IN_CACHE])
        rc, out = run_build(repo, extra_env={"MMDM_QT_ROOT": QT_IN_CACHE})
        self.assertEqual(rc, 0, out)
        self.assertIn("[fake cmake] configure", out, "给了 MMDM_QT_ROOT 就该照常 configure")
        self.assertRegex(out, BUILD_OK_LINE)
        self.assertNotIn("[FAIL]", out)

    def test_declaring_the_gui_off_lets_the_build_go_on(self):
        repo = make_fake_repo("gui-on-declared-off")
        write_cache(repo, ["MMDM_QT_ROOT:PATH=" + QT_IN_CACHE])
        rc, out = run_build(repo, extra_env={"MMDM_GUI_OFF": "1"})
        self.assertEqual(rc, 0, out)
        self.assertIn("[fake cmake] configure", out, "显式声明要关 GUI 就该照常 configure")
        self.assertRegex(out, BUILD_OK_LINE)
        self.assertNotIn("[FAIL]", out)

    def test_a_build_dir_that_never_had_a_gui_builds_as_usual(self):
        # 没有 GUI 的构建是合法的：上一次就是 GUI OFF 的缓存里只有一条空的开关（外加别的条目）。
        repo = make_fake_repo("gui-off")
        write_cache(repo, ["MMDM_QT_ROOT:PATH=", "NANOEM_ENABLE_QT:BOOL=OFF"])
        rc, out = run_build(repo)
        self.assertEqual(rc, 0, out)
        self.assertIn("[fake cmake] configure", out)
        self.assertRegex(out, BUILD_OK_LINE)
        self.assertNotIn("[FAIL]", out)


#: 自动候选那条路要用**真的**实现（tools/verify_qt.py -> tools/dsh_root.py -> tools/hashing.py）：
#: 假仓库里只造 .dsh 的位置，候选顺序本身不许在这里再写一遍。
AUTO_IMPLEMENTATION = ("verify_qt.py", "dsh_root.py", "hashing.py")


def copy_auto_implementation(repo):
    for name in AUTO_IMPLEMENTATION:
        shutil.copyfile(os.path.join(TOOLS, name), os.path.join(repo, "tools", name))


def make_qt_root(repo, base=None):
    """造一个「自动候选认得出来」的 Qt 安装根：口径是 <根>\bin 是目录（与 verify_qt 一致）。"""
    root = os.path.join(base or repo, ".dsh", "qt", verify_qt.QT_VERSION, verify_qt.QT_DIR_NAME)
    os.makedirs(os.path.join(root, "bin"), exist_ok=True)
    return root.replace("\\", "/")


def write_stub_resolver(repo, text):
    """把假仓库里那份自动候选实现换掉：tools 树不自洽时必须响亮，不许退化成「没有 GUI 的成功构建」。"""
    with open(os.path.join(repo, "tools", "verify_qt.py"), "w", encoding="utf-8",
              newline="\n") as handle:
        handle.write(text)


@unittest.skipUnless(os.name == "nt", "tools/build.bat 只在 Windows 上有意义")
class BuildBatAutoQtTest(unittest.TestCase):
    """MMDM_QT_AUTO=1：没人显式给 MMDM_QT_ROOT 时按 .dsh 的候选顺序自找，并打印找到的是哪一份。

    它服务的是「新工作树里没有 .dsh（被 gitignore），Qt 全机只有主检出那一份」——省掉每个工作树都
    export 一遍 MMDM_QT_ROOT 那一步。显式指定与 MMDM_GUI_OFF=1 仍然优先；**一个候选都没有** = 这次没有
    GUI（rc=0：干净克隆没装 Qt 算绿）；但**解析器自己不在 / 坏了** = 拒绝（rc=9），因为那说明 tools 树
    不自洽，而「悄悄给你一个没有 GUI 的 exe」正是这个开关要防的事。
    """

    def test_the_knob_takes_the_qt_the_addressing_finds(self):
        repo = make_fake_repo("auto-found")
        copy_auto_implementation(repo)
        want = make_qt_root(repo)
        rc, out = run_build(repo, extra_env={"MMDM_QT_AUTO": "1"})
        self.assertEqual(rc, 0, out)
        self.assertIn("[INFO] MMDM_QT_AUTO=1: Qt found automatically = %s" % want, out,
                      "找到的 Qt 必须点名（假仓库自己那份 .dsh 排在第一自动候选）")
        self.assertIn('-DMMDM_QT_ROOT="%s"' % want, out,
                      "找到的根要真的走到给 cmake 的 configure 参数上")

    def test_without_a_candidate_the_build_stays_green_without_a_gui(self):
        # 仓库外：祖先链碰不到真仓库的 .dsh，于是「自动候选里一个都没有」这条路才有分辨力。
        base = os.path.join(os.environ.get("TEMP") or TMP, "mmdm-buildbat-auto")
        repo = make_fake_repo("nowhere", base=base)
        copy_auto_implementation(repo)
        rc, out = run_build(repo, extra_env={"MMDM_QT_AUTO": "1"})
        self.assertEqual(rc, 0, out)
        self.assertNotIn("[FAIL]", out, "自动候选里没有 Qt 不算失败：没有 GUI 的构建是合法的")
        self.assertIn("no automatic candidate holds a Qt install", out)
        self.assertIn("[fake cmake] configure", out, "没有 Qt 只该让 GUI 缺席，不该拦住 configure")
        self.assertRegex(out, BUILD_OK_LINE)

    def test_an_explicit_root_wins_over_the_knob(self):
        repo = make_fake_repo("auto-explicit")
        copy_auto_implementation(repo)
        make_qt_root(repo)
        rc, out = run_build(repo, extra_env={"MMDM_QT_AUTO": "1", "MMDM_QT_ROOT": QT_IN_CACHE})
        self.assertEqual(rc, 0, out)
        self.assertNotIn("Qt found automatically", out, "显式给的根是权威，自找那条路不该跑")
        self.assertIn('-DMMDM_QT_ROOT="%s"' % QT_IN_CACHE, out)

    def test_declaring_no_gui_wins_over_the_knob(self):
        repo = make_fake_repo("auto-gui-off")
        copy_auto_implementation(repo)
        make_qt_root(repo)
        rc, out = run_build(repo, extra_env={"MMDM_QT_AUTO": "1", "MMDM_GUI_OFF": "1"})
        self.assertEqual(rc, 0, out)
        self.assertNotIn("Qt found automatically", out,
                         "MMDM_GUI_OFF=1 就是声明这次要没有 GUI，自找那条路不该跑")
        self.assertIn('[fake cmake] args=', out)
        self.assertIn('-DMMDM_QT_ROOT=""', out, "声明关掉 GUI 时透传给 cmake 的是空串")

    def test_a_resolver_that_fails_is_refused_by_name(self):
        repo = make_fake_repo("auto-resolver-rc2")
        write_stub_resolver(repo, "import sys\nsys.stderr.write('old tools tree\\n')\nsys.exit(2)\n")
        rc, out = run_build(repo, extra_env={"MMDM_QT_AUTO": "1"})
        self.assertEqual(rc, 9, "解析器自己坏了必须拒绝，而不是悄悄产出一个没有 GUI 的 exe：\n" + out)
        self.assertIn("[FAIL]", out)
        self.assertIn("rc=2", out, "要把解析器的退出码带出来")
        self.assertIn(os.path.join("tools", "verify_qt.py"), out)
        self.assertNotIn("[INFO] configure", out, "拒绝了就不该 configure")

    def test_a_resolver_that_prints_nothing_is_refused_by_name(self):
        repo = make_fake_repo("auto-resolver-empty")
        write_stub_resolver(repo, "import sys\nsys.exit(0)\n")
        rc, out = run_build(repo, extra_env={"MMDM_QT_AUTO": "1"})
        self.assertEqual(rc, 9, out)
        self.assertIn("printed no path", out, "退出码 0 却一个字符都没打，要单独点名这一种")
        self.assertNotIn("[INFO] configure", out)

    def test_a_missing_resolver_is_refused_by_name(self):
        repo = make_fake_repo("auto-resolver-missing")
        rc, out = run_build(repo, extra_env={"MMDM_QT_AUTO": "1"})
        self.assertEqual(rc, 9, out)
        self.assertIn("resolver is missing", out)
        self.assertIn("refusing to guess", out, "判词要把两条出路都给出来")
        self.assertNotIn("[INFO] configure", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
