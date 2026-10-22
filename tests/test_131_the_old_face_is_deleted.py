#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_59_window_wiring import gui_environment  # noqa: E402
from api_json_support import api_exit, operator_listing_text  # noqa: E402
from test_123_session_state_shape import read_declaration_rows as parse_rows  # noqa: E402

import tmp_root

TMP = tmp_root.tmp_dir("t131-old-face")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
def declared_names():
    return [row["name"] for row in parse_rows()]


CALLS = {
    "digest": "scope='edit_data', frame='None', start_frame='None', preview='None'",
    "dump_bones": "output=WORK",
    "edit_pose": "component='rx', value=1",
    "keypose": "bone='None', frame=0",
    "set_frame": "frame=0",
    "select_bone": "index=0",
    "open_model": "path='no-such.pmx'",
    "open_motion": "path='no-such.vmd'",
    "open_project": "path='no-such.json'",
    "save_project": "path=WORK",
    "export_baked_vmd": "path=WORK",
    "set_preview": "name='export'",
}


def read(path):
    with io.open(path, encoding="utf-8") as handle:
        return handle.read()


def probe_script():
    lines = ["import json", "import os", "import mmdm", "",
             "WORK = os.path.join(os.environ['T08_OUT'], 'probe.out')", "",
             "print('HAS_SESSION', hasattr(mmdm, 'session'))",
             "print('SESSION_NAMES', json.dumps(sorted(n for n in dir(mmdm) if n.startswith('session'))))",
             "for name, params in json.loads(os.environ['T08_CALLS']):",
             "    try:",
             "        mmdm.invoke_operator(name, **params)",
             "        print('REFUSAL', name, json.dumps('answered'))",
             "    except BaseException as exc:",
             "        print('REFUSAL', name, json.dumps(str(exc)))",
             "try:",
             "    mmdm.invoke_operator('open_model', path='assets/fixtures/single-joint-pendulum.pmx')",
             "    state = mmdm.invoke_operator('state')['data']",
             "    print('STATE_KEYS', len(state))",
             "    named = mmdm.invoke_operator('appearance')",
             "    print('APPEARANCE_EXTRA', json.dumps(sorted(set(named['data']) - set(state))))",
             "except BaseException as exc:",
             "    print('STATE_KEYS', -1)",
             "    print('APPEARANCE_EXTRA', json.dumps([]))",
             "print('DONE')", ""]
    return chr(10).join(lines)


def parameters():
    out = {}
    for name in declared_names():
        body = CALLS.get(name, "")
        entry = []
        for piece in [item for item in body.split(",") if item.strip()]:
            key, value = piece.split("=", 1)
            entry.append([key.strip(), value.strip().replace("WORK", "out.txt")])
        out[name] = entry
    return out


def environment(extra=None):
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    env["T08_CALLS"] = json.dumps([[name, dict(params)] for name, params in parameters().items()])
    for name in ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_UI_LANG", "MMDM_UI_LANG_CLICKS",
                 "MMDM_OPERATOR_ANSWER_REFUSAL"):
        env.pop(name, None)
    env.update(extra or {})
    return environment.exe, env


def run_gui(*argv, **kwargs):
    exe, env = environment(kwargs.pop("env", None))
    return subprocess.run([exe] + list(argv), capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, cwd=ROOT)


def run_cli(*argv):
    env = dict(os.environ)
    return subprocess.run([CLI] + list(argv), capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, cwd=ROOT)


class Port(object):

    def __init__(self, work):
        exe, env = environment({"T08_OUT": work})
        self.proc = subprocess.Popen([exe, "--port", "0"], stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, cwd=ROOT, env=env, text=True,
                                     encoding="utf-8", errors="replace", bufsize=1)
        self.lines = []
        self.port = None
        self.reader = threading.Thread(target=self._pump, daemon=True)
        self.reader.start()
        while self.port is None:
            for line in list(self.lines):
                match = re.search(r"\[PORT\] (?P<body>.*)$", line)
                if match:
                    fields = dict(piece.split("=", 1) for piece in match.group("body").split() if "=" in piece)
                    self.port = int(fields.get("port", "0"))
                    break

    def _pump(self):
        for line in self.proc.stdout:
            self.lines.append(line.rstrip("\n"))

    def ask(self, code):
        payload = json.dumps({"op": "run_script", "script": code}).encode("utf-8") + b"\x00"
        sock = socket.create_connection(("127.0.0.1", self.port))
        try:
            sock.sendall(payload)
            body = b""
            while b"\x00" not in body:
                piece = sock.recv(65536)
                if not piece:
                    break
                body += piece
        finally:
            sock.close()
        return json.loads(body.rstrip(b"\x00").decode("utf-8"))

    def stop(self):
        try:
            self.proc.terminate()
            self.proc.wait()
        except Exception:
            self.proc.kill()



