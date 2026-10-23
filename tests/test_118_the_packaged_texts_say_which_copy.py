#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
# 包内三份文本由打包那趟从窗口那个程序的机读出口渲染：判据读命令行那一份就少几条算子，却照样绿 ——
# 这一条只判"文档里那段预览示例在真会话上真的改了那一格、印出来的就是这一格"。
# 原来还判：三份文本里每一句话都得有一段写着它（一张 7 条 claim 的表 + 逐段拿掉的反证）、三份文本
# 写到的预览名必须与出口的闭集一一对上、文档里不许留有已删的那一节的预览脚本。删的原因是那些判的是
# "文本哪一段怎么写、用哪个词"：换一种说法就是合法改动，而它们全会红；同一句事实在 test_108 里
# 按另三份文本又写了一遍。重新立的条件：有人发现那三份文本开始自己造名字（不再从出口渲染）而这条接不住。
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from windowless_host_support import PortOnAHostWithNoWindow   # noqa: E402
from test_13_gui_shell import run_gui   # noqa: E402
import tmp_root            # noqa: E402

TMP = tmp_root.tmp_dir("t118-which-copy")
PACKAGE = os.path.join(TMP, "package")
CLI = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
MCP_FILES = ("mmdm-mcp", "mmdm-mcp.ps1", "mmdm-mcp.py")
FIXTURE_MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
FIXTURE_MOTION = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.vmd")


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


#: 预览开关在声明里的身份：算子名 + 参数名。认的是这两个名字，不是「恰好一个闭集参数」那个形状
#: （换个参数名就绕过，加个新算子又误认）。
MODE_SWITCH_OPERATOR = "set_preview"
MODE_SWITCH_PARAM = "name"


def switch_candidates(payload):
    """出口里带着一个闭集参数 MODE_SWITCH_PARAM 的那些算子（名字与它的闭集一起报出来）。"""
    found = []
    for entry in payload.get("operators") or []:
        if not isinstance(entry, dict):
            continue
        for param in entry.get("params") or []:
            if not isinstance(param, dict) or str(param.get("name")) != MODE_SWITCH_PARAM:
                continue
            values = [str(value) for value in (param.get("values") or [])]
            if values:
                found.append((str(entry.get("name", "")), values))
    return sorted(found)


def switch_command(payload):
    """那一条开关按身份取；取不到返回 None（由调用点报出它找过的那几个候选）。"""
    for command, values in switch_candidates(payload):
        if command == MODE_SWITCH_OPERATOR:
            return command, values
    return None


GUI_EXIT = "mmdm_gui --api-json"


def api_exit():
    proc = run_gui("--api-json")
    if proc.returncode != 0:
        raise AssertionError("%s answered rc=%s: %s" % (GUI_EXIT, proc.returncode, fold(proc.stderr)))
    return json.loads(proc.stdout)


def stage_package():
    shutil.rmtree(PACKAGE, ignore_errors=True)
    os.makedirs(os.path.join(PACKAGE, "mcp"))
    shutil.copyfile(CLI, os.path.join(PACKAGE, "mmdm.exe"))
    for name in MCP_FILES:
        shutil.copyfile(os.path.join(ROOT, "mcp", name), os.path.join(PACKAGE, "mcp", name))
    return PACKAGE


def py_run(code, data_dir):
    env = dict(os.environ)
    for name in list(env):
        if name.startswith("MMDM_") and name != "MMDM_DATA_DIR":
            env.pop(name, None)
    env["MMDM_DATA_DIR"] = data_dir
    return subprocess.run([sys.executable, os.path.join(PACKAGE, "mcp", "mmdm-mcp.py"), "py", code],
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=TMP)


