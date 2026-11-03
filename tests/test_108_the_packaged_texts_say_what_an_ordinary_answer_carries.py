#!/usr/bin/env python3
"""票 19：删了 1 条（拿一段自己造的错脚本去证明判定函数会红）：那是器械的自证，不是产品行为；红路径改记在票 19 的注入表。重新立的条件：文档里那段示例开始读一个普通答案不带的格子而留下的那条接不住。"""
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
# 这一份只剩"文档里那段示例能在一个真的会话上跑通、读到的就是这次会话自己的格子"。
# 原来还判：三份文本里每一句话都得有一段写着它（一张 13 条 claim 的表 + 逐段拿掉的反证）、
# 文档里不许留有那一节已删的组、文档里每个围栏块都得由某一节声明。删的原因是那些判的是
# "文本哪一段怎么写"：换一种说法、换一节话就是合法改动，而它们全会红；同一句事实还在 test_118
# 里按另三份文本又写了一遍。重新立的条件：有人发现文档里那段示例不再在真会话上跑（那是产品行为，
# 不是措辞）而这条没接住。
import ast
import json
import os
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import api_doc            # noqa: E402
import control_port_doc    # noqa: E402
import skill_doc           # noqa: E402
from door_support import door_script   # noqa: E402
from control_port_support import run_code   # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow   # noqa: E402
from test_13_gui_shell import run_gui   # noqa: E402
import tmp_root            # noqa: E402

TMP = tmp_root.tmp_dir("t108-packaged-texts")
PACKAGE = os.path.join(TMP, "package")
CLI = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
MCP_FILES = ("mmdm-mcp", "mmdm-mcp.ps1", "mmdm-mcp.py")
FIXTURE_MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
FIXTURE_MOTION = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.vmd")
CELLS_PREFIX = "CELLS "


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


GUI_EXIT = "mmdm_gui --api-json"


def api_exit():
    proc = run_gui("--api-json")
    if proc.returncode != 0:
        raise AssertionError("%s answered rc=%s: %s" % (GUI_EXIT, proc.returncode, fold(proc.stderr)))
    return json.loads(proc.stdout)


def rendered_texts(payload):
    doc = api_doc.api_doc_text(payload)
    return {
        skill_doc.SKILL_DOC_PATH: skill_doc.skill_doc_text(payload, doc),
        api_doc.API_DOC_PATH: doc,
        control_port_doc.CONTROL_PORT_DOC_PATH: control_port_doc.control_port_doc_text(payload),
    }


def stage_package():
    shutil.rmtree(PACKAGE, ignore_errors=True)
    os.makedirs(os.path.join(PACKAGE, "mcp"))
    shutil.copyfile(CLI, os.path.join(PACKAGE, "mmdm.exe"))
    for name in MCP_FILES:
        shutil.copyfile(os.path.join(ROOT, "mcp", name), os.path.join(PACKAGE, "mcp", name))
    return PACKAGE


def wrapper_run(code, data_dir):
    """那段示例经包装程序跑一次：--json 拿整封答案（五格），于是这里的读数就是答案自己的那几格。"""
    env = dict(os.environ)
    for name in list(env):
        if name.startswith("MMDM_") and name != "MMDM_DATA_DIR":
            env.pop(name, None)
    env["MMDM_DATA_DIR"] = data_dir
    return subprocess.run([sys.executable, os.path.join(PACKAGE, "mcp", "mmdm-mcp.py"), "run", "--json", code],
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=TMP)


