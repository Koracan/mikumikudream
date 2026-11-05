#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import json
import os
import socket
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import hashing                                    # noqa: E402
import tmp_root                                   # noqa: E402
from control_port_support import run_code          # noqa: E402
from test_92_control_port import Port             # noqa: E402
import test_123_session_state_shape as shape      # noqa: E402
#   THE_WINDOWS_OWN_NAMES 本模块不直接用，是 test_137 从这一层拿的，所以在这里再导出一次；
#   声明表那一列的读数（parse_rows）随票 12 搬到 tests/test_123_session_state_shape.py 的自报上，
#   这一层不再转手。

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
TMP = tmp_root.tmp_dir("t135-windowless-edits")

EXPORT = "export"
THE_CAPABILITY_WIDTH = 1
THE_WINDOWS_OWN_NAMES = ("window", "screenshot", "ask_choice", "ask_path")
UNKNOWN_OPERATOR_MARK = "unknown operator"
MISSING_WINDOW_MARK = "needs a window"

def read(path):
    with open(path, encoding="utf-8", errors="replace", newline="") as handle:
        return handle.read()


def fold(text, limit=500):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def environment(data_dir):
    env = dict(os.environ)
    for name in ("MMDM_SESSION_HOST_PUBLISH", "MMDM_SESSION_HOST_CLAIM_HOLD",
                 "MMDM_CONTROL_PORT_QUIT_FAULT",
                 "MMDM_CONTROL_PORT_SEND_FAULT", "MMDM_CONTROL_PORT_MODAL",
                 "MMDM_EXPORT_HOLD",
                 "MMDM_DATA_DIR", "MMDM_DATA_MODE", "QT_QPA_PLATFORM", "MMDM_UI_LANG"):
        env.pop(name, None)
    env["MMDM_DATA_DIR"] = data_dir
    return env


def entry_answer(port, name, params=None, entry="invoke_operator", with_state=False):
    """One module entry named once by the script; the cells below are what that script saw."""
    code = ("try:\n"
            "    result['answer'] = mmdm.%s(%r, **%r)\n"
            "except Exception as exc:\n"
            "    result['error'] = type(exc).__name__\n"
            "    result['exit_code'] = getattr(exc, 'exit_code', 1)\n"
            "    result['text'] = str(exc)\n" % (entry, name, dict(params or {})))
    if with_state:
        code += "result['state'] = mmdm.invoke_operator('state')['data']\n"
    seen = (run_code(port.port, "import mmdm\n" + code) or {}).get("result") or {}
    if "answer" in seen:
        log = seen["answer"].get("log") or []
        return {"ok": True, "exit_code": 0, "refused": False, "log": log,
                "text": "\n".join(str(line) for line in log), "data": seen["answer"].get("data"),
                "state": seen.get("state") or {}}
    return {"ok": False, "exit_code": seen.get("exit_code"), "refused": seen.get("exit_code") == 2,
            "error": seen.get("error"), "log": [], "text": str(seen.get("text") or ""),
            "state": seen.get("state") or {}}



class WindowlessHost(object):

    def __init__(self, label):
        self.data = os.path.join(TMP, label)
        os.makedirs(self.data, exist_ok=True)
        self.port = None
        self.pid = None
        self.start_stdout = ""
        self.start_stderr = ""

    def start(self):
        proc = subprocess.run([MMDM, "--session", "start"], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", cwd=ROOT,
                              env=environment(self.data))
        self.start_stdout = proc.stdout or ""
        self.start_stderr = proc.stderr or ""
        line = next((item for item in self.start_stdout.splitlines()
                     if item.startswith("[SESSION] start ")), None)
        if line is None or proc.returncode != 0:
            raise AssertionError("--session start did not report a host (rc=%s): %s"
                                 % (proc.returncode, fold(self.start_stdout + self.start_stderr)))
        self.port = int(line.split(" port=")[1].split(" ")[0])
        self.pid = int(line.split(" pid=")[1].split(" ")[0])
        return self

    def ask(self, request):
        sock = socket.create_connection(("127.0.0.1", self.port))
        try:
            sock.sendall(json.dumps(request).encode("utf-8") + b"\x00")
            chunks = []
            while True:
                got = sock.recv(65536)
                if not got:
                    break
                chunks.append(got)
                if b"\x00" in got:
                    break
        finally:
            sock.close()
        return json.loads(b"".join(chunks).split(b"\x00", 1)[0].decode("utf-8"))

    def action(self, name, params=None, with_state=True):
        return entry_answer(self, name, params, with_state=with_state)

    def stop(self):
        proc = subprocess.run([MMDM, "--session", "stop"],
                              capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT, env=environment(self.data))
        return proc.returncode