def response_of(proc):
    try:
        return json.loads(proc.stdout.rstrip(bytes([0])).decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None


SET_PREVIEW_CALL = re.compile(r"invoke_operator\(\s*'" + MODE_SWITCH_OPERATOR + r"'\s*,\s*"
                             + MODE_SWITCH_PARAM + r"=\s*(['\"])(?P<name>[^'\"]+)\1\s*\)")
PREVIEW_SCRIPT_LABEL = "the preview script this criterion drives"


def preview_example_from_the_declaration(command, declared):
    lines = ["import mmdm",
             "print(mmdm.invoke_operator('state')['data']['preview'])"]
    for name in declared:
        lines.append("mmdm.invoke_operator('%s', name=%r)['data']" % (command, name))
        lines.append("print(mmdm.invoke_operator('state')['data']['preview'])")
    return lines


def example_problems(label, proc):
    blob = fold(proc.stdout.decode("utf-8", "replace") + " / " + proc.stderr.decode("utf-8", "replace"))
    response = response_of(proc)
    problems = []
    if proc.returncode != 0:
        problems.append("%s: the documented example did not run under py (rc=%s): %s"
                        % (label, proc.returncode, blob))
    if response is None:
        problems.append("%s: py answered no JSON object at all: %s" % (label, blob))
        return problems
    if response.get("exit_code") != 0:
        problems.append("%s: the documented example is not a judged-yes run (exit_code=%r): %s"
                        % (label, response.get("exit_code"), blob))
    if response.get("refused"):
        problems.append("%s: the documented example was refused: %s" % (label, blob))
    if str(response.get("traceback") or "").strip():
        problems.append("%s: the documented example came back with a traceback: %s" % (label, blob))
    state = response.get("state") or {}
    if state.get("has_session") is not True:
        problems.append("%s: the documented example did not run in a session (has_session=%r): %s"
                        % (label, state.get("has_session"), blob))
    return problems


def printed_lines(response):
    return [line.strip() for line in str(response.get("text") or "").splitlines() if line.strip()]


def named_switches(example):
    return [match.group("name") for match in SET_PREVIEW_CALL.finditer("\n".join(example or []))]


def example_reading_problems(label, printed, before_cell, switches, after_cell, declared):
    wanted = [before_cell] + list(switches)
    problems = []
    if len(printed) != len(wanted):
        return ["%s: the example printed %d line(s), %r; the cell this session stands in and the %d"
                " switch(es) it makes read %d line(s)" % (label, len(printed), printed, len(switches),
                                                          len(wanted))]
    for index, (got, want) in enumerate(zip(printed, wanted)):
        if got != want:
            problems.append("%s: line %d the example printed is %r, and %s is %r"
                            % (label, index + 1, got,
                               "the port's own reading of the cell this session stands in" if index == 0
                               else "--api-json's declared preview name for a switch the example makes",
                               want))
    for name in switches:
        if name not in declared:
            problems.append("%s: the example switches to the preview %r, which --api-json does not"
                            " declare for that command (it declares %r)" % (label, name, declared))
    if switches and printed and printed[-1] != after_cell:
        problems.append("%s: after the example ran, the port reads the cell %r and the example's last"
                        " line says %r (that is its own switch)" % (label, after_cell, printed[-1]))
    return problems


def another_preview_name(payload):
    declared = set()
    for _command, values in switch_candidates(payload):
        declared |= set(values)
    for candidate in ("live", "realtime", "realtime-preview", "export-preview", "instant", "replay"):
        if candidate not in declared:
            return candidate
    raise AssertionError("every candidate name is declared by that export: %r" % sorted(declared))


class TheDocumentedPreviewExampleRunsOnTheLiveSessionTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        stage_package()
        cls.payload = api_exit()
        found = switch_command(cls.payload)
        if found is None:
            raise AssertionError("the exit declares no preview switch: %r" % (switch_candidates(cls.payload),))
        cls.command, cls.declared = found
        cls.example = preview_example_from_the_declaration(cls.command, cls.declared)
        cls.switches = named_switches(cls.example)
        cls.port = PortOnAHostWithNoWindow(label="t118-docs")
        if cls.port.port is None:
            raise AssertionError("that host opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        for label, code in (("open_model", "mmdm.invoke_operator('open_model', path=%r)['data']" % FIXTURE_MODEL),
                            ("open_motion", "mmdm.invoke_operator('open_motion', path=%r)['data']" % FIXTURE_MOTION)):
            answer = cls.run_script(code)
            if not answer.get("ok"):
                raise AssertionError("%s did not run: %s" % (label, fold(json.dumps(answer))))
        switched = cls.run_script("mmdm.invoke_operator('set_preview', name=%r)['data']" % cls.declared[-1])
        if not switched.get("ok"):
            raise AssertionError("the port could not switch the session: %s" % fold(json.dumps(switched)))
        cls.before = cls.cell_of(cls.run_script("mmdm.invoke_operator('state')['data']"))
        proc = py_run(cls.verbatim(cls.example), cls.port.data)
        cls.example_problems = example_problems(PREVIEW_SCRIPT_LABEL, proc)
        cls.response = response_of(proc)
        cls.printed = printed_lines(cls.response)
        cls.after = cls.cell_of(cls.run_script("mmdm.invoke_operator('state')['data']"))
        print("[T118] --api-json declares one switch: %s -> %r" % (cls.command, cls.declared))
        print("[T118] the example the document shows : %r" % (cls.example,))
        print("[T118] this session answers %r before the example and %r after it"
              % (cls.before, cls.after))
        print("[T118] the example printed: %r" % (cls.printed,))

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    @classmethod
    def run_script(cls, code):
        return cls.port.ask_json({"op": "run_script", "script": "import mmdm\n" + code})

    @classmethod
    def cell_of(cls, answer):
        state = answer.get("state") or {}
        return str(state.get("preview") or "")

    @classmethod
    def verbatim(cls, lines):
        return chr(10).join(list(lines)) + chr(10)

    def test_the_example_runs_and_prints_the_cells_this_session_really_answers(self):
        self.assertEqual(self.example_problems, [], "\n".join(self.example_problems))
        problems = example_reading_problems(PREVIEW_SCRIPT_LABEL, self.printed, self.before,
                                            self.switches, self.after, self.declared)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertGreaterEqual(len(self.switches), 2,
                                "the preview script does not switch at all: %r" % (self.example,))

    def test_a_printing_of_another_cell_turns_that_criterion_red(self):
        control = example_reading_problems(PREVIEW_SCRIPT_LABEL, self.printed, self.before,
                                           self.switches, self.after, self.declared)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        wrong = list(self.printed)
        wrong[0] = self.declared[0] if wrong[0] != self.declared[0] else self.declared[-1]
        problems = example_reading_problems(PREVIEW_SCRIPT_LABEL, wrong, self.before,
                                            self.switches, self.after, self.declared)
        self.assertTrue(problems, "an example whose first line is not this session's cell is still judged"
                                  " as fine")
        joined = "\n".join(problems)
        self.assertIn(wrong[0], joined, "the red has to name what it printed: %s" % joined)
        self.assertIn(self.before, joined, "the red has to name what the port read: %s" % joined)

    def test_an_example_that_reads_a_constant_turns_that_criterion_red(self):
        control = example_reading_problems(PREVIEW_SCRIPT_LABEL, self.printed, self.before,
                                           self.switches, self.after, self.declared)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        broken = list(self.example)
        for index, line in enumerate(broken):
            if line.startswith("print("):
                broken[index] = "print(%r)" % (self.declared[0],)
                break
        proc = py_run(self.verbatim(broken), self.port.data)
        blob = fold(proc.stdout.decode("utf-8", "replace") + " / "
                    + proc.stderr.decode("utf-8", "replace"))
        self.assertEqual(example_problems(PREVIEW_SCRIPT_LABEL, proc), [],
                         "the doctored example did not even run: %s" % blob)
        problems = example_reading_problems(PREVIEW_SCRIPT_LABEL, printed_lines(response_of(proc)),
                                            self.before, self.switches, self.after, self.declared)
        self.assertTrue(problems, "an example that prints a constant instead of this session's cell is"
                                  " still judged as fine")
        joined = "\n".join(problems)
        self.assertIn(self.declared[0], joined, "the red has to name what it printed: %s" % joined)
        self.assertIn(self.before, joined, "the red has to name what the port read: %s" % joined)

    def test_an_example_that_switches_nowhere_turns_that_criterion_red(self):
        control = example_reading_problems(PREVIEW_SCRIPT_LABEL, self.printed, self.before,
                                           self.switches, self.after, self.declared)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        bogus = another_preview_name(self.payload)
        replacement = "mmdm.invoke_operator('set_preview', name=%r)['data']" % bogus
        doctored = [SET_PREVIEW_CALL.sub(lambda _match: replacement, line) for line in self.example]
        problems = example_reading_problems(PREVIEW_SCRIPT_LABEL, self.printed, self.before,
                                            named_switches(doctored), self.after, self.declared)
        self.assertTrue(problems, "an example that switches to a name the export does not declare is still"
                                  " judged as fine")
        self.assertIn(bogus, "\n".join(problems),
                      "the red has to name the name it switched to: %s" % "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