def response_of(proc):
    try:
        return json.loads(proc.stdout.rstrip(bytes([0])).decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None


def example_problems(label, proc):
    blob = fold(proc.stdout.decode("utf-8", "replace") + " / " + proc.stderr.decode("utf-8", "replace"))
    response = response_of(proc)
    problems = []
    if proc.returncode != 0:
        problems.append("%s: the documented example did not run under run (rc=%s): %s"
                        % (label, proc.returncode, blob))
    if response is None:
        problems.append("%s: run answered no JSON object at all: %s" % (label, blob))
        return problems
    if response.get("status") != "ok":
        problems.append("%s: the documented example is not a successful run (status=%r, message=%r): %s"
                        % (label, response.get("status"), response.get("message"), blob))
    if str(response.get("message") or "").strip():
        problems.append("%s: the documented example came back with a message: %s" % (label, blob))
    if str(response.get("stderr") or "").strip():
        problems.append("%s: the documented example came back with a traceback: %s" % (label, blob))
    return problems


A_SCRIPT_THAT_READS_THE_ABSENT_CELL = ("import mmdm",
                                       chr(112) + "rint(mmdm.invoke_operator('state')['data'][" + chr(34)
                                       + "product_sha256" + chr(34) + "])")


class TheDocumentedExamplesRunOnTheLiveSessionTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        stage_package()
        cls.payload = api_exit()
        cls.doc = api_doc.api_doc_text(cls.payload)
        cls.module_example = api_doc.api_doc_module_example(cls.doc)
        cls.port = PortOnAHostWithNoWindow(label="t108-docs")
        if cls.port.port is None:
            raise AssertionError("that host opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        answer = cls.run_script(door_script(FIXTURE_MODEL, FIXTURE_MOTION))
        if answer.get("status") != "ok":
            raise AssertionError("the door did not open: %s" % fold(json.dumps(answer)))
        #   读画面那条读数答的是手里那一张：先在门里装配一张（视口批次摘要那条读数点名装配）。
        assembled = cls.run_script("mmdm.invoke_operator('digest', scope='viewport_batch', frame=None,"
                                   " start_frame=None, preview=None)['data']")
        if assembled.get("status") != "ok":
            raise AssertionError("the batch digest did not run on this host: %s" % fold(json.dumps(assembled)))
        cls.cells = {"ordinary": cls.cells_of("mmdm.invoke_operator('state')['data']"),
                     "evidence": cls.cells_of("mmdm.invoke_operator('evidence')['data']"),
                     "appearance": cls.cells_of("mmdm.invoke_operator('appearance')['data']")}
        print("[T108] the premise: this windowless host drives the session (data=%s)" % cls.port.data)
        print("[T108] the example the module section shows : %r" % (cls.module_example,))
        for key in sorted(cls.cells):
            print("[T108] this session answers naming %-10s with %d cell(s): %s"
                  % (key, len(cls.cells[key]), ", ".join(cls.cells[key])))

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    @classmethod
    def run_script(cls, code):
        return run_code(cls.port.port, "import mmdm\n" + code)

    @classmethod
    def cells_of(cls, expression):
        answer = cls.run_script("import json\nprint(%r + json.dumps(sorted(%s)))"
                                % (CELLS_PREFIX, expression))
        for line in str(answer.get("stdout") or "").splitlines():
            if line.startswith(CELLS_PREFIX):
                return sorted(str(item) for item in json.loads(line[len(CELLS_PREFIX):]))
        raise AssertionError("the named request printed no cells: %s" % fold(json.dumps(answer)))

    @classmethod
    def frame_of_the_session(cls):
        answer = cls.run_script("import json\nprint('FRAME ' + json.dumps("
                                "mmdm.invoke_operator('state')['data']['frame']))")
        for line in str(answer.get("stdout") or "").splitlines():
            if line.startswith("FRAME "):
                return json.loads(line[len("FRAME "):])
        raise AssertionError("this session answered no frame at all: %s" % fold(json.dumps(answer)))

    @classmethod
    def verbatim(cls, lines):
        return chr(10).join(list(lines)) + chr(10)

    def test_naming_a_block_adds_its_cells_and_the_ordinary_answer_is_the_small_one(self):
        ordinary = self.cells["ordinary"]
        self.assertTrue(ordinary, "this session answers no cell at all: %r" % (self.cells,))
        for key in ("evidence", "appearance"):
            with self.subTest(block=key):
                adds = sorted(set(self.cells[key]) - set(ordinary))
                self.assertTrue(adds, "naming the %s adds no cell at all on this session: the criterion"
                                      " has nothing to compare (cells=%r)" % (key, self.cells[key]))
                self.assertEqual(self.cells[key], sorted(set(ordinary) | set(adds)),
                                 "naming the %s does not simply add its own block: %r vs %r"
                                 % (key, self.cells[key], sorted(set(ordinary) | set(adds))))

    def test_the_shortest_example_runs_and_prints_this_session_s_own_frame(self):
        frame = self.frame_of_the_session()
        self.assertIsInstance(frame, int, "this session answers no frame at all: %r" % (frame,))
        distinctive = 7 if frame != 7 else 9
        self.run_script("mmdm.invoke_operator('set_frame', frame=%d)['data']" % distinctive)
        try:
            self.assertIsNotNone(self.module_example,
                                 "the document shows no fenced example under %r"
                                 % api_doc.API_DOC_ENTRIES_HEADING)
            proc = wrapper_run(self.verbatim(self.module_example), self.port.data)
            blob = fold(proc.stdout.decode("utf-8", "replace") + " / "
                        + proc.stderr.decode("utf-8", "replace"))
            problems = example_problems(api_doc.API_DOC_ENTRIES_HEADING, proc)
            self.assertEqual(problems, [], "\n".join(problems))
            self.assertIn(str(distinctive), str(response_of(proc).get("stdout") or ""),
                          "the example printed something else than the frame this session stands on (%r): %s"
                          % (distinctive, blob))
        finally:
            self.run_script("mmdm.invoke_operator('set_frame', frame=%d)['data']" % frame)

if __name__ == "__main__":
    unittest.main(verbosity=2)
