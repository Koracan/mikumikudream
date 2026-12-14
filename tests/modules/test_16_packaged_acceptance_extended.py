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
from tools.runtime import deploy_qt                     # noqa: E402
from tools.portable import portable_common as common     # noqa: E402
import portable_host_support as host_support            # noqa: E402
import portable_support as support   # noqa: E402
import portable_window_support as window_support       # noqa: E402
from gui_shell_support import machine_has_a_display  # noqa: E402
from door_support import door        # noqa: E402
import operator_call_support  # noqa: E402
from control_port_support import a_run_request, ask_the_wire   # noqa: E402
import window_face_support as face  # noqa: E402


def package_parts(testcase):
    return support.package_once(testcase)


class TheWindowPathRunsUnderTheOneSyntaxTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        _zip, cls.package, _blob = package_parts(cls)

    def test_an_argument_before_the_dash_dash_is_refused_by_the_packaged_binary(self):
        root = os.path.abspath(self.package)
        work, tried = common.work_dir_outside(common.REPO_ROOT, root)
        self.assertIsNotNone(work, "cannot build a working directory outside the package: %s" % "; ".join(tried))
        try:
            rc, blob = window_support.run_window_script(
                root, operator_call_support.prelude().splitlines() + ["call('state')"], cwd=work,
                arguments=[window_support.WINDOW_PATH_STRAY_ARGUMENT])
        finally:
            shutil.rmtree(work, ignore_errors=True)
        self.assertEqual(rc, 2, "a word before -- was accepted: \n%s" % blob)
        self.assertIn(window_support.WINDOW_PATH_STRAY_ARGUMENT, blob,
                      "the refusal does not name the word it does not know: \n%s" % blob)


class ThePackagedCatalogDrivesTheWindowTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        _zip, cls.package, _blob = package_parts(cls)

    def test_the_catalog_is_in_the_package_byte_for_byte(self):
        staged = os.path.join(self.package, common.I18N_CATALOG_REL.replace("/", os.sep))
        self.assertTrue(os.path.isfile(staged), "the package has no %s" % common.I18N_CATALOG_REL)
        source = os.path.join(ROOT, common.I18N_CATALOG_REL.replace("/", os.sep))
        self.assertEqual(common.sha256_file(staged), common.sha256_file(source),
                         "the copy in the package is not the same bytes as the copy in the repository")

class TheControlPortIsUsableInTheCleanRoomTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        _zip, cls.package, _blob = package_parts(cls)

    def test_the_reported_port_is_the_one_the_wire_really_answers_on(self):
        root = os.path.abspath(self.package)
        work, tried = common.work_dir_outside(common.REPO_ROOT, root)
        self.assertIsNotNone(work, "cannot build a working directory outside the package: %s" % "; ".join(tried))
        try:
            copy = host_support.copy_package_outside(root, work)
            with host_support.PackagedPort(copy, work) as session:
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


# 截图算子要真窗口（离屏是无头空壳，按缺窗口具名拒绝），所以只注入本平台那个 QPA 插件。

SYSTEM_PATH = common.purified_env()["PATH"]
QT_PLATFORM_ENV = "QT_QPA_PLATFORM"
AGENT_FILES = (common.MCP_PACKAGE_NAME,)


def client_env(extra=None):
    env = common.purified_env(extra)
    env["PATH"] = SYSTEM_PATH
    # 真窗口那一跑要这台机器的显示会话：它不是构建树的一部分，净化时按名字放行。
    env.update(support.display_env())
    return env


def run_mcp_client(tree, argv, work, data_dir=None, stdin=None, extra=None):
    binary = os.path.join(os.path.abspath(tree), common.MCP_PACKAGE_NAME.replace("/", os.sep))
    if not os.path.isfile(binary):
        raise AssertionError("[FAIL] the package has no %s -- that is the agent front end this criterion "
                             "drives (tried: %s)" % (common.MCP_PACKAGE_NAME, binary))
    env = client_env(extra)
    if data_dir:
        env["MMDM_DATA_DIR"] = os.path.abspath(data_dir)
    try:
        return subprocess.run([binary] + list(argv), input=stdin, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, env=env, cwd=work)
    except (OSError, subprocess.SubprocessError) as exc:
        raise AssertionError("[FAIL] cannot run %s: %s" % (binary, exc))


def client_json(proc):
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