def params_for(name):
    if name == "screenshot":
        return {"path": "only-if-real-window.png"}
    if name == "ask_choice":
        return {"question": "Save before quitting?", "options": "save, discard, cancel"}
    if name == "ask_path":
        return {"kind": "save-project"}
    return {}


def as_int(value, default=-1):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def as_int(value, default=-1):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def state_of(answer):
    return answer.get("state") or {}


def data_of(answer):
    return answer.get("data") or {}


def answer_lines_of(answer):
    return answer.get("log") or []


def ran(answer, label):
    if answer.get("exit_code") != 0:
        raise AssertionError("%s did not run: exit=%r %s"
                             % (label, answer.get("exit_code"), fold(answer.get("text") or "")))
    return answer


def sha256_file(path):
    return hashing.sha256_file(path)


class TheTwoSentencesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.windowless = WindowlessHost("the-refusal").start()
        cls.control = ran(cls.windowless.action("state", with_state=True), "state (the control arm)")
        cls.without_the_layer = dict((name, cls.windowless.action(name, params_for(name)))
                                     for name in THE_WINDOWS_OWN_NAMES)
        cls.after = state_of(cls.windowless.action("state", with_state=True))
        cls.windowless.stop()
        cls.port = Port(label="t135-offscreen")
        if cls.port.port is None:
            raise AssertionError("the offscreen window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        cls.with_the_layer = dict((name, entry_answer(cls.port, name, params_for(name)))
                                  for name in THE_WINDOWS_OWN_NAMES)
        cls.control_on_the_window = entry_answer(cls.port, "state")
        cls.port.close()
        print("[T135] on the host with no interface layer: %s"
              % fold(cls.without_the_layer["window"].get("text") or ""))
        print("[T135] on the host that has the layer but no window: %s"
              % fold(cls.with_the_layer["window"].get("text") or ""))

    def test_the_two_sentences_are_not_the_same_sentence(self):
        for name in THE_WINDOWS_OWN_NAMES:
            with self.subTest(operator=name):
                without = self.without_the_layer[name].get("text") or ""
                with_it = self.with_the_layer[name].get("text") or ""
                self.assertTrue(without and with_it, "one of the two sentences is empty: %r / %r"
                                % (without, with_it))
                self.assertNotEqual(without, with_it,
                                    "the two hosts give one and the same sentence for %s: %r"
                                    % (name, without))

    def test_the_refusals_did_nothing_to_the_session(self):
        for label, answers in (("no interface layer", self.without_the_layer),
                               ("no real window", self.with_the_layer)):
            for name, answer in sorted(answers.items()):
                with self.subTest(host=label, operator=name):
                    self.assertNotIn("answer", answer,
                                     "%s: a refusal carries the data half on the %s host: %r"
                                     % (name, label, sorted(answer)))
        before = state_of(self.control)
        self.assertEqual(self.after, before,
                         "the refused actions changed the session: before %s / after %s"
                         % (json.dumps(before, sort_keys=True), json.dumps(self.after, sort_keys=True)))



#   原来这里住着三族只对源码文本成立的判据：声明表里没有窗口那一行（no_window_in_the_table_problems /
#   window_mentions）、无窗宿主那份实现只有一份（implementation_problems / install_problems）、以及画布
#   那对像素由宿主交过来（canvas_problems）。它们读的是 src/ 下的文本，判据与产品共享同一份错误。
#   判不了：今天没有判据读得出"那一份实现只被一个目标链"与"构造器没有自己编一对像素"。
#   现在由谁拦：无窗宿主与有窗宿主那两句点名拒绝的产品读数就在本模块上面那一族（TheTwoSentencesTest）与
#   test_137 / test_138；"只有一份实现"的链接期形式属票 10 那一族（它要单独立一条带理由的决定）。

if __name__ == "__main__":
    unittest.main(verbosity=2)
