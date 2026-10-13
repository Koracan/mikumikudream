#!/usr/bin/env python3
"""旧面（那一族会话命令的名字）不见了：四类前端上都没有那套名字，而算子面一件不少地活着。

判的是**行为与集合**，不判措辞：

* **那个层的名字在四类前端上都不再存在**：
  * **Python 出口**（脚本入口那条 `mmdm` 模块）：`dir(mmdm)` 里没有任何以 `session` 开头的名字，
    而声明表里每一行的名字都不再是那个模块上的一格；
  * **控制台**（窗口探针那条 `console:` op：同一个模块、另一个前端）与**控制端口**（run_script）：
    同一份脚本在三个前端上给出同一个结论；
  * **机读出口**：顶层键集合里没有 `session`，整份 `--api-json` 文本里也没有 `"session":` 那一行；
  * **mcp**：动词表里没有 `session`，也没有拿它当捷径的 `shot`；`mmdm-mcp session state` 与
    `mmdm-mcp shot x.png` 都是 rc=3（没有这一条）；
  * **帮助**：`mmdm.exe --help` 里没有 `mmdm.session` 这个字符串。
* **算子面活着**（正控）：同一个脚本里 `state` 答得出那份会话状态（今天 26 格）、`appearance` 答得出
  它自己那几格 —— 于是"没有那一族"不是"整个会话面都没了"。
* **具名拒绝里的名字就是算子名**：声明表里每一条在缺会话时给出的那句拒绝里，不许再出现
  `session.<这条名字>` 这个串（那一族的叫法不许留在面向用户的话里）。
* 判据自己带**反证**：把一份**假的**取数（顶层键里多出 `session`、那一族的名字里多出一格）喂给
  同一组判据函数 ⇒ 必须红并点名。

名字那一份不抄名录：读的是算子层那张声明表（`src/operators/session_decls.cpp` 的
`session_decls()`），每一行以 8 个空格缩进、第一格是这条在会话上的名字。
"""
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all_collect.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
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

import tmp_root

TMP = tmp_root.tmp_dir("t131-old-face")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
DECLARATION = os.path.join(ROOT, "src", "operators", "session_decls.cpp")
DECLARATION_BEGIN = "const std::vector<SessionDecl>& session_decls()"
#: 表里一行：**8 个空格**缩进（更深的那几行是参数表的格子，不算行）。
DECLARED_ROW = re.compile(r'^        \{"(?P<name>[a-z][a-z0-9_]*)"', re.M)
#: 那一族里每一条要一个刚才好的调用（参数名就是声明表里那些；这是调用约定，不是名字名录）。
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
    "screenshot": "path=WORK",
    "set_preview": "name='export'",
}


def read(path):
    with io.open(path, encoding="utf-8") as handle:
        return handle.read()


def declared_names(path=DECLARATION):
    """声明表每一行的名字（8 个空格缩进那一格）。"""
    block = read(path).split(DECLARATION_BEGIN, 1)[1]
    block = block.split("};\n    return table;", 1)[0]
    return [match.group("name") for match in DECLARED_ROW.finditer(block)]


def probe_script():
    """喂给三个进程内前端的那段代码：只报**事实**，判在判据那一侧。"""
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
    """每一条要的参数表（值按调用约定给；WORK 用一段占位路径）。"""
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
                 "MMDM_SESSION_STATE_JSON", "MMDM_OPERATOR_ANSWER_REFUSAL"):
        env.pop(name, None)
    env.update(extra or {})
    return environment.exe, env


def run_gui(*argv, **kwargs):
    exe, env = environment(kwargs.pop("env", None))
    return subprocess.run([exe] + list(argv), capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, cwd=ROOT, timeout=900)


def run_cli(*argv):
    env = dict(os.environ)
    env.pop("MMDM_SESSION_STATE_JSON", None)
    return subprocess.run([CLI] + list(argv), capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, cwd=ROOT, timeout=300)


class Port(object):
    """一台离屏控制端口（第三个前端）：它与控制台、脚本入口共用**那一个**执行器。"""

    def __init__(self, work):
        exe, env = environment({"T08_OUT": work})
        self.proc = subprocess.Popen([exe, "--port", "0"], stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, cwd=ROOT, env=env, text=True,
                                     encoding="utf-8", errors="replace", bufsize=1)
        self.lines = []
        self.port = None
        self.reader = threading.Thread(target=self._pump, daemon=True)
        self.reader.start()
        deadline = time.time() + 180
        while time.time() < deadline and self.port is None:
            for line in list(self.lines):
                match = re.search(r"\[PORT\] (?P<body>.*)$", line)
                if match:
                    fields = dict(piece.split("=", 1) for piece in match.group("body").split() if "=" in piece)
                    self.port = int(fields.get("port", "0"))
                    break
            if self.port is None:
                time.sleep(0.05)
        if self.port is None:
            raise RuntimeError("the control port never reported a port: %r" % (self.lines[-5:],))

    def _pump(self):
        for line in self.proc.stdout:
            self.lines.append(line.rstrip("\n"))

    def ask(self, code):
        payload = json.dumps({"op": "run_script", "script": code}).encode("utf-8") + b"\x00"
        sock = socket.create_connection(("127.0.0.1", self.port), timeout=180)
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
            self.proc.wait(timeout=30)
        except Exception:
            self.proc.kill()


# ---- 判据函数（反证喂的就是它们） ----

def payload_problems(payload, text, names):
    """机读出口里那一块不许在：顶层键、以及整份文本里那一行。"""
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
    """Python 出口上那个命名空间不许在：一格都没有。"""
    problems = []
    if has_session:
        problems.append("module-session-attribute: the module still has the attribute 'session'")
    if session_names:
        problems.append("module-session-names: the module still carries names starting with 'session': %r"
                        % sorted(session_names))
    return problems