def payload_problems(payload, text, names):
    problems = []
    keys = set(payload) if isinstance(payload, dict) else set()
    if "session" in keys:
        problems.append("api-json-session-block: the machine-readable exit still carries a top-level"
                        " 'session' block (this version has no such family)")
    marker = '"' + "session" + '":'
    if marker in text:
        problems.append("api-json-session-line: the machine-readable exit still has a %r line" % marker)
    return problems


def module_problems(has_session, session_names, names):
    problems = []
    if has_session:
        problems.append("module-session-attribute: the module still has the attribute 'session'")
    if session_names:
        problems.append("module-session-names: the module still carries names starting with 'session': %r"
                        % sorted(session_names))
    return problems


def naming_problems(refusals, names):
    problems = []
    for name in names:
        text = refusals.get(name)
        if text is None:
            problems.append("refusal-missing: the probe reported no verdict for %s (that name has to be"
                            " callable, otherwise this criterion spins on nothing)" % name)
            continue
        if ("session." + name) in text:
            problems.append("refusal-still-the-old-name: the refusal for %s still calls it %r: %s"
                            % (name, "session." + name, text))
    return problems


def usage_verbs(usage):
    for line in usage.splitlines():
        if line.startswith("The verbs are:"):
            return sorted(piece.strip().rstrip(".") for piece in line.split(":", 1)[1].split(",")
                          if piece.strip())
    return []


def mcp_verb_problems(verbs, usage):
    problems = []
    if "session" in verbs:
        problems.append("mcp-session-verb: the mcp front end still declares a 'session' verb")
    if "shot" in verbs:
        problems.append("mcp-shot-verb: the mcp front end still declares 'shot' (the old family's shortcut)")
    if "session <name>" in usage or "mmdm.session" in usage:
        problems.append("mcp-usage-session: the mcp usage text still offers the old family")
    return problems


class TheOldFaceIsGoneTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.names = declared_names()
        cls.work = os.path.join(TMP, "work")
        if not os.path.isdir(cls.work):
            os.makedirs(cls.work)
        cls.script = os.path.join(cls.work, "probe.py")
        with io.open(cls.script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(probe_script())
        cls.api, cls.payload = api_exit()
        cls.help = run_cli("--help")
        cls.entry = run_gui("python", "--script", cls.script, env={"T08_OUT": cls.work})
        code = "exec(open(r'%s').read())" % cls.script
        console_arm = os.path.join(cls.work, "console-arm.py")
        with io.open(console_arm, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("import mmdm\nmmdm.invoke_operator('console', code=%r)\n" % code)
        cls.console = run_gui("window_probe", "--profile", "none", "--script", console_arm,
                              env={"T08_OUT": cls.work})
        cls.port = Port(cls.work)
        try:
            cls.port_answer = cls.port.ask("exec(open(r'%s').read())" % cls.script)
        finally:
            cls.port.stop()

    def readings(self, proc):
        facts = {"has_session": None, "session_names": None, "state_keys": None, "appearance": None,
                 "refusals": {}, "done": False}
        for line in proc.stdout.splitlines():
            if line.startswith("HAS_SESSION "):
                facts["has_session"] = line.split(" ", 1)[1].strip() == "True"
            elif line.startswith("SESSION_NAMES "):
                facts["session_names"] = json.loads(line.split(" ", 1)[1])
            elif line.startswith("STATE_KEYS "):
                facts["state_keys"] = int(line.split(" ", 1)[1])
            elif line.startswith("APPEARANCE_EXTRA "):
                facts["appearance"] = json.loads(line.split(" ", 1)[1])
            elif line.startswith("REFUSAL "):
                _, name, text = line.split(" ", 2)
                facts["refusals"][name] = json.loads(text)
            elif line.strip() == "DONE":
                facts["done"] = True
        return facts

    def test_the_declaration_names_every_one_of_that_family(self):
        self.assertTrue(self.names, "the declaration table names not one row => this criterion spins on nothing")
        self.assertIn("state", self.names)
        self.assertIn("open_model", self.names)

    def test_the_machine_readable_exit_has_no_session_block(self):
        self.assertEqual(self.api.returncode, 0, self.api.stderr)
        problems = payload_problems(self.payload, self.api.stdout, self.names)
        self.assertEqual(problems, [], "%s" % problems)
        self.assertIn("operators", self.payload)
        self.assertIn("python_module", self.payload)

    def test_the_help_does_not_offer_the_old_namespace(self):
        page = operator_listing_text(self.help)
        self.assertNotIn("mmdm.session", page + self.help.stderr)
        self.assertNotIn("session." + "state", page)

    def test_the_python_front_end_has_no_session_namespace(self):
        facts = self.readings(self.entry)
        self.assertTrue(facts["done"], "the script entry did not finish: %s" % self.entry.stdout[-1200:])
        problems = module_problems(facts["has_session"], facts["session_names"], self.names)
        self.assertEqual(problems, [], "%s" % problems)

    def test_the_console_and_the_control_port_agree(self):
        console = self.readings(self.console)
        self.assertTrue(console["done"], "the console did not finish: %s" % self.console.stdout[-1200:])
        self.assertEqual(module_problems(console["has_session"], console["session_names"], self.names), [],
                         "the console front end still has that namespace: %s" % console)
        text = json.loads(json.dumps(self.port_answer.get("text") or ""))
        self.assertIn("HAS_SESSION False", text, "the control port's front end still has that namespace")
        self.assertIn("DONE", text, "the control port's script did not finish: %r" % text[-400:])

    def test_the_operator_face_is_still_there(self):
        for label, facts in (("script entry", self.readings(self.entry)),
                             ("console", self.readings(self.console))):
            self.assertEqual(facts["state_keys"], 26,
                             "%s: the state operator no longer answers the session state (%r)"
                             % (label, facts["state_keys"]))
            self.assertTrue(facts["appearance"],
                            "%s: naming the appearance answered nothing extra" % label)

    def test_every_named_refusal_says_the_operator_name(self):
        for label, facts in (("script entry", self.readings(self.entry)),
                             ("console", self.readings(self.console))):
            problems = naming_problems(facts["refusals"], self.names)
            self.assertEqual(problems, [], "%s: %s" % (label, problems))

    def test_the_mcp_front_end_has_only_the_two_verbs_left(self):
        stage = os.path.join(TMP, "package")
        if os.path.isdir(stage):
            shutil.rmtree(stage)
        os.makedirs(os.path.join(stage, "mcp"))
        shutil.copyfile(CLI, os.path.join(stage, "mmdm.exe"))
        for name in ("mmdm-mcp", "mmdm-mcp.ps1", "mmdm-mcp.py"):
            shutil.copyfile(os.path.join(ROOT, "mcp", name), os.path.join(stage, "mcp", name))
        env = dict(os.environ)
        env["MMDM_DATA_DIR"] = os.path.join(TMP, "mcp-data")
        if not os.path.isdir(env["MMDM_DATA_DIR"]):
            os.makedirs(env["MMDM_DATA_DIR"])
        wrapper = os.path.join(stage, "mcp", "mmdm-mcp.py")

        def run_mcp(*argv):
            return subprocess.run([sys.executable, wrapper] + list(argv), capture_output=True,
                                  text=True, encoding="utf-8", errors="replace", env=env, cwd=TMP)

        usage = run_mcp("--help")
        listing = run_mcp("list")
        session_verb = run_mcp("session", "state")
        shot_verb = run_mcp("shot", os.path.join(TMP, "shot.png"))
        verbs = usage_verbs(usage.stdout)
        problems = mcp_verb_problems(verbs, usage.stdout + usage.stderr)
        self.assertEqual(problems, [], "%s" % problems)
        self.assertEqual(session_verb.returncode, 3,
                         "the old 'session' verb is still answered: %s" % (session_verb.stderr,))
        self.assertEqual(shot_verb.returncode, 3,
                         "the old 'shot' verb is still answered: %s" % (shot_verb.stderr,))
        self.assertEqual(listing.returncode, 0, listing.stderr)
        self.assertIn("op", usage.stdout)
        self.assertIn("py", usage.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