class TheAgentDrivesThatWindowThroughTheMcpClientTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        if not machine_has_a_display():
            raise unittest.SkipTest("this machine names no display (both $DISPLAY and $WAYLAND_DISPLAY are"
                                    " empty): this criterion opens the packaged window and drives it through"
                                    " the mcp client, and the offscreen platform opens no window to drive; start an X"
                                    " or Wayland session and run this again on it")
        _zip, cls.package, _blob = package_parts(cls)
        # 缺 mcp 目录 / 包内解释器就红并点名，不是 skip。
        problems = agent_files_problems(cls.package)
        if problems:
            raise AssertionError("\n".join(problems))
        cls.payload, more = window_support.packaged_api_exit(cls.package)
        if cls.payload is None:
            raise AssertionError("\n".join(more))
        cls.operators = operators_from_the_exit(cls.payload)
        if not cls.operators:
            raise AssertionError("that export point reports no visible operator at all")
        cls.work, tried = common.work_dir_outside(common.REPO_ROOT, cls.package)
        if cls.work is None:
            raise AssertionError("cannot create a working directory outside the package and outside the repository "
                                 "-- the premise of this criterion (cwd outside, inputs carried in): %s"
                                 % "; ".join(tried))
        cls.copy = host_support.copy_package_outside(cls.package, cls.work)
        facts, more = window_support.fixture_facts()
        if facts is None:
            raise AssertionError("\n".join(more))
        cls.inbox = os.path.join(cls.work, "in")
        os.makedirs(cls.inbox, exist_ok=True)
        cls.fixtures = {}
        for name in (window_support.WINDOW_PATH_MODEL, window_support.WINDOW_PATH_MOTION):
            target = os.path.join(cls.inbox, name)
            shutil.copyfile(facts[name]["path"], target)
            cls.fixtures[name] = target
        cls.end_frame = facts[window_support.WINDOW_PATH_MOTION]["end_frame"]
        cls.scrub = max(1, cls.end_frame // 2)
        cls.port = host_support.PackagedPort(cls.copy, cls.work,
                                             env=client_env({QT_PLATFORM_ENV: support.QPA_PLATFORM}))
        if cls.port.port is None:
            # setUpClass 抛出后 tearDownClass 不会被调，所以要先把那个进程与工作目录收干净。
            blob = cls.port.blob()[-500:]
            cls.port.close()
            shutil.rmtree(cls.work, ignore_errors=True)
            raise AssertionError("the packaged window did not open a control port in the sanitized environment "
                                 "(nothing can be driven through the mcp client): %s" % blob)
        cls.driven = None

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()
        if getattr(cls, "work", None):
            shutil.rmtree(cls.work, ignore_errors=True)


    def mcp_run(self, argv, data_dir=None, stdin=None, tree=None):
        return run_mcp_client(tree or self.copy, argv, self.work, data_dir=data_dir, stdin=stdin)

    def call_ok(self, argv, data_dir=None, stdin=None, tree=None):
        proc = self.mcp_run(argv, data_dir=data_dir, stdin=stdin, tree=tree)
        self.assertEqual(proc.returncode, 0, "%s was refused or failed (rc=%s): %s / %s"
                         % (argv, proc.returncode, proc.stderr.decode("utf-8", "replace")[-400:],
                            proc.stdout.decode("utf-8", "replace")[-300:]))
        return proc, client_json(proc)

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
        calls = door(self.fixtures[window_support.WINDOW_PATH_MODEL],
                     self.fixtures[window_support.WINDOW_PATH_MOTION]) \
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


    def test_the_mcp_client_reaches_that_window(self):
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
        self.assertNotIn("[FAIL]", said, "the mcp client reached no window (it said: %s)" % said[-300:])
        self.assertIsInstance(result, int, "the run through the mcp client brought no frame back: %r" % (result,))
        self.assertEqual(str((self.port.port_file or {}).get("pid")), str(self.port.proc.pid),
                         "the port file in the package copy does not belong to that window")

class TheAgentFrontEndIsNotOptionalTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        _zip, cls.package, _blob = package_parts(cls)
        cls.tmp = tempfile.mkdtemp(prefix="t15-agent-proof-")
        cls.work = os.path.join(cls.tmp, "work")
        os.makedirs(cls.work, exist_ok=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def broken_tree(self, name):
        tree = os.path.join(self.tmp, name)
        shutil.rmtree(tree, ignore_errors=True)
        shutil.copytree(self.package, tree)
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
        with self.assertRaises(AssertionError) as caught:
            run_mcp_client(tree, ["status"], self.work)
        self.assertIn(common.MCP_PACKAGE_NAME, str(caught.exception),
                      "the failure has to name the client it looked for: %s" % caught.exception)
        data = os.path.join(self.tmp, "host")
        os.makedirs(data, exist_ok=True)
        cli = os.path.join(self.package, common.CLI_PACKAGE_NAME)
        env = client_env({"MMDM_DATA_DIR": data})
        start_rc, start_out, start_err = host_support.run_the_packaged_cli(cli, ["--session", "start"],
                                                                          self.work, env=env)
        try:
            self.assertEqual(start_rc, 0, "the packaged command line program did not hold a session (%s):"
                             " without one there is nothing for the mcp client to drive"
                             % (start_err or start_out)[-300:])
            proc = run_mcp_client(self.package, ["run", "-"], self.work, data_dir=data,
                                  stdin=b"result = {'restored': True}\n")
            self.assertEqual(proc.returncode, 0, "after restoring it has to turn green: %s"
                             % proc.stderr.decode("utf-8", "replace")[-300:])
            self.assertEqual(json.loads(proc.stdout.decode("utf-8")), {"restored": True},
                             "the restored mcp client ran but handed no result back: %r" % proc.stdout[-200:])
        finally:
            host_support.run_the_packaged_cli(cli, ["--session", "stop"], self.work, env=env)

if __name__ == "__main__":
    unittest.main(verbosity=2)
