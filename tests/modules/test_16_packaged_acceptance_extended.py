#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起真窗口，需要窗口冷启动预算。
import ast
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
TOOLS = os.path.join(ROOT, "tools")
for _path in (TESTS, ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from tools.package_docs import skill_doc                     # noqa: E402
from tools.portable import check_portable                # noqa: E402
from tools.runtime import deploy_qt                     # noqa: E402
from tools.portable import portable_common as common     # noqa: E402
import portable_support as support   # noqa: E402
from gui_shell_support import machine_has_a_display  # noqa: E402
from door_support import door        # noqa: E402
import operator_call_support  # noqa: E402
from control_port_support import a_run_request, ask_the_wire   # noqa: E402
import window_face_support as face  # noqa: E402


def package_parts(testcase):
    return support.package_once(testcase)


def copy_stage(stage):
    tmp = tempfile.mkdtemp(prefix="t15-copy-")
    copy = os.path.join(tmp, os.path.basename(os.path.abspath(stage)))
    shutil.copytree(stage, copy)
    return tmp, copy


class ThePurifiedEnvironmentIsRealTest(unittest.TestCase):

    def test_the_tree_the_port_arm_runs_is_a_copy_and_the_package_is_untouched(self):
        _zip, stage, _blob = package_parts(self)
        tmp = tempfile.mkdtemp(prefix="t15-copycheck-")
        try:
            work = os.path.join(tmp, "work")
            before = sorted(common.walk_files(stage))
            copy = check_portable.copy_package_outside(stage, work)
            with check_portable.PackagedPort(copy, work) as session:
                self.assertIsInstance(session.port, int)
            after = sorted(common.walk_files(stage))
            self.assertEqual(after, before,
                             "the port family may not leave a single file in the package (%d before, %d after)"
                             % (len(before), len(after)))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class TheWindowPathRunsUnderTheOneSyntaxTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        _zip, cls.stage, _blob = package_parts(cls)

    def test_an_argument_before_the_dash_dash_is_refused_by_the_packaged_binary(self):
        root = os.path.abspath(self.stage)
        work, tried = common.work_dir_outside(common.REPO_ROOT, root)
        self.assertIsNotNone(work, "cannot build a working directory outside the package: %s" % "; ".join(tried))
        try:
            rc, blob = check_portable.run_window_script(
                root, operator_call_support.prelude().splitlines() + ["call('state')"], cwd=work,
                arguments=[check_portable.WINDOW_PATH_STRAY_ARGUMENT])
        finally:
            shutil.rmtree(work, ignore_errors=True)
        self.assertEqual(rc, 2, "a word before -- was accepted: \n%s" % blob)
        self.assertIn(check_portable.WINDOW_PATH_STRAY_ARGUMENT, blob,
                      "the refusal does not name the word it does not know: \n%s" % blob)


class ThePackagedCatalogDrivesTheWindowTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        _zip, cls.stage, _blob = package_parts(cls)

    def test_the_catalog_is_in_the_package_byte_for_byte(self):
        staged = os.path.join(self.stage, common.I18N_CATALOG_REL.replace("/", os.sep))
        self.assertTrue(os.path.isfile(staged), "the package has no %s" % common.I18N_CATALOG_REL)
        source = os.path.join(ROOT, common.I18N_CATALOG_REL.replace("/", os.sep))
        self.assertEqual(common.sha256_file(staged), common.sha256_file(source),
                         "the copy in the package is not the same bytes as the copy in the repository")

class TheControlPortIsUsableInTheCleanRoomTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        _zip, cls.stage, _blob = package_parts(cls)

    def test_the_reported_port_is_the_one_the_wire_really_answers_on(self):
        root = os.path.abspath(self.stage)
        work, tried = common.work_dir_outside(common.REPO_ROOT, root)
        self.assertIsNotNone(work, "cannot build a working directory outside the package: %s" % "; ".join(tried))
        try:
            copy = check_portable.copy_package_outside(root, work)
            with check_portable.PackagedPort(copy, work) as session:
                line = session.stdout_line or {}
                published = session.port_file or {}
                answer = ask_the_wire(session.port, a_run_request("result['in_the_package'] = True\n"))
        finally:
            shutil.rmtree(work, ignore_errors=True)
        wanted = str(line.get("port"))
        self.assertEqual(str(published.get("port")), wanted,
                         "the number in the port file is not the same as the one on that line")
        self.assertEqual(answer.get("status"), "ok",
                         "the port that line reports does not answer a run: %r" % (answer,))
        self.assertEqual(answer.get("result"), {"in_the_package": True},
                         "the answer came back from a session this criterion did not drive: %r" % (answer,))


class TheCounterProofSetTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        _zip, cls.stage, _blob = package_parts(cls)

    def assert_red_then_green(self, mutate, needles, check):
        tmp, copy = copy_stage(self.stage)
        try:
            mutate(copy)
            rc, lines = check(copy)
            blob = "\n".join(lines)
            self.assertEqual(rc, 2, "the counter-evidence has to be red: %s\n%s" % (needles, blob))
            for needle in needles:
                self.assertIn(needle, blob, "the red line has to name %r:\n%s" % (needle, blob))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        rc, lines = check(self.stage)
        self.assertEqual(rc, 0, "the unmodified package has to turn green:\n%s" % "\n".join(lines))

    def test_proof_2_deleting_the_packaged_catalog_names_it(self):
        self.assert_red_then_green(
            lambda tree: os.remove(os.path.join(
                tree, common.I18N_CATALOG_REL.replace("/", os.sep))),
            [common.I18N_CATALOG_REL],
            lambda tree: check_portable.check_catalog_keys(tree, language="en"))

# 截图算子要真窗口（离屏是无头空壳，按缺窗口具名拒绝），所以只注入本平台那个 QPA 插件。

SYSTEM_PATH = common.purified_env()["PATH"]
QT_PLATFORM_ENV = "QT_QPA_PLATFORM"
SHIM_TIMEOUT = 900
MCP_SHIM = "mmdm-mcp"
MCP_SHIM_PS1 = "mmdm-mcp.ps1"
SHIM_SOURCE = os.path.join(ROOT, "mcp", MCP_SHIM)
#: 跑包内脚本的那个东西：Windows 是 python/ 里那份 embeddable 解释器；本平台的包不带第二个解释器，
#: 走 exe 自己的 python 子命令。
PACKAGED_PYTHON = "python/python.exe" if common.IS_WINDOWS else common.CLI_PACKAGE_NAME
AGENT_FILES = (tuple("%s/%s" % (common.MCP_DIR, name) for name in common.MCP_FILES)
               + (PACKAGED_PYTHON,))

NATIVE_PATH_SHAPE = r"C:\Windows\system32;C:\Windows"


def bash_candidates():
    found = [shutil.which("bash")]
    git = shutil.which("git")
    if git:
        root = os.path.dirname(os.path.dirname(os.path.abspath(git)))
        found += [os.path.join(root, "bin", "bash.exe"), os.path.join(root, "usr", "bin", "bash.exe")]
    return [path for path in found if path and os.path.isfile(path)]


def reads_this_path(launcher, path):
    try:
        proc = subprocess.run([launcher, "-c", 'test -f "$1"', "_", path],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return False
    return proc.returncode == 0


# Windows 上 PATH 里先撞到的 bash 常常是 WSL 的启动器：它看不见 C:\... 这样的路径，拿它跑这份 shim 只会得到
# 一句 No such file or directory。这份判据要的是能把包按它自己的路径读出来的 shell，不是名叫 bash 的任何东西。
BASH_CANDIDATES = bash_candidates()
BASH = next((candidate for candidate in BASH_CANDIDATES if reads_this_path(candidate, SHIM_SOURCE)), None)
POWERSHELL = shutil.which("powershell")


def normalized_path(text):
    shown = str(text).replace("\\", "/")
    if shown.startswith("/") and len(shown) > 2 and shown[2] == "/":
        shown = shown[1] + ":" + shown[2:]
    return os.path.normcase(shown).rstrip("/")


def tried_locations(text):
    marker = "(tried: "
    start = str(text).find(marker)
    if start < 0:
        return None
    end = str(text).find(")", start)
    if end < 0:
        return None
    return [item.strip() for item in str(text)[start + len(marker):end].split(",")]


def shim_env(extra=None):
    env = common.purified_env(extra)
    env["PATH"] = SYSTEM_PATH
    # 真窗口那一跑要这台机器的显示会话：它不是构建树的一部分，净化时按名字放行。
    env.update(support.display_env())
    return env


def no_shell_reason(shim, tried):
    named = ", ".join(entry for entry in tried if entry) or "nothing on PATH"
    return ("this machine has no shell that can read the %s shim at its own path (tried: %s): the shim is in the"
            " package, but nothing here can drive it" % (shim, named))


def _run_shim(tree, shim, launcher, argv, work, data_dir=None, stdin=None, extra=None, tried=()):
    script = os.path.join(os.path.abspath(tree), common.MCP_DIR, shim)
    if not os.path.isfile(script):
        raise AssertionError("[FAIL] the package has no %s/%s -- that is the agent front end this criterion "
                             "drives (tried: %s)" % (common.MCP_DIR, shim, script))
    if not launcher:
        raise unittest.SkipTest(no_shell_reason(shim, tried))
    env = shim_env(extra)
    if data_dir:
        env["MMDM_DATA_DIR"] = os.path.abspath(data_dir)
    try:
        return subprocess.run(launcher + [script] + list(argv), input=stdin, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, env=env, cwd=work)
    except (OSError, subprocess.SubprocessError) as exc:
        raise AssertionError("[FAIL] cannot run the %s shim %s: %s" % (shim, script, exc))


def run_bash_shim(tree, argv, work, data_dir=None, stdin=None, extra=None):
    return _run_shim(tree, MCP_SHIM, [BASH] if BASH else None, argv, work, data_dir, stdin, extra,
                     tried=BASH_CANDIDATES)


def run_ps_shim(tree, argv, work, data_dir=None, stdin=None, extra=None):
    launcher = [POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File"] if POWERSHELL else None
    return _run_shim(tree, MCP_SHIM_PS1, launcher, argv, work, data_dir, stdin, extra, tried=[POWERSHELL])


def run_bash_shim_under(tree, argv, work, shape, data_dir=None, stdin=None):
    #   shim 得看见调用者那种拼法的 PATH 本身：所以源进来跑，起一个 bash 子进程会先把原生拼法转写一遍。
    script = os.path.join(os.path.abspath(tree), common.MCP_DIR, MCP_SHIM)
    if not os.path.isfile(script):
        raise AssertionError("[FAIL] the package has no %s/%s -- that is the agent front end this criterion "
                             "drives (tried: %s)" % (common.MCP_DIR, MCP_SHIM, script))
    if not BASH:
        raise unittest.SkipTest(no_shell_reason(MCP_SHIM, BASH_CANDIDATES))
    env = shim_env()
    env["PATH"] = shape
    if data_dir:
        env["MMDM_DATA_DIR"] = os.path.abspath(data_dir)
    try:
        return subprocess.run([BASH, "-c", 'PATH="%s"; export PATH; . "%s" %s' % (shape, script, " ".join(argv))],
                              input=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=work)
    except (OSError, subprocess.SubprocessError) as exc:
        raise AssertionError("[FAIL] cannot run the %s shim %s: %s" % (MCP_SHIM, script, exc))


def path_shapes():
    if common.IS_WINDOWS:
        return [NATIVE_PATH_SHAPE, common.PURIFIED_PATH]
    return [common.PURIFIED_PATH]


def shim_json(proc):
    body = proc.stdout[:-1] if proc.stdout.endswith(b"\x00") else proc.stdout
    return json.loads(body.decode("utf-8"))


def literal_text(text):
    return ast.literal_eval(str(text).strip())


def png_size(path):
    with open(path, "rb") as handle:
        head = handle.read(24)
    if head[:8] != bytes([137, 80, 78, 71, 13, 10, 26, 10]) or head[12:16] != b"IHDR":
        raise AssertionError("%s is not a PNG (first bytes: %r)" % (path, head[:16]))
    return struct.unpack(">II", head[16:24])


def operators_from_the_exit(payload):
    return {str(entry.get("name", "")): [str(param.get("name", "")) for param in (entry.get("params") or [])]
            for entry in skill_doc.visible_operators(payload)}


def agent_files_problems(tree):
    lines = []
    for rel in AGENT_FILES:
        path = os.path.join(os.path.abspath(tree), rel.replace("/", os.sep))
        if not os.path.isfile(path):
            lines.append("[FAIL] the package is missing %s -- an agent that only has this package cannot do "
                         "anything without it (tried: %s)" % (rel, path))
    return lines


class TheAgentDrivesThatWindowThroughTheShimTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        if not machine_has_a_display():
            raise unittest.SkipTest("this machine names no display (both $DISPLAY and $WAYLAND_DISPLAY are"
                                    " empty): this criterion opens the packaged window and drives it through"
                                    " the shim, and the offscreen platform opens no window to drive; start an X"
                                    " or Wayland session and run this again on it")
        _zip, cls.stage, _blob = package_parts(cls)
        # 缺 mcp 目录 / 包内解释器就红并点名，不是 skip。
        problems = agent_files_problems(cls.stage)
        if problems:
            raise AssertionError("\n".join(problems))
        cls.payload, more = check_portable.packaged_api_exit(cls.stage)
        if cls.payload is None:
            raise AssertionError("\n".join(more))
        cls.operators = operators_from_the_exit(cls.payload)
        if not cls.operators:
            raise AssertionError("that export point reports no visible operator at all")
        cls.work, tried = common.work_dir_outside(common.REPO_ROOT, cls.stage)
        if cls.work is None:
            raise AssertionError("cannot create a working directory outside the package and outside the repository "
                                 "-- the premise of this criterion (cwd outside, inputs carried in): %s"
                                 % "; ".join(tried))
        cls.copy = check_portable.copy_package_outside(cls.stage, cls.work)
        facts, more = check_portable.fixture_facts()
        if facts is None:
            raise AssertionError("\n".join(more))
        cls.inbox = os.path.join(cls.work, "in")
        os.makedirs(cls.inbox, exist_ok=True)
        cls.fixtures = {}
        for name in (check_portable.WINDOW_PATH_MODEL, check_portable.WINDOW_PATH_MOTION):
            target = os.path.join(cls.inbox, name)
            shutil.copyfile(facts[name]["path"], target)
            cls.fixtures[name] = target
        cls.end_frame = facts[check_portable.WINDOW_PATH_MOTION]["end_frame"]
        cls.scrub = max(1, cls.end_frame // 2)
        cls.port = check_portable.PackagedPort(cls.copy, cls.work,
                                               env=shim_env({QT_PLATFORM_ENV: support.QPA_PLATFORM}))
        if cls.port.port is None:
            # setUpClass 抛出后 tearDownClass 不会被调，所以要先把那个进程与工作目录收干净。
            blob = cls.port.blob()[-500:]
            cls.port.close()
            shutil.rmtree(cls.work, ignore_errors=True)
            raise AssertionError("the packaged window did not open a control port in the sanitized environment "
                                 "(nothing can be driven through the shim): %s" % blob)
        cls.driven = None

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()
        if getattr(cls, "work", None):
            shutil.rmtree(cls.work, ignore_errors=True)


    def shim_run(self, argv, data_dir=None, stdin=None, shim=MCP_SHIM, tree=None):
        if shim == MCP_SHIM_PS1:
            return run_ps_shim(tree or self.copy, argv, self.work, data_dir=data_dir, stdin=stdin)
        return run_bash_shim(tree or self.copy, argv, self.work, data_dir=data_dir, stdin=stdin)

    def call_ok(self, argv, data_dir=None, stdin=None, shim=MCP_SHIM, tree=None):
        proc = self.shim_run(argv, data_dir=data_dir, stdin=stdin, shim=shim, tree=tree)
        self.assertEqual(proc.returncode, 0, "%s was refused or failed (rc=%s): %s / %s"
                         % (argv, proc.returncode, proc.stderr.decode("utf-8", "replace")[-400:],
                            proc.stdout.decode("utf-8", "replace")[-300:]))
        return proc, shim_json(proc)

    def call_operator(self, name, values=()):
        declared = self.operators.get(name)
        self.assertIsNotNone(declared, "%r is not an operator the exit reports: %s"
                             % (name, sorted(self.operators)))
        self.assertEqual(len(values), len(declared),
                         "the exit declares %r takes %d value(s) (%s); this criterion handed %d"
                         % (name, len(declared), ", ".join(declared) or "none", len(values)))
        named = "".join(", %s=%r" % (param, value) for param, value in zip(declared, values))
        # 脚本要把结果写进全局 result；只算 ['data'] 会留下空读数。
        code = operator_call_support.prelude() + "result = call(%r%s)['data']\n" % (name, named)
        # 带 Windows 路径的脚本走 stdin 不走命令行：msys 会把成对反斜杠并成一个。
        return self.call_ok(["run", "-"], stdin=code.encode("utf-8"))

    def drive(self):
        steps = []
        calls = door(self.fixtures[check_portable.WINDOW_PATH_MODEL],
                     self.fixtures[check_portable.WINDOW_PATH_MOTION]) \
            + [("set_preview", {"name": "export"}), ("set_frame", {"frame": self.scrub})]
        for name, params in calls:
            values = tuple(params.values())
            proc, response = self.call_operator(name, values)
            steps.append((name, values, proc, response))
        return steps

    def the_drive(self):
        if type(self).driven is None:
            type(self).driven = self.drive()
        return type(self).driven


    def test_the_shim_reaches_that_window(self):
        # 会话状态里没有「有没有窗口」那一格，要问宿主；真窗口与离屏空壳在同一算子名下给出不同结局，不能用「非空」混为一谈。
        _state_proc, state = self.call_operator("state")
        self.assertNotIn("has_window", state,
                         "the session state document still carries the window cell: %r" % state)
        _window_proc, window = self.call_ok(
            ["run", "-"],
            stdin=(face.prelude() + "result = face.data('window')\n").encode("utf-8"))
        self.assertIsInstance(window, dict, "the window reading is not one block: %r" % (window,))
        self.assertIs(window.get("has_window"), True,
                      "the window reading did not say this host has a real window: %r (an offscreen shell"
                      " refuses this name instead of answering, so a missing cell here is neither)"
                      % (window,))
        for cell in ("width", "height", "viewport_height", "time_view_height"):
            self.assertGreater(int(window.get(cell) or 0), 0,
                               "the window reading's %s is %r: a real window has pixels, and this criterion"
                               " drives one (offscreen answers no such reading at all)"
                               % (cell, window.get(cell)))
        proc, result = self.call_ok(["run", "-"],
                                    stdin=(operator_call_support.prelude() + "result = call('state')['data']['frame']\n").encode("utf-8"))
        # 拒绝的那些都是 [FAIL] 开头的行；宿主报一句它用的是哪个解释器是正常的（那行在 stderr 上，不占 stdout 的 JSON）。
        said = proc.stderr.decode("utf-8", "replace")
        self.assertNotIn("[FAIL]", said, "the shim reached no window (it said: %s)" % said[-300:])
        self.assertIsInstance(result, int, "the run through the shim brought no frame back: %r" % (result,))
        self.assertEqual(str((self.port.port_file or {}).get("pid")), str(self.port.proc.pid),
                         "the port file in the package copy does not belong to that window")

    def test_the_shim_comes_up_under_either_path_shape(self):
        for shape in path_shapes():
            proc = run_bash_shim_under(self.copy, ["run", "-"], self.work, shape,
                                       stdin=b"result = {'reached': True}\n")
            self.assertEqual(proc.returncode, 0,
                             "the shim did not come up with the caller's PATH spelled as %r (rc=%s): %s"
                             % (shape, proc.returncode, proc.stderr.decode("utf-8", "replace")[-300:]))
            self.assertEqual(json.loads(proc.stdout.decode("utf-8")), {"reached": True},
                             "the shim ran under %r but handed no result back: %r" % (shape, proc.stdout[-200:]))


class TheAgentFrontEndIsNotOptionalTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        _zip, cls.stage, _blob = package_parts(cls)
        cls.tmp = tempfile.mkdtemp(prefix="t15-agent-proof-")
        cls.work = os.path.join(cls.tmp, "work")
        os.makedirs(cls.work, exist_ok=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def broken_tree(self, name):
        tree = os.path.join(self.tmp, name)
        shutil.rmtree(tree, ignore_errors=True)
        shutil.copytree(self.stage, tree)
        return tree

    def test_a_missing_mcp_folder_is_red_and_names_it(self):
        tree = self.broken_tree("no-mcp")
        shutil.rmtree(os.path.join(tree, common.MCP_DIR))
        problems = agent_files_problems(tree)
        self.assertTrue(problems, "a package without its mcp folder still passed the front door")
        blob = "\n".join(problems)
        for name in common.MCP_FILES:
            self.assertIn("%s/%s" % (common.MCP_DIR, name), blob,
                          "the red line has to name %s/%s: %s" % (common.MCP_DIR, name, blob))
        rc, lines = check_portable.check_text_files(tree)
        self.assertEqual(rc, 2, "the whitelist did not catch the missing mcp folder: %s" % "\n".join(lines)[-300:])
        self.assertIn("%s/%s" % (common.MCP_DIR, MCP_SHIM), "\n".join(lines))
        with self.assertRaises(AssertionError) as caught:
            run_bash_shim(tree, ["status"], self.work)
        self.assertIn("%s/%s" % (common.MCP_DIR, MCP_SHIM), str(caught.exception),
                      "the failure has to name the shim it looked for: %s" % caught.exception)
        data = os.path.join(self.tmp, "host")
        os.makedirs(data, exist_ok=True)
        cli = os.path.join(self.stage, common.CLI_PACKAGE_NAME)
        env = shim_env({"MMDM_DATA_DIR": data})
        start_rc, start_out, start_err = check_portable.run_the_packaged_cli(cli, ["--session", "start"],
                                                                           self.work, env=env)
        try:
            self.assertEqual(start_rc, 0, "the packaged command line program did not hold a session (%s):"
                             " without one there is nothing for the shim to drive"
                             % (start_err or start_out)[-300:])
            proc = run_bash_shim(self.stage, ["run", "-"], self.work, data_dir=data,
                                 stdin=b"result = {'restored': True}\n")
            self.assertEqual(proc.returncode, 0, "after restoring it has to turn green: %s"
                             % proc.stderr.decode("utf-8", "replace")[-300:])
            self.assertEqual(json.loads(proc.stdout.decode("utf-8")), {"restored": True},
                             "the restored shim ran but handed no result back: %r" % proc.stdout[-200:])
        finally:
            check_portable.run_the_packaged_cli(cli, ["--session", "stop"], self.work, env=env)

if __name__ == "__main__":
    unittest.main(verbosity=2)
