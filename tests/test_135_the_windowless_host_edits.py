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
from test_92_control_port import Port             # noqa: E402
import test_123_session_state_shape as shape      # noqa: E402
#   这几个名字本模块不直接用，是 test_137 / test_141 从这一层拿的，所以在这里再导出一次：
#   parse_rows 是声明表那一列的读数（test_137 用它），THE_WINDOWS_OWN_NAMES / read 同理。
from test_124_session_actions_are_operators import parse_rows   # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
TMP = tmp_root.tmp_dir("t135-windowless-edits")

EXPORT = "export"
THE_CAPABILITY_WIDTH = 1
THE_WINDOWS_OWN_NAMES = ("window", "screenshot")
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

    def action(self, name, params=None, context="invoke"):
        return self.ask({"op": "run_operator", "operator": name, "context": context,
                         "params": params or {}})

    def stop(self):
        proc = subprocess.run([MMDM, "--session", "stop"],
                              capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT, env=environment(self.data))
        return proc.returncode


def params_for(name):
    return {"path": "only-if-real-window.png"} if name == "screenshot" else {}


def as_int(value, default=-1):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def state_of(answer):
    return answer.get("state") or {}


def data_of(answer):
    return answer.get("data") or {}


def account_lines_of(answer):
    return answer.get("log") or []


def ran(answer, label):
    if answer.get("exit_code") != 0 or not answer.get("ok"):
        raise AssertionError("%s did not run: exit=%r refused=%r %s"
                             % (label, answer.get("exit_code"), answer.get("refused"),
                                fold(answer.get("refusal") or answer.get("text") or "")))
    return answer


def sha256_file(path):
    return hashing.sha256_file(path)






def absent_operator_problems(answer, name):
    problems = []
    if answer.get("refused") is not True:
        problems.append("%s: it was not refused on the host with no interface layer (exit=%r refusal=%r)"
                        % (name, answer.get("exit_code"), fold(answer.get("refusal") or "")))
    if as_int(answer.get("exit_code"), -1) != 2:
        problems.append("%s: a refusal is exit code 2 and this answered %r on the host with no interface"
                        " layer" % (name, answer.get("exit_code")))
    sentence = answer.get("refusal") or ""
    if UNKNOWN_OPERATOR_MARK not in sentence:
        problems.append("%s: that host does not say 'there is no such operator' (%r is what it says):"
                        " on a front end with no interface layer this name does not exist at all"
                        % (name, fold(sentence)))
    if name not in sentence:
        problems.append("%s: that refusal does not name the entry the caller asked for: %r"
                        % (name, fold(sentence)))
    if MISSING_WINDOW_MARK in sentence:
        problems.append("%s: that answer is the 'this entry needs a window' sentence, which is what a"
                        " front end that HAS the interface layer says: %r" % (name, fold(sentence)))
    return problems


def missing_window_problems(answer, name):
    problems = []
    if answer.get("refused") is not True:
        problems.append("%s: it was not refused on the host that has the interface layer but no real"
                        " window (exit=%r)" % (name, answer.get("exit_code")))
    if as_int(answer.get("exit_code"), -1) != 2:
        problems.append("%s: a refusal is exit code 2 and this answered %r on the host with the"
                        " interface layer" % (name, answer.get("exit_code")))
    sentence = answer.get("refusal") or ""
    if not sentence.startswith(name + ":"):
        problems.append("%s: that refusal does not name the entry it refused: %r" % (name, fold(sentence)))
    if MISSING_WINDOW_MARK not in sentence:
        problems.append("%s: that refusal does not name what is missing (a window): %r"
                        % (name, fold(sentence)))
    if UNKNOWN_OPERATOR_MARK in sentence:
        problems.append("%s: that answer is the registry's 'no such operator' sentence, and this front"
                        " end has the interface layer: %r" % (name, fold(sentence)))
    return problems


class TheTwoSentencesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.windowless = WindowlessHost("the-refusal").start()
        cls.control = ran(cls.windowless.action("state"), "state (the control arm)")
        cls.without_the_layer = dict((name, cls.windowless.action(name, params_for(name)))
                                     for name in THE_WINDOWS_OWN_NAMES)
        cls.after = state_of(cls.windowless.action("state"))
        cls.windowless.stop()
        cls.port = Port(label="t135-offscreen")
        if cls.port.port is None:
            raise AssertionError("the offscreen window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        cls.with_the_layer = dict((name, cls.port.ask_json(
            {"op": "run_operator", "operator": name, "context": "invoke", "params": params_for(name)}))
            for name in THE_WINDOWS_OWN_NAMES)
        cls.script = cls.port.ask_json({"op": "run_script", "context": "invoke", "script": (
            "import mmdm\n"
            "for _name in ('window', 'screenshot'):\n"
            "    try:\n"
            "        mmdm.invoke_operator(_name, **({'path': 'only-if-real-window.png'}"
            " if _name == 'screenshot' else {}))\n"
            "        print('RAN %s' % _name)\n"
            "    except mmdm.ContextRefusedError as exc:\n"
            "        print('REFUSED %s :: %s' % (_name, str(exc)))\n"
            "    except mmdm.UnknownOperatorError as exc:\n"
            "        print('NO SUCH OPERATOR %s :: %s' % (_name, str(exc)))\n")})
        cls.control_on_the_window = cls.port.ask_json({"op": "run_operator", "operator": "state",
                                                       "context": "invoke"})
        cls.port.close()
        print("[T135] on the host with no interface layer: %s"
              % fold(cls.without_the_layer["window"].get("refusal") or ""))
        print("[T135] on the host that has the layer but no window: %s"
              % fold(cls.with_the_layer["window"].get("refusal") or ""))

    def test_the_names_do_not_exist_on_a_front_end_that_has_no_interface_layer(self):
        for name, answer in sorted(self.without_the_layer.items()):
            with self.subTest(operator=name):
                problems = absent_operator_problems(answer, name)
                self.assertEqual(problems, [], "\n".join(problems))

    def test_the_names_exist_and_are_refused_for_the_missing_window_on_the_other_host(self):
        for name, answer in sorted(self.with_the_layer.items()):
            with self.subTest(operator=name):
                problems = missing_window_problems(answer, name)
                self.assertEqual(problems, [], "\n".join(problems))

    def test_the_two_sentences_are_not_the_same_sentence(self):
        for name in THE_WINDOWS_OWN_NAMES:
            with self.subTest(operator=name):
                without = self.without_the_layer[name].get("refusal") or ""
                with_it = self.with_the_layer[name].get("refusal") or ""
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
                    self.assertNotIn("data", answer,
                                     "%s: a refusal carries the data half on the %s host: %r"
                                     % (name, label, sorted(answer)))
        self.assertFalse(self.after.get("has_session"),
                         "a refused action opened a session: %s" % json.dumps(self.after, sort_keys=True))

    def test_the_python_export_path_says_the_same_sentence_on_the_window_host(self):
        for name in THE_WINDOWS_OWN_NAMES:
            with self.subTest(operator=name):
                wanted = "REFUSED %s :: " % name
                line = next((item for item in (self.script.get("text") or "").splitlines()
                             if item.startswith(wanted)), None)
                self.assertIsNotNone(line, "the python export path did not refuse %s: %s"
                                     % (name, fold(self.script.get("text") or "")))
                sentence = line[len(wanted):].strip()
                if sentence.startswith("[FAIL] "):
                    sentence = sentence[len("[FAIL] "):]
                self.assertEqual(sentence, self.with_the_layer[name].get("refusal"),
                                 "the script path says another sentence than the port path: %r vs %r"
                                 % (sentence, self.with_the_layer[name].get("refusal")))
        self.assertNotIn("NO SUCH OPERATOR", self.script.get("text") or "",
                         "the window host answered 'no such operator' for a name its own layer registers:"
                         " %s" % fold(self.script.get("text") or ""))

    def test_a_row_that_only_needs_the_session_still_runs_on_both_hosts(self):
        self.assertEqual(self.control.get("exit_code"), 0,
                         "the state row was refused on the host with no interface layer: %s"
                         % fold(self.control.get("refusal") or ""))
        self.assertEqual(self.control_on_the_window.get("exit_code"), 0,
                         "the state row was refused on the window host: %s"
                         % fold(self.control_on_the_window.get("refusal") or ""))

    def test_a_sentence_from_the_other_band_turns_the_two_judgements_red_and_named(self):
        for name in THE_WINDOWS_OWN_NAMES:
            with self.subTest(operator=name):
                without = self.without_the_layer[name]
                with_it = self.with_the_layer[name]
                self.assertEqual(absent_operator_problems(without, name), [],
                                 "the control arm is red to begin with: %s" % name)
                self.assertEqual(missing_window_problems(with_it, name), [],
                                 "the control arm is red to begin with: %s" % name)
                problems = missing_window_problems(without, name)
                self.assertTrue(problems, "%s: the 'no such operator' answer passed as 'the window is"
                                          " missing'" % name)
                self.assertIn("a window", "\n".join(problems))
                problems = absent_operator_problems(with_it, name)
                self.assertTrue(problems, "%s: the 'needs a window' answer passed as 'this version has no"
                                          " such operator'" % name)
                self.assertIn("does not say", "\n".join(problems))
                nonsense = dict(with_it, refusal="something else entirely")
                self.assertTrue(absent_operator_problems(nonsense, name))
                self.assertTrue(missing_window_problems(nonsense, name))



#   原来这里住着三族只对源码文本成立的判据：声明表里没有窗口那一行（no_window_in_the_table_problems /
#   window_mentions）、无窗宿主那份实现只有一份（implementation_problems / install_problems）、以及画布
#   那对像素由宿主交过来（canvas_problems）。它们读的是 src/ 下的文本，判据与产品共享同一份错误。
#   判不了：今天没有判据读得出"那一份实现只被一个目标链"与"构造器没有自己编一对像素"。
#   现在由谁拦：无窗宿主与有窗宿主那两句点名拒绝的产品读数就在本模块上面那一族（TheTwoSentencesTest）与
#   test_137 / test_138；"只有一份实现"的链接期形式属票 10 那一族（它要单独立一条带理由的决定）。

if __name__ == "__main__":
    unittest.main(verbosity=2)