def naming_problems(refusals, names):
    """每一条的具名拒绝里不许再出现那一族的叫法（session.<名字>）。"""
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
    """用法文本最后那一行报的动词表（"The verbs are: ..."）—— 判据按那一行读，不按整篇文本里出现过哪些词。"""
    for line in usage.splitlines():
        if line.startswith("The verbs are:"):
            return sorted(piece.strip().rstrip(".") for piece in line.split(":", 1)[1].split(",")
                          if piece.strip())
    return []


def mcp_verb_problems(verbs, usage):
    """mcp 那里动词表里没有它。"""
    problems = []
    if "session" in verbs:
        problems.append("mcp-session-verb: the mcp front end still declares a 'session' verb")
    if "shot" in verbs:
        problems.append("mcp-shot-verb: the mcp front end still declares 'shot' (the old family's shortcut)")
    if "session <name>" in usage or "mmdm.session" in usage:
        problems.append("mcp-usage-session: the mcp usage text still offers the old family")
    return problems


class TheOldFaceIsGoneTest(unittest.TestCase):
    """四类前端上那套名字都不在了，而算子面还活着。"""

    @classmethod
    def setUpClass(cls):
        cls.names = declared_names()
        cls.work = os.path.join(TMP, "work")
        if not os.path.isdir(cls.work):
            os.makedirs(cls.work)
        cls.script = os.path.join(cls.work, "probe.py")
        with io.open(cls.script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(probe_script())
        # 一、CLI 那一面：机读出口与帮助
        cls.api = run_cli("--api-json")
        cls.payload = json.loads(cls.api.stdout) if cls.api.returncode == 0 else {}
        cls.help = run_cli("--help")
        # 二、脚本入口
        cls.entry = run_gui("python", "--script", cls.script, env={"T08_OUT": cls.work})
        # 三、控制台（同一个模块、另一个前端）
        code = "exec(open(r'%s').read())" % cls.script
        cls.console = run_gui("window_probe", "--profile", "none", "--op", "console:" + code,
                              env={"T08_OUT": cls.work})
        # 四、控制端口
        cls.port = Port(cls.work)
        try:
            cls.port_answer = cls.port.ask("exec(open(r'%s').read())" % cls.script)
        finally:
            cls.port.stop()

    def readings(self, proc):
        """跑出来的那几行 -> 一份取数（三行一段，前端自己报事实）。"""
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
        # 名字那一份读的是声明表本身（判据不抄名录）——这一条不绿，后面几条都只是在空转。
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
        self.assertNotIn("mmdm.session", self.help.stdout + self.help.stderr)
        self.assertNotIn("session." + "state", self.help.stdout)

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
        # 正控：没有那一族 ≠ 整个会话面都没了。读到的是**26 格**那份状态文档与外观多出来的那几格。
        #   这个数是**跟着产品走**的：写这条判据时那份文档是 25 格（信封 3 格 + 会话自己 22 格），
        #   今天 26 —— 多的那一格是退出前询问保存那一支带进来的**会话保存点**（`dirty`：这份会话的
        #   编辑数据比上一次装载 / 存盘更靠后了没有），它落在"会话自己那几格"里。
        #   判法没变：**恰好**是今天那份文档的格数（少一格、多一格都红），下面那两条正控（脚本入口与
        #   控制台）读的都是同一个数。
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
                                  text=True, encoding="utf-8", errors="replace", env=env, cwd=TMP,
                                  timeout=300)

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
        # 正控：剩下的两条动词还在（list 不发请求、op/py 从动词表里报出来）。
        self.assertEqual(listing.returncode, 0, listing.stderr)
        self.assertIn("op", usage.stdout)
        self.assertIn("py", usage.stdout)


class TheCounterProofsTest(unittest.TestCase):
    """反证：喂一份**假的**取数给同一组判据函数 ⇒ 必须红并点名。"""

    def test_a_payload_that_still_carries_the_block_is_red_and_names_it(self):
        payload = {"operators": [], "python_module": {}, "session": []}
        problems = payload_problems(payload, '"session": [],', [])
        self.assertTrue(problems, "a payload that still has that block is reported as clean => it spins on nothing")
        self.assertIn("'session' block", " ".join(problems))
        # 正控：同一份判据喂**这一版**的取数必须绿。
        good = payload_problems({"operators": [], "python_module": {}}, "{\n}", [])
        self.assertEqual(good, [])

    def test_a_module_that_still_has_the_namespace_is_red_and_names_it(self):
        problems = module_problems(True, ["state", "open_model"], [])
        self.assertTrue(problems, "a module that still has that namespace is reported as clean")
        self.assertIn("session", " ".join(problems))
        self.assertEqual(module_problems(False, [], []), [])

    def test_a_refusal_that_still_uses_the_old_name_is_red_and_names_it(self):
        problems = naming_problems({"state": "[FAIL] session.state: refusing: nothing was done"}, ["state"])
        self.assertTrue(problems, "a refusal that still calls it session.state is reported as clean")
        self.assertIn("session.state", " ".join(problems))
        self.assertEqual(naming_problems({"state": "[FAIL] state: refusing: nothing was done"}, ["state"]), [])
        # 少一条读数也不许静默过去（那份取数没到齐时判据得红）。
        self.assertTrue(naming_problems({}, ["state"]), "a missing reading passes => it spins on nothing")

    def test_mcp_verbs_are_read_off_the_usage_text(self):
        problems = mcp_verb_problems(["op", "py", "session"], "  mmdm-mcp session <name> [value ...]")
        self.assertTrue(problems)
        self.assertIn("session", " ".join(problems))
        self.assertEqual(mcp_verb_problems(["op", "py", "status"], "  mmdm-mcp op <operator>"), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
